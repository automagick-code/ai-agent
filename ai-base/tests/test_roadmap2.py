"""Projects with a roadmap: made after a yes, "next step" is a job of its own, the app ticks it."""
import unittest

from core import roadmap
from tests.test_driver import Drive


class Words(unittest.TestCase):
    def test_what_is_meant(self):
        for text, want in (("Start a project: a reader app in C:/p", "start"), ("Let's make a new project for the garden", "start"), ("next step", "next"), ("do the next step of Garden", "next"),
                           ("continue the garden project", "next"), ("Where are we in Garden?", "where"), ("where are we?", "where"), ("add step to garden: buy seeds", "add"),
                           ("Create a project file for VS Code", ""), ("In C:/p/project, fix the tests", ""), ("What is next to the house?", ""), ("continue", "")):
            self.assertEqual(roadmap.wants(text), want, text)
        self.assertEqual(roadmap.named("next step of Garden"), "Garden")


class Project(Drive):
    def ask(self, question, shape, system=""):
        if "goal" in shape.get("properties", {}):
            self.asked.append(question)
            return self.plans.pop(0)
        return super().ask(question, shape, system)

    def test_from_the_wish_to_the_last_step(self):
        one = {"name": "Shelf", "goal": "The shelf works.", "folder": str(self.play), "steps": ["Fix the code so all tests pass, the tests fail"]}
        self.plans = [one, dict(one, steps=[*one["steps"], "Write docs/USE.md about the shelf"])]
        self.say(f"Start a project: get the shelf in {self.play} right.", "Here it is. Start it like this?")
        self.assertIn("THE DRAFT", self.note(-1))
        self.say("also a doc about it", "Now with a doc. Start it?")
        self.assertIn("also a doc about it", self.asked[-1])
        self.assertEqual(roadmap.with_steps(), [])
        self.say("yes", "Made.")
        project = roadmap.with_steps()[0]
        self.assertEqual([r["state"] for r in roadmap.steps_of(project["id"])], ["todo", "todo"])
        said = self.say("next step", [self.found()], self.fixes(), [("done", {"answer": "Fixed all four."})], "Fixed.")
        self.assertIn("Project Shelf: step 1 done. Next: 2.", said)
        self.assertIn("THIS JOB IS STEP 1", self.note(-1))
        self.assertEqual([r["state"] for r in roadmap.steps_of(project["id"])], ["done", "todo"])
        told = self.say("where are we in shelf?", "One of two done.")
        self.assertIn("[x] 1.", self.text(-1))
        self.assertIn("One of two", told)


if __name__ == "__main__":
    unittest.main()
