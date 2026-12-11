"""Proxy to the Postiz Public API so the API key is not called from the browser."""
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.config import EXPORTS_DIR
from backend.services.postiz_client import PostizClient, PostizError

router = APIRouter(tags=["Postiz"])


class PostizChannelsRequest(BaseModel):
    api_key: str = ""
    base_url: Optional[str] = ""
    tiktok_only: bool = True


class PostizPublishRequest(BaseModel):
    api_key: str = ""
    base_url: Optional[str] = ""
    integration_id: str
    provider: str = "tiktok"
    download_url: str
    caption: str = ""
    title: str = ""
    publish_type: str = "now"
    schedule_at: Optional[str] = None
    privacy_level: str = "PUBLIC_TO_EVERYONE"
    duet: bool = False
    stitch: bool = False
    comment: bool = True


def _client(api_key: str, base_url: Optional[str]) -> PostizClient:
    try:
        return PostizClient(api_key, base_url)
    except PostizError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message) from exc


def _raise(exc: PostizError) -> None:
    raise HTTPException(status_code=exc.status, detail=exc.message)


def resolve_export_file(download_url: str) -> Path:
    """Only a rendered file inside EXPORTS_DIR may be uploaded."""
    raw = (download_url or "").strip()
    if "://" in raw:
        from urllib.parse import urlparse
        raw = urlparse(raw).path
    raw = raw.split("?", 1)[0]
    name = Path(raw).name
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise HTTPException(status_code=400, detail="Alamat file render tidak valid.")
    root = EXPORTS_DIR.resolve()
    candidate = (root / name).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise HTTPException(
            status_code=404,
            detail="File video hasil render tidak ditemukan. Render ulang klip itu, lalu kirim lagi.",
        )
    return candidate


@router.post("/api/postiz/channels")
def postiz_channels(body: PostizChannelsRequest):
    client = _client(body.api_key, body.base_url)
    try:
        channels = client.list_integrations(tiktok_only=body.tiktok_only)
    except PostizError as exc:
        _raise(exc)
    message = None
    if body.tiktok_only and not channels:
        message = "Tidak ada channel TikTok yang terhubung. Sambungkan TikTok di Postiz, lalu tes koneksi lagi."
    return {"channels": channels, "message": message}


@router.post("/api/postiz/publish")
def postiz_publish(body: PostizPublishRequest):
    if not (body.integration_id or "").strip():
        raise HTTPException(status_code=400, detail="Pilih channel TikTok dulu.")
    kind = (body.publish_type or "now").strip().lower()
    if kind not in ("now", "schedule"):
        raise HTTPException(status_code=400, detail="Pilih Posting sekarang atau Jadwalkan.")
    video = resolve_export_file(body.download_url)
    client = _client(body.api_key, body.base_url)
    try:
        uploaded = client.upload_file(video)
        created = client.create_post(
            integration_id=body.integration_id.strip(),
            provider=(body.provider or "tiktok").strip().lower(),
            caption=body.caption or "",
            title=body.title or "",
            media_id=uploaded["id"],
            media_path=uploaded["path"],
            publish_type=kind,
            schedule_at=body.schedule_at,
            privacy_level=body.privacy_level,
            duet=body.duet,
            stitch=body.stitch,
            comment=body.comment,
        )
    except PostizError as exc:
        _raise(exc)
    return {
        "ok": True,
        "publish_type": created.get("publish_type", kind),
        "post": {k: v for k, v in created.items() if k != "publish_type"},
    }
