"""Tests for the Language Strategy (Java + Python) and its wiring into the
prompt builder and the storyboard linter."""
import unittest

from autotutorial import storyboard
from autotutorial.config import Step
from autotutorial.generate import build_prompt
from autotutorial.languages import (JavaLanguage, PythonLanguage, get_language)


def lint_errors(steps, primary, language):
    issues = storyboard.lint(steps, primary, language=language)
    return [i.message for i in issues if i.level == "error"]


class LanguageResolutionTest(unittest.TestCase):
    def test_aliases_and_case_insensitivity(self):
        self.assertIsInstance(get_language("java"), JavaLanguage)
        self.assertIsInstance(get_language("Java"), JavaLanguage)
        self.assertIsInstance(get_language("python"), PythonLanguage)
        self.assertIsInstance(get_language("py"), PythonLanguage)   # alias
        self.assertIsInstance(get_language("PYTHON"), PythonLanguage)

    def test_unknown_language_raises_with_supported_list(self):
        with self.assertRaises(ValueError) as ctx:
            get_language("rust")
        # The message should name the supported languages so the CLI can surface it.
        self.assertIn("Java", str(ctx.exception))
        self.assertIn("Python", str(ctx.exception))


class ScaffoldingTest(unittest.TestCase):
    def test_java_defaults(self):
        java = get_language("java")
        self.assertEqual(java.default_file, "Main.java")
        # Compiles the whole folder (multi-class lessons), runs the entry class.
        self.assertEqual(java.run_cmd("Main.java"), "javac *.java && java Main")

    def test_python_defaults(self):
        py = get_language("python")
        self.assertEqual(py.default_file, "main.py")
        self.assertEqual(py.run_cmd("main.py"), "python3 main.py")


class PromptRulesTest(unittest.TestCase):
    """The Java-specific and Python-specific rule blocks must not leak into the
    other language's prompt."""

    def test_java_prompt_has_class_rule_not_python_rule(self):
        prompt = build_prompt("Java int", get_language("java"), seconds=60)
        self.assertIn("FILE/CLASS NAMING", prompt)
        self.assertIn("static void main", prompt)
        self.assertNotIn("NO CLASS OR main()", prompt)

    def test_python_prompt_has_python_rule_not_class_rule(self):
        prompt = build_prompt("List comprehension", get_language("python"),
                              seconds=60)
        self.assertIn("NO CLASS OR main()", prompt)
        self.assertIn("INDENTATION IS SYNTAX", prompt)
        self.assertNotIn("FILE/CLASS NAMING", prompt)

    def test_file_and_runcmd_default_to_language(self):
        prompt = build_prompt("x", get_language("python"), seconds=60)
        self.assertIn("main.py", prompt)
        self.assertIn("python3 main.py", prompt)

    def test_explicit_file_and_runcmd_override(self):
        prompt = build_prompt("x", get_language("python"), seconds=60,
                              filename="demo.py", runcmd="python3 demo.py")
        self.assertIn("demo.py", prompt)


class PythonLintTest(unittest.TestCase):
    def test_plain_script_has_no_entry_point_error(self):
        # The Java "no static void main" rule must NOT apply to Python — a bare
        # top-level script is a perfectly valid program.
        steps = [Step("type", code='print("halo")')]
        self.assertEqual(lint_errors(steps, "main.py", "python"), [])

    def test_function_script_is_clean(self):
        steps = [Step("type", code='def sapa(nama):\n  print(nama)\n\nsapa("Budi")')]
        self.assertEqual(lint_errors(steps, "main.py", "python"), [])

    def test_redefined_function_is_flagged(self):
        # Re-typing a whole def (instead of appending) is the Python analog of the
        # duplicate-class bug the Java lint catches.
        steps = [Step("type", code="def f():\n  pass\n\ndef f():\n  pass")]
        errs = lint_errors(steps, "main.py", "python")
        self.assertTrue(any("declared 2 times" in e for e in errs))

    def test_mixed_tabs_and_spaces_is_a_warning(self):
        steps = [Step("type", code="if x:\n    y = 1\n\tz = 2")]
        issues = storyboard.lint(steps, "main.py", language="python")
        self.assertTrue(any(i.level == "warning" and "tab" in i.message.lower()
                            for i in issues))

    def test_no_brace_balance_check_for_python(self):
        # Braces are dict/set literals in Python, not blocks — an unbalanced count
        # must NOT be warned about the way it is for Java.
        steps = [Step("type", code="d = {1: 2")]      # deliberately odd brace count
        issues = storyboard.lint(steps, "main.py", language="python")
        self.assertFalse(any("brace" in i.message for i in issues))


class JavaLintUnchangedTest(unittest.TestCase):
    """The Java path must behave exactly as before the refactor."""

    def test_missing_main_still_errors(self):
        steps = [Step("type", code="public class Main {\n}")]
        errs = lint_errors(steps, "Main.java", "java")
        self.assertTrue(any("entry point" in e for e in errs))

    def test_class_filename_mismatch_still_errors(self):
        steps = [Step("type", code="public class Dog {\n}")]
        errs = lint_errors(steps, "Main.java", "java")
        self.assertTrue(any("Dog.java" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
