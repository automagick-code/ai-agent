"""New tests are tried on the program as it was (core/new_tests.py), and a long file is saved with a word about it."""
import tempfile
import unittest
from pathlib import Path

from core import agent_tools, new_tests
from core.stack_check import Checks

OLD = "def add(a, b):\n    return a - b\n"
HEAD = "import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n    def test_zero(self):\n        self.assertEqual(add(1, 0), 1)\n"


class NewTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()) / "proj"
        (self.root / "tests").mkdir(parents=True)
        (self.root / "calc.py").write_text(OLD)
        (self.root / "tests" / "test_calc.py").write_text(HEAD)
        self.old = new_tests.keep(self.root, ["calc.py", "tests/test_calc.py"])
        (self.root / "calc.py").write_text(OLD.replace("-", "+"))

    def look(self, body):
        (self.root / "tests" / "test_calc.py").write_text(HEAD + body)
        return new_tests.look(self.root, self.old, ["tests/test_calc.py"], {"tests/test_calc.py": ["T.test_new"]})

    def test_one_that_shows_the_change_is_fine(self):
        self.assertEqual(self.look("\n    def test_new(self):\n        self.assertEqual(add(2, 3), 5)\n"), "")

    def test_one_that_passes_on_the_old_program_is_said(self):
        said = self.look("\n    def test_new(self):\n        self.assertEqual(add(5, 0), 5)\n")
        self.assertIn("test_new", said)
        self.assertIn("do not show the change", said)

    def test_no_old_program_no_word(self):
        self.assertEqual(new_tests.look(self.root, "", ["tests/test_calc.py"], {"tests/test_calc.py": ["T.test_new"]}), "")

    def test_the_project_is_not_touched(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*.py")}
        self.look("\n    def test_new(self):\n        pass\n")
        self.assertEqual({p for p in self.root.rglob("*.py")}, set(before))
        self.assertIn("+", (self.root / "calc.py").read_text())

    def test_the_check_says_it_once_and_never_refuses(self):
        check = Checks(self.root, None)
        check.then, check.old = {"tests/test_calc.py": {"T.test_zero": "x"}}, self.old
        (self.root / "tests" / "test_calc.py").write_text(HEAD + "\n    def test_new(self):\n        pass\n")
        self.assertIn("test_new", check._shown())
        self.assertEqual(check._shown(), "")


class Long(unittest.TestCase):
    def test_a_long_program_is_saved_and_said(self):
        self.assertIn("300 lines", agent_tools._long(Path("a.py"), "x\n" * 299))
        self.assertEqual(agent_tools._long(Path("a.py"), "x\n" * 200), "")
        self.assertEqual(agent_tools._long(Path("a.csv"), "x\n" * 5000), "")


if __name__ == "__main__":
    unittest.main()
