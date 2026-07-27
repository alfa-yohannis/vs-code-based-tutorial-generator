"""Action commands (Command pattern): one class per lesson-step kind.

`build_action(step)` turns a plain `Step` into the matching `Action`. Each action
knows how to drive an `EditorBackend` for its kind — `prepare` runs silently
before the narration clip, `perform` runs the visible work while the clip plays.
This replaces the `if step.kind == ...` dispatch chains the runners used to carry,
and adding a new step kind means adding a class, not editing a chain.
"""


class Action:
    """Base command: a no-op narration-only step.

    `prepare` always first switches the editor to the step's `file` (a no-op when
    blank or already active), so a step is rendered in the right file for
    multi-class lessons. Subclasses extend `prepare` via super()."""
    kind = "say"

    def __init__(self, step):
        self.step = step

    def prepare(self, backend):
        """Silent setup before the clip starts (switch file, focus, cursor)."""
        backend.goto_file(self.step.file)

    def perform(self, backend, duration):
        """The visible action, run concurrently with the playing clip."""


class SayAction(Action):
    kind = "say"


class OpenAction(Action):
    """Switch to / create another file, then (if the step also carries `code`)
    type it — the model often opens a file and starts the class in one step. The
    file switch happens in `prepare` (via the base class); a `code` payload is
    typed in `perform`, exactly like a `type` step. With no `code` it's a pure
    file switch (the narration explains it)."""
    kind = "open"

    def prepare(self, backend):
        super().prepare(backend)
        if self.step.code:
            backend.prepare_type()

    def perform(self, backend, duration):
        if self.step.code:
            backend.do_type(self.step.code, duration)


class TypeAction(Action):
    kind = "type"

    def prepare(self, backend):
        super().prepare(backend)
        backend.prepare_type()

    def perform(self, backend, duration):
        backend.do_type(self.step.code, duration)


class FindAction(Action):
    kind = "find"

    def prepare(self, backend):
        super().prepare(backend)
        backend.prepare_find()

    def perform(self, backend, duration):
        backend.do_find(self.step.target)


class ReplaceAction(Action):
    kind = "replace"

    def prepare(self, backend):
        super().prepare(backend)
        backend.prepare_replace()

    def perform(self, backend, duration):
        backend.do_replace(self.step.find, self.step.replacement, duration)


class RunAction(Action):
    kind = "run"

    def prepare(self, backend):
        super().prepare(backend)
        backend.prepare_run()

    def perform(self, backend, duration):
        backend.do_run(self.step.cmd)


class ExplorerAction(Action):
    """Briefly show the Project explorer (left-sidebar button): open it, explain
    the structure during the narration, then close it again."""
    kind = "explorer"

    def prepare(self, backend):
        super().prepare(backend)
        backend.prepare_explorer()

    def perform(self, backend, duration):
        backend.do_explorer(duration)


_ACTIONS = {cls.kind: cls for cls in
            (SayAction, OpenAction, TypeAction, FindAction, ReplaceAction,
             RunAction, ExplorerAction)}


def build_action(step):
    """Map a `Step` to its `Action`. Raises ValueError on an unknown kind."""
    try:
        return _ACTIONS[step.kind](step)
    except KeyError:
        raise ValueError(f"unknown step kind: {step.kind!r}")
