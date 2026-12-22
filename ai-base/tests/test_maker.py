"""Make a tool, make a workflow: described by the model, tried by the app, saved after the user's yes, then used by name."""
import sys
import unittest

from core.pieces import cards, compose, maker
from tests.test_driver import Drive

LINES = "name: count_words\nabout: Counts the words in a text file.\ncommand: {py} {script} {{file}}\ninput file: the text file\nexample file: {sample}\nworks when: words:\ngives: output\nseconds: 20"


class Lines(unittest.TestCase):
    def test_what_is_missing_is_said(self):
        _card, bad = maker.tool_card(maker.parse("name: x_tool\nabout: Does a thing here.\ncommand: x {a}\nworks when: ok"))
        self.assertIn("input a", " ".join(bad))
        self.assertIn("example a", " ".join(bad))
        self.assertIn("command", " ".join(maker.tool_card(maker.parse("name: x"))[1]))

    def test_a_card_comes_out(self):
        card, bad = maker.tool_card(maker.parse("- **name**: Shrink Pics\nabout: Shrinks pictures in a folder.\ncommand: `magick {folder}`\ninput folder: the folder\nexample folder: C:/p\nworks when: file folder\nseconds: 90 s"))
        self.assertEqual(bad, [])
        self.assertEqual((card["name"], card["in"]["folder"]["type"], card["do"]["tool"][0]["ok"], card["do"]["tool"][0]["args"]), ("shrink_pics", "folder", {"file": "{folder}"}, {"command": "magick {folder}", "seconds": 90}))

    def test_who_asks_for_a_maker(self):
        for text, want in (("Make me a workflow that researches a product and writes a report", "make_workflow"), ("create a tool for yourself from ffmpeg that cuts videos", "make_tool"),
                           ("make a tool for the app with a python script that counts words", "make_tool_from_script"), ("Build a tool called hw.py that reads out.csv", ""),
                           ("Fix the GitHub workflow", ""), ("add a build step to the workflow in .github/ci.yml", "")):
            self.assertEqual(compose.maker(text), want, text)


class Made(Drive):
    def tool(self):
        script = self.play / "count_words.py"
        lines = LINES.format(py=sys.executable.replace("\\", "/"), script=str(script).replace("\\", "/"), sample=str(self.play / "README.md").replace("\\", "/"))
        return script, lines

    def test_a_tool_is_made_tried_saved_and_used(self):
        script, lines = self.tool()
        code = "import sys\nprint('words:', len(open(sys.argv[1], encoding='utf-8').read().split()))\n"
        (self.play / "README.md").write_text("one two three", encoding="utf-8")
        ask = self.say(f"In {self.play}, make a tool for the app with a python script that counts the words in a file.",
                       [("done", {"answer": "count_words.py: read, split, print."})], [("write_file", {"path": str(script), "content": code})], [("done", {"answer": str(script)})],
                       [("done", {"answer": lines.replace("works when: words:", "works when: total:")})],            # wrong on purpose: the app's try shows it
                       [("done", {"answer": lines})], "Here is count words. Save it?")
        self.assertEqual(cards.own(self.base), {})
        self.assertIn("THE DRAFT", self.note(5))
        self.assertIn("count words: Counts the words", self.note(5))
        self.assertIn("Save it?", ask)
        self.say("yes", "Saved.")
        card = cards.own(self.base)["count_words"]
        self.assertIn("scripts", card["do"]["tool"][0]["args"]["command"])
        script.unlink()                                                                                             # the tool has its own copy
        said = self.say(f"Run count words on {self.play}/README.md", [("done", {"answer": f"file: {self.play}/README.md"})], "It has three words.")
        self.assertIn("words: 3", " ".join(str(s["answer"]) for s in self.plan()))
        self.assertIn("three", said)

    def test_no_means_nothing_saved(self):
        _script, lines = self.tool()
        self.say(f"In {self.play}, make a tool for yourself from python that prints hello.", [("done", {"answer": "python -c"})],
                 [("done", {"answer": "name: say_hello\nabout: Prints hello for a test.\ncommand: echo hello\nworks when: hello"})], "Save it?")
        self.say("no, forget it", "Nothing was saved.")
        self.assertEqual(cards.own(self.base), {})

    def ask(self, question, shape, system=""):
        if "about" in shape.get("properties", {}):
            self.asked.append(question)
            return self.drafts.pop(0)
        return super().ask(question, shape, system)

    def test_a_workflow_is_made_changed_and_used(self):
        first = {"name": "Price Watch", "about": "Looks up prices and writes them down.", "words": ["price check"], "pieces": [{"use": "search_web", "what": "prices of {what}"}]}
        second = dict(first, pieces=[*first["pieces"], {"use": "write_file", "what": "PRICES.md with the prices of {what}"}])
        self.drafts = [first, second]
        self.say("Make me a workflow that looks up prices of something.", "This is price watch: search. Save it?")
        self.say("also write them into PRICES.md", "Now it also writes PRICES.md. Save it?")
        self.assertIn("also write them into PRICES.md", self.asked[-1])
        self.assertEqual(cards.own(self.base), {})
        self.say("yes", "Saved.")
        self.assertEqual([r["use"] for r in cards.own(self.base)["price_watch"]["do"]["chain"]], ["search_web", "write_file"])
        self.say("Run price watch: 12 TB drives", "Looking.", "Looking.", "Looking.")
        self.assertIn("prices of 12 TB drives", self.plan()[0]["title"])


if __name__ == "__main__":
    unittest.main()
