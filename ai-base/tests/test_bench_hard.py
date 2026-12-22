"""The bench's "hard" group: the playground starting points round3-5 are what they say, the hidden check tests fail at the start and
can be passed (a short reference answer passes them), and groups pick the right tests."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tasks import bench, bench_hard

BASE = Path(__file__).resolve().parents[1]


def _reset():
    spec = importlib.util.spec_from_file_location("rp", BASE / "tasks" / "reset_playground.py")
    rp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rp)
    return rp


class Hard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rp = _reset()
        self.was = bench.PLAY

    def tearDown(self):
        bench.PLAY = self.was

    def make(self, mode):
        folder = Path(self.tmp.name) / mode
        for name, text in self.rp.files(mode, folder).items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8")
        bench.PLAY = folder
        return folder

    def suite(self, folder):
        done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=folder, capture_output=True, text=True)
        return done.returncode == 0, done.stderr

    def edit(self, path, old, new):
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")

    def test_starting_points(self):
        ok, out = self.suite(self.make("round3"))
        self.assertFalse(ok)
        self.assertIn("failures=3, errors=1", out)
        for mode in ("round4", "round5"):
            ok, out = self.suite(self.make(mode))
            self.assertTrue(ok, out)
            self.assertIn(f"Ran {bench.ROUND4_TESTS} tests", out)

    def test_bug_hunt_hidden_test(self):
        folder = self.make("round5")
        self.assertFalse(bench._hidden("dates"))
        self.edit(folder / "shelf" / "persist.py", 'strftime("%Y-%d-%m")', "isoformat()")
        self.assertTrue(bench._hidden("dates"))

    def test_rename_hidden_test(self):
        folder = self.make("round4")
        self.assertFalse(bench._hidden("rename"))
        self.assertTrue(bench._left("loaned_to", skip=("persist.py",)))
        for f in folder.rglob("*.py"):
            f.write_text(f.read_text(encoding="utf-8").replace("loaned_to", "borrower"), encoding="utf-8")
        self.edit(folder / "shelf" / "persist.py", '    for row in data["books"]:\n',
                  '    for row in data["books"]:\n        if "loaned_to" in row:\n            row["borrower"] = row.pop("loaned_to")\n')
        self.assertTrue(bench._hidden("rename"))
        self.assertFalse(bench._left("loaned_to", skip=("persist.py",)))
        self.assertTrue(self.suite(folder)[0])

    def test_reserve_hidden_test(self):
        folder = self.make("round4")
        self.assertFalse(bench._hidden("reserve"))
        self.edit(folder / "shelf" / "books.py", "    loan_date: date | None = None\n",
                  "    loan_date: date | None = None\n    waiting: list[str] = field(default_factory=list)\n")
        lending = folder / "shelf" / "lending.py"
        self.edit(lending, "def give_back(shelf: Shelf, title: str) -> bool:", "def give_back(shelf: Shelf, title: str, on: date | None = None) -> bool:")
        self.edit(lending, '    book.loaned_to, book.loan_date = "", None\n',
                  '    book.loaned_to, book.loan_date = "", None\n    if book.waiting:\n        book.loaned_to, book.loan_date = book.waiting.pop(0), on or date.today()\n')
        lending.write_text(lending.read_text(encoding="utf-8") + "\n\ndef reserve(shelf, title, person):\n    shelf.books[title].waiting.append(person)\n\n\n"
                           "def waiting(shelf, title):\n    return list(shelf.books[title].waiting)\n", encoding="utf-8")
        self.assertTrue(bench._hidden("reserve"))
        self.assertTrue(self.suite(folder)[0])

    def test_hard_fix_bugs_are_named(self):
        said = "1. overdue used >= 14 (off by one). 2. load kept the date as a string. 3. load(shelf=Shelf()) default is shared. 4. replace() made a copy."
        self.assertTrue(bench._named(said, bench_hard.BUGS3))
        self.assertFalse(bench._named("I fixed it.", bench_hard.BUGS3))

    def test_bench_locks_to_the_playground_and_unlocks(self):
        import json
        base = Path(self.tmp.name) / "base"
        (base / "config").mkdir(parents=True)
        path = base / "config" / "settings.json"
        before = {"folders": ["C:/a", "C:/play"], "agent": {"plan.driver": True, "file.outside.read": "yes"}, "x": 1}
        path.write_text(json.dumps(before), encoding="utf-8")
        was = bench.BASE
        bench.BASE = base
        try:
            bench.lock_in()
            now = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(now["folders"], [str(bench.PLAY)])
            self.assertEqual(now["agent"]["file.outside.read"], "no")
            self.assertFalse(now["any_folder"])
            bench.lock_in()                                   # a second lock (after a crash) still restores the first values
            bench.unlock()
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), before)
        finally:
            bench.BASE = was

    def test_problems_are_flagged(self):
        call = lambda i, name, args: {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "function": {"name": name, "arguments": args}}]}
        answer = lambda i, text: {"role": "tool", "tool_call_id": f"c{i}", "content": text}
        hist = [{"role": "user", "content": "job"}]
        for i in range(3):
            hist += [call(i, "read_file", '{"path": "C:\\\\elsewhere\\\\bench_hard.py"}'), answer(i, "x")]
        hist += [call(9, "edit_file", "{}"), answer(9, "[edit_file, call 9: NOT RUN]\nNot run: first report")]
        flags = bench.problems({"hist": hist, "calls": [], "answer": "I stopped: I was repeating", "chat": "none"})
        self.assertEqual(flags["outside_reads"], ["C:\\elsewhere\\bench_hard.py"])
        self.assertEqual(flags["same_call_3x"], 1)
        self.assertEqual(flags["refusals"], 1)
        self.assertTrue(flags["app_stopped_it"])
        self.assertTrue(flags["no_thinking_saved"])

    def test_groups(self):
        self.assertEqual(bench.pick(["hard"]), ["bug_hunt", "rename_field"])          # the rest retired to "regression" 12-20
        self.assertEqual(bench.pick(["basic"])[0], "fix_reset")
        self.assertEqual(bench.pick(["all"]), list(bench.TESTS))
        self.assertEqual(bench.pick(["explain", "reserve"]), ["explain", "reserve"])
        self.assertTrue(all(spec["group"] in ("basic", "hard", "jobs", "odd", "fail", "web", "chain", "memory", "app", "regression") for spec in bench.TESTS.values()))


if __name__ == "__main__":
    unittest.main()
