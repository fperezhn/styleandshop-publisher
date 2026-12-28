"""Instagram publishing through the Content Publishing API.

Instagram fetches each image from a public URL, so files go to the media host first.
The API has no scheduling parameter: our scheduler decides when to call it.
"""
from __future__ import annotations

import time

from .graph import Graph, GraphError

IG_MAX_CAROUSEL = 20
IG_MAX_CAPTION = 2200
IG_MAX_HASHTAGS = 30


class InstagramAccount:
    def __init__(self, graph: Graph, ig_user_id: str, poll_seconds: float = 3.0, poll_tries: int = 40):
        self.g = graph
        self.ig = ig_user_id
        self.poll_seconds = poll_seconds
        self.poll_tries = poll_tries

    def _container(self, **params) -> str:
        return self.g.post(f"{self.ig}/media", **params)["id"]

    def _wait(self, container_id: str) -> None:
        for _ in range(self.poll_tries):
            status = self.g.get(container_id, fields="status_code,status").get("status_code")
            if status in (None, "FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise GraphError(f"Instagram container {container_id} failed: {status}")
            time.sleep(self.poll_seconds)
        raise GraphError(f"Instagram container {container_id} not ready in time", code=2)

    def _publish(self, container_id: str) -> str:
        self._wait(container_id)
        # Instagram sometimes reports a container ready before it can be published
        # ("Media ID is not available", code 9007): wait and try again.
        for attempt in range(6):
            try:
                return self.g.post(f"{self.ig}/media_publish", creation_id=container_id)["id"]
            except GraphError as exc:
                not_ready = exc.code == 9007 or "not available" in str(exc) or "not ready" in str(exc)
                if not not_ready or attempt == 5:
                    raise
                time.sleep(max(self.poll_seconds, 1) * 3)
        raise GraphError("unreachable")

    def quota_left(self) -> int | None:
        try:
            data = self.g.get(f"{self.ig}/content_publishing_limit", fields="quota_usage,config")["data"][0]
            return int(data["config"]["quota_total"]) - int(data.get("quota_usage", 0))
        except (GraphError, KeyError, IndexError, ValueError):
            return None

    def post_image(self, url: str, caption: str) -> str:
        return self._publish(self._container(image_url=url, caption=caption))

    def post_carousel(self, urls: list[str], caption: str) -> str:
        if len(urls) == 1:
            return self.post_image(urls[0], caption)
        if len(urls) > IG_MAX_CAROUSEL:
            raise GraphError(f"Instagram allows {IG_MAX_CAROUSEL} items per carousel, got {len(urls)}")
        children = [self._container(image_url=u, is_carousel_item=True) for u in urls]
        for c in children:
            self._wait(c)
        parent = self._container(media_type="CAROUSEL", children=",".join(children), caption=caption)
        return self._publish(parent)

    def post_story(self, url: str) -> str:
        return self._publish(self._container(image_url=url, media_type="STORIES"))
