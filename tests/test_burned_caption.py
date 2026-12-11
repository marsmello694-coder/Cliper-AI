"""Burned-in caption mask: filter graph placement and API clamping."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import ValidationError

from backend.schemas.render import RenderSettingsModel
from backend.video.burned_caption import band_pixels, normalize_burned_caption
from backend.video.filtergraph import build_ffmpeg_filtergraph


class TestNormalize(unittest.TestCase):
    def test_defaults_cover_the_lower_third(self):
        spec = normalize_burned_caption()
        self.assertEqual(spec["mode"], "off")
        self.assertEqual(spec["y_percent"], 70.0)
        self.assertEqual(spec["height_percent"], 18.0)
        self.assertTrue(spec["full_width"])

    def test_unknown_mode_and_out_of_range_values_are_clamped(self):
        spec = normalize_burned_caption("NOPE", 150, -5, "false", 3)
        self.assertEqual(spec["mode"], "off")
        self.assertEqual(spec["y_percent"], 95.0)
        self.assertGreaterEqual(spec["height_percent"], 4.0)
        self.assertLessEqual(spec["y_percent"] + spec["height_percent"], 100.0)
        self.assertFalse(spec["full_width"])
        self.assertEqual(spec["width_percent"], 10.0)

    def test_band_pixels_for_default_916_strip(self):
        spec = normalize_burned_caption("blur", 70, 18, True, 100)
        x, y, w, h = band_pixels(1080, 1920, spec["y_percent"], spec["height_percent"], True, 100)
        self.assertEqual((x, y, w, h), (0, 1344, 1080, 346))


class TestApiValidation(unittest.TestCase):
    def test_settings_model_clamps(self):
        model = RenderSettingsModel(
            burned_caption_mode="BLUR",
            burned_caption_y_percent=150,
            burned_caption_height_percent=80,
            burned_caption_full_width=False,
            burned_caption_width_percent=4,
        )
        self.assertEqual(model.burned_caption_mode, "blur")
        self.assertEqual(model.burned_caption_y_percent, 95.0)
        self.assertEqual(model.burned_caption_height_percent, 5.0)
        self.assertFalse(model.burned_caption_full_width)
        self.assertEqual(model.burned_caption_width_percent, 10.0)

    def test_settings_model_rejects_non_numeric_band(self):
        with self.assertRaises(ValidationError):
            RenderSettingsModel(burned_caption_y_percent="low")


class TestFilterGraph(unittest.TestCase):
    def test_off_does_not_add_a_mask(self):
        fg, _ = build_ffmpeg_filtergraph("9:16", "black")
        self.assertNotIn("bc_masked", fg)
        self.assertNotIn("bc_blur", fg)

    def test_blur_is_a_crop_boxblur_overlay_before_subtitles(self):
        ass = Path(tempfile.mkdtemp()) / "cap.ass"
        try:
            ass.write_text(
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                "Dialogue: 0,0:00:00.00,0:00:01.00,SubStyle,,0,0,0,,Hello\n",
                encoding="utf-8",
            )
            fg, out_map = build_ffmpeg_filtergraph(
                "9:16",
                "black",
                ass_subtitles_path=str(ass),
                burned_caption_mode="blur",
                burned_caption_y_percent=70,
                burned_caption_height_percent=18,
            )
            self.assertIn("crop=1080:346:0:1344,boxblur=", fg)
            self.assertIn("overlay=0:1344[bc_masked]", fg)
            self.assertLess(fg.index("boxblur="), fg.index("subtitles="))
            self.assertIn("subtitles=", fg)
            self.assertEqual(out_map, "[v_sar]")
        finally:
            shutil.rmtree(ass.parent, ignore_errors=True)

    def test_cover_and_zoom_and_partial_width(self):
        cover, _ = build_ffmpeg_filtergraph(
            "9:16", "black", burned_caption_mode="cover",
            burned_caption_full_width=False, burned_caption_width_percent=50,
        )
        self.assertIn("drawbox=x=270:y=1344:w=540:h=346:color=black@0.92:t=fill", cover)

        zoom, _ = build_ffmpeg_filtergraph("9:16", "black", burned_caption_mode="zoom", burned_caption_y_percent=70)
        self.assertIn("crop=1080:1344:0:0,scale=1080:1920", zoom)

        split, _ = build_ffmpeg_filtergraph(
            "9:16", "black", streamer_preset="split_top_cam", burned_caption_mode="cover",
        )
        self.assertIn("drawbox=", split)
        self.assertLess(split.index("vstack"), split.index("drawbox="))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_ffmpeg_accepts_blur_cover_and_zoom(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            src = tmp / "src.mp4"
            # White frame with a bright bottom strip so cover can be measured.
            subprocess.run(
                [
                    "ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "color=c=white:s=1280x720:r=10:d=1",
                    "-pix_fmt", "yuv420p", str(src),
                ],
                check=True,
            )
            for mode in ("blur", "cover", "zoom"):
                fg, out_map = build_ffmpeg_filtergraph(
                    "9:16", "black", burned_caption_mode=mode,
                    burned_caption_y_percent=70, burned_caption_height_percent=18,
                )
                out = tmp / f"{mode}.mp4"
                res = subprocess.run(
                    [
                        "ffmpeg", "-loglevel", "error", "-y", "-i", str(src),
                        "-filter_complex", fg, "-map", out_map,
                        "-frames:v", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out),
                    ],
                    capture_output=True, text=True,
                )
                self.assertEqual(res.returncode, 0, f"{mode}: {res.stderr}")

            def region_luma(path: Path, crop: str) -> float:
                raw = subprocess.run(
                    [
                        "ffmpeg", "-loglevel", "error", "-i", str(path),
                        "-vf", f"crop={crop},scale=8:8,format=gray",
                        "-frames:v", "1", "-f", "rawvideo", "-",
                    ],
                    capture_output=True, check=True,
                )
                data = raw.stdout
                return sum(data) / max(1, len(data))

            covered = tmp / "cover.mp4"
            self.assertGreater(region_luma(covered, "1080:200:0:100"), 80)
            self.assertLess(region_luma(covered, "1080:200:0:1400"), 40)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
