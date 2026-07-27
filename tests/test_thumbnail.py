import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autotutorial import thumbnail as th


class TitleLinesTest(unittest.TestCase):
    def test_literal_backslash_n_splits(self):
        self.assertEqual(th.title_lines("Java\\nMethod"), ["Java", "Method"])

    def test_real_newline_splits(self):
        self.assertEqual(th.title_lines("Java\nMethod"), ["Java", "Method"])

    def test_short_stays_single_line(self):
        self.assertEqual(th.title_lines("Java"), ["Java"])

    def test_long_without_breaks_wraps(self):
        self.assertGreater(len(th.title_lines("a really long title with no breaks")), 1)


class SimpleTitleTest(unittest.TestCase):
    def test_first_words_only(self):
        self.assertEqual(th.simple_title("Java methods explained in one minute"),
                         "Java methods")

    def test_empty_falls_back(self):
        self.assertEqual(th.simple_title(""), "Tutorial")


class GenerateTest(unittest.TestCase):
    def test_per_line_centered_bold_white(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "thumb.jpg"
            captured = {}

            def fake_run(cmd, **kw):
                if cmd[0] == "ffprobe":
                    return mock.Mock(stdout="1080\n" if "stream=width" in cmd
                                     else "10.0\n")
                captured["cmd"] = cmd
                captured["vf"] = cmd[cmd.index("-vf") + 1]
                captured["ss"] = cmd[cmd.index("-ss") + 1]
                out.write_bytes(b"x" * 2048)
                return mock.Mock(returncode=0)

            with mock.patch.object(th.subprocess, "run", side_effect=fake_run), \
                 mock.patch.object(th, "_find_font",
                                   return_value="/fonts/DejaVuSans-Bold.ttf"):
                ok = th.generate("v.mp4", out, "Java\\nMethod")

            self.assertTrue(ok)
            vf, cmd = captured["vf"], captured["cmd"]
            self.assertEqual(vf.count("drawtext="), 2)         # one centered line each
            self.assertIn("text='Java'", vf)
            self.assertIn("text='Method'", vf)
            self.assertIn("fontcolor=white", vf)               # white
            self.assertIn("x=(w-text_w)/2", vf)                # centered horizontally
            self.assertIn("DejaVuSans-Bold.ttf", vf)           # bold font
            self.assertNotIn("textfile", vf)
            self.assertNotIn("borderw", vf)                    # no black border
            self.assertIn("fontsize=120", vf)                  # short title -> full size
            self.assertEqual(cmd[cmd.index("-q:v") + 1], "1")  # highest-quality JPEG
            self.assertEqual(captured["ss"], "7.50")           # ~75% of a 10s video

    def test_long_title_shrinks_to_fit(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "thumb.jpg"
            captured = {}

            def fake_run(cmd, **kw):
                if cmd[0] == "ffprobe":
                    return mock.Mock(stdout="1080\n" if "stream=width" in cmd
                                     else "10.0\n")
                captured["vf"] = cmd[cmd.index("-vf") + 1]
                out.write_bytes(b"x" * 2048)
                return mock.Mock(returncode=0)

            with mock.patch.object(th.subprocess, "run", side_effect=fake_run), \
                 mock.patch.object(th, "_find_font", return_value=None):
                # a long unbreakable line can't be wrapped, so it must shrink
                th.generate("v.mp4", out, "Supercalifragilisticexpialidocious")
            size = int(captured["vf"].split("fontsize=")[1].split(":")[0])
            self.assertLess(size, th.DEFAULT_FONT_SIZE)        # auto-shrunk to fit

    def test_failure_returns_false(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(th.subprocess, "run",
                                   return_value=mock.Mock(returncode=1, stdout="0")), \
                 mock.patch.object(th, "_find_font", return_value=None):
                self.assertFalse(th.generate("v.mp4", Path(d) / "x.jpg", "T"))


if __name__ == "__main__":
    unittest.main()
