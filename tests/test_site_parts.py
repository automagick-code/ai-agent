"""Learning mode: what is what on a website (core/site_parts.py). On a real page: tasks/browser_sight.py."""
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from core import browse, site_parts
from core.policy import NotRun

ROW = {"way": ["div.list", "article.post"], "example": "Thread 1", "count": 20}


class Parts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = tmp.name

    def test_his_word_stays(self):
        site_parts.put(self.base, "www.forum.test", {**ROW, "name": "post", "does": "a guess"}, "model")
        site_parts.put(self.base, "forum.test", {**ROW, "name": "thread", "does": "one discussion"})      # the same thing under his name
        self.assertEqual([(p["name"], p["by"]) for p in site_parts.of(self.base, "sub.forum.test")], [("thread", "he")])
        for name, way in (("thread", ["p"]), ("other", ROW["way"])):
            with self.assertRaisesRegex(ValueError, "His word stays"):
                site_parts.put(self.base, "forum.test", {"name": name, "way": way}, "model")
        self.assertEqual(site_parts.of(self.base, "else.test"), [])

    def test_only_what_is_a_way(self):
        for bad in ([], ["div{}"], ["div.a, body"], ["*"], ["div.a > b"], ["a:has(x)"]):
            with self.assertRaises(ValueError, msg=bad):
                site_parts.put(self.base, "forum.test", {"name": "x", "way": bad})
        for good in (["div.a-b_c", "span"], ["li[role=\"listitem\"]"], ["my-post[data-testid=\"post\"]"], ["div.md\\:flex"]):
            site_parts.put(self.base, "forum.test", {"name": "x", "way": good})
        with self.assertRaises(ValueError):
            site_parts.put(self.base, "forum.test", {"name": " ", "way": ["p"]})

    def test_he_changes_and_removes(self):
        row = site_parts.put(self.base, "forum.test", {**ROW, "name": "post"}, "model")
        site_parts.change(self.base, "forum.test", row["id"], name="thread", does="")
        self.assertEqual([(p["name"], p["by"]) for p in site_parts.of(self.base, "forum.test")], [("thread", "he")])
        site_parts.change(self.base, "forum.test", row["id"], True)
        self.assertEqual((site_parts.of(self.base, "forum.test"), site_parts.load(self.base)), ([], {}))

    def test_what_the_model_reads(self):
        tab = NS(parts=lambda op, arg: [{"name": "thread", "count": 2, "items": [{"n": 3, "text": "A", "has": [["price", 0, "$5"], ["title", 3, "Card"]]}, {"n": 0, "text": "B", "has": []}]}])
        self.assertEqual(site_parts.told(self.base, "forum.test", tab), "")
        site_parts.put(self.base, "forum.test", {**ROW, "name": "thread", "does": "one discussion"})
        said = site_parts.told(self.base, "forum.test", tab)
        self.assertIn("thread = one discussion", said)
        self.assertIn("1. price: $5; title: Card [3]\n2. B", said)
        self.assertIn("website was changed", site_parts.told(self.base, "forum.test", NS(parts=lambda *a: [])))

    def test_a_name_is_his_only_when_he_said_it(self):
        words = ["that is a thread, and the small one is the price"]
        access = NS(base=self.base, chat_id="c", his_words=lambda: words)
        tab = NS(parts=lambda op, arg: {**ROW, "way": [f"p.{'abc'[arg]}"]}, read=lambda: {})
        with mock.patch.object(browse, "here", lambda a, t: "forum.test"):
            browse._learn(access, tab, "name", {"number": 0, "text": "Thread: a talk"})
            browse._learn(access, tab, "name", {"number": 1, "text": "footer: nothing"})
            self.assertEqual({p["name"]: p["by"] for p in site_parts.of(self.base, "forum.test")}, {"Thread": "he", "footer": "model"})
            access.chat_id = browse.timers.MARK + "1"
            with self.assertRaisesRegex(NotRun, "timed job"):
                browse._learn(access, tab, "teach", {})


if __name__ == "__main__":
    unittest.main()
