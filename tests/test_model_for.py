"""A model of its own for one timed job or one job flow (core/model_for.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import flows, model_for, switcher, timers
from web import api_jobs, api_timers

HOME, OTHER, THIRD = "a::Q4", "b::Q4", "c::Q4"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base, self.loaded, self.now, self.held = Path(tmp.name), [], HOME, []
        have = (HOME, OTHER, THIRD)
        self.app = NS(base=self.base, server=NS(status=lambda: {"state": "ready", "key": self.now, "label": self.now}), find_quant=lambda k: ({"name": k[0]}, {"quant": "Q4", "key": k}) if k in have else None,
                      get_scan=lambda: {"models": [{"name": k[0], "quants": [{"key": k, "quant": "Q4"}]} for k in have]})
        self.flow = self.base / "weekly report.md"
        self.flow.write_text("1. Do it.")
        for p in (mock.patch.object(flows, "_every", lambda b: [{"path": str(self.flow), "name": "weekly report", "project": "all projects", "folder": ""}]), mock.patch.object(switcher.turns, "line", lambda: self.held)):
            p.start()
            self.addCleanup(p.stop)

    def load(self, key):
        self.loaded.append(key)
        self.now = key

    def go(self, text, chat="c1", before=(), **more):
        given = model_for.Given(self.app, NS(trial=more.get("trial", False)), chat, [*before, {"role": "user", "content": text}], self.load, lambda s: None)
        self.said = list(given.before())
        at, self.given = self.now, given
        given.back()
        got, self.loaded = self.loaded, []
        return at, got


class Given(Base):
    def test_a_flow(self):
        self.assertEqual(self.go("do the flow weekly report"), (HOME, []))
        switcher.choose(self.base, "flow:weekly report", OTHER)
        self.assertEqual(self.go("do the flow weekly report"), (OTHER, [OTHER, HOME]))
        self.assertEqual(self.go("hello there"), (HOME, []))
        self.assertEqual(self.go("do the flow weekly report", trial=True), (HOME, []))
        before = [{"role": "user", "content": "do the flow weekly report"}, {"role": "assistant", "content": "Which week?"}]
        self.assertEqual(self.go("the last one", before=before), (HOME, []))
        with mock.patch.object(model_for.project_jobs, "has_job", lambda b, c: True):      # it is still open: his answer belongs to it
            self.assertEqual(self.go("the last one", before=before), (OTHER, [OTHER, HOME]))

    def test_a_job_comes_before_its_flow(self):
        e = timers.add(self.base, {"what": "look for deals", "every": "days", "time": "20:00", "workflow": str(self.flow)})
        chat = f"timer-{e['id']}-1"
        switcher.choose(self.base, "flow:weekly report", OTHER)
        self.assertEqual(self.go("x", chat), (OTHER, [OTHER, HOME]))
        timers.edit(self.base, e["id"], {"model": THIRD})
        self.assertEqual(self.go("x", chat), (THIRD, [THIRD, HOME]))
        timers.edit(self.base, e["id"], {"name": "Deals"})
        self.assertEqual(timers.rows(self.base)[0]["model"], THIRD)
        timers.edit(self.base, e["id"], {"model": HOME})
        self.assertEqual(self.go("x", chat), (HOME, []))
        self.assertTrue(self.given.on)                # nothing to load, and the roles change nothing either

    def test_when_it_can_not(self):
        for key, held, why in ((OTHER, ["c1", "c2"], "another chat works"), ("gone::Q4", [], "not on this PC")):
            switcher.choose(self.base, "flow:weekly report", key)
            self.held = held
            self.assertEqual(self.go("do the flow weekly report"), (HOME, []))
            self.assertIn(why, self.said[0]["detail"])

    def test_back_only_when_nothing_else_happened(self):
        switcher.choose(self.base, "flow:weekly report", OTHER)
        given = model_for.Given(self.app, NS(trial=False), "c1", [{"role": "user", "content": "do the flow weekly report"}], self.load, lambda s: None)
        list(given.before())
        self.held = ["c2"]
        self.assertFalse(given._home())               # another chat uses it now
        self.held = []
        self.assertTrue(given._home())
        self.assertEqual(self.now, HOME)
        list(given.before())
        self.now = THIRD                              # he loaded another one himself
        self.assertTrue(given._home())
        self.assertEqual(self.now, THIRD)

    def test_a_flow_with_another_name(self):
        switcher.choose(self.base, "flow:old", OTHER)
        flows._renamed(self.base, "old", "new")
        self.assertEqual(switcher.choices(self.base), {"flow:new": OTHER})
        flows._renamed(self.base, "new", "")
        self.assertEqual(switcher.choices(self.base), {})


class Pages(Base):
    def test_chosen_on_the_page(self):
        with mock.patch.object(api_jobs, "flows_get", lambda app, req: {}), mock.patch.object(api_jobs.appdb, "open_db"), mock.patch.object(api_timers.appdb, "open_db"), mock.patch.object(api_timers, "_view", lambda app: {}):
            post = lambda **m: api_jobs.flows_post(self.app, {"body": {"model": m}})      # noqa: E731
            post(name="weekly report", key=OTHER)
            self.assertEqual(switcher.choices(self.base), {"flow:weekly report": OTHER})
            self.assertRaises(ValueError, post, name="weekly report", key="gone::Q4")
            self.assertRaises(ValueError, post, name="nothing", key=OTHER)
            post(name="weekly report", key="")
            self.assertEqual(switcher.choices(self.base), {})
            e = timers.add(self.base, {"what": "x", "every": "days", "time": "20:00"})
            api_timers.post(self.app, {"body": {"edit": {"id": e["id"], "model": OTHER}}})
            self.assertRaises(ValueError, api_timers.post, self.app, {"body": {"edit": {"id": e["id"], "model": "gone::Q4"}}})
            self.assertEqual(timers.rows(self.base)[0]["model"], OTHER)
        self.assertEqual([m["key"] for m in api_timers.models_here(self.app)], [HOME, OTHER, THIRD])


if __name__ == "__main__":
    unittest.main()
