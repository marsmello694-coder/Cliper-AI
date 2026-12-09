"""Hide captions that are already burned into the source picture.

The band is measured on the finished canvas (1080x1920, or 1920x1080 for
landscape) after the layout crop, and before ASS titles/subtitles are drawn
so the app's own captions stay sharp on top.
"""
from typing import Any, Dict, Optional, Tuple

MODES = ("off", "blur", "cover", "zoom")


def _as_float(value: Any, default: float) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def normalize_burned_caption(
    mode: Any = "off",
    y_percent: Any = 70.0,
    height_percent: Any = 18.0,
    full_width: Any = True,
    width_percent: Any = 100.0,
) -> Dict[str, Any]:
    """Clamp a burned-caption request. Unknown modes become off."""
    cleaned = str(mode or "off").strip().lower()
    if cleaned not in MODES:
        cleaned = "off"

    y = max(0.0, min(95.0, _as_float(y_percent, 70.0)))
    height = max(4.0, min(60.0, _as_float(height_percent, 18.0)))
    if y + height > 100.0:
        height = max(4.0, 100.0 - y)
    width = max(10.0, min(100.0, _as_float(width_percent, 100.0)))
    full = _as_bool(full_width, True)
    return {
        "mode": cleaned,
        "y_percent": y,
        "height_percent": height,
        "full_width": full,
        "width_percent": 100.0 if full else width,
    }


def canvas_size(aspect_ratio: Optional[str]) -> Tuple[int, int]:
    if (aspect_ratio or "").strip().lower() == "16:9_landscape":
        return 1920, 1080
    return 1080, 1920


def _even(value: float) -> int:
    rounded = int(round(value))
    if rounded % 2:
        rounded -= 1
    return max(2, rounded)


def band_pixels(
    canvas_w: int,
    canvas_h: int,
    y_percent: float,
    height_percent: float,
    full_width: bool,
    width_percent: float,
) -> Tuple[int, int, int, int]:
    """Return x, y, w, h in even pixels, clamped inside the canvas."""
    width_pct = 100.0 if full_width else width_percent
    w = _even(canvas_w * (width_pct / 100.0))
    h = _even(canvas_h * (height_percent / 100.0))
    x = 0 if full_width else _even((canvas_w - w) / 2.0)
    y = _even(canvas_h * (y_percent / 100.0))
    if x + w > canvas_w:
        w = _even(canvas_w - x)
    if y + h > canvas_h:
        h = _even(canvas_h - y)
    x = max(0, min(x, canvas_w - 2))
    y = max(0, min(y, canvas_h - 2))
    return x, y, w, h


def append_burned_caption(
    filters: list,
    current_v: str,
    aspect_ratio: str,
    mode: Any = "off",
    y_percent: Any = 70.0,
    height_percent: Any = 18.0,
    full_width: Any = True,
    width_percent: Any = 100.0,
) -> str:
    """Insert the mask after the layout and return the new video label.

    off leaves the graph unchanged. blur uses crop + a strong boxblur + overlay.
    cover paints a dark box. zoom scales the picture above the band so the
    strip falls outside the frame.
    """
    spec = normalize_burned_caption(mode, y_percent, height_percent, full_width, width_percent)
    if spec["mode"] == "off":
        return current_v

    canvas_w, canvas_h = canvas_size(aspect_ratio)
    x, y, w, h = band_pixels(
        canvas_w,
        canvas_h,
        spec["y_percent"],
        spec["height_percent"],
        spec["full_width"],
        spec["width_percent"],
    )

    if spec["mode"] == "blur":
        # Radius must stay below half the crop or boxblur refuses the frame.
        radius = max(2, min(18, (min(w, h) // 2) - 1))
        filters.append(
            f"{current_v}split[bc_main][bc_src];"
            f"[bc_src]crop={w}:{h}:{x}:{y},boxblur={radius}:2[bc_blur];"
            f"[bc_main][bc_blur]overlay={x}:{y}[bc_masked]"
        )
        return "[bc_masked]"

    if spec["mode"] == "cover":
        filters.append(
            f"{current_v}drawbox=x={x}:y={y}:w={w}:h={h}:color=black@0.92:t=fill[bc_masked]"
        )
        return "[bc_masked]"

    # zoom: keep everything above the band and scale it back to the canvas.
    keep_h = _even(canvas_h * (spec["y_percent"] / 100.0))
    keep_h = max(_even(canvas_h * 0.45), min(keep_h, canvas_h - 2))
    filters.append(
        f"{current_v}crop={canvas_w}:{keep_h}:0:0,scale={canvas_w}:{canvas_h}:flags=lanczos[bc_masked]"
    )
    return "[bc_masked]"
