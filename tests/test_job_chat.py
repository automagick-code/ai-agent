"""The chat of a timed job: each run with its steps, its files, and ticked off (12-31 21:03; core/job_runs.py, sheet_look.py, web/api_jobruns.py)."""
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import appdb, chatstore, job_form, job_results, job_runs, projects, reqlog, sheet_look, steer, timers, timers_owed, transcript, undo
from web import api, api_control, api_jobruns, api_timers  # noqa: F401 (api first)

SHEET = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>Price</t></is></c></row><row r="2"><c r="A2" t="s"><v>1</v></c><c r="C2"><v>120</v></c></row><row r="3"><c r="A3"><f>SUM(C2)</f></c></row></sheetData></worksheet>'


def book(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheets><sheet name="Deals" sheetId="1"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Item</t></si><si><r><t>RTX </t></r><r><t>3060</t></r></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml", SHEET)


class Runs(unittest.TestCase):
    def setUp(self):
        self.base, self.work = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        self.app = NS(base=self.base, settings=NS(load=lambda: {}), server=NS(status=lambda: {"port": 1}))
        self.enterContext(mock.patch.object(timers, "toast", lambda *a: None))
        timers.add(self.base, {"what": "look for deals", "name": "Deals", "every": "days", "time": "20:00"}, chat="c1", folder=str(self.work))

    def ring(self, **more):
        def run(app, port, messages, most, chat):
            self.asked = messages
            yield {"type": "reasoning", "text": "I "}
            yield {"type": "reasoning", "text": "look."}
            yield {"type": "tool", "name": "web_fetch", "detail": "a.test", "ok": True, "result": "z" * 9000}
            self.during = job_runs.look(self.base, chat)
            book(self.work / "deals.xlsx")
            (self.work / "help.py").write_text("x")
            yield {"type": "content", "text": "I wrote them down.\nRESULT: found\nSHORT: One good deal\nITEM: RTX 3060 | $120 | https://a.test/1 | cheap"}
        e = {**timers.rows(self.base)[0], **more}
        with mock.patch("web.api_agent.run", run):
            timers.ring(self.base, e, api_timers._work(self.app))
        return timers.news(self.base)

    def test_a_run_lands_in_the_chat_of_the_job(self):
        (self.work / "old.csv").write_text("a,b")
        import os
        os.utime(self.work / "old.csv", (1, 1))
        n = self.ring()[0]
        self.assertEqual((n["chat"], n["named"], n["job"]), ("c1", "Deals", 1))      # the chat that made the job (01-01 07:30)
        self.assertEqual(len(self.asked), 1)          # an empty start: only the order
        self.assertEqual([Path(f["path"]).name for f in n["run"]["files"]], ["deals.xlsx"])
        self.assertFalse(self.during["over"])
        kept = job_runs.look(self.base, n["run"]["run"])
        self.assertEqual([e["type"] for e in kept["events"]], ["reasoning", "tool", "content"])
        self.assertEqual(kept["events"][0]["text"], "I look.")
        self.assertLess(len(kept["events"][1]["result"]), 6100)
        self.assertEqual(undo.news(self.base, "c1"), "")

    def test_it_is_like_a_normal_chat_while_it_runs(self):
        """01-01 15:22: his words reach it at once, and it may ask him when he is there."""
        got = {}

        def run(app, port, messages, most, chat):
            yield {"type": "content", "text": "I begin."}
            got["first"] = job_runs.look(self.base, chat)["events"]
            box = steer.open_for(chat)
            self.assertTrue(api_control.note(self.app, {"body": {"chat": chat, "text": "only new ones"}})["ok"])
            got["note"] = box.take()[0]["content"]
            steer.close(chat, box)
            for here in (False, True):
                if here:
                    api_jobruns.get(self.app, {"query": {"run": chat, "here": "1"}})
                with mock.patch.object(api_timers.approvals, "answer") as no:
                    yield {"type": "approve", "id": "q1", "summary": "install"}
                got[here] = (no.called, (job_runs.look(self.base, chat)["ask"] or {}).get("id"))
                yield {"type": "tool", "name": "run_command", "detail": "x", "ok": True, "result": "done"}
            got["over"] = job_runs.look(self.base, chat)["ask"]
            got["chat"] = chat
            yield {"type": "content", "text": "Here it is."}
        with mock.patch("web.api_agent.run", run):
            timers.ring(self.base, timers.rows(self.base)[0], api_timers._work(self.app))
        self.assertEqual(got["first"][0]["text"], "I begin.")      # also what is still being written
        self.assertIn("only new ones", got["note"])
        self.assertEqual((got[False], got[True], got["over"]), ((True, None), (False, "q1"), None))
        self.assertEqual([e["type"] for e in job_runs.look(self.base, got["chat"])["events"]], ["content", "said", "tool", "tool", "content"])
        self.assertIn("THE USER SAID: only new ones", job_runs.in_words(self.base, got["chat"]))

    def test_the_chat_knows_the_newest_result(self):
        said = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
        new = {"role": "assistant", "content": "[Result of the run of today] three"}
        self.assertEqual(transcript.since(said, [*said, new, {"role": "user", "content": "which?"}]), [new])
        self.assertEqual(transcript.since([*said, new], [*said, new, {"role": "user", "content": "which?"}]), [])

    def test_a_run_that_hangs_is_stopped(self):
        closed = []

        def run(app, port, messages, most, chat):
            try:
                while True:
                    yield {"type": "status", "text": "waits"}
            finally:
                closed.append(1)
        clock = iter(range(0, 10**6, 50))
        with mock.patch("web.api_agent.run", run), mock.patch.object(api_timers, "time", NS(monotonic=lambda: next(clock), time=time.time)):
            timers.edit(self.base, 1, {"longest": "5"})
            timers.ring(self.base, timers.rows(self.base)[0], api_timers._work(self.app))
        self.assertIn("stopped after 5 minutes", timers.news(self.base)[0]["text"])
        self.assertEqual(closed, [1])

    def test_which_chat_a_job_belongs_to(self):
        """01-01 07:30: changed several times, and its results stood in a second chat."""
        appdb.open_db(self.base)
        pid = projects.find_or_make("Deals", str(self.work))
        talk = lambda i, t: {"id": i, "title": i, "messages": [{"role": "user", "content": "x", "time": t}]}      # noqa: E731
        chatstore.save(self.base, [talk("new", 9000), talk("old", 1000), talk("other", 1), {"id": "job-1", "job": 1, "messages": []}])
        for c in ("new", "old"):
            projects.OfChat(self.base, c, None)._keep(pid)
        timers.homes(self.base)
        self.assertEqual(job_form.home(timers.rows(self.base)[0]), "old")      # "c1" is gone: the oldest of the project
        timers.edit(self.base, 1, {"in_chat": "other"})
        timers.homes(self.base)
        self.assertEqual(job_form.home(timers.rows(self.base)[0]), "other")      # his choice stays
        timers.edit(self.base, 1, {"shows": "own"})
        self.assertEqual(job_form.home(timers.rows(self.base)[0]), "job-1")
        timers.add(self.base, {"what": "x", "name": "Alone", "every": "days", "time": "20:00"})
        timers.homes(self.base)
        self.assertEqual(job_form.home(timers.rows(self.base)[1]), "job-2")      # nothing known: a chat of its own

    def test_run_it_from_the_chat(self):
        of = lambda chat: [j["id"] for j in api_timers.of_chat(self.app, {"query": {"chat": chat}})["jobs"]]      # noqa: E731
        self.assertEqual((of("job-1"), of("c1"), of("c2"), of("")), ([1], [1], [], []))      # its own chat, the one it was made in, another one
        timers.change(self.base, 1, on=False)
        timers.run_now(self.base, 1)
        self.assertEqual([e["id"] for e in timers.due(self.base)], [1])
        self.assertFalse(timers.rows(self.base)[0]["on"])      # it was off, and is off again
        self.assertEqual(len(timers_owed.left(self.base)), 1)      # and it still runs when the app is restarted meanwhile

    def test_his_choice_where(self):
        self.assertEqual(self.ring(shows="own")[0]["chat"], "job-1")
        timers.news(self.base, [x["id"] for x in timers.news(self.base)])
        self.assertEqual(self.ring(shows="none"), [])
        self.assertEqual(len(job_results.listing(self.base)), 2)
        self.assertEqual(timers.edit(self.base, 1, {"shows": "none"})["shows"], "none")
        self.assertEqual(job_form.home({"id": 3, "do": "remind", "chat": "c4"}), "c4")

    def test_ticked_off_one_by_one(self):
        self.ring()
        self.ring()
        self.assertEqual(job_results.waiting(self.base), {"1": [1, 2]})
        self.assertEqual(api_timers.results_post(self.app, {"body": {"seen": [1]}}), {"fresh": 1, "jobs": {"1": [2]}, "homes": {"1": "c1"}})
        api_timers.results_post(self.app, {"body": {"seen": True}})
        self.assertEqual(job_results.fresh(self.base), 0)

    def test_a_table_is_shown_and_nothing_else_is_opened(self):
        self.ring()
        got = api_jobruns.post(self.app, {"body": {"do": "show", "result": 1, "n": 0}})
        self.assertEqual((got["rows"], got["sheet"]), ([["Item", "", "Price"], ["RTX 3060", "", "120"], ["=SUM(C2)", "", ""]], "Deals"))
        for b in ({"result": 1, "n": 5}, {"result": 9, "n": 0}, {"result": 1, "n": -1}, {"result": 1, "n": "../x"}):
            with self.assertRaises(ValueError):
                api_jobruns.post(self.app, {"body": {"do": "show", **b}})
        for bad in ("../../x", "", "a/b"):
            self.assertTrue(job_runs.look(self.base, bad)["gone"])

    def test_tables(self):
        f = self.work / "a.csv"
        f.write_text("name;price\n\nRTX;1,5\n" + "x;1\n" * 80)
        got = sheet_look.look(f)
        self.assertEqual((got["rows"][1], len(got["rows"]), got["more"]), (["RTX", "1,5"], 60, 22))
        (self.work / "b.xlsx").write_text("no zip")
        with self.assertRaises(ValueError):
            sheet_look.look(self.work / "b.xlsx")

    def test_the_speed_right_now(self):
        log = reqlog.Log()
        item = log.begin("POST", "/v1/chat/completions", b"{}")
        self.assertIsNone(log.items()[0]["live"])
        now = time.time()
        for n in range(11):
            with mock.patch.object(reqlog.time, "time", lambda n=n: now + n / 10):
                log.feed(item, b"data: {}\n\ndata: {}\n\n")
        with mock.patch.object(reqlog.time, "time", lambda: now + 1.1):
            self.assertEqual(log.items()[0]["live"], 20)
        log.end(item, 200)
        self.assertIsNone(log.items()[0]["live"])


if __name__ == "__main__":
    unittest.main()
