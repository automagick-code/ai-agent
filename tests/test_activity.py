"""The log of what the agent does (core/activity.py), what is worth a look (activity_rules.py), and the page (activity_view.py). His wish, 12-27 16:46."""
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import activity, activity_rules, activity_view, outside_chain, permissions, runner, undo
from web import api_activity


class Log(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        top = Path(tmp.name).resolve()
        self.base, self.work, self.away = top / "app", top / "work", top / "elsewhere"
        for p in (self.base / "config", self.work, self.away):
            p.mkdir(parents=True)
        # the temporary folder counts as the agent's own on Windows only; here all of it lies in /tmp and that is fine
        self.agent, self.job = {"file.outside.delete": "yes", "file.outside.change": "yes"}, "Tidy up the garden folder please"
        self.app = SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: {"folders": [str(self.work)], "agent": self.agent}))
        activity._here[0] = 0

    def desk(self, chat="c1"):
        return runner.Runner(self.base, permissions.Access(self.app, chat), undo.Changes(self.base, chat), said=lambda: [self.job])

    def lines(self, **more):
        return [r for j in activity_view.jobs(self.base, **more)["jobs"] for r in j["rows"]]

    def codes(self, row):
        return [w["code"] for w in row["why"]]

    def old(self, name="old.txt", days=90):
        p = self.work / name
        p.write_text("his own words")
        os.utime(p, (time.time() - days * 86400,) * 2)
        return p

    def test_a_step_on_a_website_says_where_and_what(self):
        """12-28 21:49: "I don't know what website it clicked on. I don't know what button it clicked on." """
        from core import browse, did
        desk = self.desk()
        browse._tabs[browse._key(desk.access)] = SimpleNamespace(url=lambda: "https://www.newegg.com/p/1", his=False, close=lambda: None)
        self.addCleanup(browse._tabs.clear)

        def press(text, deeds):
            return lambda access, args: did.note(access, text, deeds) or "Pressed."
        for text, deeds in (("pressed \"Specs\"", []), ("pressed \"Add to cart\"", ["pay"])):
            with mock.patch("core.browse.run", press(text, deeds)):
                desk.execute("browser", {"op": "click", "number": 3})
        plain, paid = sorted(self.lines(), key=lambda r: r["id"])
        self.assertEqual((plain["subject"].endswith("newegg.com"), plain["what"], plain["level"]), (True, "pressed \"Specs\"", 1))
        self.assertEqual((paid["level"], [w["say"] for w in paid["why"]][-1]), (2, "On a website it paid, sent, deleted or confirmed something, or made an account: pay, buy or order something"))
        self.assertIn("newegg.com: pressed \"Add to cart\"", desk.log.words)

    def test_the_tests_with_the_model_are_no_work_of_his(self):
        """12-28 22:12: "I don't know what these are from"."""
        self.desk("lang-try").execute("write_file", {"path": str(self.work / "x.py"), "content": "print(1)\n"})
        with activity.db(self.base) as con:           # what stood there from before is not shown any more
            con.execute("INSERT INTO runs VALUES ('r', 'lang-try', 'you', 'A job', ?, NULL)", (time.time(),))
            con.execute("INSERT INTO acts (run, chat, at, tool, what, subject, tags, codes, files, base, ok, here, planned, allowed, more, undo, said) VALUES ('r', 'lang-try', ?, 'delete', 'x', '', '[]', '[{\"code\": \"gone_other\"}]', '{}', 1, 1, 0, 0, '', 0, '', '')", (time.time(),))
        self.assertEqual((self.lines(), activity_view.fresh(self.base)), ([], 0))

    def test_an_old_file_is_worth_a_look_and_comes_back(self):
        p, desk = self.old(), self.desk()
        desk.execute("delete", {"path": str(p)})
        self.assertIn("old one", desk.log.mark()["why"] + ", an old one")
        row, = self.lines()
        self.assertEqual((row["level"], self.codes(row)), (2, ["gone_other"]))
        self.assertIn("an old one", row["why"][0]["say"])
        self.assertEqual(activity_view.fresh(self.base), 1)
        self.assertIn("Put back: old.txt", activity_view.back(self.base, row["id"]))
        self.assertEqual(p.read_text(), "his own words")

    def test_also_when_he_is_there_but_not_when_he_pressed_allow(self):
        activity.beat()
        desk = self.desk()
        desk.execute("delete", {"path": str(self.old())})
        desk.log.question = {"said": "you"}
        desk.execute("delete", {"path": str(self.old("two.txt"))})
        self.assertEqual([r["level"] for r in self.lines()], [2, 1])

    def test_a_command_that_deletes(self):
        p = self.old()
        self.desk().execute("run_command", {"command": f"{Path(sys.executable).name} -c \"import os; os.remove('old.txt')\"", "cwd": str(self.work)}) if p else None
        row, = self.lines()
        self.assertEqual((row["level"], row["files"]["gone"]), (2, [str(p)]))
        self.assertIn("an old one", row["why"][0]["say"])
        activity_view.back(self.base, row["id"], str(p))
        self.assertTrue(p.exists())

    def test_a_script_made_run_and_deleted_is_routine(self):
        desk = self.desk()
        desk.execute("write_file", {"path": str(self.work / "x.py"), "content": "print(1)\n"})
        self.assertEqual([r["level"] for r in self.lines()], [1])
        desk.execute("delete", {"path": str(self.work / "x.py")})
        self.assertEqual([r["level"] for r in self.lines()], [0, 1])
        self.assertEqual(activity_view.leftovers(self.base), [])

    def test_a_file_elsewhere_counts_only_when_he_is_away(self):
        desk = self.desk()
        activity.beat()
        desk.execute("write_file", {"path": str(self.away / "a.txt"), "content": "a"})
        activity._here[0] = 0
        desk.execute("write_file", {"path": str(self.away / "b.txt"), "content": "b"})
        rows = self.lines()
        self.assertEqual([(r["level"], self.codes(r), r["here"]) for r in rows], [(1, ["made_out"], 1), (2, ["made_out"], 0)])
        left = activity_view.leftovers(self.base)
        self.assertTrue(all(x["outside"] for x in left) and len(left) == 2)
        self.assertIn("1 file moved", activity_view.remove(self.base, [left[0]["path"], str(self.work)]))

    def test_a_timed_job_is_never_with_him_there(self):
        activity.beat()
        self.desk("timer-3-1").execute("write_file", {"path": str(self.away / "a.txt"), "content": "a"})
        self.assertEqual((self.lines()[0]["here"], activity_view.jobs(self.base)["jobs"][0]["who"]), (0, "timer"))

    def test_this_is_fine_and_always(self):
        self.desk().execute("write_file", {"path": str(self.away / "a.txt"), "content": "a"})
        rule = activity_rules.add(self.base, "made_out", "folder", str(self.away))
        self.assertEqual(self.lines()[0]["level"], 1)
        activity_rules.drop(self.base, rule["id"])
        activity_rules.add(self.base, "made_out", "folder", str(self.work))
        self.assertEqual(self.lines()[0]["level"], 2)
        activity_rules.add(self.base, "made_out", "job", self.job)
        self.assertEqual(self.lines()[0]["level"], 1)
        self.job = "Another job altogether, not that"
        activity.beat()
        self.desk().execute("write_file", {"path": str(self.away / "c.txt"), "content": "a"})
        self.assertEqual(self.lines(level=2), [])
        activity_rules.add(self.base, "made_out", "all", "", always=True)
        self.assertEqual({r["level"] for r in self.lines()}, {2})

    def test_what_a_command_is(self):
        desk = self.desk()
        row = lambda code, **k: {"title": "t", "subject": "", "codes": [{"code": code}], "files": {}, "base": 1, "here": True, "planned": False, "allowed": "", **k}
        self.assertEqual(activity_rules.level(row("send"), [], set())[0], 2)
        self.assertEqual(activity_rules.level(row("program"), [], set())[0], 1)
        self.assertEqual(activity_rules.level(row("program", here=False), [], set())[0], 2)
        self.assertEqual(activity_rules.level(row("program", here=False, planned=True), [], set())[0], 1)
        self.assertEqual(activity_rules.level(row("refused", here=False), [], set())[0], 1)
        desk.execute("list_folder", {"path": str(self.work)})
        self.assertEqual(self.lines()[0]["level"], 0)

    def test_programs_and_password_text(self):
        with mock.patch("core.hands.tool", lambda *a: "typed"), mock.patch("core.hands.rule", lambda *a: ("", "")), mock.patch.object(activity.Log, "_subject", lambda *a: "notepad"):
            self.desk().execute("computer", {"op": "type", "text": "password=hunter2secret", "window": "Notepad"})
            self.desk().execute("computer", {"op": "look", "window": "Notepad"})
            self.job = "Write the list in notepad for me"
            self.desk().execute("computer", {"op": "type", "text": "milk", "window": "Notepad"})
        rows = sorted(self.lines(), key=lambda r: r["id"])
        self.assertEqual([r["level"] for r in rows], [2, 0, 1])
        self.assertEqual(self.codes(rows[0]), ["program", "program_first"])
        self.assertNotIn("hunter2secret", rows[0]["what"])

    def test_refused_filter_seen_and_off(self):
        desk = self.desk()
        desk.label("run_command", {"command": "format d:"}, False, "NOT RUN: the user does not allow it")
        self.assertEqual((self.lines()[0]["level"], self.lines()[0]["ok"]), (1, 0))
        desk.execute("delete", {"path": str(self.old())})
        self.assertEqual(len(self.lines(tag="gone")), 1)
        self.assertEqual(len(self.lines(find="format")), 1)
        self.assertEqual(activity_view.text(self.base, datetime.now().strftime("%Y-%m-%d")).count("\n"), 0)
        activity_view.seen(self.base, run=activity_view.jobs(self.base)["jobs"][0]["run"])
        self.assertEqual((activity_view.fresh(self.base), len(self.lines(tag="new"))), (0, 0))
        self.agent["activity.on"] = False
        self.desk().execute("list_folder", {"path": str(self.work)})
        self.assertEqual(len(self.lines()), 2)

    def test_the_log_never_stops_the_work(self):
        with mock.patch.object(activity, "db", side_effect=OSError("disk")):
            self.assertTrue(self.desk().execute("list_folder", {"path": str(self.work)}) is not None)

    def test_a_question_to_a_model_outside(self):
        outside_chain._keep(self.base, {"role": "helper", "service": "OpenRouter", "model": "m", "said": "0.01", "text": "why does this fail"})
        row, = self.lines(tag="sent")
        self.assertEqual((row["level"], row["ok"]), (2, 1))
        self.assertIn("why does this fail", row["what"])

    def test_route(self):
        self.desk().execute("delete", {"path": str(self.old())})
        got = api_activity.view(self.app, {"query": {"level": "2"}})
        self.assertEqual((got["fresh"], got["counts"]["2"]), (1, 1))
        self.assertIn("Put back", api_activity.post(self.app, {"body": {"back": got["jobs"][0]["rows"][0]["id"]}})["said"])
        with self.assertRaises(ValueError):
            api_activity.post(self.app, {"body": {"always": {"code": "nothing", "scope": "all"}}})


if __name__ == "__main__":
    unittest.main()
