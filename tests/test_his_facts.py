"""What he called real is not made up, also not after "you decide" (core/his_facts.py; tests of 12-28)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import his_facts, permissions, runner, stack, undo

ASKED = "take the new prices out of import/prices_2027.csv into goods.json"


class Facts(unittest.TestCase):
    def test_which_files_he_calls_real(self):
        for text, want in ((ASKED, {"import/prices_2027.csv"}), ("read notes.txt and make summary.md", {"notes.txt"}), ("write it to list.txt", set()), ("put them in list.csv", set()), ("test it with test.py", set()),
                           ("make a file hello.txt with one sentence in it", set()), ("create a table in prices.csv from the notes in old/notes.txt", {"old/notes.txt"}), ("look up the news on example.com", set())):
            self.assertEqual(his_facts.given([text]), want, text)

    def test_it_is_not_written_but_everything_else_is(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base, work = Path(tmp).resolve() / "app", Path(tmp).resolve() / "work"
            (base / "config").mkdir(parents=True)
            work.mkdir()
            app = SimpleNamespace(base=base, settings=SimpleNamespace(load=lambda: {"folders": [str(work)]}))
            said = [ASKED, "You decide. Take the simplest way."]
            desk = runner.Runner(base, permissions.Access(app, "c"), undo.Changes(base, "c"), said=lambda: said)
            price = {"path": str(work / "import" / "prices_2027.csv"), "content": "name,price\ntea,9.99\n"}
            with self.assertRaisesRegex(ValueError, "not made up"):
                desk.execute("write_file", price)
            desk.execute("write_file", {"path": str(work / "goods.json"), "content": "{}"})
            said.append("then make a sample for me")
            desk.execute("write_file", price)
            said.pop()
            desk.execute("write_file", price)         # it is there now: changing it is the usual matter of permissions

    def test_you_decide_is_the_way_and_not_the_facts(self):
        self.assertIn("FACTS", his_facts.under("You decide."))
        self.assertEqual(his_facts.under("Make it blue."), "")
        self.assertIs(stack.LEFT, his_facts.LEFT)


if __name__ == "__main__":
    unittest.main()
