"""The content calendar (calendar/posts.yaml): what goes out, where and when.

Each post:
  id: 2026-12-28-1200
  at: "2026-12-28T12:00:00-06:00"     # Honduras time
  approved: false                      # nothing publishes until this is true
  title: Carrusel Tenis Adidas
  codes: [SS31, SS32]                  # product codes, for measurement
  caption: |                           # [ENLACE] becomes the WhatsApp link (FB) or "enlace en la bio" (IG)
    ...
  feed: [media/.../00_portada.jpg, ...]          # 4:5 images, carousel order
  feed_facebook: [...]                 # optional, when Facebook needs a different set (max 10)
  stories: [media/.../historia_00_portada.jpg]
  platforms: [facebook, instagram]     # optional, default both
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import yaml

from .facebook import FB_MAX_PHOTOS
from .instagram import IG_MAX_CAPTION, IG_MAX_CAROUSEL, IG_MAX_HASHTAGS

CODE_RE = re.compile(r"SS\d{2,3}")
PLATFORMS = ("facebook", "instagram")


@dataclass
class Post:
    id: str
    at: datetime
    approved: bool
    title: str
    caption: str
    feed: list[Path]
    stories: list[Path]
    codes: list[str] = field(default_factory=list)
    feed_facebook: list[Path] | None = None
    platforms: tuple[str, ...] = PLATFORMS

    def targets(self) -> list[str]:
        out = []
        for p in self.platforms:
            short = "fb" if p == "facebook" else "ig"
            if self.feed:
                out.append(f"{short}_feed")
            out.extend(f"{short}_story_{i}" for i in range(len(self.stories)))
        return out


@dataclass
class Calendar:
    posts: list[Post]
    hashtags: str
    sold: set[str]
    root: Path
    story_text: str = ""

    @classmethod
    def load(cls, path: Path) -> "Calendar":
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        root = path.parent.parent if path.parent.name == "calendar" else path.parent
        sold = {str(c).upper() for c in (raw.get("sold") or [])}
        posts = [_parse_post(p, root) for p in raw.get("posts") or []]
        return cls(posts=sorted(posts, key=lambda p: p.at), hashtags=raw.get("hashtags", "").strip(),
                   sold=sold, root=root, story_text=str(raw.get("story_text") or "").strip())

    # Sold one-of-a-kind items come out of every post that hasn't gone out yet.
    def without_sold(self, images: list[Path]) -> list[Path]:
        return [p for p in images if not (set(CODE_RE.findall(p.name)) & self.sold)]

    def is_sold_out(self, post: Post) -> bool:
        return bool(post.codes) and set(post.codes) <= self.sold

    def feed_for(self, post: Post, platform: str) -> list[Path]:
        imgs = post.feed_facebook if platform == "facebook" and post.feed_facebook else post.feed
        return self.without_sold(imgs)

    def stories_for(self, post: Post) -> list[Path]:
        return self.without_sold(post.stories)


def _parse_post(p: dict, root: Path) -> Post:
    at = datetime.fromisoformat(str(p["at"]))
    if at.tzinfo is None:
        raise ValueError(f"post {p.get('id')}: 'at' needs a time zone, e.g. -06:00")
    fb = p.get("feed_facebook")
    return Post(
        id=str(p["id"]), at=at, approved=bool(p.get("approved", False)),
        title=str(p.get("title", "")), caption=str(p.get("caption", "")).strip(),
        feed=[root / f for f in p.get("feed") or []],
        stories=[root / f for f in p.get("stories") or []],
        codes=[str(c).upper() for c in p.get("codes") or []],
        feed_facebook=[root / f for f in fb] if fb else None,
        platforms=tuple(p.get("platforms") or PLATFORMS),
    )


def wa_link(number: str, code: str | None = None) -> str:
    if not code:
        return f"https://wa.me/{number}"
    return f"https://wa.me/{number}?text=" + quote(f"Hola, me interesa el código {code}", safe="")


def render_caption(post: Post, platform: str, hashtags: str, whatsapp_number: str) -> str:
    text = post.caption
    code = post.codes[0] if len(post.codes) == 1 else None
    if platform == "facebook":
        text = text.replace("[ENLACE]", wa_link(whatsapp_number, code))
    else:
        text = text.replace("[ENLACE]", "enlace en la bio")
    if hashtags:
        text = f"{text}\n\n{hashtags}"
    return text.strip()


def validate(cal: Calendar, whatsapp_number: str = "50494819120") -> list[str]:
    """Returns a list of problems; empty means the calendar is ready."""
    from PIL import Image

    problems: list[str] = []
    seen: set[str] = set()
    for post in cal.posts:
        tag = f"{post.id}"
        if post.id in seen:
            problems.append(f"{tag}: duplicate id")
        seen.add(post.id)
        for plat in post.platforms:
            if plat not in PLATFORMS:
                problems.append(f"{tag}: unknown platform {plat}")
        if not post.feed and not post.stories:
            problems.append(f"{tag}: no images")
        if post.feed and not post.caption:
            problems.append(f"{tag}: feed post without caption")
        if "facebook" in post.platforms and len(cal.feed_for(post, "facebook")) > FB_MAX_PHOTOS:
            problems.append(f"{tag}: Facebook takes {FB_MAX_PHOTOS} photos max; add feed_facebook")
        if "instagram" in post.platforms:
            if len(cal.feed_for(post, "instagram")) > IG_MAX_CAROUSEL:
                problems.append(f"{tag}: Instagram carousel takes {IG_MAX_CAROUSEL} max")
            cap = render_caption(post, "instagram", cal.hashtags, whatsapp_number)
            if len(cap) > IG_MAX_CAPTION:
                problems.append(f"{tag}: Instagram caption over {IG_MAX_CAPTION} characters")
            if cap.count("#") > IG_MAX_HASHTAGS:
                problems.append(f"{tag}: more than {IG_MAX_HASHTAGS} hashtags")
        for img, want in [(i, (4, 5)) for i in post.feed + (post.feed_facebook or [])] + \
                         [(i, (9, 16)) for i in post.stories]:
            if not img.exists():
                problems.append(f"{tag}: missing file {img.relative_to(cal.root)}")
                continue
            with Image.open(img) as im:
                if im.format != "JPEG":
                    problems.append(f"{tag}: {img.name} must be JPEG")
                w, h = im.size
                if abs(w / h - want[0] / want[1]) > 0.02:
                    problems.append(f"{tag}: {img.name} is {w}x{h}, expected {want[0]}:{want[1]}")
    return problems
