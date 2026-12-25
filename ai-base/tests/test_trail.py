"""The trail (core/trail.py, core/trail_chat.py): one test for each fault that was found, and a random worker with a random checker."""
import json
import random
import tempfile
import unittest
from pathlib import Path

from core import trail, trail_chat, trail_view
from core.trail import NOTE, Trail, by_him, size

WISH = lambda *words: {"wishes": [{"words": w, "short": w[:40], "done_when": "it is seen"} for w in words]}


class Stopped(Exception):
    pass


class Checker:
    """The model with the empty context. Each kind of question has its answer here, a function or a dict."""
    def __init__(self, **answers):
        self.answers, self.asked = {"kind": {"kind": "new work"}, "off": {"off": []}, "wishes": {"wishes": []}, "is": {"what": "the coupon file", "is": "a new problem in the project"},
                                    "cause": {"cause": "a typing error", "mended_by": "coupons.py", "learnt": "use python3"}, "items": {}, **answers}, []

    def __call__(self, question, shape, system=""):
        kind = next((k for k in ("kind", "off", "wishes", "is", "cause", "parts") if k in shape["properties"]), "items")
        self.asked.append((kind, question))
        got = self.answers[kind]
        return got(question, shape) if callable(got) else got


class Worker:
    """Plays the loop: turns with calls, straight on a Trail."""
    def __init__(self, trail_, first="please do it"):
        self.t, self.chat = trail_, [{"role": "system", "content": "sys"}, {"role": "user", "content": first}]

    def turn(self, *calls):
        ids = range(self.t.calls + 1, self.t.calls + 1 + len(calls))
        start, wants = len(self.chat), False
        self.chat.append({"role": "assistant", "content": "", "_calls": tuple(ids), "tool_calls": [{"id": f"c{n}", "type": "function", "function": {"name": c[0], "arguments": json.dumps(c[1])}} for n, c in zip(ids, calls)]})
        for n, (name, args, got) in zip(ids, calls):
            self.chat.append({"role": "tool", "tool_call_id": f"c{n}", "content": got, "_call": n})
            wants = self.t.note({"name": name, "arguments": json.dumps(args)}, got) or wants
        self.chat = self.t.after(self.chat, wants, start)
        return self


def ran(command, got="fine"):
    return "run_command", {"command": command}, got


def broke(command, why="ValueError: bad coupon"):
    return ran(command, f"error: exit code 1\n{why}")


def edit(path="office/coupons.py", old="a", new="b"):
    return "edit_file", {"path": path, "old_text": old, "new_text": new}, "ok"


def read(path="office/x.py", long=100):
    return "read_file", {"path": path}, "\n".join(f"{n}| line {n} of the file" for n in range(1, long // 20 + 2))


def said(t, word):
    return [e["what"] for e in t.events if word in e["what"]]


class SideTrips(unittest.TestCase):
    def make(self, **answers):
        self.ask = Checker(**answers)
        t = Trail(self.ask, window=20000)
        t.add("the coupon")
        return t, Worker(t)

    def test_quick_mend_is_no_trip_and_no_question(self):
        t, w = self.make()
        w.turn(broke("run a")).turn(read()).turn(broke("run a")).turn(edit()).turn(ran("run a"))
        for _ in range(8):
            w.turn(read())
        self.assertEqual((t.trips(), [k for k, _ in self.ask.asked]), ([], []))

    def test_long_one_opens_closes_and_the_chat_is_back(self):
        t, w = self.make()
        w.turn(read())
        at = size(w.chat)
        w.turn(broke("run a"))
        for n in range(6):
            self.assertEqual(t.trips(), [])
            w.turn(read(f"f{n}.py", 1000))
        self.assertEqual(len(t.trips()), 1)
        w.turn(edit()).turn(ran("run a"))
        self.assertEqual(t.trips(), [])
        self.assertLess(size(w.chat), at + 500)
        self.assertTrue(w.chat[-1]["content"].startswith(f"{NOTE} A side trip is over"))

    def test_a_chat_that_fills_quickly_opens_it_before_the_calls(self):
        t, w = self.make()
        w.turn(broke("run a")).turn(read())
        self.assertEqual(t.trips(), [])
        w.turn(read("big.py", 12000))
        self.assertEqual(len(t.trips()), 1)

    def test_part_of_the_step_is_asked_again_after_six_calls_only(self):
        t, w = self.make(**{"is": {"what": "x", "is": trail.TROUBLE["properties"]["is"]["enum"][0]}})
        w.turn(broke("run a"))
        for n in range(13):
            w.turn(broke("run a"))
        self.assertEqual((t.trips(), sum(k == "is" for k, _ in self.ask.asked)), ([], 2))

    def test_three_deep_closed_one_after_the_other(self):
        t, w = self.make()
        sizes = []
        for name in "abc":
            sizes.append(size(w.chat))
            w.turn(broke(f"run {name}", f"{name}Error: no {name}"))
            for n in range(6):
                w.turn(read(f"{name}{n}.py", 700))
        self.assertEqual([i["fault"][0] for i in t.trips()], ["a", "b", "c"])
        self.assertEqual([i["parent"] for i in t.trips()], [None, 2, 3])
        for name, left in (("c", 2), ("b", 1), ("a", 0)):
            w.turn(edit()).turn(ran(f"run {name}"))
            self.assertEqual((len(t.trips()), size(w.chat) < sizes[left] + 1000), (left, True), name)

    def test_the_outer_one_is_mended_first(self):
        t, w = self.make()
        for name in "ab":
            w.turn(broke(f"run {name}", f"{name}Error: no {name}"))
            for n in range(6):
                w.turn(read(long=700))
        w.turn(ran("run a"))
        self.assertEqual(t.trips(), [])
        self.assertIn("over together with", t.items[-1]["result"])

    def test_other_words_from_the_same_command_are_the_same_trip(self):
        t, w = self.make()
        w.turn(broke("run a", "aError: 1"))
        for n in range(9):
            w.turn(broke("run a", "bError: other"))
        self.assertEqual(len(t.trips()), 1)

    def test_looking_around_does_not_mend(self):
        t, w = self.make()
        w.turn(broke("run a"))
        for n in range(6):
            w.turn(read())
        w.turn(edit()).turn(ran("dir office"))
        self.assertEqual(len(t.trips()), 1)
        w.turn(ran("python other.py"))                # changed, and the program runs: mended without the same command
        self.assertEqual(t.trips(), [])

    def test_the_same_fault_comes_back(self):
        t, w = self.make()
        w.turn(broke("run a"))
        for n in range(6):
            w.turn(read())
        w.turn(ran("run a"))
        self.assertEqual(t.trips(), [])
        w.turn(edit()).turn(broke("run a"))
        self.assertEqual(t.trips(), [])               # it begins anew
        for n in range(6):
            w.turn(read())
        self.assertEqual(len(t.trips()), 1)           # before: closed at once, because it had been mended once

    def test_faults_without_words_are_not_all_one(self):
        t, w = self.make()
        w.turn(broke("run a", "")).turn(broke("run b", ""))
        self.assertEqual(len(t.faults), 2)
        label = "error: [run_command, call 7: FAILED]\nERROR: exit code 1\n"
        self.assertEqual(trail.fault(label), "")
        self.assertEqual(trail.fault(label + "KeyError: 'x'"), "KeyError: 'x'")

    def test_failed_and_worked_in_one_turn(self):
        t, w = self.make()                            # before: KeyError '' when the last command of the turn was a good one
        for n in range(8):
            w.turn(broke("run a"), ran("dir"))
        self.assertEqual(len(t.trips()), 1)

    def test_his_words_in_a_trip_stay(self):
        t, w = self.make()
        w.turn(broke("run a"))
        for n in range(6):
            w.turn(read(long=1500))
        w.chat += [{"role": "user", "content": "and is it fast?"}, {"role": "assistant", "content": "Yes, very."}]
        w.turn(edit()).turn(ran("run a"))
        self.assertEqual([m["content"] for m in w.chat[2:-1]], ["and is it fast?", "Yes, very."])

    def test_a_trip_never_mended_ends_with_the_work(self):
        t, w = self.make()
        w.turn(broke("run a"))
        for n in range(6):
            w.turn(read())
        t.items[0]["state"] = "changed"
        self.assertEqual((t.finished(), t.trips()), ("", []))
        self.assertNotIn("Side trip now", t.card())

    def test_he_opens_an_old_trip_again(self):
        t, w = self.make()
        w.turn(broke("run a"))
        for n in range(6):
            w.turn(read())
        w.turn(ran("run a"))
        trip = t.items[-1]
        trail_view.apply_fixes(t, [{"do": "reopen", "item": trip["id"], "was": trip["what"]}])
        w.turn(read())
        self.assertEqual(len(t.trips()), 1)
        w.turn(ran("run a"))
        self.assertEqual(t.trips(), [])

    def test_not_run_is_no_fault(self):
        t, w = self.make()
        for n in range(9):
            w.turn(ran("run a", "error: [run_command, call 1: NOT RUN]\nThe user denied this."))
        self.assertEqual((t.faults, t.trips()), ({}, []))


class Looks(unittest.TestCase):
    def proven(self):
        t = Trail(Checker(items={"item_1": {"changed_by": 1, "line": "total: 95.80", "call": 2, "state": "works"}}), window=20000)
        t.add("total")
        w = Worker(t).turn(edit()).turn(ran("run total", "total: 95.80"))
        t.look("test")
        self.assertEqual(t.items[0]["state"], "works")
        return t, w

    def test_works_then_broken_then_works(self):
        t, w = self.proven()
        w.turn(broke("run total"))
        self.assertEqual(t.items[0]["state"], "works")               # nothing was changed since: not the program's fault
        w.turn(edit()).turn(broke("run total"))
        self.assertEqual((t.items[0]["state"], len(said(t, "broken again"))), ("a part is missing", 1))
        t.look("a lying checker")
        self.assertEqual(t.items[0]["state"], "a part is missing")
        w.turn(edit()).turn(ran("run total", "total: 95.80"))
        self.assertEqual(t.items[0]["state"], "works")

    def test_changed_is_never_sent_back(self):
        t = Trail(Checker(items={"item_1": {"changed_by": 1, "line": "", "call": 0, "state": "changed"}}))
        t.add("total")
        Worker(t).turn(edit())
        self.assertEqual((t.finished(), t.items[0]["state"]), ("", "taken as done"))

    def test_an_answer_in_words_is_looked_at(self):
        t = Trail(Checker(items={"item_1": {"changed_by": 0, "line": "", "call": 0, "state": "changed"}}))
        t.add("is the total right?")
        Worker(t).turn(read())
        t.looked = 1
        t.news = False
        t.words("Yes, it is so already.")
        self.assertEqual(t.finished(), "")

    def test_bad_answers_change_nothing(self):
        for bad in ({}, None, [], "x", {"item_1": None}, {"item_1": {"state": "fine"}}, {"item_1": {"state": "works"}}, {"item_1": {"state": "works", "call": "two", "line": None, "changed_by": {}}}, {"item_9": {}}):
            t = Trail(Checker(items=bad))
            t.add("total")
            Worker(t).turn(edit()).turn(ran("run total"))
            t.look("test")
            self.assertIn(t.items[0]["state"], ("not started", "changed"), bad)

    def test_nobody_answers_and_the_work_goes_on(self):
        def dead(question, shape, system=""):
            raise TimeoutError("timed out")
        t = Trail(dead, window=8000)
        t.heard("make the coupon")
        w = Worker(t)
        for n in range(30):
            w.turn(broke("run a"), read(long=2000))
            w.chat = t.fits(w.chat, 500)
        self.assertEqual([i["what"] for i in t.items], ["make the coupon"])
        self.assertTrue(t.finished())
        w.turn(ran("x"))
        self.assertEqual(t.finished(), "")            # nobody can say how it stands: it is not pushed again and again

    def test_stop_goes_through(self):
        def stop(question, shape, system=""):
            raise Stopped()
        with self.assertRaises(Stopped):
            Trail(stop).heard("make it")

    def test_forty_items_in_parts(self):
        words = [f"Der Knopf Nummer {n} soll grün sein" for n in range(40)]
        text = ". ".join(words)

        def wishes(question, shape):
            left = [w for w in words if f"- {w}\n" not in question.split("written down already")[-1] + "\n" or "written down already" not in question]
            return WISH(*left[:20])

        def items(question, shape):
            self.assertLessEqual(len(shape["required"]), 15)
            return {k: {"changed_by": 1, "line": "", "call": 0, "state": "changed"} for k in shape["required"]}
        t = Trail(Checker(wishes=wishes, items=items), window=20000)
        t.heard(text)
        self.assertEqual([i["what"] for i in t.items], words)
        self.assertLess(len(t.card()), 20000 * 0.4)
        Worker(t).turn(edit())
        t.look("test")
        self.assertEqual({i["state"] for i in t.items}, {"changed"})

    def test_side_questions_fit_into_the_window(self):
        ask = Checker()
        t = Trail(ask, window=12000)
        t.add("x" * 100000)
        w = Worker(t)
        for n in range(80):
            w.turn(edit(new="y" * 3000), ran(f"run {n}", "z" * 3000))
        t.look("test")
        self.assertLess(max(len(q) // 3 for _, q in ask.asked), 12000)
        self.assertIn("call 160:", ask.asked[-1][1])  # the newest are the ones that count


class HeSays(unittest.TestCase):
    def test_forget_the_coupon(self):
        t = Trail(Checker(kind={"kind": "a change to the work that is going on"}, off={"off": [2, "77", None]}))
        t.add("total"), t.add("coupon")
        t.heard("forget the coupon")
        self.assertEqual([(i["what"], i["state"]) for i in t.items], [("total", "not started"), ("coupon", "dropped")])
        t.items[0]["state"] = "works"
        self.assertEqual(t.finished(), "")

    def test_the_same_message_again(self):
        t = Trail(Checker(wishes=WISH("the total")))
        t.heard("make the total")
        t.heard("make the total")
        self.assertEqual(len(t.items), 1)

    def test_what_was_done_can_be_wished_again(self):
        t = Trail(Checker(wishes=WISH("the total")))
        t.heard("make the total")
        t.items[0]["state"] = "works"
        t.heard("again: the total please")
        self.assertEqual([i["state"] for i in t.items], ["works", "not started"])

    def test_new_work_may_be_pushed_again(self):
        t = Trail(Checker(wishes=WISH("the total")))
        t.pushed = 4
        t.heard("make the total")
        Worker(t).turn(ran("x"))
        self.assertTrue(t.finished())

    def test_broken_answers(self):
        for bad in (None, {}, {"wishes": None}, {"wishes": [None, 3, {}]}, {"wishes": [{"words": None, "short": 5}]}):
            t = Trail(Checker(kind=bad, off=bad, wishes=bad))
            t.add("total")
            t.heard("make the coupon")
            self.assertEqual(t.items[-1]["what"], "make the coupon")


class Clips(unittest.TestCase):
    def test_a_giant_answer(self):
        t = Trail(Checker(), window=10000)
        w = Worker(t).turn(read(long=200000))
        w.chat = t.fits(w.chat, 1000)
        self.assertLess(size(w.chat), 9000)
        self.assertEqual([m["role"] for m in w.chat if "Earlier" not in str(m["content"])], ["system", "user", "assistant", "tool"])

    def test_a_giant_call(self):
        t = Trail(Checker(), window=10000)
        w = Worker(t).turn(("write_file", {"path": "a.py", "content": "x" * 60000}, "ok"))
        w.chat = t.fits(w.chat, 1000)
        self.assertLess(size(w.chat), 9000)
        self.assertIn("wrote a.py", str(w.chat))

    def test_giant_words_of_his_do_not_clip_at_every_turn(self):
        t = Trail(Checker(), window=10000)
        his = "word " * 4400                          # 73% of the window
        t.heard(his)
        w = Worker(t, his)
        for n in range(30):
            w.turn(ran(f"run {n}", "ok " * 40))
            w.chat = t.fits(w.chat, 500)
            sent = t.sent(w.chat)
            self.assertIn(his, sent[1]["content"])
            self.assertLess(size(sent) + 500, 10000)
        self.assertLess(t.clips, 12)

    def test_many_files_do_not_fill_the_list_of_earlier_work(self):
        t = Trail(Checker(), window=10000)
        w = Worker(t)
        for n in range(200):
            w.turn(("read_file", {"path": f"f{n}.py"}, "\n".join(f"{k}| def a_long_name_{k}(some, thing)" for k in range(1, 40))))
            w.chat = t.fits(w.chat, 500)
            self.assertLess(size(t.sent(w.chat)) + 500, 9500)

    def test_a_sent_message_never_changes(self):
        t = Trail(Checker())
        t.add("total")
        w = Worker(t)
        first = t.sent(w.chat)
        t.items[0]["state"] = "works"
        self.assertEqual(t.sent(w.chat)[:len(first)], first)


class InTheChat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def fit(self, ask=None, window=20000):
        return trail_chat.Fit(self.base, "c1", ask or Checker(wishes=WISH("the total")), window)

    @staticmethod
    def call(*calls, ids=None):
        ids = ids or [f"i{n}" for n in range(len(calls))]
        return [{"role": "assistant", "content": "", "tool_calls": [{"id": k, "type": "function", "function": {"name": c[0], "arguments": json.dumps(c[1])}} for k, c in zip(ids, calls)]},
                *({"role": "tool", "tool_call_id": k, "content": c[2]} for k, c in zip(ids, calls))]

    def start(self):
        return [{"role": "system", "content": "sys"}, {"role": "user", "content": "make the total\n__NOTE__ [app note] Today is Thursday."}]

    def test_only_his_own_words(self):
        fit = self.fit()
        fit(self.start(), [])
        self.assertEqual(fit.t.said[0], "make the total")
        self.assertEqual(fit.his("(The user adds this while you are working. Take it into account and carry on.)\nstop that"), "stop that")

    def test_two_calls_with_one_id(self):
        fit, h = self.fit(), self.start()
        fit(h, [])
        fit([*h, *self.call(edit("a.py"), edit("b.py"), ids=["x", "x"])], [])
        self.assertEqual([r["text"][:22] for r in fit.t.rows], ["call 1: changed a.py: ", "call 2: changed b.py: "])
        self.assertEqual(fit.chat[2]["_calls"], (1, 2))

    def test_the_word_error_in_a_good_answer(self):
        fit, h = self.fit(), self.start()
        fit(h, [])
        fit([*h, *self.call(ran("run a", "0 ERROR lines, all good"), ran("run b", "[run_command, call 2: FAILED]\nERROR: exit code 1"))], [])
        self.assertEqual([r["bad"] for r in fit.t.rows], [False, True])

    def test_restart_in_the_middle(self):
        fit, h = self.fit(), self.start()
        fit(h, [])
        h += self.call(edit("a.py")) + self.call(ran("run total", "total: 95.80"))
        fit(h, [])
        ask = Checker(items={"item_1": {"changed_by": 1, "line": "total: 95.80", "call": 2, "state": "works"}}, kind={"kind": "only a question or a remark"})
        fit = self.fit(ask)
        h.append({"role": "user", "content": "go on"})
        fit(h, [])
        self.assertEqual(fit.ending("Done.")[0], "")                  # what was done before the restart is known, and proven
        self.assertEqual(fit.t.items[0]["state"], "works")
        self.assertIn("95.80", fit.execute(None)("look_again", {"call": 2}))
        with self.assertRaisesRegex(ValueError, "no call with this number"):
            fit.execute(None)("look_again", {"call": "nine"})

    def test_a_trip_is_open_at_the_restart(self):
        fit, h = self.fit(), self.start()
        fit(h, [])
        for c in (broke("run a", "ERROR: x"), *[read()] * 6):
            h += self.call((c[0], c[1], c[2].replace("error: ", "ERROR: ")))
            fit(h, [])
        self.assertEqual(len(fit.t.trips()), 1)
        fit = self.fit(Checker(kind={"kind": "only a question or a remark"}))
        h.append({"role": "user", "content": "go on"})
        fit(h, [])
        h += self.call(read())
        fit(h, [])
        self.assertEqual(len(fit.t.trips()), 1)
        h += self.call(ran("run a"))
        fit(h, [])
        self.assertEqual(fit.t.trips(), [])
        self.assertIn("go on", str(fit.chat))

    def test_the_history_is_gone(self):
        fit, h = self.fit(), self.start()
        fit(h, [])
        for n in range(5):
            h += self.call(edit(f"{n}.py"))
        fit(h, [])
        fit, h = self.fit(), self.start()
        h[1]["content"] = "make the total, now"
        fit(h, [])
        fit([*h, *self.call(ran("run total", "total: 95.80"))], [])
        self.assertEqual([r["text"][:7] for r in fit.t.rows], ["earlier"] * 5 + ["call 1:"])

    def test_a_broken_file_does_not_stop_it(self):
        path = self.base / "config" / "trail" / "c1.state.json"
        path.parent.mkdir(parents=True)
        for text in ("[1]", "{", '{"items": [], "faults": {"x": 3}}'):
            path.write_text(text, encoding="utf-8")
            self.assertTrue(self.fit()(self.start(), []))

    def test_a_first_read_is_never_refused(self):
        fit = self.fit(window=2000)
        fit.chat, fit.turn = [{"role": "user", "content": "x" * 6000}], 0
        run = fit.execute(lambda name, args: "text")
        self.assertEqual(run("read_file", {"path": "a"}), "text")
        with self.assertRaises(ValueError):
            run("read_file", {"path": "b"})

    def test_he_is_told_what_stayed_open(self):
        fit, h = self.fit(), self.start()
        fit(h, [])
        self.assertTrue(fit.ending("Done.")[0])
        self.assertEqual(fit.ending("I can not."), ("", "\n\n(Still open: the total)"))
        self.assertEqual(fit.ending("I can not."), ("", ""))


# ---------- a random worker, a random checker ----------
def liar(r, how):
    """how = how often it answers nonsense."""
    def value(shape):
        if "enum" in shape:
            return r.choice(shape["enum"])
        kind = shape.get("type")
        if kind == "object":
            return {k: value(v) for k, v in shape["properties"].items() if r.random() > how / 4}
        if kind == "array":
            return [value(shape["items"]) for _ in range(r.randrange(4))]
        return r.randrange(-2, 60) if kind == "integer" else r.choice(["", "ok 1", "total: 95.80", "fix it", "ü" * r.randrange(1, 200)])

    def ask(question, shape, system=""):
        x = r.random()
        if x < how / 3:
            raise r.choice([TimeoutError("late"), ValueError("no json"), OSError("gone")])
        return r.choice([None, [], "x", {}]) if x < how / 2 else value(shape)
    return ask


def play(seed, base):
    r = random.Random(seed)
    window, extra, how = r.choice([8000, 12000, 20000, 40000]), [{"x": "y" * r.choice([300, 6000])}], r.choice([0, 0.2, 1])
    ask, name = liar(r, how), f"s{seed}"
    fit = trail_chat.Fit(base, name, ask, window)
    long = lambda: "word " * r.choice([1, 5, 50, 300] + [window // 4] * (r.random() < 0.1))
    history, his = [{"role": "system", "content": "sys " * 50}], []

    def says(prefix=""):
        his.append(f"wish {len(his)}: {long()}".strip())
        history.append({"role": "user", "content": prefix + his[-1]})
    says()
    answers, before, tight, pushes, clipped_in_a_row, worst = {}, None, False, 0, 0, 0
    for _ in range(r.choice([10, 40, 80])):
        events, clips = len(fit.t.events), fit.t.clips
        sent = fit(history, extra)
        news = [e["what"] for e in fit.t.events[events:]]
        cut = any(w.startswith(("CLIPPED", "SIDE TRIP closed")) for w in news)
        # his own words
        text = "\n".join(str(m["content"]) for m in sent if m["role"] == "user")
        for words in his:
            assert words in text, f"seed {seed}: his words are gone"
        # answers follow their calls, all of them, with the right number
        waiting = []
        for m, own in zip(sent, fit.chat):
            assert not any(k.startswith("_") for k in m)
            if m["role"] == "tool":
                assert waiting and waiting.pop(0) == m["tool_call_id"], f"seed {seed}: an answer without its call"
                assert answers[own["_call"]] == m["tool_call_id"], f"seed {seed}: wrong number"
            else:
                assert not waiting, f"seed {seed}: a call without its answer"
                waiting = [c["id"] for c in m.get("tool_calls", ())]
        assert not waiting
        # what was sent stays as it was
        assert cut or before is None or sent[:len(before)] == before, f"seed {seed}: the start changed"
        before = json.loads(json.dumps(sent))
        # it fits, when his words leave room
        fixed = size([m for m in history if m["role"] == "system" or by_him(m)]) + size(extra)
        if fixed < window * 0.6:
            assert size(sent) + size(extra) <= window, f"seed {seed}: {size(sent) + size(extra)} of {window}"
            clipped_in_a_row = clipped_in_a_row + 1 if fit.t.clips > clips and not tight and fixed < window * 0.4 else 0
            worst = max(worst, clipped_in_a_row)
        # the worker
        x = r.random()
        if x < 0.08:
            history.append({"role": "assistant", "content": "All done."})
            more, _ = fit.ending("All done.")
            pushes += bool(more)
            if more:
                history.append({"role": "user", "content": more})
            else:
                says()
            continue
        if x < 0.12:
            says("(The user adds this while you are working. Take it into account and carry on.)\n")
            continue
        if x < 0.14 and fit.t.items:
            item = r.choice(fit.t.items)
            trail_view.save(trail_view.fix_place(base, name), [{"do": r.choice(trail_view.DOES), "item": item["id"], "was": item["what"], "what": "other words"}])
        if x < 0.16:                                  # the app is started anew
            fit, before = trail_chat.Fit(base, name, ask, window), None
            says()
            continue
        if x < 0.18:
            history.append({"role": "user", "content": "[check] From the app, not the user. Go on."})
        calls, tight = [], False
        for k in range(r.choice([1, 1, 1, 2, 5, 12])):
            kind, out = r.choice(["read_file", "edit_file", "write_file", "run_command", "run_command", "run_command", "code"]), "x\n" * r.choice([1, 20, 200, 1500] + [30000] * (r.random() < 0.05))
            args = {"path": f"f{r.randrange(9)}.py", "old_text": "a", "new_text": "b", "content": "c" * r.choice([5, 500, 5000] + [window * 4] * (r.random() < 0.02)), "command": f"run {r.randrange(5)}"}
            args = {k: args[k] for k in {"read_file": ["path"], "edit_file": ["path", "old_text", "new_text"], "write_file": ["path", "content"], "run_command": ["command"], "code": []}[kind]}
            if kind == "run_command" and r.random() < 0.5:
                out = f"[run_command, call 1: FAILED]\nERROR: exit code 1\n{out}{r.choice(['', 'ValueError: a', 'KeyError: b', 'cError: c'])}"
            tight = tight or len(out) + len(str(args)) > window * 0.4
            calls.append((f"id{len(answers)}", kind, args, out))
            answers[len(answers) + 1] = calls[-1][0]
        history.append({"role": "assistant", "content": r.choice(["", "I do it."]), "reasoning_content": "hm " * r.choice([1, 300]), "tool_calls": [{"id": i, "type": "function", "function": {"name": n, "arguments": r.choice(["{", "[1]"]) if r.random() < 0.02 else json.dumps(a)}} for i, n, a, _ in calls]})
        history += [{"role": "tool", "tool_call_id": i, "content": o} for i, _, _, o in calls]
    assert pushes <= 4 * len(his), f"seed {seed}: pushed {pushes} times"
    return fit.t, worst


class Random(unittest.TestCase):
    def test_nothing_breaks(self):
        trips = closed = clips = 0
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for seed in range(45):
                t, worst = play(seed, Path(tmp))
                self.assertLess(worst, 6, f"seed {seed}: it clips at every turn")
                trips, closed, clips = trips + len(said(t, "TRIP opened")), closed + len(said(t, "TRIP closed")), clips + t.clips
        self.assertGreater(min(trips, closed, clips), 20)             # it did meet what it is made for


class ManyWishes(unittest.TestCase):
    def test_a_correction_does_not_drop_the_whole_message(self):
        def ask(q, shape, system=""):
            need = shape["required"]
            if "kind" in need:
                return {"kind": "a change of the work above"}
            if "off" in need:
                return {"off": [1]}
            return {"wishes": [{"words": "the day first", "short": "day first", "done_when": "x"}]}
        t = trail.Trail(ask)
        t.add("eight wishes " * 40)
        t.heard("no, the day first")
        self.assertEqual(t.items[0]["state"], "not started")
        t.heard("forget all of it")
        self.assertEqual(t.items[0]["state"], "dropped")


if __name__ == "__main__":
    unittest.main()
