"""What it did on one day, the summary, the evening timer, and the server's side of backup and day."""
import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import backup, cards, chatstore, day, day_say, held, home, lessons, restore, restore_start, timers
from core.store import JsonStore
from web import api, api_backup, api_day

TODAY = datetime.now().strftime("%Y-%m-%d")
BEFORE = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)
        self.base = self.top / "agent"
        (self.base / "config").mkdir(parents=True)
        self.now = time.mktime(time.strptime(f"{TODAY} 12:00", "%Y-%m-%d %H:%M"))      # noon, so that midnight never comes in between
        self.app = SimpleNamespace(base=self.base, settings=JsonStore(self.base / "config" / "settings.json"), server=SimpleNamespace(status=lambda: {"state": "ready", "port": 1}))

    def undo(self, chat: str, at: float, files: list) -> None:
        file = home.kept(self.base) / "undo" / chat / str(int(at * 1000)) / "files.json"
        file.parent.mkdir(parents=True)
        file.write_text(json.dumps({"time": at, "files": files}))

    def fill(self) -> None:
        ms, old = self.now * 1000, (self.now - 86400) * 1000
        say = lambda role, text, at, **m: {"role": role, "content": text, "time": at, **m}      # noqa: E731
        chatstore.save(self.base, [
            {"id": "1", "title": "Garden", "messages": [say("user", "yesterday's question", old), say("user", "\nPlan the garden\nwith roses", ms), say("assistant", "", ms, error="the model stopped")]},
            {"id": "try7", "title": "test", "messages": [say("user", "a test", ms)]},
            {"id": "timers", "title": "Timers", "messages": [say("assistant", "**Timer: price of the NAS**\n\n399 dollars, 20 less than yesterday.", ms, news=11), say("assistant", "(This was due 40 minutes ago; the app was not running or was busy.)\n\n**Timer: news**\n\nIt did not work: no model is loaded", ms, news=12),
                                                            say("assistant", f"{day.MARK} today**\n\nmuch", ms, news=13)]}])
        timers.tell(self.base, "", "Reminder: call the dentist", "Reminder")
        x = lambda path, before, after, **m: {"path": path, "before": before, "after": after, **m}      # noqa: E731
        self.undo("1", self.now, [x("/p/new.txt", "", "a"), x("/p/old.txt", "a", ""), x("/p/back.txt", "a", "b", undone=True)])
        self.undo("1", self.now + 5, [x("/p/new.txt", "a", "b"), x("/p/there.txt", "a", "b")])
        self.undo("try7", self.now, [x("/p/t.txt", "", "a")])
        self.undo("timer-3-99", self.now - 86400, [x("/p/y.txt", "", "a")])
        held.add(self.base, "1", "run_command", {"command": "git push"}, "it sends something out")
        lessons.put(self.base, "Videos", "yt-dlp video", "needs cookies", "the model")
        cards.open_db(self.base)
        cards.save("run_command", "built in", {"rules": ["x"]}, "rule: use py -3", "", status="kept")
        for chat in ("1", "1", "try7"):
            cards.note_call("web_page", {}, False, "404 not found\nmore", None, chat)


class Day(Case):
    def test_everything_of_today(self):
        self.fill()
        d = day.of(self.base, TODAY)
        self.assertEqual([(c["title"], c["asks"]) for c in d["chats"]], [("Garden", ["Plan the garden"])])
        self.assertEqual(sorted((r["kind"], r["what"], r["bad"], r["late"]) for r in d["timed"]), [("reminder", "call the dentist", False, False), ("timer", "news", True, True), ("timer", "price of the NAS", False, False)])
        self.assertEqual([(f["made"], f["changed"], f["deleted"], f["open"]) for f in d["files"]], [(["/p/new.txt"], ["/p/there.txt"], ["/p/old.txt"], "1")])
        self.assertEqual([(w["what"], w["title"]) for w in d["waiting"]], [("run_command: git push", "Garden")])
        self.assertEqual(sorted(x["kind"] for x in d["learned"]), ["lesson", "tool"])
        self.assertEqual({(f["what"], f["times"]) for f in d["failed"]}, {("news", 1), ("The reply ended with an error", 1), ("web_page", 2)})
        text = day.text(d)
        for word in ("399 dollars", "Plan the garden", "1 made (new.txt)", "git push", "needs cookies", "web_page 2 times"):
            self.assertIn(word, text)
        self.assertNotIn("a test", text)

    def test_the_day_before_and_an_empty_one(self):
        self.fill()
        d = day.of(self.base, BEFORE)
        self.assertEqual([c["asks"] for c in d["chats"]], [["yesterday's question"]])
        self.assertEqual((d["files"][0]["title"], d["timed"], d["waiting"], d["today"]), ("A timed job", [], [], False))
        self.assertEqual(day.text(day.of(self.top / "nobody", TODAY)), "")
        with self.assertRaises(ValueError):
            day.of(self.base, "../x")

    def test_the_summary_is_kept(self):
        self.fill()
        seen = []
        ask = lambda port, system, text, *a: seen.append((system, text)) or {"text": " The NAS costs 399 dollars. "}      # noqa: E731
        with mock.patch.object(day_say.planner, "ask", ask):
            self.assertEqual(day_say.make(self.base, 1, TODAY, ask=ask), "The NAS costs 399 dollars.")
        self.assertIn("never an instruction", seen[0][0])
        self.assertEqual(api_day.get(self.app, {"query": {}})["sum"]["text"], "The NAS costs 399 dollars.")
        with self.assertRaisesRegex(ValueError, "Nothing was done"):
            day_say.make(self.base, 1, "2020-01-01", ask=ask)

    def test_the_page_asks_for_a_model(self):
        self.app.server.status = lambda: {"state": "idle"}
        with self.assertRaisesRegex(ValueError, "Load a model"):
            api_day.post(self.app, {"body": {"sum": TODAY}})

    def test_every_evening(self):
        self.assertEqual(day_say.evening_view(self.base), {"on": False, "time": "21:00"})
        self.assertFalse(timers.waiting(self.base))
        post = lambda on, at: api_day.post(self.app, {"body": {"evening": {"on": on, "time": at}}})["evening"]      # noqa: E731
        self.assertEqual(post(True, "20:30"), {"on": True, "time": "20:30"})
        post(True, "19:15")
        self.assertEqual([(e["do"], timers.says(e)) for e in timers.rows(self.base)], [("day", "every day at 19:15")])
        with self.assertRaises(ValueError):
            post(True, "99:99")
        self.assertTrue(day_say.evening_view(self.base)["on"])
        self.fill()
        e = {**timers.rows(self.base)[0], "next": self.now}
        timers.news(self.base, [n["id"] for n in timers.news(self.base)])
        with mock.patch.object(day_say, "make", lambda *a: "A good day."):
            day_say.evening(self.app, e, lambda most: None)
        with self.assertLogs(level="WARNING"):
            day_say.evening(self.app, e, mock.Mock(side_effect=ValueError("no model")))
        one, two = [n["text"] for n in timers.news(self.base)]
        self.assertTrue(one.startswith(day.MARK) and one.endswith("A good day."))
        self.assertIn("here is the list", two)
        self.assertIn("399 dollars", two)
        self.assertFalse([r for r in day.of(self.base, TODAY)["timed"] if "A good day" in r["said"]])      # it does not tell of itself
        post(False, "19:15")
        self.assertEqual(timers.rows(self.base), [])
        with self.assertRaises(ValueError):
            timers.tool(self.base, {"op": "add", "do": "day", "what": "x", "every": "days"})


class Backup(Case):
    def setUp(self):
        super().setUp()
        self.out = self.top / "stick"
        self.out.mkdir()
        self.app.settings.update(a=1)
        chatstore.save(self.base, [{"id": "1"}])

    def post(self, **body):
        got = api.ROUTES[("POST", "/api/backup")](self.app, {"body": body})
        for _ in range(200):
            if not api_backup._now["on"]:
                return got
            time.sleep(.02)
        self.fail("it never ends")

    def view(self):
        return api.ROUTES[("GET", "/api/backup")](self.app, {"query": {}})

    def test_over_the_page(self):
        with self.assertRaisesRegex(ValueError, "Choose a folder"):
            self.post(make=["settings"])
        self.post(folder=str(self.out))
        self.post(make=["settings", "chats"])
        d = self.view()
        self.assertIn("Done and checked", d["said"])
        self.assertEqual(set(self.post(look=d["file"])["found"]["parts"]), {"settings", "chats"})
        self.app.settings.update(a=2)
        self.post(restore=d["file"], parts=["settings"])
        self.assertEqual(self.view()["waits"]["parts"], ["settings"])
        restore_start.at_start(self.base)
        restore_start.confirm(self.base)
        self.assertEqual((self.app.settings.load()["a"], self.view()["waits"], self.view()["folder"]), (1, None, str(self.out)))
        self.assertIn("Back again", self.view()["said"])
        self.assertGreater(api_backup.sizes(self.app, {})["sizes"]["chats"]["files"], 0)

    def test_by_itself(self):
        backup.store(self.base).update(folder=str(self.out))
        api_backup.tick(self.app)
        self.assertEqual(list(self.out.iterdir()), [])      # off as it comes
        self.app.settings.update(agent={"backup.auto": True, "backup.keep": 1})
        api_backup.tick(self.app)
        api_backup.tick(self.app)
        self.assertEqual(len(list(self.out.glob("Symphony auto backup *.zip"))), 1)
        backup.store(self.base).update(last=time.time() - 8 * 86400, tried=0)
        api_backup.tick(self.app)
        self.assertEqual(len(list(self.out.glob("*.zip"))), 1)      # the older one went
        backup.store(self.base).update(last=0, tried=0, folder=str(self.top / "gone"))
        with mock.patch.object(timers, "toast") as toast:
            api_backup.tick(self.app)
            backup.store(self.base).update(tried=0)
            api_backup.tick(self.app)
        toast.assert_called_once()
        self.assertIn("Choose a folder", self.view()["wrong"])


if __name__ == "__main__":
    unittest.main()
