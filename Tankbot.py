import traceback

import discord
from discord import app_commands
from discord.ext import commands
from tanks import cached_tanks

import config
import database

intents = discord.Intents.default()
intents.message_content = True  # needed to read guesses

EXTENSIONS = ["cogs.ping", "cogs.play", "cogs.scores", "cogs.inspect", "cogs.tanklist", "cogs.admin"]


class TankBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=commands.when_mentioned,  # we only use slash commands
            intents=intents,
            help_command=None,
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
            print(f"Tank list not loaded: {e}")

    async def on_guild_remove(self, guild: discord.Guild):database.delete_guild(guild.id)


bot = TankBot()
@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error):
    if isinstance(error, app_commands.CommandOnCooldown):
        text = f"Slow down! Try again in {error.retry_after:.0f}s."
    else:
        # Print the full error in the terminal so you can still debug it
        traceback.print_exception(type(error), error, error.__traceback__)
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
    bot.run(config.TOKEN)