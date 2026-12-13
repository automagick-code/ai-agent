import unittest

try:
    from core import roadmap
except ImportError:
    roadmap = None

TEXT = """# Plan
some words
- [ ] Database
  - [x] Categories
  - [ ] Restore
- [x] Screen
"""


@unittest.skipIf(roadmap is None, "core/roadmap.py not written yet")
class RoadmapTests(unittest.TestCase):
    def test_parse_builds_a_tree(self):
        tree = roadmap.parse(TEXT)
        self.assertEqual([(n["title"], n["done"]) for n in tree], [("Database", False), ("Screen", True)])
        self.assertEqual([n["title"] for n in tree[0]["children"]], ["Categories", "Restore"])
        self.assertEqual(tree[1]["children"], [])

    def test_tick_changes_only_that_line(self):
        self.assertEqual(roadmap.tick(TEXT, "Restore"), TEXT.replace("- [ ] Restore", "- [x] Restore"))
        self.assertEqual(roadmap.tick(TEXT, "Nothing"), TEXT)

    def test_no_checkboxes(self):
        self.assertEqual(roadmap.parse("# only words"), [])
