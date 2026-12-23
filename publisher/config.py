"""Settings read from environment variables (GitHub Actions secrets in production)."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name, default)
    return value.strip() if isinstance(value, str) and value.strip() else default


@dataclass(frozen=True)
class Config:
    access_token: str | None
    page_id: str | None
    ig_user_id: str | None
    ad_account_id: str | None
    graph_version: str
    whatsapp_number: str
    media_bucket: str | None
    media_public_base_url: str | None
    s3_endpoint_url: str | None
    dry_run: bool

    @classmethod
    def from_env(cls, dry_run: bool | None = None) -> "Config":
        env_dry = (_env("DRY_RUN", "false") or "false").lower() in {"1", "true", "yes"}
        return cls(
            access_token=_env("META_ACCESS_TOKEN"),
            page_id=_env("FB_PAGE_ID"),
            ig_user_id=_env("IG_USER_ID"),
            ad_account_id=_env("META_AD_ACCOUNT_ID"),
            graph_version=_env("GRAPH_API_VERSION", "v24.0") or "v24.0",
            whatsapp_number=_env("WHATSAPP_NUMBER", "50494819120") or "50494819120",
            media_bucket=_env("MEDIA_BUCKET"),
            media_public_base_url=(_env("MEDIA_PUBLIC_BASE_URL") or "").rstrip("/") or None,
            s3_endpoint_url=_env("S3_ENDPOINT_URL"),
            dry_run=env_dry if dry_run is None else dry_run,
        )

    def require(self, *names: str) -> None:
        missing = [n for n in names if not getattr(self, n)]
        if missing:
            raise SystemExit(f"Missing settings: {', '.join(missing)} (see docs/SETUP_META.md)")
