import tempfile
import unittest
from pathlib import Path

from core import catalog, configurator, fitreport, guide

PAGE = """Run it:
```
llama-server -hf unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_XL \\
  --load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU --temp 1.0 --top-k 20
```
llama-server -hf unsloth/Qwen4-35B-A3B-GGUF --temp 0.7 --presence-penalty 1.5
MTP: add `--spec-type draft-mtp --spec-draft-n-max 2`."""


class Update7Tests(unittest.TestCase):
    def test_guide_commands_become_settings(self):
        ideas, url = guide.ideas("unsloth/Qwen4-35B-A3B-GGUF", readme=lambda r: "see https://unsloth.ai/docs/models/qwen4",
                                 read=lambda u: PAGE, search=lambda q: "")
        self.assertEqual(url, "https://unsloth.ai/docs/models/qwen4")
        moe = configurator.moe({"moe": True, "model_gb": 22, "vram_gb": 12}, True)
        good, _ = configurator.check(moe + ideas, catalog.settings(catalog.load()), [], {}, [])
        got = {p["key"]: (p["shown"], p["tick"]) for p in good}
        self.assertEqual(got["override_tensor"], ("per_layer_token_embd=CPU", True))
        self.assertEqual(got["lazy_mode"], ("on", True))
        self.assertEqual(got["spec_type"], ("draft-mtp", True))
        self.assertEqual(got["spec_draft_n_max"], ("2", True))
        self.assertEqual(got["load_mode"], ("mmap", True))
        self.assertEqual(got["top_k"], ("20", False))
        self.assertNotIn("presence_penalty", got)

    def test_fit_report(self):
        log = Path(tempfile.mkdtemp()) / "log"
        log.write_text("load_tensors: offloaded 41/41 layers to GPU\n  CUDA0 model buffer size = 7168.00 MiB\n"
                       "  CPU_Mapped model buffer size = 15360.00 MiB\n")
        self.assertEqual(fitreport.report(log), "GPU layers 41/41 · weights 7.0 GB on GPU, 15.0 GB in RAM")


if __name__ == "__main__":
    unittest.main()
