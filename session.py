import asyncio

import discord

import database
from blur import make_pixelated
from config import AUTOPLAY_DELAY, ROUND_TIMEOUT, WARNING_TIMES
from game import Game
from tanks import describe
from buttons import RevealView


class GameSession:
    """One running round in one channel: messages, timer, and ending."""

    def __init__(self, game: Game, channel, bot, on_end):
        self.game = game
        self.channel = channel
        self.bot = bot          # gives access to bot.games and bot.autoplay
        self.on_end = on_end    # async callback(session, timed_out) run after a round
        self.message = None
        self.timer_task = None
        self.finished = False
        self.filters = {}
        self.view = RevealView(self)  # created last: it reads self.autoplay_on

    @property
    def autoplay_on(self) -> bool:
        return self.channel.id in self.bot.autoplay

    # ----- starting and ending -----

    async def start(self, interaction: discord.Interaction | None = None):
        """Send the first image. Uses the command's reply if there is one,
        otherwise posts straight to the channel (autoplay)."""
        buffer = await asyncio.to_thread(make_pixelated, self.game.image_path, self.game.blocks)
        file = discord.File(buffer, filename=f"tank_{self.game.blocks}.png")
        kwargs = dict(
            content="**Which tank is this?** Type your guess in chat!",
            file=file,
            view=self.view,
        )
        if interaction is not None:
            self.message = await interaction.followup.send(**kwargs)
        else:
            self.message = await self.channel.send(**kwargs)

        if self.finished:  # someone pressed Reveal before we got here
            return
        self.game.start()
        self.timer_task = asyncio.create_task(self._run_timer())
        self.bot.games[self.channel.id] = self
        database.add_appearance(self.channel.guild.id, self.game.tank["name"])

    def finish(self) -> bool:
        """End the round. Returns False if it had already ended."""
        if self.finished:
            return False
        self.finished = True
        if self.bot.games.get(self.channel.id) is self:
            del self.bot.games[self.channel.id]
        self.view.stop()
        for child in self.view.children:
            child.disabled = True
        # Cancel the countdown, unless we're being called from the countdown itself
        if self.timer_task and self.timer_task is not asyncio.current_task():
            self.timer_task.cancel()
        return True

    # ----- timer -----

    async def _run_timer(self):
        remaining = ROUND_TIMEOUT
        for warn_at in sorted(WARNING_TIMES, reverse=True):
            if warn_at >= ROUND_TIMEOUT:
                continue
            await asyncio.sleep(remaining - warn_at)
            remaining = warn_at
            await self.safe_send(embed=discord.Embed(
                description=f"{warn_at} seconds left",
                color=discord.Color.dark_grey(),
            ))
        await asyncio.sleep(remaining)
        await self.time_up()

    # ----- helpers -----

    async def safe_send(self, **kwargs):
        """Send a message to the channel, ignoring Discord errors."""
        try:
            await self.channel.send(**kwargs)
        except discord.HTTPException:
            pass

    async def show(self, interaction: discord.Interaction, blocks: int):
        """Swap the image on the message the button was pressed on."""
        buffer = await asyncio.to_thread(make_pixelated, self.game.image_path, blocks)
        file = discord.File(buffer, filename=f"tank_{blocks}.png")
        await interaction.response.edit_message(attachments=[file], view=self.view)

    async def show_full_image(self):
        """Edit the original message to show the full image and greyed buttons."""
        if not self.message:
            return
        buffer = await asyncio.to_thread(make_pixelated, self.game.image_path, 0)
        file = discord.File(buffer, filename="tank_full.png")
        try:
            await self.message.edit(attachments=[file], view=self.view)
        except discord.HTTPException:
            pass

    # ----- things that can happen in a round -----

    async def advance(self, interaction: discord.Interaction):
        """'Clearer' button."""
        if self.finished:
            await interaction.response.defer()
            return
        self.game.advance()
        if self.game.is_last_stage:
            self.view.clearer.disabled = True
        await self.show(interaction, self.game.blocks)

    async def toggle_autoplay(self, interaction: discord.Interaction):
        """'Autoplay' / 'Stop Autoplay' button."""
        if self.finished:
            await interaction.response.defer()
            return

        if self.autoplay_on:
            del self.bot.autoplay[self.channel.id]
            text = (f"Autoplay stopped by {interaction.user.mention}. "
                    "No new round will start after this one.")
            color = discord.Color.red()
        else:
            self.bot.autoplay[self.channel.id] = 0
            text = (f"Autoplay started by {interaction.user.mention}. "
                    f"A new tank appears {AUTOPLAY_DELAY} seconds after each round.")
            color = discord.Color.blurple()

        self.view.update_autoplay_button(self.autoplay_on)
        await interaction.response.edit_message(view=self.view)
        await interaction.followup.send(
            embed=discord.Embed(description=text, color=color)
        )

    async def reveal(self, interaction: discord.Interaction):
        """'Reveal' button: ends the round with no points."""
        if not self.finish():
            await interaction.response.defer()
            return
        await self.show(interaction, 0)
        await interaction.followup.send(embed=discord.Embed(
            description=(
                f"Revealed by {interaction.user.mention}. "
                f"The answer was {describe(self.game.tank)}. No points awarded."
            ),
            color=discord.Color.orange(),
        ))
        await self.on_end(self, False)

    async def time_up(self):
        if not self.finish():
            return
        await self.show_full_image()
        await self.safe_send(embed=discord.Embed(
            description=f"Time's up! The answer was {describe(self.game.tank)}.",
            color=discord.Color.red(),
        ))
        await self.on_end(self, True)

    async def win(self, message: discord.Message):
        """Someone typed the right answer."""
        elapsed = self.game.elapsed()
        if not self.finish():  # runs before any await, so only one winner is possible
            return

        base, bonus = self.game.points(elapsed)
        earned = base + bonus
        guild_id, user_id = message.guild.id, message.author.id

        database.add_win(guild_id, user_id, earned, elapsed, self.game.tank["name"])
        points, rank, gap = database.get_standing(guild_id, user_id)

        if gap is None:
            standing = f"Rank **#{rank}**, you're in the lead!"
        else:
            standing = f"Rank **#{rank}** ({gap:,} to next rank)"

        embed = discord.Embed(
            description=(
                f"Correct {message.author.mention}! "
                f"The answer was {describe(self.game.tank)}.\n\n"
                f"Guessed in **{elapsed:.1f} seconds**\n"
                f"Points earned: **+{earned}** "
                f"(image stage {base} + speed bonus {bonus})\n"
                f"Your total points: **{points:,}**\n"
                f"{standing}"
            ),
            color=discord.Color.green(),
        )

        await self.show_full_image()
        try:
            await message.reply(embed=embed)
        except discord.HTTPException:       # message deleted, or no reply permission
            await self.safe_send(embed=embed)
        await self.on_end(self, False)