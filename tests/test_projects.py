"""Which project a chat belongs to: by what is named, by where it works, else the opened folder."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import appdb, projects
from core.code import tool


class OfChat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        for name in ("one", "one/inner", "two", "open"):
            (self.top / name).mkdir()
        appdb.open_db(self.top)
        self.access = SimpleNamespace(roots=[self.top / "open"], _full=lambda t: (self.top / "open" / t).resolve())

    def chat(self, name="c"):
        return projects.OfChat(self.top, name, self.access)

    def test_by_the_work_and_it_stays(self):
        one, inner, two = (projects.find_or_make(n, str(self.top / p)) for n, p in (("one", "one"), ("inner", "one/inner"), ("two", "two")))
        chat = self.chat()
        self.assertEqual((chat.number(), chat.folder()), (None, ""))
        chat.worked({"path": str(self.top / "nowhere/x.txt")})
        chat.worked({"cwd": str(self.top / "one/inner")})
        chat.worked({"path": str(self.top / "two/x.txt")})
        self.assertEqual((chat.number(), self.chat().number(), self.chat("d").number()), (inner, inner, None))
        self.assertEqual(chat.folder(), str(self.top / "one/inner"))
        self.assertNotIn(None, (one, two))

    def test_the_opened_folder(self):
        projects.find_or_make("Open", "")
        projects.adopt(self.top / "open")
        self.assertEqual(self.chat().folder(), str(self.top / "open"))
        projects.open_folder(str(self.top / "open"))
        projects.open_folder(str(self.top / "two"))
        projects.open_folder(str(self.top / "two"))
        self.assertEqual(sorted(p["name"] for p in projects.listing()), ["Open", "two"])
        (self.top / "one/two").mkdir()
        projects.open_folder(str(self.top / "one/two"))      # the same name, another place
        self.assertEqual(len(projects.listing()), 3)
        self.assertEqual(Path(projects.of_path(self.top / "two/a.py")["root_path"]), self.top / "two")

    def test_the_code_map(self):
        (self.top / "one/m.py").write_text("class A:\n    def go(self):\n        pass\n", encoding="utf-8")
        said = tool.run(self.top, SimpleNamespace(roots=[], resolve=lambda p: Path(p)), {"op": "map"}, str(self.top / "one"))
        self.assertIn("m.py (3 lines)", said)
        self.assertIn("A.go()", said)


class NamedIn(unittest.TestCase):
    def test_the_message_that_went_wrong(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            top = Path(folder).resolve()
            (top / "ai-agent/ai-base/tasks").mkdir(parents=True)
            (top / "ai-agent/docs").mkdir()
            (top / "ai-agent/ai-base/tasks/shell_trial.py").write_text("")
            (top / "other/docs").mkdir(parents=True)
            appdb.open_db(top)
            number = projects.find_or_make("ai-agent", str(top / "ai-agent"))
            projects.find_or_make("other", str(top / "other"))
            for said in ("In the ai-base folder run the tests.", r"run ..\python3152\python.exe tasks\shell_trial.py please"):
                self.assertEqual(projects.named_in(said), number, said)
            self.assertIsNone(projects.named_in("Write some docs about cats."))


if __name__ == "__main__":
    unittest.main()
