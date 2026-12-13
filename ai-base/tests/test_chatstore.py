"""Tests for core.chatstore (load/save from JSON file)."""
import json
import tempfile
import unittest
from pathlib import Path

from core import chatstore


class ChatStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = Path(self.tmp.name) / "base"

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_missing_file(self):
        self.assertEqual(chatstore.load(self.base), [])

    def test_load_empty_file(self):
        (self.base / "config").mkdir(parents=True)
        (self.base / "config" / "chats.json").write_text("[]", encoding="utf-8")
        self.assertEqual(chatstore.load(self.base), [])

    def test_load_broken_json(self):
        (self.base / "config").mkdir(parents=True)
        (self.base / "config" / "chats.json").write_text("not json", encoding="utf-8")
        self.assertEqual(chatstore.load(self.base), [])

    def test_load_string_instead_of_list(self):
        (self.base / "config").mkdir(parents=True)
        (self.base / "config" / "chats.json").write_text('"hello"', encoding="utf-8")
        self.assertEqual(chatstore.load(self.base), [])

    def test_load_valid_chats(self):
        (self.base / "config").mkdir(parents=True)
        chats = [{"id": "1", "title": "A"}, {"id": "2", "title": "B"}]
        (self.base / "config" / "chats.json").write_text(
            json.dumps(chats), encoding="utf-8"
        )
        self.assertEqual(chatstore.load(self.base), chats)

    def test_load_trims_to_30(self):
        (self.base / "config").mkdir(parents=True)
        chats = [{"id": str(i), "title": str(i)} for i in range(40)]
        (self.base / "config" / "chats.json").write_text(
            json.dumps(chats), encoding="utf-8"
        )
        loaded = chatstore.load(self.base)
        self.assertEqual(len(loaded), 30)

    def test_save_and_load(self):
        chats = [{"id": "1", "title": "Test", "messages": []}]
        chatstore.save(self.base, chats)
        self.assertTrue((self.base / "config" / "chats.json").exists())
        self.assertEqual(chatstore.load(self.base), chats)

    def test_save_trims_to_30(self):
        chats = [{"id": str(i), "title": str(i)} for i in range(40)]
        chatstore.save(self.base, chats)
        loaded = chatstore.load(self.base)
        self.assertEqual(len(loaded), 30)
