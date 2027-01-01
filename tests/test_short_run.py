"""The short tests at work: asking (a pretend model server), keeping, going on where it stopped, giving way to him, which cases count, who is better, and what the rest of the app makes of it."""
import json
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import model_compare, model_roles, race, shared_model, switcher
from core.short import ask, bank, calib, report, score, store, table
from tests import short_sim
from tests.fake_short import Fake
from web import api  # noqa: F401  (loads the web modules in the right order)
from web import api_bench, api_short, bench_inbox, idle_tests, keep_testing, short_run

A, B, C = "maker/Ay-GGUF::Q4", "maker/Bee-GGUF::Q4", "maker/See-GGUF::Q3"


def row(model, case, seed, points, again=1, seconds=10.0):
    return {"at": 1, "model": model, "label": model.split("/")[1].split("-")[0], "quant": "Q4", "build": "b1", "case": case, "seed": seed, "try": again, "mark": bank.mark(case, seed), "points": points, "why": "", "answer": "{}", "calls": [], "seconds": seconds, "tokens": 100, "cut": False}


def rows(model, right, kinds=("plan",), seeds=(1, 2, 3), seconds=10.0):
    """right(case, seed) -> points"""
    return [row(model, c, s, float(right(c, s)), seconds=seconds) for k in kinds for c in bank.of(k) for s in seeds]


class Place(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.enterContext(mock.patch.object(shared_model, "folder", lambda: self.base / "shared"))
        self.enterContext(mock.patch.dict(shared_model._last, his=0.0, wants=0.0, on=False))


class Running(Place):
    def setUp(self):
        super().setUp()
        self.right = lambda case, seed: True
        self.fake = Fake(lambda c, s: self.right(c, s))
        self.addCleanup(self.fake.close)
        self.st = {"state": "ready", "key": A, "label": "Ay", "port": self.fake.port, "exe": "C:/x/runtime/llama.cpp-b12774/bin/llama-server.exe"}
        self.app = NS(base=self.base, server=NS(status=lambda: dict(self.st)), settings=NS(load=lambda: {"agent": {"idle.when": "away", "idle.busy": 100}}))
        self.enterContext(mock.patch.dict(api_bench._state, running=False, stop=False, part="", now="", done=0, total=0, folder="", error=""))
        self.out = self.base / "out"
        self.out.mkdir()
        self.enterContext(mock.patch.object(short_run, "sees", lambda app: self.eyes))

    eyes = True

    def go(self, *only, stop=lambda: False, **use):
        short_run.run(self.app, self.out, only, stop, use)
        return store.rows()

    def test_every_case_through_the_server(self):
        """Right answers come back right the whole way: messages, forms, tools, calls in pieces."""
        got = self.go(*[c for c in bank.all_() if not c.startswith("code.")], "code.places", seeds=1)
        self.assertEqual({r["case"] for r in got}, {c for c in bank.all_() if not c.startswith("code.") or c == "code.places"})
        self.assertEqual([r["case"] + r["why"] for r in got if r["points"] != 1], [])
        self.assertEqual((got[0]["model"], got[0]["quant"], got[0]["build"], got[0]["tokens"]), (A, "Q4", "llama.cpp-b12774", 120))
        body = next(b for b in self.fake.bodies if "tools" in b)
        self.assertTrue(body["reasoning_budget_tokens"] and body["max_tokens"] > body["reasoning_budget_tokens"] and "chat_template_kwargs" not in body)
        self.assertTrue(any(b["messages"][-1]["role"] == "tool" for b in self.fake.bodies))      # goes on after a tool's answer

    def test_wrong_answers_are_written_down_to_be_read(self):
        self.right = lambda case, seed: case != "plan.van"
        self.go("plan", seeds=1)
        text = (self.base / "logs" / "short_tests.md").read_text(encoding="utf-8")
        self.assertIn("## plan: 15 of 16 right; finished", text)
        for word in ("## plan.van, seed 1", "VERDICT: 0 points.", "QUESTION:\nA van takes at most", "ANSWER:", "RIGHT WOULD BE", "THE END OF ITS THINKING:\nLet me see."):
            self.assertIn(word, text)
        self.assertEqual(text.count("VERDICT"), 1)

    def test_broken_off_it_goes_on_with_what_is_missing(self):
        stop = lambda: len(self.fake.asked) >= 5      # noqa: E731
        self.go("rules", stop=stop)
        first = list(self.fake.asked)
        self.fake.asked.clear()
        self.go("rules")
        done = [(r["case"], r["seed"]) for r in store.rows()]
        self.assertEqual(len(done), 3 * len(bank.of("rules")))
        self.assertEqual(len(done), len(set(done)))
        self.assertFalse(set(first[:4]) & set(self.fake.asked))      # nothing that was answered is asked again
        self.fake.asked.clear()
        self.go("rules")
        self.assertEqual(self.fake.asked, [])

    def test_he_comes_back_in_the_middle_of_an_answer(self):
        self.fake.slow = .2
        here = {"at": 0.0}
        held = lambda app, by_hand: time.monotonic() < here["at"]      # noqa: E731

        def comes():
            time.sleep(.9)
            here["at"] = time.monotonic() + 1.2
            time.sleep(1)
            self.fake.slow = 0
        with mock.patch.object(short_run, "held", held), mock.patch.object(short_run, "REST", .1):
            threading.Thread(target=comes).start()
            self.go("write.shorter", by_hand=True, seeds=1)
        self.assertEqual(self.fake.asked, [("write.shorter", 1)] * 2)      # dropped, and asked again when he was gone
        self.assertEqual(len(store.rows()), 1)

    def test_when_he_counts_as_here(self):
        with mock.patch.object(short_run.turns, "line", lambda: ["chat7"]):
            self.assertTrue(short_run.held(self.app, True))
        with mock.patch.object(short_run.turns, "line", lambda: ["try3"]), mock.patch.object(short_run.quiet, "untouched", lambda: 5):
            self.assertFalse(short_run.held(self.app, True))         # he pressed the button himself: the mouse may move
            self.assertTrue(short_run.held(self.app, False))
        with mock.patch.object(short_run.quiet, "untouched", lambda: 5000):
            self.assertFalse(short_run.held(self.app, False))

    def test_another_model_or_a_server_that_refuses(self):
        self.right = lambda case, seed: None
        self.go("plan")
        self.assertEqual((len(self.fake.asked), store.rows()), (short_run.BAD, []))      # refused is not wrong
        self.assertIn("did not take 3 questions in a row", (self.out / "summary.md").read_text(encoding="utf-8"))
        self.right = lambda case, seed: self.st.update(key=B) or True
        self.go("plan")
        self.assertEqual([r["model"] for r in store.rows()], [A])
        self.assertIn("the model was changed", (self.out / "summary.md").read_text(encoding="utf-8"))

    def test_the_same_question_twice(self):
        n = []
        self.right = lambda case, seed: n.append(1) or len(n) % 2 == 1
        self.go("plan.van", seeds=2, again=2)
        c = table.now().cases["plan.van"]
        self.assertEqual((c["runs"], c["asked_twice"]), (4, 2))
        self.assertEqual(len(table.now().points[A]), 2)               # only the first answer counts for the score

    def test_an_endless_answer_is_cut(self):
        self.fake.slow = .05
        case = bank.CASES["write.shorter"]
        got = ask.one(self.fake.port, case, bank.make("write.shorter", 1), seconds=0)
        self.assertTrue(got["cut"])
        with self.assertRaises(ask.Dropped):
            ask.one(self.fake.port, case, bank.make("write.shorter", 1), lambda: True)

    def test_the_inbox_and_the_page(self):
        box = bench_inbox.folder(self.app)
        box.mkdir(parents=True)
        (box / "1.json").write_text(json.dumps({"do": "short", "kinds": ["plan.van", "tools.half_past"], "seeds": 2, "now": True}))
        with mock.patch.object(api_bench, "parts", lambda: {"short": {"run": short_run.run, "names": short_run.names(), "usual": list(bank.KINDS)}}), mock.patch("web.api_modelpics.refuse_while_busy", lambda app: None), mock.patch("web.api_speed.refuse_while_busy", lambda app: None), mock.patch("web.api_speed.busy", lambda app: False):
            self.assertEqual(bench_inbox.step(self.app), "short")
            self.wait()
            self.assertEqual(len(store.rows()), 4)
            self.assertIn("started: ", json.loads((box / "done" / "1.json").read_text())["outcome"])
            got = api_short.post(self.app, {"body": {"run": ["tools"]}})
            self.wait()
            self.assertEqual(len([r for r in store.rows() if r["case"].startswith("tools.")]), 3 * len(bank.of("tools")) )
            self.assertEqual(api_short.get(self.app, {})["left"]["tools"], 0)
            self.assertGreater(got["left"].get("plan", 1), 0)
            self.assertRaises(ValueError, api_short.post, self.app, {"body": {"back": "no such"}})
            (box / "2.json").write_text(json.dumps({"do": "short", "kinds": ["nonsense"]}))
            self.assertEqual(bench_inbox.step(self.app), "refused")
        with mock.patch("web.api_speed.busy", lambda app: False):
            (box / "3.json").write_text(json.dumps({"do": "short", "judge": True}))
            self.assertEqual(bench_inbox.step(self.app), "short")

    def wait(self):
        for _ in range(3000):
            if not api_bench._state["running"]:
                return
            time.sleep(.01)
        self.fail("it did not end")


class Kept(Place):
    def test_a_changed_question_does_not_count_any_more(self):
        store._add([row(A, "plan.van", 1, 1.0), {**row(A, "plan.van", 2, 1.0), "mark": "0"}, {**row(A, "plan.van", 3, 1.0), "case": "gone.case"}])
        self.assertEqual([(r["case"], r["seed"]) for r in store.rows()], [("plan.van", 1)])

    def test_another_file_under_the_same_name(self):
        store._add([row(A, "plan.van", 1, 1.0), row(B, "plan.van", 1, 0.0)])
        model_roles.instead(A, [r for r in model_roles.results() if r["model"] == B])      # web/model_renew.py: the tried file takes over the name
        self.assertEqual({r["model"]: r["points"] for r in store.rows()}, {A: 0.0, B: 0.0})
        model_roles.instead(B, [])
        self.assertEqual([r["model"] for r in store.rows()], [A])

    def test_judged_again_after_a_checker_was_mended(self):
        q = bank.make("rules.list_form", 1)
        store._add([{**row(A, "rules.list_form", 1, 0.0), "answer": q.good}, {**row(A, "rules.list_form", 2, 0.0), "answer": "no"}])
        self.assertEqual(store.judge_again(), 1)
        self.assertEqual({r["seed"]: r["points"] for r in store.rows()}, {1: 1.0, 2: 0.0})


class Sure(unittest.TestCase):
    def test_the_range(self):
        low, high = score.wilson(48, 48)
        self.assertTrue(.9 < low < .95 and high > .999)                 # all right is not "plus/minus nothing"
        low, high = score.wilson(24, 48)
        self.assertTrue(.35 < low < .37 and .63 < high < .65)

    def test_the_coins(self):
        self.assertEqual(score.by_chance([2, 2, 2]), .25)
        self.assertEqual(score.by_chance([]), 1)
        self.assertAlmostEqual(score.by_chance([2, 2, 2, 2, 2, -2]), 14 / 64)
        r = random.Random(1)                                          # against plain counting
        gaps = [r.randrange(-6, 7) for _ in range(9)]
        import itertools
        plain = sum(abs(sum(s * abs(g) for s, g in zip(signs, gaps))) >= abs(sum(gaps)) for signs in itertools.product((1, -1), repeat=9)) / 2 ** 9
        self.assertAlmostEqual(score.by_chance(gaps), plain)

    def test_equal_models_are_seldom_called_different_and_unlike_ones_are_found(self):
        same = short_sim.often(.7, .7, 16, 700)
        self.assertLess(same["first"] + same["second"], .05)
        far = short_sim.often(.8, .6, 16, 200)
        self.assertGreater(far["first"], .65)
        self.assertEqual(far["second"], 0)
        self.assertGreater(short_sim.often(.7, .6, 109, 60)["first"], .85)

    def test_too_little_is_not_compared(self):
        a = {(str(c), 1): 1.0 for c in range(16)}
        got = score.compare(a, {k: 0.0 for k in a}, {str(c) for c in range(16)})
        self.assertEqual((got["how"], got["enough"]), (0, False))


class Table(Place):
    def test_cases_that_say_nothing_are_put_aside_and_come_back(self):
        always, never = "plan.order_small", "plan.rota"
        did = [r for m in (A, B) for r in rows(m, lambda c, s: 1 if c == always else 0 if c == never else s % 2, seeds=range(1, 6))]
        t = table.Table(did)
        self.assertEqual({always: t.aside.get(always), never: t.aside.get(never)}, {always: "easy", never: "hard"})
        self.assertNotIn(always, t.active("plan"))
        left = t.left(C, "plan")                                      # a new model gets them once
        self.assertEqual([s for c, s, _t in left if c == always], [1])
        self.assertEqual([s for c, s, _t in left if c == "plan.van"], [1, 2, 3])
        back = table.Table([*did, row(C, always, 1, 0.0)])            # one gets it wrong: it says something after all
        self.assertIn(always, back.active("plan"))
        self.assertIn(always, table.Table(did, back=[always]).active("plan"))
        self.assertEqual(table.Table(did, off=["plan.van"]).left(C, "plan", 8)[0:0], [])
        self.assertNotIn("plan.van", {c for c, *_ in table.Table(did, off=["plan.van"]).left(C, "plan", 8)})
        self.assertEqual(calib.why_aside(table.Table(rows(A, lambda c, s: 1, seeds=range(1, 9))).cases[always]), "")      # one model alone says nothing about cases

    def test_a_coin_is_put_aside_but_not_what_separates(self):
        coin = [r for m in (A, B) for r in rows(m, lambda c, s: s % 2, seeds=range(1, 9))]
        self.assertEqual(table.Table(coin).aside["plan.van"], "coin")
        apart = [*rows(A, lambda c, s: s != 1, seeds=range(1, 9)), *rows(B, lambda c, s: s % 2, seeds=range(1, 9))]
        self.assertEqual(table.Table(apart).aside, {})

    def test_five_more_rounds_only_when_it_is_close(self):
        mine = rows(A, lambda c, s: 1)
        self.assertEqual(table.Table(mine).left(A, "plan"), [])       # alone: nothing to compare
        far = table.Table([*mine, *rows(B, lambda c, s: 0)])
        self.assertEqual((far.left(A, "plan"), far.left(B, "plan")), ([], []))
        good = set(bank.of("plan")[:13])
        close = table.Table([*mine, *rows(B, lambda c, s: c in good)])
        self.assertEqual({s for _c, s, _t in close.left(A, "plan")}, {4, 5, 6, 7, 8})
        self.assertEqual(len(close.left(B, "plan")), 5 * 16)
        all_ = table.Table([*rows(A, lambda c, s: 1, seeds=range(1, 9)), *rows(B, lambda c, s: c in good, seeds=range(1, 9))])
        self.assertEqual((all_.left(A, "plan"), all_.left(B, "plan")), ([], []))      # then it stops, whatever came out

    def test_the_sentences(self):
        say = lambda t: report.say(t, ["plan"], "planning", t.order("plan"))      # noqa: E731
        mine = rows(A, lambda c, s: c != "plan.rota")
        self.assertIn("Not enough runs yet to compare. Only Ay", say(table.Table(mine)))
        self.assertIn("Not enough runs yet", say(table.Table([*mine, *rows(B, lambda c, s: 1, seeds=(1,))])))
        self.assertIn("Ay is better at planning than Bee (94% against 0% on the same questions).", say(table.Table([*mine, *rows(B, lambda c, s: 0)])))
        self.assertIn("No real difference between Ay and Bee", say(table.Table([*mine, *rows(B, lambda c, s: c != "plan.rota", seconds=20)])))


class InTheApp(Place):
    """What else looks at the results: the choice of the model, the race, what may go, the tests while he is away."""

    def setUp(self):
        super().setUp()
        self.role = {r["id"]: r for r in model_roles.roles(self.base)}
        self.kinds = tuple(bank.KINDS)

    def test_the_roles(self):
        self.assertEqual(self.role["planning"]["tests"], [("short", "plan")])
        self.assertIn(("stack", "forty"), self.role["planning"]["long"])
        self.assertEqual(self.role["trouble"]["tests"], [("short", "trouble")])
        self.assertEqual({k for r in self.role.values() for k in r["short"]}, set(bank.KINDS))
        names = {k: v["names"] for k, v in api_bench.parts().items()}
        self.assertTrue(all(n in names[p] for r in self.role.values() for p, n in [*r["tests"], *r["long"]]))

    def order(self, id_="planning"):
        return next(r for r in model_roles.table(self.base) if r["id"] == id_)["models"]

    def test_the_best_for_a_kind_of_work(self):
        store._add([*rows(A, lambda c, s: 1), *rows(B, lambda c, s: s == 1, seconds=2)])
        got = self.order()
        self.assertEqual([(m["key"], m["over"]) for m in got], [(A, [B]), (B, [])])
        self.assertEqual((got[0]["right"], got[1]["right"]), (100, 33))
        self.assertTrue(model_roles.next_test(self.base, A, ["coding"]) == ("short", "code") and model_roles.next_test(self.base, A, ["planning"]) is None)

    def test_no_model_is_loaded_for_a_difference_that_is_not_shown(self):
        good = set(bank.of("facts")[:14])
        store._add([*rows(A, lambda c, s: 1, ("facts",)), *rows(B, lambda c, s: c in good, ("facts",))])
        now = {"key": B}
        app = NS(base=self.base, find_quant=lambda k: True, server=NS(status=lambda: now))
        self.assertEqual(switcher.best(app, "data"), "")
        store._add(rows(B, lambda c, s: 0, ("facts",)))
        self.assertEqual(switcher.best(app, "data"), A)

    def test_the_race(self):
        store._add([*rows(A, lambda c, s: 1, self.kinds), *rows(B, lambda c, s: s == 1, self.kinds)])
        c = race.compare(self.base, A, [B], {})
        self.assertTrue(c["keep"])
        self.assertEqual(len(c["better"]), 8)                         # seven kinds of work, and all together
        self.assertIn("Better at Coding: 100 % right instead of 33 %", race.words(c, str))
        self.assertIn("(48 questions, against", race.words(c, str))
        worse = race.compare(self.base, B, [A], {})
        self.assertFalse(worse["keep"])
        self.assertIn("far behind", race.lost_already(self.base, B, [A]))
        self.assertEqual(race.lost_already(self.base, A, [B]), "")

    def test_a_little_better_everywhere_shows_only_in_all_together(self):
        r = random.Random(5)
        store._add([*rows(A, lambda c, s: r.random() < .84, self.kinds), *rows(B, lambda c, s: r.random() < .66, self.kinds)])
        c = race.compare(self.base, A, [B], {})
        self.assertIn("all short tests together", [x["role"] for x in c["better"]])
        self.assertLess(len(c["better"]), 5)
        self.assertTrue(c["keep"])

    def test_not_shown_to_be_worse_is_not_enough_to_delete(self):
        good = set(bank.of("plan")[:13])
        store._add([*rows(A, lambda c, s: 1, self.kinds), *rows(B, lambda c, s: 0 if not c.startswith("plan") else 1, self.kinds)])
        ask_ = lambda: {x["key"]: x["advice"] for x in model_compare.table(self.base, [{"key": k, "talks": True, "sees": False} for k in (A, B)], {A: 30, B: 30}, "", str)}      # noqa: E731
        self.assertEqual(ask_(), {A: "keep", B: "go"})
        store._add(rows(A, lambda c, s: c in good))                    # now B looks better at planning: not proven, but it stays
        self.assertEqual(ask_()[B], "keep")

    def test_what_is_missing_while_he_is_away(self):
        app = NS(base=self.base, settings=NS(load=lambda: {"starred": A, "agent": {"models.idle": True}}), get_scan=lambda: {"models": [{"name": "Ay", "quants": [{"key": A, "quant": "Q4"}]}]})
        store._add(rows(A, lambda c, s: 1, ("plan", "facts")))
        with mock.patch("web.api_speed.tuner", lambda app: NS(table=NS(sessions=lambda: [{"quant": A, "state": "done"}]))):
            left = idle_tests.missing(app)
        self.assertEqual({x[:2] for x in left}, {(A, "short")})       # no long test is needed any more to choose a model
        self.assertEqual({x[2] for x in left}, set(bank.TEXT) - {"plan", "facts"})       # no eyes (mmproj): nothing with pictures

    def test_keep_testing_takes_them_first_but_not_for_ever(self):
        with mock.patch.dict(keep_testing._short, clear=True):
            got = [keep_testing._short_next(A) for _ in range(10)]
            self.assertEqual(got, [*(("short", k) for k in bank.KINDS), None, None])      # nothing came of them: the long tests go on
            store._add(rows(A, lambda c, s: 1, ("plan",), seeds=(1,)))
            self.assertEqual(keep_testing._short_next(A), ("short", "plan"))


if __name__ == "__main__":
    unittest.main()
