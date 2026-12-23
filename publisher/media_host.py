"""Puts images at a public URL so Instagram can fetch them.

Works with any S3-compatible bucket (Cloudflare R2, AWS S3, Backblaze B2) that serves
files publicly at MEDIA_PUBLIC_BASE_URL.
"""
from __future__ import annotations

import hashlib
from pathlib import Path


class MediaHost:
    def url_for(self, path: Path) -> str:  # pragma: no cover - interface
        raise NotImplementedError


def object_key(path: Path) -> str:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    return f"media/{digest}/{path.name}"


class S3MediaHost(MediaHost):
    def __init__(self, bucket: str, public_base_url: str, endpoint_url: str | None = None, client=None):
        if client is None:
            import boto3
            client = boto3.client("s3", endpoint_url=endpoint_url)
        self.s3 = client
        self.bucket = bucket
        self.base = public_base_url.rstrip("/")

    def url_for(self, path: Path) -> str:
        key = object_key(path)
        try:
            self.s3.head_object(Bucket=self.bucket, Key=key)
        except Exception:  # not uploaded yet
            self.s3.upload_file(str(path), self.bucket, key,
                                ExtraArgs={"ContentType": "image/jpeg", "CacheControl": "public, max-age=31536000"})
        return f"{self.base}/{key}"


class DryRunMediaHost(MediaHost):
    def url_for(self, path: Path) -> str:
        return f"https://example.invalid/{object_key(path)}"
