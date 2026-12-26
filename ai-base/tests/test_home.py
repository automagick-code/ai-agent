"""His own things leave the agent's folder: all or nothing, once; and a real run writes nothing there."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import chatstore, home, permissions, runlog, thinking, transcript


class Settings(dict):
    load = lambda self: dict(self)                    # noqa: E731


class Home(unittest.TestCase):
    def setUp(self):
        self.top = Path(tempfile.mkdtemp())
        self.base = self.top / "agent" / "ai-base"
        for name, text in (("chats.json", "[]"), ("memory.db", "x"), ("memory.db-wal", "y"), ("settings.json", "{}"), ("transcripts/a.json", "{}"), ("thinking/a.jsonl", "{}"), ("undo/a/1/f", "old")):
            p = self.base / "config" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        (self.base / "logs").mkdir()

    def files(self):
        return sorted(p.relative_to(self.base.parent).as_posix() for p in self.base.parent.rglob("*") if p.is_file())

    def test_everything_of_his_moves_once(self):
        self.assertIn("6 things", home.settle(self.base, self.top))
        self.assertEqual(self.files(), ["ai-base/config/home.json", "ai-base/config/settings.json"])
        self.assertEqual((home.kept(self.base) / "undo" / "a" / "1" / "f").read_text(), "old")
        self.assertEqual(home.settle(self.base, self.top), "")
        chatstore.save(self.base, [{"id": 1}])
        self.assertEqual(json.loads((self.top / "AgentChats" / "chats.json").read_text()), [{"id": 1}])

    def test_the_old_name_goes_and_a_project_gets_its_folder(self):
        home.settle(self.base, self.top)
        file = self.base / "config" / "home.json"
        (self.top / "AI-Projects").rename(self.top / "AgentWork")
        (self.top / "AgentWork" / "hello.txt").write_text("hello")
        file.write_text(json.dumps({**json.loads(file.read_text()), "work": str(self.top / "AgentWork")}))
        home._seen.clear()
        self.assertIn("AI-Projects", home.settle(self.base, self.top))
        self.assertTrue((self.top / "AI-Projects" / "hello.txt").is_file())
        self.assertFalse((self.top / "AgentWork").exists())
        self.assertEqual(home.settle(self.base, self.top), "")
        self.assertEqual(home.project(self.base, "Take programs apart!"), self.top / "AI-Projects" / "Take-programs-apart")
        self.assertEqual(home.project(self.base, "x", True), self.base.parent / "trials" / "work" / "x")

    def test_all_or_nothing(self):
        (self.top / "AgentChats").mkdir()
        (self.top / "AgentChats" / "transcripts").mkdir()
        before = self.files()
        self.assertIn("not moved", home.settle(self.base, self.top))
        self.assertEqual(self.files(), before)
        self.assertEqual(home.kept(self.base), self.base / "config")

    def test_a_copy_of_the_app_without_it_is_as_before(self):
        self.assertEqual(home.kept(self.base), self.base / "config")
        self.assertIsNone(home.work(self.base))

    def test_a_real_run_leaves_nothing_a_test_run_all(self):
        home.settle(self.base, self.top)
        before = self.files()
        for trial in (False, True):
            app = SimpleNamespace(base=self.base, settings=Settings(folders=[str(self.top / "agent")], agent={"keep.trial": trial}))
            access = permissions.Access(app, "c1")
            self.assertEqual(access.roots[0], (self.top / "agent" / "trials" / "work" if trial else self.top / "AI-Projects").resolve())
            self.assertTrue(access.own(self.top / "AgentChats" / "chats.json"))
            messages = [{"role": "user", "content": "secret words"}]
            list(runlog.record(self.base, messages, iter([{"type": "content", "text": "yes"}]), access.trial))
            transcript.save(self.base, "c1", "sys", messages, [])
            rec = thinking.Recorder(self.base, "c1", messages)
            rec.feed({"type": "reasoning", "text": "hm"})
            rec.flush()
            if not trial:
                self.assertEqual(self.files(), before)
                self.assertEqual([p.name for p in (self.top / "AI-Projects").rglob("*")], [])
        out = home.review(self.base, "c1", "Secret words, please!")
        self.assertIn("secret-words", out.name)
        self.assertTrue((out / "chat.json").is_file())
        self.assertTrue((self.base / "logs" / "last-run.md").is_file())


if __name__ == "__main__":
    unittest.main()
