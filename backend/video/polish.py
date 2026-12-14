"""Optional Clip Studio polish. Every helper is a no-op unless a feature is on.

Cuts, keyword picks, emoji, zoom, the progress bar, voice filters, chat spikes,
and B-roll matching live here so the default filter graph and captions stay
the same when the new settings are left off.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from backend.video.caption_fx import hex_to_ass

# Spoken fillers the silence cutter drops. "you know" is a two-word phrase.
FILLER_TOKENS = {
    "eee", "ee", "emm", "em", "anu", "uh", "um", "uhm", "ehm", "hmm", "err", "ah", "eh",
}
FILLER_PHRASES = (("you", "know"),)

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "to", "of", "in", "on", "for", "with", "at",
    "from", "by", "is", "are", "was", "were", "be", "it", "this", "that", "i", "you",
    "we", "they", "he", "she", "my", "your", "our", "not", "so", "if", "as", "do",
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "aku", "saya", "kamu", "kita",
    "ada", "ya", "nggak", "tidak", "untuk", "dengan", "atau", "juga", "sudah", "akan",
    "kalau", "karena", "pada", "dalam", "bisa", "aja", "sih", "dong", "lah", "kan",
}

# Short visual words → one color emoji. The preview draws the character.
# The file draws the same character with the emoji font the title banner uses.
EMOJI_MAP = {
    "money": "💰", "uang": "💰", "duit": "💰", "cash": "💰", "rich": "💰", "milyar": "💰",
    "love": "❤️", "cinta": "❤️", "sayang": "❤️", "heart": "❤️",
    "fire": "🔥", "panas": "🔥", "viral": "🔥", "gila": "🔥", "keren": "🔥",
    "win": "🏆", "winner": "🏆", "juara": "🏆", "menang": "🏆",
    "laugh": "😂", "lucu": "😂", "ketawa": "😂", "haha": "😂", "lol": "😂", "lul": "😂",
    "sad": "😢", "sedih": "😢", "nangis": "😢", "cry": "😢",
    "wow": "😮", "kaget": "😮", "shock": "😮", "anjir": "😮", "astaga": "😮",
    "secret": "🤫", "rahasia": "🤫",
    "idea": "💡", "ide": "💡", "tips": "💡", "tip": "💡",
    "fast": "⚡", "cepat": "⚡", "kilat": "⚡",
    "time": "⏰", "waktu": "⏰", "jam": "⏰",
    "danger": "⚠️", "bahaya": "⚠️", "awas": "⚠️",
    "stop": "🛑", "jangan": "🛑",
    "yes": "✅", "benar": "✅", "betul": "✅",
    "no": "❌", "salah": "❌",
    "food": "🍜", "makan": "🍜", "makanan": "🍜",
    "game": "🎮", "gaming": "🎮", "main": "🎮",
    "music": "🎵", "lagu": "🎵", "musik": "🎵",
    "camera": "📷", "video": "🎬", "film": "🎬",
    "phone": "📱", "hp": "📱", "telepon": "📱",
    "star": "⭐", "bintang": "⭐",
    "rocket": "🚀", "grow": "📈", "naik": "📈",
    "brain": "🧠", "pintar": "🧠", "belajar": "🧠",
    "question": "❓", "kenapa": "❓", "mengapa": "❓",
    "clip": "🎬", "pog": "😮", "king": "👑", "raja": "👑",
    "god": "✨", "ampun": "🙏", "please": "🙏", "tolong": "🙏",
    "world": "🌍", "dunia": "🌍",
    "home": "🏠", "rumah": "🏠",
    "car": "🚗", "mobil": "🚗",
    "dead": "💀", "mati": "💀",
    "cool": "😎", "keren": "😎",
    "angry": "😡", "marah": "😡",
    "hundred": "💯", "perfect": "💯", "sempurna": "💯",
}

CHAT_BOOST_WORDS = {"clip", "lul", "pog", "pogchamp", "kekw", "omegalul", "poggers", "letsgo"}

DUB_VOICES = {
    "en": "en-US-AriaNeural",
    "id": "id-ID-GadisNeural",
    "es": "es-ES-ElviraNeural",
    "ja": "ja-JP-NanamiNeural",
    "ko": "ko-KR-SunHiNeural",
    "pt": "pt-BR-FranciscaNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
    "ar": "ar-SA-ZariyahNeural",
}

Range = Tuple[float, float]


def _token(word: str) -> str:
    return re.sub(r"[^a-zA-Z0-9']", "", str(word or "")).lower().strip("'")


def _as_ranges(raw: Optional[Sequence[Any]]) -> List[Range]:
    out: List[Range] = []
    for item in raw or []:
        if isinstance(item, dict):
            start = item.get("start", item.get("start_time"))
            end = item.get("end", item.get("end_time"))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            start, end = item[0], item[1]
        else:
            continue
        try:
            a = float(start)
            b = float(end)
        except (TypeError, ValueError):
            continue
        if b - a >= 0.05:
            out.append((a, b))
    return out


def _merge_ranges(ranges: Sequence[Range], duration: float) -> List[Range]:
    clipped = []
    for start, end in ranges:
        a = max(0.0, min(duration, start))
        b = max(0.0, min(duration, end))
        if b - a >= 0.04:
            clipped.append((a, b))
    clipped.sort()
    merged: List[Range] = []
    for start, end in clipped:
        if merged and start <= merged[-1][1] + 0.02:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _filler_spans(words: Sequence[Dict[str, Any]]) -> List[Range]:
    spans: List[Range] = []
    cleaned = [(_token(w.get("word", "")), float(w.get("start", 0.0)), float(w.get("end", 0.0))) for w in words]
    i = 0
    while i < len(cleaned):
        token, start, end = cleaned[i]
        if i + 1 < len(cleaned):
            nxt, n_start, n_end = cleaned[i + 1]
            if (token, nxt) in FILLER_PHRASES:
                spans.append((start, max(end, n_end)))
                i += 2
                continue
        if token in FILLER_TOKENS:
            spans.append((start, max(end, start + 0.08)))
        i += 1
    return spans


def _silence_spans(words: Sequence[Dict[str, Any]], duration: float, gap: float, pad: float) -> List[Range]:
    if duration <= 0:
        return []
    ordered = sorted(words, key=lambda w: float(w.get("start", 0.0)))
    spans: List[Range] = []
    if not ordered:
        return spans
    first = float(ordered[0].get("start", 0.0))
    if first > gap:
        spans.append((0.0, max(0.0, first - pad)))
    for prev, nxt in zip(ordered, ordered[1:]):
        prev_end = float(prev.get("end", prev.get("start", 0.0)))
        nxt_start = float(nxt.get("start", prev_end))
        hole = nxt_start - prev_end
        if hole > gap:
            spans.append((prev_end + pad, nxt_start - pad))
    last_end = float(ordered[-1].get("end", ordered[-1].get("start", 0.0)))
    if duration - last_end > gap:
        spans.append((min(duration, last_end + pad), duration))
    return [(a, b) for a, b in spans if b - a >= 0.08]


def plan_removals(
    words: Sequence[Dict[str, Any]],
    duration: float,
    *,
    remove_silence: bool = False,
    silence_gap: float = 0.45,
    pad: float = 0.06,
    remove_fillers: bool = False,
    struck: Optional[Sequence[Any]] = None,
) -> List[Range]:
    """Intervals to delete, in the same timeline as `words`. Empty when every switch is off."""
    duration = max(0.0, float(duration or 0.0))
    if duration <= 0:
        return []
    if not remove_silence and not remove_fillers and not struck:
        return []
    ranges: List[Range] = []
    if remove_silence:
        ranges.extend(_silence_spans(words, duration, max(0.2, float(silence_gap)), max(0.0, float(pad))))
    if remove_fillers:
        ranges.extend(_filler_spans(words))
    ranges.extend(_as_ranges(struck))
    merged = _merge_ranges(ranges, duration)
    # Never delete the whole clip. Leave at least a short piece.
    kept = keep_segments(merged, duration)
    if sum(b - a for a, b in kept) < 0.45:
        return []
    return merged


def keep_segments(removals: Sequence[Range], duration: float) -> List[Range]:
    duration = max(0.0, float(duration or 0.0))
    if duration <= 0:
        return []
    if not removals:
        return [(0.0, duration)]
    keeps: List[Range] = []
    cursor = 0.0
    for start, end in removals:
        if start > cursor + 0.02:
            keeps.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < duration - 0.02:
        keeps.append((cursor, duration))
    return [(a, b) for a, b in keeps if b - a >= 0.04]


def timeline_changed(keeps: Sequence[Range], duration: float, epsilon: float = 0.08) -> bool:
    if not keeps:
        return False
    if len(keeps) == 1 and keeps[0][0] <= epsilon and abs(keeps[0][1] - duration) <= epsilon:
        return False
    return True


def kept_duration(keeps: Sequence[Range]) -> float:
    return round(sum(max(0.0, b - a) for a, b in keeps), 3)


def select_expression(keeps: Sequence[Range]) -> str:
    """FFmpeg select/aselect expression. Commas are escaped for filter graphs."""
    parts = [f"between(t\\,{a:.3f}\\,{b:.3f})" for a, b in keeps if b > a]
    return "+".join(parts) if parts else "between(t\\,0\\,0.1)"


def remap_time(t: float, keeps: Sequence[Range]) -> float:
    """Source time → time on the compacted clip. Times inside a cut snap forward."""
    acc = 0.0
    value = float(t)
    for start, end in keeps:
        if value <= start:
            return round(acc, 3)
        if value <= end:
            return round(acc + (value - start), 3)
        acc += end - start
    return round(acc, 3)


def remap_words(words: Sequence[Dict[str, Any]], keeps: Sequence[Range]) -> List[Dict[str, Any]]:
    """Drop words that sit inside a cut and shift the rest so captions match the new picture."""
    if not keeps:
        return []
    out: List[Dict[str, Any]] = []
    for word in words:
        start = float(word.get("start", 0.0))
        end = float(word.get("end", start + 0.1))
        mid = (start + end) / 2.0
        if not any(a - 0.02 <= mid <= b + 0.02 for a, b in keeps):
            continue
        new_start = remap_time(start, keeps)
        new_end = remap_time(end, keeps)
        if new_end <= new_start:
            new_end = new_start + 0.08
        copied = dict(word)
        copied["start"] = round(new_start, 3)
        copied["end"] = round(new_end, 3)
        out.append(copied)
    return out


def pick_keyword_index(words: Sequence[str], preferred: Optional[Iterable[str]] = None) -> int:
    """One important word in a caption line. Preferred hits win, then the longest real word."""
    tokens = [_token(w) for w in words]
    if not tokens:
        return -1
    wanted = {_token(w) for w in (preferred or []) if _token(w)}
    for idx, token in enumerate(tokens):
        if token and token in wanted and token not in FILLER_TOKENS:
            return idx
    best = -1
    best_score = 0
    for idx, token in enumerate(tokens):
        if not token or token in STOPWORDS or token in FILLER_TOKENS:
            continue
        score = len(token)
        if token[:1].isalpha() and any(ch.isdigit() for ch in token):
            score += 2
        if score > best_score:
            best = idx
            best_score = score
    if best >= 0:
        return best
    # A line of only small words still highlights the longest one.
    longest = max(range(len(tokens)), key=lambda i: len(tokens[i]))
    return longest if tokens[longest] else -1


def keyword_ass(word: str, color: Optional[str], scale: int) -> str:
    """Bigger, differently colored word. Tags reset so the next word is normal."""
    ass_color = hex_to_ass(color, "&H002E2EFF")
    size = max(105, min(160, int(scale or 124)))
    return (
        r"{\c" + ass_color + rf"\fscx{size}\fscy{size}}}"
        + word
        + r"{\fscx100\fscy100}"
    )


def emoji_for_word(word: str, overrides: Optional[Dict[str, str]] = None) -> str:
    token = _token(word)
    if not token:
        return ""
    if overrides:
        for key, value in overrides.items():
            if _token(key) == token and str(value).strip():
                return str(value).strip()
    return EMOJI_MAP.get(token, "")


def zoom_amount(intensity: float) -> float:
    level = int(round(float(intensity or 2)))
    return {1: 1.08, 2: 1.16, 3: 1.28}.get(max(1, min(3, level)), 1.16)


def punch_windows(
    words: Sequence[Dict[str, Any]],
    duration: float,
    *,
    preferred: Optional[Iterable[str]] = None,
    window: float = 0.42,
    limit: int = 6,
) -> List[Range]:
    """Short zoom hits on emphasized words, spread at least 1.1s apart."""
    if not words or duration <= 0.4:
        return []
    # Group into the same 1–3 word lines the captions use, loosely.
    lines: List[List[Dict[str, Any]]] = []
    bucket: List[Dict[str, Any]] = []
    for word in sorted(words, key=lambda w: float(w.get("start", 0.0))):
        if bucket and float(word.get("start", 0.0)) - float(bucket[-1].get("end", 0.0)) >= 0.38:
            lines.append(bucket)
            bucket = []
        bucket.append(word)
        if len(bucket) >= 3:
            lines.append(bucket)
            bucket = []
    if bucket:
        lines.append(bucket)
    hits: List[float] = []
    for line in lines:
        idx = pick_keyword_index([str(w.get("word", "")) for w in line], preferred)
        if idx < 0:
            continue
        hits.append(float(line[idx].get("start", 0.0)))
    chosen: List[Range] = []
    last = -10.0
    span = max(0.25, float(window))
    for t in hits:
        if t - last < 1.1:
            continue
        start = max(0.0, t)
        end = min(duration, start + span)
        if end - start >= 0.2:
            chosen.append((round(start, 3), round(end, 3)))
            last = t
        if len(chosen) >= limit:
            break
    return chosen


def append_zoom(
    filters: List[str],
    current: str,
    width: int,
    height: int,
    punches: Sequence[Range],
    intensity: float,
) -> str:
    if not punches:
        return current
    extra = zoom_amount(intensity) - 1.0
    parts = "+".join(f"between(t\\,{a:.3f}\\,{b:.3f})" for a, b in punches)
    zoom = f"1+{extra:.3f}*({parts})"
    filters.append(
        f"{current}crop=w='iw/({zoom})':h='ih/({zoom})':x='(in_w-out_w)/2':y='(in_h-out_h)/2',"
        f"scale={int(width)}:{int(height)}:flags=lanczos[v_zoom]"
    )
    return "[v_zoom]"


def append_progress_bar(
    filters: List[str],
    current: str,
    width: int,
    height: int,
    *,
    position: str = "bottom",
    color: str = "#FFE600",
    thickness: float = 10,
    duration: float = 1.0,
) -> str:
    thick = max(4, min(36, int(round(float(thickness or 10)))))
    y = 0 if str(position).lower() == "top" else max(0, int(height) - thick)
    rgb = re.sub(r"[^0-9A-Fa-f]", "", str(color or "FFE600"))
    if len(rgb) != 6:
        rgb = "FFE600"
    dur = max(0.2, float(duration or 0.2))
    filters.append(
        f"{current}drawbox=x=0:y={y}:w='min(iw\\,iw*t/{dur:.3f})':h={thick}:"
        f"color=0x{rgb.upper()}@1:t=fill[v_progress]"
    )
    return "[v_progress]"


def voice_filter_chain(denoise: bool, loudnorm: bool) -> str:
    """Extra audio filters. Empty string keeps the existing volume chain."""
    parts: List[str] = []
    if denoise:
        parts.append("afftdn=nr=12:nf=-25:tn=1")
    if loudnorm:
        parts.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    return ",".join(parts)


def sentence_groups(words: Sequence[Dict[str, Any]], max_words: int = 14) -> List[Dict[str, Any]]:
    """Spoken lines used for dubbing and B-roll. Times stay on the clip timeline."""
    ordered = sorted(words, key=lambda w: float(w.get("start", 0.0)))
    groups: List[List[Dict[str, Any]]] = []
    bucket: List[Dict[str, Any]] = []
    for word in ordered:
        text = str(word.get("word", "")).strip()
        if not text:
            continue
        if bucket:
            pause = float(word.get("start", 0.0)) - float(bucket[-1].get("end", 0.0))
            ended = str(bucket[-1].get("word", "")).rstrip().endswith((".", "?", "!"))
            if pause >= 0.55 or ended or len(bucket) >= max_words:
                groups.append(bucket)
                bucket = []
        bucket.append(word)
    if bucket:
        groups.append(bucket)
    out = []
    for group in groups:
        out.append({
            "start": round(float(group[0].get("start", 0.0)), 3),
            "end": round(float(group[-1].get("end", group[0].get("start", 0.0))), 3),
            "text": " ".join(str(w.get("word", "")).strip() for w in group).strip(),
            "words": [dict(w) for w in group],
        })
    return [g for g in out if g["text"]]


def atempo_filters(spoken: float, target: float) -> str:
    """Speed factor so `spoken` seconds of TTS lands on `target` seconds. Chained inside 0.5–2.0."""
    spoken = max(0.05, float(spoken))
    target = max(0.05, float(target))
    speed = spoken / target
    # Leave a little air rather than slowing speech to a crawl.
    speed = max(0.6, min(2.4, speed))
    factors: List[float] = []
    remaining = speed
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(remaining)
    return ",".join(f"atempo={f:.4f}" for f in factors)


def dub_voice(language: str) -> str:
    return DUB_VOICES.get((language or "en").strip().lower()[:2], DUB_VOICES["en"])


def parse_chat_messages(payload: Any) -> List[Dict[str, Any]]:
    """Twitch replay comments, yt-dlp live_chat JSON, or a plain list of {time, text}."""
    messages: List[Dict[str, Any]] = []

    def _add(t: Any, text: Any) -> None:
        try:
            sec = float(t)
        except (TypeError, ValueError):
            return
        body = str(text or "").strip()
        if body:
            messages.append({"time": sec, "text": body})

    def _walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                _walk(item)
            return
        if not isinstance(node, dict):
            return
        if "time" in node and ("text" in node or "message" in node):
            text = node.get("text")
            if text is None and isinstance(node.get("message"), str):
                text = node.get("message")
            _add(node.get("time"), text)
        offset = node.get("content_offset_seconds", node.get("contentOffsetSeconds"))
        message = node.get("message")
        if offset is not None and isinstance(message, dict):
            frags = message.get("fragments") or []
            text = "".join(str(f.get("text", "")) for f in frags if isinstance(f, dict))
            if not text:
                text = str(message.get("body") or "")
            _add(offset, text)
        commenter = node.get("commenter")
        if offset is not None and commenter is not None and isinstance(node.get("message"), str):
            _add(offset, node.get("message"))
        for key in ("comments", "edges", "data", "replayChatItemAction", "actions"):
            if key in node:
                _walk(node[key])
        if "node" in node:
            _walk(node["node"])

    if isinstance(payload, str):
        import json
        text = payload.strip()
        if not text:
            return []
        try:
            _walk(json.loads(text))
            return messages
        except json.JSONDecodeError:
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    _walk(json.loads(line))
                except json.JSONDecodeError:
                    continue
            return messages
    _walk(payload)
    return messages


def chat_heatmap(messages: Sequence[Dict[str, Any]], duration: float, bin_sec: float = 5.0) -> List[Dict[str, float]]:
    """0–1 chat activity per bin. CLIP / LUL / POG add an extra bump in that bin."""
    duration = max(0.0, float(duration or 0.0))
    if duration <= 0 or not messages:
        return []
    step = max(1.0, float(bin_sec))
    bins = max(1, int(duration / step) + 1)
    counts = [0.0] * bins
    for msg in messages:
        t = float(msg.get("time", 0.0))
        if t < 0 or t > duration + step:
            continue
        idx = min(bins - 1, int(t / step))
        counts[idx] += 1.0
        tokens = {_token(part) for part in str(msg.get("text", "")).split()}
        if tokens & CHAT_BOOST_WORDS:
            counts[idx] += 3.0
    peak = max(counts) or 1.0
    points = []
    for i, count in enumerate(counts):
        if count <= 0:
            continue
        start = round(i * step, 3)
        end = round(min(duration, start + step), 3)
        if end <= start:
            continue
        points.append({
            "start_time": start,
            "end_time": end,
            "value": round(min(1.0, count / peak), 4),
        })
    return points


def merge_heatmaps(
    base: Sequence[Dict[str, Any]],
    extra: Sequence[Dict[str, Any]],
    weight: float = 0.45,
) -> List[Dict[str, float]]:
    """Add chat energy onto the heatmap the moment picker already reads. Base wins when chat is empty."""
    if not extra:
        return [dict(p) for p in base]
    if not base:
        return [dict(p) for p in extra]
    w = max(0.0, min(1.0, float(weight)))

    def _at(points: Sequence[Dict[str, Any]], t: float) -> float:
        for point in points:
            if float(point.get("start_time", 0.0)) <= t < float(point.get("end_time", 0.0)):
                return float(point.get("value", 0.0))
        return 0.0

    merged = []
    for point in base:
        start = float(point.get("start_time", 0.0))
        end = float(point.get("end_time", start))
        mid = (start + end) / 2.0
        value = float(point.get("value", 0.0)) + w * _at(extra, mid)
        copied = dict(point)
        copied["value"] = round(min(1.0, value), 4)
        merged.append(copied)
    return merged


def _name_tokens(name: str) -> set:
    return {tok for tok in re.split(r"[^a-zA-Z0-9]+", str(name or "").lower()) if len(tok) > 2}


def match_broll(
    segments: Sequence[Dict[str, Any]],
    assets: Sequence[Dict[str, Any]],
    *,
    limit: int = 4,
    max_len: float = 3.2,
) -> List[Dict[str, Any]]:
    """Pair spoken lines with uploaded pictures/videos by filename. Empty when nothing matches."""
    if not segments or not assets:
        return []
    picks: List[Dict[str, Any]] = []
    used: set = set()
    for seg in segments:
        text_tokens = _name_tokens(seg.get("text", ""))
        if not text_tokens:
            continue
        best = None
        best_score = 0
        for asset in assets:
            path = str(asset.get("path") or "")
            if not path or path in used:
                continue
            score = len(text_tokens & _name_tokens(asset.get("name") or path))
            if score > best_score:
                best = asset
                best_score = score
        if not best or best_score <= 0:
            continue
        start = float(seg.get("start", 0.0))
        end = min(float(seg.get("end", start + 1.0)), start + max_len)
        if end - start < 0.4:
            continue
        used.add(str(best.get("path")))
        picks.append({
            "path": str(best.get("path")),
            "name": str(best.get("name") or ""),
            "kind": "video" if re.search(r"\.(mp4|webm|mov|mkv)$", str(best.get("path")), re.I) else "image",
            "start": round(start, 3),
            "end": round(end, 3),
            "query": " ".join(list(text_tokens)[:3]),
        })
        if len(picks) >= limit:
            break
    return picks


def keyword_query(text: str) -> str:
    words = [_token(w) for w in str(text or "").split()]
    useful = [w for w in words if w and w not in STOPWORDS and w not in FILLER_TOKENS and len(w) > 2]
    if not useful:
        useful = [w for w in words if w][:2]
    return " ".join(useful[:3])
