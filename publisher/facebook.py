"""Facebook Page publishing: single photo, multi-photo (carousel-style) post, photo story.

Facebook accepts file uploads directly, so no public URL is needed here.
"""
from __future__ import annotations

from pathlib import Path

from .graph import Graph, GraphError

FB_MAX_PHOTOS = 10


class FacebookPage:
    def __init__(self, graph: Graph, page_id: str):
        self._user_graph = graph
        self._page_graph: Graph | None = None
        self.page_id = page_id

    @property
    def g(self) -> Graph:
        """Page posts must be made with the Page's own token, which the system user token can fetch."""
        if self._page_graph is None:
            try:
                token = self._user_graph.get(self.page_id, fields="access_token").get("access_token")
            except GraphError:
                token = None
            self._page_graph = self._user_graph.with_token(token) if token else self._user_graph
        return self._page_graph

    def _upload(self, path: Path, published: bool, caption: str | None = None) -> dict:
        with open(path, "rb") as fh:
            return self.g.post(f"{self.page_id}/photos",
                               files={"source": (path.name, fh, "image/jpeg")},
                               published=published, message=caption)

    def post_photo(self, path: Path, caption: str) -> str:
        res = self._upload(path, published=True, caption=caption)
        return res.get("post_id") or res["id"]

    def post_multi_photo(self, paths: list[Path], caption: str) -> str:
        if len(paths) == 1:
            return self.post_photo(paths[0], caption)
        if len(paths) > FB_MAX_PHOTOS:
            raise GraphError(f"Facebook allows {FB_MAX_PHOTOS} photos per post, got {len(paths)}")
        media = [{"media_fbid": self._upload(p, published=False)["id"]} for p in paths]
        data = {"message": caption}
        for i, m in enumerate(media):
            data[f"attached_media[{i}]"] = m
        return self.g.post(f"{self.page_id}/feed", **data)["id"]

    def post_story(self, path: Path) -> str:
        photo_id = self._upload(path, published=False)["id"]
        res = self.g.post(f"{self.page_id}/photo_stories", photo_id=photo_id)
        return res.get("post_id") or res.get("id") or photo_id
