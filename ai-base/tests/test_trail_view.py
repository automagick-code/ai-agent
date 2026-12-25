"""The Plan panel: the picture of a trail, his corrections, the routes."""
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from core import trail_view as tv
from core.app import App
from core.trail import Trail
from web.server import make_server


def made():
    t = Trail(lambda q, shape, system: {}, window=1000)
    t.said.append("Build me a timer. It should beep.")
    t.add("a timer", state="works", proof={"call": 3, "line": "OK 4 tests"}, result="works, shown by call 3")
    t.add("it beeps", state="a part is missing", done_when="a sound is heard")
    t.add("a stop button")
    return t


def trip(t, what="the tests won't start", parent=None, **more):
    t.faults[what] = {"times": 2, "first": 5, "keys": set()}
    return t.add(what, parent=parent, trip=True, state="open", fault=what, **more)


class ViewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.t = made()

    def rows(self, v):
        return [(r["what"], r["level"], r["state"]) for r in v["items"]]

    def show(self):
        return tv.shown(self.base, "c")

    def test_states_now_and_proof(self):
        v = tv.view(self.t, [{"role": "user", "content": "x" * 900}])
        json.dumps(v)
        self.assertEqual(self.rows(v), [("a timer", 0, "done"), ("it beeps", 0, "now"), ("a stop button", 0, "open")])
        self.assertEqual((v["done"], v["total"], v["now"], v["said"]), (1, 3, 2, ["Build me a timer. It should beep."]))
        self.assertIn("OK 4 tests", v["items"][0]["proof"])
        self.assertEqual(v["items"][1]["stands"], "a part is missing")
        self.assertTrue(0.3 < v["chat"]["part"] < 0.4)
        self.t.items[2]["state"] = "changed"
        self.assertEqual(tv.view(self.t)["items"][2]["state"], "changed, not shown yet")

    def test_taken_as_done_is_not_called_sure(self):
        self.t.items[0].update(state="taken as done", proof=None)
        row = tv.view(self.t)["items"][0]
        self.assertEqual((row["state"], row["sure"]), ("done", False))

    def test_side_trips_stand_below_what_they_interrupted_and_stay_there(self):
        a = trip(self.t)
        trip(self.t, "python is missing", a["id"])
        tv.publish(self.base, "c", self.t)
        v = self.show()
        self.assertEqual([(w, n) for w, n, _ in self.rows(v)], [("a timer", 0), ("it beeps", 0), ("the tests won't start", 1), ("python is missing", 2), ("a stop button", 0)])
        self.assertEqual([s["text"] for s in v["stack"]], ["Side trip: the tests won't start", "Side trip: python is missing"])
        self.assertEqual((v["now"], v["interrupted"]), (5, 2))
        self.assertEqual([r["waiting"] for r in v["items"]], [False, True, True, False, False])
        for i in self.t.items[3:]:
            i.update(state="closed", learnt="use py -3")
        self.t.items[1]["state"] = "works"
        tv.publish(self.base, "c", self.t)
        v = self.show()
        self.assertEqual([r["what"] for r in v["items"]][1:3], ["it beeps", "the tests won't start"])
        self.assertEqual((v["now"], v["stack"], v["learnt"]), (3, [], ["use py -3"]))

    def test_items_inside_items(self):
        self.t.add("the sound file", parent=2)
        v = tv.view(self.t)
        self.assertEqual(self.rows(v)[1:3], [("it beeps", 0, "a part is missing"), ("the sound file", 1, "now")])

    def test_look_and_clips(self):
        self.t.calls = 7
        self.t.event("look (before clipping): 1 a timer: works")
        self.t.event("CLIPPED the worker's chat: 900 -> 400 tokens")
        v = tv.view(self.t)
        self.assertEqual((v["last_look"], v["clips"]), ({"after": 7, "why": "before clipping", "text": "1 a timer: works"}, 1))

    def test_everything_done_and_empty(self):
        for i in self.t.items:
            i["state"] = "works"
        self.assertIsNone(tv.view(self.t)["now"])
        self.assertIsNone(self.show())
        tv.publish(self.base, "c", Trail(None))
        self.assertIsNone(self.show())
        tv.place(self.base, "c").write_text("{broken", encoding="utf-8")
        self.assertIsNone(self.show())

    def test_chat_ids_can_not_leave_the_folder(self):
        for bad in ("../../x", "a/b", "c:\\x", "", "x.fix"):
            self.assertEqual(tv.place(self.base, bad).parent, self.base / "config" / "trail")
            self.assertEqual(tv.place(self.base, bad).name.count("."), 1)

    def test_cut_off_run_does_not_run_for_ever(self):
        tv.publish(self.base, "c", self.t)
        self.assertTrue(self.show()["running"])
        v = tv.load(tv.place(self.base, "c"))
        tv.save(tv.place(self.base, "c"), dict(v, at=time.time() - tv.QUIET - 1))
        self.assertFalse(self.show()["running"])

    # ---------- corrections ----------
    def test_shown_at_once_and_the_same_after_pick_up(self):
        tv.publish(self.base, "c", self.t)
        tv.send_fix(self.base, "c", "done", 2)
        tv.send_fix(self.base, "c", "edit", 3, "a big stop button")
        added = tv.send_fix(self.base, "c", "add", what="a dark look")["items"][-1]
        tv.send_fix(self.base, "c", "edit", added["id"], "a very dark look")
        before = tv.send_fix(self.base, "c", "drop", 1)
        self.assertEqual((before["waiting"], before["now"]), (5, 3))
        self.assertEqual(self.t.items[1]["state"], "a part is missing")          # nobody has taken it up
        self.assertEqual(len(tv.pick_up(self.base, "c", self.t)), 5)
        after = self.show()
        self.assertEqual(self.rows(after), self.rows(before))
        self.assertEqual([r["result"] for r in after["items"]], [r["result"] for r in before["items"]])
        self.assertEqual((after["waiting"], tv.pick_up(self.base, "c", self.t)), (0, []))
        self.assertEqual([i["id"] for i in self.t.open()], [3, 4])
        self.assertIn("[dropped] a timer", self.t.card())

    def test_edit_opens_a_done_step_again_and_reopen(self):
        tv.apply_fixes(self.t, [{"do": "edit", "item": 1, "was": "a timer", "what": "an egg timer"}])
        self.assertEqual((self.t.items[0]["state"], self.t.items[0]["proof"]), ("not started", None))
        tv.apply_fixes(self.t, [{"do": "drop", "item": 3, "was": "a stop button"}, {"do": "reopen", "item": 3, "was": "a stop button"}])
        self.assertEqual(self.t.items[2]["state"], "not started")

    def test_a_correction_for_another_plan_is_left_alone(self):
        self.assertEqual(tv.apply_fixes(self.t, [{"do": "drop", "item": 1, "was": "bake bread"}, {"do": "drop", "item": 99, "was": "x"}, {"do": "burn", "item": 1, "was": "a timer"}]), [])
        self.assertEqual((self.t.items[0]["state"], self.t.events), ("works", []))

    def test_side_trip_ended_by_him(self):
        a = trip(self.t)
        trip(self.t, "python is missing", a["id"])
        tv.apply_fixes(self.t, [{"do": "drop", "item": a["id"], "was": a["what"]}])
        self.assertEqual((self.t.trips(), self.t.faults[a["what"]]["times"]), ([], 0))
        self.assertEqual(self.t.home([]), [])

    def test_bad_corrections(self):
        with self.assertRaisesRegex(ValueError, "no plan"):
            tv.send_fix(self.base, "c", "add", what="x")
        tv.publish(self.base, "c", self.t)
        for do, item, what in (("add", None, " "), ("edit", 1, ""), ("burn", 1, ""), ("drop", 77, ""), ("add", None, "x" * 2001)):
            with self.assertRaises(ValueError):
                tv.send_fix(self.base, "c", do, item, what)
        self.assertFalse(tv.fix_place(self.base, "c").exists())

    def test_two_at_the_same_moment(self):
        tv.publish(self.base, "c", self.t)
        ts = [threading.Thread(target=tv.send_fix, args=(self.base, "c", "add", None, f"s{n}")) for n in range(12)]
        for x in ts:
            x.start()
        tv.pick_up(self.base, "c", self.t)
        for x in ts:
            x.join()
        tv.pick_up(self.base, "c", self.t)
        self.assertEqual(sorted(i["what"] for i in self.t.items[3:]), sorted(f"s{n}" for n in range(12)))

    @unittest.skipIf(os.name == "nt", "needs a folder that can not be written")
    def test_publish_never_stops_the_work(self):
        (self.base / "config").write_text("a file where the folder should be")
        tv.publish(self.base, "c", self.t)

    def test_routes(self):
        app = App(self.base)
        srv = make_server(app)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        def call(path, body=None, token=app.token):
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=json.dumps(body).encode() if body else None, headers={"X-Token": token})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        self.assertEqual(call("/api/trail?chat=c"), (200, {"plan": None}))
        self.assertEqual(call("/api/trail?chat=c", token="no")[0], 401)
        tv.publish(app.base, "c", self.t)
        self.assertEqual(call("/api/trail?chat=c")[1]["plan"]["now"], 2)
        status, got = call("/api/trail", {"chat": "c", "do": "drop", "item": 2})
        self.assertEqual((status, got["plan"]["now"], got["plan"]["total"]), (200, 3, 2))
        self.assertEqual(call("/api/trail", {"chat": "c", "do": "drop", "item": 50})[0], 400)


if __name__ == "__main__":
    unittest.main()
