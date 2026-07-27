import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autotutorial.editor import kate_backend as kb
from autotutorial.editor.kate_backend import KateBackend, _diff_region, _line_col


class DiffRegionTest(unittest.TestCase):
    def test_pure_insertion(self):
        self.assertEqual(_diff_region("AC", "ABC"), (1, "", "B"))

    def test_replacement(self):
        off, old, new = _diff_region("hello world", "hello there")
        self.assertEqual((off, old, new), (6, "world", "there"))

    def test_no_change(self):
        self.assertEqual(_diff_region("x", "x"), (1, "", ""))


class LineColTest(unittest.TestCase):
    def test_offsets(self):
        t = "ab\ncd\nef"
        self.assertEqual(_line_col(t, 0), (1, 0))
        self.assertEqual(_line_col(t, 3), (2, 0))
        self.assertEqual(_line_col(t, 5), (2, 2))


class ContentTrackingTest(unittest.TestCase):
    """do_type/do_replace keep an accurate in-memory buffer and, crucially,
    a multi-line replace does NOT duplicate code (the bug that produced
    `public class Dog {public class Dog {`)."""

    def setUp(self):
        for name in ("key", "type_str", "type_delay"):
            mock.patch.object(kb.xdo, name).start()
        mock.patch.object(kb.time, "sleep").start()
        mock.patch.object(KateBackend, "_click").start()
        mock.patch.object(KateBackend, "_focus_editor").start()
        self.addCleanup(mock.patch.stopall)

    def _backend(self):
        b = KateBackend("wid", {"x": 0, "y": 0, "w": 100, "h": 100},
                        primary_file="Dog.java")
        b.current_file = "Dog.java"
        b._docs["Dog.java"] = ""
        return b

    def test_multiline_expand_does_not_duplicate(self):
        b = self._backend()
        b.do_type(
            'public class Dog {\n'
            '    public static void main(String[] args) {\n'
            '        System.out.println("Woof!");\n'
            '    }\n}', 2.0)
        # the storyboard's in-place expansion: insert fields before main
        b.do_replace(
            'public class Dog {\n    public static void main',
            'public class Dog {\n    String name;\n\n    public static void main',
            2.0)
        doc = b._docs["Dog.java"]
        self.assertEqual(doc.count("public class Dog {"), 1)   # NOT duplicated
        self.assertEqual(doc.count("public static void main"), 1)
        self.assertIn("String name;", doc)
        # second replace: swap the println body for object-creation lines
        b.do_replace('        System.out.println("Woof!");',
                     '        Dog d = new Dog();\n        d.bark();', 2.0)
        self.assertNotIn('println("Woof!")', b._docs["Dog.java"])
        self.assertIn("Dog d = new Dog();", b._docs["Dog.java"])

    def test_consecutive_type_steps_get_a_newline(self):
        b = self._backend()
        b.do_type("public class Main {", 1.0)        # no trailing newline
        b.do_type("    static int add() {}", 1.0)     # no leading newline
        self.assertEqual(b._docs["Dog.java"],
                         "public class Main {\n    static int add() {}")

    def test_no_extra_newline_when_code_starts_with_newline(self):
        b = self._backend()
        b.do_type("public class Main {\n}", 1.0)
        b.do_type("\n    void m() {}", 1.0)           # already starts on a new line
        self.assertEqual(b._docs["Dog.java"],
                         "public class Main {\n}\n    void m() {}")

    def test_replace_missing_find_is_noop(self):
        b = self._backend()
        b.do_type("public class Dog {}", 1.0)
        before = b._docs["Dog.java"]
        b.do_replace("NOT THERE", "x", 1.0)
        self.assertEqual(b._docs["Dog.java"], before)


class ExplorerToggleTest(unittest.TestCase):
    """do_explorer toggles the Project explorer with the Ctrl+Alt+B shortcut twice
    — open then close — rather than clicking a sidebar button."""

    def test_opens_then_closes_via_shortcut(self):
        with mock.patch.object(kb.xdo, "key") as key, \
             mock.patch.object(KateBackend, "_focus_editor"), \
             mock.patch.object(kb.time, "sleep"):
            b = KateBackend("wid", {"x": 1920, "y": 0, "w": 576, "h": 1024})
            b.do_explorer(3.0)
        toggles = [c for c in key.call_args_list if c == mock.call(kb.EXPLORER_TOGGLE)]
        self.assertEqual(len(toggles), 2)                # open + close


class FitDialogTest(unittest.TestCase):
    GEOM = {"x": 1920, "y": 0, "w": 576, "h": 1024}

    def test_skips_when_active_window_is_the_editor(self):
        with mock.patch.object(kb.subprocess, "run") as run:
            run.return_value = mock.Mock(stdout="12345\n")   # active == editor wid
            KateBackend("12345", self.GEOM)._fit_dialog_into_frame()
            self.assertEqual(run.call_count, 1)              # only getactivewindow

    def test_moves_and_resizes_the_dialog_into_the_region(self):
        cmds = []

        def fake_run(cmd, **kw):
            cmds.append(" ".join(cmd))
            stdout = "99999\n" if "getactivewindow" in cmd else ""
            return mock.Mock(stdout=stdout)

        with mock.patch.object(kb.subprocess, "run", side_effect=fake_run), \
             mock.patch.object(kb.time, "sleep"):
            KateBackend("12345", self.GEOM)._fit_dialog_into_frame()
        self.assertTrue(any(c.startswith("xdotool windowsize 99999") for c in cmds))
        self.assertTrue(any(c.startswith("xdotool windowmove 99999") for c in cmds))


class StaleFileResetTest(unittest.TestCase):
    """A same-name file left over from a prior run is truncated (and its swap file
    removed) the first time the lesson opens it — not appended to."""

    def setUp(self):
        for name in ("key", "type_str", "type_delay"):
            mock.patch.object(kb.xdo, name).start()
        mock.patch.object(kb.time, "sleep").start()
        mock.patch.object(KateBackend, "_click").start()
        mock.patch.object(KateBackend, "_focus_editor").start()
        mock.patch.object(KateBackend, "_fit_dialog_into_frame").start()
        self.addCleanup(mock.patch.stopall)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def _backend(self):
        return KateBackend("wid", {"x": 0, "y": 0, "w": 100, "h": 100},
                           project_dir=self.dir, primary_file="Main.java")

    def test_first_open_truncates_stale_file_and_swap(self):
        (self.dir / "Dog.java").write_text("public class Dog { /* OLD */ }")
        swp = self.dir / ".Dog.java.kate-swp"
        swp.write_text("stale swap")
        b = self._backend()
        b.open_file("Dog.java")
        self.assertEqual((self.dir / "Dog.java").read_text(), "")   # wiped
        self.assertFalse(swp.exists())                              # swap removed
        self.assertEqual(b._docs["Dog.java"], "")

    def test_reopen_does_not_wipe_lesson_content(self):
        b = self._backend()
        b.open_file("Dog.java")                 # first open -> clean
        b.current_file = "Dog.java"
        b.do_type("public class Dog {}", 1.0)   # lesson types into it
        b.open_file("Main.java")                # switch away
        b.open_file("Dog.java")                 # switch back -> must keep content
        self.assertEqual(b._docs["Dog.java"], "public class Dog {}")


if __name__ == "__main__":
    unittest.main()
