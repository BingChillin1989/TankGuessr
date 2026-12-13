import json
import re
import unicodedata
import discord

from pathlib import Path
from config import IMAGE_DIR, TANKS_FILE

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def list_image_files() -> list[str]:
    return [f.name for f in IMAGE_DIR.iterdir()
            if f.is_file() and f.suffix.lower() in IMAGE_EXTENSIONS]


def find_images(prefix: str, files: list[str] | None = None) -> list[str]:
    """All files named <prefix>.ext, <prefix> (1).ext, ... Pass `files` to avoid re-reading the folder."""
    wanted = normalize(prefix)
    found = []
    for name in (files if files is not None else list_image_files()):
        m = re.fullmatch(r"(.*?)(?:\s*\((\d+)\))?", Path(name).stem)
        if normalize(m.group(1)) == wanted:
            found.append((int(m.group(2) or 0), name))
    return [name for _, name in sorted(found)]


def load_tanks() -> list[dict]:
    """Read tanks.json and return only entries with at least one existing image."""
    with open(TANKS_FILE, encoding="utf-8") as f:
        tanks = json.load(f)

    files = list_image_files()
    valid = []
    for tank in tanks:
        names = tank.get("images") or tank.get("image") or []
        if isinstance(names, str):
            names = [names]  # a single filename becomes a one-item list

        # NEW: find images by prefix (or by the tank's name if nothing is listed)
        if tank.get("prefix") or not names:
            prefix = tank.get("prefix") or tank["name"]
            names = names + [n for n in find_images(prefix) if n not in names]

        existing = [n for n in names if (IMAGE_DIR / n).is_file()]

        for n in names:
            if n not in existing:
                print(f"Warning: image missing for {tank['name']}: {n}")

        if existing:
            tank["images"] = existing
            tank["_accepted"] = {normalize(n) for n in [tank["name"], *tank.get("aliases", [])]}
            valid.append(tank)
    return valid


_cache = {"stamp": None, "tanks": []}


def cached_tanks() -> list[dict]:
    """Same result as load_tanks(), but only re-reads when the JSON file
    or the images folder has changed since the last load."""
    stamp = (TANKS_FILE.stat().st_mtime_ns, IMAGE_DIR.stat().st_mtime_ns)
    if stamp != _cache["stamp"]:
        _cache["tanks"] = load_tanks()
        _cache["stamp"] = stamp
    return _cache["tanks"]

# Letters that don't decompose into base letter + accent
SPECIAL_CHARS = str.maketrans({
    "ß": "ss", "ø": "o", "æ": "ae", "œ": "oe",
    "ł": "l", "đ": "d", "ð": "d", "þ": "th",
})

SYMBOL_WORDS = {"*": "star", "+": "plus"}


def normalize(text: str) -> str:
    """Lowercase, remove accents, strip spaces/punctuation.
    'Königstiger' -> 'konigstiger', 'Mark V**' -> 'markvstarstar'."""
    for symbol, word in SYMBOL_WORDS.items():
        text = text.replace(symbol, word)
    text = text.casefold().translate(SPECIAL_CHARS)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "", text)


def is_correct_guess(guess: str, tank: dict) -> bool:
    guess = normalize(guess)
    if not guess:
        return False
    accepted = tank.get("_accepted")
    if accepted is None:
        accepted = {normalize(n) for n in [tank["name"], *tank.get("aliases", [])]}
    return guess in accepted


def primary_type(tank: dict) -> str | None:
    """The type shown to players: the first item in the list."""
    types = as_list(tank.get("type"))
    return types[0] if types else None


def describe(tank: dict) -> str:
    """Text like: **StuG III** (Germany), Assault Gun"""
    nation = " / ".join(as_list(tank.get("nation"))) or "Unknown"
    name = discord.utils.escape_markdown(tank["name"])
    text = f"**{name}** ({nation})"
    tank_type = primary_type(tank)
    if tank_type:
        text += f", {tank_type}"
    return text


def as_list(value) -> list[str]:
    """Turn None, 'USSR', or ['USA', 'Germany'] into a list."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return list(value)


def filter_tanks(tanks: list[dict], nation: str | None = None,
                 tank_type: str | None = None, era: str | None = None) -> list[dict]:
    """Keep tanks matching every filter given. None or '' means 'any'."""
    def has(tank, field, wanted):
        return normalize(wanted) in {normalize(v) for v in as_list(tank.get(field))}

    return [
        t for t in tanks
        if (not nation or has(t, "nation", nation))
        and (not tank_type or has(t, "type", tank_type))
        and (not era or has(t, "era", era))
    ]


def all_values(tanks: list[dict], field: str) -> list[str]:
    """Every distinct nation/type in the list, for menus and autocomplete."""
    return sorted({v for t in tanks for v in as_list(t.get(field))})