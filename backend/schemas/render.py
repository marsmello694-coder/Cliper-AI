from typing import List, Optional, Dict, Any
from pydantic import BaseModel, model_validator

from backend.video.burned_caption import normalize_burned_caption

class RenderSettingsModel(BaseModel):
    aspect_ratio: str = "9:16"
    background_style: str = "black"
    enable_face_tracking: bool = True
    streamer_preset: str = "none"
    facecam_position: Optional[str] = "auto"
    title_text: Optional[str] = None
    title_prefix: Optional[str] = ""
    title_suffix: Optional[str] = ""
    file_name_prefix: Optional[str] = ""
    file_name_suffix: Optional[str] = ""
    title_position: str = "auto"
    title_duration: Optional[str] = "entire"
    subtitles_enabled: Optional[bool] = True
    caption_style: str = "viral_pop"
    caption_font: str = "Outfit"
    title_font: Optional[str] = "Outfit"
    font_size: str = "medium"
    title_font_size: Optional[str] = "medium"
    font_size_px: Optional[int] = None
    title_font_size_px: Optional[int] = None
    text_case: str = "uppercase"
    title_text_case: Optional[str] = "uppercase"
    title_y_percent: Optional[float] = None
    title_x_percent: Optional[float] = 50.0
    crop_x_percent: Optional[float] = None
    subtitle_y_percent: Optional[float] = None
    subtitle_offset_seconds: Optional[float] = 0.0
    subtitle_position_mode: Optional[str] = "bottom"
    # "whisper": transcribe each clip for word timings (most accurate, slower).
    # "captions": reuse word timings from the video's captions when available (fast),
    # falling back to Whisper when the captions have none.
    subtitle_source: Optional[str] = "whisper"
    subtitle_center_y_percent: Optional[float] = 50.0
    # Background Music
    bgm_enabled: Optional[bool] = False
    bgm_file_path: Optional[str] = None
    bgm_volume: Optional[float] = 25.0
    bgm_start_offset: Optional[float] = 0.0
    # Hook SFX
    hook_sfx_enabled: Optional[bool] = False
    hook_sfx_file_path: Optional[str] = None
    hook_sfx_volume: Optional[float] = 100.0
    # Raw Audio / Voice Boost
    original_audio_volume: Optional[float] = 100.0
    # Watermark
    watermark_enabled: Optional[bool] = False
    watermark_type: Optional[str] = "image"
    watermark_file_path: Optional[str] = None
    watermark_text: Optional[str] = None
    watermark_size: Optional[float] = 20.0
    watermark_opacity: Optional[float] = 80.0
    watermark_x: Optional[float] = 90.0
    watermark_y: Optional[float] = 8.0
    hardware_accel: Optional[str] = "auto"
    # Hide captions already burned into the source picture.
    # mode: off | blur | cover | zoom
    burned_caption_mode: Optional[str] = "off"
    burned_caption_y_percent: Optional[float] = 70.0
    burned_caption_height_percent: Optional[float] = 18.0
    burned_caption_full_width: Optional[bool] = True
    burned_caption_width_percent: Optional[float] = 100.0
    # Multi-Segment Merged Highlight Video
    render_mode: Optional[str] = "separate"  # "separate" | "merged"
    compilation_title: Optional[str] = None
    # Layouts. "auto" keeps the existing crop. See backend/video/layouts.py.
    clip_layout: Optional[str] = "auto"
    facecam_portion: Optional[float] = None
    facecam_box: Optional[Dict[str, Any]] = None
    facecam_corner: Optional[str] = "top_right"
    # Caption motion. Defaults match the previous pop + preset outline.
    caption_animation: Optional[str] = "pop"
    caption_effect: Optional[str] = "classic"
    caption_text_color: Optional[str] = None
    caption_active_color: Optional[str] = None
    caption_single_color: Optional[bool] = False
    caption_language: Optional[str] = "original"
    # Extra sound effects. Empty keeps the old single hook upload only.
    sfx_mode: Optional[str] = "off"
    sfx_cues: Optional[List[Dict[str, Any]]] = None
    gemini_api_key: Optional[str] = None
    # Optional polish. All of these stay off unless the Clip Studio switch is on.
    remove_silence: Optional[bool] = False
    remove_fillers: Optional[bool] = False
    keyword_highlight: Optional[bool] = False
    keyword_color: Optional[str] = "#FF2E2E"
    keyword_scale: Optional[int] = 124
    highlight_words: Optional[List[str]] = None
    emoji_captions: Optional[bool] = False
    emoji_overrides: Optional[Dict[str, str]] = None
    zoom_punch: Optional[bool] = False
    zoom_intensity: Optional[float] = 2
    progress_bar: Optional[bool] = False
    progress_position: Optional[str] = "bottom"
    progress_color: Optional[str] = "#FFE600"
    progress_thickness: Optional[float] = 10
    voice_denoise: Optional[bool] = False
    voice_loudnorm: Optional[bool] = False
    broll_enabled: Optional[bool] = False
    broll_source: Optional[str] = "uploads"
    broll_assets: Optional[List[Dict[str, Any]]] = None
    pexels_key: Optional[str] = None
    dub_enabled: Optional[bool] = False
    dub_language: Optional[str] = "en"
    dub_mix: Optional[str] = "duck"

    @model_validator(mode="after")
    def _clamp_burned_caption(self):
        spec = normalize_burned_caption(
            self.burned_caption_mode,
            self.burned_caption_y_percent,
            self.burned_caption_height_percent,
            self.burned_caption_full_width,
            self.burned_caption_width_percent,
        )
        self.burned_caption_mode = spec["mode"]
        self.burned_caption_y_percent = spec["y_percent"]
        self.burned_caption_height_percent = spec["height_percent"]
        self.burned_caption_full_width = spec["full_width"]
        self.burned_caption_width_percent = spec["width_percent"]
        return self

class RenderBatchRequest(BaseModel):
    video_url: str
    video_id: str
    clips: List[Dict[str, Any]]
    settings: RenderSettingsModel
    transcript: Optional[List[Dict[str, Any]]] = None
    cookies: Optional[str] = None

class RetryBatchRequest(BaseModel):
    clip_indices: Optional[List[int]] = None
    cookies: Optional[str] = None
