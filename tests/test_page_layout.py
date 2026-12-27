"""The page: where the running model stands, the X of a chat, and the sheet for small windows. Reads the files; how it looks needs a browser."""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"


def text(name):
    return (STATIC / name).read_text(encoding="utf-8")


class Layout(unittest.TestCase):
    def test_the_running_model_stands_right(self):
        row = text("index.html").split('class="bottom-row"')[1].split("</form>")[0]
        self.assertLess(row.index('class="grow"'), row.index('id="modelPill"'))
        self.assertLess(row.index('id="modelPill"'), row.index('id="micBtn"'))

    def test_the_x_has_its_own_room(self):
        rule = re.search(r"\.chat-item \.del \{([^}]*)\}", text("style.css"))[1]
        self.assertNotIn("absolute", rule)
        self.assertIn("flex: none", rule)

    def test_the_whole_name_of_a_chat_on_hover(self):
        self.assertRegex(text("js/chat.js"), r'class: "title", title: \[c\.title')

    def test_the_sheet_for_small_windows_is_loaded_last(self):
        sheets = re.findall(r'/static/(\w+\.css)', text("index.html"))
        self.assertEqual(sheets[-1], "small_window.css")
        self.assertTrue(all((STATIC / s).is_file() for s in sheets))


if __name__ == "__main__":
    unittest.main()
