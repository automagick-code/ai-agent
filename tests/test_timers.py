"""Timers: the times, the list, what is missed, and one that rings through the real chat code with a stand-in model."""
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_tools, timers, undo
from web import api_timers

os.environ["LOCAL_AGENT_QUIET"] = "1"
NOW = datetime(2026, 12, 25, 10, 30)                  # a Friday


class Timers(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.base = Path(box.name)

    def next(self, now=NOW, **a):
        e = timers.form({"what": "x", **a})
        t = timers.upcoming(e, now, True)
        out = [t]
        for _ in range(2):
            if e["kind"] == "again":
                t = timers.upcoming(e, t)
                out.append(t)
        return [f"{x:%m-%d %H:%M}" for x in out]

    def test_the_times(self):
        self.assertEqual(self.next(in_minutes=20), ["12-25 10:50"])
        self.assertEqual(self.next(time="17:00"), ["12-25 17:00"])
        self.assertEqual(self.next(time="9:00"), ["12-26 09:00"])
        self.assertEqual(self.next(date="2026-12-31"), ["12-31 09:00"])
        self.assertEqual(self.next(every="day", time="08:00"), ["12-26 08:00", "12-27 08:00", "12-28 08:00"])
        self.assertEqual(self.next(every="days", number=3, time="08:00"), ["12-26 08:00", "12-29 08:00", "01-01 08:00"])
        self.assertEqual(self.next(every="weeks", time="08:00", date="2026-12-24"), ["12-31 08:00", "01-07 08:00", "01-14 08:00"])
        self.assertEqual(self.next(every="hours", number=2), ["12-25 12:30", "12-25 14:30", "12-25 16:30"])
        self.assertEqual(self.next(every="minutes", number=1), ["12-25 10:35", "12-25 10:40", "12-25 10:45"])          # not oftener than every 5
        self.assertEqual(self.next(weekdays=["mon", "Fri"], time="09:00"), ["12-28 09:00", "01-01 09:00", "01-04 09:00"])
        self.assertEqual(self.next(weekdays="Friday", time="11:00"), ["12-25 11:00", "01-01 11:00", "01-08 11:00"])
        self.assertEqual(self.next(every="months", date="2027-01-31"), ["01-31 09:00", "02-28 09:00", "03-31 09:00"])

    def test_a_wrong_form_is_said_in_plain_words(self):
        for a, word in (({"what": ""}, "what"), ({}, "when"), ({"time": "5pm"}, "09:30"), ({"every": "fortnight"}, "every"), ({"weekdays": ["Funday"]}, "weekday"), ({"in_minutes": "soon"}, "whole")):
            with self.assertRaises(ValueError) as e:
                timers.add(self.base, {"what": "x", **a})
            self.assertIn(word, str(e.exception))
        with self.assertRaises(ValueError):
            timers.add(self.base, {"what": "x", "date": "2020-01-01"})
        self.assertFalse(timers.waiting(self.base))

    def test_due_once_and_missed_ones_only_once(self):
        timers.add(self.base, {"what": "a", "in_minutes": 1}, now=NOW)
        timers.add(self.base, {"what": "b", "every": "days", "time": "11:00"}, now=NOW)
        self.assertEqual(timers.due(self.base, NOW), [])
        got = timers.due(self.base, datetime(2026, 12, 28, 12, 0))
        self.assertEqual(sorted(e["what"] for e in got), ["a", "b"])
        self.assertTrue(all(e["late"] for e in got))
        self.assertEqual(timers.due(self.base, datetime(2026, 12, 28, 12, 0)), [])
        self.assertEqual([(e["what"], datetime.fromtimestamp(e["next"]).day) for e in timers.rows(self.base)], [("b", 29)])

    def test_off_on_now_and_remove(self):
        e = timers.add(self.base, {"what": "a", "every": "days"})
        timers.change(self.base, e["id"], on=False)
        self.assertFalse(timers.waiting(self.base))
        self.assertEqual(timers.due(self.base, datetime(2100, 1, 1)), [])
        timers.change(self.base, e["id"], now_=True)
        self.assertEqual(len(timers.due(self.base)), 1)
        timers.remove(self.base, e["id"])
        self.assertRaises(ValueError, timers.remove, self.base, e["id"])

    def test_a_broken_file_is_put_aside(self):
        timers.file(self.base).parent.mkdir(parents=True)
        timers.file(self.base).write_text("{oh", encoding="utf-8")
        self.assertEqual(timers.rows(self.base), [])
        self.assertEqual(len(list(timers.file(self.base).parent.glob("timers.broken-*"))), 1)

    def test_the_tool_of_the_model(self):
        self.assertIn("timer", [s["function"]["name"] for _a, s in agent_tools.SPECS])
        self.assertIn("Set: 1. Reminder: tea", timers.tool(self.base, {"op": "add", "what": "tea", "do": "remind", "in_minutes": 5}, "c1"))
        self.assertIn("tea", timers.tool(self.base, {"op": "list"}))
        with self.assertRaises(ValueError):           # work that a timer started sets no timers
            timers.tool(self.base, {"op": "add", "what": "again", "in_minutes": 5}, "timer-1-1")
        self.assertIn("Removed", timers.tool(self.base, {"op": "remove", "id": 1}))

    def test_a_reminder_reaches_the_page_and_the_model(self):
        timers.ring(self.base, {"id": 1, "what": "tea", "do": "remind", "kind": "once", "chat": "c1"}, None)
        news = timers.news(self.base)
        self.assertEqual((news[0]["chat"], news[0]["text"]), ("c1", "Reminder: tea"))
        self.assertIn("tea", undo.news(self.base, "c1"))
        self.assertEqual(timers.news(self.base, [news[0]["id"]]), [])

    def test_work_runs_in_its_own_chat_and_nobody_says_yes(self):
        seen = []

        def run(app, port, messages, most, chat):
            seen.append((messages[0]["content"], chat))
            yield {"type": "content", "text": "I look."}
            yield {"type": "tool", "name": "read_file"}
            yield {"type": "approve", "id": "7", "summary": "delete a.txt"}
            yield {"type": "content", "text": "Three new things."}
        app = SimpleNamespace(get_scan=lambda: {"models": []}, base=self.base, settings=SimpleNamespace(load=lambda: {}), server=SimpleNamespace(status=lambda: {"port": 1}))
        with mock.patch("web.api_agent.run", run), mock.patch("core.approvals.answer") as answer:
            timers.ring(self.base, {"id": 4, "what": "look for news", "do": "work", "kind": "once", "chat": "c1", "folder": "C:\\p"}, api_timers._work(app))
        answer.assert_called_once_with("7", False, alone=True)
        self.assertTrue(seen[0][1].startswith("timer-4-"))
        self.assertIn("look for news", seen[0][0])
        self.assertIn("C:\\p", seen[0][0])
        text = timers.news(self.base)[0]["text"]
        self.assertIn("Three new things.", text)
        self.assertNotIn("I look.", text)
        self.assertIn("delete a.txt", text)

    def test_what_goes_wrong_is_told(self):
        def work(chat, message):
            raise ValueError("no model is loaded")
        timers.ring(self.base, {"id": 4, "what": "look", "do": "work", "kind": "once"}, work)
        self.assertIn("no model is loaded", timers.news(self.base)[0]["text"])

    def test_the_page(self):
        app = SimpleNamespace(get_scan=lambda: {"models": []}, base=self.base)
        got = api_timers.post(app, {"body": {"add": {"what": "a", "every": "weeks", "number": "2", "time": "08:00"}}})
        self.assertEqual(got["rows"][0]["says"], "every 2 weeks at 08:00")
        self.assertFalse(api_timers.post(app, {"body": {"switch": {"id": 1, "on": False}}})["rows"][0]["on"])
        self.assertEqual(api_timers.post(app, {"body": {"remove": 1}})["rows"], [])
        json.dumps(got)


class OfAProject(unittest.TestCase):
    """His word 01-02 01:07: a timed job of a project stands only there."""
    def test_which_project(self):
        there = [{"id": 1, "name": "Deals", "root_path": "C:\\P\\deals"}, {"id": 2, "name": "Inner", "root_path": "C:\\P\\deals\\inner"}, {"id": 3, "name": "No folder", "root_path": None}]
        chats = {"c7": 3, "c8": 1}
        for e, want in (({"folder": "c:/p/deals"}, "Deals"), ({"folder": "C:\\P\\deals\\uses\\b"}, "Deals"), ({"folder": "C:\\P\\deals\\inner\\"}, "Inner"), ({"folder": "C:\\P\\deals2"}, None),
                        ({"chat": "c7"}, "No folder"), ({"chat": "c8", "folder": "D:\\else"}, None), ({"chat": "c9"}, None), ({}, None)):
            self.assertEqual((timers.project_of(e, there, chats) or {}).get("name"), want, e)


if __name__ == "__main__":
    unittest.main()
