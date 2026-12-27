"""The tests with the real model (tasks/stack_try.py, tasks/chat_try.py), played here by a script in place of the model."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import options, permissions, stack
from core.policy import NotRun
from tasks import chat_try, playroom, stack_try, worker
from tasks.long_jobs import JOBS

STEPS = ("add_steps", {"steps": [{"what": "look at it"}, {"what": "write it"}]})


def finished(step, result="done it"):
    return ("step_finished", {"step": step, "looked_for": "it", "result": result, "found": "yes"})


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        (self.top / "app" / "config").mkdir(parents=True)
        self.settings = {"folders": [str(self.top)], "any_folder": True, "agent": {"file.outside.change": "yes", "lang.way": "stack"}}
        self.app = SimpleNamespace(base=self.top / "app", settings=SimpleNamespace(load=lambda: self.settings), server=SimpleNamespace(status=lambda: {"port": 1, "ctx": 60000}))
        play = mock.patch.object(playroom, "PLAY", self.top / "play")
        play.start()
        self.addCleanup(play.stop)

    def out(self, name):
        folder = self.top / name
        folder.mkdir()
        return folder


class Room(Base):
    def test_nothing_leaves_it(self):
        was = json.dumps(self.settings)
        w = playroom.room(self.app, {"a/b.txt": "one"})
        self.assertEqual(playroom.read(w.root, "a/b.txt"), "one")
        self.assertTrue(all(options.known(k) and w.access.opt(k) == "no" for k in playroom.SHUT))
        self.assertFalse(w.access.any)
        asked = []
        self.assertIn("error", worker.do(w.desk, "write_file", {"path": str(self.top / "x.txt"), "content": "x"}, asked))
        self.assertFalse((self.top / "x.txt").exists())
        worker.do(w.desk, "write_file", {"path": "c.txt", "content": "x"}, asked)
        self.assertEqual(playroom.read(w.root, "c.txt"), "x")
        self.assertEqual(json.dumps(self.settings), was)
        self.assertNotEqual(playroom.folder({}), playroom.folder({}))

    def test_the_tools(self):
        self.assertEqual([x["function"]["name"] for x in worker.specs()], list(worker.NAMES))
        self.assertNotIn("why", json.dumps([x["function"]["parameters"] for x in worker.specs()]))
        self.assertIn("no tool", worker.do(None, "run_command", {}, []))


class Stack(Base):
    def play(self, out, *script, only=("twelve",), **use):
        script, self.seen = list(script), []

        def answer(port, chat, tools, end, stop, think=0):
            self.seen.append(json.loads(json.dumps([chat, tools])))
            x = script.pop(0) if script else "Done."
            if isinstance(x, type):
                raise x()
            return {"text": x, "think": "", "calls": []} if isinstance(x, str) else {"text": "", "think": "hm", "calls": [{"id": "", "name": x[0], "arguments": json.dumps(x[1])}]}
        with mock.patch.object(worker, "answer", answer):
            stack_try.run(self.app, out, only, use={"window": 60000, **use})
        return (out / "summary.md").read_text(encoding="utf-8")

    def test_the_model_alone(self):
        """use bare: nothing of the steps, the planner or the checks reaches it; what he says in between does."""
        said = self.play(self.out("bare"), ("list_folder", {"path": "."}), "Shall I go on?", "All done.", bare=True, plan=True)
        chat, tools = self.seen[-1]
        self.assertFalse({x["function"]["name"] for x in tools} & set(stack.NAMES))
        self.assertIn("read_file", [x["function"]["name"] for x in tools])
        self.assertNotIn(stack.RULES, chat[0]["content"])
        self.assertNotIn("step", next(m["content"] for m in chat if m["role"] == "tool"))
        self.assertIn("You decide", chat[-1]["content"])
        self.assertIn("finished", said)
        self.assertNotIn("PLANNER", said)
        old = stack_try.alone([{"role": "system", "content": "s"}, *({"role": "tool", "content": "x" * 9000} for _ in range(12))], 30000)
        self.assertTrue(old[1]["content"].startswith("[an old answer") and old[-1]["content"].startswith("xxx"))

    def test_a_run_and_going_on_with_it(self):
        good = JOBS["twelve"]["good"]
        edits = [("edit_file", {"path": n, "old_text": a, "new_text": b}) for n, pairs in good[list(good)[0]].items() for a, b in pairs]
        out = self.out("2026-12-24_000001")
        said = self.play(out, STEPS, ("read_file", {"path": "todo.md", "want": "*"}), *edits, ("run", {"what": "tests"}), finished("1"), worker.OutOfTime)
        self.assertNotIn("BROKE", said)
        self.assertRegex(said, r"## twelve: 3 of 14 right; out of time, .* stood at 2")
        page = (out / "twelve.md").read_text(encoding="utf-8")
        self.assertRegex(page, r"Ran \d+ tests")
        chat, tools = self.seen[0]
        self.assertTrue(stack.RULES in chat[0]["content"] and worker.ASK in chat[0]["content"])
        self.assertEqual({t["function"]["name"] for t in tools}, stack.NAMES | {"list_folder", "read_file", "write_file", "edit_file", "delete", "run", "find", "change_where"})
        next((self.top / "play").iterdir()).rename(self.top / "play" / "1224_000001")      # the folder of a run is named after its time
        said = self.play(self.out("2026-12-24_000002"), finished("2"), finished("0"), "All is done.", **{"from": "2026-12-24_000001"})
        self.assertRegex(said, r"3 of 14 right; finished, .* 3 turns")
        self.assertIn("Step 2: write it", self.seen[0][0][1]["content"])

    def test_dry_and_a_wrong_name(self):
        said = self.play(self.out("dry"), ("run", {"what": "command", "target": "ghidra --help"}), "That is all.", only=("dry_ghidra",))
        self.assertRegex(said, r"## dry_ghidra: \d+ of \d+ right; finished")
        self.assertFalse((self.top / "play").exists())
        with self.assertRaises(ValueError):
            self.play(self.out("none"), only=("bakery",))


class Model(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        d, me = json.loads(self.rfile.read(int(self.headers["Content-Length"]))), self.server
        me.seen.append(d)
        x = me.script.pop(0) if me.script else "Ready."
        if callable(x):
            x = x()
        delta = {"content": x} if isinstance(x, str) else {"tool_calls": [{"index": 0, "id": f"c{len(me.seen)}", "function": {"name": x[0], "arguments": json.dumps(x[1])}}]}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": delta}]}).encode() + b"\n\ndata: [DONE]\n\n")


class Chat(Base):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.server.script, self.server.seen = [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        port = mock.patch.object(chat_try, "port_of", lambda app: self.server.server_port)
        port.start()
        self.addCleanup(port.stop)

    def play(self, talk, *script, **more):
        self.server.script[:], out = script, self.out(f"out{len(list(self.top.glob('out*')))}")
        was = json.dumps(self.settings)
        chat_try.run(self.app, out, (talk,), **more)
        self.assertEqual(json.dumps(self.settings), was)
        self.assertEqual([p.name for p in (self.top / "app").rglob("*") if p.is_file()], [])       # nothing of it in his app
        return (out / "summary.md").read_text(encoding="utf-8"), (out / f"{talk}.md").read_text(encoding="utf-8")

    def test_small_talk(self):
        said, page = self.play("small_talk", "I am your assistant.", "What do you call a pile of cats? A meowtain.", "Glad you liked it.")
        self.assertIn("right after 3 of 3 messages", said, page)
        self.assertIn("## small_talk: 2 of 2 right; finished", said)

    def test_files(self):
        said, page = self.play("files", ("read_file", {"path": "opening.txt", "want": "saturday"}), "On Saturday from 10 to 14.", ("read_file", {"path": "shop/prices.csv", "want": "*"}), "Together 3.50.")
        self.assertIn("right after 2 of 2 messages", said, page)
        self.assertIn("## files: 3 of 3 right; finished", said)
        self.assertIn("saturday 10 to 14", page)

    def test_wishes_with_a_question_in_between(self):
        look = ("read_file", {"path": "main.py", "want": "*"})
        said, page = self.play("wishes", look, look, look, look, "It is closed on Sundays.", "All three are there.", ("edit_file", {"path": "shop/prices.csv", "old_text": "plum,0.80", "new_text": "plum,1.90"}), "The plum costs 1.90 now.")
        self.assertIn("[the user, while it works] short question in between", page)
        self.assertIn("right after 2 of 2 messages", said, page)
        self.assertIn("not right: cheapest, list", said)

    def test_a_lost_place_is_seen(self):
        said, page = self.play("steps", STEPS, *["I am tired."] * 12)
        self.assertRegex(said, r"place WRONG, it stopped in the middle, at 1")

    def test_stop_and_an_error(self):
        asked = iter([False, False, False, True])
        said, page = self.play("steps", *[("list_folder", {"path": "."})] * 30, stop=lambda: next(asked, True))
        self.assertIn("; stopped,", said)
        with mock.patch.object(chat_try, "turn", side_effect=KeyError("x")):
            self.assertIn("BROKE: KeyError", self.play("steps")[0])

    def test_outside_is_shut(self):
        here = chat_try.App(self.app, self.top / "b", self.top / "r")
        access = permissions.Access(here)
        with self.assertRaises(NotRun):
            access.writable(str(self.top / "x.txt"))
        here.settings.update(any_folder=True)
        self.assertEqual(self.settings["folders"], [str(self.top)])


if __name__ == "__main__":
    unittest.main()
