"""Names of settings are short, the old ones are still found, and his own order of a page knows the new ones (core/options_fixed.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import activity_rules, options, options_fixed
from core.store import JsonStore


class Names(unittest.TestCase):
    def test_two_words_at_most_and_an_explanation(self):
        here = [s for s in options.SETTINGS.values() if not s.get("old")]
        self.assertEqual([s["label"] for s in here if len(s["label"].split()) > 2], [])      # his word 01-01 23:42: one or two words that sound like a setting
        self.assertEqual([s["label"] for s in here if not s["help"].strip()], [])            # and 23:43: each has an i
        self.assertEqual([a[1] for a in [*options.ACTS, *options.PLACES] if len(a[1].split()) > 2 or not a[2]], [])
        self.assertEqual([n for n in activity_rules.NAME.values() if len(n.split()) > 2], [])
        self.assertEqual(set(activity_rules.NAME), set(activity_rules.SAY))
        labels = [s["label"] for s in here]
        self.assertEqual({x for x in labels if labels.count(x) > 1}, set())
        self.assertIn("Folders without undo", options.SETTINGS["keep.skip"]["was"])

    def test_his_order_comes_along(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = SimpleNamespace(base=Path(tmp.name), settings=JsonStore(Path(tmp.name) / "s.json"))
        app.settings.save({"layout": {"menu": [{"name": "Mine", "pages": ["Tests"]}], "pages": {
            "settings/": {"order": ["How the race works", "Keep the last", "Backup"], "own": ["Keep the last"], "rows": {"Backup": ["Keep the last", "Start with Windows", "Back up by itself"], "Keep the last": ["Keep free"]}},
            "tools/phone": {"order": [], "own": [], "rows": {"x": ["Passwords and keys"]}}, "tools/rules": {"order": [], "own": [], "rows": {"x": ["Passwords and keys"]}}}}})
        for _ in range(2):                                   # a second start changes nothing more
            options_fixed.clean(app)
            got = app.settings.load()["layout"]
            self.assertEqual(got["pages"]["settings/"], {"order": ["Model race", "Keep the last", "Backup"], "own": ["Keep the last"], "rows": {"Backup": ["Max backups", "Auto start", "Auto backup"], "Keep the last": ["Keep free"]}})
            self.assertEqual((got["pages"]["tools/phone"]["rows"]["x"], got["pages"]["tools/rules"]["rows"]["x"]), (["Passwords"], ["Passwords and keys"]))
            self.assertEqual(got["menu"], [{"name": "Mine", "pages": ["Tests"]}])


if __name__ == "__main__":
    unittest.main()
