"""Generate a storyboard from a natural-language prompt via the local `claude` CLI.

No API key needed — shells out to the already-authenticated `claude -p`. The model
is asked for JSON (code as escaped strings — no YAML indentation traps); we then
re-serialize it to clean, editable block-scalar YAML for saving/review.
"""
import json
import re
import subprocess
import time
from pathlib import Path
from string import Template

import yaml

from . import storyboard

# $-placeholders (string.Template) so the literal { } / [ ] of JSON and Java code
# in the examples need no escaping.
PROMPT_TEMPLATE = Template("""\
You are scripting a SHORT narrated coding tutorial rendered as a vertical (9:16)
screen-recording: narration is spoken by TTS while code is typed live into a Kate
editor.

TASK: $topic

NARRATION LANGUAGE: write every "say" value in $narration_language. PERSONA: be a
NATIVE $narration_language-speaking programming teacher — from the start, think
and speak naturally and idiomatically in $narration_language, the way a native
speaker would say it out loud, NOT a stiff word-for-word translation from English.
TONE: calm, clear and respectful — like a good teacher explaining to a student. Do
NOT be "sok asik" / "sok akrab" (try-hard chummy or fake-casual): no forced slang,
no over-familiar filler, no hype or exclamation-spam, no "guys"/"teman-teman"
every line. Just explain the material plainly and warmly. Code, identifiers,
keywords and the run command stay exactly as written (never translate code) — only
the spoken narration is in $narration_language.

OUTPUT: a single JSON array of step objects, inside one ```json code fence, and
NOTHING else (no prose). Each step is an object with a "say" (narration) and an
"action" (or it is inferred from the keys). Step shapes:

  {"say": "..."}                                              narration only
  {"action": "open", "say": "...", "file": "Dog.java"}        start/switch a file
  {"action": "type", "say": "...", "code": "line1\\n    line2"}   APPEND code
  {"action": "find", "say": "...", "highlight": "exact substring"}   highlight
  {"action": "replace", "say": "...", "find": "old", "with": "new"}  edit
  {"action": "run", "say": "...", "cmd": "$runcmd"}           compile + run
  {"action": "explorer", "say": "..."}             show file tree (auto open+close)

The editor opens an empty file $filename ($language).

RULES:
- VALID JSON ONLY. "code" is a JSON string: real newlines are written as \\n and
  quotes as \\". Braces { } need NO escaping inside a JSON string. Do not emit
  YAML, comments, or trailing commas.
- Total narration ≈ $words words (must fit ~$seconds s of speech). Be concise.
- TYPE IS APPEND-ONLY: each "code" is ONLY the NEW lines to add — never repeat
  code already typed. The "code" of all "type" steps for one file, concatenated,
  equals that file's complete contents EXACTLY ONCE. Build top-to-bottom, then use
  "find" to highlight and explain the parts (without retyping them).
- FORMATTING: separate consecutive TOP-LEVEL items — statements, blocks, and
  definitions alike (a variable assignment, a for / while / if block, a function
  or method, a final print) — with ONE blank line, so the code breathes. Whenever
  a "type" step begins a NEW top-level item after existing code, BEGIN its "code"
  with a blank line (start it with "\\n\\n"). Do NOT put blank lines between lines
  that belong to the SAME block (e.g. a loop body stays tight under its header).
  Example built across type steps:
      a = 1
      <blank>
      for i in range(1, 5):
        a = a + 1
      <blank>
      print(a)
  The concatenated file must be cleanly formatted and conventionally indented for
  $language.
$language_rules
- IDENTIFIER NAMES: name variables, fields, methods, and any extra (non-entry)
  types with words natural to a $narration_language audience (for Indonesian:
  e.g. nama, umur, jumlah, harga, orang, hasil) so they feel familiar — EXCEPT
  conventional math / loop counters (x, y, z, i, j, n), which stay single letters.
  Printed message text may also be in $narration_language. Language keywords and
  standard library names (e.g. System, out, println, print, len) never change.
- "highlight"/"find" must be EXACT substrings on screen at that point.
- "explorer" briefly OPENS the editor's project file tree, holds it while its
  "say" is spoken, then CLOSES it automatically (the editor returns to full
  width). In a MULTI-FILE lesson, put ONE explorer step right before building EACH
  file — its "say" names that file and where it fits in the structure — then the
  "open"/type steps for that file follow. Keep each "say" short. Skip for
  single-file lessons.
- ALWAYS END WITH A HANDS-ON CHALLENGE + CALL TO ACTION. Do NOT just ask a
  question in narration — the challenge must ACTUALLY CHANGE THE CODE ON SCREEN and
  leave viewers to PREDICT the result. Build it from these two parts:
  (A) CHALLENGE — exactly ONE concrete edit, shown on screen, NOT run:
      * use a "replace" step to make ONE small edit to a real value/line in the code
        (e.g. change a literal 5 to 12, swap < for <=, change a loop's start),
        picking an angle that FITS $topic (output / behavior / compiles-or-not);
      * its "say" asks viewers what the result will be — and do NOT reveal the
        answer, and do NOT add a "run" step after it (no compiling, no output): the
        point is for viewers to figure it out themselves;
      * ask them to post their prediction in the comments.
  (B) The FINAL step is narration-only {"say": "..."}: invite viewers to comment any
      part they did not understand, and to like, save, or share if it helped.
  Write all narration in $narration_language. Keep earlier narration a touch shorter
  so the whole thing, including this ending, still fits ~$seconds s.
- 2-space indentation; small, correct, runnable code.
""")


def build_prompt(topic, language, seconds=60, filename=None, runcmd=None,
                 narration_language="English"):
    """Render the generation prompt for `language` (a `Language`). `filename` and
    `runcmd` default to the language's own conventions; pass them to override.
    The language-specific rules block is supplied by `language.prompt_rules`."""
    filename = filename or language.default_file
    runcmd = runcmd or language.run_cmd(filename)
    classname = Path(filename).stem       # entry-file stem (Java's public class name)
    words = max(40, int(seconds * 2.4))   # ~2.4 spoken words/sec

    return PROMPT_TEMPLATE.safe_substitute(
        topic=topic,
        seconds=seconds,
        language=language.name,
        language_rules=language.prompt_rules(classname).rstrip(),
        filename=filename,
        classname=classname,
        runcmd=runcmd,
        words=words,
        narration_language=narration_language,
    )


# Default reasoning effort for the storyboard-drafting claude call. Higher effort
# yields more careful, schema-correct storyboards (worth it — it runs once).
DEFAULT_EFFORT = "xhigh"


# The CLI prints transient server-side failures to STDOUT as "API Error: 529
# Overloaded" (and friends) and exits 1. Those are worth retrying — one 529 used
# to abort a whole run, sometimes after the storyboard had already been drafted.
# Matched against stdout only: stderr can carry unrelated settings warnings.
CLAUDE_RETRIES = 4
_TRANSIENT = re.compile(r"API Error:\s*(?:429|5\d\d)|overloaded|rate limit", re.I)


def run_claude(prompt, model=None, timeout=300, effort=DEFAULT_EFFORT,
               tries=CLAUDE_RETRIES):
    cmd = ["claude", "-p", prompt, "--output-format", "text"]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    for i in range(tries):
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if out.returncode == 0:
            return out.stdout
        transient = bool(_TRANSIENT.search(out.stdout))
        if not transient or i == tries - 1:
            break
        wait = 10 * (i + 1)                   # 10s, 20s, 30s
        print(f"  claude retry {i + 1}/{tries} "
              f"({out.stdout.strip().splitlines()[0][:60]}) in {wait}s ...",
              flush=True)
        time.sleep(wait)
    # Report BOTH streams and the exit code. stderr often carries only non-fatal
    # settings warnings, which used to mask the real reason sitting in stdout.
    raise RuntimeError(
        f"claude CLI failed (exit {out.returncode})\n"
        f"--- stdout ---\n{out.stdout.strip()}\n"
        f"--- stderr ---\n{out.stderr.strip()}")


def extract_block(text):
    """Pull the payload out of a ```json/```yaml fence, else return the text."""
    m = re.search(r"```(?:json|ya?ml)?\s*\n(.*?)```", text, re.DOTALL)
    return (m.group(1) if m else text).strip()


def parse_storyboard(body):
    """Parse the model payload into a list of step dicts. Prefers JSON (what we
    ask for); falls back to YAML so hand-written/older storyboards still load."""
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return yaml.safe_load(body)


def generate_storyboard(topic, language, seconds=60, filename=None, runcmd=None,
                        model=None, narration_language="English",
                        effort=DEFAULT_EFFORT):
    """Draft a storyboard for `language` (a `Language`) and return (yaml_text,
    steps). `yaml_text` is clean block-scalar YAML suitable for saving and
    re-loading; `filename`/`runcmd` default to the language's conventions. Raises
    (saving the raw output) if the model's reply won't parse."""
    prompt = build_prompt(topic, language, seconds=seconds, filename=filename,
                          runcmd=runcmd, narration_language=narration_language)
    raw = run_claude(prompt, model=model, effort=effort)
    body = extract_block(raw)
    try:
        data = parse_storyboard(body)
        steps = storyboard.to_steps(data)          # validates schema
    except Exception as e:
        # Save the model's output so it can be inspected / hand-fixed rather than
        # lost behind a stack trace.
        from .config import PROJECT_ROOT
        dump = PROJECT_ROOT / "storyboard.invalid.txt"
        dump.write_text(body + "\n")
        raise RuntimeError(
            f"generated storyboard is not valid: {e}\n"
            f"raw output saved to {dump}") from e
    return storyboard.to_yaml(data), steps
