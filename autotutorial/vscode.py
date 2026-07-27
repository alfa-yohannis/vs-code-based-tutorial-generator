"""Launch VS Code as a portrait 9:16 window using the user's REAL profile.

Unlike Kate we do NOT fork a fresh, isolated profile: that would drop the user's
theme, extensions and sign-in and pop first-run modals (e.g. the GitHub Copilot
login). Instead we open a NEW WINDOW in the user's running instance
(`code --new-window <workspace>`), so it inherits their real config + extensions,
already authenticated, then resize just that window (matched by its workspace
title, never the user's other windows) to 9:16 flush to the top of the active
monitor.

Exact typing needs auto-closing brackets/quotes and auto-indent OFF. Rather than
touch the user's global settings, we write those overrides into a WORKSPACE
`.vscode/settings.json` (workspace settings win over user settings for that folder
only) — the VS Code analog of the project `.kateconfig` the Kate path writes.
"""
import json
import subprocess
import time
from pathlib import Path

from . import xdo
# Reuse the generic (non-Kate-specific) monitor + workspace-cleaning helpers.
from .kate import _active_monitor, _clean_workspace

# Editor overrides applied at the WORKSPACE level so typed code reproduces the
# source exactly (no auto-inserted brackets/quotes, no reformatting or
# completion stealing keystrokes) — without changing the user's global profile.
WORKSPACE_SETTINGS = {
    "editor.autoClosingBrackets": "never",
    "editor.autoClosingQuotes": "never",
    "editor.autoClosingOvertype": "never",
    "editor.autoSurround": "never",
    "editor.autoIndent": "none",
    "editor.formatOnType": False,
    "editor.formatOnPaste": False,
    "editor.tabCompletion": "off",
    "editor.quickSuggestions": False,
    "editor.suggestOnTriggerCharacters": False,
    "editor.acceptSuggestionOnEnter": "off",
    "editor.parameterHints.enabled": False,
    "editor.wordWrap": "off",
    "editor.detectIndentation": False,
    "editor.insertSpaces": True,
    "editor.tabSize": 2,
    "editor.minimap.enabled": False,
    "editor.formatOnSave": False,           # saving must NOT reindent typed code
    "editor.codeActionsOnSave": {},         # no organize-imports etc. on save
    "files.autoSave": "off",
    "explorer.openEditors.visible": 0,      # lead the Explorer with the FOLDER tree
    "explorer.compactFolders": False,
    # keep pop-ups / toasts out of the recording
    "extensions.ignoreRecommendations": True,
    "workbench.tips.enabled": False,
    "git.openRepositoryInParentFolders": "never",
    "editor.hover.enabled": False,          # no hover cards while highlighting
    "editor.lightbulb.enabled": "off",      # no Code-Action bulb popping in the gutter
    "breadcrumbs.enabled": False,
    # Turn OFF everything that auto-writes code, so nothing pre-fills the empty
    # file (which caused a duplicate class) and no ghost text appears on camera.
    "editor.inlineSuggest.enabled": False,      # no inline/ghost suggestions
    "github.copilot.enable": {"*": False},      # Copilot off in this workspace
    "github.copilot.inlineSuggest.enable": False,
    "editor.suggest.preview": False,
    "editor.suggest.showClasses": False,
    "java.completion.enabled": False,           # no Java auto-completion
    "java.autobuild.enabled": False,            # no background build noise
    "java.signatureHelp.enabled": False,
    "java.saveActions.organizeImports": False,
    # Python (Pylance) analog of the java.* lines above — keep typing exact and
    # the screen clean for --language python (auto-imports / completion off).
    "python.analysis.autoImportCompletions": False,
    "python.analysis.completeFunctionParens": False,
    "python.analysis.indexing": False,          # no background indexing noise
    "editor.suggest.showFunctions": False,
    "workbench.editor.empty.hint": "hidden",    # no "Generate code…" empty-file hint
}

# The exact-typing settings that MUST hold no matter what — re-asserted per
# language below. VS Code resolves settings by precedence: a LANGUAGE-specific
# value (e.g. "[python]": {...}) outranks a general one, AT THE SAME OR LOWER
# scope. The user's global settings already carry a "[java]" block, so our
# GENERAL workspace "editor.autoIndent" could be overridden for that language.
# Writing these keys inside our own workspace "[python]"/"[java]" blocks puts
# them at the highest-precedence slot, so auto-indent stays off (exact
# indentation) and Enter never accepts a suggestion (which was SWALLOWING the
# newline — running two lines together, or deleting the line above).
_EXACT_TYPING_PER_LANGUAGE = {
    "editor.autoIndent": "none",                # Enter must NOT auto-indent
    "editor.acceptSuggestionOnEnter": "off",    # Enter must insert a newline, never accept
    "editor.autoClosingBrackets": "never",
    "editor.autoClosingQuotes": "never",
    "editor.tabCompletion": "off",
    "editor.quickSuggestions": False,
    "editor.suggestOnTriggerCharacters": False,
    "editor.formatOnType": False,
    "editor.formatOnPaste": False,
    "editor.formatOnSave": False,
    "editor.detectIndentation": False,
    "editor.insertSpaces": True,
    "editor.tabSize": 2,
}
for _lang in ("[python]", "[java]"):
    # dict(...) so each language gets its own copy, not a shared reference.
    WORKSPACE_SETTINGS[_lang] = dict(_EXACT_TYPING_PER_LANGUAGE)


def _write_workspace_settings(ws):
    """Write `.vscode/settings.json` in the workspace so exact-typing overrides
    apply to this folder only (the user's global settings are untouched)."""
    (ws / ".vscode").mkdir(parents=True, exist_ok=True)
    (ws / ".vscode" / "settings.json").write_text(
        json.dumps(WORKSPACE_SETTINGS, indent=2) + "\n")


def _code_window_ids():
    """Set of all current VS Code top-level window ids (class 'Code')."""
    out = subprocess.run(["xdotool", "search", "--class", "Code"],
                         capture_output=True, text=True).stdout
    return set(out.split())


# A real editor window is at least this big. VS Code also keeps tiny background
# helper windows of the same 'Code' class (seen at 10x10 and 200x200); binding
# the backend to one would be fatal, so anything smaller is ignored.
_MIN_EDITOR_W = 300
_MIN_EDITOR_H = 300


def _window_name(wid):
    return subprocess.run(["xdotool", "getwindowname", wid],
                          capture_output=True, text=True).stdout.strip()


def _window_size(wid):
    try:
        g = xdo.getgeometry(wid)
        return g["w"], g["h"]
    except Exception:
        return 0, 0


def _find_workspace_window(ws_name, ids=None):
    """Return an EXISTING real editor window already open on workspace `ws_name`
    (its title shows the folder as root + 'Visual Studio Code'), or None.

    Fallback for a crashed previous run: `code --new-window` on an ALREADY-open
    folder just FOCUSES the existing window instead of creating a new one, so a
    leftover window makes detection see 'nothing new' and fail. Reusing it is safe
    — VS Code live-reloads the .vscode/settings.json we just wrote, the primary
    file was recreated empty, and begin_lesson clears the editor. `ws_name` is
    specific enough (e.g. 'tutorial_ws') not to match the user's main IDE window
    ('auto_tutorial')."""
    for wid in (ids if ids is not None else _code_window_ids()):
        w, h = _window_size(wid)
        if w < _MIN_EDITOR_W or h < _MIN_EDITOR_H:
            continue                           # skip tiny helper windows
        name = _window_name(wid)
        if ws_name and ws_name in name and "Visual Studio Code" in name:
            return wid
    return None


def _wait_new_window(before, ws_name, tries=160):
    """Return the id of the editor window that appeared AFTER `before` (the ids
    captured before launch). We open in the user's running instance (real
    profile), so every window shares one PID — "what's NEW since `before`" is how
    we find ours. Two traps this dodges:

      * TINY HELPERS: VS Code keeps small background windows of the same 'Code'
        class; we skip anything below a real editor's size so we never bind one.
      * SLOW / CUSTOM TITLE: a brand-new editor window is titled just "code" until
        its workbench loads, and the user may customise window.title. So we accept
        a title match on EITHER "Visual Studio Code" OR the workspace folder name
        `ws_name` (always present via ${rootName}); and as a last resort, a single
        new real-sized window that persists across two checks, even if its title
        hasn't settled — which survives a slow, contended startup.

    Waits up to ~`tries` * 0.5 s (default ~80 s) — generous, because the machine
    can be busy generating narration/video at the same time."""
    stable = None                              # a real-sized window seen last round
    for _ in range(tries):
        time.sleep(0.5)
        fresh = _code_window_ids() - before
        real = []
        for wid in fresh:
            w, h = _window_size(wid)
            if w < _MIN_EDITOR_W or h < _MIN_EDITOR_H:
                continue                       # tiny helper window — ignore
            name = _window_name(wid)
            if "Visual Studio Code" in name or (ws_name and ws_name in name):
                return wid                     # confident title match
            real.append(wid)
        # Fallback: exactly one new real-sized window whose title hasn't settled.
        # Require it two rounds running so we don't grab a transient splash.
        if len(real) == 1:
            if stable == real[0]:
                return real[0]
            stable = real[0]
        else:
            stable = None
    return None


def launch_minimal(file_path, w=576, h=1024, right_edge=None):
    """Open `file_path` in a new VS Code window (user's real profile), size it to
    a `w`x`h` portrait rect flush to the top of the monitor under the mouse, and
    return (wid, geom). The workspace is the file's parent directory."""
    file_path = Path(file_path).resolve()
    ws = file_path.parent
    ws.mkdir(parents=True, exist_ok=True)
    _clean_workspace(ws)                    # fresh start: drop stale .java
    _write_workspace_settings(ws)           # exact-typing (workspace-scoped)
    if file_path.exists():                  # remove the target file first, if present,
        file_path.unlink()                  # so it's created fresh (new inode)
    file_path.write_text("")                # (re)create the primary file empty

    # Snapshot existing windows FIRST, so we can tell which one is ours. A window
    # already open on this workspace (leftover from a crashed run) means `code
    # --new-window` will just FOCUS it rather than open a new one — so remember it
    # as the fallback target.
    before = _code_window_ids()
    reuse = _find_workspace_window(ws.name, before)
    # A new window in the running instance -> inherits the real profile.
    # --disable-workspace-trust: without it an untrusted folder opens in Restricted
    # Mode, which IGNORES our workspace .vscode/settings.json — so auto-indent and
    # IntelliSense stay ON and corrupt the typed code (swallowed newlines, eaten
    # keystrokes). Trusting the folder makes those exact-typing overrides apply.
    subprocess.Popen(["code", "--new-window", "--disable-workspace-trust",
                      str(ws), str(file_path)],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)

    # Prefer a genuinely new window; if none appears (VS Code focused the leftover
    # instead), reuse that one. Wait only briefly when we already have a fallback.
    wid = _wait_new_window(before, ws.name, tries=(24 if reuse else 160))
    if not wid:
        wid = reuse
    if not wid:
        raise RuntimeError(
            "VS Code window not found after launch. The window may still be "
            "loading (heavy machine), or a modal blocked the new one. Close stray "
            "'code' windows and retry, or run the command once the machine is idle.")
    time.sleep(4)                            # let the workbench + extensions settle

    xdo.activate(wid); time.sleep(0.3)
    xdo.key("Escape"); time.sleep(0.2)       # dismiss any first-run modal (no-op if none)

    mx, my, mw, mh = _active_monitor()
    if right_edge is None:
        right_edge = mx + mw                 # right edge of the active monitor
    xdo.unmaximize(wid); time.sleep(0.3)     # a maximized window ignores size/move
    xdo.windowsize(wid, w, h)
    xdo.windowmove(wid, right_edge - w, my)  # my = monitor top -> flush to the top
    time.sleep(0.6)
    # Make the Explorer (folder file-tree) the active side-bar view, so that when
    # the `explorer` lesson step presses Ctrl+B it reveals the FOLDER STRUCTURE
    # (not Search/last view). Then start with the side bar hidden for a wide
    # editor; the `explorer` step toggles it back with Ctrl+B.
    xdo.key("ctrl+shift+e"); time.sleep(0.4) # focus the Explorer file tree
    xdo.key("ctrl+1"); time.sleep(0.1)       # focus the editor so Ctrl+B targets it
    xdo.key("ctrl+b"); time.sleep(0.3)       # hide the side bar
    _clear_notifications()                   # dismiss startup recommender/tips toasts
    geom = xdo.getgeometry(wid)
    print(f"code: {geom['w']}x{geom['h']} +{geom['x']}+{geom['y']}")
    return wid, geom


def _clear_notifications():
    """Dismiss any startup notification toasts (extension recommender, tips, trust
    banner, ...) so none linger into the recording. Runs the "Clear All
    Notifications" command via the Command Palette (Ctrl+Shift+P is already in
    command mode, so we type WITHOUT Ctrl+A — that would drop the leading '>' and
    turn it into a file search). A trailing Escape closes the palette whether or
    not the command ran (it's hidden when there are no notifications). This never
    toggles Do-Not-Disturb (global; would affect the user's other windows), and
    `extensions.ignoreRecommendations` already stops the recommender re-appearing."""
    xdo.key("ctrl+1"); time.sleep(0.1)       # focus editor so the palette opens cleanly
    xdo.key("ctrl+shift+p"); time.sleep(0.5)
    xdo.type_str("Clear All Notifications"); time.sleep(0.4)
    xdo.key("Return"); time.sleep(0.2)
    xdo.key("Escape"); time.sleep(0.2)       # ensure the palette is closed
