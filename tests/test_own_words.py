"""The original line of a list stands beside the step that was made from it; and something can be added at the end of a file."""
import tempfile
import unittest
from pathlib import Path

from core import own_words, stack, textfile

TODO = """1| # To do
2|
3| 1. camp/boats.py: a function boat_for(boats, people) that gives the name of the smallest boat that is not out, None when there is none.
4| 2. camp/boats.py: a function free_boats(boats) that gives the names of the boats that are not out, in the order of the list.
5| 3. main.py: a new command `python main.py names` that prints the names of all guests, sorted."""


class OwnWords(unittest.TestCase):
    def test_the_lost_detail_comes_back(self):
        s = stack.Stack()
        s.say("please do everything in todo.md")
        s.note({"name": "read_file", "arguments": '{"path": "todo.md"}'}, TODO)
        said = s.tool("add_steps", {"steps": [{"what": "boats.py: add boat_for(boats, people) returning smallest free boat"}, {"what": "main.py: add names command printing guests sorted"}, {"what": "Run the tests"}]})
        self.assertIn("gives the name of the smallest boat", said)
        self.assertEqual([bool(n.get("source")) for n in s.nodes], [False, True, True, False])
        again = stack.Stack()
        again.back(s.state())
        self.assertIn("gives the name of the smallest boat", again.brief())

    def test_nothing_when_it_is_not_clear(self):
        two = ["add a test for the price list in shop", "add a test for the price list in bar"]
        self.assertEqual(own_words.source("add test for price list", two), "")
        self.assertEqual(own_words.source("something wholly different here", two), "")

    def test_a_step_that_stands_for_several_lines(self):
        got = own_words.source("boats.py: tasks 1 (boat_for), 2 (free_boats)", own_words.lines_of(TODO))
        self.assertIn("1. camp/boats.py: a function boat_for", got)
        self.assertIn("2. camp/boats.py: a function free_boats", got)
        self.assertNotIn("names of all guests", got)

    def test_the_look_back_comes_once_at_the_end(self):
        for on in (True, False):
            s = stack.Stack(look_back=on)
            s.say("please do everything in todo.md")
            s.note({"name": "read_file", "arguments": '{"path": "todo.md"}'}, TODO)
            s.tool("add_steps", {"steps": [{"what": "boats.py: add boat_for(boats, people) returning smallest free boat"}, {"what": "main.py: add names command printing guests sorted"}, {"what": "Run the tests"}]})
            said = [s.tool("step_finished", {"step": str(n), "looked_for": "x", "result": "done", "found": "yes"}) for n in (1, 2, 3)]
            self.assertEqual([("look back once" in x, "the name of the smallest boat" in x) for x in said], [(False, False), (False, False), (on, on)])
            self.assertIn("whole job", s.tool("step_finished", {"step": "0", "looked_for": "x", "result": "all", "found": "yes"}))

    def test_a_list_inside_a_sentence(self):
        self.assertEqual(len(own_words.lines_of("do these: 1. add cherry for 2.40 to the list. 2. write a function dearest(path) 3. run all of it please")), 3)
        self.assertEqual(own_words.lines_of("the plum costs 0.90 now and version 3.5 is out"), [])


class AtTheEnd(unittest.TestCase):
    def edit(self, name, before, new):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / name
            p.write_bytes(before.encode())
            return textfile.edit(p, "", new)

    def test_added_at_the_end(self):
        _old, made, _enc, said = self.edit("a.py", "def a():\n    return 1\n\n\n", "def b():\n    return 2\n")
        self.assertEqual(made, "def a():\n    return 1\n\n\ndef b():\n    return 2\n")
        self.assertIn("def b", said)
        self.assertEqual(self.edit("a.csv", "x,1\r\ny,2", "z,3")[1], "x,1\r\ny,2\r\nz,3\r\n")
        self.assertEqual(self.edit("a.txt", "", "z")[1], "z\n")

    def test_not_behind_the_start_of_a_program(self):
        with self.assertRaises(ValueError):
            self.edit("main.py", "def a():\n    pass\n\n\nif __name__ == \"__main__\":\n    a()\n", "def b():\n    pass")


if __name__ == "__main__":
    unittest.main()
