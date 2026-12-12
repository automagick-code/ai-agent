import tempfile
import unittest
from pathlib import Path

from core import configurator, fitreport, gguf


class Update9Tests(unittest.TestCase):
    def test_draft_mtp_only_when_the_file_can_do_it(self):
        ideas = [{"flag": "--spec-type", "value": "draft-mtp"}, {"flag": "--spec-draft-n-max", "value": "2"},
                 {"flag": "--temp", "value": "1"}]
        kept, dropped = configurator.fix_for_file(ideas, [], False)
        self.assertEqual(([i["flag"] for i in kept], dropped), (["--temp"], True))
        self.assertEqual(configurator.fix_for_file(ideas, [], True), (ideas, False))
        path = Path(tempfile.mkdtemp()) / "m.gguf"
        path.write_bytes(b"GGUF....blk.40.nextn.eh_proj.weight")
        self.assertTrue(gguf.has_mtp(path))
        path.write_bytes(b"GGUF....blk.39.ffn.weight")
        self.assertFalse(gguf.has_mtp(path))

    def test_load_mode_and_error_words(self):
        self.assertEqual(configurator.moe_loading([])[0]["value"], "none")
        self.assertEqual(configurator.moe_loading([{"flag": "-ot", "value": "per_layer_token_embd=CPU"}]), [])
        said = fitreport.explain("W context type MTP requested but model doesn't contain MTP layers", "exited")
        self.assertIn("no MTP helper", said)


if __name__ == "__main__":
    unittest.main()
