"""Hidden chats, and the version that is shown (12-31 22:21; core/old_chats.py heads, web/server.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from core import chatstore, old_chats
from web import api, api_chat  # noqa: F401


class Hidden(unittest.TestCase):
    def test_out_of_the_list_and_back(self):
        base = Path(tempfile.mkdtemp())
        one = {"id": "5", "title": "Cards", "messages": [{"role": "user", "content": "hi", "time": 7000}]}
        old_chats.keep(base, [one, {"id": "6", "title": "Later", "messages": [{"role": "user", "content": "x", "time": 9000}]}])
        app = NS(base=base)
        self.assertEqual([(c["title"], c["n"], c["at"]) for c in api_chat.chats_hidden(app, {})["chats"]], [("Later", 1, 9000), ("Cards", 1, 7000)])
        back = api_chat.chats_old(app, {"body": {"back": "5"}})["chat"]
        self.assertEqual(back, one)                   # as it was
        chatstore.save(base, [back])
        self.assertEqual([c["id"] for c in old_chats.heads(base)], ["6"])      # in the list again: not in both
        api_chat.chats_old(app, {"body": {"forget": "6"}})
        self.assertEqual(old_chats.heads(base), [])


if __name__ == "__main__":
    unittest.main()
