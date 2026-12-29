"""The clean-up by the model (core/tidy_model.py): what it gives back is only taken when nothing was added, changed or lost (core/tidy_check.py)."""
import unittest
from types import SimpleNamespace
from unittest import mock

from core import tidy_model, turns
from core.tidy_check import wrong
from web import voice_again

SAID = "So I want to, I was thinking we should delete the old folder, not the new one, and send it to Bob at 5 o'clock"


class Check(unittest.TestCase):
    def test_what_is_all_right(self):
        for new in ("I was thinking we should delete the old folder, not the new one, and send it to Bob at 5 o'clock.", "So I want to... I was thinking: we should delete the old folder, not the new one. And send it to Bob at 5 o'clock."):
            self.assertEqual(wrong(SAID, new), "")
        self.assertEqual(wrong("don't open it it's bad", "Do not open it. It is bad."), "")
        self.assertEqual(wrong("delete the delete the big file", "Delete the big file."), "")

    def test_what_is_not(self):
        for new, about in ((SAID.replace("not ", ""), "not"), (SAID.replace(" at 5 o'clock", ""), "5"), (SAID.replace("Bob", "Rob"), "Rob"), (SAID.replace(" to Bob", ""), "Bob"), (SAID.replace("delete", "remove"), "remove"), (SAID.replace("delete the old folder, not the new one", "delete the new folder, not the old one"), "place"),
                           (SAID + " today", "today"), ("Sure, I will do that.", "new"), (SAID.replace("send it to Bob ", "to Bob "), "send"), ("", "nothing"), (SAID + "?", "question")):
            self.assertIn(about, wrong(SAID, new), new)
        self.assertIn("missing", wrong("open core/voice.py and look at the top", "Open and look at the top."))
        self.assertIn("missing", wrong("ask ornith about it", "Ask about it.", ["Ornith"]))
        self.assertIn("missing", wrong("keep two or three of them", "Keep three of them."))
        self.assertIn("missing", wrong("we went to the harbor by the old bridge where many boats were lying there quietly", "We went to the harbor."))


class Model(unittest.TestCase):
    def ask(self, answer, text=SAID, port=1):
        def asker(p, seconds):
            def ask(q, shape, system=""):
                if isinstance(answer, Exception):
                    raise answer
                return {"text": answer}
            return ask
        return tidy_model.make(text, port, [], asker), tidy_model.last["why"]

    def test_taken_or_not(self):
        good = "I was thinking we should delete the old folder, not the new one, and send it to Bob at 5 o'clock."
        self.assertEqual(self.ask(good), (good, ""))
        got, why = self.ask("Delete everything.")
        self.assertEqual(got, SAID)
        self.assertIn("changed too much", why)
        self.assertEqual(self.ask(TimeoutError())[0], SAID)
        self.assertEqual(self.ask(good, port=None), (SAID, "no model is loaded"))
        self.assertEqual(self.ask("x", "look into C:\\Users\\me and tell")[0], "look into C:\\Users\\me and tell")
        self.assertEqual(self.ask("x", "yes do it"), ("yes do it", ""))

    def test_the_route(self):
        app = SimpleNamespace(settings=SimpleNamespace(load=lambda: {"agent": {"voice.tidy": self.way}}), server=SimpleNamespace(status=lambda: {"state": "ready", "port": 5}))
        with mock.patch.object(tidy_model, "make", side_effect=lambda t, p, n: f"{t}!{p}"):
            for self.way, busy, want in (("model", [], "hello!5"), ("light", [], "hello"), ("model", ["c"], "hello")):
                with mock.patch.object(turns, "line", lambda b=busy: b):
                    self.assertEqual(voice_again.tidied(app, {"body": {"text": "hello"}})["text"], want)


if __name__ == "__main__":
    unittest.main()
