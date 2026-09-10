#!/usr/bin/env python3
"""One command: prompt -> minimalist editor -> narrated 9:16 video.

    ./tutorial_generator.py "Create a 1 minute tutorial of Java variables"
    ./tutorial_generator.py "List comprehension" --language python --voice ardi

Steps: draft a storyboard with the local `claude` CLI, launch the editor
(VS Code on your real profile, or an isolated minimal Kate), then narrate +
type + highlight + run while screen-recording to an MP4. The --language flag
(java / python) selects the entry file, run command, and prompt rules.
"""
import argparse
import os
import sys
import time
from pathlib import Path

# Re-exec inside the project-local .venv (the Install step's) so this stays a
# runnable `./tutorial_generator.py` without activating it first — the imports
# below need edge-tts / pyyaml, which a system python won't have. sys.prefix is
# the venv dir when we are already inside it, so this never loops; with no venv
# created we fall through and run on whatever python was used.
_VENV = Path(__file__).resolve().parent / ".venv"
if _VENV.is_dir() and Path(sys.prefix).resolve() != _VENV:
    _PY = _VENV / "bin" / "python"
    if _PY.exists():
        os.execv(str(_PY), [str(_PY), str(Path(__file__).resolve()), *sys.argv[1:]])

from autotutorial import generate as gen_mod
from autotutorial import record, storyboard, subtitles, thumbnail, youtube
from autotutorial.config import (AUDIO_DIR, DEFAULT_LANGUAGE, DEFAULT_PITCH,
                                 DEFAULT_RATE, DEFAULT_VOICE, DEFAULT_VOLUME,
                                 PROJECT_ROOT, resolve_voice, voice_language)
from autotutorial.editor import KateBackend, VSCodeBackend
from autotutorial.languages import get_language
from autotutorial.pipeline import LessonRunner
from autotutorial.tts import EdgeTtsEngine

BACKENDS = {"kate": KateBackend, "vscode": VSCodeBackend}

DEFAULT_WORKSPACE = PROJECT_ROOT / "workspace"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("topic", help="what the tutorial should teach")
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--language", default=DEFAULT_LANGUAGE,
                    help="programming language: java (default) or python; sets the "
                         "default --file, the run command, and the prompt's rules")
    # --file defaults to the language's entry file (Main.java / main.py) when omitted.
    ap.add_argument("--file", default=None,
                    help="editor filename / entry file (default: the language's)")
    ap.add_argument("--workspace", default=str(DEFAULT_WORKSPACE),
                    help="working dir the editor types into / where storyboard.yaml "
                         "is written (default: <project>/workspace)")
    ap.add_argument("--editor", choices=list(BACKENDS), default="vscode",
                    help="editor to drive: vscode (new 9:16 window on your real "
                         "profile, default) or kate (isolated minimal)")
    ap.add_argument("--out", default=str(PROJECT_ROOT / "tutorial.mp4"))
    ap.add_argument("--storyboard", help="reuse an existing storyboard .yaml (skip generation)")
    ap.add_argument("--no-record", action="store_true", help="run live, don't record")
    ap.add_argument("--model", default=None)
    ap.add_argument("--voice", default=DEFAULT_VOICE,
                    help="Edge voice id or alias (andrew, ardi, gadis)")
    ap.add_argument("--rate", default=DEFAULT_RATE,
                    help="Edge speech rate, e.g. +0%% (calmer) / +8%% (default)")
    ap.add_argument("--pitch", default=DEFAULT_PITCH,
                    help="Edge voice pitch, e.g. -2Hz (lower) / +2Hz (higher)")
    ap.add_argument("--volume", default=DEFAULT_VOLUME, help="Edge voice volume, e.g. +0%%")
    ap.add_argument("--effort", default=gen_mod.DEFAULT_EFFORT,
                    help="claude reasoning effort: low/medium/high/xhigh/max")
    ap.add_argument("--title", default=None,
                    help=r"thumbnail title — keep it short; use \n for a line "
                         r"break, e.g. 'Java\nMethod' (defaults to a short title)")
    args = ap.parse_args()
    args.voice = resolve_voice(args.voice)   # 'ardi' -> 'id-ID-ArdiNeural'
    try:
        language = get_language(args.language)   # java/python Strategy
    except ValueError as e:
        raise SystemExit(str(e))
    # --file defaults to the language's entry file (Main.java, main.py, ...).
    args.file = args.file or language.default_file
    PROJ = Path(args.workspace)              # lesson working dir (--workspace)

    PROJ.mkdir(parents=True, exist_ok=True)     # the lesson's working dir
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)   # video output dir
    # how to compile+run the lesson (Java compiles the whole dir; Python runs the file)
    runcmd = language.run_cmd(args.file)
    # narration + metadata language follow the chosen voice (ardi/gadis -> Indonesian)
    narration_language = voice_language(args.voice)

    # 1) storyboard
    if args.storyboard:
        print(f"[1/4] loading storyboard {args.storyboard}")
        steps = storyboard.load_yaml(args.storyboard)
    else:
        print(f"[1/4] drafting storyboard via claude CLI ({narration_language} "
              f"narration): {args.topic!r}")
        yaml_text, steps = gen_mod.generate_storyboard(
            args.topic, language, seconds=args.seconds, filename=args.file,
            runcmd=runcmd, model=args.model,
            narration_language=narration_language, effort=args.effort)
        out_sb = PROJ / "storyboard.yaml"
        out_sb.write_text(yaml_text + "\n")
        print(f"      {len(steps)} steps -> {out_sb}")

    # validate before doing anything expensive (launch/record)
    if storyboard.lint_report(steps, args.file, language=language.name):
        raise SystemExit("storyboard has errors (see above); edit the .yaml and "
                         "rerun with --storyboard, or regenerate.")

    engine = EdgeTtsEngine(args.voice, args.rate, args.pitch, args.volume)

    # YouTube metadata (title / description+hashtags / keywords), in the same
    # language as the narration
    yt = Path(args.out).with_suffix(".txt")
    print(f"      writing YouTube metadata ({narration_language})...")
    yt.write_text(youtube.generate(args.topic, language=narration_language,
                                   model=args.model, effort=args.effort))
    print(f"      youtube -> {yt}")

    # pre-generate narration up front so it never runs inside the recording
    print("      pre-generating narration...")
    for s in steps:
        engine.ensure_clip(AUDIO_DIR, s.say)

    # 2) launch the editor ON THE FIRST FILE the lesson uses, so its file-open
    # UI never appears (the in-lesson `open` step becomes a no-op).
    # Only a file at the workspace ROOT may be the launch target: launching on a
    # nested path (e.g. "utils/string_utils.py") would make VS Code's workspace
    # root that subfolder instead of the lesson directory.
    first = steps[0].file if steps else ""
    launch_name = first if (first and "/" not in first) else args.file
    Backend = BACKENDS[args.editor]
    print(f"[2/4] launching {args.editor} on {launch_name} (9:16)...")
    backend = Backend.launch(PROJ / launch_name)
    runner = LessonRunner(backend, engine, AUDIO_DIR)

    # 3) (record +) render
    if args.no_record:
        print("[3/4] rendering live (no recording) — hands off the keyboard...")
        runner.run(steps)
        print("[4/4] done")
    else:
        out = Path(args.out)
        runner.setup(steps)                     # clear/save/open OFF-CAMERA first
        print(f"[3/4] recording -> {out} — hands off the keyboard...")
        rec_t0 = time.monotonic()               # video t=0 (for subtitle timing)
        proc = record.start(backend.wid, out)
        time.sleep(0.3)
        try:
            runner.run_steps(steps)
        finally:
            time.sleep(0.8)
            record.stop(proc)
        if not (out.exists() and out.stat().st_size > 1024):
            print(f"[4/4] WARNING: {out} is missing or empty — check the ffmpeg "
                  "messages above (X11 display, capture region, or audio device).")
            return
        srt = out.with_suffix(".srt")
        n = subtitles.write_srt(srt, runner.cues, zero=rec_t0)
        print(f"      wrote {n} subtitles -> {srt} (sidecar, not burned in)")
        print(f"[4/4] saved {out} ({out.stat().st_size // 1024} KB)")
        thumb = out.with_suffix(".jpg")
        title = args.title or thumbnail.simple_title(args.topic)
        if thumbnail.generate(out, thumb, title):
            print(f"      thumbnail -> {thumb}")

    backend.teardown()   # close the lesson window so it doesn't linger into the next run


if __name__ == "__main__":
    main()
