import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

if TOKEN is None:
    raise RuntimeError("DISCORD_TOKEN not found. Check your .env file.")

BASE_DIR = Path(__file__).resolve().parent
TANKS_FILE = BASE_DIR / "tanklist.json"
IMAGE_DIR = BASE_DIR / "images"
DB_PATH = BASE_DIR / "scores.db"

DISPLAY_WIDTH = 640  # all images are scaled to this width
STAGES = [48, 64, 96, 128, 192]
ROUND_TIMEOUT = 120          # seconds a round lasts
WARNING_TIMES = [30, 10]    # post a warning when this many seconds are left
STAGE_POINTS = [50, 40, 30, 20, 10]
MAX_SPEED_BONUS = 30

AUTOPLAY_DELAY = 4      # seconds between a round ending and the next one starting
AUTOPLAY_MAX_IDLE = 2   # stop autoplay after this many unanswered rounds in a row

if len(STAGES) != len(STAGE_POINTS):
    raise RuntimeError("STAGES and STAGE_POINTS must have the same length.")