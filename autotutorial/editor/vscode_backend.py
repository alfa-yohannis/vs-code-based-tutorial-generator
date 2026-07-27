"""VSCodeBackend: drive a portrait VS Code window to render a lesson.

A concrete `EditorBackend` (Strategy) alongside `KateBackend`. Window/process
launch lives in `autotutorial.vscode`; this class holds the lesson-rendering
behaviour, expressed with VS Code keybindings:

    focus editor      Ctrl+1            focus terminal    Ctrl+`
    open file         Ctrl+P (Quick Open)   go to line    Ctrl+G  (line:col)
    find/highlight    Ctrl+F            toggle tree       Ctrl+B

The pure typing/diff logic is shared with Kate via `editor._xdotype`, so the two
backends differ only in these editor-specific keys. Pacing matches Kate: typing
SPANS the whole narration clip (voice and typing end together), with MIN_CHAR_MS
a floor and no ceiling.
"""
import subprocess
import time
from pathlib import Path

from .. import vscode, xdo
from . import _xdotype
from .backend import EditorBackend

TYPE_LEAD = 0.12
MIN_CHAR_MS = 110
# Fraction of the window height the integrated terminal should occupy. It's a thin
# strip by default, which clips `run` output; a taller panel keeps it on screen.
TERMINAL_FRAC = 1 / 3


class VSCodeBackend(EditorBackend):
    def __init__(self, wid, geom, project_dir=None, primary_file=None):
        self.wid = wid
        self.geom = geom
        self.project_dir = Path(project_dir) if project_dir else None
        self.current_file = primary_file
        self._docs = {}                          # filename -> current text (tracked)

    @classmethod
    def launch(cls, file_path, **kw):
        """Launch a portrait VS Code window (user's real profile) on `file_path`;
        return a backend bound to its window, geometry, and project directory."""
        file_path = Path(file_path).resolve()
        wid, geom = vscode.launch_minimal(file_path, **kw)
        return cls(wid, geom, project_dir=file_path.parent,
                   primary_file=file_path.name)

    # ---- newline: robust against auto-indent + suggestions, non-destructively
    def _newline(self):
        """Break to a new line so the next line's OWN leading spaces are its only
        indentation — verified by probe to be correct even though this VS Code
        (1.130.0) does NOT honour the workspace's editor.autoIndent/suggestion
        settings. Four keystrokes, none destructive:

          * Escape — dismiss any completion / parameter-hint popup so Enter can't
            be SWALLOWED into a suggestion (the "…]" + "for" run-together bug);
          * End    — put the cursor at the end of the current line, so Enter
            always splits at the line end (a clean new line), never mid-text;
          * Return — insert the line break;
          * Home   — move to column 0 (a MOVE, never a delete). If auto-indent
            added leading whitespace, the cursor now sits before it and the spaces
            we type push it right, where it becomes harmless TRAILING whitespace
            (invisible on screen, ignored by Python). If auto-indent is off, Home
            is a no-op.

        Worst case on a swallowed Enter is a cosmetic run-together — never a
        deleted line."""
        xdo.key("Escape"); time.sleep(0.10)      # close any completion popup
        xdo.key("End"); time.sleep(0.03)         # cursor to end of line -> clean split
        # "Insert Line Below" (Ctrl+Enter) instead of a plain Return: it is a
        # COMMAND, so a suggestion popup can't swallow it (plain Enter after a save
        # was being eaten between type-steps, running their code together).
        xdo.key("ctrl+Return"); time.sleep(0.05)
        xdo.key("Home")                          # column 0 (a move, never a delete)

    # ---- focus via keyboard commands (robust; no pixel coordinates) ---------
    def _focus_editor(self):
        xdo.key("ctrl+1"); time.sleep(0.15)      # focus first editor group

    def _focus_terminal(self):
        xdo.key("ctrl+grave"); time.sleep(0.2)   # focus (or open) the integrated terminal

    def _drag(self, x, y0, y1):
        """Drag the mouse from (x, y0) to (x, y1) — used to move a panel sash."""
        subprocess.run(["xdotool", "mousemove", str(x), str(y0)], check=False)
        time.sleep(0.2)
        subprocess.run(["xdotool", "mousedown", "1"], check=False); time.sleep(0.25)
        subprocess.run(["xdotool", "mousemove", str(x), str((y0 + y1) // 2)], check=False)
        time.sleep(0.1)
        subprocess.run(["xdotool", "mousemove", str(x), str(y1)], check=False); time.sleep(0.25)
        subprocess.run(["xdotool", "mouseup", "1"], check=False); time.sleep(0.3)

    def _resize_terminal(self, frac=TERMINAL_FRAC):
        """Make the integrated terminal ~`frac` of the window height. Maximize the
        panel first (a KNOWN state — its top sash sits just under the tab bar),
        then drag that sash down to the target, so this is robust no matter what
        panel size VS Code remembered. Drag coordinates come from the window's own
        geometry, and the window is focused/on top, so the drag stays inside it."""
        g = self.geom
        x = g["x"] + g["w"] // 2
        self._command("Toggle Maximized Panel")      # panel fills the area; sash at top
        time.sleep(0.6)
        top = g["y"] + 78                             # sash just below title + tab bar
        target = g["y"] + int(g["h"] * (1 - frac)) - 28   # leave the ~28px status bar
        if target > top:
            self._drag(x, top, target)

    def _command(self, name):
        """Run a Command Palette command by typing its title (Ctrl+Shift+P)."""
        xdo.key("ctrl+shift+p"); time.sleep(0.5)
        xdo.key("ctrl+a"); time.sleep(0.1)
        xdo.type_str(name); time.sleep(0.5)
        xdo.key("Return"); time.sleep(0.3)

    # ---- file switching (multi-class lessons) ------------------------------
    def open_file(self, name):
        """Open and focus file `name` via Quick Open (Ctrl+P). `name` resolves
        inside the project dir. The FIRST time a lesson opens a file it's reset to
        empty (a stale same-name file from a prior run can't be appended to);
        re-opening it later keeps its content."""
        path = self.project_dir / name if self.project_dir else Path(name)
        if name not in self._docs:               # first use this lesson -> clean it
            path.write_text("")
            self._docs[name] = ""
        elif not path.exists():
            path.write_text("")
        self._focus_editor()
        xdo.key("ctrl+p"); time.sleep(0.5)       # Quick Open
        xdo.key("ctrl+a"); time.sleep(0.1)       # clear any prefilled query
        xdo.type_str(name); time.sleep(0.5)      # match by file name
        xdo.key("Return"); time.sleep(0.6)

    # ---- lifecycle ---------------------------------------------------------
    def begin_lesson(self, clear=True):
        # open the terminal panel, size it to ~1/3 of the window, and clear it so
        # previous commands/output aren't on screen
        self._focus_terminal()
        self._resize_terminal()                  # taller panel keeps run output visible
        self._focus_terminal()
        xdo.key("ctrl+l"); time.sleep(0.4)       # Ctrl+L clears the shell screen
        self._focus_editor()
        xdo.key("ctrl+z"); time.sleep(0.2)       # undo any auto-inserted recommender code
        if clear:
            xdo.key("ctrl+a", "Delete"); time.sleep(0.2)
        self._docs[self.current_file] = ""       # editor now matches an empty buffer
        xdo.key("ctrl+s"); time.sleep(0.3)       # persist the empty doc, brief settle

    def play(self, clip):
        import subprocess
        return subprocess.Popen(["paplay", str(clip)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ---- per-action: silent prep BEFORE audio ------------------------------
    def prepare_type(self):
        self._focus_editor()
        # The previous step ended with Ctrl+S; the save makes Pylance re-analyse
        # and can pop a completion/diagnostic that SWALLOWS the first newline of
        # this step (running two steps' code together). Dismiss it and let things
        # settle before we append.
        xdo.key("Escape"); time.sleep(0.15)      # clear any popup from the save
        xdo.key("ctrl+End")                      # append at document end
        time.sleep(0.1)                          # cursor/focus settle

    def prepare_find(self):
        self._focus_editor()

    def prepare_replace(self):
        self._focus_editor()

    def prepare_run(self):
        self._focus_editor()
        xdo.key("ctrl+s"); time.sleep(0.2)       # save before compiling

    # ---- per-action: visible work, concurrent with the playing clip --------
    def do_type(self, code, duration):
        time.sleep(TYPE_LEAD)
        buf = self._docs.get(self.current_file, "")
        sep = ""
        if not buf:
            # First content in this file: wipe any auto-inserted skeleton a
            # language extension or Copilot may pre-fill into the empty file
            # (e.g. a Java class stub, a Python boilerplate line) — even after
            # begin_lesson cleared it — so we don't stack it atop the typed code.
            xdo.key("ctrl+a", "Delete"); time.sleep(0.1)
        elif not buf.endswith("\n") and not code.startswith("\n"):
            # Break onto a fresh line between two `type` steps. Use the hardened
            # newline (not a bare Return) so a popup can't swallow it — the bug
            # that ran "…[2, 4, 6]" and "total = 0" together on one line.
            self._newline()
            sep = "\n"
        n = max(1, len(code))
        fill = max(0.3, duration - TYPE_LEAD - 0.15)
        # Type with the hardened newline so intra-step line breaks also reset to
        # column 0 — auto-indent can't stack onto each line's own leading spaces.
        _xdotype.type_lines(code, max(MIN_CHAR_MS, fill * 1000 / n),
                            newline=self._newline)
        self._docs[self.current_file] = buf + sep + code
        xdo.key("ctrl+s")                        # persist to disk (format-on-save off)

    def do_find(self, target):
        time.sleep(TYPE_LEAD)
        _xdotype.find_select(target)

    def do_replace(self, find, replacement, duration):
        """Replace the first occurrence of `find` with `replacement`: select the
        target with incremental find (Ctrl+F selects the match; Esc keeps it),
        then type the replacement over the selection, paced across the clip. This
        is robust against the Ctrl+H Find/Replace widget's focus timing (which,
        right after a `find` with the Java LS busy, would let a stray Ctrl+A select
        the whole editor and wipe the buffer), and it reads clearly on screen — the
        text is found, then overwritten. `find` must be a single-line substring
        (incremental search is line-oriented); `replacement` may span lines."""
        time.sleep(TYPE_LEAD)
        text = self._docs.get(self.current_file, "")
        new = text.replace(find, replacement, 1)
        if new == text:
            return                               # `find` not present — nothing to do
        self._docs[self.current_file] = new
        self._focus_editor()
        _xdotype.find_select(find)               # select the first match of `find`
        n = max(1, len(replacement))
        fill = max(0.3, duration - TYPE_LEAD - 0.9)
        # Hardened newline here too: a multi-line replacement (e.g. a Python block)
        # keeps exact indentation and can't be tripped by auto-indent/popups. A
        # single-line replacement has no line breaks, so _newline never fires.
        _xdotype.type_lines(replacement, max(MIN_CHAR_MS, fill * 1000 / n),
                            newline=self._newline)
        xdo.key("ctrl+s")                        # persist the edit

    def do_run(self, cmd):
        time.sleep(TYPE_LEAD)
        self._focus_terminal()
        xdo.type_delay(cmd, 28)
        xdo.key("Return")

    def do_explorer(self, duration):
        """Briefly reveal the file tree with Ctrl+B (toggle the primary side bar):
        open it, hold while the narration explains the project, then close it so
        the editor returns to full width. The launcher starts with the side bar
        hidden, so the first toggle opens it."""
        time.sleep(TYPE_LEAD)
        self._focus_editor()                     # aim the shortcut at the window
        xdo.key("ctrl+b")                        # open
        time.sleep(0.6)
        hold = max(0.4, duration - TYPE_LEAD - 1.0)
        time.sleep(hold)
        xdo.key("ctrl+b")                        # close again
        time.sleep(0.4)

    def after(self, action):
        time.sleep(0.08)

    def teardown(self):
        """Close this lesson window so it doesn't linger and conflict with the next
        run (which cleans the same workspace, and would otherwise pop a save/reload
        dialog in the stale window). The lesson file is already saved, so closing
        won't prompt. Closes only our window (by its id) — never the user's IDE."""
        try:
            xdo.activate(self.wid); time.sleep(0.3)
            self._focus_editor()
            xdo.key("ctrl+s"); time.sleep(0.3)      # ensure saved -> no close prompt
            xdo.key("ctrl+shift+w"); time.sleep(0.6)  # Close Window
        except Exception:
            pass
