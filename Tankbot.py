import io
import os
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

IMAGE_DIR = Path("images")
DISPLAY_WIDTH = 640  # all images are scaled to this width

intents = discord.Intents.default()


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


bot.run(TOKEN)