import json
import tempfile
import unittest
from pathlib import Path

from autotutorial import kate

SAMPLE = """\
[Document 0]
URL=
Encoding=UTF-8

[Kate Plugins]
katekonsoleplugin=true
kateprojectplugin=true

[MainWindow0]
MenuBar=Disabled
Kate-MDI-ToolView-output-Show-Button-In-Sidebar=false
Kate-MDI-ToolView-kateproject-Show-Button-In-Sidebar=true
State=AAAAhiddenToolbarBlob

[MainWindow0-ViewSpace 0]
Active View=file:///some/file.java
Count=2
Documents=\\0,\\1

[Open Documents]
Count=2

[Recent Files]
File1[$e]=/home/user/secret.sql
Name1[$e]=secret.sql
"""


class SeedSessionTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.user_data = root / "user"
        self.data_dir = root / "isolated"
        (self.user_data / "kate").mkdir(parents=True)
        (self.user_data / "kate" / "anonymous.katesession").write_text(SAMPLE)
        # redirect the module's source/destination at the seams
        self._orig = (kate.USER_DATA, kate.DATA_DIR)
        kate.USER_DATA = self.user_data
        kate.DATA_DIR = self.data_dir

    def tearDown(self):
        kate.USER_DATA, kate.DATA_DIR = self._orig
        self._tmp.cleanup()

    def _seed(self):
        kate._seed_session()
        return (self.data_dir / "kate" / "anonymous.katesession").read_text()

    def test_user_files_are_stripped(self):
        out = self._seed()
        self.assertNotIn("[Recent Files]", out)
        self.assertNotIn("secret.sql", out)
        self.assertNotIn("[Document 0]", out)
        self.assertNotIn("file:///some/file.java", out)

    def test_documents_are_zeroed(self):
        out = self._seed()
        self.assertIn("[Open Documents]\nCount=0", out)
        self.assertIn("Active View=\n", out)
        self.assertIn("Documents=\n", out)
        # the ViewSpace Count is reset to 0 too
        self.assertRegex(out, r"\[MainWindow0-ViewSpace 0\][\s\S]*?Count=0")

    def test_chrome_and_plugins_preserved(self):
        out = self._seed()
        self.assertIn("MenuBar=Disabled", out)
        self.assertIn("State=AAAAhiddenToolbarBlob", out)
        self.assertIn("kateprojectplugin=true", out)
        self.assertIn("Kate-MDI-ToolView-output-Show-Button-In-Sidebar=false", out)

    def test_project_button_is_forced_hidden(self):
        # even though the source session shows the button (=true), the seeded
        # session hides it for a wider editor (the lesson uses Ctrl+Alt+B instead)
        out = self._seed()
        self.assertIn("Kate-MDI-ToolView-kateproject-Show-Button-In-Sidebar=false", out)
        self.assertNotIn("Kate-MDI-ToolView-kateproject-Show-Button-In-Sidebar=true", out)

    def test_missing_source_is_a_noop(self):
        (self.user_data / "kate" / "anonymous.katesession").unlink()
        kate._seed_session()
        self.assertFalse((self.data_dir / "kate" / "anonymous.katesession").exists())


class CleanWorkspaceTest(unittest.TestCase):
    def test_removes_java_and_swaps_recursively_keeps_others(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "Main.java").write_text("x")
            (root / ".Main.java.kate-swp").write_text("s")
            sub = root / "pkg"
            sub.mkdir()
            (sub / "Dog.java").write_text("y")
            (sub / ".Dog.java.kate-swp").write_text("s")
            keep_yaml = root / "storyboard.yaml"
            keep_yaml.write_text("k")
            keep_cfg = root / ".kateconfig"
            keep_cfg.write_text("c")
            keep_proj = root / ".kateproject"
            keep_proj.write_text("{}")

            kate._clean_workspace(root)

            self.assertFalse((root / "Main.java").exists())
            self.assertFalse((root / ".Main.java.kate-swp").exists())
            self.assertFalse((sub / "Dog.java").exists())          # subfolder too
            self.assertFalse((sub / ".Dog.java.kate-swp").exists())
            self.assertTrue(keep_yaml.exists())                    # non-.java kept
            self.assertTrue(keep_cfg.exists())
            self.assertTrue(keep_proj.exists())                    # project file kept


class KateProjectTest(unittest.TestCase):
    def test_writes_valid_recursive_project(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            kate._write_kateproject(root)
            data = json.loads((root / ".kateproject").read_text())
            self.assertEqual(data["name"], root.name)
            self.assertEqual(data["files"], [{"directory": ".", "recursive": 1}])


if __name__ == "__main__":
    unittest.main()
