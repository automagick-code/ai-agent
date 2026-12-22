"""Tool calls a model writes as text: found, hidden from the answer, named back to it."""
import unittest

from core import textcalls

NAMES = {"look", "read_file", "done", "edit_file"}
CALLS = {
    '<tool_call>\n{"name": "look", "arguments": {"words": ["a"]}}\n</tool_call>': "look",
    "<tool_call>\n<function=read_file>\n<parameter=path>\na.py\n</parameter>\n</function>\n</tool_call>": "read_file",
    '```json\n{"name": "done", "arguments": {"answer": "x"}}\n```': "done",
    '{"tool": "look", "args": {"words": ["a(b"]}}': "look",
    '[{"name": "look", "arguments": {}}, {"name": "done", "arguments": {}}]': "look",
    'done(answer="Fixed (all) of it.",\n     items=[])': "done",
    'edit_file({"path": "a.py", "old_text": "x)", "new_text": "y"})': "edit_file",
    '`read_file(path="a.py")`': "read_file",
}
PLAIN = ["done (all four bugs) and tested.", "look at shelf/store.py", '```json\n{"name": "Dune", "year": 1965}\n```\nThat is one book.',
         "I used read_file to see it.", "```python\nprint(done)\n```\nMore text.", "[1] a source\n[link](http://x)\nend", "<b>bold</b> text",
         '{"title": "Dune"}', "done", "call me Ann"]


def stream(text, size):
    screen, out = textcalls.Screen(NAMES), ""
    for i in range(0, len(text), size):
        out += screen.feed(text[i:i + size])
    rest = screen.rest()
    return out + textcalls.find(rest, NAMES)[1]


class Text(unittest.TestCase):
    def test_every_form_is_found_and_hidden(self):
        for text, name in CALLS.items():
            hits, left = textcalls.find("I will look now.\n" + text, NAMES)
            self.assertEqual(hits[:1], [name], text)
            self.assertEqual(left, "I will look now.", text)
            for size in (1, 3, 7, 1000):
                self.assertEqual(stream("I will look now.\n" + text, size).strip(), "I will look now.", (size, text))

    def test_plain_text_goes_through_unchanged(self):
        for text in PLAIN:
            self.assertEqual(textcalls.find(text, NAMES), ([], text))
            for size in (1, 5, 1000):
                self.assertEqual(stream(text + "\n\nLast line.", size), text + "\n\nLast line.")

    def test_the_note_names_the_tool_or_says_what_there_is(self):
        self.assertIn("Call look now", textcalls.say(["look"], ["look", "done"]))
        self.assertIn("Your tools now: done", textcalls.say(["edit_file"], ["done"]))
        self.assertIn("Write the answer", textcalls.say(["look"], []))


if __name__ == "__main__":
    unittest.main()
