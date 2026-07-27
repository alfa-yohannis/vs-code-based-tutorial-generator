"""KateBackend: drive an isolated, minimal Kate to render a lesson.

This is the concrete `EditorBackend`. Window/process/config management (launching
the isolated instance, seeding the minimal session) lives in `autotutorial.kate`;
this class holds the lesson-rendering behaviour: focus clicks, paced typing,
incremental-search highlighting, and running commands in the Konsole panel.

Pacing note: typing is paced to SPAN the whole narration clip (voice and typing
end together). MIN_CHAR_MS is a floor so short code under a long sentence still
types slowly enough to stay in sync; there is deliberately no ceiling.
"""
import subprocess
import time
from pathlib import Path

from .. import kate, xdo
from . import _xdotype
from .backend import EditorBackend

# Seconds between a step's narration starting and its typing starting — kept tiny
# so voice and typing run in parallel (silent focus/setup happens in prepare_*).
TYPE_LEAD = 0.12
MIN_CHAR_MS = 110
# How long to wait after dismissing Kate's Open File dialog so it's fully gone
# before the narration starts (otherwise the dialog lingers on screen / in frame).
DIALOG_CLOSE = 1.2

# Keyboard shortcut that toggles Kate's Project explorer tool view. This is the
# user's kate_mdi_toolview_kateproject binding in katerc [Shortcuts], which the
# isolated Kate inherits (the launcher seeds katerc). Using the shortcut instead
# of a sidebar-button click means the button can stay hidden (wider editor) and
# there are no pixel coordinates to tune.
EXPLORER_TOGGLE = "ctrl+alt+b"

# Text/diff helpers are shared with VSCodeBackend (editor._xdotype); re-exported
# here under their original names for callers and tests.
_diff_region = _xdotype.diff_region
_line_col = _xdotype.line_col


class KateBackend(EditorBackend):
    def __init__(self, wid, geom, project_dir=None, primary_file=None):
        self.wid = wid
        self.geom = geom
        self.project_dir = Path(project_dir) if project_dir else None
        self.current_file = primary_file       # the file launch_minimal opened
        self._docs = {}                         # filename -> current text (tracked)

    @classmethod
    def launch(cls, file_path, **kw):
        """Launch a fresh isolated minimal Kate on `file_path`; return a backend
        bound to its window, geometry, and project directory."""
        file_path = Path(file_path).resolve()
        wid, geom = kate.launch_minimal(file_path, **kw)
        return cls(wid, geom, project_dir=file_path.parent,
                   primary_file=file_path.name)

    # ---- file switching (multi-class lessons) ------------------------------
    @staticmethod
    def _reset_file(path):
        """Start a lesson file from a clean slate: truncate any stale content from
        a previous run and drop Kate's leftover swap file (which would otherwise
        pop a 'recover?' prompt and block automation)."""
        path.write_text("")
        swp = path.parent / f".{path.name}.kate-swp"
        if swp.exists():
            try:
                swp.unlink()
            except OSError:
                pass

    def open_file(self, name):
        """Open and focus file `name` via Kate's Open dialog. `name` resolves
        inside the project dir; an absolute path is used as-is. The FIRST time a
        lesson opens a file it's reset to empty (so a stale same-name file from a
        prior run can't be appended to); re-opening it later keeps its content."""
        path = self.project_dir / name if self.project_dir else Path(name)
        if name not in self._docs:              # first use this lesson -> clean it
            self._reset_file(path)
            self._docs[name] = ""
        elif not path.exists():
            path.write_text("")
        self._focus_editor()
        xdo.key("ctrl+o"); time.sleep(0.8)       # Open File dialog
        self._fit_dialog_into_frame()            # so it's not clipped in the video
        xdo.key("ctrl+a"); time.sleep(0.1)       # clear the prefilled name/location
        xdo.type_str(str(path)); time.sleep(0.3)
        xdo.key("Return")
        time.sleep(DIALOG_CLOSE)                 # wait for the dialog to fully close

    def _fit_dialog_into_frame(self):
        """Resize + move the just-opened dialog so it sits inside the recorded
        window region (otherwise it centers on screen / is wider than the 9:16
        window and gets clipped). Guarded so it never moves the editor itself."""
        g = self.geom
        win = subprocess.run(["xdotool", "getactivewindow"],
                             capture_output=True, text=True).stdout.strip()
        if not win or win == str(self.wid):
            return                               # no dialog up (don't move the editor)
        w = max(360, g["w"] - 16)
        h = max(300, int(g["h"] * 0.55))
        x = g["x"] + 8
        y = g["y"] + (g["h"] - h) // 2
        subprocess.run(["xdotool", "windowsize", win, str(w), str(h)], check=False)
        subprocess.run(["xdotool", "windowmove", win, str(x), str(y)], check=False)
        time.sleep(0.2)

    # ---- focus via clicks (editor top region / terminal bottom region) -----
    @staticmethod
    def _click(x, y):
        # NOTE: no --sync — it hangs ~15s under KWin waiting for a pointer event.
        subprocess.run(["xdotool", "mousemove", str(x), str(y), "click", "1"],
                       check=False)

    def _focus_editor(self):
        g = self.geom
        self._click(g["x"] + g["w"] // 2, g["y"] + 200)
        time.sleep(0.15)

    def _focus_terminal(self):
        g = self.geom
        self._click(g["x"] + g["w"] // 2, g["y"] + g["h"] - 110)
        time.sleep(0.15)

    # ---- low-level editor ops (shared paced typing / incremental search) ----
    _type_lines = staticmethod(_xdotype.type_lines)
    _find_select = staticmethod(_xdotype.find_select)

    # ---- lifecycle ---------------------------------------------------------
    def begin_lesson(self, clear=True):
        # Clear the terminal panel so previous commands/output aren't on screen.
        # Use Ctrl+L (sent via key(), which clears modifiers) rather than typing
        # the word "clear": a stray Shift/Caps on the first keystroke after focus
        # used to upper-case it to "CLEAR" (-> "command not found", leaving that
        # error in frame). A control chord can't be upper-cased, so this is robust.
        self._focus_terminal()
        xdo.key("ctrl+l"); time.sleep(0.4)
        self._focus_editor()
        if clear:
            xdo.key("ctrl+a", "Delete"); time.sleep(0.2)
        self._docs[self.current_file] = ""      # editor now matches an empty buffer
        xdo.key("ctrl+s"); time.sleep(0.3)      # persist the empty doc, brief settle

    def play(self, clip):
        # paplay: PulseAudio-native, ~30ms startup, no SDL/video init like ffplay.
        return subprocess.Popen(["paplay", str(clip)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ---- per-action: silent prep BEFORE audio ------------------------------
    def prepare_type(self):
        self._focus_editor()
        xdo.key("ctrl+End")                     # append at document end

    def prepare_find(self):
        self._focus_editor()

    def prepare_replace(self):
        self._focus_editor()

    def prepare_run(self):
        self._focus_editor()
        xdo.key("ctrl+s"); time.sleep(0.2)      # save before compiling

    def _goto(self, line, col):
        """Place the cursor at (1-based `line`, 0-based `col`) with the keyboard
        only, robust to dynamic word wrap: 'Go to Line' (Ctrl+G) navigates by
        LOGICAL line (not visual/wrapped lines), and Right moves by logical
        character. Two Homes settle at logical column 0 despite Smart Home."""
        self._focus_editor()
        xdo.key("ctrl+g"); time.sleep(0.3)      # Go to Line overlay
        xdo.key("ctrl+a"); time.sleep(0.1)      # replace any pre-filled number
        xdo.type_str(str(line)); time.sleep(0.15)
        xdo.key("Return"); time.sleep(0.2)      # jump to the line, overlay closes
        xdo.key("Home"); xdo.key("Home"); time.sleep(0.05)   # -> logical column 0
        if col:
            xdo.key("Right", repeat=col)
        time.sleep(0.1)

    # ---- per-action: visible work, concurrent with the playing clip --------
    def do_type(self, code, duration):
        time.sleep(TYPE_LEAD)                   # tiny lead so they start together
        buf = self._docs.get(self.current_file, "")
        sep = ""
        # consecutive `type` steps must not run together on one line: if the doc
        # doesn't already end with a newline and this code doesn't start with one,
        # break to a fresh line first (the model isn't consistent about this).
        if buf and not buf.endswith("\n") and not code.startswith("\n"):
            xdo.key("Return")
            sep = "\n"
        n = max(1, len(code))
        fill = max(0.3, duration - TYPE_LEAD - 0.15)   # span the rest of the clip
        self._type_lines(code, max(MIN_CHAR_MS, fill * 1000 / n))
        self._docs[self.current_file] = buf + sep + code

    def do_find(self, target):
        time.sleep(TYPE_LEAD)
        self._find_select(target)

    def do_replace(self, find, replacement, duration):
        """Edit in place: compute the exact changed region from the tracked file
        text, navigate to it, select what's being replaced, and type only the new
        part — so a multi-line edit "goes to the right line and adds the code"
        instead of relying on (single-line-only) incremental search."""
        time.sleep(TYPE_LEAD)
        text = self._docs.get(self.current_file, "")
        new = text.replace(find, replacement, 1)
        if new == text:
            return                              # `find` not present — nothing to do
        self._docs[self.current_file] = new
        off, old_mid, new_mid = _diff_region(text, new)
        line, col = _line_col(text, off)
        self._goto(line, col)
        hold = 0.0
        if old_mid:                             # replacing existing text: select it
            xdo.key("shift+Right", repeat=len(old_mid))
            hold = 0.4
            time.sleep(hold)                    # show the selection before overwrite
        n = max(1, len(new_mid))
        fill = max(0.3, duration - TYPE_LEAD - hold - 0.2)
        self._type_lines(new_mid, max(MIN_CHAR_MS, fill * 1000 / n))

    def do_run(self, cmd):
        time.sleep(TYPE_LEAD)
        self._focus_terminal()
        xdo.type_delay(cmd, 28)
        xdo.key("Return")

    def do_explorer(self, duration):
        """Briefly reveal the Project explorer with the Ctrl+Alt+B shortcut: toggle
        it open, hold it while the narration explains the project (the files from
        the `.kateproject` Kate launches with), then toggle it closed so the editor
        returns to full width before the next step types. Uses the keyboard
        shortcut rather than a button click, so the sidebar button can stay hidden
        for a wider editor and there are no pixel coordinates to calibrate."""
        time.sleep(TYPE_LEAD)                    # tiny lead so it tracks the voice
        self._focus_editor()                     # aim the shortcut at Kate, not Konsole
        xdo.key(EXPLORER_TOGGLE)                 # open
        time.sleep(0.6)                          # let the panel slide open
        hold = max(0.4, duration - TYPE_LEAD - 1.0)   # explain while it's open
        time.sleep(hold)
        xdo.key(EXPLORER_TOGGLE)                 # close again
        time.sleep(0.4)                          # let it slide shut

    def after(self, action):
        time.sleep(0.08)
