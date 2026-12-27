"""Command line: python -m publisher <validate|plan|due|report|check>."""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .calendar import Calendar, render_caption, validate
from .config import Config
from .facebook import FacebookPage
from .graph import Graph, GraphError
from .instagram import InstagramAccount
from .insights import build_report, snapshot_stories
from .media_host import DryRunMediaHost, S3MediaHost
from .scheduler import run_due
from .state import State

ROOT = Path(__file__).resolve().parent.parent
HONDURAS = timezone(timedelta(hours=-6))


class _DryFacebook:
    def post_photo(self, path, caption): return self._log("fb photo", [path], caption)
    def post_multi_photo(self, paths, caption): return self._log("fb post", paths, caption)
    def post_story(self, path): return self._log("fb story", [path], "")
    def _log(self, what, paths, caption):
        print(f"  [dry-run] {what}: {', '.join(p.name for p in paths)} | {caption[:60]!r}")
        return "dry-run"


class _DryInstagram:
    def post_image(self, url, caption): return self._log("ig image", [url], caption)
    def post_carousel(self, urls, caption): return self._log("ig carousel", urls, caption)
    def post_story(self, url): return self._log("ig story", [url], "")
    def quota_left(self): return None
    def _log(self, what, urls, caption):
        print(f"  [dry-run] {what}: {len(urls)} image(s) | {caption[:60]!r}")
        return "dry-run"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="publisher")
    ap.add_argument("--calendar", type=Path, default=ROOT / "calendar" / "posts.yaml")
    ap.add_argument("--state", type=Path, default=ROOT / "state" / "published.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate", help="check the calendar and images")
    sub.add_parser("plan", help="list upcoming posts and their status")
    d = sub.add_parser("due", help="publish approved posts whose time has come")
    d.add_argument("--dry-run", action="store_true")
    d.add_argument("--now", help="pretend it is this time (ISO, for testing)")
    r = sub.add_parser("report", help="write the weekly results report")
    r.add_argument("--days", type=int, default=7)
    sub.add_parser("check", help="test the Meta token and account ids")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    cfg = Config.from_env(dry_run=getattr(args, "dry_run", None) or None)
    cal = Calendar.load(args.calendar)
    state = State(args.state)

    if args.cmd == "validate":
        problems = validate(cal, cfg.whatsapp_number)
        for p in problems:
            print("PROBLEM", p)
        print(f"{len(cal.posts)} posts checked, {len(problems)} problem(s)")
        return 1 if problems else 0

    if args.cmd == "plan":
        for post in cal.posts:
            done = sum(state.done(post.id, t) for t in post.targets())
            flag = "approved" if post.approved else "NOT approved"
            sold = " (sold out)" if cal.is_sold_out(post) else ""
            print(f"{post.at.astimezone(HONDURAS):%a %d %b %H:%M}  {post.id:<18} {flag:<12} "
                  f"{done}/{len(post.targets())} done  {post.title}{sold}")
        return 0

    if args.cmd == "due":
        now = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
        if cfg.dry_run:
            fb, ig, host = _DryFacebook(), _DryInstagram(), DryRunMediaHost()
            state = State(Path("/tmp/publisher-dry-run-state.json"))
            state.data = {}
        else:
            if not cfg.access_token:
                print("Meta access token not set yet: nothing published (see docs/SETUP_META.md)")
                return 0
            graph = Graph(cfg.access_token, cfg.graph_version)
            fb = FacebookPage(graph, cfg.page_id) if cfg.page_id else None
            ig = None
            if cfg.ig_user_id:
                cfg.require("media_bucket", "media_public_base_url")
                ig = InstagramAccount(graph, cfg.ig_user_id)
            host = S3MediaHost(cfg.media_bucket, cfg.media_public_base_url, cfg.s3_endpoint_url) if ig else DryRunMediaHost()
        counts = run_due(cal, state, now=now, fb=fb, ig=ig, host=host, whatsapp_number=cfg.whatsapp_number)
        if not cfg.dry_run and cfg.ig_user_id:
            snapshot_stories(graph, state, now)
        print("result:", counts)
        return 1 if counts["failed"] else 0

    cfg.require("access_token")
    graph = Graph(cfg.access_token, cfg.graph_version)

    if args.cmd == "report":
        titles = {p.id: p.title for p in cal.posts}
        path = build_report(graph, state, now=datetime.now(timezone.utc), days=args.days, page_id=cfg.page_id,
                            ig_user_id=cfg.ig_user_id, ad_account_id=cfg.ad_account_id, titles=titles,
                            out_dir=ROOT / "reports")
        print("report written:", path.relative_to(ROOT))
        return 0

    if args.cmd == "check":
        ok = True
        for label, obj, fields in [("Page", cfg.page_id, "name,followers_count,instagram_business_account{id,username}"),
                                   ("Instagram", cfg.ig_user_id, "username,followers_count"),
                                   ("Ad account", cfg.ad_account_id and (cfg.ad_account_id if cfg.ad_account_id.startswith("act_") else f"act_{cfg.ad_account_id}"), "name,currency,account_status")]:
            if not obj:
                print(f"{label}: not set")
                continue
            try:
                info = graph.get(obj, fields=fields)
                if label == "Instagram" and "username" not in info:
                    ok = False
                    print(f"Instagram: WRONG ID {obj} is not an Instagram account. Use the id under "
                          f"instagram_business_account in the Page line above as IG_USER_ID.")
                    continue
                print(f"{label}: OK", info)
            except GraphError as exc:
                ok = False
                print(f"{label}: FAILED {exc}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
