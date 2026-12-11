"""Layouts, native ratios, caption motion, and generated sounds."""
import shutil
import tempfile
import unittest
import wave
from pathlib import Path

from backend.video.burned_caption import canvas_size
from backend.video.caption_fx import active_word_tag, apply_effect, line_position, retime_words
from backend.video.filtergraph import build_ffmpeg_filtergraph
from backend.video.sfx_library import auto_cues, ensure_library
from backend.video_engine import generate_ass_file


class TestLayoutsAndRatios(unittest.TestCase):
    def test_default_916_graph_is_unchanged(self):
        graph, label = build_ffmpeg_filtergraph("9:16", "black", clip_layout="auto")
        self.assertIn("scale=1080:1920", graph)
        self.assertIn("min(iw,ih*9/16)", graph)
        self.assertNotIn("force_original_aspect_ratio=decrease", graph)
        self.assertEqual(label, "[v_sar]")

    def test_auto_stack_without_two_faces_uses_the_old_crop(self):
        graph, _label = build_ffmpeg_filtergraph("9:16", "black", clip_layout="auto_stack", face_track={"dual": None})
        self.assertIn("min(iw,ih*9/16)", graph)
        self.assertNotIn("vstack", graph)

    def test_four_five_is_a_real_file(self):
        graph, _label = build_ffmpeg_filtergraph("4:5", "black", clip_layout="auto")
        self.assertIn("scale=1080:1350", graph)
        self.assertNotIn("pad=1080:1920", graph)
        self.assertEqual(canvas_size("4:5"), (1080, 1350))

    def test_native_square_is_not_letterboxed(self):
        graph, _label = build_ffmpeg_filtergraph("1:1_native", "black")
        self.assertIn("scale=1080:1080", graph)
        self.assertNotIn("pad=1080:1920", graph)
        self.assertEqual(canvas_size("1:1_native"), (1080, 1080))
        # The old 1:1 button still letterboxes inside a vertical file.
        legacy, _label = build_ffmpeg_filtergraph("1:1", "black")
        self.assertIn("pad=1080:1920:0:420:black", legacy)

    def test_full_frame_fits_the_whole_picture(self):
        graph, _label = build_ffmpeg_filtergraph("9:16", "blurred", clip_layout="full_frame")
        self.assertIn("force_original_aspect_ratio=decrease", graph)
        self.assertIn("boxblur", graph)

    def test_full_frame_black_bars(self):
        graph, _label = build_ffmpeg_filtergraph("16:9_landscape", "black", clip_layout="full_frame")
        self.assertIn("pad=1920:1080", graph)

    def test_gaming_pip_uses_the_marked_region_and_size(self):
        graph, _label = build_ffmpeg_filtergraph(
            "9:16",
            "black",
            clip_layout="gaming_pip",
            facecam_portion=0.25,
            facecam_corner="bottom_left",
            facecam_box={"x": 0.6, "y": 0.7, "w": 0.3, "h": 0.22},
        )
        self.assertIn("iw*0.3000", graph)
        self.assertIn("overlay=x=24:y=", graph)
        self.assertIn("scale=270:", graph)

    def test_podcast_stacks_two_halves(self):
        graph, _label = build_ffmpeg_filtergraph("9:16", "black", clip_layout="podcast")
        self.assertIn("vstack=inputs=2", graph)
        self.assertIn("scale=1080:960", graph)

    def test_burned_caption_mask_follows_the_4_5_canvas(self):
        graph, _label = build_ffmpeg_filtergraph(
            "4:5",
            "black",
            burned_caption_mode="cover",
            burned_caption_y_percent=70,
            burned_caption_height_percent=18,
        )
        self.assertIn("drawbox=", graph)
        # 70% of 1350 = 945, snapped to an even pixel.
        self.assertIn("y=944", graph)

    def test_subtitles_on_native_square_use_that_height(self):
        out = Path(tempfile.mkdtemp()) / "square.ass"
        try:
            generate_ass_file(
                words=[{"word": "halo", "start": 0.2, "end": 0.6}],
                style_preset="viral_pop",
                font_name="Outfit",
                output_ass_path=str(out),
                target_aspect_ratio="1:1_native",
                title_position="none",
                subtitle_y_percent=20,
                duration_seconds=3,
            )
            text = out.read_text(encoding="utf-8")
            self.assertIn("PlayResY: 1080", text)
            # bottom 20% of 1080 = 864
            self.assertIn(r"\pos(540,864)", text)
        finally:
            shutil.rmtree(out.parent, ignore_errors=True)


class TestCaptionMotion(unittest.TestCase):
    def test_default_pop_tag_is_the_old_one(self):
        tag = active_word_tag("pop", "HALO", "&H0000E6FF", "&H00FFFFFF", "&H00000000", 40, 80, False)
        self.assertIn(r"\fscx116\fscy116", tag)
        self.assertIn("&H0000E6FF", tag)

    def test_fade_and_typewriter_tags(self):
        fade = active_word_tag("fade", "HI", "&H0000E6FF", "&H00FFFFFF", "&H00000000", 40, 80, False)
        self.assertIn(r"\alpha&HFF&", fade)
        slide = line_position("slide_up", 540, 1500)
        self.assertIn(r"\move(540,1540,540,1500,0,200)", slide)
        self.assertTrue(line_position("pop", 540, 1500).startswith(r"\pos("))

    def test_effects_do_not_change_classic(self):
        border, outline, shadow, _color, _back = apply_effect("classic", 4.8, 2.0, "&H00000000", "&H80000000", "&H0000E6FF")
        self.assertEqual((border, outline, shadow), (1, 4.8, 2.0))
        border, outline, shadow, color, _back = apply_effect("glow", 4.8, 2.0, "&H00000000", "&H80000000", "&H0000E6FF")
        self.assertEqual(border, 1)
        self.assertEqual(shadow, 0.0)
        self.assertEqual(color, "&H0000E6FF")
        border, _outline, _shadow, _color, back = apply_effect("box", 4.8, 2.0, "&H00000000", "&H80000000", "&H0000E6FF")
        self.assertEqual(border, 3)
        self.assertIn("000000", back)

    def test_ass_file_fade_keeps_position(self):
        out = Path(tempfile.mkdtemp()) / "fade.ass"
        try:
            generate_ass_file(
                words=[{"word": "halo", "start": 0.1, "end": 0.5}],
                style_preset="viral_pop",
                font_name="Outfit",
                output_ass_path=str(out),
                title_position="none",
                subtitle_y_percent=21,
                duration_seconds=2,
                caption_animation="fade",
                caption_effect="outline",
            )
            text = out.read_text(encoding="utf-8")
            self.assertIn(r"\alpha&HFF&", text)
            self.assertIn(r"\pos(540,", text)
            style = [line for line in text.splitlines() if line.startswith("Style: SubStyle")][0]
            self.assertIn(",0.0,", style)
        finally:
            shutil.rmtree(out.parent, ignore_errors=True)


class TestSoundsAndTiming(unittest.TestCase):
    def test_generated_wav_is_playable(self):
        folder = ensure_library()
        punch = folder / "punch.wav"
        self.assertTrue(punch.exists())
        with wave.open(str(punch), "r") as handle:
            self.assertEqual(handle.getnchannels(), 1)
            self.assertGreater(handle.getnframes(), 1000)
        self.assertTrue((folder.parent / "LICENSE.md").exists() or (folder / "LICENSE.md").exists())

    def test_auto_cues_are_tenths(self):
        cues = auto_cues(12)
        self.assertGreaterEqual(len(cues), 2)
        for cue in cues:
            self.assertEqual(round(cue["time"] * 10), cue["time"] * 10)

    def test_retime_keeps_the_same_span(self):
        words = [
            {"word": "satu", "start": 1.0, "end": 1.4},
            {"word": "dua", "start": 1.4, "end": 2.0},
        ]
        same = retime_words(words, ["one", "two"])
        self.assertEqual(same[0]["start"], 1.0)
        self.assertEqual(same[1]["end"], 2.0)
        split = retime_words(words, ["one", "two", "three"])
        self.assertAlmostEqual(split[0]["start"], 1.0)
        self.assertAlmostEqual(split[-1]["end"], 2.0)
        self.assertEqual(len(split), 3)


if __name__ == "__main__":
    unittest.main()
