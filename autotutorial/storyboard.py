"""Load/scaffold storyboards (YAML) into Step lists.

YAML schema — a list of step mappings. The action is inferred from the keys
present, or given explicitly with `action:`. Use a YAML literal block scalar
(`|`) for `code` so braces/quotes are safe; `type` is append-only (each `code`
adds only the new lines). `file:` (sticky) selects the file a step acts in, for
multi-class lessons:

  - say: "Intro narration."                      # narration only
  - action: open                                 # (inferred if only `file:` given)
    say: "Start the Animal class."
    file: "Animal.java"
  - action: type                                 # (inferred if `code:` present)
    say: "We declare the class."
    code: |
      public class Animal {
  - action: find                                 # (inferred from highlight/target)
    say: "A field holds state."
    highlight: "String name"
  - action: replace                              # (inferred from find + with)
    say: "Change the message."
    find: '"Hello, World!"'
    with: '"Hello, Java!"'
  - action: run                                  # (inferred from cmd/run)
    say: "Compile and run."
    cmd: "javac *.java && java Main"
  - action: explorer                             # (inferred if `explorer:` given)
    say: "Here's the project structure."         # opens Kate's Project explorer
    explorer: true
"""
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .config import Step

VALID = {"say", "type", "find", "replace", "run", "open", "explorer"}


def _infer_action(d):
    if "action" in d:
        return d["action"]
    if "code" in d:
        return "type"
    if "highlight" in d or "target" in d:
        return "find"
    if "find" in d and ("with" in d or "replacement" in d):
        return "replace"
    if "cmd" in d or "run" in d:
        return "run"
    if "explorer" in d:             # show the Project explorer panel
        return "explorer"
    if "file" in d:                 # only a file (+ say) -> switch/create it
        return "open"
    return "say"


def _to_step(d):
    if isinstance(d, str):
        return Step("say", say=d)
    say = d.get("say", "")
    file = d.get("file", "")
    action = _infer_action(d)
    if action not in VALID:
        raise ValueError(f"unknown action {action!r} in step: {d}")
    if action == "type":
        return Step("type", say, code=d.get("code", ""), file=file)
    if action == "find":
        return Step("find", say, target=d.get("highlight", d.get("target", "")),
                    file=file)
    if action == "replace":
        return Step("replace", say, find=d.get("find", ""),
                    replacement=d.get("with", d.get("replacement", "")), file=file)
    if action == "run":
        return Step("run", say, cmd=d.get("cmd", d.get("run", "")), file=file)
    if action == "open":
        return Step("open", say, code=d.get("code", ""), file=file)
    if action == "explorer":
        return Step("explorer", say, file=file)
    return Step("say", say)


def to_steps(data):
    """Validate a parsed storyboard (a list of step mappings) into Steps."""
    if not isinstance(data, list):
        raise ValueError("storyboard must be a list of steps")
    return [_to_step(d) for d in data]


def load_yaml(path):
    with open(path) as f:
        return to_steps(yaml.safe_load(f))


def loads_yaml(text):
    return to_steps(yaml.safe_load(text))


class _BlockDumper(yaml.SafeDumper):
    """Dumps multi-line strings (code) as `|` literal block scalars — readable,
    and round-trips back through load_yaml without the indentation traps that
    bite hand-written block scalars."""


def _repr_str(dumper, value):
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_BlockDumper.add_representer(str, _repr_str)


def to_yaml(data):
    """Serialize parsed storyboard data to clean, editable block-scalar YAML."""
    return yaml.dump(data, Dumper=_BlockDumper, sort_keys=False,
                     allow_unicode=True, default_flow_style=False,
                     width=100).rstrip() + "\n"


# ---- static lint: catch storyboards that won't compile/run before recording --
@dataclass
class LintIssue:
    level: str        # "error" (blocks recording) | "warning" (advisory)
    message: str


# Recognise the entry class Java writes into the implicit primary file, so a
# single-file lesson whose file isn't literally Main.java is named after its class
# instead of being mis-attributed. (Only used to NAME the reconstructed file; the
# structural rules themselves live in each Language.)
_PUBLIC_CLASS = re.compile(r"\bpublic\s+(?:final\s+|abstract\s+)?class\s+(\w+)")


def reconstruct_files(steps, primary_file):
    """Rebuild each file's on-screen source by concatenating its `type`/`open`
    code in step order — the same append-only assembly the editor performs live.
    Returns a {filename: source} dict that the language linter checks.

    The implicit starting file is `primary_file`; when that's None we name it
    after the public class typed into it, so a lesson whose only file isn't
    literally Main.java is still recognised (Java) rather than mislabeled."""
    unnamed_primary = "\x00primary"                # placeholder until we know its name
    sources = {}
    current = primary_file or unnamed_primary

    def ensure(name):
        sources.setdefault(name, [])

    ensure(current)
    for step in steps:
        if step.file:                              # a `file:` switches the active file
            current = step.file
            ensure(current)
        if step.kind in ("type", "open") and step.code:  # `open` may carry opening code
            sources[current].append(step.code)

    contents = {name: "\n".join(parts) for name, parts in sources.items()}
    if unnamed_primary in contents:                # resolve the implicit primary's name
        code = contents.pop(unnamed_primary)
        match = _PUBLIC_CLASS.search(code)
        name = f"{match.group(1)}.java" if match else "Main.java"
        if name in contents:
            # An explicit `file:` step already opened this same file; merge.
            contents[name] = f"{contents[name]}\n{code}".strip()
        else:
            contents[name] = code
    return contents


def lint(steps, primary_file=None, language="Java"):
    """Statically check a storyboard for problems that would stop the lesson from
    compiling/running, using `language`'s structural rules. `primary_file`, when
    given, is authoritative; when None the primary file's name is inferred from
    its content. Returns a list of LintIssue. Imported lazily to avoid a cycle
    (`languages` depends on `LintIssue` defined here)."""
    from .languages import get_language
    contents = reconstruct_files(steps, primary_file)
    return get_language(language).lint(contents)


def lint_report(steps, primary_file=None, language="Java"):
    """Lint and print each issue; return True if there are blocking errors."""
    issues = lint(steps, primary_file, language)
    for i in issues:
        print(f"  storyboard {i.level}: {i.message}")
    return any(i.level == "error" for i in issues)
