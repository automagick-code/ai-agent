"""Lessons in words, changing the model for a kind of work, and the closed box."""
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_tools, box, lessons, options, policy, switcher, turns


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)


class Lessons(Base):
    def test_one_topic_once_and_only_where_it_fits(self):
        lessons.put(self.base, "Video downloads", "download a video, yt-dlp", "Use yt-dlp with --no-mtime.", "you")
        for said in ("Please download the videos from this page", "run yt-dlp again"):
            self.assertIn("--no-mtime", lessons.under(self.base, said)[0], said)
        for said in ("download the report", "what is a video codec", "hello", ""):
            self.assertEqual(lessons.under(self.base, said), ("", []), said)
        lessons.put(self.base, "video downloads", "yt-dlp", "Better this way.", "the model")
        self.assertEqual([r["text"] for r in lessons.rows(self.base)], ["Better this way."])
        for n in range(6):
            lessons.put(self.base, f"Topic {n}", "sort the photos", f"text {n}", "you")
        self.assertEqual(len(lessons.under(self.base, "sort my photos")[1]), lessons.AT_ONCE)
        for bad in (("", "x y", "t"), ("t", " , ", "t"), ("t", "xx", ""), ("t", "xx", "a" * 2001)):
            with self.assertRaises(ValueError):
                lessons.put(self.base, *bad, "you")

    def test_counted_off_dropped(self):
        his = lessons.put(self.base, "His", "backup photos", "y", "you")["id"]
        for _ in range(5):
            lessons.count(self.base, [his], True)
        self.assertTrue(lessons.view(self.base)[0]["weak"])      # his own stays, only marked
        lessons.change(self.base, his, drop=True)
        id_ = lessons.put(self.base, "T", "backup photos", "x", "the model")["id"]
        for _ in range(4):
            self.assertEqual(len(lessons.rows(self.base)), 1)
            lessons.count(self.base, [id_], True)
        self.assertEqual(lessons.rows(self.base), [])     # four times along, four times wrong all the same: it goes by itself
        id_ = lessons.put(self.base, "T", "backup photos", "x", "you")["id"]
        lessons.change(self.base, id_, on=False)
        self.assertEqual(lessons.under(self.base, "backup my photos")[1], [])
        self.assertIn("backup", lessons.tool(self.base, {"op": "list"}))
        lessons.tool(self.base, {"op": "drop", "id": id_})
        self.assertEqual(lessons.rows(self.base), [])

    def test_of_one_project_only(self):
        lessons.put(self.base, "prices.csv columns", "price history", "history/prices.csv has no term column; build_report.py reads it", "the model")
        lessons.put(self.base, "winget needs quotes", "install with winget", "put the id in quotes", "the model")
        folder = self.base / "deals" / "history"
        folder.mkdir(parents=True)
        (folder / "prices.csv").write_text("a")
        (self.base / "deals" / "build_report.py").write_text("a")
        (self.base / "other").mkdir()
        self.assertEqual(lessons.adopt(self.base, [{"id": 7, "folder": str(self.base / "deals")}, {"id": 8, "folder": str(self.base / "other")}]), 1)
        self.assertEqual([len(lessons.under(self.base, "show the price history", p)[1]) for p in (7, 8, None)], [1, 0, 0])
        self.assertEqual(len(lessons.under(self.base, "install this with winget", 8)[1]), 1)
        lessons.tool(self.base, {"op": "keep", "topic": "track needs full data", "when": "run the tracker", "text": "x"}, 8)
        self.assertEqual([len(lessons.under(self.base, "run the tracker now", p)[1]) for p in (7, 8)], [0, 1])

    def test_the_second_look(self):
        bad = [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "run_command", "arguments": "{}"}}]}] + [{"role": "tool", "content": "error: no such option"}] * 3
        said = {"cause": lessons.COUNTS[0], "worked": "x --y", "name": "x", "topic": "The option of x", "when": "use tool x", "text": "It is --y."}
        ask = mock.Mock(return_value={"text": json.dumps(said)})
        self.assertEqual(lessons.look_back(self.base, 1, "job", bad[:2], "ask", ask=ask), {})      # too little went wrong
        self.assertEqual(lessons.look_back(self.base, 1, "job", bad, "off", ask=ask), {})
        ask.assert_not_called()
        self.assertTrue(lessons.look_back(self.base, 1, "job", bad, "ask", ask=ask)["waits"])
        self.assertEqual(lessons.look_back(self.base, 1, "job", bad, "ask", ask=ask), {})          # the same is not proposed twice
        self.assertEqual(lessons.under(self.base, "use the tool x"), ("", []))                    # it waits for his Keep
        lessons.change(self.base, lessons.rows(self.base)[0]["id"], keep=True)
        self.assertIn("--y", lessons.under(self.base, "use the tool x")[0])
        ask.return_value = {"text": json.dumps({**said, "cause": "typing or guessing", "topic": "Other"})}
        self.assertEqual(lessons.look_back(self.base, 1, "job", bad, "on", ask=ask), {})
        ask.return_value = {"text": json.dumps({**said, "worked": "", "topic": "Other"})}
        self.assertEqual(lessons.look_back(self.base, 1, "job", bad, "on", ask=ask), {})      # nothing worked: nothing learned
        self.assertIn("error: no such option", lessons._story("job", bad))


class Server:
    def __init__(self):
        self.now = {"state": "ready", "key": "a::Q4", "label": "A"}

    def status(self):
        return dict(self.now)


class Switching(Base):
    def go(self, way="auto", role="coding", want="b::Q4", works=True, chat="c1", job="write a program that sorts files", trial=False, yes=True, long=True):
        server, loaded = Server(), []

        def load(key):
            loaded.append(key)
            server.now = {"state": "ready" if works or key == "a::Q4" else "error", "key": key, "label": key, "message": "no room"}
        app = SimpleNamespace(base=self.base, server=server, find_quant=lambda k: ({"name": k[0]}, {"quant": "Q4", "key": k}) if k in ("a::Q4", "b::Q4") else None)
        access = SimpleNamespace(opt=lambda i: {"models.switch": way}.get(i), trial=trial)
        switcher.choose(self.base, "coding", want)

        def wait(info):
            yield {"type": "approve", **info}
            return yes
        clock = iter(range(0, 100000, 2))
        with mock.patch.object(switcher.approvals, "wait", wait), mock.patch.object(switcher.time, "monotonic", lambda: next(clock)):
            out = list(switcher.before(app, 1, access, chat, job, load, lambda *a, **k: {"text": json.dumps({"kind": role, "long": long})}, lambda s: None))
        return loaded, out, server.now["key"]

    def test_when_and_when_not(self):
        self.assertEqual(self.go()[0], ["b::Q4"])
        loaded, out, _ = self.go("ask")
        self.assertEqual((loaded, sum(e["type"] == "approve" for e in out)), (["b::Q4"], 1))
        for more in ({"way": "off"}, {"way": "ask", "yes": False}, {"way": "ask", "yes": None}, {"role": "none"}, {"want": "a::Q4"}, {"want": "gone::Q4"}, {"want": "stay"}, {"want": ""}, {"chat": "timer-3"}, {"trial": True}, {"job": "hi there"}):
            self.assertEqual(self.go(**more)[0], [], more)
        self.assertEqual(self.go(long=False)[0], [])      # a small question: loading would take longer
        with mock.patch.object(turns, "line", lambda: ["c1", "c2"]):
            self.assertEqual(self.go()[0], [])

    def test_it_does_not_start(self):
        loaded, out, now = self.go(works=False)
        self.assertEqual((loaded, now), (["b::Q4", "a::Q4"], "a::Q4"))
        self.assertTrue(any("did not start" in str(e.get("detail")) for e in out))


class InTheMiddle(Base):
    """One plans, one codes, then back (12-27 23:14)."""
    def go(self, cards, at=0, chosen="", steps=2, inside=True, yes=True, way="auto"):
        server, loaded = Server(), []

        def load(key):
            loaded.append(key)
            server.now = {"state": "ready", "key": key, "label": key}
        app = SimpleNamespace(base=self.base, server=server, find_quant=lambda k: ({"name": k[0]}, {"quant": "Q4", "key": k}))
        access = SimpleNamespace(opt={"models.switch": way, "models.inside": inside}.get, trial=False)
        plan = {"goals": [{"cards": [{"card": c, "state": ""} for c in cards]}]}
        s = SimpleNamespace(here={"id": 0}, walk=SimpleNamespace(plan=plan, kind=lambda n: cards[n["id"]]))
        switcher.choose(self.base, "coding", chosen)

        def wait(info):
            yield {"type": "approve", **info}
            return yes
        best = lambda a, role: {"coding": "b::Q4", "writing": "a::Q4"}.get(role, "")      # noqa: E731
        with mock.patch.object(switcher, "best", best), mock.patch.object(switcher.usage, "context_size", lambda p: None), mock.patch.object(switcher.approvals, "wait", wait):
            one = switcher.Inside(app, 1, access, "c1", SimpleNamespace(s=s), load, lambda s: None)
            for n in range(at, len(cards)):
                s.here = {"id": n}
                list(one())
                list(one())                           # a second turn in the same step
                plan["goals"][0]["cards"][n]["state"] = "done"
            one.back()
        return loaded

    def test_there_and_back(self):
        self.assertEqual(self.go(["look", "coding", "coding", "run", "write"]), ["b::Q4", "a::Q4"])
        self.assertEqual(self.go(["coding", "coding"]), ["b::Q4", "a::Q4"])      # back at the end
        switcher._times(self.base).update(**{"a::Q4": 60, "b::Q4": 60})      # the pretend ones load in no time
        self.assertEqual(self.go(["look", "coding", "write"]), [])      # one step is not worth it
        self.assertEqual(self.go(["look", "coding", "write"], chosen="b::Q4"), [])      # also when he chose it (his word 01-01 13:25)
        for key in ("a::Q4", "b::Q4"):
            switcher._times(self.base).update(**{key: 20})      # but these two are loaded quickly
        self.assertEqual(self.go(["look", "coding", "write"]), ["b::Q4", "a::Q4"])
        switcher._times(self.base).update(**{"b::Q4": 400})
        self.assertEqual(self.go(["coding", "coding"]), [])
        self.assertEqual(self.go(["coding"] * 4, way="ask", yes=False), [])


class Box(Base):
    def access(self, **more):
        opt = options.Options({"agent": {"box.on": True, **more}})
        return SimpleNamespace(opt=opt, roots=[self.base], modes={"run": "on"})

    def test_the_way_out(self):
        self.assertIsNone(box.gate(self.access(), {"command": "x"}))
        self.assertIn("internet", box.gate(self.access(), {"command": "x", "internet": True})["summary"])
        self.assertIsNone(box.gate(self.access(**{"box.net": "yes"}), {"command": "x", "internet": True}))
        for a in (self.access(**{"box.on": False}), ):
            with self.assertRaises(policy.NotRun):
                box.gate(a, {"command": "x"})
        self.assertEqual(box.gate(self.access(**{"box.net": "no"}), {"command": "x", "internet": True})["about"][0][0], "box.net")

    def test_only_there_when_on_and_ready(self):
        modes = {k: "on" for k in ("read", "change", "run", "web", "plan", "delete", "input")}
        names = lambda opt: {s["function"]["name"] for s in agent_tools.specs(modes, opt)}
        with mock.patch.object(box, "ready", lambda opt, **k: {"linux": "", "windows": "no", "tool": "docker"}):
            self.assertIn("sandbox", names(self.access().opt))
            self.assertNotIn("sandbox", names(options.Options({})))
        with mock.patch.object(box, "ready", lambda opt, **k: {"linux": "no", "windows": "no", "tool": ""}):
            self.assertNotIn("sandbox", names(self.access().opt))
        self.assertNotIn("lesson", names(options.Options({})))      # one tool for both kinds of notes: note

    def test_linux(self):
        did = []

        def do(args, seconds):
            did.append(args)
            if "sleep" in args[-1]:
                raise subprocess.TimeoutExpired(args, seconds)
            return 0, "ok"
        with mock.patch.object(box, "ready", lambda opt, **k: {"linux": "", "windows": "no", "tool": "docker"}):
            self.assertEqual(box.linux(self.base, "echo hi", False, 5, self.access().opt, do), (0, "ok"))
            line = " ".join(did[0])
            for part in ("--network none", "--cap-drop ALL", "--pull never", f"{self.base}:/work:ro", f"{self.base / '_box'}:/out"):
                self.assertIn(part, line)
            with self.assertRaisesRegex(ValueError, "Stopped after"):
                box.linux(self.base, "sleep 9", True, 5, self.access().opt, do)
            self.assertEqual(did[-1][:2], ["docker", "kill"])

    def test_windows(self):
        out, did, tries = self.base / "_box", [], []

        def do(args, seconds):
            did.append(args[1])
            if args[1] == "start":
                self.assertIn("<Networking>Disable</Networking>", args[3])
                return 0, "Id: 12345678-1234-1234-1234-1234567890ab"
            if args[1] == "exec":
                tries.append(1)
                if len(tries) > 1:                    # the first time it is not ready yet
                    go = next(out.glob("go-*.cmd"))
                    self.assertIn("ipconfig", go.read_text())
                    (out / go.name.replace("go", "said").replace(".cmd", ".txt")).write_text("made it")
                    (out / go.name.replace("go", "code").replace(".cmd", ".txt")).write_text("3 \n")
                    (out / "result.txt").write_text("x")
            return 0, ""
        self.assertEqual(box.windows(self.base, "dir", False, 5, self.access().opt, do, lambda s: None), (3, "made it"))
        self.assertEqual((did[-1], [p.name for p in out.iterdir()]), ("stop", ["result.txt"]))

    def test_what_is_missing_is_said(self):
        with mock.patch.object(box, "ready", lambda opt, **k: {"linux": "There is no Docker", "windows": "", "tool": ""}):
            with self.assertRaisesRegex(ValueError, "system windows is ready"):
                box.run(self.access(), {"command": "x", "system": "linux"})
