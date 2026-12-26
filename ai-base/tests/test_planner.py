"""The planner in the real chat (core/planner.py), only while "Test run" is on: a plan, a gate, a change, a restart in the middle."""
import json
import unittest
from unittest import mock

from core import appdb, planner, projects
from tests import test_stack_chat as base

WISH = "look what is in the folder, then write a small report about it, and then make a plan for later"
PLAN = """1. Look what is in the folder. DONE WHEN: the files are named
2. INSTALL: pandoc, for the report. DONE WHEN: pandoc -v answers
3. Write report.md about the files. DONE WHEN: report.md is there
NOTE: small ones only."""
end = base.end


def nothing(**more):
    return {"means": "as planned", "wishes": [], "notes": [], "changes": [], **more}


class PlannerInTheChat(base.Chat):
    def setUp(self):
        super().setUp()
        self.agent["keep.trial"], self.asked, self.answers = True, [], {}

        def ask(port, system, text, shape=None, think=0, stop=None):
            self.asked.append(text)
            if shape is None:
                return {"text": PLAN if "capital" not in text else "NO PLAN", "think": "hm"}
            happened = text.split("WHAT HAPPENED")[1]
            return {"text": json.dumps(next((v for k, v in self.answers.items() if k in happened), nothing())), "think": "hm"}
        self.enterContext(mock.patch.object(planner, "ask", ask))
        self.enterContext(mock.patch.object(planner, "here", lambda n: r"C:\Tools\pandoc" if n == "pandoc" else ""))

    def test_a_plan_is_made_walked_and_changed(self):
        self.answers["Step 1.1 is finished"] = nothing(changes=[{"do": "add_after", "at": "1.1", "why": "a second folder was found", "cards": [{"card": "look", "title": "Look into docs", "blanks": {"what": "docs", "question": "what is in it"}, "done_when": "named"}]}])
        self.say(WISH, end("1.1", "a.py and docs"), end("1.2", "two texts"), ("run", {"what": "command", "target": "winget install JohnMacFarlane.Pandoc"}), end("1.3", "it is in C:\\Tools\\pandoc"),
                 ("write_file", {"path": "report.md", "content": "a.py"}), end("1.4", "report.md written"), end("0", "all there"), "Done, report.md is there.")
        first = self.sent[0][-1]["content"]
        self.assertIn("A plan is made for this", first)
        self.assertIn("Look what is in the folder", first)
        answers = " ".join(self.tools(self.sent[-1]))
        self.assertIn("Look into docs", answers)
        self.assertIn("pandoc is on this PC already", answers)
        self.assertTrue(any("Every step of the plan is done" in a for a in self.asked))
        self.assertEqual(self.plan()["done"], self.plan()["total"])
        self.assertIn("Done, report.md", self.told)

    def test_the_app_is_started_again_in_the_middle(self):
        self.say(WISH, end("1.1", "a.py"), "Shall I go on?")
        before = len(self.asked)
        self.say("yes, and also name the biggest file", end("1.2", "is there already"), "Shall I go on now?")
        self.assertIn("also name the biggest file", self.asked[before])
        self.assertTrue(any("Step 1.2 is finished" in a for a in self.asked[before:]))
        self.assertEqual(sum("THE PLAN AS IT STANDS" not in a for a in self.asked), 1)      # one plan, not two

    def test_a_test_run_is_no_work_on_the_agent(self):
        appdb.open_db(self.app.base)
        projects.find_or_make("agent", str(self.root))
        work = self.root / "trials" / "work"
        (work / "shop").mkdir(parents=True)
        self.assertEqual(projects.of_path(self.root / "a.py")["name"], "agent")
        self.assertIsNone(projects.of_path(work / "x.py"))
        projects.find_or_make("shop", str(work / "shop"))
        self.assertEqual(projects.of_path(work / "shop" / "x.py")["name"], "shop")

    def test_what_needs_no_plan(self):
        self.say("what is the capital of peru, and what is its plan for the river?", "Lima.")
        self.assertEqual(len(self.asked), 1)
        self.assertIsNone(self.plan())
        self.assertNotIn("A plan is made", self.sent[0][-1]["content"])

    def test_a_real_run_knows_nothing_of_it(self):
        self.agent["keep.trial"] = False
        self.say(WISH, "Here is the report.")
        self.assertEqual(self.asked, [])
        self.assertIsNone(self.plan())

    def test_when_a_plan_is_worth_it(self):
        for text, is_ in ((WISH, True), ("research what is good about ddr5 ram", False), ("fix the bug in a.py", False), ("make a plan for my holidays", True), ("hello", False),
                          ("copy my photos to D, sort them by year, throw out the doubles, then write me a list of what is there", True)):
            self.assertEqual(planner.wanted(text), is_, text)


for _name in [n for n in dir(base.Chat) if n.startswith("test_")]:      # only the helpers are inherited, not its tests
    setattr(PlannerInTheChat, _name, None)


if __name__ == "__main__":
    unittest.main()
