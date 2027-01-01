"""The stack in the real chat (core/stack_chat.py): through web/api_agent.py and core/agent_loop.py with a model that says what stands in a script."""
import json
import os
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import appdb, approvals, notes, plan_view, projects, stack, stack_chat, stack_view, steer, transcript
from tests.test_desk_run import project
from core.options import Options
from tests.fake_chat import Model
from web import api_agent, api_plan

STEPS = ("add_steps", {"steps": [{"what": "read the shop"}, {"what": "run the tests"}, {"what": "write the report"}]})


def end(step, result="it is there", found="yes"):
    return ("step_finished", {"step": step, "looked_for": "x", "result": result, "found": found})


def setUpModule():
    """The soft no before a question has tests of its own (test_switches.py); here the question comes at once."""
    from unittest import mock as _mock
    from core import asking
    p = _mock.patch.object(asking, "soften", lambda access, name, args, question: question)
    p.start()
    unittest.addModuleCleanup(p.stop)


class Chat(unittest.TestCase):
    def setUp(self):
        clean = mock.patch.dict(os.environ)
        clean.start()
        self.addCleanup(clean.stop)
        os.environ.pop("PYTHONPATH", None)
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        top = Path(tmp.name).resolve()
        self.root = project(top / "work")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.server.script, self.server.seen, self.server.sides = [], [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.agent, self.ctx, self.browser = {"learn.on": False, "plan.where": "test", "plan.chat_folder": False}, 32000, []
        self.app = SimpleNamespace(base=top / "app", settings=SimpleNamespace(load=lambda: {"folders": [str(self.root)], "check_edits": False, "agent": self.agent}),
                                   server=SimpleNamespace(status=lambda: {"port": self.server.server_port, "ctx": self.ctx}), model_config=None)
        (self.app.base / "config").mkdir(parents=True)

    def say(self, said, *script, at=None, lost=False):
        """One message of his. at: called with every event. lost = the app was shut hard, the browser has only its texts."""
        self.server.script[:], self.events, first = script, [], len(self.server.seen)
        if lost:
            transcript.forget(self.app.base, "c1")
        self.browser.append({"role": "user", "content": said})
        run = api_agent.run(self.app, self.server.server_port, list(self.browser), None, "c1")
        for ev in run:
            self.events.append(ev)
            if at and at(ev) is False:
                run.close()
                break
        self.told = "".join(e["text"] for e in self.events if e["type"] == "content").strip()
        self.browser.append({"role": "assistant", "content": self.told})
        self.sent = [d["messages"] for d in self.server.seen[first:]]
        for messages in self.sent:                    # every call has its answer, in every chat that was sent
            self.assertEqual([c["id"] for m in messages for c in m.get("tool_calls") or ()], [m["tool_call_id"] for m in messages if m["role"] == "tool"])
        self.assertEqual(self.server.sides, [])       # no model is asked anything beside the work
        return self.sent[-1] if self.sent else []

    def state(self):
        s = stack.Stack()
        s.back(plan_view.load(self.app.base / "config/stack/c1.state.json")["stack"])
        return s

    def plan(self):
        return api_plan.plan_get(self.app, {"query": {"chat": "c1"}})["plan"]

    def click(self, do, number="", what=""):
        item = next((i["id"] for i in self.plan()["items"] if i["number"] == number), None)
        return api_plan.plan_post(self.app, {"body": {"chat": "c1", "do": do, "item": item, "what": what}})["plan"]

    def tools(self, messages):
        return [m["content"] for m in messages if m["role"] == "tool"]

    # ---------- the way through ----------
    def test_ordinary_talk_has_no_plan(self):
        last = self.say("hello", "Hello!")
        self.assertEqual((self.told, self.plan(), len(self.sent)), ("Hello!", None, 1))
        self.assertEqual(last[0]["content"].count(stack.RULES), 1)
        self.assertNotIn("run_command", last[0]["content"])
        self.say("and what is 2 + 2?", "4.")
        self.assertEqual((self.told, self.plan()), ("4.", None))
        names = [t["function"]["name"] for t in self.server.seen[0]["tools"]]
        self.assertEqual([n for n in names if names.count(n) > 1], [])
        self.assertTrue({"step_finished", "add_steps", "need_first", "look_again", "run", "find", "read_file"} <= set(names))
        self.assertFalse({"run_command", "search_files"} & set(names))

    def test_a_job_with_steps(self):
        last = self.say("take care of the shop", STEPS, ("read_file", {"path": "main.py", "want": "*"}), end("1", "main.py starts it"), ("run_command", {"command": "python mian.py"}), end("2", "python main.py works"), end("3"), end("0", "all there"), "All is there.")
        self.assertEqual(self.told, "All is there.")
        got, s = self.tools(last), self.state()
        self.assertTrue(got[0].startswith("Noted: 3 steps."), got[0])
        self.assertIn("1 read the shop -> main.py starts it", got[5])
        self.assertTrue(got[3].startswith("[run_command, call 4: WORKED]\nWORKED: python main.py"), got[3])
        self.assertIn("ran: python main.py", "".join(s.get(3)["log"]))      # what really ran, at the step where it ran
        self.assertIn("call 4: ran", s.get(3)["log"][0])
        self.assertIn("looked at main.py", s.get(2)["log"][0])
        self.assertTrue(s.over)
        p = self.plan()
        self.assertEqual([(i["number"], i["stands"], i["result"]) for i in p["items"]], [("1", "done", "main.py starts it"), ("2", "done", "python main.py works"), ("3", "done", "it is there")])
        self.assertEqual((p["done"], p["total"], p["now"], p["running"], p["where"]), (3, 3, None, False, "The whole job is finished."))

    def test_calls_of_one_turn_stand_at_their_own_step(self):
        self.say("take care of the shop", STEPS, [("list_folder", {"path": "."}), end("1"), ("list_folder", {"path": "tests"})], "Shall I go on?")
        s = self.state()
        self.assertEqual([len(s.get(n)["log"]) for n in (2, 3)], [1, 1])
        self.assertIn("call 4: ", s.get(3)["log"][0])

    def test_a_message_in_between(self):
        self.say("take care of the shop", STEPS, "Which one do you want?")
        last = self.say("the blue one", "Good, blue.", end("1"), "Shall I write it in English?")
        self.assertIn("he has not answered. Go on.", str([m["content"] for m in last]))
        self.assertIn('The user said here: "the blue one', str([m["content"] for m in last]))
        self.assertEqual(self.state().number(self.state().here), "2")      # the message moved nothing
        self.assertEqual(self.state().get(2)["said"], ["the blue one [you answered: Good, blue.]"])    # without the note about the clock
        self.assertEqual(self.plan()["now"], 3)

    def test_a_message_while_it_works(self):
        last = self.say("take care of the shop", STEPS, ("list_folder", {"path": "."}), end("1"), "Shall I go on?",
                        at=lambda ev: steer.add("c1", "the red shop, please") and None if ev["type"] == "tool" and ev["name"] == "list_folder" else None)
        self.assertEqual(self.state().get(2)["said"], ["the red shop, please"])
        self.assertIn(f"{steer.PREFIX}the red shop, please", [m["content"] for m in last])

    def test_it_stops_without_a_word(self):
        self.say("take care of the shop", STEPS, "Done!", "Done!", "Done!", "Done!")
        self.assertEqual(len(self.sent), 5)
        self.assertIn("It stopped at step 1: read the shop", self.told)

    # ---------- clearing, restart ----------
    def test_clearing_and_the_next_message(self):
        self.ctx = 16400
        (self.root / "big.txt").write_text("\n".join(f"row {n} " + "z" * 60 for n in range(55)))
        read = ("read_file", {"path": "big.txt", "want": "*"})
        call = lambda n: ("read_file", {"path": "big.txt", "want": "all", "start_line": 1, "end_line": 50 + n % 6})
        last = self.say("take care of the shop", STEPS, read, end("1", "the shop is blue"), *[call(n) for n in range(24)], "Shall I go on?")
        s = self.state()
        self.assertGreater(s.clears, 0)
        self.assertTrue(last[1]["content"].startswith("[app note, not from the user] Your chat was cleared"), last[1]["content"][:200])
        for x in ("take care of the shop", "the shop is blue", "Step 2: run the tests"):
            self.assertIn(x, last[1]["content"])
        for a, b in zip(self.sent, self.sent[1:]):    # between two clearings nothing that was sent changes
            if b[1]["content"] == a[1]["content"]:
                self.assertEqual(b[:len(a)], a)
        again = self.say("yes", "Good. Which color?")
        self.assertEqual(again[:len(last)], last)     # the next reply goes on with the very same chat
        self.assertEqual(self.state().clears, s.clears)

    def test_look_again_shows_the_same_call(self):
        self.say("take care of the shop", STEPS, ("list_folder", {"path": "."}), "Shall I go on?")
        last = self.say("yes", ("run", {"what": "tests"}), ("look_again", {"call": 3}), ("look_again", {"call": 2}), "Well?")
        got = self.tools(last)
        self.assertIn("call 3: WORKED", got[2])
        self.assertIn("Ran 2 tests in", got[3])
        self.assertIn("main.py", got[4])

    def test_the_app_was_shut_hard(self):
        self.say("take care of the shop", STEPS, ("list_folder", {"path": "."}), end("1", "the shop is blue"), "Shall I go on?")
        last = self.say("yes, go on", ("list_folder", {"path": "tests"}), end("2"), "Well?", lost=True)
        self.assertIn("the shop is blue", last[1]["content"])
        self.assertEqual(last[2]["content"].split("\n")[0], "yes, go on")
        self.assertIn("call 3: WORKED", self.tools(last)[0])      # the numbers go on, call 2 is still the first list
        s = self.state()
        self.assertEqual((s.number(s.here), len(s.kids(None))), ("3", 1))
        self.assertIn("call 3: ", s.get(3)["log"][-1])

    def test_a_new_beginning(self):
        self.say("take care of the shop", STEPS, "Shall I go on?")
        self.browser.clear()
        self.say("something else", "Fine.", lost=True)
        self.assertEqual((len(self.state().nodes), self.plan()), (1, None))

    # ---------- his clicks, Stop ----------
    def test_he_clicks(self):
        self.say("take care of the shop", STEPS, "Shall I go on?")
        p = self.click("go", "3")
        self.assertEqual((p["waiting"], p["items"][2]["pending"]), (1, "it goes here next"))
        self.assertEqual(self.click("drop", "2")["items"][1]["stands"], "not needed")
        p = self.click("add", "3", "ask the boss first")
        self.assertEqual([(i["number"], i["level"]) for i in p["items"]], [("1", 0), ("2", 0), ("3", 0), ("3.1", 1)])
        self.click("add", "", "clean up")
        last = self.say("go on", end("3.1", "the boss says yes"), end("3"), end("4"), end("1"), "Well?")
        self.assertIn("The user", str([m["content"] for m in last]))
        self.assertIn("ask the boss first", str([m["content"] for m in last]))
        s = self.state()
        self.assertEqual(s.number(s.here), "0")
        self.assertEqual([i["stands"] for i in self.plan()["items"]], ["done", "not needed", "done", "done", "done"])
        self.assertEqual(self.plan()["waiting"], 0)

    def test_a_click_while_it_works(self):
        def at(ev):
            if ev["type"] == "tool" and ev["name"] == "list_folder":
                self.click("go", "2")
        last = self.say("take care of the shop", STEPS, ("list_folder", {"path": "."}), end("2"), "Well?", at=at)
        self.assertIn("The user moved you to another step.", str([m["content"] for m in last]))
        self.assertEqual([i["stands"] for i in self.plan()["items"]], ["open", "done", "open"])

    def test_wrong_clicks(self):
        self.say("take care of the shop", STEPS, end("1"), "Well?")
        for do, number, what in (("done", "2", ""), ("drop", "1", ""), ("add", "1", "x y"), ("add", "2", " ")):
            with self.assertRaises(ValueError):
                self.click(do, number, what)

    def test_stop_and_go_on(self):
        self.agent["tool.run_command"] = "ask"
        self.say("take care of the shop", STEPS, end("1", "blue"), ("run", {"what": "tests"}), at=lambda ev: ev["type"] != "approve")
        p = self.plan()
        self.assertEqual((p["running"], p["now"], p["where"]), (False, 3, stack_view.IDLE))
        self.agent["tool.run_command"] = "auto"
        last = self.say("go on", ("run", {"what": "tests"}), end("2"), "Well?")
        self.assertIn(stack_chat.STOPPED, self.tools(last))
        self.assertEqual(self.state().number(self.state().here), "3")

    def test_he_says_no(self):
        self.agent["tool.run_command"] = "ask"
        last = self.say("take care of the shop", STEPS, ("run", {"what": "tests"}), "Well?", at=lambda ev: approvals.answer(ev["id"], False) and None if ev["type"] == "approve" else None)
        self.assertIn("NOT RUN", self.tools(last)[1])
        self.assertIn("The user denied this", self.state().get(2)["log"][0])

    # ---------- reading ----------
    def test_reading_a_long_file(self):
        (self.root / "long.py").write_text("".join(f"def part_{n}(a):\n    return a + {n}\n\n\n" for n in range(40)))
        (self.root / "huge.py").write_text("".join(f"def part_{n}(a):\n    return '{'y' * 70}'\n\n\n" for n in range(400)))
        r = lambda want, path="long.py", **more: ("read_file", {"path": path, "want": want, **more})
        got = self.tools(self.say("look", r("*"), r("*"), r("part_7"), r("zebra"), r("zebra"), r("", start_line=1, end_line=70), r("part_390", "huge.py"), r("part_3", "main.py"), "Well?"))
        self.assertIn("It has 160 lines. The names in it, with line numbers:]\n1 def part_0(a);", got[0])
        self.assertIn("157 def part_39(a)", got[0])
        self.assertNotIn("return a + 20", got[0])
        self.assertIn("return a + 20", got[1])
        self.assertIn("return a + 7", got[2])
        self.assertNotIn("return a + 8", got[2])
        self.assertIn("\"zebra\": these words are not in the file", got[3])
        self.assertIn("return a + 20", got[4])
        self.assertIn("70|", got[5])
        self.assertIn("1561| def part_390(a):", got[6])      # further down than one answer reaches
        self.assertNotIn("[call", got[7])

    def test_lines_in_want(self):
        (self.root / "huge.py").write_text("".join(f"def part_{n}(a):\n    return '{'y' * 70}'\n\n\n" for n in range(400)))
        r = lambda want, **more: ("read_file", {"path": "huge.py", "want": want, **more})
        got = self.tools(self.say("look", r("1561,1562"), r("lines 5-6"), r("part_2", start_line=1, end_line=300), r("part_2", start_line=9, end_line=10), "Well?"))
        rows = lambda text: re.findall(r"(?m)^(\d+)\|", text)
        self.assertEqual([rows(got[n]) for n in (0, 1, 3)], [["1561", "1562"], ["5", "6"], ["9", "10"]])
        self.assertIn("9| def part_2(a):", got[2])
        self.assertLess(len(rows(got[2])), 10)

    # ---------- the checks ----------
    BREAK = ("edit_file", {"path": "office/shipping.py", "old_text": "3.9", "new_text": "4.9"})
    MEND = ("edit_file", {"path": "office/shipping.py", "old_text": "4.9", "new_text": "3.9"})

    def test_a_broken_test_opens_a_step(self):
        said, real = [], stack_chat.live.say
        self.enterContext(mock.patch.object(stack_chat.live, "say", lambda text: said.append(text) or real(text)))
        last = self.say("take care of the shop", STEPS, self.BREAK, end("1"), self.MEND, end("1.1", "mended"), end("1"), "Well?")
        got, s = self.tools(last), self.state()
        self.assertIn("[You are at step 1. Complete?", got[1])
        self.assertIn("Step 1 is not complete yet. The app looked (the tests)", got[2])
        self.assertIn("AssertionError: 4.9 != 3.9", got[2])
        self.assertIn("YOU ARE HERE", got[4])
        self.assertEqual(s.number(s.here), "2")
        self.assertEqual([i["by"] for i in self.plan()["items"]][:2], ["steps", "check"])
        self.assertIn("Before the first change: looking how the project's tests stand", said)      # the status line tells what takes so long
        self.assertIn("Checking whether the step is really done", said)

    def test_what_the_checks_know_is_kept(self):
        self.say("take care of the shop", STEPS, self.BREAK, "Shall I go on?")
        last = self.say("yes", end("1"), "Well?")
        self.assertIn("4.9 != 3.9", self.tools(last)[-1])      # how it was before the change is still known in the next reply

    def test_a_check_asks_nobody(self):
        self.agent["tool.run_command"] = "ask"
        last = self.say("take care of the shop", STEPS, self.BREAK, end("1"), "Well?")
        self.assertFalse([e for e in self.events if e["type"] == "approve"])
        self.assertIn("Noted: step 1 is finished.", self.tools(last)[2])

    def test_commands_are_off(self):
        self.agent["tool.run_command"] = "off"
        last = self.say("take care of the shop", STEPS, self.BREAK, end("1"), "Well?")
        self.assertIn("Noted: step 1 is finished.", self.tools(last)[2])

    def test_a_check_is_no_call_of_the_worker(self):
        last = self.say("take care of the shop", STEPS, self.BREAK, self.MEND, end("1"), ("run", {"what": "tests"}), "Well?")
        self.assertIn("call 5: WORKED]", self.tools(last)[4])
        self.assertNotIn("You ran exactly this before", self.tools(last)[4])

    def test_the_file_that_was_to_be_made(self):
        steps = ("add_steps", {"steps": [{"what": "write the report to report.md"}, {"what": "read it again"}]})
        last = self.say("make a report", steps, end("1"), ("write_file", {"path": "report.md", "content": "all is well"}), end("1.1"), end("1"), "Well?")
        self.assertIn("report.md is not there", self.tools(last)[1])
        self.assertEqual(self.state().number(self.state().here), "2")

    def test_stop_during_a_check(self):
        fit = stack_chat.Fit(self.app.base, "c9", 32000, root=str(self.root), desk=mock.Mock(state="", notes=[], opt=Options({})))
        fit.s.say("a job")
        fit.s.tool("add_steps", STEPS[1])
        with mock.patch.object(stack_chat.live, "stopped", lambda: True), self.assertRaises(stack_chat.NotRun):
            fit.execute(None)("step_finished", end("1")[1])
        self.assertEqual(fit.s.number(fit.s.here), "1")
        with mock.patch.object(stack_chat.live, "stopped", lambda: True), self.assertRaises(stack_chat.NotRun):
            fit.execute(lambda *a: self.fail("it wrote after Stop"))("write_file", {"path": "x.txt", "content": "x"})

    def test_research(self):
        steps = ("add_steps", {"steps": [{"what": "do research on boxes"}, {"what": "write it down"}]})
        last = self.say("which box is best", steps, end("1", "the blue one"), end("1", "the blue one"), "Well?")
        got = self.tools(last)
        self.assertIn("Open about 10 different pages", got[0])
        self.assertTrue(got[1].startswith("Only 0 pages opened so far"), got[1])
        self.assertIn("Noted: step 1 is finished.", got[2])

    def test_pages_of_the_steps_count(self):
        fit = stack_chat.Fit(self.app.base, "c9", 32000)
        fit.s.say("do research on boxes")
        fit.s.tool("add_steps", STEPS[1])
        for n in range(6):
            fit.s.here["log"].append(f"call {n}: looked at https://a.b/{n}")
        for n in "123":
            fit.s.tool("step_finished", end(n)[1])
        self.assertEqual(fit.few_pages(end("0")[1]), "")

    # ---------- the start of a chat ----------
    def test_old_settings_do_no_harm(self):
        self.agent.update({"lang.way": "old", "plan.on": True, "plan.review": "all", "memory.age": 3, "sheet.make": "auto"})
        self.say("take care of the shop", STEPS, end("1"), "Shall I go on?")
        self.assertEqual(self.plan()["done"], 1)

    def test_an_old_chat_goes_on(self):
        """Its history was written by an earlier version: another system text, other tools, notes of the app in between."""
        old = [{"role": "user", "content": "make a shop\n__NOTE__ [app note] (From memory.) Goal: a shop"},
               {"role": "assistant", "content": "", "tool_calls": [{"id": "a", "type": "function", "function": {"name": "make_tasks", "arguments": "{}"}}, {"id": "b", "type": "function", "function": {"name": "run_command", "arguments": "{\"command\": \"dir\"}"}}]},
               {"role": "tool", "tool_call_id": "a", "content": "ok"}, {"role": "tool", "tool_call_id": "b", "content": "[run_command, call 2: WORKED]\nmain.py"},
               {"role": "user", "content": "[app note] From memory: go on"}, {"role": "assistant", "content": "The shop is there."}]
        transcript.save(self.app.base, "c1", "You use make_tasks first.", old, [{"type": "function", "function": {"name": "make_tasks", "parameters": {}}}])
        self.browser += [{"role": "user", "content": "make a shop"}, {"role": "assistant", "content": "The shop is there."}]
        last = self.say("now take care of it", STEPS, ("list_folder", {"path": "."}), end("1"), "Shall I go on?")
        self.assertNotIn("make_tasks first", last[0]["content"])
        self.assertIn(stack.RULES, last[0]["content"])
        self.assertIn("[run_command, call 2: WORKED]", self.tools(last)[1])
        self.assertIn("call 4: WORKED]", self.tools(last)[3])
        self.assertEqual((self.plan()["said"], self.plan()["done"]), (["now take care of it"], 1))
        self.assertEqual(self.say("yes", "Fine. Which color?")[:len(last)], last)

    def test_two_jobs_in_one_chat(self):
        self.say("take care of the shop", STEPS, end("1"), end("2"), end("3"), end("0", "all there"), "All is there.")
        self.say("now the garden", ("add_steps", {"steps": [{"what": "dig"}, {"what": "plant"}]}), end("1"), "Shall I go on?")
        p = self.plan()
        self.assertEqual((p["said"], p["done"], p["total"]), (["now the garden"], 1, 2))

    def test_notes_and_thinking(self):
        appdb.open_db(self.app.base)
        notes.add(self.app.base, "The shop is blue.")
        number = projects.find_or_make("the shop", str(self.root))
        notes.add(self.app.base, "The door is red.", number)
        first = self.say("hello", "Hello!")
        self.assertIn("The shop is blue.", first[0]["content"])
        self.assertIn("The door is red.", first[0]["content"])
        notes.add(self.app.base, "Later.")
        self.assertEqual(self.say("and now?", "Well.")[0], first[0])      # the start of a chat never changes on the way

    def test_without_tools_it_is_a_plain_chat(self):
        self.off = {a: "off" for a in ("read", "change", "delete", "run", "web")}
        with mock.patch.object(self.app.settings, "load", lambda: {"permissions": self.off, "trim_at": 30}):
            self.server.script[:] = []
            events = list(api_agent.run(self.app, self.server.server_port, [{"role": "user", "content": "hello"}], None, "c3"))
        self.assertFalse(self.server.seen)            # no tools were sent
        self.assertEqual(len(self.server.sides), 1)
        self.assertEqual(events[-1]["type"], "content")
        self.assertFalse((self.app.base / "config/stack").exists())

    def test_the_app_was_shut_while_it_worked(self):
        self.say("take care of the shop", STEPS, "Shall I go on?")
        path = plan_view.place(self.app.base, "c1")
        plan_view.save(path, {**plan_view.load(path), "running": True, "where": "Working", "at": 1})
        self.assertEqual((self.plan()["running"], self.plan()["where"]), (False, stack_view.IDLE))


if __name__ == "__main__":
    unittest.main()
