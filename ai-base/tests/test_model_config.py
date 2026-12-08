"""Tests for core.model_config: per-quant settings storage and resolution."""
import json
import os
import tempfile
import unittest
from pathlib import Path

# Ensure the ai-base directory is on sys.path so imports work from tests/
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from core import catalog
from core.model_config import ModelConfig, get_config, reset_config_for_test


CATALOG = catalog.settings(catalog.load())
BY_ID = {e["id"]: e for e in CATALOG}


def _make_store() -> tuple[ModelConfig, Path]:
    """Create a temporary store and return (config, path)."""
    td = tempfile.mkdtemp()
    sp = Path(td) / "model_settings.json"
    mc = ModelConfig(sp)
    return mc, sp


class AppValueTest(unittest.TestCase):
    def setUp(self):
        reset_config_for_test()
        self.mc, self.sp = _make_store()

    def tearDown(self):
        self.sp.unlink(missing_ok=True)
        reset_config_for_test()

    def test_set_and_get_app_value(self):
        """Setting an app-level value is persisted and returned."""
        self.mc.set_value("app", "ctx_size", 8192, CATALOG)
        self.assertEqual(self.mc.get_value("app", "ctx_size"), 8192)

    def test_layers_includes_app(self):
        """layers(quant_key) returns app settings as first layer."""
        self.mc.set_value("app", "ctx_size", 4096, CATALOG)
        layers = self.mc.layers("fake::Q4")
        # First layer should be "app default" with ctx_size=4096
        self.assertEqual(layers[0][0], "app default")
        self.assertEqual(layers[0][1].get("ctx_size"), 4096)

    def test_bad_value_raises(self):
        """set_value raises ValueError when catalog rejects the value."""
        with self.assertRaises(ValueError):
            self.mc.set_value("app", "top_p", 2.5, CATALOG)


class QuantOverrideTest(unittest.TestCase):
    def setUp(self):
        reset_config_for_test()
        self.mc, self.sp = _make_store()

    def tearDown(self):
        self.sp.unlink(missing_ok=True)
        reset_config_for_test()

    def test_quant_value_overrides_app(self):
        """Quant-specific value wins over app-level for the same id."""
        self.mc.set_value("app", "ctx_size", 4096, CATALOG)
        self.mc.set_value("quants", "Qwen3.8-27B::Q4_K_M", {"ctx_size": 16384})

        layers = self.mc.layers("Qwen3.8-27B::Q4_K_M")
        # Layer 0 = app (4096), layer 1 = model (16384)
        self.assertEqual(layers[0][1]["ctx_size"], 4096)
        self.assertEqual(layers[1][1]["ctx_size"], 16384)

    def test_resolve_uses_quant_override(self):
        """resolve() picks the quant layer value when both app and quant are set."""
        from core.resolve import resolve
        self.mc.set_value("app", "ctx_size", 4096, CATALOG)
        self.mc.set_value("quants", "Qwen3.8-27B::Q4_K_M", {"ctx_size": 16384})

        entry = BY_ID["ctx_size"]
        layers = self.mc.layers("Qwen3.8-27B::Q4_K_M")
        result = resolve(entry, layers, {})
        self.assertEqual(result["value"], 16384)
        self.assertIn("Qwen3.8-27B::Q4_K_M", result["source"])


class TwoQuantsSeparateTest(unittest.TestCase):
    def setUp(self):
        reset_config_for_test()
        self.mc, self.sp = _make_store()

    def tearDown(self):
        self.sp.unlink(missing_ok=True)
        reset_config_for_test()

    def test_two_quants_of_same_model_stay_separate(self):
        """Q4_K_M and F16 for the same model have independent values."""
        key_q4 = "Qwen3.8-27B::Q4_K_M"
        key_f16 = "Qwen3.8-27B::F16"

        self.mc.set_value("quants", key_q4, {"ctx_size": 8192})
        self.mc.set_value("quants", key_f16, {"ctx_size": 32768})

        layers_q4 = self.mc.layers(key_q4)
        layers_f16 = self.mc.layers(key_f16)

        # Q4's layer should have 8192
        self.assertEqual(layers_q4[1][1]["ctx_size"], 8192)
        # F16's layer should have 32768
        self.assertEqual(layers_f16[1][1]["ctx_size"], 32768)

    def test_app_value_shared_by_both_quants(self):
        """App-level values are visible to all quant layers."""
        self.mc.set_value("app", "gpu_layers", 32, CATALOG)
        key_q4 = "Qwen3.8-27B::Q4_K_M"
        layers = self.mc.layers(key_q4)
        self.assertEqual(layers[0][1]["gpu_layers"], 32)


class ClearValueTest(unittest.TestCase):
    def setUp(self):
        reset_config_for_test()
        self.mc, self.sp = _make_store()

    def tearDown(self):
        self.sp.unlink(missing_ok=True)
        reset_config_for_test()

    def test_clear_removes_key_from_store(self):
        """After clearing, the value is gone and defaults apply."""
        self.mc.set_value("app", "ctx_size", 8192, CATALOG)
        self.assertEqual(self.mc.get_value("app", "ctx_size"), 8192)

        self.mc.clear_value("app", "ctx_size")
        self.assertIsNone(self.mc.get_value("app", "ctx_size"))

    def test_clear_back_to_default_in_resolve(self):
        """After clearing a quant override, app value (or none) wins."""
        self.mc.set_value("quants", "Qwen3.8-27B::Q4_K_M", {"ctx_size": 16384})
        self.mc.clear_value("quants", "Qwen3.8-27B::Q4_K_M")

        layers = self.mc.layers("Qwen3.8-27B::Q4_K_M")
        # After clear, quant layer should not exist
        self.assertEqual(len(layers), 1)
        self.assertEqual(layers[0][0], "app default")

    def test_clear_does_not_save_empty_string(self):
        """Cleared values are deleted from JSON, not saved as empty."""
        self.mc.set_value("quants", "Qwen3.8-27B::Q4_K_M", {"ctx_size": 8192})
        self.mc.clear_value("quants", "Qwen3.8-27B::Q4_K_M")

        data = json.loads(self.sp.read_text())
        qdata = data.get("quants", {})
        self.assertNotIn("Qwen3.8-27B::Q4_K_M", qdata)


class CustomScopeTest(unittest.TestCase):
    def setUp(self):
        reset_config_for_test()
        self.mc, self.sp = _make_store()

    def tearDown(self):
        self.sp.unlink(missing_ok=True)
        reset_config_for_test()

    def test_custom_scope_stores_text(self):
        """Custom scope stores arbitrary text without catalog validation."""
        key = "Qwen3.8-27B::Q4_K_M"
        self.mc.set_value("custom", key, "--log-disable --warmup")
        self.assertEqual(self.mc.get_value("custom", key), "--log-disable --warmup")


if __name__ == "__main__":
    unittest.main()
