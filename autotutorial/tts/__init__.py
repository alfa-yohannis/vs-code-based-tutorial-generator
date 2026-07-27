"""Narration synthesis (Strategy pattern).

`TtsEngine` is the interface; `EdgeTtsEngine` is the only concrete engine today.
The module-level `ensure_clip` / `clip_path` / `duration` helpers are thin
backward-compatible wrappers (voice + rate passed per call) for callers that
predate the engine objects.
"""
from .edge_engine import EdgeTtsEngine
from .engine import TtsEngine

__all__ = ["TtsEngine", "EdgeTtsEngine",
           "ensure_clip", "clip_path", "duration"]


def _engine(voice, rate):
    return EdgeTtsEngine(voice, rate)


def ensure_clip(audio_dir, text, voice, rate):
    return _engine(voice, rate).ensure_clip(audio_dir, text)


def clip_path(audio_dir, text, voice, rate):
    return _engine(voice, rate).clip_path(audio_dir, text)


def duration(path):
    # ffprobe-based; independent of voice/rate.
    return EdgeTtsEngine("", "").duration(path)
