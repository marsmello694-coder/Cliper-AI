"""Optional polish features stay off unless a switch is on, and the planners are deterministic."""
import tempfile
import unittest
from pathlib import Path

from backend.schemas.render import RenderSettingsModel
from backend.video.filtergraph import build_ffmpeg_filtergraph
from backend.video.polish import (
    append_progress_bar,
    append_zoom,
    atempo_filters,
    chat_heatmap,
    emoji_for_word,
    keep_segments,
    keyword_ass,
    keyword_query,
    match_broll,
    merge_heatmaps,
    parse_chat_messages,
    pick_keyword_index,
    plan_removals,
    punch_windows,
    remap_words,
    timeline_changed,
    voice_filter_chain,
)
from backend.video_engine import generate_ass_file


def _words():
    return [
        {"word": "Hari", "start": 0.2, "end": 0.5},
        {"word": "ini", "start": 0.5, "end": 0.8},
        {"word": "eee", "start": 0.9, "end": 1.2},
        {"word": "uang", "start": 2.4, "end": 2.9},
        {"word": "you", "start": 3.0, "end": 3.2},
        {"word": "know", "start": 3.2, "end": 3.5},
        {"word": "rahasia", "start": 3.6, "end": 4.2},
    ]


class TestCuts(unittest.TestCase):
    def test_flags_off_remove_nothing(self):
        self.assertEqual(plan_removals(_words(), 5.0), [])
        keeps = keep_segments([], 5.0)
        self.assertEqual(keeps, [(0.0, 5.0)])
        self.assertFalse(timeline_changed(keeps, 5.0))

    def test_silence_and_fillers_compact_and_keep_captions_in_order(self):
        removals = plan_removals(_words(), 5.0, remove_silence=True, remove_fillers=True, silence_gap=0.45)
        self.assertTrue(removals)
        keeps = keep_segments(removals, 5.0)
        self.assertTrue(timeline_changed(keeps, 5.0))
        shifted = remap_words(_words(), keeps)
        texts = [w["word"] for w in shifted]
        self.assertNotIn("eee", texts)
        self.assertNotIn("you", texts)
        self.assertNotIn("know", texts)
        self.assertIn("uang", texts)
        self.assertIn("rahasia", texts)
        starts = [w["start"] for w in shifted]
        self.assertEqual(starts, sorted(starts))
        # The gap before "uang" is gone, so the word moves earlier.
        uang = next(w for w in shifted if w["word"] == "uang")
        self.assertLess(uang["start"], 2.4)

    def test_strike_range_drops_that_word_only(self):
        removals = plan_removals(_words(), 5.0, struck=[{"start": 2.3, "end": 3.0}])
        keeps = keep_segments(removals, 5.0)
        texts = [w["word"] for w in remap_words(_words(), keeps)]
        self.assertNotIn("uang", texts)
        self.assertIn("rahasia", texts)
        self.assertIn("Hari", texts)


class TestCaptions(unittest.TestCase):
    def test_keyword_skips_small_words(self):
        self.assertEqual(pick_keyword_index(["dan", "ini", "rahasia"]), 2)
        self.assertEqual(pick_keyword_index(["the", "money"], preferred=["money"]), 1)

    def test_emoji_map_and_override(self):
        self.assertEqual(emoji_for_word("uang"), "💰")
        self.assertEqual(emoji_for_word("uang", {"uang": "🔥"}), "🔥")
        self.assertEqual(emoji_for_word("zzz"), "")

    def test_default_ass_has_no_keyword_scale(self):
        folder = Path(tempfile.mkdtemp())
        plain = folder / "plain.ass"
        marked = folder / "marked.ass"
        words = [
            {"word": "ini", "start": 0.0, "end": 0.4},
            {"word": "rahasia", "start": 0.4, "end": 0.9},
            {"word": "besar", "start": 0.9, "end": 1.4},
        ]
        generate_ass_file(words, "viral_pop", "Outfit", str(plain), duration_seconds=2, title_position="none")
        generate_ass_file(
            words, "viral_pop", "Outfit", str(marked), duration_seconds=2, title_position="none",
            keyword_highlight=True, keyword_color="#FF2E2E", keyword_scale=130,
        )
        plain_text = plain.read_text(encoding="utf-8")
        marked_text = marked.read_text(encoding="utf-8")
        self.assertNotIn("fscx130", plain_text)
        self.assertIn("fscx130", marked_text)
        self.assertIn("fscx130", keyword_ass("X", "#FF2E2E", 130))

    def test_settings_default_off(self):
        settings = RenderSettingsModel()
        self.assertFalse(settings.remove_silence)
        self.assertFalse(settings.remove_fillers)
        self.assertFalse(settings.keyword_highlight)
        self.assertFalse(settings.emoji_captions)
        self.assertFalse(settings.zoom_punch)
        self.assertFalse(settings.progress_bar)
        self.assertFalse(settings.voice_denoise)
        self.assertFalse(settings.voice_loudnorm)
        self.assertFalse(settings.broll_enabled)
        self.assertFalse(settings.dub_enabled)


class TestFilters(unittest.TestCase):
    def test_default_graph_has_no_progress_or_zoom(self):
        graph, _label = build_ffmpeg_filtergraph("9:16", "black")
        self.assertNotIn("drawbox=x=0", graph)
        self.assertNotIn("[v_zoom]", graph)
        self.assertNotIn("[v_progress]", graph)

    def test_progress_and_zoom_filters_appear_only_when_asked(self):
        filters = []
        label = append_zoom(filters, "[v]", 1080, 1920, [(1.0, 1.4)], 2)
        self.assertEqual(label, "[v_zoom]")
        self.assertIn("crop=", filters[0])
        filters = []
        label = append_progress_bar(filters, "[v]", 1080, 1920, position="top", color="#00FF00", thickness=12, duration=8)
        self.assertEqual(label, "[v_progress]")
        self.assertIn("y=0", filters[0])
        self.assertIn("0x00FF00", filters[0])
        graph, _label = build_ffmpeg_filtergraph(
            "9:16", "black",
            progress_bar={"position": "bottom", "color": "#FFE600", "thickness": 8, "duration": 6},
        )
        self.assertIn("[v_progress]", graph)
        self.assertIn("drawbox=", graph)

    def test_voice_chain_is_empty_when_off(self):
        self.assertEqual(voice_filter_chain(False, False), "")
        self.assertIn("afftdn", voice_filter_chain(True, False))
        self.assertIn("loudnorm=I=-14", voice_filter_chain(False, True))

    def test_atempo_stays_in_range(self):
        chain = atempo_filters(4.0, 1.0)
        self.assertIn("atempo=", chain)
        for part in chain.split(","):
            value = float(part.split("=")[1])
            self.assertGreaterEqual(value, 0.5)
            self.assertLessEqual(value, 2.0)


class TestChatAndBroll(unittest.TestCase):
    def test_chat_spike_boosts_heatmap_without_erasing_it(self):
        payload = {
            "comments": [
                {"contentOffsetSeconds": 1.0, "message": {"fragments": [{"text": "CLIP that"}]}},
                {"contentOffsetSeconds": 1.4, "message": {"fragments": [{"text": "POG"}]}},
                {"contentOffsetSeconds": 12.0, "message": {"fragments": [{"text": "hello"}]}},
            ]
        }
        messages = parse_chat_messages(payload)
        self.assertEqual(len(messages), 3)
        spikes = chat_heatmap(messages, 20)
        self.assertTrue(spikes)
        base = [{"start_time": 0, "end_time": 5, "value": 0.4}, {"start_time": 5, "end_time": 20, "value": 0.2}]
        merged = merge_heatmaps(base, spikes, weight=0.5)
        self.assertEqual(len(merged), 2)
        self.assertGreater(merged[0]["value"], 0.4)
        self.assertGreaterEqual(merged[1]["value"], 0.2)
        self.assertEqual(merge_heatmaps(base, []), base)

    def test_broll_matches_uploads_and_stays_empty_without_them(self):
        segments = [{"start": 1, "end": 4, "text": "the secret money trick"}]
        self.assertEqual(match_broll(segments, []), [])
        picks = match_broll(segments, [{"path": "/tmp/money-stack.jpg", "name": "money-stack.jpg"}])
        self.assertEqual(len(picks), 1)
        self.assertEqual(picks[0]["path"], "/tmp/money-stack.jpg")
        self.assertTrue(keyword_query("dan ini rahasia besar"))

    def test_zoom_windows_follow_emphasized_words(self):
        windows = punch_windows(_words(), 5.0)
        self.assertTrue(windows)
        self.assertLessEqual(len(windows), 6)
        for start, end in windows:
            self.assertGreater(end, start)


if __name__ == "__main__":
    unittest.main()
