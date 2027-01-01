"""The list of spoken orders (core/said_help.py) tells the truth: each example is said to the code that listens, in the place where it is said to work."""
import unittest

from core import said_aloud, said_help, said_orders

SIGNS = {"period": ".", "comma": ",", "question mark": "?", "exclamation point": "!", "colon": ":", "new line": "\n", "new paragraph": "\n\n"}


class Help(unittest.TestCase):
    def test_every_example_works(self):
        for g in said_help.listing()["groups"]:
            for r in g["rows"]:
                for say in r["say"]:
                    if say == "hey agent":
                        self.assertEqual(said_orders.woke("Hey, agent.", say), "")
                    elif g["name"].startswith("Signs"):
                        if say in SIGNS:
                            self.assertEqual(said_aloud.alone(say), SIGNS[say])
                        else:
                            self.assertRegex(said_aloud.signs(say.replace("\u2026", "yes")), r'"yes"|\(yes\)')
                    else:
                        for cursor in (False, True) if not r["where"] else (r["where"] == "cursor",):
                            self.assertTrue(said_orders.order(say, *(("", "") if r["what"].startswith(("Right after", "The same without", "Marks")) else ("I like llama a lot. And two words more", "more")), cursor), (say, cursor))

    def test_every_order_of_the_code_stands_in_the_list(self):
        done = set()
        for g in said_help.listing()["groups"]:
            for r in g["rows"]:
                for say in r["say"]:
                    done |= {name for name, p in [*said_orders.ORDERS, *said_orders.PLACE, *said_orders.WIPE] if p.fullmatch(say)}
        missing = {name for name, _p in [*said_orders.ORDERS, *said_orders.PLACE]} - done - {"clear"}      # clear: "delete all that"
        self.assertEqual(missing, set())

    def test_how_he_asks(self):
        for said, of in (("Voice commands help.", ""), ("voice commands", ""), ("Voice commands help, delete.", "delete"), ("voice command help and then delete", "delete"), ("show me the voice commands for reading aloud", "reading aloud"), ("What can I say?", ""), ("what can I say about the cursor", "cursor")):
            got = said_orders.order(said)
            self.assertEqual((got["do"], got["name"]), ("help", of), said)
        for text in ("I looked for the voice commands in the settings yesterday", "help me with this", "what can I say to my boss about the money that is missing since Monday morning at ten"):
            self.assertNotEqual((said_orders.order(text) or {}).get("do"), "help", text)
        self.assertEqual(said_orders.order("close the help")["do"], "nohelp")

    def test_one_subject(self):
        got = said_help.listing("delete")
        self.assertEqual(got["groups"][0]["name"], "Delete and take back")
        self.assertLess(len(got["groups"]), len(said_help.GROUPS))
        self.assertEqual(len(said_help.listing("bananas")["groups"]), len(said_help.GROUPS))
        self.assertEqual(said_help.listing("bananas")["none"], "bananas")


if __name__ == "__main__":
    unittest.main()
