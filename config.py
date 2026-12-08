import os
from pathlib import Path

import discord
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

if TOKEN is None:
    raise RuntimeError("DISCORD_TOKEN not found. Check your .env file.")

TEST_GUILD = discord.Object(id=761617119984353360)

TANKS_FILE = Path("tanklist.json")
IMAGE_DIR = Path("images")
DISPLAY_WIDTH = 640  # all images are scaled to this width
STAGES = [48, 64, 96, 128, 192]

ROUND_TIMEOUT = 120          # seconds a round lasts
WARNING_TIMES = [30, 10]    # post a warning when this many seconds are left

# One score per stage (must be the same length as STAGES)
STAGE_POINTS = [50, 40, 30, 20, 10]
MAX_SPEED_BONUS = 30

AUTOPLAY_DELAY = 4      # seconds between a round ending and the next one starting
AUTOPLAY_MAX_IDLE = 2   # stop autoplay after this many unanswered rounds in a row

if len(STAGES) != len(STAGE_POINTS):
    raise RuntimeError("STAGES and STAGE_POINTS must have the same length.")