import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autotutorial import vscode
from autotutorial.editor import vscode_backend as vb
from autotutorial.editor.vscode_backend import VSCodeBackend


class ExplorerToggleTest(unittest.TestCase):
    """do_explorer toggles the tree with Ctrl+B twice (open then close)."""

    def test_opens_then_closes_via_ctrl_b(self):
        with mock.patch.object(vb.xdo, "key") as key, \
             mock.patch.object(VSCodeBackend, "_focus_editor"), \
             mock.patch.object(vb.time, "sleep"):
            b = VSCodeBackend("wid", {"x": 0, "y": 0, "w": 576, "h": 1024})
            b.do_explorer(3.0)
        toggles = [c for c in key.call_args_list if c == mock.call("ctrl+b")]
        self.assertEqual(len(toggles), 2)


class ContentTrackingTest(unittest.TestCase):
    """do_type/do_replace keep an accurate buffer and a multi-line replace does
    not duplicate code (shares the diff logic with Kate via _xdotype)."""

    def setUp(self):
        for name in ("key", "type_str", "type_delay"):
            mock.patch.object(vb.xdo, name).start()
        mock.patch.object(vb._xdotype.xdo, "key").start()
        mock.patch.object(vb._xdotype.xdo, "type_delay").start()
        mock.patch.object(vb.time, "sleep").start()
        mock.patch.object(VSCodeBackend, "_focus_editor").start()
        self.addCleanup(mock.patch.stopall)

    def _backend(self):
        b = VSCodeBackend("wid", {"x": 0, "y": 0, "w": 100, "h": 100},
                          primary_file="Dog.java")
        b.current_file = "Dog.java"
        b._docs["Dog.java"] = ""
        return b

    def test_consecutive_type_steps_get_a_newline(self):
        b = self._backend()
        b.do_type("public class Main {", 1.0)
        b.do_type("    static int add() {}", 1.0)
        self.assertEqual(b._docs["Dog.java"],
                         "public class Main {\n    static int add() {}")

    def test_replace_missing_find_is_noop(self):
        b = self._backend()
        b.do_type("public class Dog {}", 1.0)
        before = b._docs["Dog.java"]
        b.do_replace("NOT THERE", "x", 1.0)
        self.assertEqual(b._docs["Dog.java"], before)


class NewlineTest(unittest.TestCase):
    """Line breaks (verified against real VS Code with the typing probe) must:
      * dismiss any popup first (Escape) so the break isn't SWALLOWED;
      * use Ctrl+Enter ("Insert Line Below"), a COMMAND that a suggestion cannot
        eat — plain Enter between two type-steps was being swallowed, running
        their code together;
      * end with Home (a MOVE, never a delete) so each line's own leading spaces
        are its indentation and any auto-indent becomes harmless trailing space.
    None of it selects/deletes, so a missed break can never wipe the line above."""

    def setUp(self):
        # _newline drives vb.xdo.key; type_lines drives _xdotype.xdo.key — capture
        # both through the SAME mock so we see the full ordered key stream.
        self.key = mock.Mock()
        mock.patch.object(vb.xdo, "key", self.key).start()
        mock.patch.object(vb.xdo, "type_delay").start()
        mock.patch.object(vb._xdotype.xdo, "key", self.key).start()
        mock.patch.object(vb._xdotype.xdo, "type_delay").start()
        mock.patch.object(vb.time, "sleep").start()
        mock.patch.object(VSCodeBackend, "_focus_editor").start()
        self.addCleanup(mock.patch.stopall)

    def _keys(self):
        return [c.args[0] for c in self.key.call_args_list if c.args]

    def test_newline_sequence(self):
        b = VSCodeBackend("wid", {"x": 0, "y": 0, "w": 100, "h": 100})
        b._newline()
        # Escape (kill popup) -> End (clean split) -> Ctrl+Enter (unswallowable
        # line break) -> Home (column 0).
        self.assertEqual(self._keys(), ["Escape", "End", "ctrl+Return", "Home"])

    def test_newline_uses_command_not_plain_enter(self):
        # The swallow fix: the break is Ctrl+Enter (a command), never a plain Enter
        # that IntelliSense could turn into an accept.
        b = VSCodeBackend("wid", {"x": 0, "y": 0, "w": 100, "h": 100})
        b._newline()
        keys = self._keys()
        self.assertIn("ctrl+Return", keys)
        self.assertNotIn("Return", keys)

    def test_newline_never_selects_or_deletes(self):
        # The regression guard: NO shift+Home / Delete / shift+End, so a missed
        # break can never wipe the line above (the deleted-list bug).
        b = VSCodeBackend("wid", {"x": 0, "y": 0, "w": 100, "h": 100})
        b._newline()
        keys = self._keys()
        self.assertNotIn("shift+Home", keys)
        self.assertNotIn("Delete", keys)
        self.assertNotIn("shift+End", keys)

    def test_step_boundary_breaks_with_command(self):
        # BUG 1: the join between two type steps must dismiss popups (Escape) and
        # break with Ctrl+Enter, so a suggestion can't run the two lines together.
        b = VSCodeBackend("wid", {"x": 0, "y": 0, "w": 100, "h": 100},
                          primary_file="main.py")
        b.current_file = "main.py"
        b._docs["main.py"] = 'buah = ["apel", "mangga", "pisang"]'   # no trailing \n
        self.key.reset_mock()
        b.do_type("for nama in buah:", 1.0)
        keys = self._keys()
        self.assertIn("Escape", keys)
        self.assertIn("ctrl+Return", keys)
        self.assertLess(keys.index("Escape"), keys.index("ctrl+Return"))
        # And still nothing destructive that could eat the list line above.
        self.assertNotIn("shift+Home", keys)
        self.assertNotIn("Delete", keys)


class WaitNewWindowTest(unittest.TestCase):
    """Window detection must find the real editor window (never a tiny helper),
    tolerate a slow/custom title, and never bind the wrong window."""

    def setUp(self):
        mock.patch.object(vscode.time, "sleep").start()      # no real waits
        self.addCleanup(mock.patch.stopall)

    def _run(self, rounds, ws_name="tutorial_ws"):
        """`rounds` is a list of {wid: (name, (w, h))} snapshots, one per poll."""
        seq = iter(rounds)
        current = {}

        def ids():
            nonlocal current
            try:
                current = next(seq)
            except StopIteration:
                pass
            return set(current) | {"IDE"}                    # IDE always present
        names = lambda wid: current.get(wid, ("", (0, 0)))[0]
        sizes = lambda wid: current.get(wid, ("", (0, 0)))[1]
        with mock.patch.object(vscode, "_code_window_ids", side_effect=ids), \
             mock.patch.object(vscode, "_window_name", side_effect=names), \
             mock.patch.object(vscode, "_window_size", side_effect=sizes):
            return vscode._wait_new_window(before={"IDE"}, ws_name=ws_name,
                                           tries=len(rounds) + 2)

    def test_matches_full_title(self):
        got = self._run([{"W": ("main.py - tutorial_ws - Visual Studio Code",
                                 (576, 1024))}])
        self.assertEqual(got, "W")

    def test_matches_workspace_name_when_appname_absent(self):
        # Custom window.title without appName, but ${rootName} is present.
        got = self._run([{"W": ("main.py - tutorial_ws - Default", (576, 1024))}])
        self.assertEqual(got, "W")

    def test_skips_tiny_helper_windows(self):
        # Two helper windows (10x10, 200x200) titled "code" must be ignored; the
        # real one is found once it loads.
        rounds = [
            {"h1": ("code", (10, 10)), "h2": ("code", (200, 200))},
            {"h1": ("code", (10, 10)),
             "W": ("main.py - tutorial_ws - Visual Studio Code", (576, 1024))},
        ]
        self.assertEqual(self._run(rounds), "W")

    def test_fallback_single_new_real_window_needs_two_rounds(self):
        # Title stuck at "code" (slow workbench) but it's the only new real-sized
        # window -> accepted after it persists two consecutive polls.
        rounds = [
            {"W": ("code", (800, 900))},      # round 1: seen once
            {"W": ("code", (800, 900))},      # round 2: stable -> return
        ]
        self.assertEqual(self._run(rounds), "W")

    def test_no_window_returns_none(self):
        self.assertIsNone(self._run([{}, {}]))


class WorkspaceSettingsTest(unittest.TestCase):
    """The launcher writes exact-typing overrides into a WORKSPACE settings file
    (never the user's global settings)."""

    def test_writes_exact_typing_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            vscode._write_workspace_settings(ws)
            data = json.loads((ws / ".vscode" / "settings.json").read_text())
        self.assertEqual(data["editor.autoClosingBrackets"], "never")
        self.assertEqual(data["editor.autoClosingQuotes"], "never")
        self.assertEqual(data["editor.autoIndent"], "none")
        self.assertFalse(data["editor.formatOnType"])

    def test_language_specific_blocks_reassert_exact_typing(self):
        # Per-language blocks win over the user's global "[java]"/"[python]"
        # settings, so auto-indent and Enter-accept stay off (the swallowed-newline
        # / stacked-indent bugs).
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            vscode._write_workspace_settings(ws)
            data = json.loads((ws / ".vscode" / "settings.json").read_text())
        for lang in ("[python]", "[java]"):
            self.assertIn(lang, data)
            self.assertEqual(data[lang]["editor.autoIndent"], "none")
            self.assertEqual(data[lang]["editor.acceptSuggestionOnEnter"], "off")


if __name__ == "__main__":
    unittest.main()
