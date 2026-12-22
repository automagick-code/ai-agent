"""Imported commands: what has to come before and after them is learned once, tried, and put into every chain by the app."""
import tempfile
import unittest

from core.pieces import auto, compose, knowhow

ROWS = {"commands": [
    {"tool": "g__open_project", "needs": [], "makes": ["project open"], "ends": [], "example": {"path": "a"}, "note": ""},
    {"tool": "g__load_file", "needs": ["project_open"], "makes": ["file_loaded"], "ends": [], "example": {"path": "b"}, "note": "slow on big files"},
    {"tool": "g__decompile", "needs": ["file_loaded", "licence"], "makes": [], "ends": [], "example": {"function": "main"}, "note": ""},
    {"tool": "g__close_project", "needs": ["project_open"], "makes": [], "ends": ["project_open", "file_loaded"], "example": {}, "note": ""},
    {"tool": "g__delete_project", "needs": [], "makes": [], "ends": [], "example": {}, "note": ""}]}
NAMES = [r["tool"] for r in ROWS["commands"]]


class Knowhow(unittest.TestCase):
    def setUp(self):
        self.rows = knowhow.clean(ROWS, NAMES)

    def test_order_comes_from_needs(self):
        self.assertEqual(knowhow.before("g__decompile", self.rows, set()), ["g__open_project", "g__load_file"])
        self.assertEqual(knowhow.before("g__decompile", self.rows, {"file_loaded"}), [])
        self.assertIn("licence", self.rows["g__decompile"]["note"])                  # nobody makes it: said, not silently dropped
        self.assertEqual(knowhow.after(["g__open_project", "g__load_file", "g__decompile"], self.rows)[0], "g__close_project")

    def test_a_circle_does_not_hang(self):
        rows = {"a": {"needs": ["x"], "makes": ["y"]}, "b": {"needs": ["y"], "makes": ["x"]}}
        self.assertIsInstance(knowhow.before("a", rows, set()), list)

    def test_only_harmless_ones_are_tried_in_order(self):
        calls = []

        def call(tool, args):
            calls.append(tool)
            if tool == "g__decompile":
                raise ValueError("no function main")
            return "fine"
        said, errors = knowhow.try_all(self.rows, call)
        self.assertEqual(calls, ["g__open_project", "g__load_file", "g__decompile"])
        self.assertIn("no function main", errors[0])
        self.assertEqual(self.rows["g__delete_project"]["tried"], "not tried")
        self.assertEqual(said["g__load_file"], "worked")

    def test_the_composer_puts_them_into_the_chain(self):
        base = tempfile.mkdtemp()
        knowhow.save(base, self.rows)
        extra = {n: auto.from_schema(n, f"{n} of the program", {"properties": {"path": {"type": "string"}} if "open" in n or "load" in n else {}}) for n in NAMES}
        rows, said = compose.make(lambda q, s, y="": {"pieces": [{"use": "g__decompile", "what": "main of a.exe"}]}, "decompile main of a.exe for me", base, extra=extra)
        self.assertEqual([r["use"] for r in rows], ["g__open_project", "g__load_file", "g__decompile", "g__close_project"])
        self.assertIn("g__open_project before g__decompile", said)

    def test_who_asks_for_it(self):
        self.assertEqual(compose.maker("Get to know the Ghidra tools"), "learn_tools")
        self.assertEqual(compose.maker("learn how to use the REA mcp server"), "learn_tools")
        self.assertEqual(compose.maker("Learn about the history of tools in Rome"), "")


if __name__ == "__main__":
    unittest.main()
