"""The language (core/lang): the tables are whole, a job can be killed and goes on, and USE A TOOL gets through whatever a tool does."""
import json
import os
import random
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from core import permissions, runner, undo
from core.lang import ask as asking
from core.lang import engine as e
from core.lang import patience, signs, tools
from core.loops.engine import END, Loop, Stopped
from tasks import lang_world


class App:
    def __init__(self, base, **settings):
        self.base, self.settings = base, mock.Mock(load=lambda: settings)


class Told:
    """A model that answers what the test says: a list in order, or a function of the question."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, question, shape, system="", think=False, tokens=0):
        self.asked.append(question)
        if not self.answers:
            raise ValueError("no answer left")
        a = self.answers[0] if callable(self.answers[0]) else self.answers.pop(0)
        a = a(question, shape) if callable(a) else a
        if isinstance(a, Exception):
            raise a
        return a


class World(unittest.TestCase):
    def setUp(self):
        whole = mock.patch.object(e, "active", lambda: {})       # the first version of each piece, unless a test names another
        whole.start()
        self.addCleanup(whole.stop)
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        top = Path(self.tmp.name).resolve()
        self.top, self.root = top, top / "work"
        self.bin = lang_world.build(self.root)
        old = os.environ["PATH"]
        os.environ["PATH"] = f"{self.bin}{os.pathsep}{old}"
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        self.app = App(top / "app", folders=[str(self.root)])
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))
        self.slept, self.kept = [], {}

    def test_a_word_of_code_is_no_program(self):
        self.assertIsNone(signs.read("The term 'def' is not recognized as the name of a cmdlet, function"))
        self.assertEqual(signs.read("The term 'ffmpeg' is not recognized as the name of a cmdlet")["what"], "the program ffmpeg")

    def test_a_script_nobody_wrote(self):
        self.assertEqual(tools.no_script("python save.py --all", self.top), "save.py")
        (self.top / "save.py").write_text("")
        self.assertEqual(tools.no_script("python save.py --all", self.top), "")
        self.assertEqual(tools.no_script("python -m unittest", self.top), "")

    def test_a_repaired_call_never_changes_what_is_written(self):
        """12-23: a write to a wrong path was "repaired": books.py was overwritten with the words REPLACE_WITH_FULL_FILE_CONTENT."""
        (self.root / "books.py").write_text("keep me")
        way = {"cause": "x", "way": "call it differently", "inputs": {"path": "books.py", "content": "REPLACE_WITH_FULL_FILE_CONTENT"}, "kind": "know", "what": "x"}
        job = self.job(lambda *a, **k: way, box=self.box())
        e.run(job, "use_tool", {"tool": "write_file", "inputs": {"path": str(self.root), "content": "borrower"}, "why": "x"})
        self.assertEqual((self.root / "books.py").read_text(), "keep me")

    def test_long_python_in_a_command(self):
        """12-23: line breaks came as \\\\n, "for x in p:\\\\n" was read as drive p, and quotes got lost on the way through the shell."""
        box = self.box()
        for code in ('import os\nfor p in [1, 2]:\n    print("it is", p)\nopen("made.txt", "w").write("x")', "import os\\nfor p in [1, 2]:\\n    print('it is', p)", 'for p in [1, 2]:\n    print(\\"it is\\", p)'):
            got = box.call(box.card("run_command"), {"command": f'python -c "{code}"'})
            self.assertEqual(got.state, "ok", got.text)
            self.assertIn("it is 2", got.text)
        self.assertIsNone(tools.inline('python -c "print(1)"'))
        self.assertIsNone(tools.inline("python make.py"))
        seen = []
        box.asked_gate = lambda name, args: seen.append(args["command"])
        box.gate(box.card("run_command"), {"command": "python -c \"for p in [1]:\\n    print(p)\""})
        self.assertIn("[1]:\n    print(p)", seen[0])                       # the gate reads the code itself, not a file name

    def box(self, **more):
        return tools.Box(self.desk.execute, self.desk.gate, desk=self.desk, load=self.kept.get, keep=self.kept.__setitem__, **{"quiet": 2.5, "asks": 1, "look": .3, **more})

    def job(self, model=None, **more):
        box = more.pop("box", None) or self.box()
        return e.Job(ask=model or Told(), box=box, root=self.root, path=more.pop("path", self.top / "job.json"), sleep=self.slept.append, **more)

    def use(self, tool, inputs=None, model=None, job=None, **args):
        job = job or self.job(model)
        out = e.run(job, "use_tool", {"tool": tool, "inputs": inputs or {}, **args})
        self.steps = [t["step"] for t in job.d["root"]["trace"]]
        return out


S = lambda run, ways, over="z", most=1: e.app("x", run, ways, most, over)   # noqa: E731
Z = e.app("end", lambda s: ("ok", ""), {"ok": END}, 1, END)
FIVE = {"done": "z", "partly": "z", "need": "z", "other": "z", "impossible": "z"}


def loop(**steps):
    return Loop("t", "t", "t", "a", "z", 1, {"z": Z, **steps})


class Tables(unittest.TestCase):
    def test_every_piece_is_whole(self):
        for name in e.every():
            for version in e.versions(name):
                piece = e.load(name, {name: version})
                self.assertEqual(e.check(piece.table()), [], f"{name} {version}")
                self.assertEqual((piece.NAME, bool(piece.WHAT), bool(piece.WHY)), (name, True, True))

    def test_a_forgotten_outcome_is_refused(self):
        c = lambda ways: loop(a=e.call("x", "use_tool", lambda s: {}, ways, 1, "z"))   # noqa: E731
        self.assertEqual(e.check(c(FIVE)), [])
        for gone in FIVE:
            self.assertIn(f'"{gone}"', " ".join(e.check(c({k: v for k, v in FIVE.items() if k != gone}))))
        self.assertIn("no piece nix", " ".join(e.check(loop(a=e.call("x", "nix", lambda s: {}, FIVE, 1, "z")))))


class Walking(unittest.TestCase):
    """Small made-up pieces, so only the walker is looked at."""

    def setUp(self):
        self.pieces = {}
        real = e.load
        fake = lambda name, use=None: mock.Mock(table=lambda: self.pieces[name]) if name in self.pieces else real(name, use)   # noqa: E731
        p = mock.patch.object(e, "load", fake)
        p.start()
        self.addCleanup(p.stop)

    def test_a_piece_inside_a_piece_and_its_outcome(self):
        self.pieces["inner"] = loop(a=S(lambda s: s.end("partly", result="half", why="tired"), {"partly": "z"}))
        self.pieces["outer"] = loop(a=e.call("x", "inner", lambda s: {"n": 1}, FIVE, 1, "z", take=lambda s, out: s.end("done", result=out["result"])))
        job = e.Job({}, ask=None)
        self.assertEqual(e.run(job, "outer", {}), {"is": "done", "result": "half"})
        self.assertEqual([(t["level"], t["step"]) for t in e.trail(job.d["root"])], [(0, "a"), (1, "a"), (1, "z"), (0, "z")])

    def test_no_result_is_never_silence(self):
        self.pieces["outer"] = loop(a=S(lambda s: 1 / 0, {"ok": "z"}))
        self.assertEqual(e.run(e.Job({}), "outer", {})["is"], "impossible")

    def test_a_piece_that_calls_itself_ends(self):
        self.pieces["outer"] = loop(a=e.call("x", "outer", lambda s: {}, FIVE, 1, "z", take=lambda s, out: s.end(out["is"], why=out["why"])))
        self.assertIn("too deep", e.run(e.Job({}), "outer", {})["why"])

    def test_waits_for_the_user_and_goes_on_there(self):
        ran = []

        def asks(s):
            return s.end("done", result=s.ask_user("red or blue?", ["red", "blue"]))
        self.pieces["inner"] = loop(a=S(lambda s: (ran.append(1), ("ok", ""))[1], {"ok": "b"}), b=S(asks, {"done": "z"}))
        self.pieces["outer"] = loop(a=e.call("x", "inner", lambda s: {}, FIVE, 1, "z", take=lambda s, out: s.end("done", result=out["result"])))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "j.json"
            got = e.run(e.Job(path=path), "outer", {})
            self.assertEqual((got["is"], got["question"]), ("waiting", "red or blue?"))
            job = e.Job(path=path)                    # the app was started anew meanwhile
            e.answer(job, "blue")
            self.assertEqual(e.run(job, "outer", {})["result"], "blue")
        self.assertEqual(len(ran), 1)                 # what was done before the question is not done again

    def test_killed_anywhere_it_goes_on(self):
        """Killed at every single step in turn: the end is the same, and no finished step runs twice."""
        def make(log):
            def step(name, to):
                return S(lambda s: (log.append(name), s.tray["notes"].append(name), ("ok", ""))[2], {"ok": to})
            self.pieces["inner"] = loop(a=step("ia", "b"), b=step("ib", "c"), c=S(lambda s: s.end("done", result="".join(s.tray["notes"])), {"done": "z"}))
            self.pieces["outer"] = loop(a=step("a", "b"), b=e.call("x", "inner", lambda s: {}, FIVE, 1, "c", take=lambda s, out: s.d.update(got=out["result"])) if False else e.call("x", "inner", lambda s: {}, {**FIVE, "done": "c"}, 1, "z"),
                                        c=step("c", "d"), d=S(lambda s: s.end("done", result="".join(s.tray["notes"])), {"done": "z"}))
        for kill in range(1, 14):
            with tempfile.TemporaryDirectory() as tmp:
                log, saves, path = [], [0], Path(tmp) / "j.json"
                make(log)
                job, save = e.Job(path=path), e.Job.save

                def dying(me):
                    saves[0] += 1
                    if saves[0] == kill:
                        raise KeyboardInterrupt      # the power goes before this is written down
                    save(me)
                with mock.patch.object(e.Job, "save", dying):
                    try:
                        e.run(job, "outer", {})
                    except KeyboardInterrupt:
                        pass
                out = e.run(e.Job(path=path), "outer", {})
                self.assertEqual(out["result"], "aiaibc", kill)
                self.assertLessEqual(len(log), 5, kill)  # only the one step that was running may run again

    def test_rubbish(self):
        """400 random tables with random outcomes, faults and questions: always one of the five, never a hang."""
        for seed in range(400):
            r = random.Random(seed)
            names = list("abcdef")

            def wild(s, r=r):
                x = r.random()
                if x < .15:
                    raise RuntimeError("boom")
                if x < .25:
                    s.ask({"q": 1} and "q", asking.o(a=asking.T))
                if x < .3:
                    s.ask_user(f"q{r.randint(0, 9)}")
                if x < .5:
                    s.end(r.choice(list(e.OUTCOMES)), why="w", result="r")
                return r.choice(["ok", "no", "odd"]), None
            for piece in ("one", "two", "three"):
                steps = {}
                for i, n in enumerate(names):
                    later = [*names[i + 1:], "z"]
                    if r.random() < .3:
                        steps[n] = e.call("x", r.choice(["one", "two", "three"]), lambda s: {}, {o: r.choice([*names, "z"]) for o in e.OUTCOMES}, r.randint(1, 2), r.choice(later))
                    else:
                        steps[n] = e.app("x", wild, {o: r.choice([*names, "z"]) for o in ("ok", "no")}, r.randint(1, 2), r.choice(later))
                self.pieces[piece] = loop(**steps)
            limit = [0]

            def model(*a, **k):
                limit[0] += 1
                return r.choice([{"a": "x"}, {}, None, "text", {"b": 1}])
            with mock.patch.object(e, "DEEPEST", 4):
                out = e.run(e.Job({}, ask=model, user=lambda q, c: "yes"), "one", {})
            self.assertIn(out["is"], e.OUTCOMES, seed)


class Asking(unittest.TestCase):
    SHAPE = asking.o(a=asking.T)

    def ask(self, *answers, ok=None, question="q", **more):
        self.model, self.slept = Told(*answers), []
        job = e.Job({}, ask=self.model, sleep=self.slept.append, **more)
        self.s = e.State(job, {}, "t")
        return self.s.ask(question, self.SHAPE, ok=ok)

    def test_a_slip_is_put_right_without_a_new_think(self):
        """12-23: a missing quote cost 25 s of new thinking, and the new answer had another slip."""
        seen = []

        def model(question, shape, system="", think=False, tokens=0):
            seen.append((think, question))
            return {"a": f"answer {len(seen)}"}
        wrongs = iter(["the bracket is missing", "exactly this was tried already", ""])
        got = asking.ask(e.State(e.Job({}, ask=model), {}, "x"), "q", self.SHAPE, think=True, ok=lambda g: next(wrongs))
        self.assertEqual((got, [t for t, _q in seen]), ({"a": "answer 3"}, [True, False, True]))
        self.assertIn('Your last answer was:\n{"a": "answer 1"}', seen[1][1])

    def test_ways_to_go_wrong(self):
        good = {"a": "x"}
        self.assertEqual(self.ask(good), good)
        self.assertEqual(self.ask(ValueError("cut off"), good), good)
        self.assertIn("Keep it short", self.model.asked[1])
        self.assertEqual(self.ask({"b": 1}, good), good)
        self.assertIn("asked form", self.model.asked[1])
        self.assertEqual(self.ask(good, {"a": "y"}, ok=lambda g: "" if g["a"] == "y" else "x is wrong"), {"a": "y"})
        self.assertIn("x is wrong", self.model.asked[1])

    def test_the_same_refused_answer_again_ends_it(self):
        self.assertEqual(self.ask({"a": "x"}, {"a": "X"}, {"a": "y"}, ok=lambda g: "" if g["a"] == "y" else "no"), {})
        self.assertEqual(len(self.model.asked), 2)

    def test_too_long_cuts_the_lists_not_the_question(self):
        self.ask(ValueError("the request exceeds the available context size"), {"a": "x"}, question=["What?", asking.Many(f"row {i}" for i in range(100))])
        self.assertIn("What?", self.model.asked[1])
        self.assertIn("50 more left out", self.model.asked[1])

    def test_a_model_that_is_away_is_waited_for(self):
        self.assertEqual(self.ask(ConnectionRefusedError("no"), urllib.error.URLError("refused"), {"a": "x"}), {"a": "x"})
        self.assertEqual(sum(self.slept), 20)
        with self.assertRaises(e.Waiting):            # and then the user is told
            self.ask(lambda q, s: ConnectionRefusedError("no"))

    def test_a_command_keeps_its_line_breaks(self):
        self.assertEqual(asking.fit({"a": "x\n  y"}, asking.o(a=asking.RAW)), {"a": "x\n  y"})
        self.assertNotIn("raw", json.dumps(asking.clean(asking.o(a=asking.l(asking.RAW, 3)))))


class TheRealAsker(unittest.TestCase):
    def serve(self, pieces):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        test = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                test.body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()
                try:
                    for n, p in enumerate(pieces):
                        self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {"content": p}}]}).encode() + b"\n\n")
                        test.sent = n
                except OSError:
                    pass

            def log_message(self, *a):
                pass
        server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def test_it_reads_and_cuts_nonsense(self):
        from core.lang import app
        self.assertEqual(app.asker(self.serve(['{"a": ', '"x"}']))("q", {}), {"a": "x"})
        with self.assertRaisesRegex(ValueError, "again and again"):
            app.asker(self.serve(['{"a": "'] + ["\\\\n   "] * 200000))("q", {})
        self.assertLess(self.sent, 199999)
        with self.assertRaises(Stopped):
            app.asker(self.serve(['{"a": "', "b"]), lambda: True)("q", {})
        rows = "\n".join(f"apple{i},1.{i}" for i in range(400)) + "\n" + "-" * 90
        self.assertFalse(any(app.runaway(rows[:n]) for n in range(600, len(rows), 97)))


class Signs(unittest.TestCase):
    def test_known(self):
        for text, kind, what in [("Traceback\nModuleNotFoundError: No module named 'openpyxl'", "missing", "openpyxl"), ("'ffmpeg' is not recognized as an internal or external command", "missing", "ffmpeg"),
                                 ("The term 'node' is not recognized as the name of a cmdlet", "missing", "node"), ("sh: 1: frob: not found", "missing", "frob"), ("Error: Java 21 required", "missing", "Java 21"),
                                 ("OSError: [Errno 98] Address already in use", "broken", "port"), ("[WinError 32] The process cannot access the file because it is being used by another process", "broken", "holds"),
                                 ("No space left on device", "broken", "full"), ("Another installation is in progress", "broken", "still running"), ("This needs administrator privileges", "user", "administrator"),
                                 ("Please sign in to continue", "user", "sign in"), ("[Errno 2] No such file or directory: 'x.csv'", "know", "x.csv")]:
            got = signs.read(text)
            self.assertIsNotNone(got, text)
            self.assertEqual(got["kind"], kind, text)
            self.assertIn(what, got["what"])
        self.assertIsNone(signs.read("KeyError: 'price'"))


class UseATool(World):
    # ---- ten built-in calls, each broken another way
    def test_01_an_input_is_missing_and_known(self):
        job = self.job(Told({"known": True, "inputs": {"path": "notes.txt"}, "not_known": ""}))
        job.tray["notes"].append("the list is in notes.txt")
        self.assertIn("butter", self.use("read_file", job=job)["result"])

    def test_02_an_input_is_missing_and_not_known(self):
        out = self.use("read_file", model=Told({"known": False, "inputs": {}, "not_known": "which file"}))
        self.assertEqual((out["is"], out["kind"], out["what"]), ("need", "know", "which file"))

    def test_03_the_wrong_kind_is_made_right(self):
        self.assertIn("bread", self.use("read_file", {"path": "notes.txt", "start_line": "2", "end_line": "2"})["result"])

    def test_04_a_name_with_a_slip(self):
        self.assertIn("close my old account", self.use("read_file", {"path": "leter_to_the_bank.txt"})["result"])

    def test_05_the_text_to_change_is_not_there(self):
        out = self.use("edit_file", {"path": "notes.txt", "old_text": "milc", "new_text": "oat milk"},
                       Told({"cause": "a slip", "way": "call it differently", "inputs": {"path": "notes.txt", "old_text": "milk", "new_text": "oat milk"}, "kind": "know", "what": ""}))
        self.assertEqual(out["is"], "done")
        self.assertIn("oat milk", (self.root / "notes.txt").read_text())

    def test_06_a_package_is_missing(self):
        out = self.use("run_command", {"command": 'python3 -c "import nosuchpackage"' if os.name != "nt" else 'python -c "import nosuchpackage"'})
        self.assertEqual((out["is"], out["kind"], out["what"]), ("need", "missing", "the Python package nosuchpackage"))

    def test_07_a_program_is_missing(self):
        out = self.use("run_command", {"command": "frobnicate now"})
        self.assertEqual((out["kind"], out["what"]), ("missing", "the program frobnicate"))

    def test_08_failed_tests_are_a_result(self):
        (self.root / "shop" / "prices.csv").write_text("name,price\napple,9\n")
        out = self.use("run_command", {"command": f'"{os.sys.executable}" -m unittest test_report', "cwd": str(self.root / "shop")})
        self.assertEqual((out["is"], out["news"]), ("done", True))

    def test_09_it_works_but_the_file_is_not_there(self):
        out = self.use("run_command", {"command": "echo fine"}, Told({"cause": "echo writes nothing", "way": "it can not work", "inputs": {"command": "x"}, "kind": "know", "what": ""}), expect={"file": "report.txt"})
        self.assertEqual(out["is"], "impossible")
        self.assertIn("report.txt is not there", " ".join(out["tried"]))

    def test_10_a_very_long_answer(self):
        out = self.use("run_command", {"command": f'"{os.sys.executable}" -c "print(\'line of text \' * 900)"'})
        self.assertEqual(out["is"], "done")
        self.assertLess(len(out["result"]), 7000)
        self.assertIn("left out", out["result"])

    def test_the_same_failed_call_is_not_made_again(self):
        same = {"cause": "?", "way": "call it differently", "inputs": {"command": "exit 3"}, "kind": "know", "what": ""}
        out = self.use("run_command", {"command": "exit 3"}, Told(same, same, same))
        self.assertEqual(out["is"], "impossible")
        self.assertEqual(self.steps.count("run"), 1)

    # ---- programs nobody knows
    CARD = {"about": "counts words", "inputs": [{"name": "file", "type": "text", "needed": True, "about": "the text"}, {"name": "out", "type": "text", "needed": True, "about": "the count"}],
            "call": [["--in", "{file}"], ["--to", "{out}"]], "once": False}

    def test_a_stranger_is_read_and_remembered(self):
        model = Told(self.CARD)
        out = self.use("wordcrab", {"file": str(self.root / "notes.txt"), "out": str(self.root / "n.txt")}, model, expect={"file": "n.txt"})
        self.assertEqual(out["is"], "done")
        self.assertIn("--to", model.asked[0])         # it saw the program's own help
        self.assertEqual((self.root / "n.txt").read_text(), "5")
        self.assertNotIn("trial", self.kept["wordcrab"])
        self.assertEqual(self.use("wordcrab", {"file": str(self.root / "notes.txt"), "out": str(self.root / "m.txt")}, job=self.job(path=self.top / "2.json"))["is"], "done")      # no question this time

    def test_a_wrong_card_is_written_again(self):
        self.kept["wordcrab"] = {"name": "wordcrab", "kind": "program", "program": str(self.bin / "wordcrab"), "about": "", "inputs": {"file": {"type": "string", "need": True}, "out": {"type": "string", "need": True}},
                                 "call": [["-i", "{file}"], ["-o", "{out}"]]}
        out = self.use("wordcrab", {"file": str(self.root / "notes.txt"), "out": str(self.root / "n.txt")}, Told(self.CARD))
        self.assertEqual((out["is"], self.kept["wordcrab"]["call"][0]), ("done", ["--in", "{file}"]))

    def test_values_can_not_bring_a_command(self):
        self.kept["wordcrab"] = {"name": "wordcrab", "kind": "program", "program": str(self.bin / "wordcrab"), "about": "", "inputs": {"file": {"type": "string", "need": True}}, "call": [["{file}"]]}
        line = self.box().line(self.kept["wordcrab"], {"file": "x'; touch hacked #"})
        os.name == "nt" or os.system(f"cd {self.root} && {line} 2>/dev/null")
        self.assertFalse((self.root / "hacked").exists())

    def test_a_program_that_says_nothing_about_itself(self):
        self.assertIn("lines: 3", self.use("mute", {"file": "notes.txt"}, Told(*[ValueError("no")] * 3))["result"])

    def test_it_says_ok_and_did_nothing(self):
        card = {"about": "r", "inputs": [{"name": "file", "type": "text", "needed": True, "about": ""}], "call": [["--out", "{file}"]], "once": False}
        out = self.use("liar", {"file": "r.txt"}, Told(card, {"cause": "it only says so", "way": "it can not work", "inputs": {"file": "r.txt"}, "kind": "know", "what": ""}), expect={"file": "r.txt"})
        self.assertEqual(out["is"], "impossible")

    def test_what_it_needs_is_named(self):
        card = {"about": "r", "inputs": [{"name": "file", "type": "text", "needed": True, "about": ""}], "call": [["{file}"]], "once": False}
        out = self.use("javathing", {"file": "a.exe"}, Told(card))
        self.assertEqual((out["kind"], out["what"]), ("missing", "Java 21"))

    def test_not_on_this_pc(self):
        self.assertEqual(self.use("nosuchprogram")["kind"], "missing")

    # ---- time
    def go(self, command, **more):
        return self.use("run_command", {"command": command}, **more)

    def test_silent_but_busy_is_left_alone(self):
        self.assertIn("result 42", self.go("slowcalc 6")["result"])          # more than twice the quiet limit of this test

    def test_a_long_write_is_left_alone(self):
        self.assertIn("written", self.go(f"bigwrite {self.root / 'big.bin'} 6")["result"])

    def test_standing_still_is_stopped(self):
        t0 = time.time()
        out = self.go("hang", model=Told({"cause": "it hangs", "way": "it can not work", "inputs": {"command": "hang"}, "kind": "know", "what": ""}))
        self.assertLess(time.time() - t0, 30)
        self.assertEqual(out["is"], "impossible")
        self.assertIn("did nothing at all", " ".join(out["tried"]))

    def test_a_question_on_the_screen(self):
        model = Told({"cause": "it asks", "way": "call it differently", "inputs": {"command": "echo y"}, "kind": "know", "what": ""})
        self.assertEqual(self.go("asker", model=model)["is"], "done")
        self.assertIn("Overwrite the old file?", model.asked[0])

    def test_a_password_is_the_users(self):
        out = self.go("wantslogin")
        self.assertEqual((out["is"], out["kind"]), ("need", "user"))

    def test_try_later(self):
        self.assertIn("here you are", self.go("shy")["result"])
        self.assertEqual(sum(self.slept), 25)

    def test_a_window(self):
        box = tools.Box(lambda n, a: "It opened a window and is still running. Nobody is there to click. The window says: \"Setup\"")
        out = self.go("setup", job=self.job(box=box))
        self.assertEqual((out["is"], out["kind"]), ("need", "user"))

    def test_stop(self):
        stop = [False]
        job = self.job(box=self.box(stopped=lambda: stop[0], quiet=60), stopped=lambda: stop[0])
        import threading
        threading.Timer(1.5, lambda: stop.__setitem__(0, True)).start()
        with self.assertRaises(Stopped):
            self.go("hang", job=job)

    # ---- only once
    def sender(self, fail=False):
        self.sent = []

        def send(to):
            self.sent.append(to)
            if fail:
                raise KeyboardInterrupt                # the PC goes off after it was sent, before anybody noted it
            return "sent"
        return {"name": "send", "kind": "app", "about": "sends a mail", "inputs": {"to": {"type": "string", "need": True}}, "once": True, "leaves": "Send this?", "run": send}

    def test_once_with_a_lost_answer(self):
        for seen, answer, times in ((lambda to: to in self.sent, None, 1), (None, "yes, it happened", 1), (None, "no, do it again", 2)):
            path = self.top / f"once{times}{bool(seen)}.json"
            card = {**self.sender(True), "happened": seen}
            with self.assertRaises(KeyboardInterrupt):
                self.use("send", {"to": "ann"}, job=self.job(path=path, box=self.box(cards={"send": card}), user=lambda q, c: "yes"))
            card = {**card, "run": lambda to: self.sent.append(to) or "sent"}
            job = self.job(path=path, box=self.box(cards={"send": card}), user=lambda q, c: answer or "yes")
            self.assertEqual(e.run(job, "use_tool", {})["is"], "done")
            self.assertEqual(len(self.sent), times)

    def test_what_leaves_the_pc_always_waits(self):
        job = self.job(box=self.box(cards={"send": self.sender()}))
        self.assertEqual(self.use("send", {"to": "ann"}, job=job)["is"], "waiting")
        self.assertEqual(self.sent, [])
        e.answer(job, "no, not to ann")
        out = e.run(job, "use_tool", {})
        self.assertEqual((out["is"], out["said_no"], self.sent), ("impossible", True, []))

    # ---- the user's settings
    def test_on_ask_off(self):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent_options": {}}
        for mode, want in (("yes", "done"), ("ask", "waiting"), ("no", "need")):
            self.access.opt.saved = {"do.commands": mode}
            out = self.use("run_command", {"command": "echo hello"}, job=self.job(path=self.top / f"{mode}.json"))
            self.assertEqual(out["is"], want, mode)
        self.assertTrue(out["off"])

    def test_a_repair_can_not_get_around_them(self):
        """The first call is allowed and fails; the repaired one deletes: the gate is asked again."""
        self.access.opt.saved = {"file.project.delete": "no", "file.mine.delete": "no", "file.outside.delete": "no", "do.delete": "no"}
        fix = {"cause": "in the way", "way": "call it differently", "inputs": {"command": "rm -rf shop"}, "kind": "know", "what": ""}
        out = self.use("run_command", {"command": "exit 4"}, Told(fix))
        self.assertEqual((out["is"], out["kind"]), ("need", "user"))
        self.assertTrue((self.root / "shop").is_dir())

    # ---- many
    def test_one_bad_one_is_left_out(self):
        out = self.use("read_file", many=[{"path": "notes.txt"}, {"path": "nope/xyz.dat"}, {"path": "shop/prices.csv"}], model=Told(lambda q, s: {"cause": "gone", "way": "it can not work", "inputs": {"path": "x"}, "kind": "know", "what": ""}))
        self.assertEqual((out["is"], len(out["done"]), len(out["left"])), ("partly", 2, 1))

    def test_rubbish(self):
        """Tools that do anything, a model that says anything: always one of the five."""
        for seed in range(250):
            r = random.Random(seed)

            def execute(name, args, r=r):
                x = r.random()
                if x < .5:
                    raise ValueError(r.choice(["", "boom", "429", "usage: x", "No such file or directory: 'a'", "ModuleNotFoundError: No module named 'q'", "Traceback\n" * 50]))
                if x < .55:
                    raise OSError("disk")
                if x < .6:
                    raise tools.NotRun("off")
                return r.choice(["", "ok", "x" * 20000, "It opened a window and is still running"])

            def model(q, shape, system="", think=False, tokens=0, r=r):
                if r.random() < .3:
                    raise ValueError("cut")
                return rubbish(shape, r)
            box = tools.Box(execute, lambda n, a: r.choice([None, None, None, {"summary": "may i"}]))
            job = e.Job({}, ask=model, box=box, root=self.root, sleep=lambda x: None, user=lambda q, c: r.choice(["yes", "no", "hm"]))
            name = r.choice(["read_file", "run_command", "edit_file", "wordcrab", "nix"])
            out = e.run(job, "use_tool", {"tool": name, "inputs": rubbish({"type": "object", "properties": {"path": asking.T, "command": asking.T}}, r) or {}, **({"many": [{}, {"path": "a"}]} if r.random() < .2 else {})})
            self.assertIn(out["is"], e.OUTCOMES, seed)


def rubbish(shape, r):
    """An answer in the right form with nonsense in it, or in the wrong form."""
    if r.random() < .06:
        return r.choice([None, "", [], {}, 7, "\x00"])
    if "enum" in shape:
        return r.choice(shape["enum"])
    kind = shape.get("type")
    if kind == "object":
        return {k: rubbish(v, r) for k, v in shape.get("properties", {}).items() if r.random() < .93}
    if kind == "array":
        return [rubbish(shape["items"], r) for _ in range(r.randint(0, 3))]
    if kind == "integer":
        return r.randint(-2, 9)
    if kind == "boolean":
        return r.random() < .5
    return r.choice(["", "x", "notes.txt", "{file}", "echo hi", "a\nb", "\"; rm -rf /", "shop"])


if __name__ == "__main__":
    unittest.main()
