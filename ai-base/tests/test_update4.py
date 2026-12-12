import tempfile
import unittest
from pathlib import Path

from core import catalog, configurator, context_budget, hf, lessons, research, roles, scanner, summarize

ENTRIES = catalog.settings(catalog.load())


class Update4Tests(unittest.TestCase):
    def test_catalog_cleanup(self):
        groups = catalog.load()
        self.assertEqual(catalog.check(groups), [])
        ids = {e["id"] for e in catalog.settings(groups)}
        self.assertFalse(ids & {"metrics", "keep", "models_dir", "chat_template_file"})
        self.assertEqual({g["title"] for g in groups} & {"Security", "Chat Options", "Router Server"}, set())

    def test_no_defaults_no_overwrite_no_unsafe_flags(self):
        ideas = [{"flag": f, "value": v} for f, v in [("--fit", "on"), ("--spec-draft-n-max", "3"), ("--tools", "all"),
                 ("--reasoning-preserve", ""), ("--cache-type-k", "q4_0"), ("--flash-attn", "on"),
                 ("--model-draft", "nothing.gguf")]]
        good, bad = configurator.check(ideas, ENTRIES, [], {"kv_cache_type": "q8_0"}, [])
        self.assertEqual({p["key"]: p["tick"] for p in good}, {"kv_cache_type": False, "--flash-attn": True})
        self.assertTrue(any("not downloaded" in x for x in bad))

    def test_research_only_keeps_flags_on_the_page_and_adds_draft_file(self):
        files = ["C:\\m\\MTP\\dflash-X-Q8_0.gguf"]
        pages = [("Model page", "Run llama-server --flash-attn on --spec-type draft-dflash")]
        reply = 'ok [{"flag": "--flash-attn", "value": "on"}, {"flag": "--mlock"}, {"flag": "--spec-type", "value": "draft-dflash"}]'
        facts = {"vram_gb": 12, "ram_gb": 32, "model_gb": 22, "moe": True}
        found = research.ideas(1, pages, facts, files, 8192, ask=lambda port, user: reply)
        self.assertEqual([i["flag"] for i in found], ["--flash-attn", "--spec-type"])
        good, _bad = configurator.check(found + research.draft_ideas(files, found), ENTRIES, files, {}, [])
        self.assertEqual({p["key"]: p["value"] for p in good}["spec_draft_model"], files[0])

    def test_draft_files_are_not_models(self):
        root = Path(tempfile.mkdtemp())
        snap = root / "hub" / "models--u--X-GGUF" / "snapshots" / "abc"
        (snap / "MTP").mkdir(parents=True)
        (snap / "X-Q4_K_M.gguf").write_bytes(b"x" * 10)
        (snap / "MTP" / "dflash-X-Q8_0.gguf").write_bytes(b"x")
        model = scanner.scan(root)["models"][0]
        self.assertEqual([q["quant"] for q in model["quants"]], ["Q4_K_M"])
        self.assertEqual(len(model["quants"][0]["helpers"]), 1)
        self.assertTrue(hf.is_helper("MTP/dflash-X-Q8_0.gguf"))

    def test_summary_size_and_reads_everything(self):
        self.assertEqual(summarize.budget(1000, 131072), 1000)
        self.assertEqual(summarize.budget(40000, 131072), 8000)
        self.assertEqual(summarize.budget(200000, 262144), 12000)
        seen = []
        self.addCleanup(setattr, summarize, "_ask", summarize._ask)
        summarize._ask = lambda port, system, user, tokens: seen.append(user) or "notes"
        dropped = [{"role": "user", "content": f"msg{n} " + "x" * 3000} for n in range(20)]
        summarize.make(1, "p", 8192)(dropped)
        self.assertTrue(all(any(f"msg{n} " in s for s in seen) for n in range(20)))
        fitted = context_budget.fit(dropped, [], 8192, 0.7, summarize=summarize.make(1, "p", 8192))
        self.assertLess(context_budget.estimate(fitted), 8192 * 0.7)

    def test_old_compressor_text_updated_and_notes_switch_off(self):
        base = Path(tempfile.mkdtemp())
        roles.names(base)
        roles.save(base, "Compressor", roles.OUTDATED["Compressor"])
        self.assertIn("## Goal", roles.read(base, "Compressor"))
        lessons.add_note(base, "tabs")
        lessons.toggle(base, "tabs", False)
        self.assertNotIn("tabs", lessons.note(base))
        lessons.toggle(base, "tabs", True)
        self.assertIn("tabs", lessons.note(base))


if __name__ == "__main__":
    unittest.main()
