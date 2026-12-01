import io
import os
import json
from pathlib import Path

import discord
from discord import app_commands
from dotenv import load_dotenv
from PIL import Image

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

if TOKEN is None:
    raise RuntimeError("DISCORD_TOKEN not found. Check your .env file.")

TEST_GUILD = discord.Object(id=761617119984353360)  # <-- your server ID
TANKS_FILE = Path("tanks.json")
IMAGE_DIR = Path("images")
DISPLAY_WIDTH = 640  # all images are scaled to this width
STAGES = [48, 64, 96, 128, 192]

intents = discord.Intents.default()



def load_tanks() -> list[dict]:
    """Read tanks.json and return only entries whose image file exists."""
    with open(TANKS_FILE, encoding="utf-8") as f:
        tanks = json.load(f)

    valid = []
    for tank in tanks:
        if (IMAGE_DIR / tank["image"]).exists():
            valid.append(tank)
        else:
            print(f"Warning: image missing for {tank['name']}: {tank['image']}")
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

class RevealView(discord.ui.View):
    def __init__(self, tank: dict):
        super().__init__(timeout=180)
        self.tank = tank
        self.image_path = IMAGE_DIR / tank["image"]
        self.stage = 0
        self.message = None

    async def show(self, interaction: discord.Interaction, blocks: int):
        """Swap the message's image for a new pixelation level."""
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
        for child in self.children:
            child.disabled = True
        self.stop()
        await self.show(
            interaction, 0,
            content=f"It was the **{self.tank['name']}** ({self.tank['nation']})!"
        )

    async def on_timeout(self):
        # Grey out the buttons when time runs out
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass

class TankBot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        self.tree.copy_global_to(guild=TEST_GUILD)
        synced = await self.tree.sync(guild=TEST_GUILD)
        print(f"Synced {len(synced)} command(s) to the test server")


bot = TankBot()


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


@bot.tree.command(name="ping", description="Check that the bot is alive")
async def hello(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"Hello, {interaction.user.mention}! Tankguessr is online. 🪖"
    )

@bot.tree.command(name="pixeltest", description="Test pixelation on the sample tank")
@app_commands.describe(blocks="Blocks across the image (smaller = blockier). 0 = full image")
async def pixeltest(
    interaction: discord.Interaction,
    blocks: app_commands.Range[int, 0, 200] = 8,
):
    # Image work can take a moment, so tell Discord "I'm working on it"
    await interaction.response.defer()

    image_path = IMAGE_DIR / "IS-7.jpg"
    if not image_path.exists():
        await interaction.followup.send(f"Couldn't find `{image_path}`.")
        return

    buffer = make_pixelated(image_path, blocks)
    file = discord.File(buffer, filename="tank.png")
    await interaction.followup.send(file=file)

@bot.tree.command(name="pixelgame", description="Guess the tank from a pixelated image")
async def pixelgame(interaction: discord.Interaction):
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

    view = RevealView(tank)
    buffer = make_pixelated(view.image_path, STAGES[0])
    file = discord.File(buffer, filename=f"tank_{STAGES[0]}.png")
    view.message = await interaction.followup.send(
        content="**Which tank is this?**", file=file, view=view
    )

bot.run(TOKEN)