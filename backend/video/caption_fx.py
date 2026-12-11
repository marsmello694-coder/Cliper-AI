"""Caption motion and effects for ASS, with defaults that match the old pop style."""
from typing import Any, Dict, List, Optional


def hex_to_ass(color: Optional[str], fallback: str) -> str:
    """#RRGGBB or RRGGBB → ASS &H00BBGGRR. Empty or invalid keeps fallback."""
    if not color:
        return fallback
    text = str(color).strip().lstrip("#")
    if len(text) != 6:
        return fallback
    try:
        int(text, 16)
    except ValueError:
        return fallback
    rr, gg, bb = text[0:2], text[2:4], text[4:6]
    return f"&H00{bb.upper()}{gg.upper()}{rr.upper()}"


def apply_effect(effect: Optional[str], outline_w: float, shadow_w: float, outline_color: str, back_color: str, highlight: str):
    """Returns border_style, outline, shadow, outline_color, back_color.

    'classic' (the default) leaves the preset's outline and shadow alone.
    """
    name = (effect or "classic").strip().lower()
    border = 1
    if name in ("", "classic", "default"):
        return border, outline_w, shadow_w, outline_color, back_color
    if name == "outline":
        return 1, max(outline_w, 4.5), 0.0, outline_color, back_color
    if name == "glow":
        return 1, 8.0, 0.0, highlight, back_color
    if name == "shadow":
        return 1, 0.0, 4.0, outline_color, "&H80000000"
    if name == "box":
        return 3, 10.0, 0.0, "&H00000000", "&H96000000"
    return border, outline_w, shadow_w, outline_color, back_color


def line_position(animation: Optional[str], center_x: int, y: int) -> str:
    """Dialogue override. Pop and the other in-place effects keep \\pos."""
    name = (animation or "pop").strip().lower()
    if name == "slide_up":
        return rf"\move({center_x},{y + 40},{center_x},{y},0,200)"
    if name == "slide_down":
        return rf"\move({center_x},{max(8, y - 40)},{center_x},{y},0,200)"
    return rf"\pos({center_x},{y})"


def active_word_tag(
    animation: Optional[str],
    word: str,
    highlight: str,
    primary: str,
    outline: str,
    pop_ms: int,
    settle_ms: int,
    single_color: bool,
) -> str:
    """Override tags wrapped around the active word. Pop matches the historical tag."""
    name = (animation or "pop").strip().lower()
    hi = primary if single_color else highlight
    if name in ("", "pop"):
        return (
            r"{\c" + hi + r"\3c" + outline
            + rf"\fscx100\fscy100\t(0,{pop_ms},\fscx116\fscy116)\t({pop_ms},{settle_ms},\fscx108\fscy108)}}"
            + word
            + r"{\fscx100\fscy100\c" + primary + r"\3c" + outline + r"}"
        )
    if name == "fade":
        return (
            r"{\c" + hi + r"\alpha&HFF&\t(0,180,\alpha&H00&)}"
            + word
            + r"{\alpha&H00&\c" + primary + r"}"
        )
    if name == "zoom":
        return (
            r"{\c" + hi + r"\fscx60\fscy60\t(0,200,\fscx100\fscy100)}"
            + word
            + r"{\fscx100\fscy100\c" + primary + r"}"
        )
    if name == "blur":
        return (
            r"{\c" + hi + r"\blur6\t(0,220,\blur0)}"
            + word
            + r"{\blur0\c" + primary + r"}"
        )
    if name == "typewriter":
        return (
            r"{\c" + hi + r"\alpha&HFF&\t(0,90,\alpha&H00&)}"
            + word
            + r"{\alpha&H00&\c" + primary + r"}"
        )
    # slide_up / slide_down move the whole line; the word still takes the active color.
    return (
        r"{\c" + hi + r"}" + word + r"{\c" + primary + r"}"
    )


def retime_words(words: List[Dict[str, Any]], texts: List[str]) -> List[Dict[str, Any]]:
    """Map translated strings onto the original time span.

    Same count keeps each word's start and end. A different count shares the
    span in proportion to how long each new word is.
    """
    clean = [str(t).strip() for t in texts if str(t).strip()]
    if not words or not clean:
        return words
    if len(clean) == len(words):
        return [{**w, "word": text} for w, text in zip(words, clean)]
    start = float(words[0].get("start", 0.0))
    end = float(words[-1].get("end", start + 0.4))
    span = max(0.2, end - start)
    weights = [max(1, len(text)) for text in clean]
    total = float(sum(weights))
    cursor = start
    out = []
    for text, weight in zip(clean, weights):
        dur = span * (weight / total)
        out.append({"word": text, "start": round(cursor, 3), "end": round(cursor + dur, 3)})
        cursor += dur
    if out:
        out[-1]["end"] = round(max(out[-1]["start"] + 0.05, end), 3)
    return out


def idle_word_tag(animation: Optional[str], word: str, index: int, active_index: int) -> str:
    """Typewriter hides words that have not been reached yet."""
    if (animation or "").strip().lower() == "typewriter" and index > active_index:
        return r"{\alpha&HFF&}" + word + r"{\alpha&H00&}"
    return word
