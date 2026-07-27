import unittest
from unittest import mock

from autotutorial import youtube


class CleanTest(unittest.TestCase):
    def test_strips_code_fence_and_trailing_newline(self):
        out = youtube._clean("```text\nTitle\n\nDesc #x\n\nk1, k2\n```")
        self.assertFalse(out.startswith("`"))
        self.assertFalse(out.rstrip().endswith("`"))
        self.assertTrue(out.endswith("\n"))
        self.assertEqual(out.splitlines()[0], "Title")


class GenerateTest(unittest.TestCase):
    def test_three_parts_separated_by_blank_lines(self):
        md = ("What is a Java Class\n"
              "\n"
              "A class is a blueprint that defines a type's data and behavior. "
              "Objects are instances of it.\n"
              "#java #oop #programming #classes\n"
              "\n"
              "java, class, object, oop, blueprint, instance, fields, methods")
        with mock.patch.object(youtube, "run_claude", return_value=md) as rc:
            out = youtube.generate("Java classes", effort="low")
        rc.assert_called_once()
        parts = out.strip().split("\n\n")
        self.assertEqual(len(parts), 3)                 # title / description / keywords
        self.assertEqual(parts[0], "What is a Java Class")
        self.assertIn("#", parts[1])                    # hashtags live in the description
        self.assertIn(",", parts[2])                    # keywords are comma-separated

    def test_language_is_passed_into_the_prompt(self):
        with mock.patch.object(youtube, "run_claude",
                               return_value="t\n\nd #x\n\nk1, k2") as rc:
            youtube.generate("topik", language="Indonesian", effort="low")
        prompt = rc.call_args[0][0]
        self.assertIn("Indonesian", prompt)


if __name__ == "__main__":
    unittest.main()
