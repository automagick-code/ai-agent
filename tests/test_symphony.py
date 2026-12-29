"""Two copies: which one this is, one model for both, new versions, and the one move that made his copy (tools/make_symphony.py)."""
import io
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import self_update, shared_model, which_copy
from core.server import ModelServer
from core.store import JsonStore
from tools.make_symphony import Mover

HERE = Path(__file__).resolve().parents[1]


def zipped(version, more=None):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in {"main.py": "x = 1\n", "start.py": "", "core/app.py": "", "static/index.html": f"page {version}", "version.json": json.dumps({"version": version, "news": ["more"]}), **(more or {})}.items():
            z.writestr(f"ai-agent-{version}/{name}", text)
    return out.getvalue()


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()

    def put(self, name, text=""):
        (self.top / name).parent.mkdir(parents=True, exist_ok=True)
        (self.top / name).write_text(text, encoding="utf-8")

    def copy(self, name, workshop=False):
        self.put(f"{name}/config/copy.json", json.dumps({"workshop": workshop}))
        return SimpleNamespace(base=self.top / name, server=ModelServer(lambda: (["x"], None), self.top / name / "log"))


class OneModel(Folder):
    def test_his_copy_has_it_and_the_workshop_uses_it(self):
        his, shop, where = self.copy("his"), self.copy("shop", True), self.top / "shared"
        self.assertEqual((which_copy.port(his.base), which_copy.port(shop.base), which_copy.title(shop.base)), (8765, 8766, "Symphony workshop"))
        his.server._proc = SimpleNamespace(poll=lambda: None, pid=1)
        his.server._s.update(state="ready", key="m::q", label="M", port=5555, ctx=1000)
        with mock.patch.object(shared_model, "_answers", lambda p: p == 5555):
            self.assertEqual(shared_model.step(his, where), "own")
            self.assertEqual(shared_model.step(shop, where), "borrowed")
            st = shop.server.status()
            self.assertEqual((st["state"], st["port"], st["key"], st["borrowed"]), ("ready", 5555, "m::q", True))
            self.assertEqual(shared_model.step(shop, where), "borrows")
            with self.assertRaisesRegex(ValueError, "Unload it there first"):
                shared_model.make_room(shop, where)
            with self.assertRaisesRegex(ValueError, "other copy"):
                shop.server.start(__file__)
            his.server._proc = None
            his.server._s = his.server._blank()
            shared_model.step(his, where)
            self.assertEqual(shared_model.step(shop, where), "gone")
            self.assertEqual(shop.server.status()["state"], "idle")

    def test_he_needs_the_card(self):
        his, shop, where = self.copy("his"), self.copy("shop", True), self.top / "shared"
        shop.server._proc = SimpleNamespace(poll=lambda: None, pid=1, terminate=lambda: None, wait=lambda timeout: None)
        shop.server._s.update(state="ready", key="m", port=1)
        self.assertEqual(shared_model.step(shop, where), "own")
        with mock.patch.dict(shared_model._last), mock.patch.object(shared_model.time, "sleep", lambda s: self.assertEqual(shared_model.step(shop, where), "let go")):
            shared_model.make_room(his, where)
        self.assertEqual(shop.server.status()["state"], "idle")

    def test_closed_or_old(self):
        shop, where = self.copy("shop", True), self.top / "shared"
        self.assertEqual(shared_model.other(shop, where), {})
        where.mkdir()
        (where / "model-yours.json").write_text(json.dumps({"at": time.time() - 60, "model": {"state": "ready", "port": 1}}))
        self.assertEqual(shared_model.step(shop, where), "nothing")


class Versions(Folder):
    def setUp(self):
        super().setUp()
        for name, text in {"main.py": "old", "gone.py": "old", "version.json": '{"version": "0.1.0"}', "config/settings.json": "his", "Chats/a.json": "his", "extension/key.js": "key"}.items():
            self.put(name, text)
        self.web = {}

    def get(self, url, most=0):
        return b'{"version": "0.10.0", "news": ["a page"]}' if "raw." in url else zipped("0.10.0", self.web)

    def test_found_fetched_used_and_back(self):
        self.assertEqual(self_update.look(self.top, self.get), {"version": "0.10.0", "news": ["a page"]})
        self_update.fetch(self.top, "0.10.0", self.get)
        self.assertEqual((self.top / "main.py").read_text(), "old")        # only at the next start
        self.assertEqual(self_update.at_start(self.top), "0.10.0")
        self.assertEqual(((self.top / "main.py").read_text(), (self.top / "gone.py").exists(), (self.top / "config/settings.json").read_text(), (self.top / "Chats/a.json").read_text(), (self.top / "extension/key.js").read_text()), ("x = 1\n", False, "his", "his", "key"))
        self.assertIsNone(self_update.view(self.top)["found"])
        self.assertEqual(self_update.at_start(self.top), "")
        self_update.undo(self.top, "0.10.0", "it ended at once")
        self.assertEqual(((self.top / "main.py").read_text(), (self.top / "gone.py").read_text()), ("old", "old"))
        self.assertEqual(self_update.view(self.top)["bad"], "it ended at once")
        self.assertFalse((self.top / "static/index.html").exists())

    def test_news_are_those_of_one_version(self):
        from tools import news
        one = news.new({"version": "0.2.0", "news": ["b"], "past": [{"version": "0.1.0", "news": ["a"]}]}, "0.3.0", ["c"])
        self.assertEqual((one["news"], [p["version"] for p in one["past"]]), (["c"], ["0.2.0", "0.1.0"]))
        self.assertEqual(news.new(one, "0.3.0", ["c", "d"])["news"], ["c", "d"])
        found = self_update.look(self.top, lambda url, most=0: json.dumps(one).encode())      # he has 0.1.0: sees what he skipped, not what he has
        self.assertEqual((found["news"], [p["version"] for p in found["past"]]), (["c"], ["0.2.0"]))
        ours = json.loads((HERE / "version.json").read_text(encoding="utf-8"))
        old = {n for p in ours["past"] for n in p["news"]}
        self.assertFalse([n for n in ours["news"] if n in old])
        self.assertLess(len(ours["news"]), 12)

    def test_nothing_strange_gets_in(self):
        for more in ({"config/settings.json": "{}"}, {"../x.py": ""}, {"core/bad.py": "def"}):
            self.web = more
            with self.assertRaises((ValueError, SyntaxError)):
                self_update.fetch(self.top, "0.10.0", self.get)
        self.assertIsNone(self_update.view(self.top)["ready"])

    def test_the_starter_puts_a_broken_one_back(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        good = f"import http.server\nclass H(http.server.SimpleHTTPRequestHandler):\n    def log_message(self, *a): pass\nhttp.server.HTTPServer(('127.0.0.1', {port}), H).serve_forever()\n"
        for name in ("start.py", "core/__init__.py", "core/self_update.py", "core/which_copy.py", "core/store.py"):
            self.put(name, (HERE / name).read_text(encoding="utf-8").replace("YOURS, WORKSHOP = 8765", f"YOURS, WORKSHOP = {port}"))
        self.put("main.py", good)
        self.put("versions/0.2.0/main.py", "raise SystemExit(3)")
        for name in ("start.py", "core/__init__.py", "core/self_update.py", "core/which_copy.py", "core/store.py"):
            self.put(f"versions/0.2.0/{name}", (self.top / name).read_text(encoding="utf-8"))
        self.put("versions/0.2.0/version.json", '{"version": "0.2.0"}')
        self_update.store(self.top).update(ready="0.2.0")
        subprocess.run([sys.executable, str(self.top / "start.py")], timeout=60, check=False)
        try:
            self.assertEqual((self.top / "main.py").read_text(), good)
            self.assertIn("code 3", self_update.view(self.top)["said"])
        finally:
            if os.name != "nt":
                subprocess.run(["pkill", "-f", str(self.top / "main.py")], check=False)


class TheMove(Folder):
    def setUp(self):
        super().setUp()
        home, C = self.top, str(self.top)
        for name, text in {"ai-agent/version.json": '{"version": "0.1.0"}', "ai-agent/start.py": "", "ai-agent/python3152/python.exe": "py", "ai-agent/runtime/llama.cpp/llama-server.exe": "ll", "ai-agent/Models/big.gguf": "model",
                           "ai-agent/ai-base/config/settings.json": json.dumps({"look": {"--accent": "#111111"}, "agent": {"keep.trial": True, "browser.on": True}}), "ai-agent/ai-base/config/credentials.json": '{"k": 1}', "ai-agent/ai-base/config/model_settings.json": json.dumps({"ui": f"{C}/ai-agent/ai-base/config/llama_ui.json"}),
                           "ai-agent/ai-base/config/home.json": "{}", "ai-agent/ai-base/logs/app.log": "x", "ai-agent/trials/work/junk/a.txt": "junk",
                           "AgentChats/chats.json": json.dumps([{"id": "1", "title": "My boat"}, {"id": "2", "title": "Test: timers"}, {"id": "3", "title": "Testing the boat engine"}]),
                           "AgentChats/transcripts/1.json": json.dumps({"history": [f"wrote {C}/AI-Projects/boat/list.txt and {C}/AI-Projects-old/x"]}), "AgentChats/transcripts/try99.json": "{}", "AgentChats/transcripts/2.json": "{}", "AgentChats/undo/1/5/list.json": f'{{"mine": "{C}/AI-Projects/x"}}',
                           "AgentChats/undo/1/5/index.json": json.dumps({"files": [{"path": f"{C}/AI-Projects/boat/list.txt", "copy": "a"}]}), "AI-Projects/boat/list.txt": "oars"}.items():
            self.put(name, text)
        c = sqlite3.connect(home / "AgentChats/memory.db")
        c.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY, name TEXT, root_path TEXT)")
        c.executemany("INSERT INTO projects (name, root_path) VALUES (?, ?)", [("boat", f"{C}/AI-Projects/boat"), ("junk", f"{C}/playground/_lang/1"), ("junk2", f"{C}/ai-agent/trials/work/junk")])
        c.commit()
        c.close()
        self.files = lambda: {p.relative_to(home).as_posix(): p.read_bytes() for p in home.rglob("*") if p.is_file() and not p.name.startswith(("make_symphony", "memory.db-")) and "make_symphony_before" not in p.parts}

    def get(self, url, most=0):
        return zipped("0.1.0", {"core/which_copy.py": ""})

    def test_clean_copy_and_workshop(self):
        m = Mover(self.top, self.top / "ai-agent", self.get)
        self.assertTrue(m.all(), "\n".join(m.lines))
        s, a = self.top / "Symphony", self.top / "ai-agent"
        read = lambda p: json.loads(p.read_text())      # noqa: E731
        self.assertEqual([c["title"] for c in read(s / "Chats/chats.json")], ["My boat", "Testing the boat engine"])
        self.assertEqual([c["title"] for c in read(a / "trials/Chats/chats.json")], ["Test: timers"])
        self.assertEqual(sorted(p.name for p in (s / "Chats/transcripts").iterdir()), ["1.json"])
        self.assertIn("Symphony/Projects/boat/list.txt", (s / "Chats/transcripts/1.json").read_text())
        self.assertIn("AI-Projects-old/x", (s / "Chats/transcripts/1.json").read_text())
        self.assertIn("Symphony/Projects/boat", (s / "Chats/undo/1/5/index.json").read_text())
        self.assertIn("/AI-Projects/x", (s / "Chats/undo/1/5/list.json").read_text())      # a copy of his file stays as it was
        c = sqlite3.connect(s / "Chats/memory.db")
        self.assertEqual(c.execute("SELECT name, root_path FROM projects").fetchall(), [("boat", str(s / "Projects/boat"))])
        c.close()
        self.assertEqual((s / "Projects/boat/list.txt").read_text(), "oars")
        self.assertTrue((s / "Models/big.gguf").is_file() and (s / "runtime/llama.cpp/llama-server.exe").is_file() and not (a / "Models").exists())
        his, shop = read(s / "config/settings.json"), read(a / "config/settings.json")
        self.assertEqual((his["look"], his["agent"], his["folders"], his["models_dir"]), ({"--accent": "#111111"}, {"keep.trial": False, "browser.on": True}, [str(s / "Projects")], ""))
        self.assertEqual((shop["agent"], shop["models_dir"]), ({"keep.trial": True, "browser.on": False}, str(s / "Models")))
        self.assertTrue(which_copy.workshop(a) and not which_copy.workshop(s))
        self.assertTrue((s / "config/credentials.json").is_file() and not (a / "config/credentials.json").exists() and not (a / "ai-base").exists())
        self.assertIn(f"{s}/config/llama_ui.json", (s / "config/model_settings.json").read_text())
        for folder in ("trials", "tests", "tasks", "archive"):
            self.assertFalse((s / folder).exists(), folder)

    def test_a_folder_that_is_held_goes_file_by_file(self):
        real = os.rename

        def held(a, b):
            if Path(a).name == "Models" and Path(a).is_dir():
                raise PermissionError(5, "Access is denied")
            real(a, b)
        self.put("ai-agent/Models/hub/a/b.gguf", "deep")
        for wrong in (True, False):
            m = Mover(self.top, self.top / "ai-agent", self.get)
            with mock.patch("tools.make_symphony.os.rename", held), mock.patch("tools.make_symphony.time.sleep"), mock.patch.object(Mover, "settings", (lambda s: s.nothing) if wrong else Mover.settings):
                self.assertEqual(m.all(), not wrong, m.lines)
            self.assertEqual((self.top / ("ai-agent" if wrong else "Symphony") / "Models/hub/a/b.gguf").read_text(), "deep")
        self.assertFalse((self.top / "ai-agent/Models").exists())

    def test_something_goes_wrong_and_all_is_back(self):
        m = Mover(self.top, self.top / "ai-agent", self.get)
        m.flat()
        before = self.files()
        with mock.patch.object(Mover, "tidy", lambda s: None), mock.patch.object(Mover, "settings", lambda s: s.nothing):
            self.assertFalse(m.all())
        after = self.files()
        self.assertEqual({k for k in before if before[k] != after.get(k)} - {"AgentChats/memory.db"}, set())
        c = sqlite3.connect(self.top / "AgentChats/memory.db")
        self.assertEqual(len(c.execute("SELECT * FROM projects WHERE root_path NOT LIKE '%Symphony%'").fetchall()), 3)
        c.close()
        self.assertFalse((self.top / "Symphony").exists())
        self.assertEqual(set(after) - set(before), set())


if __name__ == "__main__":
    unittest.main()
