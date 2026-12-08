"""Preview/render parity and the black-frame crop regressions."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.brand import BRAND_NAME
from backend.video.filtergraph import build_ffmpeg_filtergraph
from backend.video_engine import generate_ass_file, render_clip_to_mp4


class TestBrand(unittest.TestCase):
    def test_brand_name_comes_from_config(self):
        self.assertEqual(BRAND_NAME, "Cliper AI")


class TestAssMatchesPreview(unittest.TestCase):
    def test_title_px_is_not_scaled_up(self):
        out = Path(tempfile.mkdtemp()) / "title.ass"
        try:
            generate_ass_file(
                words=[],
                style_preset="none",
                font_name="Outfit",
                output_ass_path=str(out),
                title_text="HOOK",
                title_position="auto",
                title_y_percent=17,
                title_font_size_px=80,
                font_size_px=75,
            )
            text = out.read_text(encoding="utf-8")
            self.assertIn("Style: TitleStyle,Outfit,80,", text)
            # Top of the title sits at 17% of 1920, same as CSS top.
            self.assertIn(r"\pos(540,326)", text)
        finally:
            shutil.rmtree(out.parent, ignore_errors=True)

    def test_letterbox_subtitle_keeps_preview_percent(self):
        out = Path(tempfile.mkdtemp()) / "sub.ass"
        try:
            generate_ass_file(
                words=[{"word": "halo", "start": 0.2, "end": 0.6}],
                style_preset="viral_pop",
                font_name="Outfit",
                output_ass_path=str(out),
                target_aspect_ratio="1:1",
                title_text=None,
                title_position="none",
                subtitle_y_percent=20,
                subtitle_position_mode="bottom",
                font_size_px=75,
                duration_seconds=3,
            )
            text = out.read_text(encoding="utf-8")
            # bottom: 20% => y = 1920 * 0.8 = 1536. The old clamp pushed this lower.
            self.assertIn(r"\pos(540,1536)", text)
        finally:
            shutil.rmtree(out.parent, ignore_errors=True)


class TestVerticalCrop(unittest.TestCase):
    def test_916_crop_is_clamped_and_square_pixels(self):
        fg, out_map = build_ffmpeg_filtergraph("9:16", "black", crop_x_percent=50)
        self.assertIn("min(iw,ih*9/16)", fg)
        self.assertIn("setsar=1", fg)
        self.assertEqual(out_map, "[v_sar]")

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_portrait_source_renders_916_not_black(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            src = tmp / "tall.mp4"
            # Taller than 9:16. The old crop=ih*9/16:ih is wider than the frame and fails.
            subprocess.run(
                [
                    "ffmpeg", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=red:s=720x1600:r=10:d=1",
                    "-pix_fmt", "yuv420p", str(src),
                ],
                check=True,
            )
            fg, out_map = build_ffmpeg_filtergraph("9:16", "black", crop_x_percent=50)
            out = tmp / "out.mp4"
            res = subprocess.run(
                [
                    "ffmpeg", "-loglevel", "error", "-y", "-i", str(src),
                    "-filter_complex", fg, "-map", out_map,
                    "-frames:v", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            probe = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height,sample_aspect_ratio,display_aspect_ratio",
                    "-of", "default=nw=1:nk=1", str(out),
                ],
                capture_output=True, text=True, check=True,
            )
            lines = [ln.strip() for ln in probe.stdout.splitlines() if ln.strip()]
            self.assertEqual(lines[0], "1080")
            self.assertEqual(lines[1], "1920")
            self.assertEqual(lines[2], "1:1")
            self.assertEqual(lines[3], "9:16")
            raw = subprocess.run(
                [
                    "ffmpeg", "-loglevel", "error", "-i", str(out),
                    "-frames:v", "1", "-vf", "scale=16:16,format=gray",
                    "-f", "rawvideo", "-",
                ],
                capture_output=True, check=True,
            )
            mean = sum(raw.stdout) / max(1, len(raw.stdout))
            self.assertGreater(mean, 40, "portrait crop produced a black frame")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_render_clip_keeps_square_pixels_and_color(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            src = tmp / "wide.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=red:s=1280x720:r=15:d=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(src),
                ],
                check=True,
            )
            out = tmp / "clip.mp4"
            render_clip_to_mp4(
                str(src),
                str(out),
                aspect_ratio="9:16",
                background_style="black",
                enable_face_tracking=False,
                crop_x_percent=50,
                clip_duration=2.0,
                hardware_accel="cpu",
                title_text=None,
                title_position="none",
            )
            probe = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=sample_aspect_ratio,display_aspect_ratio",
                    "-show_entries", "format=duration",
                    "-of", "default=nw=1:nk=1", str(out),
                ],
                capture_output=True, text=True, check=True,
            )
            lines = [ln.strip() for ln in probe.stdout.splitlines() if ln.strip()]
            self.assertIn("1:1", lines)
            self.assertIn("9:16", lines)
            duration = float(lines[-1])
            self.assertGreater(duration, 1.5)
            raw = subprocess.run(
                [
                    "ffmpeg", "-loglevel", "error", "-ss", "0.4", "-i", str(out),
                    "-frames:v", "1", "-vf", "scale=16:16,format=gray",
                    "-f", "rawvideo", "-",
                ],
                capture_output=True, check=True,
            )
            mean = sum(raw.stdout) / max(1, len(raw.stdout))
            self.assertGreater(mean, 40, "rendered clip is black")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
