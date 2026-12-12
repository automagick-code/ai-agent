import json
import tempfile
import unittest
from pathlib import Path

from core import approvals, context_budget, lessons, roles, unsloth
from core.catalog import load


class Round5Tests(unittest.TestCase):
    def test_approval_timeout_is_not_a_denial(self):
        approvals.WAIT_SECONDS = 1
        steps = approvals.wait({"summary": "x"})
        next(steps)
        with self.assertRaises(StopIteration) as done:
            while True:
                next(steps)
        self.assertIsNone(done.exception.value)
        approvals.WAIT_SECONDS = 600

    def test_roles_and_notes(self):
        base = Path(tempfile.mkdtemp())
        self.assertIn("Do it all", roles.names(base))
        roles.save(base, "Mine", "hello")
        roles.reset_or_delete(base, "Mine")
        self.assertNotIn("Mine", roles.names(base))
        roles.save(base, "Plain chat", "changed")
        roles.reset_or_delete(base, "Plain chat")
        self.assertIn("helpful", roles.read(base, "Plain chat"))
        lessons.ensure_notes(base, "C:/p")
        lessons.add_note(base, "I like tabs")
        self.assertIn("I like tabs", lessons.note(base))
        lessons.delete(base, "notes", 0)
        self.assertNotIn("ai agent", lessons.note(base))

    def test_plain_chat_drops_oldest_and_summary_is_used(self):
        chat = [{"role": "system", "content": "s"}]
        for n in range(30):
            chat += [{"role": "user", "content": f"q{n} " + "x" * 800}, {"role": "assistant", "content": "a" * 800}]
        chat.append({"role": "user", "content": "LAST"})
        out = context_budget.fit(chat, [], 6000, 0.7, keep_first=False, summarize=lambda m: "SUMMARY")
        self.assertEqual(out[0]["content"], "s")
        self.assertIn("SUMMARY", out[1]["content"])
        self.assertEqual(out[-1]["content"], "LAST")
        self.assertNotIn("q0 ", json.dumps(out))

    def test_unsloth_flags_become_settings(self):
        entries = [e for g in load() for e in g["settings"]]
        tokens = ["--flash-attn", "on", "--jinja", "-c", "4096", "--fit", "on", "--fit-target", "369", "--reasoning", "on",
                  "--cache-type-k", "q4_0", "--cache-type-v", "q4_0", "--chat-template-kwargs", "{}", "--mystery", "1"]
        out = unsloth.to_settings(tokens, entries, 12288)
        ids = {i: v for i, _l, v in out["applied"]}
        self.assertEqual(ids["ctx_size"], 4096)
        self.assertEqual(ids["fit_percent"], 97)
        self.assertEqual(ids["reasoning"], "on")
        self.assertEqual(ids["kv_cache_type"], "q4_0")
        self.assertNotIn("fit", ids)
        self.assertIn("--mystery 1", out["custom"])
        self.assertIn("--jinja", out["skipped"])


if __name__ == "__main__":
    unittest.main()


class ConfiguratorTests(unittest.TestCase):
    def test_suggestions_skip_preferences(self):
        from core import configurator
        entries = [e for g in load() for e in g["settings"]]
        tokens = ["--flash-attn", "on", "--reasoning", "on", "-c", "4096", "--fit-target", "369", "--cache-type-k", "q4_0",
                  "--cache-type-v", "q4_0", "--spec-type", "draft-mtp", "--mystery", "1"]
        out = configurator.suggest({}, {"size_gb": 20}, entries, tokens, {"vram_gb": 12, "ram_gb": 32, "model_gb": 20, "max_ctx": 32768})
        keys = [p["key"] for p in out["proposals"]]
        for gone in ("reasoning", "ctx_size", "fit_percent", "--reasoning", "-c"):
            self.assertNotIn(gone, keys)
        for wanted in ("--flash-attn", "fit", "kv_cache_type", "spec_type", "--mystery"):
            self.assertIn(wanted, keys)
