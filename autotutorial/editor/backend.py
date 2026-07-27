"""Editor backend Strategy: how a concrete editor is driven to render a lesson.

The pipeline (`LessonRunner`) and the `Action` commands depend only on this
interface, never on a specific editor. For each step the runner calls, in order:

    prepare_<kind>()   # silent setup, BEFORE the narration clip starts
    play(clip)         # start the voice
    do_<kind>(...)     # the visible action, runs WHILE the clip plays
    after(action)      # tiny settle/cleanup between steps

`prepare_*` and `after` are optional hooks (no-ops by default); the `do_*`
methods are the editor-specific work every backend must implement.
"""
from abc import ABC, abstractmethod


class EditorBackend(ABC):
    #: name of the file currently active in the editor ("" / None until set)
    current_file = None

    # ---- file switching (multi-class lessons) ------------------------------
    def goto_file(self, name):
        """Switch to file `name`, opening/creating it if needed. Idempotent: a
        no-op when `name` is empty or already the active file. Tracks
        `current_file` so callers don't re-open the same file."""
        if name and name != self.current_file:
            self.open_file(name)
            self.current_file = name

    @abstractmethod
    def open_file(self, name):
        """Open (creating if absent) and focus the file `name` in the editor."""

    # ---- lesson lifecycle --------------------------------------------------
    @abstractmethod
    def begin_lesson(self, clear=True):
        """Focus the editor and (optionally) clear it before the first step."""

    def end_lesson(self):
        """Final cleanup after the last step (optional)."""

    def teardown(self):
        """Optional cleanup after a whole run (e.g. close the editor window so it
        doesn't linger and conflict with the next run's workspace clean)."""

    # ---- narration audio ---------------------------------------------------
    @abstractmethod
    def play(self, clip):
        """Start playing `clip` asynchronously; return a handle exposing wait()."""

    # ---- per-action hooks --------------------------------------------------
    def prepare_type(self):
        pass

    @abstractmethod
    def do_type(self, code, duration):
        """Type `code`, paced to span roughly `duration` seconds."""

    def prepare_find(self):
        pass

    @abstractmethod
    def do_find(self, target):
        """Highlight the first occurrence of `target`."""

    def prepare_replace(self):
        pass

    @abstractmethod
    def do_replace(self, find, replacement, duration):
        """Select `find` and overwrite it with `replacement` over ~`duration` s."""

    def prepare_run(self):
        pass

    @abstractmethod
    def do_run(self, cmd):
        """Run the shell command `cmd` in the editor's terminal."""

    def prepare_explorer(self):
        pass

    @abstractmethod
    def do_explorer(self, duration):
        """Briefly reveal the editor's project/file explorer panel — open it, keep
        it visible for ~`duration` s while the narration explains the structure,
        then close it again so the editor returns to full width."""

    def after(self, action):
        """Hook run after each step completes (optional)."""
