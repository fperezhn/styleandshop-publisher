"""What has already been published (state/published.json), so nothing goes out twice."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class State:
    def __init__(self, path: Path):
        self.path = path
        self.data: dict = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def entry(self, post_id: str, target: str) -> dict:
        return self.data.get(post_id, {}).get(target, {})

    def done(self, post_id: str, target: str) -> bool:
        return self.entry(post_id, target).get("status") in {"published", "missed", "skipped"}

    def record(self, post_id: str, target: str, **fields) -> None:
        e = self.data.setdefault(post_id, {}).setdefault(target, {})
        e.update(fields)
        e["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.save()

    def published(self):
        for post_id, targets in self.data.items():
            for target, e in targets.items():
                if e.get("status") == "published" and e.get("media_id"):
                    yield post_id, target, e

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.path)
