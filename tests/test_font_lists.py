"""The lists of fonts and sizes (static/js/look_pick.js, fonts.js): the new sizes are saved, old values stay, and "usual" is what it was before."""
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from web import api

STATIC = Path(__file__).parent.parent / "static"
read = lambda name: (STATIC / name).read_text(encoding="utf-8")


class FontLists(unittest.TestCase):
    def test_every_known_font_and_new_size_can_be_saved(self):
        kept, app = {}, SimpleNamespace(settings=SimpleNamespace(update=lambda **k: kept.update(k), load=lambda: kept))
        known = re.findall(r'"([^"]+)"', read("js/fonts.js").split("const PICTURES")[0].split("const KNOWN")[1])
        self.assertGreater(len(known), 50)
        for name in known:
            look = {"--font": name, "--fs-page": "30px", "--fs-head": "14.5px", "--fs-side": "13px", "--fs-chat": "13.7px"}
            with mock.patch.object(api, "get_settings", lambda a, r: {}):
                api.appearance(app, {"body": {"look": look}})
            self.assertEqual(kept["look"], look)

    def test_the_usual_sizes_are_as_before(self):
        css = read("style.css")
        for line in ("--fs-page: calc(var(--fs-base) * 1.75);", "--fs-head: calc(var(--fs-base) * 1.2);", "--fs-side: var(--fs-small);"):
            self.assertIn(line, css)

    def test_nothing_known_before_is_gone(self):
        for name in ("Inter", "Segoe UI", "Calibri", "Bahnschrift", "Comic Sans MS", "Consolas", "Fira Code"):
            self.assertIn(f'"{name}"', read("js/fonts.js"))


if __name__ == "__main__":
    unittest.main()
