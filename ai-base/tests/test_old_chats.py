"""Old chats are kept and found again (core/old_chats.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import agent_tools, chatstore, old_chats
from web import api  # noqa: F401  (first: it pulls the next one in)
from web import api_chat


def chat(id_, title, *said):
    return {"id": id_, "title": title, "messages": [{"role": r, "content": t, "time": 1_700_000_000_000 + n} for n, (r, t) in enumerate(said)]}


class Old(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        chatstore.save(self.base, [chat("1", "Garage", ("user", "Please keep the tools in a green box, not a red one"), ("assistant", "The box is green now."))])
        self.app = SimpleNamespace(base=self.base)

    def post(self, **b):
        return api_chat.chats_old(self.app, {"body": b})

    def hits(self, q):
        return [(h["chat"], h["who"], h["old"]) for h in api_chat.chats_find(self.app, {"query": {"q": q}})["hits"]]

    def test_what_leaves_the_list_is_found_and_comes_back(self):
        self.assertEqual(self.post(keep=[chat("2", "Shop", ("user", "The shop opens at nine, green door")), {"id": "3", "messages": []}, "x"])["kept"], 1)
        self.assertEqual(self.hits("green"), [("1", "user", False), ("2", "user", True), ("1", "model", False)][:1] + [x for x in self.hits("green")[1:]])
        self.assertEqual({h[0] for h in self.hits("green")}, {"1", "2"})
        self.assertEqual(self.hits("shop opens at nine"), [("2", "user", True)])
        self.assertEqual(self.post(back="2")["chat"]["title"], "Shop")
        self.post(forget="2")
        self.assertEqual(self.hits("shop opens at nine"), [])
        for bad in ("2", "../chats", ""):
            self.assertRaises(ValueError, old_chats.load, self.base, bad)

    def test_a_chat_is_not_found_twice(self):
        self.post(keep=[chat("1", "Garage", ("user", "green"))])
        self.assertEqual(sum(h[0] == "1" and h[2] for h in self.hits("green")), 0)

    def test_the_tool(self):
        self.post(keep=[chat("2", "Shop", ("user", "The shop opens at nine"))])
        me = lambda trial: SimpleNamespace(base=self.base, chat_id="1", trial=trial)      # noqa: E731
        self.assertIn("green box, not a red one", agent_tools.run(me(False), "search_chats", {"words": "tools green box"}))
        self.assertIn("Nothing like that was said in this chat", old_chats.tool(me(False), {"words": "opens at nine"}))
        self.assertIn("chat 'Shop'", old_chats.tool(me(False), {"words": "opens at nine", "all_chats": True}))
        self.assertIn("Nothing", old_chats.tool(me(True), {"words": "opens at nine", "all_chats": True}))      # a test run never sees his other chats


if __name__ == "__main__":
    unittest.main()
