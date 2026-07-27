"""LessonRunner: the facade that renders a storyboard into a synced screencast.

It wires a `TtsEngine` (narration) to an `EditorBackend` (typing/highlighting) and
drives them step by step through `Action` commands. For each step it starts the
voice clip and performs the editor action concurrently, so they stay in sync.
"""
import time

from .actions import build_action


def generate_clips(engine, audio_dir, steps):
    """Pre-synthesize + cache every narration clip; return the step count."""
    for i, s in enumerate(steps):
        engine.ensure_clip(audio_dir, s.say)
        print(f"  clip {i + 1}/{len(steps)} ready")
    return len(steps)


class LessonRunner:
    def __init__(self, backend, engine, audio_dir):
        self.backend = backend
        self.engine = engine
        self.audio_dir = audio_dir
        # (start, end, text) per narrated step, on time.monotonic()'s clock —
        # consumed by subtitles.write_srt(zero=<recording start>).
        self.cues = []

    def generate(self, steps):
        return generate_clips(self.engine, self.audio_dir, steps)

    def run(self, steps, clear=True):
        """Full lesson (setup + steps) in one call — for live (no-record) runs."""
        self.setup(steps, clear)
        self.run_steps(steps)

    def setup(self, steps, clear=True):
        """Off-camera preparation — call BEFORE recording starts: cache clips,
        clear the editor, and pre-open the first file the lesson uses so its Open
        dialog (and the editor clear/save) never land in the recording."""
        print(f"Generating {len(steps)} narration clips (cached)...")
        self.generate(steps)
        self.backend.begin_lesson(clear)
        if steps and steps[0].file:        # the lesson opens a file first
            self.backend.goto_file(steps[0].file)

    def run_steps(self, steps):
        """The recorded part — call AFTER recording starts: play each clip and
        perform its action, collecting subtitle cues."""
        print("Running lesson...")
        self.cues = []
        for i, s in enumerate(steps):
            t0 = time.monotonic()
            action = build_action(s)
            clip = self.engine.clip_path(self.audio_dir, s.say)
            dur = self.engine.duration(clip)
            action.prepare(self.backend)        # silent setup BEFORE audio
            tp = time.monotonic()
            proc = self.backend.play(clip)      # start the voice...
            cue_start = time.monotonic()
            action.perform(self.backend, dur)   # ...and the action, in parallel
            ta = time.monotonic()
            proc.wait()
            tw = time.monotonic()
            if s.say.strip():                   # caption the narrated window
                self.cues.append((cue_start, tw, s.say))
            print(f"  [{i}] {s.kind:8} clip={dur:4.1f}s  prep={tp - t0:4.1f}  "
                  f"act={ta - tp:4.1f}  wait={tw - ta:4.1f}  total={tw - t0:4.1f}",
                  flush=True)
            self.backend.after(action)
        self.backend.end_lesson()
        print("done")
