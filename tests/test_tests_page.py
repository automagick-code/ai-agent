"""The page Models, Tests (web/api_tests.py) and his own tests (core/short/own.py)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import shared_model
from core.short import bank, own, store, table
from web import api  # noqa: F401  (loads the web modules in the right order)
from web import api_bench, api_tests, idle_tests


class Page(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.addCleanup(lambda: own.sync(True))
        self.enterContext(mock.patch.object(shared_model, "folder", lambda: self.base / "shared"))
        self.enterContext(mock.patch.dict(api_bench._state, running=False, stop=False, part="", now="", done=0, total=0, folder="", error=""))
        self.app = NS(base=self.base, server=NS(status=lambda: {"state": "stopped"}), settings=NS(load=lambda: {"agent": {}}), get_scan=lambda: {"models": []})
        self.enterContext(mock.patch.object(idle_tests, "missing", lambda app: [("m::Q4", "speed", ""), ("m::Q4", "short", "plan")]))
        self.enterContext(mock.patch.object(idle_tests, "busy", lambda app: ""))

    def do(self, **body):
        return api_tests.post(self.app, {"body": body})

    def get(self, **query):
        return api_tests.get(self.app, {"query": {k: str(v) for k, v in query.items()}})

    def put(self, case, seed, answer, model="m::Q4"):
        q = bank.make(case, seed)
        said = {"text": answer if isinstance(answer, str) else json.dumps(answer), "calls": [], "seconds": 3, "tokens": 9, "cut": False}
        return store.keep({"key": model, "label": "Em"}, case, seed, 1, said, *bank.judge(q, said))

    def kind(self, d, id_):
        return next(k for k in d["kinds"] if k["id"] == id_)

    def test_his_own_kind_and_test_from_the_first_word_to_the_last(self):
        d = self.do(kind={"name": "My garden", "about": "Plants"})
        mine = next(k for k in d["kinds"] if k["own"])
        self.assertEqual((mine["name"], mine["cases"]), ("My garden", []))
        for bad in ({}, {"kind": mine["id"], "name": "a", "text": "b", "how": "number", "right": "many"}, {"kind": "sight", "name": "a", "text": "b", "how": "is", "right": "c"}, {"kind": mine["id"], "name": "a", "text": "", "how": "is", "right": "c"}):
            self.assertRaises(ValueError, self.do, test=bad)
        self.assertRaises(ValueError, self.do, kind={"name": "my Garden"})
        id_ = self.do(test={"kind": mine["id"], "name": "Tomatoes", "text": "When?", "how": "is", "right": "March"})["kept"]
        self.assertEqual([bank.judge(bank.make(id_, 1), {"text": t})[0] for t in ('{"answer": " march. "}', '{"answer": "May"}', "March")], [1, 0, 0])
        self.put(id_, 1, {"answer": "April"})
        got = self.get(case=id_)
        self.assertEqual((got["right"], got["answers"][0]["points"], got["answers"][0]["said"], got["seeds"]), ("answer: March", 0, "answer: April", 1))
        self.assertEqual(len(table.now().left("m::Q4", mine["id"])), 2)
        self.do(test={"id": id_, "kind": mine["id"], "name": "Tomatoes", "text": "When?", "how": "is", "right": "April"})      # only the right answer: the old answer is looked at again
        self.assertEqual(self.get(case=id_)["answers"][0]["points"], 1)
        self.do(test={"id": id_, "kind": mine["id"], "name": "Tomatoes", "text": "When is it?", "how": "is", "right": "April"})      # another question: it does not count any more
        self.assertEqual(self.get(case=id_)["answers"], [])
        other = self.do(test={"kind": "plan", "name": "Mine too", "text": "Say a and b", "how": "has", "right": "a\nBee"})["kept"]
        self.assertEqual([bank.judge(bank.make(other, 1), {"text": t})[0] for t in ("A, then bee", "a and bees")], [1, 0])
        d = self.do(drop=mine["id"])
        self.assertFalse([k for k in d["kinds"] if k["own"]])
        self.assertNotIn(id_, bank.all_())
        self.assertIn(other, [c["id"] for c in self.kind(d, "plan")["cases"]])
        self.assertRaises(ValueError, self.do, drop="plan.errands")
        self.do(drop=other)

    def test_switches_take_a_question_and_a_kind_out(self):
        all_ = len(table.now().left("m::Q4", "plan"))
        d = self.do(off="plan.errands")
        self.assertFalse(next(c for c in self.kind(d, "plan")["cases"] if c["id"] == "plan.errands")["on"])
        self.assertEqual(len(table.now().left("m::Q4", "plan")), all_ - store_rounds())
        self.do(on="plan.errands")
        self.assertEqual(len(table.now().left("m::Q4", "plan")), all_)
        self.assertFalse(self.kind(self.do(off="plan"), "plan")["on"])
        self.assertEqual((table.now().left("m::Q4", "plan"), table.now().active("plan")), ([], set()))
        self.assertTrue(self.kind(self.do(on="plan"), "plan")["on"])
        self.assertRaises(ValueError, self.do, off="nothing")

    def test_what_comes_next_and_every_question_can_be_read(self):
        d = self.get()
        self.assertEqual([(r["model"], r["what"]) for r in d["next"]], [("m::Q4", "Speed test"), ("m::Q4", "Planning")])
        self.assertEqual(d["waits"], "off")
        for id_ in bank.all_():
            got = self.get(case=id_, seed=2)
            self.assertTrue(got["right"] and (got["text"] or got["before"]), id_)
        self.put("screen.chosen_file", 1, {"name": "x"})
        self.assertEqual(self.get(case="screen.chosen_file")["picture"], "files-1")
        self.assertEqual(api_tests.picture(self.app, {"query": {"name": "files-1"}}).kind, "image/jpeg")
        self.assertRaises(ValueError, api_tests.picture, self.app, {"query": {"name": "../pages"}})
        self.assertRaises(ValueError, self.get, case="plan.nothing")


def store_rounds():
    from core.short import score
    return score.BASE


if __name__ == "__main__":
    unittest.main()
