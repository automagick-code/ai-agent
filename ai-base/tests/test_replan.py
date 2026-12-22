"""12-21: the model may say the whole plan is for another job (task logtimes was sorted as "draft a message"), and a request no job fits
gets a plan the app drives like the jobs."""
import unittest

from core.workplan import driver, jobs
from tests.test_driver import Drive


class Replan(Drive):
    picked = "answer"

    def ask(self, question, shape, system=""):
        props = shape.get("properties", {})
        if "job" in props and "enum" in props["job"]:
            self.asked.append(question)
            self.options = props["job"]["enum"]
            return {"job": self.picked}
        return super().ask(question, shape, system)

    def test_wrong_plan_is_sorted_again(self):
        msg = f"In {self.play}, draft a message for the team."
        self.assertEqual(jobs.classify(msg), "communicate")
        self.say(msg, [("stuck", {"why": "The user wants to know which class holds the books, not a message.", "wrong_plan": True})],
                 [("done", {"answer": "Shelf in store.py.", "items": [{"file": self.p("shelf", "store.py"), "line": 7, "what": "class Shelf"}]})],
                 [("done", {"answer": "Shelf holds them."})], "Shelf holds the books.")
        self.assertNotIn("communicate", self.options)
        steps = self.plan()
        self.assertEqual([(s["kind"], s["sure"] == "dropped") for s in steps],
                         [("find", True), ("decide", True), ("ask", True), ("find", False), ("understand", False)])
        self.assertTrue(all(s["done"] for s in steps))

    def test_only_once_and_not_after_edits(self):
        msg = f"In {self.play}, draft a message for the team."
        self.say(msg, [("stuck", {"why": "The plan does not match the request at all.", "wrong_plan": True})],
                 [("stuck", {"why": "This plan is for another job too, I think.", "wrong_plan": True})], "Which one do you want?")
        self.assertEqual(len([s for s in self.plan() if s["kind"] == "ask" and s["sure"] != "dropped"]), 1)

    def test_words_that_say_wrong_plan(self):
        for yes in ("The plan does not match the request", "wrong plan: the user wants code", "These steps are for a different task"):
            self.assertTrue(driver._WRONG_PLAN.search(yes), yes)
        for no in ("The file does not match the header", "I need the plan of the house", "The tests do not fit in one file"):
            self.assertFalse(driver._WRONG_PLAN.search(no), no)


class OwnPlan(Replan):
    picked = "none"

    def test_no_job_fits(self):
        msg = f"In {self.play}, make the shelf nicer to work with. Then write NOTES.md about it."
        jobs_classify, jobs.classify = jobs.classify, lambda m: ""
        self.steps = [("find", "Look at how the shelf is used"), ("change", "Make names clearer in shelf/store.py")]
        try:
            self.say(msg, "I will look.", "Looking.", "Still looking.")
        finally:
            jobs.classify = jobs_classify
        self.assertEqual([s["kind"] for s in self.plan()], ["find", "change", "check", "write"])
        self.assertIn("(the app does this)", self.note(0))
        self.assertIn("NOTES.md", self.plan()[-1]["title"])


if __name__ == "__main__":
    unittest.main()
