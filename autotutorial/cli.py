"""Command-line interface: generate / gen / run / window / record."""
import argparse
import importlib
import sys
import time
from pathlib import Path

from . import generate as gen_mod
from . import record as rec
from . import storyboard, subtitles, thumbnail, window, xdo
from .config import (AUDIO_DIR, DEFAULT_LANGUAGE, DEFAULT_PITCH, DEFAULT_RATE,
                     DEFAULT_VOICE, DEFAULT_VOLUME, resolve_voice, voice_language)
from .editor import KateBackend
from .languages import get_language
from .pipeline import LessonRunner, generate_clips
from .tts import EdgeTtsEngine

DEFAULT_LESSON = "autotutorial.lessons.hello_world"
WINDOW_HINT = "Main.java"


def _language(args):
    """Resolve --language to a Language, exiting cleanly on an unknown name."""
    try:
        return get_language(args.language)
    except ValueError as e:
        sys.exit(str(e))


def _load_steps(args):
    """Load steps from a --storyboard YAML path, else a --lesson module."""
    sb = getattr(args, "storyboard", None)
    if sb:
        return storyboard.load_yaml(sb)
    return importlib.import_module(args.lesson).STEPS


def _resolve_wid(wid):
    if wid:
        return wid
    for hint in (WINDOW_HINT, "HelloWorld.java", "workspace", ".java"):
        found = xdo.search_window(hint)
        if found:
            print(f"auto-detected window {found}")
            return found
    sys.exit("No Kate window found; launch the minimal editor first, then pass "
             "--wid <id> (xdotool search --class kate).")


def _engine(args):
    return EdgeTtsEngine(args.voice, args.rate,
                         getattr(args, "pitch", DEFAULT_PITCH),
                         getattr(args, "volume", DEFAULT_VOLUME))


def _backend(wid):
    """Bind a KateBackend to an existing Kate window (id + live geometry)."""
    return KateBackend(wid, xdo.getgeometry(wid))


def main(argv=None):
    p = argparse.ArgumentParser(prog="autotutorial",
                                description="Automated narrated Kate (Java) tutorials.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_source(sp):
        sp.add_argument("--storyboard", help="path to a storyboard .yaml")
        sp.add_argument("--lesson", default=DEFAULT_LESSON, help="lesson module path")
        sp.add_argument("--language", default=DEFAULT_LANGUAGE,
                        help="programming language for lint rules (java, python)")
        sp.add_argument("--voice", default=DEFAULT_VOICE,
                        help="Edge voice id or alias (andrew, ardi, gadis)")
        sp.add_argument("--rate", default=DEFAULT_RATE)
        sp.add_argument("--pitch", default=DEFAULT_PITCH, help="Edge voice pitch, e.g. -2Hz")
        sp.add_argument("--volume", default=DEFAULT_VOLUME, help="Edge voice volume, e.g. +0%%")
        sp.add_argument("--audio-dir", default=str(AUDIO_DIR))

    sp = sub.add_parser("generate", help="prompt -> storyboard.yaml via the claude CLI")
    sp.add_argument("topic", help="what the tutorial should teach")
    sp.add_argument("--seconds", type=int, default=60)
    sp.add_argument("--language", default=DEFAULT_LANGUAGE,
                    help="programming language (java, python); sets the default "
                         "--file and --runcmd and the prompt's language rules")
    # --file/--runcmd default to the language's own conventions when omitted.
    sp.add_argument("--file", default=None,
                    help="editor filename (default: the language's, e.g. Main.java)")
    sp.add_argument("--runcmd", default=None,
                    help="compile/run command (default: the language's)")
    sp.add_argument("--model", default=None, help="override claude model")
    sp.add_argument("--out", default="storyboard.yaml")
    sp.add_argument("--voice", default=DEFAULT_VOICE,
                    help="voice the narration is written for (sets its language: "
                         "ardi/gadis -> Indonesian, andrew -> English)")
    sp.add_argument("--effort", default=gen_mod.DEFAULT_EFFORT,
                    help="claude reasoning effort: low/medium/high/xhigh/max")

    sp = sub.add_parser("gen", help="generate/cache narration audio only")
    add_source(sp)

    sp = sub.add_parser("run", help="run a lesson in a Kate window")
    add_source(sp)
    sp.add_argument("--wid", help="window id (auto-detected if omitted)")
    sp.add_argument("--no-clear", action="store_true", help="don't clear the editor first")

    sp = sub.add_parser("window", help="size the window to 9:16 on the right edge")
    sp.add_argument("--wid")
    sp.add_argument("--w", type=int, default=576)
    sp.add_argument("--h", type=int, default=1024)

    sp = sub.add_parser("record", help="record the lesson to an MP4")
    add_source(sp)
    sp.add_argument("--wid")
    sp.add_argument("--out", default="tutorial.mp4")
    sp.add_argument("--no-monitor", action="store_true", help="video only, no audio")
    sp.add_argument("--no-clear", action="store_true")
    sp.add_argument("--title", default=None, help="thumbnail title")

    args = p.parse_args(argv)
    if hasattr(args, "voice"):
        args.voice = resolve_voice(args.voice)   # 'ardi' -> 'id-ID-ArdiNeural'

    if args.cmd == "generate":
        language = _language(args)
        print(f"Generating {language.name} storyboard for: {args.topic!r} "
              f"(~{args.seconds}s) ...")
        yaml_text, steps = gen_mod.generate_storyboard(
            args.topic, language, seconds=args.seconds,
            filename=args.file, runcmd=args.runcmd, model=args.model,
            narration_language=voice_language(args.voice), effort=args.effort)
        Path(args.out).write_text(yaml_text + "\n")
        print(f"  {len(steps)} steps -> {args.out}")
        print("Review/edit it, then: autotutorial run --storyboard "
              f"{args.out} --wid <id>")

    elif args.cmd == "gen":
        steps = _load_steps(args)
        print(f"Generating {len(steps)} clips into {args.audio_dir} ...")
        generate_clips(_engine(args), args.audio_dir, steps)
        print("done")

    elif args.cmd == "run":
        steps = _load_steps(args)
        if storyboard.lint_report(steps, language=args.language):
            sys.exit("storyboard has errors (see above); fix the .yaml and rerun.")
        backend = _backend(_resolve_wid(args.wid))
        LessonRunner(backend, _engine(args), args.audio_dir).run(
            steps, clear=not args.no_clear)

    elif args.cmd == "window":
        window.setup_portrait(_resolve_wid(args.wid), w=args.w, h=args.h)

    elif args.cmd == "record":
        steps = _load_steps(args)
        if storyboard.lint_report(steps, language=args.language):
            sys.exit("storyboard has errors (see above); fix the .yaml and rerun.")
        wid = _resolve_wid(args.wid)
        runner = LessonRunner(_backend(wid), _engine(args), args.audio_dir)
        runner.setup(steps, clear=not args.no_clear)   # prep OFF-CAMERA first
        monitor = None if args.no_monitor else rec.DEFAULT_MONITOR
        out = Path(args.out)
        print(f"Recording -> {out}")
        rec_t0 = time.monotonic()                  # video t=0 (subtitle timing)
        proc = rec.start(wid, out, monitor=monitor)
        time.sleep(1.0)
        try:
            runner.run_steps(steps)
        finally:
            time.sleep(0.8)
            rec.stop(proc)
        if not (out.exists() and out.stat().st_size > 1024):
            sys.exit(f"recording failed: {out} missing/empty (check ffmpeg output)")
        srt = out.with_suffix(".srt")
        subtitles.write_srt(srt, runner.cues, zero=rec_t0)
        print(f"saved {out} and {srt} (sidecar subtitles, not burned in)")
        title = args.title or out.stem.replace("_", " ").title()
        thumb = out.with_suffix(".jpg")
        if thumbnail.generate(out, thumb, title):
            print(f"thumbnail -> {thumb}")


if __name__ == "__main__":
    main()
