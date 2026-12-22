"""Spec decoding pass rate from llama-server's log (core/specstats.py)."""
import tempfile
import unittest
from pathlib import Path

from core import specstats

LOG = """0.12.531 I spec common_specu: adding speculative implementation 'ngram-mod'
5.15.706 I spec common_specu: statistics        ngram-mod: #calls(b,g,a) =    1     26      0, #gen drafts =      0, #acc drafts =     0, #gen tokens =      0, #acc tokens =     0, dur(b,g,a) = 0.
31.27.609 I spec common_specu: statistics        ngram-mod: #calls(b,g,a) =  101  40399    198, #gen drafts =    198, #acc drafts =   198, #gen tokens =  12669, #acc tokens =  3238, #mean acc len = 17.35, #acc rate/pos = (1.000, 0.904)
"""


class Spec(unittest.TestCase):
    def test_last_total_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "llama-server.log"
            p.write_text(LOG, encoding="utf-8")
            got = specstats.read(p)
            self.assertTrue(got["on"])
            self.assertEqual((got["drafted"], got["accepted"]), (12669, 3238))
            self.assertAlmostEqual(got["rate"], 3238 / 12669)
            self.assertEqual(got["types"], ["ngram-mod"])
            p.write_text("no spec here\n", encoding="utf-8")
            self.assertFalse(specstats.read(p)["on"])
        self.assertFalse(specstats.read("/no/such/file")["on"])


if __name__ == "__main__":
    unittest.main()
