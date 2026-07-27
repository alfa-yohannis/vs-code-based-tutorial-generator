import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autotutorial import subtitles


class FormatTest(unittest.TestCase):
    def test_timestamp(self):
        self.assertEqual(subtitles._fmt_ts(0), "00:00:00,000")
        self.assertEqual(subtitles._fmt_ts(1.5), "00:00:01,500")
        self.assertEqual(subtitles._fmt_ts(3661.25), "01:01:01,250")

    def test_negative_clamps_to_zero(self):
        self.assertEqual(subtitles._fmt_ts(-5), "00:00:00,000")


class WriteSrtTest(unittest.TestCase):
    def test_rebases_and_numbers(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.srt"
            # cues on a monotonic clock starting at 100.0; recording started at 100.0
            n = subtitles.write_srt(p, [(101.0, 103.0, "First line."),
                                        (103.5, 105.0, "Second line.")], zero=100.0)
            self.assertEqual(n, 2)
            text = p.read_text()
            self.assertIn("1\n00:00:01,000 --> 00:00:03,000\nFirst line.", text)
            self.assertIn("2\n00:00:03,500 --> 00:00:05,000\nSecond line.", text)

    def test_skips_blank_text(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.srt"
            n = subtitles.write_srt(p, [(1, 2, "   "), (2, 3, "real")], zero=0)
            self.assertEqual(n, 1)
            self.assertNotIn("00:00:01", p.read_text())


if __name__ == "__main__":
    unittest.main()
