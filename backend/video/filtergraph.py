import os
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from backend.video_engine import FONTS_DIR, get_ffmpeg_safe_font_path
from backend.video.face_track import cx_expression


def _object_position_x(crop_w_expr: str, percent: float) -> str:
    """Match CSS object-position: 0% shows the left edge, 100% the right edge."""
    ratio = max(0.0, min(1.0, float(percent) / 100.0))
    return f"max(0,min(iw-ow,(iw-({crop_w_expr}))*{ratio:.4f}))"


def build_ffmpeg_filtergraph(
    aspect_ratio: str,
    background_style: str,
    face_center_ratio: float = 0.5,
    streamer_preset: str = "none",
    title_text: Optional[str] = None,
    title_position: str = "auto",
    ass_subtitles_path: Optional[str] = None,
    face_box: Optional[Dict[str, Any]] = None,
    title_y_percent: Optional[float] = None,
    crop_x_percent: Optional[float] = None,
    face_track: Optional[Dict[str, Any]] = None,
    burned_caption_mode: str = "off",
    burned_caption_y_percent: float = 70.0,
    burned_caption_height_percent: float = 18.0,
    burned_caption_full_width: bool = True,
    burned_caption_width_percent: float = 100.0,
    clip_layout: str = "auto",
    facecam_portion: Optional[float] = None,
    facecam_box: Optional[Dict[str, Any]] = None,
    facecam_corner: str = "top_right",
    zoom_punches: Optional[Sequence[Any]] = None,
    zoom_intensity: float = 2,
    progress_bar: Optional[Dict[str, Any]] = None,
) -> Tuple[str, str]:
    """
    Constructs the FFmpeg -filter_complex chain with proper aspect ratio center-cropping.
    Canvas is always 1080x1920 (9:16).
    """
    filters = []
    aspect_ratio = (aspect_ratio or "9:16").strip().lower()
    # Guarantee video presentation timestamp strictly begins at 0.000 to eliminate initial subtitle offset / delay
    filters.append("[0:v]setpts=PTS-STARTPTS[v_pts]")

    face_cx = float(face_box.get("cx", face_center_ratio)) if face_box else face_center_ratio
    face_cy = float(face_box.get("cy", 0.78 if streamer_preset in ["split_top_cam", "pip_corner"] else 0.35)) if face_box else 0.35

    # Dynamic tracking: the crop center follows the speaker over time (t) instead of
    # staying at one averaged position. Manual crop offsets always win.
    track_keys = (face_track or {}).get("keyframes") or []
    dynamic_cx: Optional[str] = None
    if crop_x_percent is None and len(track_keys) >= 2 and len({k[1] for k in track_keys}) > 1:
        dynamic_cx = cx_expression(track_keys)

    def _x_center(crop_w: str, static_cx: float) -> str:
        """Crop x so the crop is centered on the (dynamic or static) speaker position."""
        cx_term = dynamic_cx if dynamic_cx is not None else f"{static_cx:.3f}"
        return f"max(0,min(iw-{crop_w},iw*{cx_term}-{crop_w}/2))"

    from backend.video.layouts import try_layout_chain
    layout_chain = try_layout_chain(
        aspect_ratio=aspect_ratio,
        background_style=background_style,
        layout=clip_layout,
        face_cx=face_cx,
        face_cy=face_cy,
        face_box=face_box,
        face_track=face_track,
        crop_x_percent=crop_x_percent,
        facecam_portion=facecam_portion,
        facecam_box=facecam_box,
        facecam_corner=facecam_corner or "top_right",
    )

    # Webcam size for streamer layouts: a detected stationary facecam sets the crop size.
    cam_frac_split, cam_frac_pip, cam_min_px = 0.38, 0.35, 280
    if face_box and face_box.get("facecam") and float(face_box.get("h", 0) or 0) > 0:
        frac = max(0.18, min(0.6, float(face_box["h"]) * 2.8))
        cam_frac_split = cam_frac_pip = frac
        cam_min_px = 120

    dual = (face_track or {}).get("dual")
    use_dual = streamer_preset == "dual_face" and bool(dual) and (aspect_ratio or "9:16").strip().lower() == "9:16"

    # 1. Base Layout & Scaling
    # New layouts and native ratios (4:5, 1:1 file) build their own canvas.
    # Anything else, including the default auto 9:16 crop, stays on the branches below.
    if layout_chain:
        filters.append(layout_chain)
        current_v = "[layout_base]"

    elif streamer_preset == "split_top_cam":
        if aspect_ratio == "16:9":
            # 16:9 split: top cam 1080x608 (16:9) tightly cropped around face, bottom feed 1080x608 (16:9)
            cam_h = f"min(ih, max({min(cam_min_px, 240)}, ih*{cam_frac_split:.3f}))"
            cam_w = f"min(iw, ({cam_h})*16/9)"
            cam_x = f"max(0, min(iw-ow, iw*{face_cx:.3f}-ow/2))"
            cam_y = f"max(0, min(ih-oh, ih*{face_cy:.3f}-oh/2))"
            filters.append(
                f"[v_pts]split=2[cam_raw][game_raw];"
                f"[cam_raw]crop='{cam_w}':'{cam_h}':'{cam_x}':'{cam_y}',scale=1080:608:flags=lanczos[cam_box];"
                f"[game_raw]crop='min(iw,ih*16/9)':'min(ih,iw*9/16)':'(iw-min(iw,ih*16/9))/2':'(ih-min(ih,iw*9/16))/2',scale=1080:608:flags=lanczos[game_box];"
                f"[cam_box][game_box]vstack=inputs=2[both_split]"
            )
            if background_style == "blurred":
                filters.append(
                    f"[v_pts]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                    f"[bg_blurred][both_split]overlay=0:352[layout_base]"
                )
            else:
                filters.append(f"[both_split]pad=1080:1920:0:352:black[layout_base]")

        elif aspect_ratio == "1:1":
            # 1:1 split: top cam 960x960 (1:1) tightly cropped around face, bottom feed 960x960 (1:1)
            cam_h = f"min(ih, max({cam_min_px}, ih*{cam_frac_split:.3f}))"
            cam_w = f"min(iw, {cam_h})"
            cam_x = f"max(0, min(iw-ow, iw*{face_cx:.3f}-ow/2))"
            cam_y = f"max(0, min(ih-oh, ih*{face_cy:.3f}-oh/2))"
            filters.append(
                f"[v_pts]split=2[cam_raw][game_raw];"
                f"[cam_raw]crop='{cam_w}':'{cam_h}':'{cam_x}':'{cam_y}',scale=960:960:flags=lanczos[cam_box];"
                f"[game_raw]crop='min(iw,ih)':'min(iw,ih)':'(iw-min(iw,ih))/2':'(ih-min(ih,iw))/2',scale=960:960:flags=lanczos[game_box];"
                f"[cam_box][game_box]vstack=inputs=2[both_split]"
            )
            if background_style == "blurred":
                filters.append(
                    f"[v_pts]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                    f"[bg_blurred][both_split]overlay=60:0[layout_base]"
                )
            else:
                filters.append(f"[both_split]pad=1080:1920:60:0:black[layout_base]")

        elif aspect_ratio == "4:3":
            # 4:3 split: top cam 1080x810 (4:3) tightly cropped around face, bottom feed 1080x810 (4:3)
            cam_h = f"min(ih, max({cam_min_px}, ih*{cam_frac_split:.3f}))"
            cam_w = f"min(iw, ({cam_h})*4/3)"
            cam_x = f"max(0, min(iw-ow, iw*{face_cx:.3f}-ow/2))"
            cam_y = f"max(0, min(ih-oh, ih*{face_cy:.3f}-oh/2))"
            filters.append(
                f"[v_pts]split=2[cam_raw][game_raw];"
                f"[cam_raw]crop='{cam_w}':'{cam_h}':'{cam_x}':'{cam_y}',scale=1080:810:flags=lanczos[cam_box];"
                f"[game_raw]crop='min(iw,ih*4/3)':'min(ih,iw*3/4)':'(iw-min(iw,ih*4/3))/2':'(ih-min(ih,iw*3/4))/2',scale=1080:810:flags=lanczos[game_box];"
                f"[cam_box][game_box]vstack=inputs=2[both_split]"
            )
            if background_style == "blurred":
                filters.append(
                    f"[v_pts]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                    f"[bg_blurred][both_split]overlay=0:150[layout_base]"
                )
            else:
                filters.append(f"[both_split]pad=1080:1920:0:150:black[layout_base]")

        else:  # 9:16
            # 9:16 Split: full bleed 1080x1920 with crisp facecam on top and centered gameplay on bottom
            cam_h = f"min(ih, max({cam_min_px}, ih*{cam_frac_split:.3f}))"
            cam_w = f"min(iw, ({cam_h})*4/3)"
            cam_x = f"max(0, min(iw-ow, iw*{face_cx:.3f}-ow/2))"
            cam_y = f"max(0, min(ih-oh, ih*{face_cy:.3f}-oh/2))"

            game_w = "min(iw, ih*1080/1110)"
            game_h = "ih"
            game_x = "(iw-ow)/2"
            game_y = "(ih-oh)/2"

            filters.append(
                f"[v_pts]split=2[cam_raw][game_raw];"
                f"[cam_raw]crop='{cam_w}':'{cam_h}':'{cam_x}':'{cam_y}',scale=1080:810:flags=lanczos[cam_box];"
                f"[game_raw]crop='{game_w}':'{game_h}':'{game_x}':'{game_y}',scale=1080:1110:flags=lanczos[game_box];"
                f"[cam_box][game_box]vstack=inputs=2[layout_base]"
            )

        current_v = "[layout_base]"

    elif streamer_preset == "pip_corner":
        # PIP Box tightly cropped on face (320x240)
        pip_cam_h = f"min(ih, max({min(cam_min_px, 220)}, ih*{cam_frac_pip:.3f}))"
        pip_cam_w = f"min(iw, ({pip_cam_h})*4/3)"
        pip_cam_x = f"max(0, min(iw-ow, iw*{face_cx:.3f}-ow/2))"
        pip_cam_y = f"max(0, min(ih-oh, ih*{face_cy:.3f}-oh/2))"
        pip_crop = f"[pip_raw]crop='{pip_cam_w}':'{pip_cam_h}':'{pip_cam_x}':'{pip_cam_y}',scale=320:240:flags=lanczos[pip_box];"

        if aspect_ratio == "1:1":
            crop_main = "crop='min(iw,ih)':'min(iw,ih)':'(iw-min(iw,ih))/2':'(ih-min(ih,iw))/2',scale=1080:1080:flags=lanczos"
            pip_x, pip_y = 736, 444
            if background_style == "blurred":
                filters.append(
                    f"[v_pts]split=3[bg_raw][main_raw][pip_raw];"
                    f"[bg_raw]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                    f"[main_raw]{crop_main}[fg_square];"
                    f"[bg_blurred][fg_square]overlay=0:420[main_base];"
                    f"{pip_crop}"
                    f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
                )
            else:
                filters.append(
                    f"[v_pts]split=2[main_raw][pip_raw];"
                    f"[main_raw]{crop_main},pad=1080:1920:0:420:black[main_base];"
                    f"{pip_crop}"
                    f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
                )

        elif aspect_ratio == "4:3":
            crop_main = "crop='min(iw,ih*4/3)':'min(ih,iw*3/4)':'(iw-min(iw,ih*4/3))/2':'(ih-min(ih,iw*3/4))/2',scale=1080:810:flags=lanczos"
            pip_x, pip_y = 736, 579
            if background_style == "blurred":
                filters.append(
                    f"[v_pts]split=3[bg_raw][main_raw][pip_raw];"
                    f"[bg_raw]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                    f"[main_raw]{crop_main}[fg_43];"
                    f"[bg_blurred][fg_43]overlay=0:555[main_base];"
                    f"{pip_crop}"
                    f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
                )
            else:
                filters.append(
                    f"[v_pts]split=2[main_raw][pip_raw];"
                    f"[main_raw]{crop_main},pad=1080:1920:0:555:black[main_base];"
                    f"{pip_crop}"
                    f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
                )

        elif aspect_ratio == "16:9_landscape":
            crop_main = "crop='min(iw,ih*16/9)':'min(ih,iw*9/16)':'(iw-min(iw,ih*16/9))/2':'(ih-min(ih,iw*9/16))/2',scale=1920:1080:flags=lanczos"
            pip_x, pip_y = 1550, 780
            filters.append(
                f"[v_pts]split=2[main_raw][pip_raw];"
                f"[main_raw]{crop_main}[main_base];"
                f"{pip_crop}"
                f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
            )

        elif aspect_ratio == "16:9":
            crop_main = "crop='min(iw,ih*16/9)':'min(ih,iw*9/16)':'(iw-min(iw,ih*16/9))/2':'(ih-min(ih,iw*9/16))/2',scale=1080:608:flags=lanczos"
            pip_x, pip_y = 736, 676
            if background_style == "blurred":
                filters.append(
                    f"[v_pts]split=3[bg_raw][main_raw][pip_raw];"
                    f"[bg_raw]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                    f"[main_raw]{crop_main}[fg_169];"
                    f"[bg_blurred][fg_169]overlay=0:656[main_base];"
                    f"{pip_crop}"
                    f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
                )
            else:
                filters.append(
                    f"[v_pts]split=2[main_raw][pip_raw];"
                    f"[main_raw]{crop_main},pad=1080:1920:0:656:black[main_base];"
                    f"{pip_crop}"
                    f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
                )

        else:  # 9:16
            # Same object-position percent the Clip Studio preview uses.
            # Width is clamped so an already-vertical source cannot request a
            # crop wider than the frame (FFmpeg then errors, or players show black).
            pip_crop_w = "min(iw,ih*9/16)"
            if crop_x_percent is not None:
                main_x = _object_position_x(pip_crop_w, float(crop_x_percent))
            else:
                safe_cx = float(face_cx)
                if 0.46 <= safe_cx <= 0.54:
                    safe_cx = 0.50
                safe_cx = max(0.15, min(0.85, safe_cx))
                crop_ratio_safe = max(0.0, min(1.0, (safe_cx - 0.158) / 0.684))
                main_x = _object_position_x(pip_crop_w, crop_ratio_safe * 100.0)
            pip_x, pip_y = 736, 120
            filters.append(
                f"[v_pts]split=2[main_raw][pip_raw];"
                f"[main_raw]crop='{pip_crop_w}':'min(ih,iw*16/9)':'{main_x}':'max(0,(ih-oh)/2)',scale=1080:1920:flags=lanczos[main_base];"
                f"{pip_crop}"
                f"[main_base][pip_box]overlay=x={pip_x}:y={pip_y}[layout_base]"
            )

        current_v = "[layout_base]"

    elif use_dual:
        # Two speakers far apart: stack each one in a 1080x960 half (left speaker on top).
        parts = [f"[v_pts]split=2[dual_a][dual_b]"]
        for tag, person in (("a", dual["left"]), ("b", dual["right"])):
            height_frac = max(0.45, min(1.0, float(person.get("h", 0.2)) * 3.5))
            cw = f"min(iw,ih*{height_frac:.3f}*9/8)"
            ch = f"min(ih*{height_frac:.3f},iw*8/9)"
            cx = f"max(0,min(iw-ow,iw*{float(person['cx']):.4f}-ow/2))"
            cy = f"max(0,min(ih-oh,ih*{float(person['cy']):.4f}-oh*0.4))"
            parts.append(f"[dual_{tag}]crop='{cw}':'{ch}':'{cx}':'{cy}',scale=1080:960:flags=lanczos,setsar=1[dual_{tag}_box]")
        parts.append("[dual_a_box][dual_b_box]vstack=inputs=2[layout_base]")
        filters.append(";".join(parts))
        current_v = "[layout_base]"

    elif aspect_ratio == "9:16":
        # Full-bleed 9:16. Clamp the window so portrait sources (crop wider than
        # the frame) do not fail, and tag square pixels so players don't
        # letterbox the file using the source 16:9 display aspect (a black frame).
        crop_w = "min(iw,ih*9/16)"
        crop_h = "min(ih,iw*16/9)"
        if crop_x_percent is not None:
            crop_x = _object_position_x(crop_w, float(crop_x_percent))
        elif dynamic_cx is not None:
            crop_x = _x_center(crop_w, face_cx)
        else:
            safe_cx = float(face_cx)
            if 0.46 <= safe_cx <= 0.54:
                safe_cx = 0.50
            # Same 0.15–0.85 window as the Clip Studio preview.
            safe_cx = max(0.15, min(0.85, safe_cx))
            crop_ratio_safe = max(0.0, min(1.0, (safe_cx - 0.158) / 0.684))
            crop_x = _object_position_x(crop_w, crop_ratio_safe * 100.0)
        filters.append(
            f"[v_pts]crop='{crop_w}':'{crop_h}':'{crop_x}':'max(0,(ih-oh)/2)',"
            f"scale=1080:1920:flags=lanczos[layout_base]"
        )
        current_v = "[layout_base]"

    elif aspect_ratio == "1:1":
        # 1:1 Square (1080x1080) - Smart crop with speaker/object centering then scale to 1080x1080
        safe_cx = float(face_cx)
        if 0.46 <= safe_cx <= 0.54:
            safe_cx = 0.50
        safe_cx = max(0.15, min(0.85, safe_cx))
        if crop_x_percent is not None:
            x_11 = _object_position_x("min(iw,ih)", float(crop_x_percent))
        elif dynamic_cx is not None:
            x_11 = _x_center("min(iw,ih)", safe_cx)
        else:
            x_11 = f"max(0,min(iw-min(iw,ih),iw*{safe_cx:.3f}-min(iw,ih)/2))"
        crop_11 = f"crop='min(iw,ih)':'min(iw,ih)':'{x_11}':'(ih-min(iw,ih))/2',scale=1080:1080:flags=lanczos"
        if background_style == "blurred":
            filters.append(
                f"[v_pts]split=2[bg_raw][fg_raw];"
                f"[bg_raw]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                f"[fg_raw]{crop_11}[fg_square];"
                f"[bg_blurred][fg_square]overlay=0:420[layout_base]"
            )
        else:
            filters.append(
                f"[v_pts]{crop_11},pad=1080:1920:0:420:black[layout_base]"
            )
        current_v = "[layout_base]"

    elif aspect_ratio == "4:3":
        # 4:3 Standard (1080x810) - Smart crop with speaker/object centering then scale to 1080x810
        safe_cx = float(face_cx)
        if 0.46 <= safe_cx <= 0.54:
            safe_cx = 0.50
        safe_cx = max(0.15, min(0.85, safe_cx))
        if crop_x_percent is not None:
            x_43 = _object_position_x("min(iw,ih*4/3)", float(crop_x_percent))
        elif dynamic_cx is not None:
            x_43 = _x_center("ih*4/3", safe_cx)
        else:
            x_43 = f"max(0,min(iw-ih*4/3,iw*{safe_cx:.3f}-(ih*4/3)/2))"
        crop_43 = f"crop='min(iw,ih*4/3)':'min(ih,iw*3/4)':'{x_43}':'(ih-min(ih,iw*3/4))/2',scale=1080:810:flags=lanczos"
        if background_style == "blurred":
            filters.append(
                f"[v_pts]split=2[bg_raw][fg_raw];"
                f"[bg_raw]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                f"[fg_raw]{crop_43}[fg_43];"
                f"[bg_blurred][fg_43]overlay=0:555[layout_base]"
            )
        else:
            filters.append(
                f"[v_pts]{crop_43},pad=1080:1920:0:555:black[layout_base]"
            )
        current_v = "[layout_base]"

    elif aspect_ratio == "16:9_landscape":
        # True 16:9 Landscape (1920x1080)
        safe_cx = float(face_cx)
        if 0.46 <= safe_cx <= 0.54:
            safe_cx = 0.50
        safe_cx = max(0.15, min(0.85, safe_cx))
        x_169_land = _x_center("(ih*16/9)", safe_cx) if dynamic_cx else f"max(0,min(iw-ih*16/9,iw*{safe_cx:.3f}-(ih*16/9)/2))"
        crop_169_land = f"crop='min(iw,ih*16/9)':'min(ih,iw*9/16)':'{x_169_land}':'(ih-min(ih,iw*9/16))/2',scale=1920:1080:flags=lanczos"
        filters.append(
            f"[v_pts]{crop_169_land}[layout_base]"
        )
        current_v = "[layout_base]"

    else:  # 16:9 Letterbox
        # 16:9 Letterbox (1080x608) - Smart crop with speaker/object centering for ultrawide sources
        safe_cx = float(face_cx)
        if 0.46 <= safe_cx <= 0.54:
            safe_cx = 0.50
        safe_cx = max(0.15, min(0.85, safe_cx))
        if crop_x_percent is not None:
            x_169 = _object_position_x("min(iw,ih*16/9)", float(crop_x_percent))
        elif dynamic_cx is not None:
            x_169 = _x_center("(ih*16/9)", safe_cx)
        else:
            x_169 = f"max(0,min(iw-ih*16/9,iw*{safe_cx:.3f}-(ih*16/9)/2))"
        crop_169 = f"crop='min(iw,ih*16/9)':'min(ih,iw*9/16)':'{x_169}':'(ih-min(ih,iw*9/16))/2',scale=1080:608:flags=lanczos"
        if background_style == "blurred":
            filters.append(
                f"[v_pts]split=2[bg_raw][fg_raw];"
                f"[bg_raw]scale=360:640:force_original_aspect_ratio=increase,crop=360:640,boxblur=12:2,scale=1080:1920:flags=lanczos,eq=saturation=1.2:contrast=1.05[bg_blurred];"
                f"[fg_raw]{crop_169}[fg_169];"
                f"[bg_blurred][fg_169]overlay=0:656[layout_base]"
            )
        else:
            filters.append(
                f"[v_pts]{crop_169},pad=1080:1920:0:656:black[layout_base]"
            )
        current_v = "[layout_base]"

    # Hide captions already burned into the source. This runs on the finished
    # canvas (after crop/scale) and before ASS, so the app's own subtitles
    # are drawn on top of the mask. The rectangle is the same one the preview uses.
    from backend.video.burned_caption import append_burned_caption
    current_v = append_burned_caption(
        filters,
        current_v,
        aspect_ratio,
        mode=burned_caption_mode,
        y_percent=burned_caption_y_percent,
        height_percent=burned_caption_height_percent,
        full_width=burned_caption_full_width,
        width_percent=burned_caption_width_percent,
    )

    # Optional zoom punch-ins sit on the picture, under the app's own captions.
    if zoom_punches:
        from backend.video.canvas import play_res
        from backend.video.polish import append_zoom
        canvas_w, canvas_h = play_res(aspect_ratio)
        current_v = append_zoom(filters, current_v, canvas_w, canvas_h, zoom_punches, zoom_intensity)

    # 2. Subtitles & Title Burning via libass (.ass)
    # (If ass_subtitles_path is provided, it contains BOTH the title and subtitles rendered with exact matching fonts)
    if ass_subtitles_path and os.path.exists(ass_subtitles_path):
        has_dialogue = False
        try:
            with open(ass_subtitles_path, "r", encoding="utf-8", errors="ignore") as f_ass:
                has_dialogue = any(line.strip().startswith("Dialogue:") for line in f_ass)
        except Exception:
            has_dialogue = True

        if has_dialogue:
            raw_ass = str(Path(ass_subtitles_path).resolve()).replace("\\", "/")
            escaped_ass = raw_ass.replace(":", "\\:").replace("'", "'\\''")
            if FONTS_DIR.exists() and (any(FONTS_DIR.glob("*.ttf")) or any(FONTS_DIR.glob("*.otf")) or any(FONTS_DIR.glob("*.woff*"))):
                raw_fonts = str(FONTS_DIR.resolve()).replace("\\", "/")
                escaped_fonts = raw_fonts.replace("'", "'\\''").replace(":", "\\:")
                sub_filter = f"{current_v}subtitles=filename='{escaped_ass}':fontsdir='{escaped_fonts}'[v_final]"
            else:
                sub_filter = f"{current_v}subtitles=filename='{escaped_ass}'[v_final]"
            filters.append(sub_filter)
            current_v = "[v_final]"
    elif title_text and title_position != "none":
        # Fallback drawtext if no ASS was generated
        clean_title = title_text.replace("'", "").replace(":", "-").replace('"', "").strip()
        if title_y_percent is not None:
            canvas_h = 1080 if aspect_ratio == "16:9_landscape" else 1920
            y_pos = int(round(canvas_h * (float(title_y_percent) / 100.0)))
        elif streamer_preset == "split_top_cam":
            y_pos = int(round(1920 * 0.045))
        else:
            y_pos = 80 if aspect_ratio == "16:9_landscape" else (345 if aspect_ratio == "1:1" else (480 if aspect_ratio in ["4:3", "9:16"] else 581))
        box_style = "box=0"
        safe_font = get_ffmpeg_safe_font_path()
        font_arg = f":fontfile='{safe_font}'" if safe_font else ""
        title_filter = (
            f"{current_v}drawtext=text='{clean_title}'{font_arg}:fontsize=60:fontcolor=white:"
            f"x=(w-text_w)/2:y={y_pos}:borderw=2.5:bordercolor=black@0.8:{box_style}[v_with_title]"
        )
        filters.append(title_filter)
        current_v = "[v_with_title]"

    # Optional progress bar, drawn after captions so it stays on the edge.
    if progress_bar:
        from backend.video.canvas import play_res
        from backend.video.polish import append_progress_bar
        canvas_w, canvas_h = play_res(aspect_ratio)
        current_v = append_progress_bar(
            filters,
            current_v,
            canvas_w,
            canvas_h,
            position=str(progress_bar.get("position") or "bottom"),
            color=str(progress_bar.get("color") or "#FFE600"),
            thickness=float(progress_bar.get("thickness") or 10),
            duration=float(progress_bar.get("duration") or 1.0),
        )

    # Square pixels. Without this, scale keeps the source display aspect
    # (often 16:9) on a 1080x1920 frame and players paint the clip as a thin
    # strip between black bars.
    filters.append(f"{current_v}setsar=1[v_sar]")
    current_v = "[v_sar]"

    full_filter_str = ";".join(filters)
    return full_filter_str, current_v
