"""Language Strategy: everything a tutorial needs to know that differs per
programming language, behind one interface.

The generator (`generate`), the storyboard linter (`storyboard`) and the CLI all
depend on this abstraction instead of hardcoding Java — the same Strategy pattern
already used for `EditorBackend` (how to drive an editor) and `TtsEngine` (how to
speak). Adding a language means adding a `Language` subclass and registering it,
not scattering `if language == ...` branches through the codebase.

A `Language` owns three things:

  * scaffolding   — the default source file name and the shell command that
                    compiles/runs it (`default_file`, `run_cmd`);
  * prompt rules  — the language-specific section spliced into the storyboard
                    generation prompt (`prompt_rules`);
  * static lint   — structural checks on the reconstructed file contents that
                    catch a storyboard that wouldn't compile/run (`lint`).

The generic parts (append-only typing, file reconstruction, narration, the
call-to-action) live in the neutral prompt template and in `storyboard`, shared
by every language.
"""
import re
from abc import ABC, abstractmethod
from pathlib import Path
from string import Template

from .storyboard import LintIssue

# Regexes reused by the Java lint (kept here so all Java knowledge lives together).
_PUBLIC_CLASS = re.compile(r"\bpublic\s+(?:final\s+|abstract\s+)?class\s+(\w+)")
_ANY_CLASS = re.compile(r"\b(?:class|interface|enum|record)\s+(\w+)")
_PY_DEF = re.compile(r"^\s*(?:def|class)\s+(\w+)", re.MULTILINE)


class Language(ABC):
    """One programming language's tutorial conventions (Strategy)."""

    #: display name used in narration/prompt ("Java", "Python").
    name = ""
    #: default source file the editor opens when the user gives no --file.
    default_file = ""

    @abstractmethod
    def run_cmd(self, filename):
        """Shell command that compiles (if needed) and runs `filename`."""

    @abstractmethod
    def prompt_rules(self, classname):
        """The language-specific block spliced into the generation prompt.
        `classname` is the entry file's stem (meaningful for Java's public class;
        Python ignores it)."""

    @abstractmethod
    def lint(self, contents):
        """Structural checks over `contents` (a {filename: typed_source} dict).
        Return a list of `LintIssue`. `contents` is language-neutral — the caller
        reconstructs it from the storyboard's `type`/`open` code."""

    # Shared helper: flag any symbol re-declared inside a single file, which for
    # every language means a `type` step re-typed code instead of appending.
    @staticmethod
    def _duplicate_decls(fname, code, pattern):
        declared_names = pattern.findall(code)
        repeated = {name for name in declared_names
                    if declared_names.count(name) > 1}
        issues = []
        for name in sorted(repeated):
            times = declared_names.count(name)
            issues.append(LintIssue("error",
                f"{fname}: {name} is declared {times} times — `type` steps must "
                f"append new code, not re-type the whole block"))
        return issues


class JavaLanguage(Language):
    """Java: one public class per file (file name must match), a `static void
    main` entry point, and `javac`/`java` to build and run."""

    name = "Java"
    default_file = "Main.java"

    def run_cmd(self, filename):
        # Compile EVERY .java in the folder (a lesson may add helper classes in
        # their own files), then run the entry class named after `filename`.
        entry_class = Path(filename).stem
        return f"javac *.java && java {entry_class}"

    def prompt_rules(self, classname):
        return Template("""\
- FILE/CLASS NAMING: file $filename must hold a public class named exactly
  $classname containing public static void main — the entry point. Every other
  PUBLIC class lives in its own file matching its name (via "open"/"file"); never
  two public classes in one file. The single "run" step compiles every file and
  runs $classname.
- Build a class top-to-bottom and do NOT write its closing brace until its final
  "type" step; separate consecutive methods/members with ONE blank line.
- Narration spells symbols in words where helpful (e.g. in English "System dot
  out dot print line" for System.out.println).""").safe_substitute(
            filename=self.default_file, classname=classname)

    def lint(self, contents):
        issues, main_seen = [], False
        for fname, code in contents.items():
            stem = Path(fname).stem
            for m in _PUBLIC_CLASS.finditer(code):
                if m.group(1) != stem:
                    issues.append(LintIssue("error",
                        f"{fname}: public class {m.group(1)} must live in "
                        f"{m.group(1)}.java (Java requires the file name to match)"))
            issues += self._duplicate_decls(fname, code, _ANY_CLASS)
            if code.count("{") != code.count("}"):
                issues.append(LintIssue("warning",
                    f"{fname}: unbalanced braces in typed code "
                    f"({code.count('{')} open vs {code.count('}')} close)"))
            if "static void main" in code:
                main_seen = True
        if contents and not main_seen:
            issues.append(LintIssue("error",
                "no `static void main` found — the program has no entry point, so "
                "`java` will fail (put the class header + main in a `type` step, "
                "or in an `open` step's `code`)"))
        return issues


class PythonLanguage(Language):
    """Python: indentation IS the syntax, no class or entry point required, and
    `python3` to run. Statements at module level execute top-to-bottom."""

    name = "Python"
    default_file = "main.py"

    def run_cmd(self, filename):
        return f"python3 {filename}"

    def prompt_rules(self, classname):
        return Template("""\
- NO CLASS OR main() REQUIRED: Python runs a file top-to-bottom. Prefer plain
  module-level statements and (where helpful) functions with "def"; only add a
  class if the topic is about classes. Do NOT emit Java-isms (no "public class",
  no "static void main", no braces, no semicolons). If an entry guard fits the
  topic you MAY use `if __name__ == "__main__":`, but keep it optional.
- INDENTATION IS SYNTAX: blocks are defined by indentation — a "type" step that
  adds a line INSIDE a block (loop / if / def) must include that leading
  indentation in its "code" so the appended line lands at the right depth.
- Keep the whole lesson in the single file $filename unless the topic truly needs
  a second module; then switch with "open"/"file" and run only $filename.
- Narration spells symbols in words where helpful (e.g. in English "print" and
  "colon" for the block colon).""").safe_substitute(filename=self.default_file)

    def lint(self, contents):
        issues = []
        for fname, code in contents.items():
            issues += self._duplicate_decls(fname, code, _PY_DEF)
            if "\t" in code and "    " in code:
                issues.append(LintIssue("warning",
                    f"{fname}: mixes tabs and spaces for indentation — Python "
                    f"treats that as an error; type steps should use spaces only"))
        return issues


LANGUAGES = {
    "java": JavaLanguage(),
    "python": PythonLanguage(),
    "py": PythonLanguage(),
}


def get_language(name):
    """Resolve a language name/alias (case-insensitive) to a `Language`. Unknown
    names raise, so a typo fails loudly rather than silently defaulting."""
    key = (name or "").strip().lower()
    if key not in LANGUAGES:
        known = ", ".join(sorted({l.name for l in LANGUAGES.values()}))
        raise ValueError(f"unknown language {name!r} (supported: {known})")
    return LANGUAGES[key]
