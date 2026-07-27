"""Build a sidecar .srt from narration cues.

Cues are (start, end, text) in seconds on the same monotonic clock the recorder
started on; `write_srt` rebases them to the video's zero. The .srt is written
NEXT TO the video (not burned in) — players load it automatically and YouTube
takes it as a caption track.
"""
from pathlib import Path


def _fmt_ts(seconds):
    seconds = max(0.0, seconds)
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path, cues, zero=0.0):
    """Write cues (start, end, text) to `path` as SRT, rebased so `zero` == 0.
    Skips blank text; clamps each cue to a minimum visible duration."""
    blocks = []
    n = 0
    for start, end, text in cues:
        text = (text or "").strip()
        if not text:
            continue
        n += 1
        s = start - zero
        e = max(end - zero, s + 0.5)
        blocks.append(f"{n}\n{_fmt_ts(s)} --> {_fmt_ts(e)}\n{text}\n")
    Path(path).write_text("\n".join(blocks), encoding="utf-8")
    return n
