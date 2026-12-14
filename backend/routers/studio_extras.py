"""Layouts extras: generated sounds, caption translation, storage, and thumb strips."""
import asyncio
import re
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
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


class PolishLinesRequest(BaseModel):
    lines: List[List[str]] = []
    api_key: Optional[str] = ""


class CoverRequest(BaseModel):
    video_id: str = ""
    video_url: Optional[str] = ""
    timestamp: float = 1.0
    title: str = ""
    aspect_ratio: str = "9:16"
    image_format: str = "png"
    cookies: Optional[str] = ""


class BrollPlanRequest(BaseModel):
    lines: List[Dict[str, Any]] = []
    source: str = "uploads"
    assets: List[Dict[str, Any]] = []
    api_key: Optional[str] = ""
    pexels_key: Optional[str] = ""


def _broll_dir() -> Path:
    folder = UPLOADS_DIR / "broll"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@router.post("/api/polish/keywords")
async def api_polish_keywords(body: PolishLinesRequest):
    """One important word per caption line. The local guess is used when Gemini is absent."""
    from backend.video.polish import pick_keyword_index

    lines = body.lines or []
    picks = []
    for line in lines:
        words = [str(w) for w in line]
        idx = pick_keyword_index(words)
        picks.append(words[idx] if 0 <= idx < len(words) else "")
    source = "heuristic"
    key = (body.api_key or "").strip()
    if key and key.lower() != "mock" and lines:
        prompt = (
            "Pick the single most important word in each caption line. "
            "Return JSON {\"words\": [\"...\"]} with one word copied from that line.\n"
            + "\n".join(f"{i + 1}. {' '.join(line)}" for i, line in enumerate(lines[:40]))
        )
        try:
            from google import genai
            from google.genai import types
            import backend.services.gemini_quota as gemini_quota
            from backend.services.ai_service import list_available_gemini_models
            from backend.services.llm_json import parse_json_object

            client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=40000))
            models = list_available_gemini_models(key) or ["gemini-2.0-flash"]
            data = None
            for model in gemini_quota.available(models):
                try:
                    resp = await asyncio.wait_for(
                        asyncio.to_thread(
                            client.models.generate_content,
                            model=model,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                response_mime_type="application/json",
                                temperature=0.2,
                                max_output_tokens=800,
                            ),
                        ),
                        timeout=25,
                    )
                except Exception:
                    continue
                data = parse_json_object(getattr(resp, "text", "") or "")
                if data:
                    break
            raw = (data or {}).get("words") if isinstance(data, dict) else None
            if isinstance(raw, list) and raw:
                chosen = []
                for i, line in enumerate(lines):
                    wanted = str(raw[i]).strip() if i < len(raw) else ""
                    hit = next((w for w in line if str(w).lower() == wanted.lower()), "")
                    chosen.append(str(hit or picks[i]))
                picks = chosen
                source = "llm"
        except Exception:
            source = "heuristic"
    return {"words": picks, "source": source}


@router.post("/api/polish/emoji")
async def api_polish_emoji(body: PolishLinesRequest):
    """Emoji for key words. The built-in map is used when Gemini is absent."""
    from backend.video.polish import emoji_for_word, pick_keyword_index

    mapping: Dict[str, str] = {}
    for line in body.lines or []:
        words = [str(w) for w in line]
        idx = pick_keyword_index(words)
        if idx < 0:
            continue
        char = emoji_for_word(words[idx])
        if char:
            mapping[words[idx]] = char
    return {"emoji": mapping, "source": "map"}


@router.post("/api/broll/upload")
async def api_broll_upload(file: UploadFile = File(...)):
    name = Path(file.filename or "picture").name
    safe = re.sub(r"[^a-zA-Z0-9._-]", "_", name)[:80] or "picture"
    if not re.search(r"\.(png|jpe?g|webp|gif|mp4|webm|mov)$", safe, re.I):
        raise HTTPException(status_code=400, detail="Use a picture (png, jpg, webp) or a short video (mp4, webm, mov).")
    dest = _broll_dir() / f"{int(__import__('time').time())}_{safe}"
    data = await file.read()
    if len(data) > 80 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="That file is larger than 80 MB.")
    dest.write_bytes(data)
    return {"path": str(dest), "name": safe, "url": f"/api/broll/file/{dest.name}"}


@router.get("/api/broll/file/{file_name}")
def api_broll_file(file_name: str):
    safe = Path(file_name or "").name
    path = _broll_dir() / safe
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path)


@router.post("/api/broll/plan")
async def api_broll_plan(body: BrollPlanRequest):
    """Preview which pictures would be inserted. Empty overlays means the clip stays plain."""
    from backend.video.polish_render import plan_broll_files

    words = []
    for line in body.lines or []:
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        words.append({
            "word": text,
            "start": float(line.get("start") or 0),
            "end": float(line.get("end") or 0),
        })
    work = TEMP_DIR / "broll_preview"
    work.mkdir(parents=True, exist_ok=True)
    overlays = await plan_broll_files(
        words,
        work,
        source=body.source or "uploads",
        assets=body.assets or [],
        api_key=body.api_key or "",
        pexels_key=body.pexels_key or "",
    )
    public = []
    for item in overlays:
        path = Path(str(item.get("path") or ""))
        url = ""
        in_broll = False
        if path.exists():
            resolved = path.resolve()
            folder = _broll_dir().resolve()
            in_broll = resolved.parent == folder or folder in resolved.parents
        if in_broll:
            url = f"/api/broll/file/{path.name}"
        elif path.exists():
            # Stock downloads live in the temp preview folder. Copy the name into a served folder.
            served = _broll_dir() / path.name
            if path.resolve() != served.resolve():
                served.write_bytes(path.read_bytes())
            url = f"/api/broll/file/{served.name}"
            item = {**item, "path": str(served)}
        public.append({**item, "url": url})
    return {"overlays": public}


@router.post("/api/clip-cover")
async def api_clip_cover(body: CoverRequest):
    """Grab one frame, paint the title, and return a picture at the clip's ratio."""
    from backend.config import extract_clip_frame
    from backend.video.polish_render import compose_cover

    fmt = "png" if str(body.image_format or "png").lower() == "png" else "jpg"
    frame = await asyncio.to_thread(
        extract_clip_frame,
        body.video_url or "",
        body.video_id or "clip",
        float(body.timestamp or 1),
        body.cookies or None,
    )
    if not frame:
        raise HTTPException(
            status_code=404,
            detail="Could not grab a frame yet. Open the clip once so the video is on this computer, then try again.",
        )
    dest = TEMP_DIR / f"cover_{_safe_id(body.video_id)}_{int(float(body.timestamp or 0))}.{fmt}"
    ok = await asyncio.to_thread(
        compose_cover,
        frame,
        body.title or "Clip",
        str(dest),
        body.aspect_ratio or "9:16",
    )
    if not ok:
        raise HTTPException(status_code=500, detail="Could not build the cover image.")
    media = "image/png" if fmt == "png" else "image/jpeg"
    return FileResponse(dest, media_type=media, filename=dest.name)
