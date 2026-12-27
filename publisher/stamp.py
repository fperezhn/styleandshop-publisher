"""Prints the WhatsApp contact on story images (Meta's API can't add tappable link stickers)."""
from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans-Bold.ttf"
OUT_DIR = Path(tempfile.gettempdir()) / "publisher-stamped"


def stamp_story(path: Path, text: str) -> Path:
    """Returns a copy of the story with `text` on a dark pill near the bottom (same file name)."""
    if not text:
        return path
    key = hashlib.sha256(path.read_bytes() + text.encode()).hexdigest()[:12]
    out = OUT_DIR / key / path.name
    if out.exists():
        return out
    with Image.open(path) as src:
        im = src.convert("RGB")
    w, h = im.size
    font = ImageFont.truetype(str(FONT), max(22, int(w * 0.031)))
    draw = ImageDraw.Draw(im, "RGBA")
    tw = draw.textlength(text, font=font)
    while tw > w * 0.9 and font.size > 18:
        font = ImageFont.truetype(str(FONT), font.size - 2)
        tw = draw.textlength(text, font=font)
    pad_x, pad_y = int(font.size * 0.9), int(font.size * 0.55)
    # Below the existing "Escríbenos por WhatsApp" button, above Instagram's reply bar.
    cy = int(h * 0.925)
    box = (int((w - tw) / 2 - pad_x), cy - font.size // 2 - pad_y,
           int((w + tw) / 2 + pad_x), cy + font.size // 2 + pad_y)
    draw.rounded_rectangle(box, radius=(box[3] - box[1]) // 2, fill=(10, 40, 28, 225))
    draw.text((w / 2, cy), text, font=font, fill=(255, 255, 255, 255), anchor="mm")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=92)
    return out
