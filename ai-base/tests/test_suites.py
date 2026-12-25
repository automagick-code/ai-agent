"""The app finds the test commands of a project itself."""
import unittest
from pathlib import Path

from core import sheet

from . import test_tools3


class Suites(test_tools3.Base):
    def test_the_app_finds_the_commands_itself(self):
        body = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n" + "# " + "x" * 200 + "\n"
        self.put("pack/__init__.py", "")
        self.put("pack/tests/__init__.py", "")
        self.put("pack/tests/test_p.py", body)
        self.put("plain/tests/test_q.py", body)
        found = {x["name"]: x for x in sheet.suites(self.root)}
        self.assertEqual(Path(found["pack"]["folder"]), self.root)
        self.assertTrue(found["pack"]["all"].endswith("-s pack/tests -t ."))
        self.assertTrue(found["plain"]["one"].endswith("-s tests -p {file}"))
        for x in found.values():
            self.assertIn("OK", self.do("run_command", command=x["one"].replace("{file}", x["try"]), cwd=x["folder"]))


if __name__ == "__main__":
    unittest.main()
