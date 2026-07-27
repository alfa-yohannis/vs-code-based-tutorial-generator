import unittest
from unittest import mock

from autotutorial import record as rec


class StartCommandTest(unittest.TestCase):
    def _cmd(self, **kw):
        captured = {}
        with mock.patch.object(rec.xdo, "getgeometry",
                               return_value={"x": 10, "y": 20, "w": 576, "h": 1024}), \
             mock.patch.object(rec.subprocess, "Popen") as popen, \
             mock.patch.object(rec.Path, "mkdir"):
            rec.start("wid", "out.mp4", **kw)
            captured["cmd"] = popen.call_args[0][0]
        return captured["cmd"]

    def test_lossless_high_quality_defaults(self):
        cmd = self._cmd()
        self.assertEqual(cmd[cmd.index("-crf") + 1], "0")          # lossless
        self.assertEqual(cmd[cmd.index("-preset") + 1], "ultrafast")
        vf = cmd[cmd.index("-vf") + 1]
        self.assertIn("scale=1080:1920", vf)
        self.assertIn("flags=lanczos", vf)                         # sharp scaler

    def test_crf_and_preset_are_overridable(self):
        cmd = self._cmd(crf="18", preset="medium")
        self.assertEqual(cmd[cmd.index("-crf") + 1], "18")
        self.assertEqual(cmd[cmd.index("-preset") + 1], "medium")


if __name__ == "__main__":
    unittest.main()
