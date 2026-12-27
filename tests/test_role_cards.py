"""12-27 12:44 and 13:10: roles in one place, roles of his own, and what the Helper does in each case."""
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from core import flows, outside, outside_help, planner, role_cards as rc


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        (self.base / "config").mkdir()


class Cards(Base):
    def test_his_words_for_a_kind_of_work(self):
        rc.change(self.base, {"op": "told", "id": "coding", "text": "Keep my comments."})
        self.assertEqual(rc.for_step(self.base, "coding"), "Keep my comments.")
        self.assertIn("Keep my comments.", flows.for_kind(self.base, "coding"))
        self.assertEqual(rc.for_step(self.base, "write"), "")
        rc.change(self.base, {"op": "on", "id": "coding", "on": False})
        self.assertEqual(flows.for_kind(self.base, "coding"), "")
        rc.change(self.base, {"op": "on", "id": "coding", "on": True})
        self.assertIn("comments", flows.for_kind(self.base, "coding"))
        self.assertIn("Never more than five steps", planner.Planner(1, "/x", told="Never more than five steps").known)

    def role(self, **more):
        rc.change(self.base, {"op": "own", "role": {"name": "Proofreader", "prompt": "Only mend mistakes.", **more}})

    def test_when_a_role_of_his_own_counts(self):
        self.role(words="typos, proofread")
        for said, counts in (("as Proofreader: look at a.txt", True), ("ask the proofreader about it", True), ("Proofreader, look at a.txt", True), ("any typos in this?", True), ("I met a proofreader yesterday", False), ("look at a.txt", False), ("typosquatting", False)):
            self.assertEqual("Only mend mistakes." in rc.under(self.base, said), counts, said)
        one = rc.load(self.base)["own"][0]
        rc.change(self.base, {"op": "own", "role": {**one, "on": False}})
        self.assertEqual(rc.under(self.base, "as Proofreader: go"), "")
        rc.change(self.base, {"op": "own", "role": {**one, "always": True}})
        self.assertIn("Only mend", rc.under(self.base, "hello"))
        rc.change(self.base, {"op": "own", "role": {**one, "named": False, "words": "", "kinds": ["writing"]}})
        self.assertEqual((rc.under(self.base, "as Proofreader: go"), rc.for_step(self.base, "write")), ("", "Only mend mistakes."))
        with self.assertRaises(ValueError):
            self.role()                                # the name is taken
        with self.assertRaises(ValueError):
            rc.change(self.base, {"op": "own", "role": {"name": " "}})
        rc.change(self.base, {"op": "own_drop", "id": one["id"]})
        self.assertEqual(rc.load(self.base)["own"], [])

    def test_a_broken_file_is_the_usual(self):
        for text in ("nonsense", '{"own": 3, "told": [], "help": {"step": 5}, "off": "x", "tries": "9", "help_own": [1, {"when": ""}]}'):
            (self.base / "config" / "role_cards.json").write_text(text)
            now = rc.load(self.base)
            self.assertEqual((now["own"], now["help"]["step"]["do"], now["tries"], now["help_own"]), ([], "outside", 3, []))


class Help(Base):
    def helper(self):
        fit = types.SimpleNamespace(s=types.SimpleNamespace(here=None, over=False, held=lambda: False), loop=[])
        return outside_help.Helper(self.base, types.SimpleNamespace(opt=lambda i: None, chat_id="c"), fit, lambda: [None])

    def put(self, case, **more):
        rc.change(self.base, {"op": "help", "case": case, "put": more})

    def run_(self, gen):
        try:
            while True:
                next(gen)
        except StopIteration as end:
            return end.value

    def test_nothing_set_nothing_changes(self):
        h = self.helper()
        self.assertFalse(h.want("web_search kept failing", case="tool"))
        self.assertEqual(h.can(), {})

    def test_a_job_flow_for_a_case_once_at_a_step(self):
        with mock.patch.object(flows, "text", lambda base, name: f"FLOW {name}" if name == "restart it" else ""):
            self.put("tool", do="flow", flow="restart it")
            h = self.helper()
            self.assertFalse(h.want("x", case="step"))
            self.assertTrue(h.want("run_command kept failing: boom", case="tool", end=lambda: "END"))
            more, last = self.run_(h.due())
            self.assertIn("FLOW restart it", more)
            self.assertIn("boom", more)
            self.assertEqual(last, "")
            self.assertFalse(h.want("run_command kept failing: boom", case="tool"))      # not in circles
            self.put("tool", do="flow", flow="gone")
            self.assertFalse(self.helper().want("x", case="tool"))

    def test_a_case_of_his_own_counts_first(self):
        rc.change(self.base, {"op": "help_own", "rows": [{"when": "web_search, access denied", "do": "usual"}]})
        with mock.patch.object(flows, "text", lambda base, name: "FLOW"):
            self.put("tool", do="flow", flow="f")
            self.assertFalse(self.helper().want("web_search kept failing", case="tool"))
            self.assertFalse(self.helper().want("run kept failing: Access denied", case="tool"))
            self.assertTrue(self.helper().want("run kept failing: other", case="tool"))

    def test_one_contact_for_one_case(self):
        outside.change(self.base, {"op": "contact", "contact": {"name": "Big one", "kind": "way", "way": "open the page"}})
        who = outside.load(self.base)["contacts"][0]["id"]
        self.put("asks", do="outside", who=who)
        self.assertEqual(self.helper().can(), {})      # nothing may leave the PC yet
        outside.change(self.base, {"op": "project", "project": "all", "flag": "on", "on": True})
        h = self.helper()
        self.assertEqual(h.rows(h.can())[0]["contact"]["name"], "Big one")
        self.assertEqual(h.can(case="step"), {})       # the others ask the Helper's own list, and nobody is on it


if __name__ == "__main__":
    unittest.main()
