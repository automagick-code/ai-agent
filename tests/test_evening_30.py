"""His words of 12-30, 17:44 to 18:24: dictating stood still because of a long model log; mouse and keyboard on the page of a job; a timed job that could not do a step is red; important files inside a project; who asks the model."""
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import options_fixed
from core import activity, activity_rules, activity_view, agent_loop, agent_tools, approvals, asker, browse, fitreport, hands, held, his_hands, important, live, mine, permissions, policy, reqlog, runner, server, undo

LOAD = "load_tensors: offloaded 41/42 layers to GPU\nload_tensors:        CUDA0 model buffer size =  7270.40 MiB\n"
LINE = "srv  update_slots: id  0 | task 48213 | prompt processing progress, n_past = 20480, n_tokens = 2048, progress = 0.812345\n"


def setUpModule():
    """The soft no before a question has tests of its own (test_switches.py); here the question comes at once."""
    from unittest import mock as _mock
    from core import asking
    p = _mock.patch.object(asking, "soften", lambda access, name, args, question: question)
    p.start()
    unittest.addModuleCleanup(p.stop)


class LongLog(unittest.TestCase):
    def test_a_long_log_costs_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "llama-server.log"
            log.write_text(LOAD + LINE * 500_000)                  # 60 MB, as after a day
            said = fitreport.report(log)
            self.assertIn("GPU layers 41/42", said)
            began = time.perf_counter()
            for _ in range(10):
                self.assertEqual(fitreport.report(log), said)
            self.assertLess((time.perf_counter() - began) / 10, .1)      # before: seconds
            with log.open("a") as f:
                f.write("the last word\n")
            began = time.perf_counter()
            self.assertEqual(server.ModelServer(lambda: ([], None), log).tail_log(1), "the last word")
            self.assertLess(time.perf_counter() - began, .1)
            log.write_text(LOAD.replace("41/42", "12/42"))         # another model
            self.assertIn("GPU layers 12/42", fitreport.report(log))


class Who(unittest.TestCase):
    def test_goes_along_into_the_side_threads(self):
        def play(chat):
            asker.tell(chat)
            got = live.call("x", asker.headers)
            while True:
                try:
                    next(got)
                except StopIteration as end:
                    return asker.read(end.value[asker.HEADER])
        self.assertEqual(play("c1"), {"who": "Chat", "part": ""})
        self.assertEqual(play("timer-3-1")["who"], "Timed job")
        self.assertEqual(play("lang-try-4")["who"], "Test")
        self.assertEqual(play("c1")["who"], "Test")                # a test stays one, whatever chat it plays
        asker._who.set("")

    def test_the_window_and_other_programs(self):
        log = reqlog.Log()
        log.begin("POST", "/v1/chat/completions", b"{}", asker.read("Chat|security bot"))
        log.begin("POST", "/v1/messages", b"{}", asker.read(None))
        self.assertEqual([(x["who"], x["part"]) for x in log.items()], [("Another program", ""), ("Chat", "security bot")])

    def test_the_part_is_found_by_itself(self):
        from core import guard
        with mock.patch.dict(guard.__dict__, {"asker_": asker}):
            exec(compile("def probe():\n    return asker_.headers()", "x", "exec"), guard.__dict__)
            self.assertIn("|security bot", guard.probe()[asker.HEADER])
            del guard.probe


class RealRequests(unittest.TestCase):
    def test_every_way_to_the_model_says_who(self):
        """12-30: the module and a function had the same name in ask_model.py; only a real request showed it."""
        from core import ask_model, hands as eyes, pagepics, planner, summarize
        seen = []

        def stop(request, timeout=0):
            seen.append(asker.read(request.get_header(asker.HEADER.capitalize())))
            raise OSError("enough")
        picture = Path(tempfile.gettempdir()) / "evening30.png"
        picture.write_bytes(b"x")
        self.addCleanup(picture.unlink)
        with mock.patch("urllib.request.urlopen", stop), mock.patch.object(eyes, "port_of", [1]):
            for go in (lambda: ask_model.asker(1)("x", {}), lambda: planner.ask(1, "a", "b"), lambda: summarize._ask(1, "a", "b", 5), lambda: eyes.look_at(b"x", "what"), lambda: pagepics.ask(1, str(picture), "what")):
                with self.assertRaises((OSError, ValueError)):
                    go()
        self.assertEqual([x["part"] for x in seen], ["", "planner", "summing up", "looks at the screen", "picture on a model's page"])


class Desk:
    """One browser window with the page of the job, and his Notepad."""
    def __init__(self):
        self.rows = [{"id": 1, "title": "Deals - Brave", "small": False}, {"id": 2, "title": "letter - Notepad", "small": False}]

    def windows(self):
        return self.rows

    def program(self, i):
        return {1: "C:\\b\\brave.exe", 2: "C:\\w\\notepad.exe"}[i]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        top = Path(tmp.name).resolve()
        self.base, self.work, self.away = top / "app", top / "work", top / "elsewhere"
        for p in (self.base / "config", self.work, self.away):
            p.mkdir(parents=True)
        self.agent = {"file.outside.delete": "yes", "file.outside.change": "yes", "browser.on": True, "file.important.change": "yes", "file.important.delete": "yes"}
        self.app = SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: {"folders": [str(self.work)], "agent": self.agent}))
        activity._here[0] = 0
        important.forget()

    def access(self, chat="c1"):
        return permissions.Access(self.app, chat)

    def desk(self, chat="c1", said="look for deals"):
        return runner.Runner(self.base, self.access(chat), undo.Changes(self.base, chat), said=lambda: [said])

    def lines(self):
        return [r for j in activity_view.jobs(self.base)["jobs"] for r in j["rows"]]


class PageOfTheJob(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(hands, "_desk", Desk()), mock.patch.object(his_hands.bridge, "there", lambda: True), mock.patch.object(his_hands.bridge, "call", self.call),
                  mock.patch.object(his_hands, "Guard", lambda access, desk, id_: SimpleNamespace(host="slickdeals.net"))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(browse._tabs.clear)
        self.addCleanup(hands._view.clear)
        self.shown = 7

    def call(self, do, *a, **k):
        return {"tab": self.shown, "title": "Deals"} if do == "front" else {}

    def tab(self, access):
        browse._tabs[browse._key(access)] = SimpleNamespace(id=7, state=lambda: {}, show=lambda: None, url=lambda: "https://slickdeals.net/", private=False, his=False)

    def test_his_card_of_1455(self):
        """The two steps: scroll, and look at the deals. Neither named a window."""
        for chat in ("c1", "timer-9-1"):
            access = self.access(chat)
            self.tab(access)
            for step in ({"op": "scroll", "amount": 5}, {"op": "see", "question": "List every deal post visible on the page"}):
                self.assertIsNone(agent_tools.gate(access, "computer", step), step)
        self.assertEqual(held._load(self.base)["items"], [])

    def test_his_own_page_is_in_front(self):
        access = self.access()
        self.tab(access)
        self.shown = 99
        with self.assertRaises(ValueError) as no:
            agent_tools.gate(access, "computer", {"op": "scroll"})
        self.assertIn("Say which window", str(no.exception))

    @mock.patch.object(options_fixed, "FIXED", set())      # the code for it is still there
    def test_other_windows_still_ask(self):
        access = self.access()
        self.assertIn("mouse and the keyboard", agent_tools.gate(access, "computer", {"op": "click", "on": "1", "window": "Notepad"})["summary"])
        self.assertIsNone(agent_tools.gate(access, "computer", {"op": "wait", "seconds": 8}))
        self.agent["browser.hands"] = "ask"
        self.tab(access)
        self.assertTrue(agent_tools.gate(access, "computer", {"op": "scroll"}))

    def test_nobody_there_is_red_and_no_card(self):
        desk, step = self.desk("timer-9-1"), {"op": "click", "on": "1", "window": "Notepad"}
        with self.assertRaises(policy.NotRun) as no:
            desk.gate("computer", step)
        self.assertIn(activity.ALONE, str(no.exception))
        self.assertIn("NOT RUN", desk.label("computer", step, False, f"NOT RUN: {no.exception}"))
        self.assertEqual([x["about"][0][:2] for x in held._load(self.base)["items"]], [["mode.input", "notepad"]])      # it waits for him: he can allow it for the next time (01-01 13:25)
        row = self.lines()[0]
        self.assertEqual((row["level"], [w["code"] for w in row["why"]]), (2, ["alone"]))
        self.assertEqual(activity_view.fresh(self.base), 1)
        activity_rules.choose(self.base, "alone", "never")
        self.assertEqual(self.lines()[0]["level"], 1)

    def test_with_him_there_it_asks_as_before(self):
        self.assertTrue(self.desk().gate("computer", {"op": "click", "on": "1", "window": "Notepad"}))


class NobodyThere(Base):
    def test_another_question_of_a_timed_job(self):
        got = approvals.wait({"summary": "Wants to: install", "wait": 5})
        approvals.answer(next(got)["id"], False, alone=True)
        question = {}
        try:
            while True:
                next(got)
        except StopIteration as end:
            self.assertIs(end.value, False)
        question["alone"] = True
        said = agent_loop.refused(question, False)
        self.assertTrue(said.startswith(f"NOT RUN: {activity.ALONE}"))
        self.assertNotIn("denied", said)
        self.desk("timer-9-1").label("run_command", {"command": "pip install x"}, False, said)
        self.assertEqual(self.lines()[0]["level"], 2)

    def test_what_he_put_on_no_is_not_red(self):
        self.desk("timer-9-1").label("run_command", {"command": "format d:"}, False, "NOT RUN: the user does not allow it")
        self.assertEqual(self.lines()[0]["level"], 1)


class ImportantFiles(Base):
    def base_file(self, folder, name="data.db"):
        p = folder / name
        sqlite3.connect(p).close()
        p.write_text("rows")
        os.utime(p, (time.time() - 90 * 86400,) * 2)
        important.forget()
        return p

    def codes(self):
        return [w["code"] for w in self.lines()[0]["why"]]

    def test_changing_it_in_a_project_is_the_work_deleting_is_not(self):
        p = self.base_file(self.work)
        self.assertIn(p, self.access().important())
        self.desk("timer-9-1").execute("write_file", {"path": str(p), "content": "rows and more rows"})
        self.assertEqual((self.lines()[0]["level"], self.codes()), (1, ["change_project"]))
        activity_rules.choose(self.base, "change_project", "always")      # his to change (12-30 19:11)
        self.assertEqual(self.lines()[0]["level"], 2)
        important.forget()
        self.desk("timer-9-1").execute("delete", {"path": str(p)})
        self.assertEqual((self.lines()[0]["level"], "gone_important" in self.codes()), (2, True))

    def test_a_folder_of_its_own_files(self):
        """His picture of 19:11: a timed job deleted folders the agent had made, "not its own"."""
        for n, his in enumerate((False, True)):
            top = self.work / f"sample_{n}"
            self.desk("timer-9-1").execute("write_file", {"path": str(top / "in" / "a.csv"), "content": "x"})
            if his:
                (top / "his.txt").write_text("his")
            self.desk("timer-9-2").execute("delete", {"path": str(top)})
            self.assertEqual((self.lines()[0]["level"], self.codes()), (2, ["gone_other"]) if his else (1, []))
        from core import diary_say
        self.assertTrue(diary_say.red(self.lines()[0]))
        activity_rules.choose(self.base, "gone_other", "never")      # what he set to never is not red in the diary either
        self.assertFalse(diary_say.red(self.lines()[0]))

    def test_its_own_for_as_long_as_he_set(self):
        p = self.base_file(self.work)
        mine.note(self.base, [p])
        log = self.desk().log
        kind = lambda: log._kind(str(p), {"heart": {p: "a database"}, "fresh": self.access().own_files(), "mine": set(mine.load(self.base))})      # noqa: E731
        self.assertEqual(kind(), "mine")
        file = mine._file(self.base)
        file.write_text(json.dumps({str(p): time.time() - 8 * 86400}))
        self.assertEqual(kind(), "heart")
        self.agent["keep.mine"] = 30
        self.assertEqual(kind(), "mine")

    def test_the_red_lines_of_before(self):
        p = self.base_file(self.work)
        row = lambda: {"run": "r", "id": 1, "codes": [{"code": "change_important", "files": [str(p)], "n": 1}], "files": {"changed": [str(p)]}, "title": "t", "subject": "", "base": 1, "here": 0, "planned": 0, "allowed": "", "ok": 1, "said": ""}      # noqa: E731
        with mock.patch("core.projects.of_path", lambda x: None):
            self.assertEqual(activity_view._judged(self.base, [row()])[0]["level"], 2)
        with mock.patch("core.projects.of_path", lambda x: {"id": 1}):
            self.assertEqual(activity_view._judged(self.base, [row()])[0]["level"], 1)
        mine.note(self.base, [p])
        self.assertEqual(activity_view._judged(self.base, [row()])[0]["level"], 1)


if __name__ == "__main__":
    unittest.main()
