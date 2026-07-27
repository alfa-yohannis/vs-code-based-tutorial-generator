import unittest

from autotutorial.actions import (ExplorerAction, FindAction, OpenAction,
                                  ReplaceAction, RunAction, SayAction,
                                  TypeAction, build_action)
from autotutorial.config import Step
from tests.fakes import FakeBackend


class BuildActionTest(unittest.TestCase):
    def test_maps_kind_to_class(self):
        self.assertIsInstance(build_action(Step("say")), SayAction)
        self.assertIsInstance(build_action(Step("open", file="A.java")), OpenAction)
        self.assertIsInstance(build_action(Step("type", code="x")), TypeAction)
        self.assertIsInstance(build_action(Step("find", target="t")), FindAction)
        self.assertIsInstance(build_action(Step("replace")), ReplaceAction)
        self.assertIsInstance(build_action(Step("run", cmd="ls")), RunAction)
        self.assertIsInstance(build_action(Step("explorer")), ExplorerAction)

    def test_unknown_kind_raises(self):
        with self.assertRaises(ValueError):
            build_action(Step("nope"))


class DispatchTest(unittest.TestCase):
    """Each action drives the right backend primitives (Command -> backend)."""
    def test_type_dispatch(self):
        b = FakeBackend()
        a = build_action(Step("type", code="int x;"))
        a.prepare(b)
        a.perform(b, 3.0)
        self.assertEqual(b.calls, [("prepare_type",), ("do_type", "int x;", 3.0)])

    def test_find_dispatch(self):
        b = FakeBackend()
        a = build_action(Step("find", target="static"))
        a.prepare(b)
        a.perform(b, 1.0)
        self.assertEqual(b.calls, [("prepare_find",), ("do_find", "static")])

    def test_replace_dispatch(self):
        b = FakeBackend()
        a = build_action(Step("replace", find="a", replacement="b"))
        a.prepare(b)
        a.perform(b, 2.0)
        self.assertEqual(b.calls, [("prepare_replace",), ("do_replace", "a", "b", 2.0)])

    def test_run_dispatch(self):
        b = FakeBackend()
        a = build_action(Step("run", cmd="java Main"))
        a.prepare(b)
        a.perform(b, 2.0)
        self.assertEqual(b.calls, [("prepare_run",), ("do_run", "java Main")])

    def test_explorer_dispatch(self):
        b = FakeBackend()
        a = build_action(Step("explorer", say="the project"))
        a.prepare(b)
        a.perform(b, 2.0)
        self.assertEqual(b.calls, [("prepare_explorer",), ("do_explorer", 2.0)])

    def test_say_is_noop(self):
        b = FakeBackend()
        a = build_action(Step("say", say="hello"))
        a.prepare(b)
        a.perform(b, 2.0)
        self.assertEqual(b.calls, [])


class FileSwitchTest(unittest.TestCase):
    """A step's `file` switches the editor first, idempotently."""
    def test_open_switches_file(self):
        b = FakeBackend(primary_file="Main.java")
        a = build_action(Step("open", file="Animal.java"))
        a.prepare(b)
        a.perform(b, 1.0)
        self.assertEqual(b.calls, [("open_file", "Animal.java")])
        self.assertEqual(b.current_file, "Animal.java")

    def test_type_with_file_switches_then_types(self):
        b = FakeBackend(primary_file="Main.java")
        a = build_action(Step("type", code="class Animal {}", file="Animal.java"))
        a.prepare(b)
        a.perform(b, 2.0)
        self.assertEqual(b.calls, [("open_file", "Animal.java"),
                                   ("prepare_type",),
                                   ("do_type", "class Animal {}", 2.0)])

    def test_no_switch_when_already_on_file(self):
        b = FakeBackend(primary_file="Animal.java")
        build_action(Step("type", code="x", file="Animal.java")).prepare(b)
        self.assertEqual(b.calls, [("prepare_type",)])   # no open_file

    def test_blank_file_never_switches(self):
        b = FakeBackend(primary_file="Main.java")
        build_action(Step("type", code="x")).prepare(b)
        self.assertEqual(b.calls, [("prepare_type",)])


if __name__ == "__main__":
    unittest.main()
