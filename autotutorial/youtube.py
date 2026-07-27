"""Generate a YouTube metadata .txt via the local `claude` CLI.

Layout (three parts separated by a single blank line):

    <title>

    <description that explains the CONCEPT, ending with #hashtags>

    <comma-separated keywords>
"""
import re
from string import Template

from .generate import DEFAULT_EFFORT, run_claude

PROMPT = Template("""\
You are writing YouTube metadata for a SHORT (~1 minute) coding tutorial.

TOPIC: $topic

Write EVERYTHING — the title, the description, the #hashtags, and the keywords —
in $language. (Code identifiers and language names stay as-is; only the prose is
in $language.)

Output PLAIN TEXT in EXACTLY three parts, each separated by a single blank line,
and NOTHING else — no labels, no markdown, no code fences:

PART 1 — exactly one line: a concise, engaging video title (<= 70 characters).

PART 2 — the description: a few short lines that EXPLAIN THE CONCEPT ITSELF so a
reader learns from it (explain the concept, NOT the video or its steps). Put NO
blank lines inside this part. Make its final line 4-8 relevant #hashtags.

PART 3 — exactly one line: 8-15 comma-separated keywords (plain words, no '#').
""")


def _clean(text):
    """Strip any stray code fence and surrounding whitespace; ensure trailing NL."""
    t = text.strip()
    t = re.sub(r"^```[a-zA-Z]*\s*\n?", "", t)
    t = re.sub(r"\n?```\s*$", "", t)
    return t.strip() + "\n"


def generate(topic, language="English", model=None, effort=DEFAULT_EFFORT):
    """Return the YouTube metadata text for `topic`, written in `language`."""
    raw = run_claude(PROMPT.safe_substitute(topic=topic, language=language),
                     model=model, effort=effort)
    return _clean(raw)
