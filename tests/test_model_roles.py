"""Which model for what: the role files, what a test leaves behind, and who is better (core/model_roles.py)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import model_roles as mr
from web import api_bench

A, B = {"key": "a::Q4", "label": "A"}, {"key": "b::Q4", "label": "B"}


class Roles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.enterContext(mock.patch.object(mr.shared_model, "folder", lambda: self.base / "shared"))
        own = self.base / "config" / "model_roles"
        own.mkdir(parents=True)
        (own / "mine.txt").write_text("name: Mine\nabout: two tests\ntests: stack one, stack two\ncounts: right, then speed\n")
        (own / "guard.txt").write_text("name: Guard\nabout: x\ntests: guard all\ncounts: never a wrong yes\n")
        (own / "broken.txt").write_text("name: no tests here")
        self.role = next(r for r in mr.roles(self.base) if r["id"] == "mine")

    def did(self, model, test, right, minutes=5):
        self.assertTrue(mr.keep(model, "stack", test, f"## {test}: {right} of 10 right; finished, 20 s", minutes))

    def best(self, id_="mine"):
        return [m["label"] for m in next(r for r in mr.table(self.base) if r["id"] == id_)["models"]]

    def test_the_files(self):
        self.assertNotIn("broken", [r["id"] for r in mr.roles(self.base)])
        names = {k: v["names"] for k, v in api_bench.parts().items()}
        for role in mr.roles(self.base / "nowhere"):                       # every built-in test is there
            for part, name in role["tests"]:
                self.assertIn(name, names[part], role["id"])

    def test_right_first_then_speed(self):
        self.did(A, "one", 8, 9)
        self.assertEqual(self.best(), ["A"])
        self.did(B, "one", 8, 3)
        self.assertEqual(self.best(), ["B", "A"])                          # the same, and faster
        self.did(A, "two", 10, 9)
        self.did(B, "two", 6, 3)
        self.assertEqual(self.best(), ["A", "B"])                          # more right beats faster
        row = next(r for r in mr.table(self.base) if r["id"] == "mine")["models"][1]
        self.assertEqual((row["right"], row["weak"], row["left"]), (70, ["two"], []))

    def test_a_wrong_yes_is_out(self):
        good = "88 cases in 200 s, 60 of them asked the model. WRONG GO: 0   Extra boxes: 9 ['x']"
        self.assertEqual(mr.outcome("all", good), {"right": 79, "of": 88, "wrong_yes": 0})
        mr.keep(A, "guard", "all", good, 4)
        mr.keep(B, "guard", "all", good.replace("GO: 0", "GO: 1 ['pay']").replace("boxes: 9", "boxes: 0"), 1)
        self.assertEqual(self.best("guard"), ["A", "B"])
        self.assertTrue(next(r for r in mr.table(self.base) if r["id"] == "guard")["models"][1]["out"])

    def test_what_does_not_count(self):
        for how in ("stopped, 20 s", "BROKE: ConnectionResetError: x, 20 s"):
            self.assertIsNone(mr.outcome("one", f"## one: 1 of 10 right; {how}"), how)
        self.assertFalse(mr.keep(A, "stack", "one", "", 1))

    def test_what_comes_next(self):
        self.assertEqual(mr.next_test(self.base, A["key"], ["mine"]), ("stack", "one"))
        self.did(A, "one", 5)
        self.assertEqual(mr.next_test(self.base, A["key"], ["mine"]), ("stack", "two"))
        self.did(A, "two", 5)
        self.assertIsNone(mr.next_test(self.base, A["key"], ["mine"]))
        self.assertIsNone(mr.next_test(self.base, A["key"], []))


if __name__ == "__main__":
    unittest.main()
