import unittest

from autotutorial import storyboard


class InferActionTest(unittest.TestCase):
    def test_explicit_action_wins(self):
        self.assertEqual(storyboard._infer_action({"action": "run", "code": "x"}), "run")

    def test_inferred_from_keys(self):
        self.assertEqual(storyboard._infer_action({"code": "x"}), "type")
        self.assertEqual(storyboard._infer_action({"highlight": "static"}), "find")
        self.assertEqual(storyboard._infer_action({"cmd": "ls"}), "run")
        self.assertEqual(storyboard._infer_action({"say": "hi"}), "say")


class ToStepTest(unittest.TestCase):
    def test_string_shorthand_is_say(self):
        s = storyboard._to_step("just narrate")
        self.assertEqual((s.kind, s.say), ("say", "just narrate"))

    def test_type_step(self):
        s = storyboard._to_step({"say": "n", "code": "int x = 1;"})
        self.assertEqual((s.kind, s.code), ("type", "int x = 1;"))

    def test_find_accepts_highlight_or_target(self):
        self.assertEqual(storyboard._to_step({"highlight": "static"}).target, "static")
        self.assertEqual(storyboard._to_step({"action": "find", "target": "void"}).target, "void")

    def test_replace_accepts_with_or_replacement(self):
        s = storyboard._to_step({"action": "replace", "find": "a", "with": "b"})
        self.assertEqual((s.kind, s.find, s.replacement), ("replace", "a", "b"))

    def test_run_accepts_cmd_or_run(self):
        self.assertEqual(storyboard._to_step({"cmd": "javac X.java"}).cmd, "javac X.java")
        self.assertEqual(storyboard._to_step({"action": "run", "run": "java X"}).cmd, "java X")

    def test_unknown_action_raises(self):
        with self.assertRaises(ValueError):
            storyboard._to_step({"action": "teleport"})

    def test_open_step(self):
        s = storyboard._to_step({"action": "open", "say": "new class", "file": "Animal.java"})
        self.assertEqual((s.kind, s.file), ("open", "Animal.java"))

    def test_file_only_infers_open(self):
        self.assertEqual(storyboard._infer_action({"file": "Animal.java"}), "open")

    def test_explorer_step(self):
        s = storyboard._to_step({"action": "explorer", "say": "the structure"})
        self.assertEqual((s.kind, s.say), ("explorer", "the structure"))

    def test_explorer_key_infers_explorer(self):
        self.assertEqual(storyboard._infer_action({"explorer": True}), "explorer")

    def test_file_is_carried_on_any_step(self):
        s = storyboard._to_step({"code": "x", "file": "Animal.java"})
        self.assertEqual((s.kind, s.file), ("type", "Animal.java"))


class LoadsYamlTest(unittest.TestCase):
    def test_parses_a_list_of_mixed_steps(self):
        text = (
            "- Intro line\n"
            "- say: We declare it.\n"
            "  code: 'public class Main {'\n"
            "- action: run\n"
            "  cmd: 'javac Main.java'\n"
        )
        steps = storyboard.loads_yaml(text)
        self.assertEqual([s.kind for s in steps], ["say", "type", "run"])

    def test_non_list_raises(self):
        with self.assertRaises(ValueError):
            storyboard.loads_yaml("just: a mapping")


class JsonToYamlRoundTripTest(unittest.TestCase):
    """Code (from JSON) with a dedenting closing brace round-trips through our
    YAML dumper and reloads — the case that broke hand-written block scalars."""
    def test_dump_and_reload(self):
        data = [
            {"say": "intro"},
            {"action": "type", "say": "build",
             "code": "    public static void main(String[] args) {\n    }\n}"},
        ]
        steps = storyboard.to_steps(data)
        self.assertEqual([s.kind for s in steps], ["say", "type"])
        yaml_text = storyboard.to_yaml(data)
        reloaded = storyboard.loads_yaml(yaml_text)        # must not raise
        self.assertEqual(reloaded[1].code, data[1]["code"])

    def test_multiline_code_uses_block_scalar(self):
        y = storyboard.to_yaml([{"action": "type", "say": "x", "code": "a\nb"}])
        self.assertIn("code: |", y)


if __name__ == "__main__":
    unittest.main()
