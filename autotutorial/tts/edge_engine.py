"""Edge TTS narration engine: synth -> silence-trim -> decode to WAV, cached.

Playback uses the pre-decoded WAV via `paplay` (low, consistent startup latency),
so the voice starts deterministically — no per-clip mp3-decode or SDL init.
"""
import asyncio
import hashlib
import os
import subprocess
import time
from pathlib import Path

import edge_tts

from .engine import TtsEngine

# edge-tts occasionally returns "NoAudioReceived" on a transient Microsoft-side
# hiccup; retry a few times before giving up so one flaky call doesn't kill a run.
SYNTH_RETRIES = 4


class EdgeTtsEngine(TtsEngine):
    """Microsoft Edge TTS. The voice + rate are fixed per instance and folded
    into the cache key, so changing either yields a distinct cached clip."""

    def __init__(self, voice, rate, pitch="+0Hz", volume="+0%"):
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self.volume = volume

    def _key(self, text):
        return hashlib.md5(
            f"{self.voice}|{self.rate}|{self.pitch}|{self.volume}|{text}"
            .encode()).hexdigest()[:12]

    def clip_path(self, audio_dir, text):
        """The playable, pre-decoded WAV path (what the runner plays)."""
        return Path(audio_dir) / f"{self._key(text)}.wav"

    def _mp3_path(self, audio_dir, text):
        return Path(audio_dir) / f"{self._key(text)}.mp3"

    async def _synth(self, text, out):
        await edge_tts.Communicate(text, self.voice, rate=self.rate,
                                   pitch=self.pitch, volume=self.volume).save(str(out))

    def _synth_with_retry(self, text, out, tries=SYNTH_RETRIES):
        """Synthesize `text` to `out`, retrying transient edge-tts failures."""
        last = None
        for i in range(tries):
            try:
                asyncio.run(self._synth(text, out))
                if out.exists() and out.stat().st_size > 0:
                    return
                last = "no audio received"
            except Exception as e:                # NoAudioReceived, network, etc.
                last = e
            if out.exists():
                out.unlink()                      # drop any partial file
            print(f"  tts retry {i + 1}/{tries} ({last}) ...", flush=True)
            time.sleep(1.0 + i)                   # simple linear backoff
        raise RuntimeError(
            f"edge-tts produced no audio after {tries} attempts for {text!r}: {last}")

    def _write_silence(self, wav, seconds=0.4):
        """A short silent WAV — used when a step has no narration, so playback and
        duration still work uniformly."""
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi",
                        "-i", "anullsrc=r=48000:cl=stereo", "-t", str(seconds),
                        str(wav)], capture_output=True)

    @staticmethod
    def _trim_silence(path):
        """Strip leading/trailing silence so duration == actual speech length."""
        tmp = str(path) + ".trim.mp3"
        filt = (
            "silenceremove=start_periods=1:start_silence=0.03:"
            "start_threshold=-45dB:detection=peak,"
            "areverse,"
            "silenceremove=start_periods=1:start_silence=0.03:"
            "start_threshold=-45dB:detection=peak,areverse"
        )
        r = subprocess.run(["ffmpeg", "-y", "-i", str(path), "-af", filt, tmp],
                           capture_output=True)
        if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
            os.replace(tmp, path)
        elif os.path.exists(tmp):
            os.remove(tmp)

    def ensure_clip(self, audio_dir, text):
        """Generate -> trim -> decode to WAV if missing; return the WAV path."""
        Path(audio_dir).mkdir(parents=True, exist_ok=True)
        wav = self.clip_path(audio_dir, text)
        if wav.exists() and wav.stat().st_size > 0:
            return wav
        if not text.strip():                      # no narration -> short silence
            self._write_silence(wav)
            return wav
        mp3 = self._mp3_path(audio_dir, text)
        self._synth_with_retry(text, mp3)
        self._trim_silence(mp3)
        subprocess.run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "48000", "-ac", "2",
                        str(wav)], capture_output=True)
        if mp3.exists():
            mp3.unlink()
        return wav

    def duration(self, path):
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True,
        ).stdout.strip()
        try:
            return float(out)
        except ValueError:
            return 0.0
