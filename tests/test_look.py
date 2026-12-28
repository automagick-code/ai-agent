"""His colors and fonts: only plain values are saved (web/api.py appearance), and every name in look.js is a variable of style.css."""
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from web import api

STATIC = Path(__file__).parent.parent / "static"


class Look(unittest.TestCase):
    def test_only_plain_values(self):
        kept = {}
        app = SimpleNamespace(settings=SimpleNamespace(update=lambda **k: kept.update(k), load=lambda: kept))
        with mock.patch.object(api, "get_settings", lambda a, r: {}):
            api.appearance(app, {"body": {"look": {"--accent": "#ff8800", "--fs-chat": "13.5px", "--font": "Segoe UI", "smooth": True, "--bg": "url(http://x)", "--text": "red;}", "x": "#fff", "--line": 5}}})
        self.assertEqual(kept["look"], {"--accent": "#ff8800", "--fs-chat": "13.5px", "--font": "Segoe UI", "smooth": True})

    def test_every_entry_is_in_the_style(self):
        css = (STATIC / "style.css").read_text(encoding="utf-8")
        for name in re.findall(r'^\s*\["(--[\w-]+)"|, \["(--[\w-]+)"', (STATIC / "js" / "look.js").read_text(encoding="utf-8"), re.M):
            name = "".join(name)
            self.assertIn(name + ":", css)
            self.assertTrue(f"var({name})" in css + "".join((STATIC / f).read_text(encoding="utf-8") for f in ("look.css", "pages.css")), name)


if __name__ == "__main__":
    unittest.main()
