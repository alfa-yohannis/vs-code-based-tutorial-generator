"""TTS engine Strategy: the narration interface the pipeline depends on.

A concrete engine turns a line of narration into a cached, playable WAV. The
pipeline (and the recorder) depend only on this abstraction, so the voice or the
whole synthesis backend can be swapped — or an offline engine added later —
without touching the lesson runner.
"""
from abc import ABC, abstractmethod


class TtsEngine(ABC):
    """Synthesizes + caches narration clips for a fixed voice/rate."""

    @abstractmethod
    def clip_path(self, audio_dir, text):
        """Deterministic path of the playable WAV for `text` (may not exist yet)."""

    @abstractmethod
    def ensure_clip(self, audio_dir, text):
        """Synthesize + cache the clip if missing; return its WAV path."""

    @abstractmethod
    def duration(self, path):
        """Length of an audio file in seconds (0.0 if unknown)."""
