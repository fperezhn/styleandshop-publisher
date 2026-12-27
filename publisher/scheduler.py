"""Publishes every approved post whose time has come, once per target."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from .calendar import CODE_RE, Calendar, Post, render_caption
from .facebook import FacebookPage
from .graph import GraphError
from .instagram import InstagramAccount
from .media_host import MediaHost
from .stamp import stamp_feed, stamp_story
from .state import State

log = logging.getLogger("publisher")

# A post that couldn't go out within this window is marked missed instead of going out late
# (a Christmas greeting on the 27th does more harm than good).
DEFAULT_GRACE = timedelta(hours=3)
MAX_ATTEMPTS = 3


def run_due(cal: Calendar, state: State, *, now: datetime, fb: FacebookPage | None,
            ig: InstagramAccount | None, host: MediaHost, whatsapp_number: str,
            grace: timedelta = DEFAULT_GRACE) -> dict:
    counts = {"published": 0, "failed": 0, "missed": 0, "skipped": 0}
    for post in cal.posts:
        if not post.approved or post.at > now:
            continue
        for target in post.targets():
            if state.done(post.id, target):
                continue
            entry = state.entry(post.id, target)
            attempts = entry.get("attempts", 0)
            if attempts >= MAX_ATTEMPTS:
                continue
            if now - post.at > grace:
                state.record(post.id, target, status="missed", note=f"not published within {grace} of {post.at.isoformat()}")
                counts["missed"] += 1
                continue
            try:
                media_id = _publish(cal, post, target, fb=fb, ig=ig, host=host, whatsapp_number=whatsapp_number)
            except SkipTarget as why:
                state.record(post.id, target, status="skipped", note=str(why))
                counts["skipped"] += 1
                continue
            except GraphError as exc:
                state.record(post.id, target, status="failed", attempts=attempts + 1, error=str(exc)[:500])
                log.error("%s %s failed (attempt %d): %s", post.id, target, attempts + 1, exc)
                counts["failed"] += 1
                continue
            state.record(post.id, target, status="published", media_id=media_id,
                         published_at=now.isoformat(timespec="seconds"), codes=post.codes)
            log.info("%s %s published: %s", post.id, target, media_id)
            counts["published"] += 1
    return counts


class SkipTarget(Exception):
    pass


def _publish(cal: Calendar, post: Post, target: str, *, fb, ig, host, whatsapp_number) -> str:
    platform = "facebook" if target.startswith("fb_") else "instagram"
    client = fb if platform == "facebook" else ig
    if client is None:
        raise SkipTarget(f"{platform} is not configured")
    if cal.is_sold_out(post):
        raise SkipTarget("all products in this post are sold")

    if target.endswith("_feed"):
        images = cal.feed_for(post, platform)
        if not images:
            raise SkipTarget("no unsold images left")
        images = [stamp_feed(p, post.codes) for p in images]
        caption = render_caption(post, platform, cal.hashtags, whatsapp_number)
        if platform == "facebook":
            return fb.post_multi_photo(images, caption)
        return ig.post_carousel([host.url_for(p) for p in images], caption)

    index = int(target.rsplit("_", 1)[1])
    story = post.stories[index]
    if set(CODE_RE.findall(story.name)) & cal.sold:
        raise SkipTarget("product sold")
    story = stamp_story(story, cal.story_text, post.codes)
    if platform == "facebook":
        return fb.post_story(story)
    return ig.post_story(host.url_for(story))
