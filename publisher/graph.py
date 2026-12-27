"""Thin Graph API client with retries for Meta's transient errors."""
from __future__ import annotations

import json
import time
from typing import Any

import requests

# Error codes Meta documents as temporary or throttling.
TRANSIENT_CODES = {1, 2, 4, 17, 32, 341, 368, 613, 80001, 80002}


class GraphError(RuntimeError):
    def __init__(self, message: str, code: int | None = None, payload: Any = None):
        super().__init__(message)
        self.code = code
        self.payload = payload

    @property
    def transient(self) -> bool:
        return self.code in TRANSIENT_CODES


class Graph:
    def __init__(self, token: str, version: str = "v24.0", session: requests.Session | None = None,
                 retries: int = 3, backoff: float = 2.0, timeout: float = 120.0):
        self.token = token
        self.base = f"https://graph.facebook.com/{version}"
        self.session = session or requests.Session()
        self.retries = retries
        self.backoff = backoff
        self.timeout = timeout

    def _call(self, method: str, path: str, params: dict | None = None,
              data: dict | None = None, files: dict | None = None) -> dict:
        url = f"{self.base}/{path.lstrip('/')}"
        params = dict(params or {})
        params["access_token"] = self.token
        last: GraphError | None = None
        for attempt in range(self.retries + 1):
            try:
                resp = self.session.request(method, url, params=params, data=data, files=files,
                                            timeout=self.timeout)
            except requests.RequestException as exc:  # network hiccup
                last = GraphError(f"network error: {exc}", code=2)
            else:
                body = _json(resp)
                if resp.ok and not (isinstance(body, dict) and "error" in body):
                    return body
                err = body.get("error", {}) if isinstance(body, dict) else {}
                last = GraphError(
                    f"{method} {path}: {err.get('message', resp.text[:300])}",
                    code=err.get("code"), payload=body,
                )
                if resp.status_code >= 500:
                    last.code = last.code or 2
            if not last.transient or attempt == self.retries:
                break
            time.sleep(self.backoff * (2 ** attempt))
        assert last is not None
        raise last

    def with_token(self, token: str) -> "Graph":
        g = Graph(token, session=self.session, retries=self.retries, backoff=self.backoff, timeout=self.timeout)
        g.base = self.base
        return g

    def get(self, path: str, **params: Any) -> dict:
        return self._call("GET", path, params=_encode(params))

    def post(self, path: str, files: dict | None = None, **data: Any) -> dict:
        return self._call("POST", path, data=_encode(data), files=files)


def _encode(values: dict) -> dict:
    out = {}
    for k, v in values.items():
        if v is None:
            continue
        if isinstance(v, bool):
            out[k] = "true" if v else "false"
        elif isinstance(v, (dict, list)):
            out[k] = json.dumps(v)
        else:
            out[k] = v
    return out


def _json(resp: requests.Response) -> Any:
    try:
        return resp.json()
    except ValueError:
        return {"error": {"message": resp.text[:300]}}
