"""Make a thumbnail: grab a frame from the video and draw a simple, bold, white,
centered title over it.

The title is meant to be SHORT (e.g. "Java\\nMethod"): use a literal "\\n" (or a
real newline) in the title to break it into lines — each line is centered. Pass a
clean title via the caller's --title; otherwise a short title is derived from the
topic (never the whole sentence).
"""
import glob
import re
import subprocess
from pathlib import Path

DEFAULT_FONT_SIZE = 120
WRAP_WIDTH = 14            # only used to fold an over-long title with no explicit breaks


def _duration(video):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(video)],
        capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def _frame_width(video):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width", "-of", "default=nw=1:nk=1", str(video)],
        capture_output=True, text=True).stdout.strip()
    try:
        return int(out)
    except ValueError:
        return 1080


def _find_font():
    """Prefer a BOLD font so the title renders bold."""
    for pattern in ("/usr/share/fonts/**/DejaVuSans-Bold.ttf",
                    "/usr/share/fonts/**/*Bold*.ttf",
                    "/usr/share/fonts/**/*.ttf"):
        hits = sorted(glob.glob(pattern, recursive=True))
        if hits:
            return hits[0]
    return None


def _wrap(text, width=WRAP_WIDTH):
    lines, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines


def title_lines(title):
    """Split `title` into display lines. Honors explicit breaks ("\\n" or real
    newlines); only word-wraps when the title is long and has no explicit breaks."""
    title = title.replace("\\n", "\n").strip()
    if "\n" in title:
        return [ln.strip() for ln in title.split("\n") if ln.strip()]
    if len(title) <= WRAP_WIDTH:
        return [title]
    return _wrap(title)


def simple_title(topic, max_words=2):
    """A short title derived from a topic — the first few significant words, so we
    never burn the whole sentence onto the thumbnail."""
    words = re.findall(r"[A-Za-z0-9+#]+", topic)
    return " ".join(words[:max_words]) if words else "Tutorial"


def _esc_path(p):
    return str(p).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _esc_text(s):
    return (s.replace("\\", "\\\\").replace(":", "\\:")
             .replace("'", "\\'").replace("%", "\\%"))


def generate(video, out_image, title, font_size=DEFAULT_FONT_SIZE,
             at=None, fontfile=None):
    """Write `out_image` from a frame of `video` (same size as the video, i.e.
    1080x1920) with `title` centered in bold white — one centered drawtext per
    line, no border. The font auto-shrinks so the longest line always fits. Frame
    is ~75% through unless `at` is given. Returns True on success."""
    video, out = Path(video), Path(out_image)
    t = at if at is not None else max(0.5, _duration(video) * 0.75)
    fontfile = fontfile or _find_font()
    lines = title_lines(title) or ["Tutorial"]
    n = len(lines)

    width = _frame_width(video)
    longest = max(len(line) for line in lines)
    # shrink so the longest line fits ~82% of the frame width (bold ≈ 0.6 em/char)
    fs = max(40, min(font_size, int(0.82 * width / max(1, longest) / 0.6)))
    line_h = int(fs * 1.35)

    draws = []
    for i, line in enumerate(lines):
        y = f"(h-{n * line_h})/2+{i * line_h}"      # vertically center the block
        d = (f"drawtext=text='{_esc_text(line)}':fontcolor=white:"
             f"fontsize={fs}:x=(w-text_w)/2:y={y}")    # center each line, no border
        if fontfile:
            d += f":fontfile={_esc_path(fontfile)}"
        draws.append(d)

    r = subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(video),
         "-frames:v", "1", "-vf", ",".join(draws),
         "-q:v", "1", str(out)], capture_output=True)   # highest-quality JPEG
    return r.returncode == 0 and out.exists() and out.stat().st_size > 1024
