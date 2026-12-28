"""12-27 16:00: one list of roles, the app's own texts open, each case of the Helper with its text, notes and tool words for chosen roles."""
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from core import flows, notes, outside_help, outside_text, plan_cards, role_cards as rc, role_texts as rt, roles, stack, talking, tool_words
from core.app import App


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.folder = self.base / "config" / "roles"
        self.folder.mkdir(parents=True)
        self.app = App(self.base)


class Moved(Base):
    def test_files_become_roles_once_and_the_one_in_use_stays(self):
        (self.folder / "Pirate.txt").write_text("Talk like a pirate.")
        (self.folder / "Long.txt").write_text("x" * 20000)
        (self.folder / "Builder.txt").write_text(roles.BUILDER)
        rc.change(self.base, {"op": "own", "role": {"name": "Pirate", "prompt": "another"}})
        self.app.settings.update(role="Pirate")
        self.assertEqual(roles.render(self.app), "Talk like a pirate.")
        own = {r["name"]: r["prompt"] for r in rc.load(self.base)["own"]}
        self.assertEqual((own["Pirate"], own["Pirate 2"], len(own["Long"]), "Builder" in own), ("another", "Talk like a pirate.", 20000, False))
        self.assertEqual(((self.folder / "Pirate.txt").is_file(), (self.folder / "Builder.txt").exists()), (True, False))
        self.assertEqual(rc.under(self.base, "look at it, Pirate 2"), "")            # it stands at the start already
        pirate = next(r for r in rc.load(self.base)["own"] if r["name"] == "Pirate 2")
        rc.change(self.base, {"op": "own", "role": {**pirate, "on": False}})
        self.assertEqual(roles.current(self.app), "Do it all")                  # off is off, also for the one in place of Main
        rc.change(self.base, {"op": "instead", "id": pirate["id"]})
        self.assertEqual(roles.current(self.app), "Pirate 2")
        rc.change(self.base, {"op": "own_drop", "id": next(r["id"] for r in rc.load(self.base)["own"] if r["name"] == "Pirate 2")})
        self.assertIn("careful local agent", roles.render(self.app))
        self.assertEqual(len(rc.load(self.base)["own"]), 2)

    def test_builder_changed_or_in_use_and_plain_chat(self):
        (self.folder / "Builder.txt").write_text("My builder")
        self.app.settings.update(role="Plain chat")
        self.assertEqual((roles.current(self.app), roles.render(self.app)), ("Plain chat", roles.SEED["Plain chat"]))
        self.assertEqual([r["prompt"] for r in rc.load(self.base)["own"]], ["My builder"])

    def test_unchanged_builder_in_use(self):
        self.app.settings.update(role="Builder")
        self.assertEqual((roles.render(self.app), roles.current(self.app)), (roles.BUILDER, "Builder"))

    def test_nothing_of_his(self):
        self.assertEqual((roles.current(self.app), rc.load(self.base)["own"]), ("Do it all", []))


class Texts(Base):
    def test_a_text_is_changed_and_put_back(self):
        said = plan_cards.how({"card": "coding"}, None)
        self.assertEqual(rt.step(self.base, "coding", said), said)
        rt.put(self.base, "coding", "Only this.")
        self.assertEqual(rt.step(self.base, "coding", said), rt.HEAD + "Only this.")
        self.assertEqual((rt.step(self.base, "write", said), rt.step(self.base, "coding", "")), (said, ""))
        rt.put(self.base, "coding", rt.usual("coding"))
        self.assertFalse(rt.listing(self.base)["coding"]["changed"])
        rt.put(self.base, "main", "Mine.")
        self.assertEqual(roles.render(self.app), "Mine.")
        rt.put(self.base, "main", "")
        self.assertIn("careful", rt.text(self.base, "main"))
        with self.assertRaises(ValueError):
            rt.put(self.base, "planning", "x")

    def test_talking(self):
        self.assertEqual(rt.talk(self.base, "c"), "")
        talking.heard("c", True)
        self.addCleanup(talking.heard, "c", False)
        self.assertEqual(rt.talk(self.base, "c"), talking.under("c"))
        rt.put(self.base, "talking", "Very short.")
        rc.change(self.base, {"op": "told", "id": "talking", "text": "Say Sir."})
        self.assertEqual(rt.talk(self.base, "c"), " Very short. Say Sir.")


class Cases(Base):
    def test_his_text_for_a_case(self):
        self.assertIn("<happened>", outside_text.usual_ask())
        got = outside_text.request("fix it", "", "", "boom <code>", "", "", [{"answer": "try x"}], own="Help: <step> / <happened>")
        self.assertTrue(got.startswith("Help: fix it / boom <code>\n\nADVICE 1"), got)
        self.assertIn("WHAT HAPPENED: boom", outside_text.request("fix it", "", "", "boom", "", own="Help me"))
        self.assertIn("REPLY RULES", outside_text.request("fix it", "", "", "boom", ""))
        said = outside_text.helper({"service": "s", "model": "m", "text": "t"}, 1, "at 1", "Do only that.")
        self.assertIn("Do only that. It did not work", said)
        self.assertNotIn("Now do it yourself", said)

    def test_text_and_flow_together(self):
        with mock.patch.object(flows, "text", lambda base, name: f"FLOW {name}" if name else ""):
            h = outside_help.Helper(self.base, types.SimpleNamespace(opt=lambda i: None, chat_id="c"), types.SimpleNamespace(s=stack.Stack(), loop=[], his=str), lambda: [None])
            self.assertEqual(h.then({}), "")
            self.assertEqual(h.then({"also": "a", "then": "first"}), "first\nFLOW a")
            self.assertIn("Now do it yourself", h.then({"also": "a"}))
            self.assertIn("ASK boom", h.text({}, "boom", own="ASK <happened>"))

    def test_make_a_flow_for_it(self):
        with mock.patch("core.planner.shared", lambda base, trial: self.base / "flows"):
            name = rt.flow_for(self.base, "tool")
            self.assertEqual(rc.load(self.base)["help"]["tool"]["also"], name)
            self.assertIn("1. Read the error", flows.text(self.base, name))
            rc.change(self.base, {"op": "help_own", "rows": [{"when": "access denied", "do": "usual"}]})
            mine = rt.flow_for(self.base, 0)
            self.assertEqual((rc.load(self.base)["help_own"][0]["do"], rc.load(self.base)["help_own"][0]["flow"]), ("flow", mine))
            self.assertNotEqual(rt.flow_for(self.base, "tool"), name)
            with self.assertRaises(ValueError):
                rt.flow_for(self.base, "nothing")


class Who(Base):
    def test_a_note_for_chosen_roles(self):
        n, _ = notes.add(self.base, "Keep comments")
        self.assertIn("Keep comments", notes.block(self.base))
        notes.change(self.base, n["id"], roles=["coding", "planning"], project=5)
        self.assertEqual((notes.block(self.base, 5), rc.for_step(self.base, "coding"), rc.for_step(self.base, "write", 5)), ("", "", ""))
        self.assertIn("Keep comments", flows.for_kind(self.base, "coding", 5))
        self.assertIn("Keep comments", rc.told(self.base, "planning", 5))
        notes.change(self.base, n["id"], roles=["main"])
        self.assertIn("Keep comments", notes.block(self.base, 5))

    def test_when_a_line_for_a_tool_counts(self):
        spec = [{"function": {"name": "web_search", "description": "Search."}}]
        say = lambda p=None: tool_words.add(self.base, spec, p)[0]["function"]["description"]
        tool_words.put(self.base, "web_search", "German first")
        self.assertIn("German first", say())
        tool_words.put(self.base, "web_search", [{"text": "A"}, {"text": "B", "when": "project", "of": 3}, {"text": "C", "when": "role", "of": "coding"}, {"text": "D", "when": "words", "of": "recipe, cake"}])
        self.assertEqual((say(), say(3)), ("Search. The user's own words for this tool: A", "Search. The user's own words for this tool: A B"))
        self.assertIn("For the tool web_search: C", rc.for_step(self.base, "coding"))
        self.assertIn("web_search: D", tool_words.under(self.base, "Find a cake", ["web_search"]))
        self.assertEqual((tool_words.under(self.base, "Find pancakes", ["web_search"]), tool_words.under(self.base, "a cake", ["x"])), ("", ""))
        with self.assertRaises(ValueError):
            tool_words.put(self.base, "web_search", [{"text": "A", "when": "words"}])


if __name__ == "__main__":
    unittest.main()
