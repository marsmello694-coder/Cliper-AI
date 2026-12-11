"""Layouts extras: generated sounds, caption translation, storage, and thumb strips."""
import asyncio
import re
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import EXPORTS_DIR, TEMP_DIR, UPLOADS_DIR, logger
from backend.services.system_service import get_dir_size_and_count

router = APIRouter(tags=["Studio"])


class TranslateRequest(BaseModel):
    words: List[Dict[str, Any]] = []
    api_key: Optional[str] = ""


def _safe_id(video_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", video_id or "video")[:80] or "video"


def _under_known_dirs(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except Exception:
        return False
    roots = []
    for folder in (UPLOADS_DIR, TEMP_DIR, EXPORTS_DIR):
        try:
            roots.append(folder.resolve())
        except Exception:
            continue
    return any(resolved == root or root in resolved.parents for root in roots)


def find_local_source(video_id: str, video_url: Optional[str] = None) -> Optional[Path]:
    """A file we already have on disk. Does not download anything."""
    safe = _safe_id(video_id)
    candidates: List[Path] = []
    if video_url:
        raw = urllib.parse.unquote(video_url.strip())
        if raw.startswith("/api/video/"):
            candidates.append(UPLOADS_DIR / Path(raw.split("?")[0]).name)
        else:
            candidates.append(Path(raw))
    candidates.append(UPLOADS_DIR / f"{safe}.mp4")
    for folder in (UPLOADS_DIR, TEMP_DIR, EXPORTS_DIR):
        if not folder.exists():
            continue
        for match in folder.glob(f"*{safe}*.mp4"):
            candidates.append(match)
    for candidate in candidates:
        if not candidate.exists() or not candidate.is_file():
            continue
        if not _under_known_dirs(candidate):
            continue
        if candidate.stat().st_size < 1000:
            continue
        return candidate
    return None


@router.get("/api/sfx")
def api_list_sfx():
    from backend.video.sfx_library import list_sounds
    return {"sounds": list_sounds()}


@router.get("/api/sfx/{file_name}")
def api_sfx_file(file_name: str):
    from backend.video.sfx_library import resolve_sound
    try:
        path = resolve_sound(file_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Sound not found")
    return FileResponse(path, media_type="audio/wav", filename=Path(path).name)


@router.post("/api/translate-captions")
async def api_translate_captions(body: TranslateRequest):
    from backend.services.caption_translate import translate_words_to_english
    result = await translate_words_to_english(body.words or [], body.api_key or "")
    return result


@router.get("/api/studio-storage")
def api_studio_storage():
    temp_files, temp_bytes = get_dir_size_and_count(TEMP_DIR)
    export_files, export_bytes = get_dir_size_and_count(EXPORTS_DIR)
    total = temp_bytes + export_bytes

    def _fmt(num: int) -> str:
        mb = num / (1024 * 1024)
        if mb >= 1024:
            return f"{mb / 1024:.1f} GB"
        return f"{mb:.0f} MB"

    return {
        "temp_bytes": temp_bytes,
        "temp_files": temp_files,
        "temp_label": _fmt(temp_bytes),
        "export_bytes": export_bytes,
        "export_files": export_files,
        "export_label": _fmt(export_bytes),
        "total_bytes": total,
        "total_label": _fmt(total),
        "cleanable_bytes": temp_bytes,
        "cleanable_label": _fmt(temp_bytes),
    }


@router.get("/api/clip-strip")
async def api_clip_strip(
    video_id: str,
    start: float = 0.0,
    end: float = 10.0,
    video_url: Optional[str] = None,
):
    """One thumbnail per second when the video is already on disk. Otherwise an empty list."""
    source = find_local_source(video_id, video_url)
    if source is None:
        return {"frames": [], "source": "none"}
    start_s = max(0.0, float(start))
    end_s = max(start_s + 0.5, float(end))
    count = min(60, int(end_s - start_s) + 1)
    safe = _safe_id(video_id)
    folder = TEMP_DIR / "strips" / safe / f"{int(start_s)}_{int(end_s)}"
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(folder.glob("t_*.jpg"))
    if len(existing) < max(1, count - 1):
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{start_s:.3f}",
            "-t", f"{count:.3f}",
            "-i", str(source),
            "-vf", "fps=1,scale=120:-2",
            str(folder / "t_%03d.jpg"),
        ]
        try:
            await asyncio.to_thread(subprocess.run, cmd, capture_output=True, timeout=40)
        except Exception as exc:
            logger.warning("clip-strip failed: %s", exc)
            return {"frames": [], "source": "error"}
        existing = sorted(folder.glob("t_*.jpg"))
    frames = []
    for index, path in enumerate(existing[:count]):
        frames.append({
            "t": round(start_s + index, 1),
            "url": f"/api/studio-thumb/{safe}/{int(start_s)}_{int(end_s)}/{path.name}",
        })
    return {"frames": frames, "source": "local"}


@router.get("/api/studio-thumb/{video_id}/{stamp}/{file_name}")
def api_studio_thumb(video_id: str, stamp: str, file_name: str):
    if not re.fullmatch(r"t_\d+\.jpg", file_name or ""):
        raise HTTPException(status_code=404, detail="Not found")
    if not re.fullmatch(r"\d+_\d+", stamp or ""):
        raise HTTPException(status_code=404, detail="Not found")
    path = TEMP_DIR / "strips" / _safe_id(video_id) / stamp / file_name
    if not path.exists() or not _under_known_dirs(path):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="image/jpeg")
