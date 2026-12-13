import io
from pathlib import Path

from PIL import Image
from functools import lru_cache
from config import DISPLAY_WIDTH

@lru_cache(maxsize=16)
def _load_base(image_path: Path) -> Image.Image:
    with Image.open(image_path) as img:
        img.draft("RGB", (DISPLAY_WIDTH, DISPLAY_WIDTH))   # JPEGs decode at a smaller size
        img = img.convert("RGB")
    ratio = DISPLAY_WIDTH / img.width
    return img.resize((DISPLAY_WIDTH, max(1, round(img.height * ratio))),
                      Image.Resampling.LANCZOS)

def make_pixelated(image_path: Path, blocks: int) -> io.BytesIO:
    """Return a PNG (in memory) pixelated to `blocks` blocks wide.
    blocks = 0 returns the full, unpixelated image."""
    img = Image.open(image_path).convert("RGB")

    ratio = DISPLAY_WIDTH / img.width
    new_size = (DISPLAY_WIDTH, max(1, round(img.height * ratio)))
    img = img.resize(new_size, Image.Resampling.LANCZOS)

    if blocks > 0:
        small_w = blocks
        small_h = max(1, round(blocks * img.height / img.width))
        small = img.resize((small_w, small_h), Image.Resampling.BOX)
        img = small.resize(img.size, Image.Resampling.NEAREST)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer