import unittest

from core import catalog
from core.command import build_args, preview, split_custom
from core.resolve import clean, resolve

ALL = catalog.settings(catalog.load())
BY_ID = {e["id"]: e for e in ALL}


class LogicTest(unittest.TestCase):
    def test_nothing_set_sends_nothing(self):
        self.assertEqual(build_args(ALL, []), ([], []))

    def test_model_layer_beats_app_layer(self):
        layers = [("app default", {"ctx_size": 4096}), ("this model", {"ctx_size": 8192})]
        self.assertEqual(resolve(BY_ID["ctx_size"], layers, {}), {"value": 8192, "source": "this model"})
        self.assertEqual(build_args(ALL, layers)[0], ["--ctx-size", "8192"])

    def test_env_is_shown_but_not_sent(self):
        got = resolve(BY_ID["ctx_size"], [], {"LLAMA_ARG_CTX_SIZE": "2048"})
        self.assertIsNone(got["value"])
        self.assertIn("LLAMA_ARG_CTX_SIZE", got["source"])

    def test_kv_sets_both(self):
        args, _ = build_args(ALL, [("m", {"kv_cache_type": "q8_0"})])
        self.assertEqual(args, ["--cache-type-k", "q8_0", "--cache-type-v", "q8_0"])

    def test_on_off(self):
        args, _ = build_args(ALL, [("m", {"cache_prompt": False, "metrics": True, "offline": False})])
        self.assertEqual(sorted(args), ["--metrics", "--no-cache-prompt"])

    def test_bad_values_are_refused(self):
        for key, value in [("top_p", 2), ("ctx_size", "lots"), ("reasoning", "maybe")]:
            with self.assertRaises(ValueError):
                clean(BY_ID[key], value)
        with self.assertRaises(ValueError):
            clean(BY_ID["ctx_size"], 9000, {"context_length": 8000})
        self.assertEqual(clean(BY_ID["gpu_layers"], "auto"), "auto")

    def test_router_settings_inactive_for_single_model(self):
        layers = [("m", {"models_max": 2})]
        self.assertEqual(build_args(ALL, layers)[0], [])
        self.assertEqual(build_args(ALL, layers, context={"mode": "router"})[0], ["--models-max", "2"])

    def test_custom_wins_and_keeps_windows_paths(self):
        args, warnings = build_args(ALL, [("m", {"ctx_size": 4096})], "-c 100")
        self.assertEqual(args, ["-c", "100"])
        self.assertEqual(len(warnings), 1)
        self.assertEqual(split_custom(r'--path "C:\My Files\ui"'), ["--path", r"C:\My Files\ui"])

    def test_secrets_hidden(self):
        self.assertNotIn("abc", preview(["x", "--api-key", "abc", "--hf-token=abc"]))


if __name__ == "__main__":
    unittest.main()
