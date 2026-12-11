"""Extra clip layouts. Returns None when the legacy filter graph should run.

Default layout "auto" on 9:16 / 1:1 / 4:3 / 16:9 / 16:9_landscape is untouched,
so existing exports stay the same. Active-speaker follow stays the existing
single face crop (it matches the still preview). Auto-stack uses two detected
faces when they are available and otherwise falls back to that same crop.
"""
from typing import Any, Dict, Optional, Tuple


def _even(value: float) -> int:
    rounded = int(round(value))
    if rounded % 2:
        rounded -= 1
    return max(2, rounded)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _dual(face_track: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not face_track:
        return None
    dual = face_track.get("dual")
    if not dual or "left" not in dual or "right" not in dual:
        return None
    return dual


def _canvas(aspect: str) -> Tuple[int, int]:
    from backend.video.canvas import play_res
    return play_res(aspect)


def try_layout_chain(
    aspect_ratio: str,
    background_style: str,
    layout: str = "auto",
    face_cx: float = 0.5,
    face_cy: float = 0.35,
    face_box: Optional[Dict[str, Any]] = None,
    face_track: Optional[Dict[str, Any]] = None,
    crop_x_percent: Optional[float] = None,
    facecam_portion: Optional[float] = None,
    facecam_box: Optional[Dict[str, Any]] = None,
    facecam_corner: str = "top_right",
) -> Optional[str]:
    """A filter snippet ending in [layout_base], or None to keep the old graph."""
    aspect = (aspect_ratio or "9:16").strip().lower()
    layout = (layout or "auto").strip().lower()
    native = aspect in ("4:5", "1:1_native", "1:1_file")
    handled = layout in {
        "full_frame", "full_person", "podcast", "auto_stack", "gaming_pip", "gaming_split",
    }
    if layout in ("", "auto", "none") and not native:
        return None
    if layout == "auto_stack" and not _dual(face_track) and not native:
        return None
    if not handled and not native:
        return None

    cw, ch = _canvas(aspect)
    if layout == "auto_stack" and not _dual(face_track):
        layout = "auto"
    if layout in ("", "auto", "none"):
        return _crop_fill(cw, ch, face_cx, "(ih-oh)/2", crop_x_percent, zoom=1.0)
    if layout == "full_person":
        cy = f"ih*{float(face_cy):.4f}-oh/2"
        return _crop_fill(cw, ch, face_cx, f"max(0,min(ih-oh,{cy}))", crop_x_percent, zoom=1.35)
    if layout == "full_frame":
        return _fit(cw, ch, background_style)
    if layout in ("podcast", "auto_stack"):
        return _stack(cw, ch, face_cx, face_cy, _dual(face_track), facecam_box)
    if layout == "gaming_split":
        portion = _clamp(float(facecam_portion if facecam_portion is not None else 0.42), 0.22, 0.58)
        return _split(cw, ch, face_cx, face_cy, face_box, facecam_box, portion)
    if layout == "gaming_pip":
        portion = _clamp(float(facecam_portion if facecam_portion is not None else 0.30), 0.16, 0.48)
        return _pip(cw, ch, face_cx, face_cy, face_box, facecam_box, portion, facecam_corner, crop_x_percent, background_style, aspect)
    return None


def _x_from_percent(percent: Optional[float], cx: float) -> str:
    if percent is not None:
        ratio = _clamp(float(percent) / 100.0, 0.0, 1.0)
        return f"max(0,min(iw-ow,(iw-ow)*{ratio:.4f}))"
    return f"max(0,min(iw-ow,iw*{float(cx):.4f}-ow/2))"


def _crop_fill(cw: int, ch: int, cx: float, y_expr: str, crop_x_percent: Optional[float], zoom: float) -> str:
    ratio = cw / float(ch)
    inv = ch / float(cw)
    z = max(1.0, float(zoom))
    crop_w = f"min(iw,ih*{ratio:.6f})/{z:.3f}"
    crop_h = f"min(ih,iw*{inv:.6f})/{z:.3f}"
    x_expr = _x_from_percent(crop_x_percent, cx)
    return (
        f"[v_pts]crop='{crop_w}':'{crop_h}':'{x_expr}':'{y_expr}',"
        f"scale={cw}:{ch}:flags=lanczos[layout_base]"
    )


def _fit(cw: int, ch: int, background: str) -> str:
    if (background or "black").strip().lower() == "blurred":
        return (
            f"[v_pts]split=2[fit_bg][fit_fg];"
            f"[fit_bg]scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},boxblur=18:2[fit_bgb];"
            f"[fit_fg]scale={cw}:{ch}:force_original_aspect_ratio=decrease[fit_fgf];"
            f"[fit_bgb][fit_fgf]overlay=(W-w)/2:(H-h)/2[layout_base]"
        )
    return (
        f"[v_pts]scale={cw}:{ch}:force_original_aspect_ratio=decrease,"
        f"pad={cw}:{ch}:(ow-iw)/2:(oh-ih)/2:black[layout_base]"
    )


def _region_crop(box: Dict[str, Any]) -> str:
    x = _clamp(float(box.get("x", 0.0)), 0.0, 0.95)
    y = _clamp(float(box.get("y", 0.0)), 0.0, 0.95)
    w = _clamp(float(box.get("w", 0.25)), 0.05, 1.0)
    h = _clamp(float(box.get("h", 0.25)), 0.05, 1.0)
    return (
        f"crop='min(iw,max(8,iw*{w:.4f}))':'min(ih,max(8,ih*{h:.4f}))':"
        f"'max(0,min(iw-ow,iw*{x:.4f}))':'max(0,min(ih-oh,ih*{y:.4f}))'"
    )


def _face_crop(cx: float, cy: float, face_box: Optional[Dict[str, Any]]) -> str:
    frac = 0.34
    if face_box and float(face_box.get("h") or 0) > 0:
        frac = _clamp(float(face_box["h"]) * 2.4, 0.18, 0.55)
    h_expr = f"min(ih,max(64,ih*{frac:.3f}))"
    w_expr = f"min(iw,{h_expr})"
    return (
        f"crop='{w_expr}':'{h_expr}':"
        f"'max(0,min(iw-ow,iw*{cx:.4f}-ow/2))':'max(0,min(ih-oh,ih*{cy:.4f}-oh/2))'"
    )


def _stack(cw: int, ch: int, cx: float, cy: float, dual: Optional[Dict[str, Any]], facecam_box: Optional[Dict[str, Any]]) -> str:
    half = _even(ch / 2.0)
    bot_h = ch - half
    if bot_h % 2:
        bot_h -= 1
        half = ch - bot_h
    if dual:
        top = _face_crop(float(dual["left"].get("cx", 0.35)), float(dual["left"].get("cy", 0.4)), dual["left"])
        bot = _face_crop(float(dual["right"].get("cx", 0.65)), float(dual["right"].get("cy", 0.4)), dual["right"])
    elif facecam_box:
        top = _region_crop(facecam_box)
        bot = _face_crop(cx, min(0.85, cy + 0.25), None)
    else:
        top = _face_crop(0.35 if cx >= 0.5 else cx, 0.38, None)
        bot = _face_crop(0.65 if cx <= 0.5 else cx, 0.62, None)
    return (
        f"[v_pts]split=2[pod_a][pod_b];"
        f"[pod_a]{top},scale={cw}:{half}:flags=lanczos,setsar=1[pod_top];"
        f"[pod_b]{bot},scale={cw}:{bot_h}:flags=lanczos,setsar=1[pod_bot];"
        f"[pod_top][pod_bot]vstack=inputs=2[layout_base]"
    )


def _split(cw: int, ch: int, cx: float, cy: float, face_box: Optional[Dict[str, Any]], facecam_box: Optional[Dict[str, Any]], portion: float) -> str:
    top_h = _even(ch * portion)
    bot_h = ch - top_h
    cam = _region_crop(facecam_box) if facecam_box else _face_crop(cx, cy, face_box)
    game_ratio = cw / float(bot_h)
    return (
        f"[v_pts]split=2[spl_cam][spl_game];"
        f"[spl_cam]{cam},scale={cw}:{top_h}:flags=lanczos,setsar=1[spl_top];"
        f"[spl_game]crop='min(iw,ih*{game_ratio:.6f})':'min(ih,iw/{game_ratio:.6f})':'(iw-ow)/2':'(ih-oh)/2',"
        f"scale={cw}:{bot_h}:flags=lanczos,setsar=1[spl_bot];"
        f"[spl_top][spl_bot]vstack=inputs=2[layout_base]"
    )


def _pip_xy(cw: int, ch: int, pip_w: int, pip_h: int, corner: str) -> Tuple[int, int]:
    margin = 24
    corner = (corner or "top_right").strip().lower()
    if corner == "top_left":
        return margin, margin
    if corner == "bottom_left":
        return margin, max(margin, ch - pip_h - margin)
    if corner == "bottom_right":
        return max(margin, cw - pip_w - margin), max(margin, ch - pip_h - margin)
    return max(margin, cw - pip_w - margin), margin


def _pip(
    cw: int,
    ch: int,
    cx: float,
    cy: float,
    face_box: Optional[Dict[str, Any]],
    facecam_box: Optional[Dict[str, Any]],
    portion: float,
    corner: str,
    crop_x_percent: Optional[float],
    background: str,
    aspect: str,
) -> str:
    pip_w = _even(cw * portion)
    pip_h = _even(pip_w * 0.75)
    px, py = _pip_xy(cw, ch, pip_w, pip_h, corner)
    cam = _region_crop(facecam_box) if facecam_box else _face_crop(cx, cy, face_box)
    ratio = cw / float(ch)
    inv = ch / float(cw)
    x_expr = _x_from_percent(crop_x_percent, cx)
    main_crop = (
        f"crop='min(iw,ih*{ratio:.6f})':'min(ih,iw*{inv:.6f})':'{x_expr}':'(ih-oh)/2',"
        f"scale={cw}:{ch}:flags=lanczos"
    )
    _ = (background, aspect)
    return (
        f"[v_pts]split=2[pip_main][pip_cam];"
        f"[pip_main]{main_crop}[pip_base];"
        f"[pip_cam]{cam},scale={pip_w}:{pip_h}:flags=lanczos[pip_box];"
        f"[pip_base][pip_box]overlay=x={px}:y={py}[layout_base]"
    )
