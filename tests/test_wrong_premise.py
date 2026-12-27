"""A question that rests on a mistake: what the model, the planner and the closing of a step say about it. No model is asked."""
import tempfile
import unittest
from pathlib import Path

from core import plan_text, roles, stack, stack_check

ASKED = "In logs/use.csv one person used the program at night. Who was it? Write the name to night.txt"
FOUND = "Not one person: all four used it at night, 291 to 321 times each. That stands in night.txt."


class Words(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.file = self.base / "config" / "roles" / "Do it all.txt"
        roles.names(self.base)

    def again(self, text: str) -> str:
        self.file.write_text(text, encoding="utf-8")
        for _ in range(4):
            roles.names(self.base)
        return self.file.read_text(encoding="utf-8")

    def test_reading_the_prompt_never_changes_it(self):
        self.assertEqual(self.again(roles.SEED["Do it all"]), roles.SEED["Do it all"])

    def test_a_file_where_the_old_sentence_piled_up_is_mended(self):
        piled = roles.SEED["Do it all"].replace(roles.FACTS, " ".join([roles.OLD_FACTS] * 20))
        self.assertEqual(self.again(piled), roles.SEED["Do it all"])

    def test_every_older_file_gets_it_once_and_stays(self):
        for line in [f"- Report what you saw; {roles.LOOKED}", *roles.OLD_LINES]:
            first = self.again(f"mine\n{line}\nmine too\n")
            self.assertEqual(self.again(first), first, line[:60])
            self.assertLessEqual(first.count(roles.FACTS), 1)
        self.assertEqual(self.again(f"- Report what you saw; {roles.LOOKED}\n").count(roles.FACTS), 1)

    def test_his_own_line_stays(self):
        own = f"- {roles.LOOKED} And be kind.\n"
        self.assertEqual(self.again(own), own)

    def test_the_planner_does_not_ask_for_one_name(self):
        said = plan_text.system()
        self.assertIn('never "one name" or "one number"', said)
        self.assertIn("writes what was found, also when it is not what he expected", said)


class Closing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.checks = stack_check.Checks(self.root, lambda *a, **k: self.fail("nothing is run"))
        self.s = stack.Stack(check=self.checks.check)
        self.s.say(ASKED)

    def close(self, result: str) -> str:
        self.checks.begin(self.s.here)
        return self.s.tool("step_finished", {"step": self.s.number(self.s.here), "looked_for": "the one person", "result": result, "found": "yes"})

    def test_what_is_so_closes_the_steps(self):
        self.s.tool("add_steps", {"steps": ["Find the one person who used it at night", "Write the name to night.txt"]})
        find, write = self.s.kids(self.s.nodes[0])
        self.close(FOUND)
        (self.root / "night.txt").write_text("Not one person: all four.", encoding="utf-8")
        self.close(FOUND)
        self.assertEqual([find["state"], write["state"]], [stack.DONE, stack.DONE])
        self.assertIn("all four", write["result"])

    def test_the_file_is_still_wanted(self):
        self.s.tool("add_steps", {"steps": ["Write the name to night.txt", "b thing"]})
        self.assertIn("night.txt is not there", self.close(FOUND))

    def test_the_tool_says_that_this_is_a_yes(self):
        found = next(x for x in stack.specs() if x["function"]["name"] == "step_finished")["function"]["parameters"]["properties"]["found"]
        self.assertIn("otherwise than the step says", found["description"])


if __name__ == "__main__":
    unittest.main()
