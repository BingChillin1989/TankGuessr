import logging

import discord
from discord import app_commands
from discord.ext import commands

import config
import database
from tanks import cached_tanks

log = logging.getLogger(__name__)

intents = discord.Intents.default()
intents.message_content = True  # needed to read guesses

EXTENSIONS = [
    "cogs.ping", "cogs.play", "cogs.scores",
    "cogs.inspect", "cogs.tanklist", "cogs.admin",
]


class TankBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=commands.when_mentioned,  # slash commands only
            intents=intents,
            help_command=None,
            max_messages=None,  # the message cache is never used; saves RAM
        )
        self.games = {}     # channel ID -> active GameSession
        self.autoplay = {}  # channel ID -> unanswered rounds in a row

    async def setup_hook(self):
        database.init_db()
        for ext in EXTENSIONS:
            await self.load_extension(ext)
        try:
            cached_tanks()
        except (FileNotFoundError, ValueError) as e:
            log.error("Tank list not loaded: %s", e)

    async def on_ready(self):
        log.info("Logged in as %s (ID: %s)", self.user, self.user.id)

    async def on_guild_remove(self, guild: discord.Guild):
        database.delete_guild(guild.id)


bot = TankBot()


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.CommandOnCooldown):
        text = f"Slow down! Try again in {error.retry_after:.0f}s."
    else:
        log.error("Command error", exc_info=error)
        text = "Something went wrong. Please try again."

    try:
        if interaction.response.is_done():
            message = await interaction.followup.send(text)
            await message.delete(delay=10)
        else:
            await interaction.response.send_message(text, ephemeral=True)
    except discord.NotFound:
        pass   # the interaction expired, so there's nobody to reply to


if __name__ == "__main__":
    bot.run(config.TOKEN, root_logger=True)