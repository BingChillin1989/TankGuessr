import asyncio
import io
import os
import json
import random
import re
import time
import traceback
from pathlib import Path

import discord
from discord import app_commands
from dotenv import load_dotenv
from PIL import Image

import database

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

if TOKEN is None:
    raise RuntimeError("DISCORD_TOKEN not found. Check your .env file.")

TEST_GUILD = discord.Object(id=761617119984353360)  # <-- your server ID
TANKS_FILE = Path("tanks.json")
IMAGE_DIR = Path("images")
DISPLAY_WIDTH = 640  # all images are scaled to this width
STAGES = [48, 64, 96, 128, 192]

ROUND_TIMEOUT = 60              # seconds a round lasts
WARNING_TIMES = [30, 10]        # post a warning when this many seconds are left

# Points: one score per stage (must have the same length as STAGES),
# plus a speed bonus that shrinks as time runs out.
STAGE_POINTS = [100, 80, 60, 40, 20]
MAX_SPEED_BONUS = 50

intents = discord.Intents.default()
intents.message_content = True  # needed to read guesses


def load_tanks() -> list[dict]:
    """Read tanks.json and return only entries whose image file exists."""
    with open(TANKS_FILE, encoding="utf-8") as f:
        tanks = json.load(f)

    valid = []
    for tank in tanks:
        names = tank.get("images") or [tank["image"]]  # supports the old format too
        existing = [n for n in names if (IMAGE_DIR / n).exists()]

        for n in names:
            if n not in existing:
                print(f"Warning: image missing for {tank['name']}: {n}")

        if existing:
            tank["images"] = existing  # keep only files that really exist
            valid.append(tank)
    return valid


def make_pixelated(image_path: Path, blocks: int) -> io.BytesIO:
    """Return a PNG (in memory) of the image pixelated to `blocks` blocks wide.
    blocks = 0 returns the full, unpixelated image."""
    img = Image.open(image_path).convert("RGB")

    # Scale to a standard width so every image behaves the same
    ratio = DISPLAY_WIDTH / img.width
    new_size = (DISPLAY_WIDTH, max(1, round(img.height * ratio)))
    img = img.resize(new_size, Image.Resampling.LANCZOS)

    if blocks > 0:
        small_w = blocks
        small_h = max(1, round(blocks * img.height / img.width))
        # Shrink (averaging colors), then blow back up with hard edges
        small = img.resize((small_w, small_h), Image.Resampling.BOX)
        img = small.resize(img.size, Image.Resampling.NEAREST)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def normalize(text: str) -> str:
    """Lowercase and strip spaces/punctuation: 'T-34/85' -> 't3485'."""
    return re.sub(r"[\W_]+", "", text.lower())


def is_correct_guess(guess: str, tank: dict) -> bool:
    """True if the guess matches the tank's name or any alias."""
    guess = normalize(guess)
    if not guess:
        return False
    accepted = [tank["name"]] + tank.get("aliases", [])
    return guess in {normalize(name) for name in accepted}


def describe(tank: dict) -> str:
    """Text like: **KV-1** (USSR)"""
    return f"**{tank['name']}** ({tank.get('nation', 'Unknown')})"


def calculate_points(stage: int, elapsed: float) -> tuple[int, int]:
    """Return (stage_points, speed_bonus) for a correct guess."""
    base = STAGE_POINTS[stage]
    remaining = max(0.0, ROUND_TIMEOUT - elapsed)
    bonus = round(MAX_SPEED_BONUS * remaining / ROUND_TIMEOUT)
    return base, bonus


class RevealView(discord.ui.View):
    def __init__(self, tank: dict, channel):
        # No built-in timeout: the round runs its own timer (see run_timer)
        super().__init__(timeout=None)
        self.tank = tank
        self.channel = channel
        self.image_path = IMAGE_DIR / random.choice(tank["images"])
        self.stage = 0
        self.message = None
        self.started_at = None
        self.timer_task = None

    # ----- round lifecycle -----

    def start_timer(self):
        """Begin the countdown for this round."""
        self.started_at = time.monotonic()
        self.timer_task = asyncio.create_task(self.run_timer())

    async def run_timer(self):
        remaining = ROUND_TIMEOUT
        for warn_at in sorted(WARNING_TIMES, reverse=True):
            if warn_at >= ROUND_TIMEOUT:
                continue  # skip warnings that don't fit in the round
            await asyncio.sleep(remaining - warn_at)
            remaining = warn_at
            await self.safe_send(embed=discord.Embed(
                description=f"{warn_at} seconds left",
                color=discord.Color.dark_grey(),
            ))
        await asyncio.sleep(remaining)
        await self.time_up()

    def finish(self):
        """End the round: stop listening, free the channel, grey out buttons."""
        self.stop()
        bot.games.pop(self.channel.id, None)
        for child in self.children:
            child.disabled = True
        # Cancel the countdown, unless we're being called from the countdown itself
        if self.timer_task and self.timer_task is not asyncio.current_task():
            self.timer_task.cancel()

    async def safe_send(self, **kwargs):
        """Send a message to the channel, ignoring Discord errors."""
        try:
            await self.channel.send(**kwargs)
        except discord.HTTPException:
            pass

    async def show_full_image(self):
        """Edit the original message to show the full image and greyed buttons."""
        if not self.message:
            return
        buffer = make_pixelated(self.image_path, 0)
        file = discord.File(buffer, filename="tank_full.png")
        try:
            await self.message.edit(attachments=[file], view=self)
        except discord.HTTPException:
            pass

    async def time_up(self):
        self.finish()
        await self.show_full_image()
        await self.safe_send(embed=discord.Embed(
            description=f"Time's up! The answer was {describe(self.tank)}.",
            color=discord.Color.red(),
        ))

    async def end_with_win(self, message: discord.Message):
        """Called when someone types the right answer."""
        elapsed = time.monotonic() - self.started_at
        self.finish()  # runs before any await, so only one winner is possible

        base, bonus = calculate_points(self.stage, elapsed)
        earned = base + bonus
        guild_id, user_id = message.guild.id, message.author.id

        database.add_win(guild_id, user_id, earned, elapsed)
        points, rank, gap = database.get_standing(guild_id, user_id)

        if gap is None:
            standing = f"Rank **#{rank}**, you're in the lead!"
        else:
            standing = f"Rank **#{rank}** ({gap:,} to next rank)"

        embed = discord.Embed(
            description=(
                f"Correct {message.author.mention}! "
                f"The answer was {describe(self.tank)}.\n\n"
                f"Guessed in **{elapsed:.1f} seconds**\n"
                f"Points earned: **+{earned}** "
                f"(image stage {base} + speed bonus {bonus})\n"
                f"Your total points: **{points:,}**\n"
                f"{standing}"
            ),
            color=discord.Color.green(),
        )

        await self.show_full_image()
        await message.reply(embed=embed)

    # ----- buttons -----

    async def show(self, interaction: discord.Interaction, blocks: int):
        buffer = make_pixelated(self.image_path, blocks)
        file = discord.File(buffer, filename=f"tank_{blocks}.png")
        await interaction.response.edit_message(attachments=[file], view=self)

    @discord.ui.button(label="Clearer", style=discord.ButtonStyle.primary)
    async def clearer(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stage += 1
        if self.stage >= len(STAGES) - 1:
            button.disabled = True  # no more stages left
        await self.show(interaction, STAGES[self.stage])

    @discord.ui.button(label="Reveal", style=discord.ButtonStyle.success)
    async def reveal(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.finish()
        await self.show(interaction, 0)
        await interaction.followup.send(embed=discord.Embed(
            description=(
                f"Revealed by {interaction.user.mention}. "
                f"The answer was {describe(self.tank)}. No points awarded."
            ),
            color=discord.Color.orange(),
        ))

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        await super().on_error(interaction, error, item)  # logs it in the terminal
        text = "Something went wrong with that button."
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)


class TankBot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.games = {}  # channel ID -> active RevealView

    async def setup_hook(self):
        database.init_db()
        self.tree.copy_global_to(guild=TEST_GUILD)
        synced = await self.tree.sync(guild=TEST_GUILD)
        print(f"Synced {len(synced)} command(s) to the test server")


bot = TankBot()


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    view = bot.games.get(message.channel.id)
    if view is None:
        return

    if is_correct_guess(message.content, view.tank):
        await view.end_with_win(message)


@bot.tree.command(name="ping", description="Check that the bot is alive")
async def hello(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"Hello, {interaction.user.mention}! Tankguessr is online. 🪖"
    )


@bot.tree.command(name="pixelgame", description="Guess the tank from a pixelated image")
@app_commands.guild_only()
async def pixelgame(interaction: discord.Interaction):
    if interaction.channel_id in bot.games:
        await interaction.response.send_message(
            "A game is already running in this channel!", ephemeral=True
        )
        return

    await interaction.response.defer()

    try:
        tanks = load_tanks()
    except (FileNotFoundError, json.JSONDecodeError) as e:
        await interaction.followup.send("Couldn't read `tanks.json`. Check the console.")
        print(f"Error loading tanks.json: {e}")
        return

    if not tanks:
        await interaction.followup.send("No tanks with valid images found.")
        return

    tank = random.choice(tanks)
    print(f"Chosen tank: {tank['name']}")  # for testing; remove later

    view = RevealView(tank, interaction.channel)
    buffer = make_pixelated(view.image_path, STAGES[0])
    file = discord.File(buffer, filename=f"tank_{STAGES[0]}.png")
    view.message = await interaction.followup.send(
        content="**Which tank is this?** Type your guess in chat!",
        file=file,
        view=view,
    )
    view.start_timer()
    bot.games[interaction.channel_id] = view


@bot.tree.command(name="leaderboard", description="Show the top players in this server")
@app_commands.guild_only()
async def leaderboard(interaction: discord.Interaction):
    rows = database.get_leaderboard(interaction.guild_id, limit=10)
    if not rows:
        await interaction.response.send_message(
            "No scores yet. Start a round with `/pixelgame`!"
        )
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, (user_id, points, wins) in enumerate(rows):
        place = medals[i] if i < 3 else f"**{i + 1}.**"
        lines.append(f"{place} <@{user_id}> — **{points:,}** points ({wins} wins)")

    embed = discord.Embed(
        title="Leaderboard",
        description="\n".join(lines),
        color=discord.Color.gold(),
    )
    await interaction.response.send_message(embed=embed)


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error):
    # Print the full error in the terminal so you can still debug it
    traceback.print_exception(type(error), error, error.__traceback__)

    text = "Something went wrong. Please try again."
    if interaction.response.is_done():
        # We already used defer(), so this replaces the "thinking..." message
        message = await interaction.followup.send(text)
        await message.delete(delay=10)  # remove it after 10 seconds
    else:
        await interaction.response.send_message(text, ephemeral=True)


bot.run(TOKEN)