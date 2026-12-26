import unittest
from unittest import mock

from core import secret_box as box


class SecretBox(unittest.TestCase):
    def test_round_trip_and_not_readable(self):
        with mock.patch.object(box, "_crypt", lambda d, lock: bytes(b ^ 90 for b in d)):
            kept = box.seal("sk-tést-1")
            self.assertNotIn("sk-", kept)
            self.assertEqual(box.open_(kept), "sk-tést-1")

    def test_plain_text_is_refused(self):
        for bad in ("", None, "sk-plain"):
            with self.assertRaises(box.SecretError):
                box.open_(bad)
        with self.assertRaises(box.SecretError):
            box.seal("")
