"""Output canvas sizes shared by the filter graph, burned-caption mask, and ASS.

Legacy ratios stay on a 1080x1920 canvas (1:1, 4:3, and 16:9 are letterboxed
inside it; 16:9_landscape is a real 1920x1080 file). Newer ratios are real
output files: 4:5 is 1080x1350 and 1:1_native is 1080x1080.
"""
from typing import Tuple


def play_res(aspect_ratio: str) -> Tuple[int, int]:
    key = (aspect_ratio or "9:16").strip().lower()
    if key == "16:9_landscape":
        return 1920, 1080
    if key == "4:5":
        return 1080, 1350
    if key in ("1:1_native", "1:1_file"):
        return 1080, 1080
    return 1080, 1920


def is_native_ratio(aspect_ratio: str) -> bool:
    key = (aspect_ratio or "").strip().lower()
    return key in ("4:5", "1:1_native", "1:1_file")
