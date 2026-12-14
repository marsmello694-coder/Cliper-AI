"""Twitch chat replay → heatmap bumps for the moment picker.

Chat is optional. If the download fails, the heatmap that was already built
(audio energy) is returned unchanged.
"""
from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.video.polish import chat_heatmap, merge_heatmaps, parse_chat_messages

logger = logging.getLogger(__name__)

# Public web-client id used by the Twitch website. No user key.
_CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"
_GQL = """
query VideoComments($id: ID!, $cursor: Cursor) {
  video(id: $id) {
    comments(after: $cursor) {
      edges {
        cursor
        node {
          contentOffsetSeconds
          message { fragments { text } }
        }
      }
      pageInfo { hasNextPage }
    }
  }
}
"""


def _vod_id(url: str) -> Optional[str]:
    text = str(url or "")
    for marker in ("/videos/", "video=v", "videos/"):
        if marker in text:
            tail = text.split(marker, 1)[1]
            digits = ""
            for ch in tail:
                if ch.isdigit():
                    digits += ch
                elif digits:
                    break
            if digits:
                return digits
    return None


def _gql_page(video_id: str, cursor: Optional[str]) -> Optional[dict]:
    import requests
    body = {
        "query": _GQL,
        "variables": {"id": video_id, "cursor": cursor},
    }
    res = requests.post(
        "https://gql.twitch.tv/gql",
        json=body,
        timeout=12,
        headers={
            "Client-ID": _CLIENT_ID,
            "Content-Type": "application/json",
            "User-Agent": "CliperAI/1.0",
        },
    )
    if res.status_code != 200:
        return None
    return res.json()


def download_chat_gql(url: str, limit_pages: int = 12) -> List[Dict[str, Any]]:
    video_id = _vod_id(url)
    if not video_id:
        return []
    messages: List[Dict[str, Any]] = []
    cursor = None
    try:
        for _ in range(limit_pages):
            payload = _gql_page(video_id, cursor)
            video = ((payload or {}).get("data") or {}).get("video") or {}
            comments = video.get("comments") or {}
            edges = comments.get("edges") or []
            if not edges:
                break
            messages.extend(parse_chat_messages(edges))
            page = comments.get("pageInfo") or {}
            if not page.get("hasNextPage"):
                break
            cursor = edges[-1].get("cursor")
            if not cursor:
                break
    except Exception as exc:
        logger.info("Twitch chat GraphQL skipped: %s", exc)
        return messages
    return messages


def download_chat_ytdlp(url: str) -> List[Dict[str, Any]]:
    """yt-dlp writes Twitch rechat when the site exposes it. Missing files are fine."""
    try:
        work = Path(tempfile.mkdtemp(prefix="twitch_chat_"))
        cmd = [
            "yt-dlp", "--skip-download", "--no-warnings",
            "--write-subs", "--sub-langs", "rechat",
            "--write-comments",
            "-o", str(work / "chat"),
            url,
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=40)
        blobs = []
        for path in work.glob("*"):
            if path.suffix.lower() not in {".json", ".jsonl"} and "chat" not in path.name.lower():
                if path.stat().st_size > 2_000_000:
                    continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if text.strip().startswith("{") or text.strip().startswith("["):
                blobs.append(text)
        messages: List[Dict[str, Any]] = []
        for blob in blobs:
            messages.extend(parse_chat_messages(blob))
        return messages
    except Exception as exc:
        logger.info("yt-dlp chat skipped: %s", exc)
        return []


def boost_heatmap_with_chat(
    url: str,
    duration: float,
    heatmap: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Download chat, turn spikes into heatmap points, and add them to `heatmap`."""
    messages = download_chat_gql(url)
    if len(messages) < 8:
        extra = download_chat_ytdlp(url)
        if len(extra) > len(messages):
            messages = extra
    if not messages:
        return heatmap
    spikes = chat_heatmap(messages, duration)
    if not spikes:
        return heatmap
    logger.info("Twitch chat: %s messages, %s spike bins", len(messages), len(spikes))
    return merge_heatmaps(heatmap or [], spikes, weight=0.45)
