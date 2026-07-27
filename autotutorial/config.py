"""Shared types and project paths."""
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = PROJECT_ROOT / "audio"

DEFAULT_LANGUAGE = "Java"  # programming language for generated tutorials
DEFAULT_VOICE = "en-US-AndrewNeural"
DEFAULT_RATE = "+2%"       # slightly slower/calmer than before (was +8%)
DEFAULT_PITCH = "-3Hz"     # slightly lower pitch (e.g. "-2Hz" lower, "+2Hz" higher)
DEFAULT_VOLUME = "+0%"     # Edge TTS loudness (e.g. "+0%", "-10%")

# Friendly aliases for the Edge TTS voices we use, so `--voice ardi` works on the
# command line. A full Edge voice id (e.g. "id-ID-ArdiNeural") still passes
# through unchanged, so any other Edge voice remains usable too.
VOICES = {
    "andrew": "en-US-AndrewNeural",   # English (US), male — default
    "brian":  "en-US-BrianNeural",    # English (US), male — warm, natural
    "guy":    "en-US-GuyNeural",      # English (US), male
    "eric":   "en-US-EricNeural",     # English (US), male
    "steffan": "en-US-SteffanNeural", # English (US), male — narration
    "aria":   "en-US-AriaNeural",     # English (US), female
    "jenny":  "en-US-JennyNeural",    # English (US), female
    "ava":    "en-US-AvaNeural",      # English (US), female — very natural
    "emma":   "en-US-EmmaNeural",     # English (US), female
    "ryan":   "en-GB-RyanNeural",     # English (UK), male
    "sonia":  "en-GB-SoniaNeural",    # English (UK), female
    "ardi":   "id-ID-ArdiNeural",     # Indonesian, male
    "gadis":  "id-ID-GadisNeural",    # Indonesian, female
}


def resolve_voice(name):
    """Map a friendly alias (e.g. 'ardi') to its Edge voice id; a full voice id
    is returned unchanged."""
    return VOICES.get(name.lower(), name)


# Narration language follows the chosen voice's locale, so an Indonesian voice
# (id-ID-*) gets Indonesian narration, an English voice gets English, etc.
VOICE_LANGUAGES = {
    "id": "Indonesian",
    "en": "English",
}


def voice_language(name):
    """Human language the narration should be written in for a given voice,
    derived from its locale prefix (e.g. 'ardi'/'id-ID-ArdiNeural' ->
    'Indonesian'). Defaults to English for unknown locales."""
    locale = resolve_voice(name).split("-", 1)[0].lower()
    return VOICE_LANGUAGES.get(locale, "English")


# Right monitor (HDMI-1) on this machine spans x=1920..3840, 1080 tall.
MONITOR_RIGHT_EDGE = 3840


@dataclass
class Step:
    """One lesson beat: narration (`say`) plus an editor action.

    kind:
      say      — narration only
      type     — type `code` (may contain newlines), paced to the clip
      find     — highlight first match of `target` in the editor (text-based)
      replace  — select the text `find` and overwrite it with `replacement`
      run      — save, focus terminal, type the shell command `cmd`, Enter
      open     — switch to / create the file `file` (for multi-class lessons)
      explorer — briefly toggle Kate's Project explorer (Ctrl+Alt+B), explain, close

    `file` names the editor file this step acts in (e.g. "Animal.java"). It is
    sticky: a step with an empty `file` operates on whichever file is currently
    open. Begin work in a new class with an `open` step (or set `file` on the
    first `type`), then leave `file` blank for the following steps in that file.
    """
    kind: str
    say: str = ""
    code: str = ""          # type
    target: str = ""        # find (highlight)
    find: str = ""          # replace: text to locate
    replacement: str = ""   # replace: new text
    cmd: str = ""           # run
    file: str = ""          # which file this step acts in ("" = current file)
