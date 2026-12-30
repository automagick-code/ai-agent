"""Tests while he is away (web/idle_tests.py), with a model server, a speed test and a bench that only pretend."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import hf, model_roles, roles, self_update, shared_model, timers, turns
from core.store import JsonStore
from web import api, api_bench, api_speed, idle_tests as it


class Server:
    def __init__(self):
        self.st = {"state": "ready", "key": "a::Q4", "label": "A"}

    def status(self):
        return dict(self.st)

    def stop(self):
        self.st = {"state": "idle", "key": ""}


class Idle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.app = NS(base=self.base, server=Server(), settings=JsonStore(self.base / "config" / "settings.json", {"starred": "a::Q4", "agent": {"models.idle": True, "idle.when": "away", "idle.busy": 100}}),
                      get_scan=lambda: {"models": [{"name": "A", "quants": [{"key": "a::Q4", "quant": "Q4"}]}, {"name": "B", "quants": [{"key": "b::Q8", "quant": "Q8"}]}]}, downloader=None)
        self.speed, self.bench, self.loads, self.idle = {"on": False, "done": ["a::Q4"]}, {"running": False, "stop": False}, [], 5000
        tuner = NS(table=NS(sessions=lambda q="": [{"id": 1, "quant": k, "state": "done"} for k in self.speed["done"] if q in ("", k)]), cancel=lambda: self.speed.update(on=False), resume=lambda i: None)

        def load(app, req):
            self.loads.append(req["body"]["quant"])
            app.server.st = {"state": "ready", "key": req["body"]["quant"], "label": "x"}

        def begin(app, req):
            self.bench.update(running=True, stop=False, name=req["body"]["only"][0])
            folder = self.base / f"r{len(self.loads)}{self.bench['name']}"
            folder.mkdir(exist_ok=True)
            return {"started": str(folder)}
        role = {"id": "r", "name": "R", "tests": [("chat", "one"), ("chat", "two")], "counts": "right", "about": ""}
        self.kept = []
        for p in (mock.patch.object(api_speed, "tuner", lambda app: tuner), mock.patch.object(api_speed, "busy", lambda app: self.speed["on"]), mock.patch.object(api_speed, "start", lambda app, req: self.speed.update(on=True, key=req["body"]["quant"])),
                  mock.patch.object(api_bench, "_state", self.bench), mock.patch.object(api_bench, "start", begin), mock.patch.object(api_bench, "parts", lambda: {"chat": {"names": ["one", "two"]}}), mock.patch.object(api, "load", load),
                  mock.patch.object(model_roles, "roles", lambda b: [role]), mock.patch.object(model_roles, "results", lambda: [{"model": m, "test": t} for m, t in self.kept]),
                  mock.patch.object(model_roles, "keep", lambda m, p, n, t, mins: self.kept.append((m["key"], f"{p} {n}"))), mock.patch.object(it, "untouched", lambda: self.idle), mock.patch.object(shared_model, "other", lambda app: {}),
                  mock.patch.object(it, "_now", {"doing": None, "home": None, "used": 0.0, "text": "", "loading": ""})):
            p.start()
            self.addCleanup(p.stop)

    def go(self, times=1):
        return [it.step(self.app) for _ in range(times)][-1]

    def test_all_that_is_missing_and_then_his_model_again(self):
        for _ in range(60):
            if self.go() == "nothing is missing":
                break
            if self.bench["running"]:
                self.bench["running"] = False
            if self.speed["on"]:
                self.speed.update(on=False, done=[*self.speed["done"], self.speed["key"]])
        self.assertEqual(sorted(self.kept), [(m, f"chat {t}") for m in ("a::Q4", "b::Q8") for t in ("one", "two")])
        self.assertIn("b::Q8", self.speed["done"])
        self.assertEqual(self.loads[-1], "a::Q4")
        self.assertIsNone(it._now["home"])

    def test_he_comes_back(self):
        self.kept += [("a::Q4", "chat one"), ("a::Q4", "chat two")]
        self.speed["done"].append("b::Q8")
        self.assertEqual(self.go(), "loads the model")
        self.assertEqual(self.go(), "started")
        self.idle = 3
        self.assertEqual(self.go(), "you are here")
        self.assertTrue(self.bench["stop"])
        self.bench["running"] = False
        self.go()
        self.assertEqual(self.app.server.st["key"], "a::Q4")
        self.assertEqual(len(self.kept), 2)                                # broken off: no result
        self.assertEqual(it._store(self.app).load()["tried"]["b::Q8|chat|one"], 0)

    def test_what_counts_as_idle(self):
        soon, later = {"on": True, "next": time.time() + 20}, {"on": True, "next": time.time() + 9000}
        for rows, said in (([later], "started"), ([soon], "a timed job is due")):
            it._now.update(doing=None, home=None)
            self.bench["running"] = False
            with mock.patch.object(timers, "rows", lambda b, r=rows: r):
                self.assertEqual(self.go(), said)
        it._now.update(doing=None)
        self.bench["running"] = False
        with mock.patch.object(turns, "line", lambda: ["chat7"]):
            self.assertEqual(self.go(), "a chat is working")
        self.assertEqual(self.go(), "you are here")                         # he has just used it
        self.app.settings.update(agent={})
        self.assertEqual(self.go(), "it is switched off")

    def test_a_model_that_does_not_load(self):
        self.kept += [("a::Q4", "chat one"), ("a::Q4", "chat two")]
        self.speed["done"].append("b::Q8")
        with mock.patch.object(api, "load", lambda app, req: app.server.__setattr__("st", {"state": "error", "key": req["body"]["quant"], "message": "no room"})):
            self.go(2)
        self.assertEqual(it._store(self.app).load()["bad"], {"b::Q8": "no room"})
        self.assertEqual(self.go(), "nothing is missing")
        self.assertEqual(self.app.server.st["key"], "a::Q4")

    def test_a_test_without_a_result_is_not_repeated_for_ever(self):
        self.speed["done"].append("b::Q8")
        with mock.patch.object(model_roles, "keep", lambda *a: False):
            for _ in range(40):
                if self.go() == "nothing is missing":
                    return
                self.bench["running"] = False
        self.fail("it goes on for ever")


class Rest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_the_page_of_a_model_is_kept(self):
        with mock.patch.object(hf, "readme", lambda r: "# Hi"), mock.patch.object(hf, "repo_info", lambda r: {"repo": r, "quants": []}):
            self.assertEqual(hf.card("a/b", self.base)["text"], "# Hi")
        with mock.patch.object(hf, "_open", side_effect=ValueError("offline")):
            self.assertFalse(hf.card("a/b", self.base)["old"])
            with self.assertRaises(ValueError):
                hf.card("a/c", self.base)
        with self.assertRaises(ValueError):
            hf.card("../x", self.base)

    def test_an_update_leaves_alone_what_is_the_same(self):
        app, new = self.base / "app", self.base / "new"
        for folder, text in ((app, "old"), (new, "new")):
            (folder / "core").mkdir(parents=True)
            (folder / "core" / "same.py").write_text("x = 1")
            (folder / "core" / "other.py").write_text(text)
        import os
        os.utime(app / "core" / "same.py", (1000, 1000))
        self_update.put(app, new, self.base / "back")
        self.assertEqual((app / "core" / "same.py").stat().st_mtime, 1000)
        self.assertEqual((app / "core" / "other.py").read_text(), "new")
        self.assertEqual((self.base / "back" / "core" / "other.py").read_text(), "old")

    def test_the_prompt(self):
        folder = self.base / "config" / "roles"
        folder.mkdir(parents=True)
        (folder / "Do it all.txt").write_text('- This is Windows. To find text use search_files, to read read_file, to change edit_file, to look\n- Relative paths start in {start}. "ai agent" is the project in {project}.\nmine\n', encoding="utf-8")
        (folder / "Security reviewer.txt").write_text(roles.GONE["Security reviewer"], encoding="utf-8")
        text = roles.read(self.base, "Do it all")
        self.assertTrue("find_files" in text and "ai agent" not in text and "mine" in text, text)
        self.assertNotIn("Security reviewer", roles.names(self.base))


class OnlyThoseThatTalk(unittest.TestCase):
    def test_which(self):
        for name, arch, want in (("bge-small-en-v1.5", "bert", False), ("bge-small-en-v1.5", None, False), ("nomic-embed-text-v2", None, False), ("Gemma-Embedding", "gemma-embedding", False), ("Qwen4-35B-A3B", "qwen4moe", True), ("Ornith-1.5-35B-A3B", None, True)):
            self.assertEqual(it.talks({"name": name, "info": {"architecture": arch}}), want, name)
