"""Isolated minimal Kate: launch + window/process/config management.

Native Java highlighting, an embedded Konsole terminal panel (code + output in
one window), no extension management. We run an ISOLATED instance (own
XDG_CONFIG_HOME + XDG_DATA_HOME) so the user's Kate is untouched. The lesson
rendering itself lives in `autotutorial.editor.kate_backend.KateBackend`.
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

from . import xdo
from .config import PROJECT_ROOT

CONFIG_DIR = PROJECT_ROOT / ".kate-min"      # isolated XDG_CONFIG_HOME
DATA_DIR = PROJECT_ROOT / ".kate-min-data"   # isolated XDG_DATA_HOME (Kate session lives here)

# Minimal-UI / exact-typing keys applied ON TOP of the user's own katerc, so the
# user's color theme, font, and editor look are preserved. KConfig merges
# repeated groups and the LAST value for a key wins, so appending these overrides
# the user's UI settings without touching their theme/font/renderer keys.
#
# Restore Window Configuration=true makes Kate restore the anonymous session we
# copy into DATA_DIR (see _seed_session). THAT SESSION IS AUTHORITATIVE for the
# chrome and tool views: it carries the user's exact setup — toolbar + menu bar
# hidden; only the Konsole and Project explorer buttons in the sidebar (Output /
# Diagnostics / Search buttons hidden); and the enabled plugin set. We do NOT
# force plugin states here, so we never fight the user's own session config.
# These overrides only add what the session doesn't: exact-typing behaviour and
# the restore toggle. katekonsoleplugin=true is the one harmless default that
# keeps the terminal available even if no session is found to restore.
OVERRIDES = """\

[General]
Show Menu Bar=false
Show Tab Bar=true
Show Url Nav Bar=false
Show Symbol In Navigation Bar=false
Show welcome view for new window=false
Show Welcome Once=false
Show output view for message type=0
Restore Window Configuration=true

[Plugins]
katekonsoleplugin=true

[KTextEditor Document]
Auto Brackets=false
Word Wrap=false

[KTextEditor View]
Auto Completion=false
Keyword Completion=false
Dynamic Word Wrap=true
Scroll Bar Mini Map=false
Show Scrollbar Mini Map=false
"""

USER_CONFIG = Path.home() / ".config"
USER_DATA = Path.home() / ".local" / "share"


def _seed_config():
    """Seed the isolated config from the user's real Kate/Konsole config, then
    append the minimal overrides — so the user's own theme/font are used."""
    CONFIG_DIR.mkdir(exist_ok=True)
    base = ""
    user_katerc = USER_CONFIG / "katerc"
    if user_katerc.exists():
        base = user_katerc.read_text()
    (CONFIG_DIR / "katerc").write_text(base + OVERRIDES)
    # mirror the user's Konsole appearance in the embedded terminal panel
    user_konsolerc = USER_CONFIG / "konsolerc"
    if user_konsolerc.exists():
        (CONFIG_DIR / "konsolerc").write_text(user_konsolerc.read_text())
    _seed_session()


def _seed_session():
    """Copy the user's anonymous Kate session into the isolated XDG_DATA_HOME so
    the minimal window inherits their exact chrome: toolbar + menu bar hidden,
    and only the Konsole tool view button in the sidebar (no Output / Diagnostics
    / Search). Open documents and recent files are stripped so none of the user's
    files are reopened — the lesson's target file is passed on the command line.
    The Project explorer's sidebar button is forced hidden (a wider editor); the
    lesson toggles that panel with the Ctrl+Alt+B shortcut instead of a button."""
    src = USER_DATA / "kate" / "anonymous.katesession"
    if not src.exists():
        return
    dest = DATA_DIR / "kate"
    dest.mkdir(parents=True, exist_ok=True)
    out, section = [], None
    for line in src.read_text().splitlines():
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            if section in ("Recent Files", "Document 0"):
                continue                         # drop the group entirely
            out.append(line); continue
        if section in ("Recent Files", "Document 0"):
            continue                             # drop the group's keys
        if section == "Open Documents" and line.startswith("Count="):
            out.append("Count=0"); continue
        if section == "MainWindow0-ViewSpace 0":
            if line.startswith(("Count=", "Documents=", "Active View=")):
                out.append(line.split("=", 1)[0] + ("=0" if line[0] == "C" else "="))
                continue
        if line.startswith("Kate-MDI-ToolView-kateproject-Show-Button-In-Sidebar"):
            # hide the Project explorer button -> wider editor; the lesson opens
            # the panel with Ctrl+Alt+B, so no visible button is needed
            out.append("Kate-MDI-ToolView-kateproject-Show-Button-In-Sidebar=false")
            continue
        out.append(line)
    (dest / "anonymous.katesession").write_text("\n".join(out) + "\n")


def _write_kateproject(directory):
    """Write a .kateproject so Kate's Project explorer plugin treats `directory`
    as a project and shows its dirs/files (recursively) when its sidebar button is
    clicked. The plugin auto-loads it whenever a file in the dir is opened."""
    (directory / ".kateproject").write_text(json.dumps({
        "name": directory.name,
        "files": [{"directory": ".", "recursive": 1}],
    }, indent=2) + "\n")


def _clean_workspace(directory):
    """Remove every `.java` file (recursively, including subfolders) and Kate
    swap files under `directory`, so each run starts from a clean workspace and
    `javac *.java` never compiles stale classes left by a previous lesson."""
    for pattern in ("*.java", ".*.kate-swp"):
        for p in directory.rglob(pattern):
            try:
                p.unlink()
            except OSError:
                pass


# ---- process / window management ---------------------------------------
def _iter_isolated_pids():
    out = subprocess.run(["pgrep", "-x", "kate"], capture_output=True, text=True).stdout
    for pid in out.split():
        try:
            if b"kate-min" in Path(f"/proc/{pid}/environ").read_bytes():
                yield pid
        except OSError:
            pass


def _kill_isolated():
    for pid in _iter_isolated_pids():
        try:
            os.kill(int(pid), 15)
        except OSError:
            pass


def _find_window():
    for pid in _iter_isolated_pids():
        w = subprocess.run(["xdotool", "search", "--pid", pid, "--class", "kate"],
                           capture_output=True, text=True).stdout.split()
        if w:
            return w[-1]
    return None


def _active_monitor():
    """(x, y, w, h) of the monitor currently under the mouse pointer."""
    loc = subprocess.run(["xdotool", "getmouselocation", "--shell"],
                         capture_output=True, text=True).stdout
    px = py = 0
    for line in loc.splitlines():
        if line.startswith("X="):
            px = int(line[2:])
        elif line.startswith("Y="):
            py = int(line[2:])
    out = subprocess.run(["xrandr", "--listmonitors"],
                         capture_output=True, text=True).stdout
    mons = []
    for line in out.splitlines():
        m = re.search(r"(\d+)/\d+x(\d+)/\d+\+(\d+)\+(\d+)", line)
        if m:
            mw, mh, mx, my = map(int, m.groups())
            mons.append((mx, my, mw, mh))
    for (mx, my, mw, mh) in mons:
        if mx <= px < mx + mw and my <= py < my + mh:
            return (mx, my, mw, mh)
    return mons[0] if mons else (0, 0, 1920, 1080)


def launch_minimal(file_path, w=576, h=1024, right_edge=None):
    """Launch an isolated, minimal Kate on `file_path`; return (wid, geom).

    The window is pinned to the right edge of the monitor under the mouse
    pointer (the "current active monitor")."""
    _kill_isolated(); time.sleep(2)
    _seed_config()

    file_path = Path(file_path).resolve()
    file_path.parent.mkdir(parents=True, exist_ok=True)
    _clean_workspace(file_path.parent)             # fresh start: drop stale .java
    _write_kateproject(file_path.parent)           # Project explorer shows the dir
    # .kateconfig disables auto-indent in the project dir so typed code is exact
    (file_path.parent / ".kateconfig").write_text(
        "kate: indent-mode none; replace-tabs off; tab-width 2;\n")
    file_path.write_text("")                       # (re)create the primary file empty

    env = dict(os.environ, XDG_CONFIG_HOME=str(CONFIG_DIR),
              XDG_DATA_HOME=str(DATA_DIR))
    subprocess.Popen(["kate", "-n", str(file_path)], env=env,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)

    wid = None
    for _ in range(40):
        time.sleep(0.5)
        wid = _find_window()
        if wid:
            break
    if not wid:
        raise RuntimeError("Kate window not found after launch")
    time.sleep(3)                      # let the editor + Java highlighter settle
    xdo.activate(wid); time.sleep(0.4)
    # The restored session already shows the Konsole panel at the bottom, so we
    # must NOT toggle F4 here (that would hide it).
    mx, my, mw, mh = _active_monitor()
    if right_edge is None:
        right_edge = mx + mw           # right edge of the active monitor
    xdo.windowsize(wid, w, h)
    xdo.windowmove(wid, right_edge - w, my)
    time.sleep(0.6)
    geom = xdo.getgeometry(wid)
    print(f"kate: {geom['w']}x{geom['h']} +{geom['x']}+{geom['y']}")
    return wid, geom
