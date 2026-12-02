import json
import re

from config import IMAGE_DIR, TANKS_FILE


def load_tanks() -> list[dict]:
    """Read tanks.json and return only entries with at least one existing image."""
    with open(TANKS_FILE, encoding="utf-8") as f:
        tanks = json.load(f)

    valid = []
    for tank in tanks:
        names = tank.get("images") or tank.get("image") or []
        if isinstance(names, str):
            names = [names]  # a single filename becomes a one-item list
        existing = [n for n in names if (IMAGE_DIR / n).is_file()]

        for n in names:
            if n not in existing:
                print(f"Warning: image missing for {tank['name']}: {n}")

        if existing:
            tank["images"] = existing
            valid.append(tank)
    return valid


def normalize(text: str) -> str:
    """Lowercase and strip spaces/punctuation: 'T-34/85' -> 't3485'."""
    return re.sub(r"[\W_]+", "", text.lower())


def is_correct_guess(guess: str, tank: dict) -> bool:
    """True if the guess matches the tank's name or any alias."""
    guess = normalize(guess)
    if not guess:
        return False
    accepted = [tank["name"]] + tank.get("aliases", [])
    return guess in {normalize(name) for name in accepted}


def describe(tank: dict) -> str:
    """Text like: **KV-1** (USSR)"""
    return f"**{tank['name']}** ({tank.get('nation', 'Unknown')})"