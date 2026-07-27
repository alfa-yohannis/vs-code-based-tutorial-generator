import unittest

from autotutorial import storyboard
from autotutorial.config import Step


def errors(steps, primary=None):
    return [i.message for i in storyboard.lint(steps, primary) if i.level == "error"]


class LintTest(unittest.TestCase):
    def test_clean_single_file_passes(self):
        steps = [
            Step("type", code="public class Main {\n    public static void main(String[] a) {"),
            Step("type", code="        System.out.println(1);\n    }\n}"),
        ]
        self.assertEqual(errors(steps, "Main.java"), [])

    def test_public_class_must_match_filename(self):
        # Dog typed into the (authoritative) Main.java -> error, the bug we hit
        steps = [Step("type", code="public class Dog {\n}")]
        errs = errors(steps, "Main.java")
        self.assertTrue(any("Dog.java" in e for e in errs))

    def test_inferred_primary_avoids_false_positive(self):
        # no authoritative name given -> infer Dog.java from the class, so no error
        steps = [Step("type", code="public class Dog {\n"
                                    "  public static void main(String[] a) {}\n}")]
        self.assertEqual(errors(steps), [])

    def test_duplicate_class_is_flagged(self):
        # the "stacking" bug: the same class typed twice
        steps = [
            Step("type", code="public class Main {\n}"),
            Step("type", code="public class Main {\n}"),
        ]
        self.assertTrue(any("declared 2 times" in e for e in errors(steps, "Main.java")))

    def test_multifile_each_class_in_own_file(self):
        steps = [
            Step("open", file="Animal.java"),
            Step("type", code="public class Animal {\n}", file="Animal.java"),
            Step("open", file="Main.java"),
            Step("type", code="public class Main {\n    public static void main(String[] a) {\n    }\n}",
                 file="Main.java"),
        ]
        self.assertEqual(errors(steps, "Main.java"), [])

    def test_unbalanced_braces_is_warning_not_error(self):
        steps = [Step("type", code="public class Main {", file="Main.java")]
        issues = storyboard.lint(steps, "Main.java")
        self.assertTrue(any(i.level == "warning" and "brace" in i.message for i in issues))


if __name__ == "__main__":
    unittest.main()
