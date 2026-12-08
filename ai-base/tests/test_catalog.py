import re
import unittest

from core import catalog

HELP = catalog.CATALOG_DIR / "llama-help.txt"


class CatalogTest(unittest.TestCase):
    def test_no_mistakes(self):
        self.assertEqual(catalog.check(catalog.load()), [])

    def test_every_setting_has_help_text(self):
        self.assertEqual([e["id"] for e in catalog.settings(catalog.load()) if not e["help"]], [])

    @unittest.skipUnless(HELP.is_file(), "put llama-help.txt in the catalog folder")
    def test_flags_exist_in_llama_help(self):
        known = set(re.findall(r"(?<![\w-])--?[a-zA-Z][\w-]*", HELP.read_text(encoding="utf-8", errors="replace")))
        bad = []
        for e in catalog.settings(catalog.load()):
            for flag in [e["flag"], *e.get("also", []), *([e["off_flag"]] if "off_flag" in e else [])]:
                if flag not in known:
                    bad.append(f"{e['id']}: {flag}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
