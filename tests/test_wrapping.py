import shutil
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subtitler import _max_chars_arg, generate_ass, generate_srt, generate_vtt, wrap_cue


@dataclass
class Seg:
    start: float
    end: float
    text: str


class TestWrapCue(unittest.TestCase):
    def test_wraps_within_limit(self):
        lines = wrap_cue("one two three four five six seven", 12)
        self.assertGreater(len(lines), 1)
        for line in lines:
            self.assertLessEqual(len(line), 12)

    def test_preserves_all_words(self):
        text = "alpha beta gamma delta epsilon"
        self.assertEqual(" ".join(wrap_cue(text, 10)).split(), text.split())

    def test_zero_disables_wrapping_and_flattens_newlines(self):
        self.assertEqual(wrap_cue("a\nb   c", 0), ["a b c"])

    def test_long_word_not_sliced(self):
        self.assertEqual(wrap_cue("supercalifragilistic ok", 10), ["supercalifragilistic", "ok"])


class TestCueHardening(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_srt_keeps_one_cue_per_segment_when_text_has_newlines(self):
        out = Path(self.dir) / "nl.srt"
        generate_srt([Seg(0.0, 2.0, "first line\n\nsecond line")], str(out))
        content = out.read_text(encoding="utf-8")
        self.assertEqual(content.count("-->"), 1)
        self.assertEqual(content.strip().splitlines()[0], "1")

    def test_srt_respects_max_chars(self):
        out = Path(self.dir) / "wrap.srt"
        generate_srt([Seg(0.0, 2.0, "a fairly long subtitle line that must wrap")], str(out), max_chars=20)
        cue_body = out.read_text(encoding="utf-8").strip().splitlines()[2:]
        self.assertGreater(len(cue_body), 1)
        for line in cue_body:
            self.assertLessEqual(len(line), 20)

    def test_vtt_escapes_markup_characters(self):
        out = Path(self.dir) / "esc.vtt"
        generate_vtt([Seg(0.0, 1.0, "R&D <b>bold</b>")], str(out), max_chars=0)
        content = out.read_text(encoding="utf-8")
        self.assertIn("R&amp;D &lt;b>bold&lt;/b>", content)

    def test_ass_uses_hard_line_break(self):
        out = Path(self.dir) / "wrap.ass"
        generate_ass([Seg(0.0, 1.0, "alpha beta gamma delta")], str(out), max_chars=10)
        dialogue = [l for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue")][0]
        self.assertIn(chr(92) + "N", dialogue)

    def test_max_chars_rejects_tiny_values(self):
        with self.assertRaises(Exception):
            _max_chars_arg("5")
        self.assertEqual(_max_chars_arg("0"), 0)
        self.assertEqual(_max_chars_arg("24"), 24)


if __name__ == "__main__":
    unittest.main()
