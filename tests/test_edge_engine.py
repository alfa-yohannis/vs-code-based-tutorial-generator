import tempfile
import unittest
from pathlib import Path
from unittest import mock

import edge_tts

from autotutorial.tts import EdgeTtsEngine, TtsEngine
from autotutorial.tts import edge_engine as ee


class EdgeTtsEngineTest(unittest.TestCase):
    def test_is_a_tts_engine(self):
        self.assertIsInstance(EdgeTtsEngine("v", "+0%"), TtsEngine)

    def test_key_is_deterministic(self):
        e = EdgeTtsEngine("id-ID-ArdiNeural", "+8%")
        self.assertEqual(e._key("hello"), e._key("hello"))

    def test_voice_and_rate_change_the_key(self):
        a = EdgeTtsEngine("id-ID-ArdiNeural", "+8%")._key("hello")
        b = EdgeTtsEngine("en-US-AndrewNeural", "+8%")._key("hello")
        c = EdgeTtsEngine("id-ID-ArdiNeural", "+0%")._key("hello")
        self.assertNotEqual(a, b)
        self.assertNotEqual(a, c)

    def test_pitch_and_volume_change_the_key(self):
        base = EdgeTtsEngine("v", "+0%")._key("hello")
        pitch = EdgeTtsEngine("v", "+0%", pitch="-4Hz")._key("hello")
        vol = EdgeTtsEngine("v", "+0%", volume="-10%")._key("hello")
        self.assertNotEqual(base, pitch)
        self.assertNotEqual(base, vol)

    def test_clip_path_naming(self):
        e = EdgeTtsEngine("id-ID-ArdiNeural", "+8%")
        p = e.clip_path("/tmp/audio", "hello")
        self.assertEqual(p.name, e._key("hello") + ".wav")
        self.assertEqual(str(p.parent), "/tmp/audio")

    def test_duration_of_missing_file_is_zero(self):
        # ffprobe yields no duration -> graceful 0.0 (no exception)
        self.assertEqual(EdgeTtsEngine("v", "+0%").duration("/no/such/file.wav"), 0.0)


class SynthRetryTest(unittest.TestCase):
    def setUp(self):
        mock.patch.object(ee.time, "sleep").start()      # no real backoff waits
        self.addCleanup(mock.patch.stopall)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "clip.mp3"

    def test_retries_then_succeeds(self):
        calls = {"n": 0}

        def fake_run(coro):
            coro.close()                                 # avoid unawaited warning
            calls["n"] += 1
            if calls["n"] < 3:                           # fail twice, then succeed
                raise edge_tts.exceptions.NoAudioReceived("transient")
            self.out.write_bytes(b"audio")

        with mock.patch.object(ee.asyncio, "run", side_effect=fake_run):
            EdgeTtsEngine("v", "+0%")._synth_with_retry("hello", self.out, tries=4)
        self.assertEqual(calls["n"], 3)
        self.assertTrue(self.out.exists())

    def test_gives_up_after_tries(self):
        def always_fail(coro):
            coro.close()
            raise edge_tts.exceptions.NoAudioReceived("down")

        with mock.patch.object(ee.asyncio, "run", side_effect=always_fail):
            with self.assertRaises(RuntimeError):
                EdgeTtsEngine("v", "+0%")._synth_with_retry("hi", self.out, tries=3)

    def test_empty_text_writes_silence_no_synth(self):
        eng = EdgeTtsEngine("v", "+0%")
        with mock.patch.object(eng, "_write_silence") as ws, \
             mock.patch.object(ee.asyncio, "run") as run:
            eng.ensure_clip(self._tmp.name, "   ")       # whitespace-only narration
        ws.assert_called_once()
        run.assert_not_called()                          # never hit edge-tts


if __name__ == "__main__":
    unittest.main()
