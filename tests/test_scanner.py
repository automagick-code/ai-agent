import tempfile
import unittest
from pathlib import Path

from core import scanner
from tests.helpers import make_gguf

SNAP = "snapshots/abdd624b12ebf020b767fff532ff44fe552b28c3"


class NameTests(unittest.TestCase):
    def test_parse_name(self):
        cases = {
            "Qwen3.8-27B-UD-Q4_K_M.gguf": ("Qwen3.8-27B", "UD-Q4_K_M"),
            "Qwen3.8-27B-UD-IQ2_S.gguf": ("Qwen3.8-27B", "UD-IQ2_S"),
            "Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf": ("Qwen3.6-35B-A3B", "UD-Q4_K_XL"),
            "Ornith-1.5-9B-Q6_K.gguf": ("Ornith-1.5-9B", "Q6_K"),
            "model-q8_0.gguf": ("model", "Q8_0"),
            "Foo-7B-BF16.gguf": ("Foo-7B", "BF16"),
            "plainname.gguf": ("plainname", "unknown"),
            "Ornith-1.5-35B-OBLITERATED-Q4_K_M-MTP.gguf": ("Ornith-1.5-35B-OBLITERATED", "Q4_K_M-MTP"),
            "x-7B.UD-Q4_K_XL.imatrix.gguf": ("x-7B-imatrix", "UD-Q4_K_XL"),
            "Model-Q2-7B.gguf": ("Model-Q2-7B", "unknown"),
        }
        for filename, (base, quant) in cases.items():
            got = scanner.parse_name(filename)
            self.assertEqual((got[0], got[1]), (base, quant), filename)

    def test_shard_name(self):
        base, quant, n, total = scanner.parse_name("Big-70B-Q4_K_M-00002-of-00004.gguf")
        self.assertEqual((base, quant, n, total), ("Big-70B", "Q4_K_M", 2, 4))

    def test_hub_repo(self):
        self.assertEqual(scanner.hub_repo(("hub", "models--unsloth--Qwen3.8-27B-GGUF", "snapshots")),
                         "unsloth/Qwen3.8-27B-GGUF")
        self.assertIsNone(scanner.hub_repo(("folder", "model.gguf")))

    def test_size_matches_what_the_old_app_showed(self):
        self.assertEqual(scanner.size_gb(int(15.43 * 1024 ** 3)), 15.43)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def hub(self, repo, files, snap="snapshots/aaa"):
        d = self.root / "hub" / f"models--{repo.replace('/', '--')}" / snap
        for name, kw in files.items():
            make_gguf(d / name, **kw)
        return d

    def by_id(self, result):
        return {m["id"]: m for m in result["models"]}

    def test_the_users_real_layout(self):
        self.hub("ornith-ai/Ornith-1.5-9B-GGUF", {
            "mmproj-Ornith-1.5-9B-BF16.gguf": {"arch": "clip"}, "Ornith-1.5-9B-Q6_K.gguf": {}})
        self.hub("unsloth/Qwen3.6-35B-A3B-GGUF", {
            "mmproj-F16.gguf": {"arch": "clip"}, "Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf": {"arch": "qwen3", "experts": 128}})
        self.hub("unsloth/Qwen3.8-27B-GGUF", {
            "mmproj-F16.gguf": {"arch": "clip"}, "Qwen3.8-27B-UD-IQ2_S.gguf": {"pad": 100},
            "Qwen3.8-27B-UD-Q4_K_M.gguf": {"pad": 900}})
        result = scanner.scan(self.root)
        models = self.by_id(result)
        self.assertEqual(sorted(models), ["ornith-ai/Ornith-1.5-9B-GGUF", "unsloth/Qwen3.6-35B-A3B-GGUF",
                                          "unsloth/Qwen3.8-27B-GGUF"])
        self.assertEqual(result["warnings"], [])
        q27 = models["unsloth/Qwen3.8-27B-GGUF"]
        self.assertEqual(q27["name"], "Qwen3.8-27B")
        self.assertEqual([q["quant"] for q in q27["quants"]], ["UD-IQ2_S", "UD-Q4_K_M"])  # smallest first
        self.assertTrue(all(q["mmproj"].endswith("mmproj-F16.gguf") for q in q27["quants"]))
        self.assertTrue(q27["vision"])
        for m in models.values():  # no projector ever shows up as a model/quant
            self.assertFalse(any("mmproj" in q["file"] for q in m["quants"]))
        self.assertTrue(models["unsloth/Qwen3.6-35B-A3B-GGUF"]["info"]["moe"])
        self.assertEqual(models["unsloth/Qwen3.6-35B-A3B-GGUF"]["info"]["architecture"], "qwen3")

    def test_projector_found_by_header_when_name_gives_no_hint(self):
        self.hub("a/Model-GGUF", {"vision-adapter.gguf": {"arch": "clip"}, "Model-Q4_K_M.gguf": {}})
        m = self.by_id(scanner.scan(self.root))["a/Model-GGUF"]
        self.assertEqual(len(m["quants"]), 1)
        self.assertTrue(m["quants"][0]["mmproj"].endswith("vision-adapter.gguf"))

    def test_a_size_inside_the_name_is_shown_and_the_key_stays(self):
        """12-27: his obliterated model showed "unknown". His settings hang on the key, so that one does not change."""
        self.hub("me/Orn-OBLITERATED-GGUF", {"Orn-OBLITERATED-Q4_K_M-MTP.gguf": {}, "Orn-OBLITERATED-Q8_0.gguf": {"pad": 50}, "Orn-OBLITERATED-Q6_K-MTP.gguf": {"pad": 90}})
        got = self.by_id(scanner.scan(self.root))["me/Orn-OBLITERATED-GGUF"]["quants"]
        self.assertEqual([(q["quant"], q["key"].split("::")[1]) for q in got], [("Q4_K_M-MTP", "unknown"), ("Q8_0", "Q8_0"), ("Q6_K-MTP", "unknown#2")])

    def test_two_snapshots_do_not_duplicate(self):
        self.hub("a/Model-GGUF", {"Model-Q4_K_M.gguf": {}}, snap="snapshots/old")
        self.hub("a/Model-GGUF", {"Model-Q4_K_M.gguf": {"pad": 5}}, snap="snapshots/new")
        m = self.by_id(scanner.scan(self.root))["a/Model-GGUF"]
        self.assertEqual(len(m["quants"]), 1)

    def test_blobs_folder_and_non_gguf_ignored(self):
        d = self.root / "hub" / "models--a--M-GGUF"
        make_gguf(d / "blobs" / "deadbeef.gguf")
        (d / "blobs" / "cafe").write_bytes(b"x")
        (self.root / "notes.txt").write_text("hi")
        self.assertEqual(scanner.scan(self.root)["models"], [])

    def test_loose_files_group_quants_of_one_model(self):
        make_gguf(self.root / "Llama-3-8B-Q4_K_M.gguf")
        make_gguf(self.root / "Llama-3-8B-Q8_0.gguf", pad=50)
        make_gguf(self.root / "Other-1B-Q4_K_M.gguf")
        models = self.by_id(scanner.scan(self.root))
        self.assertEqual(sorted(models), ["local/Llama-3-8B", "local/Other-1B"])
        self.assertEqual([q["quant"] for q in models["local/Llama-3-8B"]["quants"]], ["Q4_K_M", "Q8_0"])
        self.assertEqual(models["local/Llama-3-8B"]["source"], "local")

    def test_loose_projector_only_pairs_with_the_right_family(self):
        make_gguf(self.root / "A-7B-Q4_K_M.gguf")
        make_gguf(self.root / "B-3B-Q4_K_M.gguf")
        make_gguf(self.root / "mmproj-A-7B-F16.gguf", arch="clip")
        models = self.by_id(scanner.scan(self.root))
        self.assertTrue(models["local/A-7B"]["quants"][0]["mmproj"])
        self.assertIsNone(models["local/B-3B"]["quants"][0]["mmproj"])

    def test_folder_inside_folder_layout(self):
        make_gguf(self.root / "vendor" / "model-x" / "Model-X-Q5_K_M.gguf")
        models = scanner.scan(self.root)["models"]
        self.assertEqual([m["id"] for m in models], ["local/Model-X"])

    def test_split_models_become_one_entry(self):
        for i in (1, 2, 3):
            make_gguf(self.root / f"Big-70B-Q4_K_M-0000{i}-of-00003.gguf", pad=10)
        q = scanner.scan(self.root)["models"][0]["quants"][0]
        self.assertEqual(q["shards"], 3)
        self.assertTrue(q["file"].endswith("00001-of-00003.gguf"))

    def test_incomplete_split_is_reported_not_listed(self):
        make_gguf(self.root / "Big-70B-Q4_K_M-00001-of-00003.gguf")
        result = scanner.scan(self.root)
        self.assertEqual(result["models"], [])
        self.assertIn("Incomplete split model", result["warnings"][0])

    def test_unreadable_header_still_listed_with_warning(self):
        (self.root / "Odd-7B-Q4_K_M.gguf").write_bytes(b"garbage")
        result = scanner.scan(self.root)
        self.assertEqual(result["models"][0]["id"], "local/Odd-7B")
        self.assertIn("Could not read the header", result["warnings"][0])

    def test_missing_or_empty_folder(self):
        self.assertIn("not found", scanner.scan(self.root / "nope")["warnings"][0])
        self.assertEqual(scanner.scan(self.root)["models"], [])


if __name__ == "__main__":
    unittest.main()
