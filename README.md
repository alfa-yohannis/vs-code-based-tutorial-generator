# auto_tutorial

Generate narrated, animated coding tutorials — in **VS Code** or **Kate**,
for **Java** or **Python** — from a **single prompt**.

```
"Generate a 1-minute tutorial about variables in Java"
        │
        ▼  claude CLI drafts a storyboard
   storyboard.yaml   ← you review / tweak
        │
        ▼  edge-tts narrates · xdotool types & highlights live in the editor
   narrated 9:16 screen recording (.mp4)
```

The engine animates **real typing** into a portrait editor window via `xdotool`,
while **Edge TTS** narrates each step — paced so the code and narration finish
together. It highlights parts of the code to explain them, runs the program in the
editor's terminal, and edits + re-runs to show output changing.

Two editor backends (`--editor`):

- **VS Code (default).** Opens a **new window in your running instance** — your
  real profile, theme, extensions and sign-in — then resizes only that window to
  9:16. See the VS Code note under [Notes / gotchas](#notes--gotchas) for how exact
  typing is made reliable.
- **Kate.** Launches an **isolated instance** (its own `XDG_CONFIG_HOME` +
  `XDG_DATA_HOME`) that **copies your real Kate config** — theme, font, hidden
  chrome — so videos look like your editor without touching your everyday Kate.

Two languages (`--language`): **Java** (default) and **Python**. The language owns
the entry file, the run command, the generation-prompt rules, and the storyboard
lint — see [Languages](#languages).

Python package, project-local `.venv`. Generation uses the **local `claude` CLI**
(already authenticated — no API key). TTS/animation use `edge-tts`, `xdotool`,
`ffmpeg`, and `paplay`.

## Layout

```
auto_tutorial/
├── auto                       # wrapper: ./auto <cmd> (runs in the venv)
├── tutorial_generator.py      # one-shot: prompt -> minimal Kate -> recorded MP4
├── .venv/                     # project venv (edge-tts, pyyaml)
├── autotutorial/              # the package
│   ├── cli.py                 # generate / gen / run / window / record
│   ├── config.py              # Step dataclass, paths, voice aliases, defaults
│   ├── languages.py           # Strategy: Language (Java / Python) — scaffold + prompt + lint
│   ├── generate.py            # prompt -> storyboard.yaml via `claude -p`
│   ├── storyboard.py          # YAML storyboard loader + language-aware lint
│   ├── actions.py             # Command pattern: Step -> Action
│   ├── pipeline.py            # LessonRunner facade (engine + backend + actions)
│   ├── tts/                   # Strategy: TtsEngine (ABC) + EdgeTtsEngine
│   ├── editor/                # Strategy: EditorBackend (ABC) + Kate/VSCode backends
│   │   ├── kate_backend.py · vscode_backend.py
│   │   └── _xdotype.py        # shared paced-typing / diff / find-select helpers
│   ├── kate.py · vscode.py    # launch/seed each editor window
│   ├── xdo.py                 # xdotool wrappers (+ EWMH un-maximize)
│   ├── window.py · record.py  # 9:16 layout + ffmpeg recording
│   └── lessons/hello_world.py # a hand-written example lesson (Python form)
├── workspace/                 # default working dir (typed files + storyboard.yaml)
└── tests/                     # unittest suite (no X11/audio needed)
```

## Architecture (OOP design patterns)

The pipeline is intentionally decoupled so each concern can vary independently:

- **Strategy — `TtsEngine`** (`tts/engine.py`): narration backend. `EdgeTtsEngine`
  is the only concrete engine today; the voice/rate are fixed per instance. Swap
  the voice — or add an offline engine — without touching the runner.
- **Strategy — `EditorBackend`** (`editor/backend.py`): how an editor is driven.
  `KateBackend` (isolated minimal Kate) and `VSCodeBackend` (a portrait VS Code
  window on your real profile) are the concrete backends; `--editor` picks one.
  The abstraction keeps orchestration editor-agnostic, and the two share their
  paced-typing / diff logic via `editor/_xdotype.py`.
- **Strategy — `Language`** (`languages.py`): everything that differs per
  programming language, behind one interface — the entry file + run command
  (`default_file` / `run_cmd`), the language-specific block spliced into the
  generation prompt (`prompt_rules`), and the structural storyboard checks
  (`lint`). `JavaLanguage` and `PythonLanguage` are the concretes; `get_language`
  resolves `--language`. Adding a language is a subclass, not `if lang == …`
  branches scattered across the generator, linter and CLI.
- **Command — `Action`** (`actions.py`): one class per step kind
  (`Say/Open/Type/Find/Replace/Run/Explorer`). `build_action(step)` maps a `Step` to its
  command; `prepare()` runs silently before the clip (and switches files for
  multi-class lessons via `EditorBackend.goto_file`), `perform()` runs the visible
  work while it plays. No `if kind == …` chains.
- **Facade — `LessonRunner`** (`pipeline.py`): wires an engine + a backend + the
  action commands and runs the synced loop.

```
LessonRunner ──uses──> TtsEngine (EdgeTtsEngine)
     │
     ├──uses──> EditorBackend (VSCodeBackend · KateBackend)
     └──drives─> Action (SayAction · TypeAction · FindAction · ReplaceAction · RunAction · ExplorerAction)

generate / lint ──uses──> Language (JavaLanguage · PythonLanguage)
```

## Install

```bash
git clone https://github.com/alfa-yohannis/vs-code-based-tutorial-generator.git
cd vs-code-based-tutorial-generator
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# system tools: code (VS Code) and/or kate, xdotool, ffmpeg, ffprobe, paplay, xrandr
# for Java lessons: a JDK (javac/java);  for Python lessons: python3
```

## Quick start — one command (prompt → recorded MP4)

`tutorial_generator.py` does everything: draft a storyboard, launch the editor,
render and record.

```bash
./tutorial_generator.py "Create a 1 minute tutorial of Java variables"
```

### `tutorial_generator.py` parameters

| Parameter      | Default                 | Meaning |
|----------------|-------------------------|---------|
| `topic` (pos.) | —                       | What the tutorial should teach |
| `--seconds`    | `60`                    | Target length, passed to the storyboard prompt |
| `--language`   | `Java`                  | `java` or `python` — sets the default `--file`, the run command, and the prompt/lint rules |
| `--file`       | language's default      | Entry file typed into the workspace (`Main.java` / `main.py`) |
| `--editor`     | `vscode`                | Editor to drive: `vscode` (new 9:16 window on your real profile) or `kate` (isolated minimal) |
| `--workspace`  | `<project>/workspace`   | Working dir the editor types into / where `storyboard.yaml` is written (created if missing) |
| `--out`        | `tutorial.mp4`          | Output video path |
| `--voice`      | `andrew`                | Edge voice id or alias; its locale sets the narration language ([Voices](#voices)) |
| `--rate`       | `+2%`                   | Edge speech rate |
| `--pitch`      | `-3Hz`                  | Edge voice pitch |
| `--volume`     | `+0%`                   | Edge voice volume |
| `--storyboard` | —                       | Reuse an existing `.yaml` (skips claude generation) |
| `--no-record`  | off                     | Render live on screen, don't write an MP4 |
| `--model`      | claude default          | Override the claude model used for generation |
| `--effort`     | `xhigh`                 | claude reasoning effort for drafting (low/medium/high/xhigh/max) |
| `--title`      | derived from topic      | Thumbnail title; use `\n` for a line break, e.g. `'For\nLoop'` |

**Instances:**

```bash
# Python tutorial (entry file main.py, runs python3 main.py) — Indonesian Ardi voice
./tutorial_generator.py "Perulangan for di Python" --language python \
    --voice ardi --out videos/python_for_id.mp4

# Full Java run: prompt -> storyboard -> launch editor -> record to a custom file
./tutorial_generator.py "Java for-loops in one minute" --seconds 60 \
    --file Loops.java --out videos/loops.mp4

# Use a separate working dir (storyboard + typed files live there, not workspace/)
./tutorial_generator.py "Java variables" --workspace ~/loops_ws

# Drive Kate instead of the default VS Code
./tutorial_generator.py "Java variables" --editor kate

# Reuse a storyboard you already drafted/edited (no claude call)
./tutorial_generator.py "ignored when --storyboard given" \
    --storyboard workspace/storyboard.yaml

# Preview live without recording (watch it type; hands off the keyboard)
./tutorial_generator.py "Java variables" --no-record
```

## The `./auto` CLI (step-by-step control)

`./auto <cmd>` runs the package CLI inside the venv. Five subcommands:
`generate`, `gen`, `run`, `window`, `record`.

### Shared source flags (`gen` / `run` / `record`)

| Flag           | Default                          | Meaning |
|----------------|----------------------------------|---------|
| `--storyboard` | —                                | Path to a storyboard `.yaml` |
| `--lesson`     | `autotutorial.lessons.hello_world` | Python lesson module (used if no `--storyboard`) |
| `--language`   | `Java`                           | `java` / `python` — selects the lint rules for `run`/`record` |
| `--voice`      | `en-US-AndrewNeural`             | Edge voice id **or alias** (`andrew`, `ardi`, `gadis`, …) |
| `--rate`       | `+2%`                            | Edge speech rate |
| `--pitch`      | `-3Hz`                           | Edge voice pitch |
| `--volume`     | `+0%`                            | Edge voice volume |
| `--audio-dir`  | `<project>/audio`                | Where narration WAVs are cached |

### `generate` — prompt → storyboard.yaml

| Flag         | Default                          | Meaning |
|--------------|----------------------------------|---------|
| `topic` (pos.) | —                              | What to teach |
| `--seconds`  | `60`                             | Target length |
| `--language` | `Java`                           | `java` / `python` — sets the default `--file`/`--runcmd` and the prompt rules |
| `--file`     | language's default               | Entry file referenced in steps (`Main.java` / `main.py`) |
| `--runcmd`   | language's default               | `run`-step command (`javac *.java && java Main` / `python3 main.py`) |
| `--model`    | claude default                   | Override the claude model |
| `--effort`   | `xhigh`                          | claude reasoning effort (low/medium/high/xhigh/max) |
| `--out`      | `storyboard.yaml`                | Output YAML path |

### `run` — render a lesson in a Kate window

| Flag         | Default | Meaning |
|--------------|---------|---------|
| `--wid`      | auto    | Kate window id (auto-detected by `.java` title if omitted) |
| `--no-clear` | off     | Don't clear the editor before starting |

### `window` — size a window to 9:16

| Flag   | Default | Meaning |
|--------|---------|---------|
| `--wid`| auto    | Window id |
| `--w`  | `576`   | Width |
| `--h`  | `1024`  | Height |

### `record` — render **and** capture to MP4

| Flag           | Default        | Meaning |
|----------------|----------------|---------|
| `--wid`        | auto           | Kate window id |
| `--out`        | `tutorial.mp4` | Output video |
| `--no-monitor` | off            | Video only, no system-audio capture |
| `--no-clear`   | off            | Don't clear the editor first |

### Instances

```bash
cd vs-code-based-tutorial-generator

# 1) Prompt -> storyboard (drafted by the local claude CLI)
./auto generate "Variables in Java: how to express them and what happens \
under the hood" --seconds 60 --file Main.java --out workspace/storyboard.yaml

# 2) (optional) edit workspace/storyboard.yaml

# 3) Launch the minimal Kate, then find its window id
#    (tutorial_generator launches it for you; for the CLI, launch + detect)
xdotool search --class kate

# 4) Run it — English (default Andrew voice)
./auto run --storyboard workspace/storyboard.yaml --wid <id>

# 4b) Run it in Indonesian with the Ardi voice (alias resolves to id-ID-ArdiNeural)
./auto run --storyboard workspace/storyboard.yaml --wid <id> --voice ardi

# 4c) Indonesian female voice, a touch slower
./auto run --storyboard workspace/storyboard.yaml --wid <id> \
    --voice gadis --rate "+0%"

# Pre-cache narration only (no editor needed) — handy before recording
./auto gen --storyboard workspace/storyboard.yaml --voice ardi

# Run the built-in hand-written lesson (no storyboard)
./auto run --wid <id>

# Size any window to exact 9:16, then record to a custom path
./auto window --wid <id>
./auto record --storyboard workspace/storyboard.yaml --wid <id> \
    --out videos/variables_id.mp4 --voice ardi
```

## Voices

`--voice` accepts a full Edge voice id or one of these aliases (case-insensitive).
The voice's **locale sets the narration language** automatically (`id-*` →
Indonesian, `en-*` → English) for both the `say` lines and the YouTube metadata.

| Alias     | Edge voice id          | Language / gender        |
|-----------|------------------------|--------------------------|
| `andrew`  | `en-US-AndrewNeural`   | English (US), male — default |
| `brian`   | `en-US-BrianNeural`    | English (US), male — warm |
| `guy`     | `en-US-GuyNeural`      | English (US), male       |
| `eric`    | `en-US-EricNeural`     | English (US), male       |
| `steffan` | `en-US-SteffanNeural`  | English (US), male — narration |
| `aria`    | `en-US-AriaNeural`     | English (US), female     |
| `jenny`   | `en-US-JennyNeural`    | English (US), female     |
| `ava`     | `en-US-AvaNeural`      | English (US), female — very natural |
| `emma`    | `en-US-EmmaNeural`     | English (US), female     |
| `ryan`    | `en-GB-RyanNeural`     | English (UK), male       |
| `sonia`   | `en-GB-SoniaNeural`    | English (UK), female     |
| `ardi`    | `id-ID-ArdiNeural`     | Indonesian, male         |
| `gadis`   | `id-ID-GadisNeural`    | Indonesian, female       |

Any other Edge voice still works by passing its full id, e.g.
`--voice en-AU-NatashaNeural`. Fine-tune delivery with `--rate` / `--pitch` /
`--volume` (e.g. `--rate -5% --pitch -3Hz` for a calmer read).

## Languages

`--language` selects a `Language` strategy (`autotutorial/languages.py`) that owns
everything language-specific — so `--language python` "just works" without any
other flag:

| | Java (default) | Python |
|---|---|---|
| entry file (`--file`) | `Main.java` | `main.py` |
| run command (`--runcmd`) | `javac *.java && java Main` | `python3 main.py` |
| prompt rules | one public class per file, `static void main`, closing braces | no class / `main()` required, indentation-is-syntax, no Java-isms |
| lint | class-name-matches-file, one `main`, balanced braces | duplicate `def`/`class`, mixed tabs/spaces |

```bash
# Python, everything derived from --language
./tutorial_generator.py "List comprehension di Python" --language python --voice ardi

# Override the derived defaults if you want
./auto generate "Dataclasses" --language python --file demo.py --runcmd "python3 demo.py"
```

The generation prompt is otherwise shared. It also asks the model to: write in a
**native-speaker, non-"sok asik"** tone (natural, calm, not fake-chummy); use
**identifier names natural to the narration language** (Indonesian: `nama`, `umur`,
`jumlah`… — math/loop counters stay `x, y, z, i, j, n`); separate **top-level
statements/blocks with a blank line**; and **end with a hands-on challenge** — one
concrete `replace` edit shown on screen (not run) whose result viewers predict in
the comments, plus a like/save/share call to action.

## Storyboard format (YAML)

A list of steps. `action:` is inferred from the keys if omitted. The format is
**language-agnostic** — the examples below are Java, but the same
`say`/`type`/`find`/`replace`/`run`/`open`/`explorer` steps drive Python lessons
(with `code:` holding Python and `cmd: "python3 main.py"`).

```yaml
- say: "Intro narration."
- action: type
  say: "We declare the class and a field."
  code: |                      # literal block scalar: braces/quotes are safe
    public class Dog {
        String name;
- action: type                 # APPEND-ONLY: only the NEW lines, close brace last
  say: "Add a method, then close the class."
  code: |2
        void bark() { System.out.println(name + " woof"); }
    }
- action: find                 # highlight an exact on-screen substring
  say: "name holds the dog's name."
  highlight: "String name"
- action: replace              # edit, then re-run to show the change
  say: "Rename the dog."
  find: '"Bella"'
  with: '"Max"'
- action: run
  say: "Compile and run."
  cmd: "javac *.java && java Dog"
- action: explorer              # briefly open Kate's Project explorer, then close
  say: "Here's the whole project structure."   # opens, holds while spoken, closes
```

Rules that matter:

- **`code` is a YAML literal block scalar (`|`).** Java is full of `{`, `}`, `:`
  and quotes — block scalars keep the YAML valid without escaping.
- **`type` is append-only.** Each `code` adds *only the new lines* — never
  re-type code already on screen. The `code` of all `type` steps for a file,
  concatenated, equals that file's complete contents exactly once. Build a class
  top-to-bottom and leave its closing `}` for the last `type` step, then use
  `find` to explain the parts. (The generator is prompted to do this; the
  built-in `hello_world` lesson is the reference pattern.)
- **`highlight`/`find`** must be exact substrings on screen at that point.
- **`replace` edits in place.** `find`/`with` may span multiple lines: the runner
  tracks the file's text, computes the exact changed region, navigates there, and
  types only the new part — so you can "go to the right line and add code there"
  (e.g. insert fields/methods into an existing class) without retyping it.

### Multiple classes (multi-file lessons)

Give each class its own file. Begin a class with an `open` step (or set `file:`
on its first `type`); `file:` is **sticky**, so following steps stay in that file
until the next switch. The primary file is the one passed on launch; the `run`
step compiles them all (`javac *.java`).

```yaml
- action: open
  say: "First, the Animal class."
  file: "Animal.java"
- action: type
  say: "It has a name and a speak method."
  code: |
    public class Animal {
        String name;
        void speak() { System.out.println(name + " makes a sound"); }
    }
- action: open
  say: "Now a Main class that uses it."
  file: "Main.java"
- action: type
  say: "Create an Animal and call speak."
  code: |
    public class Main {
        public static void main(String[] args) {
            Animal a = new Animal();
            a.name = "Rex";
            a.speak();
        }
    }
- action: run
  say: "Compile both files and run Main."
  cmd: "javac *.java && java Main"
```

## Narration language

Narration follows the chosen voice's locale automatically: generating with an
Indonesian voice writes the `say` lines **and the YouTube metadata** (`name.txt`)
in Indonesian (code stays untouched).

```bash
# Indonesian narration (Ardi voice), one-shot prompt -> recorded MP4
./tutorial_generator.py "Tutorial 1 menit tentang class dan object di Java" \
    --voice ardi --out videos/oop_id.mp4

# Or just the storyboard, written for the Indonesian voice
./auto generate "OOP: class dan object" --voice ardi --out workspace/oop.yaml
```

## Validation (before recording)

Every storyboard is statically linted before the editor launches, so a bad draft
fails fast instead of producing a broken video. The checks are **language-aware**
(each `Language.lint`). For **Java** it blocks on:

- a **public class** whose name doesn't match its file (`public class Dog` must be
  in `Dog.java`);
- a class **declared more than once** (the "stacked/retyped" failure — `type`
  steps must append, not re-paste);
- a missing `static void main` (no entry point);

and warns on unbalanced braces. For **Python** it blocks on a `def`/`class`
declared twice (the same re-typed failure) and warns on mixed tabs/spaces — with
**no** false "missing main" error, since a top-level script is valid. Generation
itself asks the model for **JSON** (code as escaped strings — no YAML indentation
traps) and saves it back as clean, editable block-scalar YAML; an unparseable draft
is written to `storyboard.invalid.txt` with a clear error rather than a stack trace.

## Testing

Pure-logic unit tests (no X11, audio, or network), using the stdlib:

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

They cover voice-alias + narration-language resolution, the `Language` strategy
(Java/Python scaffolding, prompt-rule separation, language-aware lint), the
storyboard parser, the JSON→YAML round-trip, the action factory + command dispatch
(incl. multi-file switching), the `LessonRunner` orchestration order (via fakes),
the Edge cache-key logic, the Kate session sanitizer, and the VS Code backend
(non-destructive `Ctrl+Enter` newline, workspace-settings blocks, and the window
detector).

## Notes / gotchas

- **Hands off the keyboard while a lesson runs** — `xdotool` types into the
  focused window; `KateBackend` self-focuses by clicking the editor/terminal
  regions of the Kate window.
- **Isolated, faithful Kate.** The launcher seeds an isolated config from your
  real `~/.config/katerc` + `~/.local/share/kate/anonymous.katesession`, so your
  theme, font, hidden toolbar/menu bar, and sidebar buttons are reproduced. Your
  enabled plugins carry over — the **Project explorer** stays available (toggled
  by Ctrl+Alt+B) for explaining project structure, though its sidebar button is
  hidden for a wider editor; Output/Diagnostics/Search buttons stay hidden too.
  Edit your own Kate to change the look; it's copied live on the next launch.
- **VS Code backend (`--editor vscode`, default).** Instead of forking an
  isolated profile (which would drop your theme/extensions/sign-in and pop
  first-run modals like the Copilot login), it opens a **new window in your
  running instance** (`code --new-window`) — your real profile, already
  authenticated — then resizes **only that window** to a portrait 9:16 rect
  **flush to the top** of the active monitor. Reliable exact typing needed a few
  hard-won fixes:
  - **`--disable-workspace-trust` on launch.** Otherwise the folder opens in
    **Restricted Mode**, which *ignores* the workspace `.vscode/settings.json` — so
    auto-indent and IntelliSense stay on and corrupt the typed code (swallowed
    newlines, stacked indentation, eaten keystrokes).
  - **Exact-typing overrides** are written into a **workspace**
    `.vscode/settings.json` (auto-closing off, `formatOnSave` off, auto-indent off,
    suggestions/accept-on-Enter off, tabSize 2), re-asserted in `[python]`/`[java]`
    language blocks so they beat any user-global language settings — your global
    config is untouched.
  - **Line breaks use `Ctrl+Enter` ("Insert Line Below")**, a command a suggestion
    popup can't swallow (a plain Enter between two `type` steps was being eaten,
    running their code together), plus `Home` so each line's own leading spaces are
    its indentation. No select-and-delete, so a missed break can never wipe a line.
  - **Window detection** matches a new window by "Visual Studio Code" *or* the
    workspace folder name, skips tiny Electron helper windows by size, and reuses an
    existing window on the same workspace (a leftover from a crashed run — because
    `code --new-window` just focuses an already-open folder).

  The file tree starts hidden for a wide editor; the `explorer` step toggles it with
  **Ctrl+B**. The Konsole panel's role is played by VS Code's integrated terminal
  (Ctrl+\`). Never force-kill a VS Code window (all windows share one process); the
  launcher/teardown close gracefully.
- **Exact typing (Kate).** A `.kateconfig` in the project dir disables auto-indent and
  tab-replacement, and the overrides disable auto-brackets/auto-completion and
  word-wrap, so typed characters reproduce the source exactly.
- **Clean workspace each run.** On launch, every `*.java` (recursively, including
  subfolders) and leftover Kate swap file under the workspace is deleted, so a
  run never appends to stale content and `javac *.java` never compiles classes
  from a previous lesson. The primary file (`Main.java` / `main.py`) is also
  removed and recreated empty regardless of language. Keep only throwaway code in
  the workspace dir.
- **Project explorer.** Launch writes a `.kateproject` in the workspace, so the
  Project explorer plugin treats it as a project and shows the dirs/files
  (recursively) when its sidebar button is clicked — handy for explaining project
  structure mid-lesson. The Project explorer **sidebar button is hidden** (wider
  editor); an `explorer` storyboard step toggles the panel with the **Ctrl+Alt+B**
  shortcut instead: it **opens** the panel, **holds** it while the step's
  narration is spoken, then **closes** it again — handy to introduce each file in
  a multi-file lesson. The shortcut is Kate's `kate_mdi_toolview_kateproject`
  binding, inherited from your `katerc`; change `EXPLORER_TOGGLE` in
  `autotutorial/editor/kate_backend.py` if you bind it to a different key.
- **Outputs.** A full `tutorial_generator.py` run writes, next to `--out`:
  `name.mp4` (video), `name.srt` (captions — sidecar, **not** burned in),
  `name.jpg` (thumbnail —
  a **1080×1920** frame grabbed from the video with a short, **bold white,
  centered** title, no border; the font auto-shrinks to fit. Keep it short and use
  `\n` for a line break, e.g. `--title 'Java\nMethod'`; defaults to a short title
  derived from the topic, never the whole sentence), and `name.txt` (YouTube
  metadata: title / concept description + #hashtags / comma-separated keywords,
  separated by blank lines).
- **Subtitles.** Recording writes a `.srt` next to the video (one caption per
  narrated step, timed to playback) as a **sidecar** — it is **not** burned into
  the video. Players load `name.srt` automatically and YouTube accepts it as a
  caption track, so the video stays clean and there's no extra re-encode pass.
- **Nothing setup-related is recorded.** Kate launches directly on the first file
  the lesson uses, and all preparation — clearing/saving the editor and opening
  the first file (`LessonRunner.setup`) — happens *before* `record.start`. So the
  recording begins on a clean editor with the file already open; the `Ctrl+O`
  Open dialog never appears in frame at the start.
- **In-frame Open dialog for mid-lesson files.** When the lesson opens an
  *additional* file later (creating another class), the Open dialog is resized and
  moved to sit inside the recorded 9:16 region (`KateBackend._fit_dialog_into_frame`)
  so it isn't clipped — a guard ensures it never moves the editor window itself.
- **Quality.** The video is encoded **lossless** (libx264 `-crf 0`, `ultrafast`
  preset so a live capture never drops frames) and scaled with the Lanczos filter;
  the thumbnail is written at highest JPEG quality (`-q:v 1`) with **no border** on
  the title. `record.start(..., crf=, preset=)` are overridable if you want
  smaller files (e.g. `crf="18"`).
- **9:16:** `./auto window` sizes to `576x1024` (exact 9:16); the record command
  scales the capture to 1080×1920.
- Generation requires the `claude` CLI on PATH and authenticated; TTS requires
  internet. `claude -p` runs headless and can take ~1–2 minutes.
