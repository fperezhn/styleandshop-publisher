"""Reads results from Meta and writes the weekly report (reports/YYYY-MM-DD.md + .csv)."""
from __future__ import annotations

import csv
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from .graph import Graph, GraphError
from .state import State

log = logging.getLogger("publisher")

IG_FEED_METRICS = ["reach", "views", "likes", "comments", "saved", "shares", "total_interactions"]
IG_STORY_METRICS = ["reach", "views", "replies", "shares", "total_interactions"]
FB_POST_METRICS = ["post_impressions_unique", "post_media_view", "post_clicks"]
CHAT_ACTION_PREFIX = "onsite_conversion.messaging_conversation_started"


def metrics(graph: Graph, media_id: str, names: list[str]) -> dict[str, int]:
    """Asks for all metrics at once; if Meta rejects one, asks one by one and keeps what works."""
    def parse(data: dict) -> dict[str, int]:
        out = {}
        for item in data.get("data", []):
            vals = item.get("values") or [{}]
            value = item.get("total_value", {}).get("value", vals[-1].get("value"))
            if isinstance(value, (int, float)):
                out[item["name"]] = int(value)
        return out
    try:
        return parse(graph.get(f"{media_id}/insights", metric=",".join(names)))
    except GraphError:
        out: dict[str, int] = {}
        for name in names:
            try:
                out.update(parse(graph.get(f"{media_id}/insights", metric=name)))
            except GraphError:
                continue
        return out


def snapshot_stories(graph: Graph, state: State, now: datetime) -> int:
    """Story metrics vanish after 24 hours, so they are saved between hour 18 and 24."""
    saved = 0
    for post_id, target, e in list(state.published()):
        if not target.startswith("ig_story") or e.get("metrics"):
            continue
        age = now - datetime.fromisoformat(e["published_at"])
        if timedelta(hours=18) <= age <= timedelta(hours=24):
            m = metrics(graph, e["media_id"], IG_STORY_METRICS)
            state.record(post_id, target, metrics=m)
            saved += 1
    return saved


def fb_post_stats(graph: Graph, post_id: str) -> dict[str, int]:
    out: dict[str, int] = {}
    try:
        d = graph.get(post_id, fields="reactions.summary(total_count).limit(0),"
                                      "comments.summary(total_count).limit(0),shares")
        out["reactions"] = d.get("reactions", {}).get("summary", {}).get("total_count", 0)
        out["comments"] = d.get("comments", {}).get("summary", {}).get("total_count", 0)
        out["shares"] = d.get("shares", {}).get("count", 0)
    except GraphError as exc:
        log.warning("fb stats %s: %s", post_id, exc)
    for k, v in metrics(graph, post_id, FB_POST_METRICS).items():
        out["reach" if k == "post_impressions_unique" else k] = v
    return out


def ad_results(graph: Graph, ad_account_id: str, since: datetime, until: datetime) -> list[dict]:
    acct = ad_account_id if ad_account_id.startswith("act_") else f"act_{ad_account_id}"
    try:
        rows = graph.get(f"{acct}/insights", level="campaign",
                         fields="campaign_name,spend,reach,impressions,actions",
                         time_range={"since": since.date().isoformat(), "until": until.date().isoformat()}
                         ).get("data", [])
    except GraphError as exc:
        log.warning("ads insights: %s", exc)
        return []
    out = []
    for r in rows:
        chats = sum(int(float(a.get("value", 0))) for a in r.get("actions", [])
                    if a.get("action_type", "").startswith(CHAT_ACTION_PREFIX))
        spend = float(r.get("spend", 0))
        out.append({"campaign": r.get("campaign_name", ""), "spend_usd": round(spend, 2),
                    "reach": int(r.get("reach", 0)), "chats": chats,
                    "cost_per_chat": round(spend / chats, 2) if chats else None})
    return out


def build_report(graph: Graph, state: State, *, now: datetime, days: int, page_id: str | None,
                 ig_user_id: str | None, ad_account_id: str | None, titles: dict[str, str],
                 out_dir: Path) -> Path:
    since = now - timedelta(days=days)
    rows = []
    for post_id, target, e in state.published():
        when = datetime.fromisoformat(e["published_at"])
        if when < since or target.startswith("fb_story"):
            continue
        if target == "ig_feed":
            m = metrics(graph, e["media_id"], IG_FEED_METRICS)
        elif target.startswith("ig_story"):
            m = e.get("metrics", {})
        else:
            m = fb_post_stats(graph, e["media_id"])
        rows.append({"post": post_id, "title": titles.get(post_id, ""), "where": target,
                     "codes": " ".join(e.get("codes", [])), "published": e["published_at"][:16], **m})

    by_code: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        for code in r["codes"].split():
            for k in ("reach", "saved", "shares", "total_interactions"):
                by_code[code][k] += int(r.get(k, 0) or 0)

    followers = {}
    if ig_user_id:
        try:
            followers["Instagram"] = graph.get(ig_user_id, fields="followers_count").get("followers_count")
        except GraphError:
            pass
    if page_id:
        try:
            followers["Facebook"] = graph.get(page_id, fields="followers_count").get("followers_count")
        except GraphError:
            pass
    ads = ad_results(graph, ad_account_id, since, now) if ad_account_id else []

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / now.date().isoformat()
    cols = ["post", "title", "where", "codes", "published", "reach", "views", "likes", "reactions",
            "comments", "saved", "shares", "total_interactions", "replies", "post_clicks"]
    with open(stem.with_suffix(".csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    md = [f"# Informe semanal Style & Shop: {since.date()} a {now.date()}", ""]
    if followers:
        md += ["Seguidores: " + ", ".join(f"{k} {v}" for k, v in followers.items() if v is not None), ""]
    md += ["## Por código de producto", "", "| Código | Alcance | Guardados | Compartidos | Interacciones |",
           "| --- | --- | --- | --- | --- |"]
    for code, v in sorted(by_code.items(), key=lambda kv: -kv[1]["reach"]):
        md.append(f"| {code} | {v['reach']} | {v['saved']} | {v['shares']} | {v['total_interactions']} |")
    md += ["", "Los chats y las ventas por código se suman desde la hoja de productos.", ""]
    if ads:
        md += ["## Anuncios", "", "| Campaña | Gasto (USD) | Alcance | Chats | Costo por chat |", "| --- | --- | --- | --- | --- |"]
        md += [f"| {a['campaign']} | {a['spend_usd']} | {a['reach']} | {a['chats']} | {a['cost_per_chat'] or '-'} |" for a in ads]
        md.append("")
    md += ["## Publicaciones", "", "| Publicación | Dónde | Alcance | Interacciones |", "| --- | --- | --- | --- |"]
    for r in sorted(rows, key=lambda r: r["published"]):
        inter = r.get("total_interactions", r.get("reactions", 0) + r.get("comments", 0) + r.get("shares", 0)
                      if "reactions" in r else "")
        md.append(f"| {r['published']} {r['title']} | {r['where']} | {r.get('reach', '')} | {inter} |")
    path = stem.with_suffix(".md")
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    return path
