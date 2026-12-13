import asyncio
import json
import random
import logging
log = logging.getLogger(__name__)

import discord
from discord import app_commands
from discord.ext import commands

from typing import Optional
from config import AUTOPLAY_DELAY, AUTOPLAY_MAX_IDLE
from game import Game
from session import GameSession
from tanks import filter_tanks, all_values, normalize, cached_tanks


class Play(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        
        if message.author.bot or message.guild is None or len(message.content) > 100:
            return

        session = self.bot.games.get(message.channel.id)
        if session is None or session.finished:
            return

        if session.game.check(message.content):
            await session.win(message)

    @staticmethod
    def describe_filters(filters: dict) -> str:
        parts = [f"{k}: {v}" for k, v in filters.items() if v]
        return ", ".join(parts) if parts else "all tanks"

    async def start_round(self, channel, interaction=None, filters=None) -> bool:
        """Pick a tank and start a round. Used by /tank and by autoplay."""
        filters = filters or {}

        async def say(text):
            if interaction is not None:
                await interaction.followup.send(text)
            else:
                await channel.send(text)

        try:
            tanks = cached_tanks()
        except (FileNotFoundError, json.JSONDecodeError) as e:
            log.error("Error loading tanklist.json: %s", e)
            await say("Couldn't read `tanklist.json`. Check the console.")
            self.bot.autoplay.pop(channel.id, None)
            return False

        tanks = filter_tanks(
            tanks,
            nation=filters.get("nation"),
            tank_type=filters.get("type"),
            era=filters.get("era"),
        )

        if not tanks:
            await say(f"No tanks found for **{self.describe_filters(filters)}**.")
            self.bot.autoplay.pop(channel.id, None)
            return False

        chosen = random.choice(tanks)
        session = GameSession(Game(chosen), channel, self.bot, self.on_round_end)
        session.filters = filters   # remembered so autoplay keeps the same mode
        await session.start(interaction)
        return True

    async def on_round_end(self, session: GameSession, timed_out: bool):
        """Called after every round. Starts the next one if autoplay is on."""
        channel = session.channel
        autoplay = self.bot.autoplay

        if channel.id not in autoplay:
            return

        if timed_out:
            autoplay[channel.id] += 1
            if autoplay[channel.id] >= AUTOPLAY_MAX_IDLE:
                del autoplay[channel.id]
                await channel.send(embed=discord.Embed(
                    description=(
                        f"Autoplay stopped: nobody answered {AUTOPLAY_MAX_IDLE} "
                        "rounds in a row. Press **Autoplay** to start it again."
                    ),
                    color=discord.Color.red(),
                ))
                return
        else:
            autoplay[channel.id] = 0

        await asyncio.sleep(AUTOPLAY_DELAY)

        # Things may have changed during the wait
        if channel.id not in autoplay or channel.id in self.bot.games:
            return
        try:
            await self.start_round(channel, filters=session.filters)
        except discord.HTTPException:       # lost access to the channel
            autoplay.pop(channel.id, None)

    async def _suggest(self, field: str, current: str):
        try:
            values = all_values(cached_tanks(), field)
        except (FileNotFoundError, json.JSONDecodeError):
            return []
        wanted = normalize(current)
        return [
            app_commands.Choice(name=v, value=v)
            for v in values if wanted in normalize(v)
        ][:25]   # Discord allows at most 25 suggestions

    @app_commands.command(name="tank", description="Guess the tank from a pixelated image")
    @app_commands.describe(
        nation="Only tanks from this nation, e.g. Germany",
        era="Only tanks from this era, e.g. WW2",
        tank_type="Only this type, e.g. Heavy Tank",
    )
    @app_commands.rename(tank_type="type")
    @app_commands.guild_only()
    async def tank(self, interaction: discord.Interaction,
                   nation: Optional[str] = None,
                   era: Optional[str] = None,
                   tank_type: Optional[str] = None):
        needed = ("send_messages", "embed_links", "attach_files", "read_message_history")
        missing = [p for p in needed if not getattr(interaction.app_permissions, p)]
        if missing:
            await interaction.response.send_message(
                "I'm missing permissions in this channel: " + ", ".join(missing),
                ephemeral=True)
            return
        if interaction.channel_id in self.bot.games:
            await interaction.response.send_message(
                "A game is already running in this channel!", ephemeral=True
            )
            return

        await interaction.response.defer()
        filters = {"nation": nation, "era": era, "type": tank_type}
        await self.start_round(interaction.channel, interaction, filters)

    @tank.autocomplete("nation")
    async def nation_autocomplete(self, interaction: discord.Interaction, current: str):
        return await self._suggest("nation", current)

    @tank.autocomplete("era")
    async def era_autocomplete(self, interaction: discord.Interaction, current: str):
        return await self._suggest("era", current)

    @tank.autocomplete("tank_type")
    async def type_autocomplete(self, interaction: discord.Interaction, current: str):
        return await self._suggest("type", current)


async def setup(bot):
    await bot.add_cog(Play(bot))