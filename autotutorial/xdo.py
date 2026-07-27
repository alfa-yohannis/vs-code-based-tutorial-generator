"""Thin wrappers around the `xdotool` CLI."""
import random
import subprocess
import time


def _run(args):
    subprocess.run(["xdotool", *args], check=False)


def activate(wid):
    _run(["windowactivate", "--sync", str(wid)])


def key(*keys, repeat=None, delay=None):
    args = ["key", "--clearmodifiers"]
    if repeat:
        args += ["--repeat", str(repeat)]
    if delay is not None:
        args += ["--delay", str(delay)]
    args += list(keys)
    _run(args)


def type_str(s):
    """Type a literal string (no per-char pacing)."""
    # NOTE: no --clearmodifiers on `type` — it interleaves modifier up/down
    # events around every keystroke and intermittently drops keys (spaces).
    _run(["type", "--", s])


def type_delay(text, delay_ms):
    """Type a whole (possibly multi-line) string in ONE xdotool call, with a
    fixed per-character delay in ms. Far faster and more precisely timed than
    one subprocess per character — total time ≈ len(text) * delay_ms."""
    _run(["type", "--delay", str(int(delay_ms)), "--", text])


def jitter(base):
    """A human-ish delay around `base` seconds (±30%), floored at 12ms."""
    return max(0.012, base * (0.7 + 0.6 * random.random()))


def type_human(s, base_delay):
    """Type `s` one char at a time with jittered delays."""
    for ch in s:
        _run(["type", "--clearmodifiers", "--", ch])
        time.sleep(jitter(base_delay))


def getgeometry(wid):
    out = subprocess.run(
        ["xdotool", "getwindowgeometry", "--shell", str(wid)],
        capture_output=True, text=True,
    ).stdout
    g = {}
    for line in out.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            g[k] = v
    return {"x": int(g["X"]), "y": int(g["Y"]),
            "w": int(g["WIDTH"]), "h": int(g["HEIGHT"])}


def windowsize(wid, w, h):
    _run(["windowsize", str(wid), str(w), str(h)])


def windowmove(wid, x, y):
    _run(["windowmove", str(wid), str(x), str(y)])


def unmaximize(wid):
    """Clear the maximized state on `wid` via an EWMH `_NET_WM_STATE` REMOVE
    message, so it can be resized/moved. KWin ignores windowsize/move on a
    maximized window, and VS Code often opens a new window maximized (it inherits
    another window's state) — which otherwise leaves it stuck full-screen instead
    of the 9:16 rect. A no-op if the window isn't maximized, or if python-xlib
    isn't installed."""
    try:
        from Xlib import X, display
        from Xlib.protocol import event
    except ImportError:
        return
    d = display.Display()
    try:
        win = d.create_resource_object("window", int(wid))
        state = d.intern_atom("_NET_WM_STATE")
        vert = d.intern_atom("_NET_WM_STATE_MAXIMIZED_VERT")
        horz = d.intern_atom("_NET_WM_STATE_MAXIMIZED_HORZ")
        msg = event.ClientMessage(window=win, client_type=state,
                                  data=(32, [0, vert, horz, 1, 0]))  # 0 = REMOVE
        d.screen().root.send_event(
            msg, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.sync()
    finally:
        d.close()


def search_window(name_substr):
    """Return the first window id whose title contains `name_substr`, or None."""
    out = subprocess.run(
        ["xdotool", "search", "--name", name_substr],
        capture_output=True, text=True,
    ).stdout.strip()
    ids = out.splitlines()
    return ids[0] if ids else None
