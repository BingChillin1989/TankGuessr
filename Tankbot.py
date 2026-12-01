import os
import discord
from discord import app_commands
from dotenv import load_dotenv

# Load the token from the .env file
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

if TOKEN is None:
    raise RuntimeError("DISCORD_TOKEN not found. Check your .env file.")

# Intents tell Discord which events the bot wants to receive.
# Default is enough for slash commands.
intents = discord.Intents.default()


class TankBot(discord.Client):
    def __init__(self):
        super().__init__(intents=intents)
        # The command tree holds all of the bot's slash commands
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        # Runs once at startup: registers slash commands with Discord
        await self.tree.sync()


bot = TankBot()


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


@bot.tree.command(name="ping", description="Check that the bot is alive")
async def hello(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"Hello, {interaction.user.mention}! Tankguessr is online. 🪖"
    )


bot.run(TOKEN)