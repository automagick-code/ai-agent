"""The clock (core/lang/clock.py, pieces/later): the app reckons, nothing is done twice, nothing is lost."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from core.lang import chat, clock
from core.lang import engine as e

NOW = datetime(2026, 12, 23, 10, 0)                   # a Wednesday
FORM = {"kind": "once", "date": "", "time": "", "wait": 0, "every": "none", "number": 0, "weekdays": [], "only_if": "", "do": "remind", "what": "call mum", "unclear": ""}


def form(**more):
    return {**FORM, **more}


class Reckoning(unittest.TestCase):
    def test_once(self):
        at = lambda **m: clock.first(form(**m), NOW)   # noqa: E731
        self.assertEqual(at(wait=20), NOW + timedelta(minutes=20))
        self.assertEqual(at(time="17:30"), datetime(2026, 12, 23, 17, 30))
        self.assertEqual(at(time="08:00"), datetime(2026, 12, 24, 8, 0))      # that is over today
        self.assertEqual(at(date="2027-01-31"), datetime(2027, 1, 31, 9, 0))

    def test_again(self):
        after = lambda now=NOW, **m: clock.after(form(kind="again", **m), now)   # noqa: E731
        self.assertEqual(after(every="days", number=1, time="08:00"), datetime(2026, 12, 24, 8, 0))
        self.assertEqual(after(every="hours", number=2), datetime(2026, 12, 23, 12, 0))
        self.assertEqual(after(weekdays=["Monday", "Friday"], time="18:00"), datetime(2026, 12, 25, 18, 0))
        self.assertEqual(after(weekdays=["Wednesday"], time="09:00"), datetime(2026, 12, 30, 9, 0))
        self.assertEqual(after(every="months", number=1, date="2026-01-31", time="09:00"), datetime(2026, 12, 31, 9, 0))
        self.assertEqual(after(datetime(2027, 2, 1), every="months", number=1, date="2026-01-31", time="09:00"), datetime(2027, 2, 28, 9, 0))
        self.assertEqual(after(every="weeks", number=2, date="2026-12-14", time="09:00"), datetime(2026, 12, 28, 9, 0))
        self.assertEqual(after(every="minutes", number=1), NOW + timedelta(minutes=clock.SHORTEST))       # never a storm

    def test_what_can_not_be(self):
        wrong = lambda **m: bool(clock.wrong(form(**m), NOW))   # noqa: E731
        self.assertEqual([wrong(), wrong(date="2025-01-01"), wrong(time="25:99"), wrong(kind="again"), wrong(kind="when"), wrong(wait=5), wrong(kind="again", every="days")], [True] * 5 + [False] * 2)


class List(unittest.TestCase):
    def setUp(self):
        os.environ["LOCAL_AGENT_QUIET"] = "1"
        self.base = Path(tempfile.mkdtemp())
        self.told = []

    def test_due_once_and_again(self):
        clock.add(self.base, form(wait=10, chat="a"), NOW)
        clock.add(self.base, form(kind="again", every="days", time="11:00", chat="a", what="look at the mail", do="work"), NOW)
        self.assertEqual(clock.due(self.base, NOW), [])
        first = clock.due(self.base, NOW + timedelta(minutes=11))
        self.assertEqual([x["what"] for x in first], ["call mum"])
        self.assertEqual(clock.due(self.base, NOW + timedelta(minutes=12)), [])                # once is once
        late = clock.due(self.base, NOW + timedelta(days=3, hours=2))        # the PC was off for three days: one time, and he is told
        self.assertEqual((len(late), late[0]["late"] > 60), (1, True))
        self.assertEqual(datetime.fromtimestamp(clock.rows(self.base)[0]["next"]), datetime(2026, 12, 27, 11, 0))

    def test_ring(self):
        ran = []
        work = lambda chat_, text: (ran.append(text) or "It costs 90.", False)   # noqa: E731
        clock.ring(self.base, {**form(chat="a"), "id": 1, "late": 30}, work, None)
        self.assertIn("30 minutes ago", clock.news(self.base)[0]["text"])
        row = clock.add(self.base, form(kind="when", only_if="the drive costs less than 100", chat="b"), NOW)
        self.assertEqual(clock.ring(self.base, row, work, lambda w, t: False), "")
        self.assertEqual((len(clock.news(self.base)), len(clock.rows(self.base))), (1, 1))
        clock.ring(self.base, row, work, lambda w, t: True)
        self.assertEqual((clock.news(self.base)[1]["chat"], clock.rows(self.base)), ("b", []))
        self.assertIn("change nothing", ran[0])
        had = [n["id"] for n in clock.news(self.base)]
        self.assertEqual(clock.news(self.base, had), [])

    def test_a_fault_is_told(self):
        def work(chat_, text):
            raise ValueError("no model is loaded")
        clock.ring(self.base, {**form(do="work", chat="a"), "id": 1}, work, None)
        self.assertIn("no model is loaded", clock.news(self.base)[0]["text"])

    def test_the_piece(self):
        answers = [form(unclear="At what time?"), form(date="", time="", wait=0), form(kind="again", every="weeks", weekdays=["Monday"], time="09:00", do="work", what="find out whether it rains")]
        said = []
        job = e.Job({"wish": "x", "chat": "c"}, ask=lambda q, *a: (said.append(q), answers.pop(0))[1], base=self.base, user=lambda q, c: "monday at nine")
        out = e.run(job, "later", {"thing": "find out whether it rains, every monday"})
        self.assertEqual(out["is"], "done", out)
        self.assertIn("every Monday at 09:00", out["text"])
        self.assertIn("He added: monday at nine", said[1])
        self.assertEqual(clock.rows(self.base)[0]["chat"], "c")

    def test_his_words_about_the_clock(self):
        plan = type("P", (), {"base": self.base, "chat": "c"})()
        self.assertEqual(chat.on_the_clock(plan, "what is on the clock?"), "Nothing is on the clock.")
        clock.add(self.base, form(wait=60), None)
        self.assertIn("call mum", chat.on_the_clock(plan, "show my reminders"))
        self.assertEqual(chat.on_the_clock(plan, "delete the file notes.txt"), "")
        self.assertIn("Dropped", chat.on_the_clock(plan, "forget 1"))
        self.assertEqual(clock.rows(self.base), [])


if __name__ == "__main__":
    unittest.main()
