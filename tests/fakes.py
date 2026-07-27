"""Test doubles for the editor backend / TTS engine — no X11, audio, or subprocess.

These let the pipeline and action commands be exercised purely in-process: the
fakes record the calls made to them so tests can assert on orchestration order.
"""
from autotutorial.editor.backend import EditorBackend


class FakeProc:
    """Stand-in for a playback subprocess handle."""
    def __init__(self, log):
        self._log = log

    def wait(self):
        self._log.append(("wait",))


class FakeBackend(EditorBackend):
    """Records every backend call in order on `self.calls`."""
    def __init__(self, primary_file=None):
        self.calls = []
        self.current_file = primary_file

    def open_file(self, name):
        self.calls.append(("open_file", name))

    def begin_lesson(self, clear=True):
        self.calls.append(("begin_lesson", clear))

    def end_lesson(self):
        self.calls.append(("end_lesson",))

    def play(self, clip):
        self.calls.append(("play", str(clip)))
        return FakeProc(self.calls)

    def prepare_type(self):
        self.calls.append(("prepare_type",))

    def do_type(self, code, duration):
        self.calls.append(("do_type", code, duration))

    def prepare_find(self):
        self.calls.append(("prepare_find",))

    def do_find(self, target):
        self.calls.append(("do_find", target))

    def prepare_replace(self):
        self.calls.append(("prepare_replace",))

    def do_replace(self, find, replacement, duration):
        self.calls.append(("do_replace", find, replacement, duration))

    def prepare_run(self):
        self.calls.append(("prepare_run",))

    def do_run(self, cmd):
        self.calls.append(("do_run", cmd))

    def prepare_explorer(self):
        self.calls.append(("prepare_explorer",))

    def do_explorer(self, duration):
        self.calls.append(("do_explorer", duration))

    def after(self, action):
        self.calls.append(("after", action.kind))


class FakeEngine:
    """Deterministic, side-effect-free TtsEngine stand-in."""
    def __init__(self, dur=2.0):
        self.dur = dur
        self.ensured = []

    def clip_path(self, audio_dir, text):
        return f"{audio_dir}/clip_{len(text)}.wav"

    def ensure_clip(self, audio_dir, text):
        self.ensured.append(text)
        return self.clip_path(audio_dir, text)

    def duration(self, path):
        return self.dur
