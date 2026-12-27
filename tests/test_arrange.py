"""12-27 11:52: he arranges pages and menu himself. The page part (static/js/arrange.js) is tried in a real browser; here: what is kept, and what is not taken."""
import unittest

from web import api


class Settings:
    def __init__(self):
        self.d = {}

    def update(self, **k):
        self.d.update(k)

    def load(self):
        return self.d


class Layout(unittest.TestCase):
    def test_it_is_kept_and_nothing_odd_comes_in(self):
        app = type("App", (), {"settings": Settings()})()
        good = {"pages": {"tools/rules": {"order": ["A"], "own": ["A"], "rows": {"A": ["Download files"]}}}, "menu": [{"name": "Mine", "own": True, "pages": ["Research"]}]}
        api.appearance(app, {"body": {"layout": {**good, "more": 1}}})
        self.assertEqual(app.settings.d["layout"], good)
        api.appearance(app, {"body": {"layout": {"pages": [], "menu": "x"}}})
        self.assertEqual(app.settings.d["layout"], {"pages": {}, "menu": []})
        api.appearance(app, {"body": {"layout": {"pages": {"x": "y" * 400_000}, "menu": []}}})
        self.assertEqual(app.settings.d["layout"]["pages"], {})


if __name__ == "__main__":
    unittest.main()
