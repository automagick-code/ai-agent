import unittest

from core import catalog, configurator, research
from core.command import build_args

ENTRIES = catalog.settings(catalog.load())
BIG = {"moe": True, "model_gb": 22, "vram_gb": 12}


class Update5Tests(unittest.TestCase):
    def test_quoted_override_tensor_is_kept_and_joined(self):
        ideas = [{"flag": "-ot", "value": '".ffn_.*_exps.=CPU"'}, {"flag": "--override-tensor", "value": "per_layer_token_embd=CPU"}]
        good, bad = configurator.check(ideas, ENTRIES, [], {}, [])
        self.assertEqual((good[0]["value"], bad), (".ffn_.*_exps.=CPU,per_layer_token_embd=CPU", []))

    def test_spec_fallback(self):
        self.assertEqual(research.draft_ideas([], [])[0]["value"], "ngram-mod")
        self.assertEqual(research.draft_ideas([], [{"flag": "--spec-type", "value": "draft-mtp"}]), [])


if __name__ == "__main__":
    unittest.main()
