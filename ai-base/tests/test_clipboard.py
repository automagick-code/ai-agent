import base64
import unittest
from unittest import mock

from core import clipboard


class ClipboardTest(unittest.TestCase):
    def test_copy_keeps_non_english_text(self):
        with mock.patch.object(clipboard, "_ps", return_value="") as ps:
            clipboard.copy("héllo 🍌")
        self.assertEqual(base64.b64decode(ps.call_args[0][1]).decode("utf-8"), "héllo 🍌")

    def test_paste_decodes(self):
        packed = base64.b64encode("a\r\nb é".encode("utf-8")).decode("ascii")
        with mock.patch.object(clipboard, "_ps", return_value=packed):
            self.assertEqual(clipboard.paste(), "a\nb é")
