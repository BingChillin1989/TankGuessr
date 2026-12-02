import random
import time

from config import (
    IMAGE_DIR, MAX_SPEED_BONUS, ROUND_TIMEOUT, STAGE_POINTS, STAGES,
)
from tanks import is_correct_guess


class Game:
    """The rules of one round. Knows nothing about Discord."""

    def __init__(self, tank: dict):
        self.tank = tank
        self.image_path = IMAGE_DIR / random.choice(tank["images"])
        self.stage = 0
        self.started_at = None

    @property
    def blocks(self) -> int:
        """Pixelation level for the current stage."""
        return STAGES[self.stage]

    @property
    def is_last_stage(self) -> bool:
        return self.stage >= len(STAGES) - 1

    def start(self):
        self.started_at = time.monotonic()

    def elapsed(self) -> float:
        return time.monotonic() - self.started_at

    def advance(self):
        """Move to the next, clearer stage (does nothing at the last one)."""
        if not self.is_last_stage:
            self.stage += 1

    def check(self, guess: str) -> bool:
        return is_correct_guess(guess, self.tank)

    def points(self, elapsed: float) -> tuple[int, int]:
        """Return (stage_points, speed_bonus) for a correct guess."""
        base = STAGE_POINTS[self.stage]
        remaining = max(0.0, ROUND_TIMEOUT - elapsed)
        bonus = round(MAX_SPEED_BONUS * remaining / ROUND_TIMEOUT)
        return base, bonus