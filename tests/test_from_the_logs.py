"""12-27: two faults seen in the workshop's own tests, read out of what the model thought and did."""
import unittest

from core import plan_change, textfile

FILE = '''def main(what):
    if what == "visitors":
        print("\\n".join(f"{name} {n}" for name, n in stats.visitors(entries)))
    elif what == "visits":
        print(f"visits: {visits.how_many(entries)}")
    elif what == "csv":
        print(export.table(stats.count(entries)))
'''
WRONG = '    elif what == "visits":\n        print(f"visits: {visits.how_many(entries)})'


class Slip(unittest.TestCase):
    def test_logs_a_quote_left_out(self):
        made, first, _n, said = textfile.replace(FILE, WRONG, WRONG + '\n    elif what == "slow":\n        slow(entries)')
        self.assertIn('print(f"visits: {visits.how_many(entries)}")\n    elif what == "slow":\n        slow(entries)\n    elif what == "csv":', made)
        compile(made, "x", "exec")
        self.assertIn("A sign was wrong", said)
        self.assertEqual(textfile.replace(FILE.replace("\n", "\r\n"), WRONG, WRONG + "\n    # x")[0].count("\r\n"), FILE.count("\n") + 1)

    def test_nothing_is_bent(self):
        for text, old in ((FILE, WRONG.replace("how_many", "how_much")), (FILE + FILE, WRONG), ("a = b(c)\n", "a = b[c]"), ("total = first_price + second_price\n", "total = first_price * second_price / (x)")):
            with self.assertRaises(ValueError):
                textfile.replace(text, old, "x = 1")


class Worn(unittest.TestCase):
    def test_bikes_the_same_question_again_and_again(self):
        card = lambda title, state="": {"card": "choose", "title": title, "blanks": {}, "done_when": "x", "state": state}      # noqa: E731
        say = {"means": "x", "wishes": [], "notes": [], "changes": [{"do": "add_after", "at": "1", "why": "the file is not there", "cards": [card("Which 6.50 row is the tube we take normally")]}]}
        for n, there in ((2, 1), (3, 0)):
            plan = {"goals": [{"goal": "g", "cards": [card("Which 6.50 row is the tube we normally take", "not done") for _ in range(n)] + [card("Fix the tax", "open")]}]}
            new, _wrong = plan_change.put_in(plan, say)
            self.assertEqual(len([c for c in new["goals"][0]["cards"] if not c["state"]]), there)
        say["changes"][0]["cards"] = [card("Look at the 2027 prices")]
        self.assertEqual(len(plan_change.put_in(plan, say)[0]["goals"][0]["cards"]), 5)
