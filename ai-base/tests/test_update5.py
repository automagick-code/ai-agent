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

    def test_moe_preset(self):
        good, _ = configurator.check(configurator.moe(BIG, True) + [{"flag": "-ot", "value": ".ffn_.*_exps.=CPU"}], ENTRIES, [], {}, [])
        values = {p["key"]: p["value"] for p in good}
        self.assertEqual(values, {"cpu_moe": True, "moe_cache_mib": "auto"})
        args, warnings = build_args(ENTRIES, [("m", values)])
        self.assertEqual((args, warnings), (["--moe-cache-mib", "auto", "--cpu-moe"], []))
        self.assertEqual(configurator.moe(dict(BIG, model_gb=6), True), [])

    def test_spec_fallback(self):
        self.assertEqual(research.draft_ideas([], [])[0]["value"], "ngram-mod")
        self.assertEqual(research.draft_ideas([], [{"flag": "--spec-type", "value": "draft-mtp"}]), [])

    def test_what_is_already_typed_is_not_suggested_again(self):
        for box in (["-ot", ".ffn_.*_exps.=CPU"], ["--cpu-moe"]):
            ideas = configurator.moe(BIG, True) + [{"flag": "-ot", "value": ".ffn_.*_exps.=CPU"}]
            good, _ = configurator.check(ideas, ENTRIES, [], {}, box + ["--moe-cache-mib", "auto"])
            self.assertEqual(good, [])


if __name__ == "__main__":
    unittest.main()
