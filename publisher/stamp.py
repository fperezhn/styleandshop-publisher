"""Adds product codes and the WhatsApp number to images at publish time.

Meta's API can't add tappable link stickers to stories, so the number is printed.
- Product story: the gold button becomes "Código SSxx", with "WhatsApp +504 ..." below it.
- Carousel cover (feed and story): each product tile gets its code; the story's button
  becomes the WhatsApp number.
- Product feed image: the small code under the title becomes a large gold "Código SSxx".
"""
from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans-Bold.ttf"
OUT_DIR = Path(tempfile.gettempdir()) / "publisher-stamped"
GOLD = (232, 196, 110)
DARK = (12, 62, 42)
CODE_RE = re.compile(r"SS\d{2,3}")


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


def _out(path: Path, salt: str) -> Path:
    key = hashlib.sha256(path.read_bytes() + salt.encode()).hexdigest()[:12]
    return OUT_DIR / key / path.name


def _pill(draw, cx, cy, text, size, fill, color, max_w):
    font = _font(size)
    while draw.textlength(text, font=font) > max_w - 2 * size and font.size > 18:
        font = _font(font.size - 2)
    tw = draw.textlength(text, font=font)
    px, py = int(font.size * 0.9), int(font.size * 0.5)
    box = (int(cx - tw / 2 - px), int(cy - font.size / 2 - py), int(cx + tw / 2 + px), int(cy + font.size / 2 + py))
    draw.rounded_rectangle(box, radius=(box[3] - box[1]) // 2, fill=fill)
    draw.text((cx, cy), text, font=font, fill=color, anchor="mm")
    return box


def find_button(im: Image.Image) -> tuple[int, int, int, int] | None:
    """Bounding box of the gold pill button in the lower half (ignores thin gold sparkles)."""
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    h = a.shape[0]
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    gold = (r > 200) & (g > 165) & (b < 150) & (r - b > 80)
    silver = (abs(r - 226) < 9) & (abs(g - 232) < 9) & (abs(b - 245) < 9)  # "Noche plateada" look
    gold |= silver
    gold[: h // 2] = False
    rows = np.where(gold.sum(axis=1) > 150)[0]
    if rows.size == 0:
        return None
    # The button is the lowest band of matching rows at least 30 px tall.
    runs = np.split(rows, np.where(np.diff(rows) > 3)[0] + 1)
    runs = [r for r in runs if r[-1] - r[0] >= 30]
    if not runs:
        return None
    y0, y1 = runs[-1][0], runs[-1][-1]
    cols = np.where(gold[y0:y1 + 1].sum(axis=0) > (y1 - y0) * 0.5)[0]
    if cols.size == 0:
        return None
    return int(cols.min()), int(y0), int(cols.max()), int(y1)


def find_tiles(im: Image.Image) -> list[tuple[int, int, int, int]]:
    """Product tiles on a carousel cover: near-white rounded boxes 320 px wide."""
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    white = a.min(axis=2) > 222
    w = a.shape[1]
    tiles = []
    for cx in (40, 210, 380, 550, 720):
        col = white[:, cx + 10]
        y = 0
        while y < len(col):
            if col[y]:
                start = y
                while y < len(col) and col[y]:
                    y += 1
                mid = (start + y) // 2
                if y - start > 150 and not white[mid, cx - 8] and not white[mid, min(cx + 328, w - 1)]:
                    tiles.append((cx, start, cx + 320, y))
            y += 1
    return sorted(tiles, key=lambda t: (t[1] // 50, t[0]))


def _label_tiles(im, draw, codes) -> bool:
    tiles = find_tiles(im)
    if not tiles or len(tiles) != min(6, len(codes)):
        return False
    for (x0, y0, x1, y1), code in zip(tiles, codes):
        _pill(draw, (x0 + x1) // 2, y1 - 30, code, 26, DARK + (235,), (255, 255, 255), x1 - x0)
    return True


def stamp_story(path: Path, whatsapp_text: str, codes: list[str] | None = None) -> Path:
    if not whatsapp_text:
        return path
    out = _out(path, whatsapp_text + ",".join(codes or []))
    if out.exists():
        return out
    with Image.open(path) as src:
        im = src.convert("RGB")
    w, h = im.size
    draw = ImageDraw.Draw(im, "RGBA")
    own = CODE_RE.findall(path.name)
    button = find_button(im)
    if own:
        text, below = f"Código {own[0]}", whatsapp_text
    else:  # carousel cover story
        _label_tiles(im, draw, codes or [])
        text, below = whatsapp_text, None
    if button:
        x0, y0, x1, y1 = button
        cy = (y0 + y1) // 2
        # Cover the old button completely, then draw the new one in its place.
        fill = im.getpixel((x0 + 12, cy))  # keep the look's button colour (gold or silver)
        ink = (28, 46, 96) if fill[2] > fill[0] else DARK
        draw.rounded_rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), radius=(y1 - y0) // 2 + 4, fill=fill)
        box = _pill(draw, (x0 + x1) // 2, cy, text, 38, fill, ink, w * 0.9)
        next_y = max(y1, box[3]) + 70
    else:
        _pill(draw, w // 2, int(h * 0.86), text, 40, GOLD, DARK, w * 0.9)
        next_y = int(h * 0.86) + 85
    if below:
        _pill(draw, w // 2, min(next_y, int(h * 0.93)), below, 34, DARK + (235,), (255, 255, 255), w * 0.9)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=92)
    return out


def stamp_feed(path: Path, codes: list[str] | None = None) -> Path:
    own = CODE_RE.findall(path.name)
    is_cover = "portada" in path.name
    if not own and not is_cover:
        return path  # greetings and other images stay as they are
    out = _out(path, "feed" + ",".join(codes or []))
    if out.exists():
        return out
    with Image.open(path) as src:
        im = src.convert("RGB")
    draw = ImageDraw.Draw(im, "RGBA")
    if own:
        font = _font(34)
        text = f"Código {own[0]}"
        tw = draw.textlength(text, font=font)
        box = (34, 98, int(34 + tw + 40), 152)
        draw.rounded_rectangle(box, radius=27, fill=GOLD)
        draw.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, font=font, fill=DARK, anchor="mm")
    elif not _label_tiles(im, draw, codes or []):
        return path
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=92)
    return out
