"""Editor-agnostic text helpers shared by the xdotool-driven backends.

These are pure/typing utilities used by both `KateBackend` and `VSCodeBackend`:
the minimal-diff computation for in-place edits, line/column math, and the
paced multi-line typing + incremental-search primitives. Keeping them here means
the two backends stay DRY and differ only in editor-specific keybindings.
"""
import time

from .. import xdo


def diff_region(old, new):
    """Minimal edit turning `old` into `new`, as (offset, old_mid, new_mid):
    replacing old[offset:offset+len(old_mid)] with new_mid does it. Computed from
    the common prefix and suffix, so an insertion yields old_mid == ""."""
    p, m = 0, min(len(old), len(new))
    while p < m and old[p] == new[p]:
        p += 1
    s, m = 0, m - p
    while s < m and old[-1 - s] == new[-1 - s]:
        s += 1
    return p, old[p:len(old) - s], new[p:len(new) - s]


def line_col(text, offset):
    """1-based line and 0-based column of `offset` within `text`."""
    head = text[:offset]
    return head.count("\n") + 1, offset - (head.rfind("\n") + 1)


def _plain_newline():
    """Default line break: just press Return. Used by editors (Kate) that honour
    our auto-indent-off config, so a typed line's own leading spaces are the only
    indentation and nothing is auto-inserted."""
    xdo.key("Return")


def type_lines(text, delay_ms, newline=_plain_newline):
    """Type multi-line text fast — one xdotool call per line, with an explicit
    line break between lines so newlines actually register in the editor.

    `newline` is the strategy for ending a line. It defaults to a plain Return;
    an editor that auto-indents or pops suggestions (VS Code) injects a hardened
    version that first dismisses popups and resets the cursor to column 0, so the
    ONLY leading whitespace on each line is what this function types. Each line's
    literal leading spaces therefore land verbatim, giving exact indentation."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line:
            xdo.type_delay(line, delay_ms)
        if i < len(lines) - 1:
            newline()


def find_select(text):
    """Incremental search selects the first match as you type; Esc keeps it.
    Ctrl+F opens the find bar in both Kate and VS Code."""
    xdo.key("ctrl+f"); time.sleep(0.3)
    xdo.key("ctrl+a"); time.sleep(0.1)      # clear any prior search term
    xdo.type_str(text); time.sleep(0.35)
    xdo.key("Escape"); time.sleep(0.15)     # close bar, match stays selected
