"""Postiz Public API client.

Docs: https://docs.postiz.com/public-api/introduction
Cloud base: https://api.postiz.com/public/v1
Self-hosted base: https://{host}/api/public/v1
Auth: Authorization header set to the raw API key (not "Bearer").
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from backend.security import mask_sensitive_text

CLOUD_BASE_URL = "https://api.postiz.com/public/v1"

TIKTOK_PRIVACY = (
    "PUBLIC_TO_EVERYONE",
    "MUTUAL_FOLLOW_FRIENDS",
    "FOLLOWER_OF_CREATOR",
    "SELF_ONLY",
)

# https://docs.postiz.com/public-api/introduction
# 90/hour, 100 on the cloud, and only the create-post endpoint counts.
# OpenAPI snippets on some pages still say 30/hour; a 429 is the real signal.


class PostizError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def normalize_base_url(raw: Optional[str]) -> str:
    """Accept a blank value (cloud), a full API base, or a self-hosted origin."""
    text = (raw or "").strip().rstrip("/")
    if not text:
        return CLOUD_BASE_URL
    if not text.startswith(("http://", "https://")):
        text = "https://" + text
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise PostizError(
            "bad_url",
            "URL Postiz tidak valid. Kosongkan untuk cloud, atau isi https://server-anda/api/public/v1.",
            400,
        )
    if parsed.username or parsed.password:
        raise PostizError("bad_url", "Jangan menaruh kunci di dalam URL. Tempel kunci di kolom API.", 400)
    lower = text.lower()
    if lower.endswith("/api/public/v1") or lower.endswith("/public/v1"):
        return text
    return text + "/api/public/v1"


def _message_for_status(status: int, body: str) -> PostizError:
    safe = mask_sensitive_text(body or "")[:220]
    if status == 401:
        return PostizError(
            "invalid_key",
            "Kunci API Postiz tidak valid. Buat kunci baru di Settings Postiz, lalu tempel lagi.",
            401,
        )
    if status == 403:
        return PostizError(
            "forbidden",
            "Kunci API Postiz ditolak untuk channel ini. Pastikan channel itu milik akun yang sama.",
            403,
        )
    if status == 413:
        return PostizError(
            "too_large",
            "Berkas terlalu besar untuk Postiz. Perkecil video lalu coba lagi.",
            413,
        )
    if status == 429:
        return PostizError(
            "rate_limit",
            "Batas permintaan Postiz tercapai. Pembuatan postingan dibatasi per jam. Tunggu sebentar lalu coba lagi.",
            429,
        )
    if status >= 500:
        return PostizError(
            "upstream",
            f"Server Postiz sedang bermasalah (HTTP {status}). Coba lagi sebentar lagi.",
            502,
        )
    if status == 404:
        return PostizError(
            "not_found",
            "Postiz tidak menemukan channel atau berkas itu. Tes koneksi lagi dan pilih channel TikTok.",
            404,
        )
    detail = f" Postiz: {safe}" if safe else ""
    return PostizError("bad_request", f"Postiz menolak permintaan (HTTP {status}).{detail}", 400)


class PostizClient:
    def __init__(self, api_key: str, base_url: Optional[str] = None, transport: Optional[httpx.BaseTransport] = None):
        key = (api_key or "").strip()
        if not key:
            raise PostizError("invalid_key", "Kunci API Postiz kosong. Tempel kunci dari Settings Postiz.", 401)
        self.api_key = key
        self.base_url = normalize_base_url(base_url)
        self._transport = transport

    def _request(self, method: str, path: str, *, timeout: float, retry_5xx: bool = True, **kwargs) -> httpx.Response:
        url = self.base_url + path
        headers = dict(kwargs.pop("headers", {}) or {})
        headers["Authorization"] = self.api_key
        last_error: Optional[PostizError] = None
        attempts = 2 if retry_5xx else 1
        for attempt in range(attempts):
            try:
                with httpx.Client(transport=self._transport, timeout=timeout, follow_redirects=False) as client:
                    response = client.request(method, url, headers=headers, **kwargs)
            except httpx.TimeoutException:
                last_error = PostizError(
                    "timeout",
                    "Postiz terlalu lama membalas. Periksa koneksi internet lalu coba lagi.",
                    504,
                )
                if attempt == 0 and retry_5xx:
                    time.sleep(0.4)
                    continue
                raise last_error
            except httpx.HTTPError:
                last_error = PostizError(
                    "network",
                    "Tidak bisa menghubungi Postiz. Periksa URL server dan koneksi internet.",
                    502,
                )
                if attempt == 0 and retry_5xx:
                    time.sleep(0.4)
                    continue
                raise last_error
            if response.status_code >= 500 and attempt == 0 and retry_5xx:
                time.sleep(0.4)
                continue
            if response.status_code >= 400:
                raise _message_for_status(response.status_code, response.text)
            return response
        if last_error:
            raise last_error
        raise PostizError("upstream", "Server Postiz sedang bermasalah. Coba lagi sebentar lagi.", 502)

    def list_integrations(self, tiktok_only: bool = True) -> List[Dict[str, Any]]:
        """GET /integrations — https://docs.postiz.com/public-api/integrations/list"""
        response = self._request("GET", "/integrations", timeout=20)
        payload = response.json()
        if isinstance(payload, dict):
            rows = payload.get("integrations") or payload.get("data") or []
        else:
            rows = payload
        channels: List[Dict[str, Any]] = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            if row.get("disabled"):
                continue
            identifier = str(row.get("identifier") or "")
            if tiktok_only and identifier != "tiktok":
                continue
            channels.append({
                "id": str(row.get("id") or ""),
                "name": str(row.get("name") or identifier or "Channel"),
                "identifier": identifier,
                "picture": row.get("picture") or "",
                "profile": row.get("profile") or "",
            })
        return [c for c in channels if c["id"]]

    def upload_file(self, file_path: Path) -> Dict[str, str]:
        """POST /upload — https://docs.postiz.com/public-api/uploads/upload-file"""
        path = Path(file_path)
        if not path.is_file():
            raise PostizError("missing_file", "File video hasil render tidak ditemukan di server. Render ulang klip itu.", 404)
        size = path.stat().st_size
        if size < 1000:
            raise PostizError("missing_file", "File video hasil render kosong atau rusak. Render ulang klip itu.", 404)
        # The create-post body itself is capped at 50 MB, which is why the file is uploaded first.
        # A 413 from the upload is still reported as too large.
        if size > 500 * 1024 * 1024:
            raise PostizError(
                "too_large",
                "Video lebih dari 500 MB. Perkecil klip sebelum dikirim ke Postiz.",
                413,
            )
        payload = path.read_bytes()
        response = self._request(
            "POST",
            "/upload",
            timeout=180,
            files={"file": (path.name, payload, "video/mp4")},
        )
        data = response.json()
        media_id = str(data.get("id") or "")
        media_path = str(data.get("path") or "")
        status = str(data.get("status") or "ready")
        if not media_id or not media_path:
            raise PostizError("upstream", "Postiz tidak mengembalikan alamat video. Coba unggah lagi.", 502)
        if status == "processing":
            media_path, status = self._wait_until_ready(media_id, media_path)
        if status == "failed":
            raise PostizError("upstream", "Postiz gagal menyiapkan video. Coba lagi.", 502)
        return {"id": media_id, "path": media_path}

    def _wait_until_ready(self, media_id: str, media_path: str) -> tuple:
        """GET /media/{id}/status — only needed when adjust=true left the file processing."""
        for _ in range(8):
            time.sleep(0.5)
            response = self._request("GET", f"/media/{media_id}/status", timeout=20, retry_5xx=False)
            data = response.json()
            status = str(data.get("status") or "")
            media_path = str(data.get("path") or media_path)
            if status in ("ready", "failed"):
                return media_path, status
        return media_path, "ready"

    def create_post(
        self,
        *,
        integration_id: str,
        provider: str,
        caption: str,
        title: str,
        media_id: str,
        media_path: str,
        publish_type: str,
        schedule_at: Optional[str],
        privacy_level: str,
        duet: bool,
        stitch: bool,
        comment: bool,
    ) -> Dict[str, Any]:
        """POST /posts — https://docs.postiz.com/public-api/posts/create"""
        kind = "schedule" if publish_type == "schedule" else "now"
        if kind == "schedule" and not (schedule_at or "").strip():
            raise PostizError("bad_request", "Waktu jadwal wajib diisi untuk Posting terjadwal.", 400)
        when = (schedule_at or "").strip() or _utc_now()
        provider = (provider or "tiktok").strip().lower()
        privacy = privacy_level if privacy_level in TIKTOK_PRIVACY else "PUBLIC_TO_EVERYONE"
        settings: Dict[str, Any] = {"__type": provider}
        if provider == "tiktok":
            # https://docs.postiz.com/public-api/providers/tiktok
            # DIRECT_POST actually publishes. UPLOAD only drops the file in the TikTok inbox.
            settings.update({
                "title": (title or "")[:90],
                "privacy_level": privacy,
                "duet": bool(duet),
                "stitch": bool(stitch),
                "comment": bool(comment),
                "autoAddMusic": "no",
                "brand_content_toggle": False,
                "brand_organic_toggle": False,
                "video_made_with_ai": True,
                "content_posting_method": "DIRECT_POST",
            })
        elif provider == "youtube":
            settings.update({"title": (title or "Clip")[:100], "type": "public"})
        body = {
            "type": kind,
            "date": when,
            "shortLink": False,
            "tags": [],
            "posts": [
                {
                    "integration": {"id": integration_id},
                    "value": [
                        {
                            "content": (caption or "")[:4000],
                            "image": [{"id": media_id, "path": media_path}],
                        }
                    ],
                    "settings": settings,
                }
            ],
        }
        response = self._request(
            "POST",
            "/posts",
            timeout=45,
            headers={"Content-Type": "application/json"},
            json=body,
        )
        try:
            payload = response.json()
        except Exception:
            payload = {"ok": True}
        if isinstance(payload, list):
            payload = {"posts": payload}
        if not isinstance(payload, dict):
            payload = {"ok": True}
        payload["publish_type"] = kind
        return payload


def _utc_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
