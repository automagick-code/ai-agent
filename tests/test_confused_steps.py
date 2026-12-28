"""What confused the model in the runs of 12-27 (docs/10-TESTING.md): the first small step that sounded like "only look", the parts of a big step cut again and again, Python given in the wrong place of a call."""
import tempfile
import unittest
from pathlib import Path

from core import desk_build, plan_change, plan_parts, stack


def card(title, **more):
    return {"card": "coding", "title": title, "blanks": {}, "done_when": "x", **more}


class Steps(unittest.TestCase):
    def test_the_first_small_step_says_make_it(self):
        first, second = plan_parts.parts("coding", "Rename client to member in the program. what: every file. Complete when: the tests pass")
        self.assertTrue(first.startswith(plan_parts.MAKE + " Rename client to member in the program."))
        self.assertNotIn("Complete when", first)
        self.assertTrue(second.startswith("Run it"))

    def test_closed_with_nothing_written_is_asked_once(self):
        s = stack.Stack()
        s.say("Rename it")
        s.tool("add_steps", {"steps": [{"what": "make the change"}, {"what": "run it"}]})
        s.here["makes"] = True
        step = s.number(s.here)
        got = s.finished({"step": step, "result": "Planned the rename", "found": "yes"})
        self.assertIn("nothing was written in this step yet", got)
        s.note({"name": "write_file", "arguments": "{}"}, "Saved.")
        self.assertNotIn("nothing was written", s.finished({"step": step, "result": "Renamed", "found": "yes"}))


class Cuts(unittest.TestCase):
    def test_the_parts_come_once_and_are_not_cut_again(self):
        plan = {"project": "p", "asked": [], "goals": [{"goal": "g", "covers": [], "cards": [card("Rename client to member everywhere", state="open")]}]}
        parts = [card("Rename client to member in file names and program code"), card("Rename client to member in data.json and printed output"), card("Fix the tests for the rename")]
        said = {"means": "too big", "changes": [{"do": "instead", "at": "1.1", "why": "too big", "cards": parts}, {"do": "new_goal", "at": "2", "goal": "data", "why": "a part", "cards": [card("Rename client to member in data.json and printed output")]}]}
        new, _ = plan_change.put_in(plan, said, True)
        self.assertEqual(len(new["goals"]), 1)
        self.assertEqual([c.get("sized") for c in new["goals"][0]["cards"]], [None, "cut", "cut", "cut"])
        again, _ = plan_change.put_in(new, {"means": "", "changes": [{"do": "add_after", "at": "1.4", "why": "x", "cards": [card("Fix the tests for the rename"), card("Write the README")]}]})
        self.assertEqual([c["title"] for c in again["goals"][0]["cards"]][-2:], ["Fix the tests for the rename", "Write the README"])


class Code(unittest.TestCase):
    def test_python_in_the_wrong_place(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "main.py").write_text("x = 1")
            code = lambda **a: desk_build.typed_code(a, d)
            self.assertEqual(code(what="python command", typed=["import sys", "print(1)"]), "import sys\nprint(1)")
            self.assertEqual(code(what="python file", target="c.py", args=["import importlib; print(2)"]), "import importlib; print(2)")
            self.assertEqual(code(what="python file", target='python -c "import sys; print(3)"'), "import sys; print(3)")
            for usual in ({"what": "python file", "target": "main.py", "args": ["import x"]}, {"what": "python file", "target": "gone.py"}, {"what": "command", "target": "dir"}, {"what": "program", "args": ["list"]}, {"what": "python file", "target": "main.py", "typed": ["yes"]}):
                self.assertEqual(desk_build.typed_code(usual, d), "", usual)
            with self.assertRaisesRegex(ValueError, "you have not written it"):
                desk_build.build("python file", "gone.py", [], d)


if __name__ == "__main__":
    unittest.main()
