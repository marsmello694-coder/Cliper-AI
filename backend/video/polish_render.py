"""File and network steps for the optional polish features.

Imports of FFmpeg, Gemini, and edge-tts stay inside the functions so the
default render never loads them, and unit tests can cover the pure planner
without those tools.
"""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from backend.video.polish import (
    atempo_filters,
    dub_voice,
    emoji_for_word,
    keep_segments,
    keyword_query,
    match_broll,
    plan_removals,
    remap_words,
    select_expression,
    sentence_groups,
    timeline_changed,
)

logger = logging.getLogger(__name__)


def cut_media(src: str, dst: str, keeps_file_time: Sequence[tuple]) -> bool:
    """Write a new file that plays only `keeps` (times on the source file). False leaves the caller on `src`."""
    expr = select_expression(keeps_file_time)
    video = f"[0:v]select='{expr}',setpts=N/FRAME_RATE/TB[v]"
    audio = f"[0:a]aselect='{expr}',asetpts=N/SR/TB[a]"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-filter_complex", video + ";" + audio,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        str(dst),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except Exception as exc:
        logger.warning("Cut failed: %s", exc)
        return False
    if res.returncode != 0 or not os.path.exists(dst) or os.path.getsize(dst) < 1000:
        # Some clips have no audio stream. Retry picture-only.
        cmd_v = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(src),
            "-filter_complex", video,
            "-map", "[v]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-movflags", "+faststart",
            str(dst),
        ]
        try:
            res_v = subprocess.run(cmd_v, capture_output=True, text=True, timeout=600)
        except Exception:
            return False
        return res_v.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 1000
    return True


def apply_cuts(
    src: str,
    dst: str,
    words: List[Dict[str, Any]],
    duration: float,
    *,
    file_origin: float = 0.0,
    remove_silence: bool = False,
    remove_fillers: bool = False,
    struck: Optional[Sequence[Any]] = None,
) -> Dict[str, Any]:
    """Cut `src` when a switch asks for it.

    `words` and `struck` are on the output timeline (0 = first frame the viewer
    sees). `file_origin` is how far into `src` that timeline starts (audio snap).
    When nothing is removed the original path, words, duration, and origin come back.
    """
    removals = plan_removals(
        words,
        duration,
        remove_silence=remove_silence,
        remove_fillers=remove_fillers,
        struck=struck,
    )
    keeps = keep_segments(removals, duration)
    if not timeline_changed(keeps, duration):
        return {
            "path": src,
            "words": words,
            "duration": duration,
            "file_origin": file_origin,
            "cut": False,
        }
    file_keeps = [(round(a + file_origin, 3), round(b + file_origin, 3)) for a, b in keeps]
    if not cut_media(src, dst, file_keeps):
        logger.warning("Silence/filler cut did not produce a file. Rendering the full clip.")
        return {
            "path": src,
            "words": words,
            "duration": duration,
            "file_origin": file_origin,
            "cut": False,
        }
    new_words = remap_words(words, keeps)
    new_dur = round(sum(b - a for a, b in keeps), 3)
    return {
        "path": dst,
        "words": new_words,
        "duration": max(0.4, new_dur),
        "file_origin": 0.0,
        "cut": True,
    }


def _ffprobe_duration(path: str) -> float:
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", path,
            ],
            capture_output=True, text=True, timeout=20,
        )
        return max(0.05, float((res.stdout or "0").strip() or 0))
    except Exception:
        return 0.0


def _fit_tts(src: str, dst: str, target: float) -> bool:
    spoken = _ffprobe_duration(src)
    if spoken <= 0:
        return False
    tempo = atempo_filters(spoken, max(0.2, target))
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", src,
        "-filter:a", tempo,
        "-t", f"{max(0.2, target):.3f}",
        "-ar", "44100", "-ac", "2",
        dst,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return res.returncode == 0 and os.path.exists(dst)


def build_dub_bed(pieces: Sequence[tuple], duration: float, dst: str) -> bool:
    """Mix fitted speech clips onto a silent bed. `pieces` are (start_sec, wav_path)."""
    usable = [(float(s), p) for s, p in pieces if p and os.path.exists(p)]
    if not usable:
        return False
    inputs = ["-f", "lavfi", "-t", f"{max(0.4, duration):.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
    filters = []
    labels = ["[0:a]"]
    for i, (start, path) in enumerate(usable):
        inputs.extend(["-i", path])
        delay = max(0, int(round(start * 1000)))
        filters.append(f"[{i + 1}:a]adelay={delay}|{delay},apad[d{i}]")
        labels.append(f"[d{i}]")
    mix = "".join(labels) + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[a]"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex", ";".join(filters + [mix]),
        "-map", "[a]",
        "-c:a", "aac", "-b:a", "160k",
        dst,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    return res.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 200


async def _translate_lines(lines: List[str], language: str, api_key: str) -> Optional[List[str]]:
    key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key or key.lower() == "mock" or not lines:
        return None
    lang = (language or "en").strip().lower()[:2]
    prompt = (
        f"Translate each spoken line into language code '{lang}'. "
        "Keep the same number of lines. Return JSON {\"lines\": [\"...\"]}.\n"
        + "\n".join(f"{i + 1}. {text}" for i, text in enumerate(lines))
    )
    try:
        from google import genai
        from google.genai import types
        import backend.services.gemini_quota as gemini_quota
        from backend.services.ai_service import list_available_gemini_models
        from backend.services.llm_json import parse_json_object

        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=60000))
        models = list_available_gemini_models(key) or ["gemini-2.0-flash"]
        data = None
        for model in gemini_quota.available(models):
            config_kwargs: Dict[str, Any] = {
                "response_mime_type": "application/json",
                "temperature": 0.2,
                "max_output_tokens": 2048,
            }
            if "2.5" in model or "thinking" in model:
                config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
            try:
                resp = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.generate_content,
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(**config_kwargs),
                    ),
                    timeout=45,
                )
            except Exception as exc:
                err = str(exc)
                if gemini_quota.is_quota_error(err):
                    gemini_quota.mark_exhausted(model, err)
                continue
            data = parse_json_object(getattr(resp, "text", "") or "")
            if data:
                break
        raw = (data or {}).get("lines") if isinstance(data, dict) else None
        if not isinstance(raw, list) or not raw:
            return None
        texts = [str(item).strip() for item in raw]
        if len(texts) < len(lines):
            texts.extend(lines[len(texts):])
        return texts[: len(lines)]
    except Exception as exc:
        logger.info("Dub translation skipped: %s", exc)
        return None


async def build_dub(
    words: List[Dict[str, Any]],
    language: str,
    api_key: str,
    work_dir: Path,
    duration: float,
) -> Dict[str, Any]:
    """Translate, speak, and time-fit. On any failure the original words come back and no audio is set."""
    groups = sentence_groups(words)
    if not groups:
        return {"path": None, "words": words, "warning": "Tidak ada teks untuk di-dubbing."}
    translated = await _translate_lines([g["text"] for g in groups], language, api_key)
    if not translated:
        return {
            "path": None,
            "words": words,
            "warning": "Dubbing butuh kunci Gemini yang masih ada kuotanya. Suara asli tetap dipakai.",
        }
    try:
        import edge_tts
    except Exception:
        return {
            "path": None,
            "words": words,
            "warning": "Suara dubbing belum terpasang. Jalankan start.bat lagi supaya edge-tts terpasang.",
        }
    voice = dub_voice(language)
    pieces = []
    new_words: List[Dict[str, Any]] = []
    from backend.video.caption_fx import retime_words

    for i, (group, line) in enumerate(zip(groups, translated)):
        if not line:
            line = group["text"]
        raw_mp3 = str(work_dir / f"dub_{i}.mp3")
        fitted = str(work_dir / f"dub_{i}.wav")
        try:
            await edge_tts.Communicate(line, voice).save(raw_mp3)
        except Exception as exc:
            logger.info("TTS line skipped: %s", exc)
            continue
        target = max(0.35, float(group["end"]) - float(group["start"]))
        if not _fit_tts(raw_mp3, fitted, target):
            continue
        pieces.append((float(group["start"]), fitted))
        tokens = [t for t in line.split() if t.strip()]
        new_words.extend(retime_words(group["words"], tokens or [line]))
    bed = str(work_dir / "dub_bed.m4a")
    if not pieces or not build_dub_bed(pieces, duration, bed):
        return {
            "path": None,
            "words": words,
            "warning": "Dubbing gagal dibuat. Suara asli tetap dipakai.",
        }
    # Words the TTS step didn't cover stay on the timeline so captions don't vanish.
    covered = {(round(float(w.get("start", 0.0)), 2), str(w.get("word", ""))) for w in new_words}
    for word in words:
        key = (round(float(word.get("start", 0.0)), 2), str(word.get("word", "")))
        if key not in covered and not any(abs(key[0] - c[0]) < 0.05 for c in covered):
            new_words.append(dict(word))
    new_words.sort(key=lambda w: float(w.get("start", 0.0)))
    return {"path": bed, "words": new_words or words, "warning": ""}


def render_emoji_png(char: str, dest: str, size: int = 160) -> bool:
    """One color emoji, using the same font lookup as the title banner."""
    if not char:
        return False
    try:
        from PIL import Image, ImageDraw
        from backend.video_engine import get_emoji_font
    except Exception:
        return False
    font = get_emoji_font(size)
    if font is None:
        return False
    image = Image.new("RGBA", (size + 24, size + 24), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    try:
        draw.text((8, 4), char, font=font, embedded_color=True)
    except TypeError:
        draw.text((8, 4), char, font=font, fill=(255, 255, 255, 255))
    image.save(dest)
    return os.path.exists(dest) and os.path.getsize(dest) > 40


def emoji_overlays(
    words: Sequence[Dict[str, Any]],
    work_dir: Path,
    *,
    overrides: Optional[Dict[str, str]] = None,
    preferred: Optional[Sequence[str]] = None,
    limit: int = 8,
) -> List[Dict[str, Any]]:
    """Timed emoji pictures for the emphasized word of each caption line."""
    from backend.video.polish import punch_windows, pick_keyword_index

    # Reuse punch grouping by walking the same windows' start times back to words.
    windows = punch_windows(words, duration=_duration_of(words), preferred=preferred, window=0.8, limit=limit)
    if not windows:
        return []
    overlays = []
    cache: Dict[str, str] = {}
    ordered = sorted(words, key=lambda w: float(w.get("start", 0.0)))
    for start, end in windows:
        near = [w for w in ordered if abs(float(w.get("start", 0.0)) - start) < 0.35]
        if not near:
            continue
        # The punch time is the keyword. Confirm with the picker when several words share it.
        idx = 0
        if len(near) > 1:
            picked = pick_keyword_index([str(w.get("word", "")) for w in near], preferred)
            idx = picked if picked >= 0 else 0
        char = emoji_for_word(str(near[idx].get("word", "")), overrides)
        if not char:
            continue
        if char not in cache:
            path = str(work_dir / f"emoji_{len(cache)}.png")
            if not render_emoji_png(char, path):
                continue
            cache[char] = path
        overlays.append({
            "path": cache[char],
            "start": start,
            "end": end,
            "kind": "emoji",
            "x": "0.5",
            "y": "0.72",
            "width_ratio": 0.14,
        })
    return overlays


def _duration_of(words: Sequence[Dict[str, Any]]) -> float:
    if not words:
        return 0.0
    return max(float(w.get("end", 0.0)) for w in words)


def _broll_path_ok(path: str) -> bool:
    """User B-roll may only be a file this app saved under its upload folder."""
    if not path:
        return False
    try:
        from backend.config import TEMP_DIR, UPLOADS_DIR
        resolved = Path(path).resolve()
    except Exception:
        return False
    if not resolved.is_file():
        return False
    roots = []
    for folder in (UPLOADS_DIR / "broll", TEMP_DIR / "broll"):
        try:
            roots.append(folder.resolve())
        except Exception:
            continue
    return any(resolved == root or root in resolved.parents for root in roots)


def _download(url: str, dest: Path, timeout: float = 12.0) -> bool:
    try:
        import requests
        res = requests.get(url, timeout=timeout, headers={"User-Agent": "CliperAI/1.0"})
        if res.status_code != 200 or len(res.content) < 400:
            return False
        dest.write_bytes(res.content)
        return True
    except Exception as exc:
        logger.info("B-roll download skipped: %s", exc)
        return False


def search_openverse(query: str) -> Optional[str]:
    if not query.strip():
        return None
    try:
        import requests
        res = requests.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query, "page_size": 5},
            timeout=12,
            headers={"User-Agent": "CliperAI/1.0"},
        )
        if res.status_code != 200:
            return None
        for item in (res.json() or {}).get("results") or []:
            url = item.get("thumbnail") or item.get("url")
            if url:
                return str(url)
    except Exception as exc:
        logger.info("Openverse skipped: %s", exc)
    return None


def search_pexels(query: str, api_key: str) -> Optional[str]:
    key = (api_key or "").strip()
    if not key or not query.strip():
        return None
    try:
        import requests
        res = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "per_page": 1},
            timeout=12,
            headers={"Authorization": key, "User-Agent": "CliperAI/1.0"},
        )
        if res.status_code != 200:
            return None
        photos = (res.json() or {}).get("photos") or []
        if not photos:
            return None
        src = photos[0].get("src") or {}
        return src.get("medium") or src.get("large") or src.get("original")
    except Exception as exc:
        logger.info("Pexels skipped: %s", exc)
    return None


async def _queries_for(segments: Sequence[Dict[str, Any]], api_key: str) -> List[str]:
    fallback = [keyword_query(seg.get("text", "")) for seg in segments]
    key = (api_key or "").strip()
    if not key or key.lower() == "mock":
        return fallback
    prompt = (
        "For each spoken line, give a 2 or 3 word English picture search, concrete and visual. "
        "Return JSON {\"queries\": [\"...\"]} with one query per line.\n"
        + "\n".join(f"{i + 1}. {seg.get('text', '')}" for i, seg in enumerate(segments))
    )
    try:
        from google import genai
        from google.genai import types
        import backend.services.gemini_quota as gemini_quota
        from backend.services.ai_service import list_available_gemini_models
        from backend.services.llm_json import parse_json_object

        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=45000))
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
                    timeout=30,
                )
            except Exception:
                continue
            data = parse_json_object(getattr(resp, "text", "") or "")
            if data:
                break
        raw = (data or {}).get("queries") if isinstance(data, dict) else None
        if isinstance(raw, list) and raw:
            queries: List[str] = []
            for i, item in enumerate(raw):
                text = str(item).strip()
                if not text and i < len(fallback):
                    text = fallback[i]
                queries.append(text)
            while len(queries) < len(fallback):
                queries.append(fallback[len(queries)])
            return queries[: len(fallback)]
    except Exception as exc:
        logger.info("B-roll query LLM skipped: %s", exc)
    return fallback


async def plan_broll_files(
    words: Sequence[Dict[str, Any]],
    work_dir: Path,
    *,
    source: str,
    assets: Sequence[Dict[str, Any]],
    api_key: str = "",
    pexels_key: str = "",
) -> List[Dict[str, Any]]:
    """Overlays to insert. An empty list means the clip is unchanged."""
    segments = sentence_groups(words, max_words=18)
    if not segments:
        return []
    mode = (source or "uploads").strip().lower()
    if mode == "uploads":
        safe_assets = [asset for asset in assets if _broll_path_ok(str(asset.get("path") or ""))]
        return match_broll(segments, safe_assets)
    queries = await _queries_for(segments[:4], api_key)
    overlays = []
    for seg, query in zip(segments[:4], queries):
        if not query:
            continue
        if mode == "pexels":
            url = search_pexels(query, pexels_key)
        else:
            url = search_openverse(query)
        if not url:
            continue
        ext = ".jpg"
        parsed = urllib.parse.urlparse(url)
        if parsed.path.lower().endswith(".png"):
            ext = ".png"
        dest = work_dir / f"broll_{len(overlays)}{ext}"
        if not _download(url, dest):
            continue
        start = float(seg.get("start", 0.0))
        end = min(float(seg.get("end", start + 2.0)), start + 3.2)
        overlays.append({
            "path": str(dest),
            "start": round(start, 3),
            "end": round(max(start + 0.6, end), 3),
            "kind": "image",
            "x": "0.5",
            "y": "0.22",
            "width_ratio": 0.72,
            "query": query,
        })
    return overlays


def compose_cover(
    frame_path: str,
    title: str,
    dest: str,
    aspect_ratio: str = "9:16",
) -> bool:
    """Fit one frame to the clip ratio and paint a big title on it."""
    try:
        from PIL import Image, ImageDraw
        from backend.video.canvas import play_res
        from backend.video_engine import get_font
    except Exception:
        return False
    if not frame_path or not os.path.exists(frame_path):
        return False
    width, height = play_res(aspect_ratio or "9:16")
    try:
        frame = Image.open(frame_path).convert("RGB")
    except Exception:
        return False
    scale = max(width / max(1, frame.width), height / max(1, frame.height))
    resized = frame.resize((max(1, int(frame.width * scale)), max(1, int(frame.height * scale))), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - width) // 2)
    top = max(0, (resized.height - height) // 2)
    canvas = resized.crop((left, top, left + width, top + height))
    veil = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    veil_draw = ImageDraw.Draw(veil)
    veil_draw.rectangle((0, int(height * 0.62), width, height), fill=(0, 0, 0, 150))
    canvas_rgba = canvas.convert("RGBA")
    canvas_rgba.alpha_composite(veil)
    draw = ImageDraw.Draw(canvas_rgba)
    text = (title or "Clip").strip()[:80]
    font_size = 84 if width >= 1400 else 72
    font = get_font("Montserrat", font_size)
    # Wrap to the canvas width.
    words = text.split()
    lines: List[str] = []
    current = ""
    for word in words:
        trial = (current + " " + word).strip()
        if draw.textlength(trial, font=font) > width - 80 and current:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    lines = lines[:3] or [text]
    y = int(height * 0.70)
    for line in lines:
        tw = draw.textlength(line, font=font)
        x = max(24, (width - tw) / 2)
        draw.text((x, y), line, font=font, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 255))
        y += int(font_size * 1.05)
    out = canvas_rgba.convert("RGB")
    if dest.lower().endswith(".png"):
        out.save(dest, "PNG")
    else:
        out.save(dest, "JPEG", quality=90)
    return os.path.exists(dest) and os.path.getsize(dest) > 500
