import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

# Ensure repo root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subtitler import ass_escape, extract_audio, generate_ass, generate_srt, generate_vtt, generate_txt, sanitise_segments


@dataclass
class DummySegment:
    start: float
    end: float
    text: str


class TestSubtitler(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.segments = [
            DummySegment(start=1.25, end=4.50, text="Hello and welcome to the show"),
            DummySegment(start=5.00, end=8.75, text="Today we discuss zero-token AI agents"),
        ]

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_generate_srt(self):
        out_srt = Path(self.test_dir) / "output.srt"
        generate_srt(self.segments, str(out_srt))
        self.assertTrue(out_srt.exists())

        content = out_srt.read_text(encoding="utf-8")
        self.assertIn("1\n00:00:01,250 --> 00:00:04,500\nHello and welcome to the show", content)
        self.assertIn("2\n00:00:05,000 --> 00:00:08,750\nToday we discuss zero-token AI agents", content)

    def test_generate_vtt(self):
        out_vtt = Path(self.test_dir) / "output.vtt"
        generate_vtt(self.segments, str(out_vtt))
        self.assertTrue(out_vtt.exists())

        content = out_vtt.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("WEBVTT\n\n"))
        self.assertIn("00:00:01.250 --> 00:00:04.500", content)
        self.assertIn("Hello and welcome to the show", content)

    def test_generate_txt(self):
        out_txt = Path(self.test_dir) / "output.txt"
        generate_txt(self.segments, str(out_txt))
        self.assertTrue(out_txt.exists())

        content = out_txt.read_text(encoding="utf-8")
        self.assertEqual(content, "Hello and welcome to the show\nToday we discuss zero-token AI agents\n")

    def test_generate_ass_with_keyword_highlight(self):
        out_ass = Path(self.test_dir) / "output.ass"
        generate_ass(self.segments, str(out_ass), highlight_keywords=["zero-token", "show"])
        self.assertTrue(out_ass.exists())

        content = out_ass.read_text(encoding="utf-8")
        self.assertIn("[Script Info]", content)
        self.assertIn("PlayResX: 1080", content)
        self.assertIn(r"{\c&H0038BDF8&}SHOW{\c&H00FFFFFF&}", content)
        self.assertIn(r"{\c&H0038BDF8&}ZERO-TOKEN{\c&H00FFFFFF&}", content)


    def test_ass_escapes_braces_and_collapses_newlines(self):
        seg = [DummySegment(start=0.0, end=2.0, text="Alert {danger}\nbrace")]
        out_ass = Path(self.test_dir) / "escape.ass"
        generate_ass(seg, str(out_ass))
        content = out_ass.read_text(encoding="utf-8")
        self.assertIn("ALERT \\{DANGER\\} BRACE", content)
        self.assertEqual(content.count("Dialogue:"), 1)

    def test_ass_escape_helper(self):
        self.assertEqual(ass_escape(" a \n b "), "a b")
        self.assertEqual(ass_escape("{x}"), "\\{x\\}")

    def test_vtt_sanitizes_cue_arrow(self):
        seg = [DummySegment(start=0.0, end=1.0, text="A --> B")]
        out_vtt = Path(self.test_dir) / "arrow.vtt"
        generate_vtt(seg, str(out_vtt))
        content = out_vtt.read_text(encoding="utf-8")
        self.assertEqual(content.count("-->"), 1)
        self.assertIn("A -> B", content)

    def test_extract_audio_exits_on_ffmpeg_failure(self):
        failure = subprocess.CalledProcessError(1, "ffmpeg", stderr=b"boom")
        with patch("subprocess.run", side_effect=failure):
            with self.assertRaises(SystemExit):
                extract_audio("missing.mp4", "out.wav")

class TestTimestampCarry(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_rounding_rolls_seconds_into_minutes_srt(self):
        out = Path(self.test_dir) / "carry.srt"
        generate_srt([DummySegment(59.9996, 60.5, "edge")], str(out))
        content = out.read_text(encoding="utf-8")
        self.assertIn("00:01:00,000 --> 00:01:00,500", content)
        self.assertNotIn("00:00:60", content)

    def test_rounding_rolls_into_hours_vtt(self):
        out = Path(self.test_dir) / "carry.vtt"
        generate_vtt([DummySegment(3599.9999, 3602.0, "hour")], str(out))
        content = out.read_text(encoding="utf-8")
        self.assertIn("01:00:00.000 --> 01:00:02.000", content)
        self.assertNotIn("00:59:60", content)

    def test_ass_timestamp_never_prints_60_seconds(self):
        out = Path(self.test_dir) / "carry.ass"
        generate_ass([DummySegment(59.9996, 60.5, "edge")], str(out))
        dialogue = [l for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue")]
        self.assertEqual(len(dialogue), 1)
        self.assertIn(",0:01:00.00,0:01:00.50,", dialogue[0])
        self.assertNotIn("0:00:60", dialogue[0])

    def test_negative_start_is_clamped(self):
        out = Path(self.test_dir) / "neg.srt"
        generate_srt([DummySegment(-0.4, 1.0, "clamp")], str(out))
        self.assertIn("00:00:00,000 --> 00:00:01,000", out.read_text(encoding="utf-8"))


class TestDegenerateCues(unittest.TestCase):
    """Whisper emits zero-length and inverted cues on noise-only spans."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_zero_length_cue_is_widened(self):
        clean = sanitise_segments([DummySegment(2.0, 2.0, "blip")])
        self.assertGreater(clean[0].end, clean[0].start)

    def test_inverted_cue_is_widened(self):
        clean = sanitise_segments([DummySegment(5.0, 4.0, "backwards")])
        self.assertGreaterEqual(clean[0].end - clean[0].start, 0.04)

    def test_backwards_start_never_rewinds(self):
        clean = sanitise_segments([DummySegment(1.0, 2.0, "a"), DummySegment(0.5, 1.5, "b")])
        self.assertLessEqual(clean[1].start, clean[1].end)
        self.assertGreaterEqual(clean[1].start, clean[0].start)

    def test_vtt_has_no_zero_duration_cues(self):
        out = Path(self.test_dir) / "zero.vtt"
        generate_vtt([DummySegment(3.0, 3.0, "empty")], str(out))
        cue = [l for l in out.read_text(encoding="utf-8").splitlines() if "-->" in l][0]
        self.assertNotEqual(cue.split(" --> ")[0], cue.split(" --> ")[1])


if __name__ == "__main__":
    unittest.main()
