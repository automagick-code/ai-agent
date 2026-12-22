"""An MCP tool is a puzzle piece by itself: the model fills the blanks, the app calls it; a tool set to "ask" brings up the user's question."""
import json
import unittest
from unittest import mock

from core import agent_loop, approvals, closing, usage
from core.pieces import auto, cards, ways
from core.workplan import jobs, store
from tests.test_mcp import Base


class Pieces(Base):
    def go(self, turns, words="", chat=None, answers=None):
        from core.app import App
        from web import api_agent
        app = App(self.base)
        app.settings.update(folders=[str(self.root)], long_task=True, agent=dict(self.app.settings.load()["agent"], **{"sheet.make": "off", "keep.watch": False}))
        bodies, turns = [], iter(turns)

        def turn(port, body, calls):
            bodies.append(json.loads(json.dumps(body)))
            step = next(turns, "stop.")
            if isinstance(step, str):
                yield {"type": "content", "text": step}
            else:
                calls[0] = {"id": f"c{len(bodies)}", "name": step[0], "arguments": json.dumps(step[1])}

        def ask(question, shape, system=""):
            if answers and "commands" in shape.get("properties", {}):
                self.asked_words = question
                return answers
            return {"pieces": [{"use": "t__echo", "what": "say hello twice"}]} if "pieces" in shape.get("properties", {}) else {}
        asked = []
        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000), \
                mock.patch.object(closing, "asker", lambda port: ask), mock.patch.object(jobs, "classify", lambda m: ""):
            for event in api_agent.run(app, 1, chat or [{"role": "user", "content": words or f"In {self.root}, make the echo thing say hello two times."}], None, "chatP"):
                if event.get("type") == "approve":
                    asked.append(event)
                    approvals.answer(event["id"], True)
        from agent_memory import db
        with db.conn() as c:
            goal = c.execute("SELECT max(goal_id) g FROM wp_jobs").fetchone()["g"]
        return bodies, asked, store.steps(goal)

    def test_the_card_comes_from_the_schema(self):
        self.stdio("new").start(self.opt)
        self.on("echo")
        card = cards.all_cards(self.base)["t__echo"]
        self.assertEqual(cards.problems(dict(card, name="t_echo"), None), [])
        self.assertFalse(card["in"]["text"]["optional"])
        self.assertTrue(card["in"]["times"]["optional"])
        self.assertEqual(ways.typed({"text": "a", "times": "2"}, card["do"]["tool"][0]["types"]), {"text": "a", "times": 2})
        self.assertEqual(ways.typed({"times": ""}, {"times": "integer"}), {})

    def test_the_app_calls_it(self):
        self.stdio("new").start(self.opt)
        self.on("echo")
        _bodies, asked, steps = self.go([("done", {"answer": "text: hello hello"}), "It said hello."])
        self.assertEqual([(s["kind"], s["done"]) for s in steps], [("decide", True), ("check", True)])
        self.assertIn("hello hello", steps[1]["answer"])
        self.assertEqual(asked, [])

    def test_a_tool_on_ask_brings_the_question(self):
        self.stdio("new").start(self.opt)
        bodies, asked, steps = self.go([("done", {"answer": "text: hello"}), ("t__echo", {"text": "hello"}), ("done", {"answer": "It said hello."}), "It said hello."])
        self.assertEqual(len(asked), 1)
        self.assertIn("t__echo", [t["function"]["name"] for t in bodies[1]["tools"]])
        self.assertTrue(all(s["done"] for s in steps))

    def test_getting_to_know_a_server(self):
        from core.pieces import knowhow
        self.stdio("new").start(self.opt)                             # every tool still on "ask"
        row = lambda tool, needs, makes, example: {"tool": tool, "needs": needs, "makes": makes, "ends": [], "example": example, "note": ""}   # noqa: E731
        answers = {"commands": [row("t__echo", ["warm"], [], {"text": "hi"}), row("t__where", [], ["warm"], {"name": "PATH"}), row("t__change", [], [], {"to": "x"})]}
        words = "Get to know the t mcp server."
        found = [("web_search", {"query": "t server"}), ("done", {"answer": "nothing much"})]
        _b, asked, steps = self.go([found[1], found[1], found[1], "May I try these?"], words, None, answers)
        self.assertEqual([s["kind"] for s in steps], ["web", "check", "ask", "check"], [(s["title"][:50], str(s["answer"])[:200]) for s in steps])
        self.assertIn("t__echo", self.asked_words)
        _b, asked, steps = self.go(["Learned."], chat=[{"role": "user", "content": words}, {"role": "assistant", "content": "May I try these?"}, {"role": "user", "content": "yes"}], answers=answers)
        self.assertTrue(all(s["done"] for s in steps))
        kept = knowhow.load(self.base)
        self.assertEqual((kept["t__echo"]["needs"], kept["t__echo"]["tried"], kept["t__where"]["tried"]), (["warm"], "worked", "worked"), steps[-1]["answer"])
        self.assertEqual(asked, [])

    def test_a_saved_command_is_a_piece(self):
        from core import cards as tool_cards, recipes
        with mock.patch.object(recipes, "listing", lambda p, o: [{"name": "shrink", "kind": "recipe", "card": {"about": "Shrinks pictures.", "inputs": {"folder": "where they are"}}}]), \
                mock.patch.object(tool_cards, "open_db", lambda b: None):
            card = auto.own_tools(self.base)["shrink"]
        self.assertEqual(ways.fill(card["do"]["tool"][0]["args"], {"folder": "C:/p"})["inputs"], {"folder": "C:/p"})


if __name__ == "__main__":
    unittest.main()
