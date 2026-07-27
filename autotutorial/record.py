"""Screen-record a window region + system audio with ffmpeg."""
import subprocess
from pathlib import Path

from . import xdo

# PulseAudio/PipeWire monitor for the default sink on this machine.
DEFAULT_MONITOR = "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor"


def start(wid, out, scale="1080:1920", monitor=DEFAULT_MONITOR, fps=30,
          display=":0.0", crf="0", preset="ultrafast"):
    """Begin recording the window's current geometry. Returns the Popen.

    Defaults to crf 0 (mathematically lossless — top quality) with the ultrafast
    preset so a live capture never drops frames. Any scaling uses the Lanczos
    filter for the sharpest result."""
    Path(out).parent.mkdir(parents=True, exist_ok=True)   # ffmpeg won't create it
    g = xdo.getgeometry(wid)
    args = [
        "ffmpeg", "-y",
        "-f", "x11grab", "-framerate", str(fps),
        "-video_size", f"{g['w']}x{g['h']}",
        "-i", f"{display}+{g['x']},{g['y']}",
    ]
    if monitor:
        args += ["-f", "pulse", "-i", monitor]
    args += ["-c:v", "libx264", "-preset", preset,
             "-pix_fmt", "yuv420p", "-crf", crf]
    if scale:
        args += ["-vf", f"scale={scale}:flags=lanczos"]
    if monitor:
        args += ["-c:a", "aac", "-b:a", "192k"]
    args += [str(out)]
    return subprocess.Popen(args, stdin=subprocess.PIPE)


def stop(proc):
    """Ask ffmpeg to finalize cleanly (send 'q')."""
    try:
        proc.communicate(input=b"q", timeout=15)
    except Exception:
        proc.terminate()
        proc.wait()
