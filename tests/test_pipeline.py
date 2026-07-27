import unittest

from autotutorial.config import Step
from autotutorial.pipeline import LessonRunner, generate_clips
from tests.fakes import FakeBackend, FakeEngine


class GenerateClipsTest(unittest.TestCase):
    def test_ensures_one_clip_per_step(self):
        engine = FakeEngine()
        steps = [Step("say", say="a"), Step("type", say="bb", code="x")]
        n = generate_clips(engine, "/tmp/audio", steps)
        self.assertEqual(n, 2)
        self.assertEqual(engine.ensured, ["a", "bb"])


class LessonRunnerTest(unittest.TestCase):
    def test_run_drives_backend_in_order(self):
        backend = FakeBackend()
        engine = FakeEngine(dur=2.5)
        steps = [Step("say", say="intro"), Step("type", say="t", code="int x;")]
        LessonRunner(backend, engine, "/tmp/audio").run(steps, clear=True)

        names = [c[0] for c in backend.calls]
        # lesson opens, then per-step prep/play/act/wait/after, then closes
        self.assertEqual(names[0], "begin_lesson")
        self.assertEqual(names[-1], "end_lesson")
        # the only non-say step issues a paced type for the full clip duration
        self.assertIn(("do_type", "int x;", 2.5), backend.calls)
        # for that step: prepare -> play -> act -> wait -> after, in order
        i = backend.calls.index(("do_type", "int x;", 2.5))
        self.assertEqual(backend.calls[i - 2], ("prepare_type",))
        self.assertEqual(backend.calls[i - 1][0], "play")
        self.assertEqual(backend.calls[i + 1], ("wait",))
        self.assertEqual(backend.calls[i + 2], ("after", "type"))

    def test_clear_flag_is_forwarded(self):
        backend = FakeBackend()
        LessonRunner(backend, FakeEngine(), "/tmp/a").run([Step("say")], clear=False)
        self.assertIn(("begin_lesson", False), backend.calls)

    def test_setup_preopens_first_file_off_camera(self):
        b = FakeBackend(primary_file="Main.java")
        steps = [Step("open", say="open it", file="Dog.java"),
                 Step("type", say="x", code="class Dog {}", file="Dog.java")]
        LessonRunner(b, FakeEngine(), "/tmp/a").setup(steps)
        # editor is cleared then the first file opened — all before any recording
        self.assertIn(("begin_lesson", True), b.calls)
        self.assertIn(("open_file", "Dog.java"), b.calls)
        self.assertEqual(b.current_file, "Dog.java")   # in-lesson open is now a no-op

    def test_setup_skips_preopen_when_first_step_has_no_file(self):
        b = FakeBackend(primary_file="Main.java")
        LessonRunner(b, FakeEngine(), "/tmp/a").setup([Step("type", code="x")])
        self.assertNotIn("open_file", [c[0] for c in b.calls])

    def test_collects_cues_for_narrated_steps_only(self):
        runner = LessonRunner(FakeBackend(), FakeEngine(), "/tmp/a")
        runner.run([Step("say", say="hello"), Step("open", file="A.java"),  # no say
                    Step("type", say="typing", code="x")], clear=True)
        texts = [c[2] for c in runner.cues]
        self.assertEqual(texts, ["hello", "typing"])         # the open step is skipped
        for start, end, _ in runner.cues:
            self.assertLessEqual(start, end)


if __name__ == "__main__":
    unittest.main()
