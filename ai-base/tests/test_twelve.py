"""The short list of big pieces: every one leads to real pieces, and the rest works on those."""
import tempfile
import unittest
from pathlib import Path

from core.pieces import cards, chain, compose, twelve


class Twelve(unittest.TestCase):
    def test_every_one_leads_to_real_pieces(self):
        every = cards.all_cards()
        for name in twelve.CARDS:
            for first, alone in ((True, True), (True, False), (False, False)):
                for what in ("the thing", "why it fails", "rename x everywhere", "convert a.csv to b.json", "a message to Bo", "install rich", "write a page about it"):
                    for r in twelve.under(name, what, first, alone):
                        for x in chain.body(r) or [r]:
                            self.assertIn(x["use"], every, (name, what))
        self.assertEqual(sorted(n for _g, names in twelve.GROUPS for n in names), sorted(twelve.CARDS))

    def test_the_composer_with_the_short_list(self):
        seen = []

        def ask(q, shape, system=""):
            seen.append(q)
            return {"pieces": [{"use": "research_web", "what": "the best voice"}, {"use": "build_code", "what": "use it in speak.py"}]}
        rows, _ = compose.make(ask, "find the best voice and use it in speak.py", short=True)
        self.assertEqual([r["use"] for r in rows], ["search_web", "feature_job"])
        self.assertNotIn("feature_job", seen[0])
        self.assertIn("build_code", seen[0])

    def test_wishes_are_scored(self):
        from tasks import compose_try as t
        every = {**cards.all_cards(), **t.TOOLS}
        for name, (_w, must, _words, _m) in t.WISHES.items():
            for m in must:
                for w in m.split("|"):
                    self.assertIn(w, every, name)
        out = Path(tempfile.mkdtemp())
        said = {"name": "prices", "about": "Looks up prices.", "pieces": [{"use": "research_web", "what": "prices of {what}"}, {"use": "write_or_convert", "what": "PRICES.md with them"}]}
        rows = t.wishes(lambda q, s, y="": said, out, True, ("price_file", "photos"))
        self.assertEqual([r["ok"] for r in rows], [True, False], rows)


if __name__ == "__main__":
    unittest.main()
