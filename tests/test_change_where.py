"""Find, compare and edit in one request (core/change_where.py), with the app's real desk: its gate, its undo, its check of the syntax."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import change_where as cw, permissions, runner, same_text, plan_view, undo
from tests import test_stack_chat as chat

SHOP = '''"""Orders. to_pay is explained here."""
import money


@money.round
def to_pay(order):
    # what to_pay gives
    total = goods(order)
    if total > 100:
        total -= total * 0.1
    return total


class Box:
    def careful(self):
        return "careful"

    def total(self):
        return 1


def to_pay_all(orders):
    return [to_pay(x) for x in orders]
'''
MAIN = 'from shop import to_pay\n\nprint(f"to_pay: {to_pay({})}")\n'


class Change(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        top = Path(tmp.name).resolve()
        self.root, self.base, self.agent = top / "work", top / "app", {}
        self.root.mkdir()
        (self.base / "config").mkdir(parents=True)
        self.put("shop.py", SHOP)
        self.put("main.py", MAIN)
        self.put("README.md", "Call to_pay with an order.\n")

    def put(self, name, text):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_bytes(text.encode("utf-8"))

    def text(self, name="shop.py"):
        return (self.root / name).read_bytes().decode("utf-8")

    def desk(self):
        app = SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: {"folders": [str(self.root)], "agent": self.agent}))
        return runner.Runner(self.base, permissions.Access(app, "t"), undo.Changes(self.base, "t"))

    def go(self, desk=None, **args):
        said = cw.run(self.root, args, desk or self.desk())
        self.assertLessEqual(len(said), cw.MOST)
        return said

    def same(self, name="shop.py", text=SHOP):
        self.assertEqual(self.text(name), text)

    # ---------- a text ----------
    def test_one_place(self):
        said = self.go(what="to_pay", old="total -= total * 0.1", new="total -= total * 0.2")
        self.assertEqual(self.text(), SHOP.replace("0.1", "0.2"))
        self.assertEqual(said.files, ["shop.py"])
        self.assertIn("1 place changed in shop.py.\nCHANGED, it now reads:\nshop.py:10| total -= total * 0.2", said)

    def test_blanks_quotes_and_line_ends_may_differ(self):
        self.put("shop.py", SHOP.replace("\n", "\r\n"))
        self.go(what="careful", old="def careful( self ):\n    return 'careful'", new="def careful(self):\n    x = 1\n\n    return \"slow\"")
        self.assertEqual(self.text(), SHOP.replace('        return "careful"', '        x = 1\n\n        return "slow"').replace("\n", "\r\n"))

    def test_words_and_depth_may_not_differ(self):
        said = self.go(what="to_pay", old="total -= total * 0.15", new="total = 0")
        self.same()
        self.assertEqual(said.files, [])
        self.assertIn("DIFFERS from old, NOT changed:\nshop.py:10| total -= total * 0.1", said)
        said = self.go(what="to_pay", old="if total > 100:\n    total -= total * 0.1\n    return total", new="return 0")
        self.same()
        self.assertIn("differently deep", said)

    def test_already_so(self):
        args = {"what": "to_pay", "old": "return total", "new": "return total or 0"}
        self.go(**args)
        once = self.text()
        said = self.go(**args)
        self.same(text=once)
        self.assertIn("Already so, left alone:\nshop.py:11| return total or 0", said)

    def test_several_and_one_wanted(self):
        self.put("a.ini", "timeout = 30\n")
        self.put("b.ini", "timeout=30\n")
        self.put("c.ini", "timeout = 45\ntimeout = 300\n")
        args = {"what": "timeout", "old": "timeout = 30", "new": "timeout = 60"}
        said = self.go(**args)
        self.assertEqual((said.files, self.text("a.ini")), ([], "timeout = 30\n"))
        self.assertIn("2 places match and one was wanted", said)
        self.assertIn("a.ini:1| timeout = 30\nb.ini:1| timeout=30", said)
        self.assertIn("c.ini:1| timeout = 45\nc.ini:2| timeout = 300", said)
        self.assertEqual(self.go(**args, which="b.ini:1").files, ["b.ini"])
        said = self.go(**args, which="all")
        self.assertEqual((said.files, self.text("b.ini"), self.text("c.ini")), (["a.ini"], "timeout = 60\n", "timeout = 45\ntimeout = 300\n"))
        self.assertIn("Already so, left alone:\nb.ini:1", said)
        self.assertIn("There is no such place at c.ini:9", self.go(**{**args, "old": "timeout = 45"}, which="c.ini:9"))

    def test_delete_and_line_numbers(self):
        said = self.go(what="to_pay", old="# what to_pay gives\n", new="")
        self.assertEqual(self.text(), SHOP.replace("    # what to_pay gives\n", ""))
        self.assertIn("(deleted)", said)
        self.put("n.txt", "a = 1\nb\na = 1\n")
        self.assertIn("n.txt:1-2\n1| a = 2\n2| x\nn.txt:4-5\n4| a = 2\n5| x", self.go(what="a", where="n.txt", old="a = 1", new="a = 2\nx", which="all"))

    def test_more_lines_for_one(self):
        self.go(what="Box.total", old="return 1", new="if self:\n    return 1\nreturn 2")
        self.assertIn("        if self:\n            return 1\n        return 2\n", self.text())
        self.go(what="Box.total", old="return 2", new="x = 2\n        return x")      # only the first line without the indentation of the file
        self.assertIn("            return 1\n        x = 2\n        return x\n", self.text())

    # ---------- a whole function ----------
    def test_a_whole_function(self):
        said = self.go(what="to_pay", new="def to_pay(order):\n    return 5")
        self.assertIn("@money.round\ndef to_pay(order):\n    return 5\n\n\nclass Box", self.text())
        self.assertIn("shop.py:6-7\n6| def to_pay(order):\n7|     return 5", said)
        self.assertIn("to_pay stands also in: ", said)
        self.go(what="def careful(self)", new="    def careful(self):\n        return 7")
        self.assertIn("class Box:\n    def careful(self):\n        return 7\n\n    def total", self.text())
        self.go(what="Box.total", new="def total(self):\n    return 8")
        self.assertIn("    def total(self):\n        return 8\n", self.text())
        self.assertIn("Already so", self.go(what="Box.total", new="def total(self):\n    return 8"))

    def test_text_at_the_left_edge_inside_of_it(self):
        self.put("t.py", 'def f():\n    return """\nleft\n"""\n\n\nx = 1\n')
        self.go(what="f", where="t.py", new="def f():\n    return 2")
        self.assertEqual(self.text("t.py"), "def f():\n    return 2\n\n\nx = 1\n")

    def test_javascript(self):
        self.put("a.js", "function open(a)\n{\n  if (a) {\n    go();\n  }\n}\n\nconst last = 1;\n")
        self.go(what="open", where="a.js", new="function open(a) {\n  stop();\n}")
        self.assertEqual(self.text("a.js"), "function open(a) {\n  stop();\n}\n\nconst last = 1;\n")

    def test_not_a_program_any_more(self):
        said = self.go(what="to_pay", old="return total", new="return (total")
        self.same()
        self.assertEqual(said.files, [])
        self.assertIn("would no longer be valid: line", said)

    def test_only_the_head_against_a_whole_function(self):
        said = self.go(what="to_pay", old="def to_pay(order):", new="def to_pay(order):\n    return 5")
        self.same()
        self.assertIn("Leave old out", said)
        said = self.go(what="to_pay", old="def to_pay(order):", new="def to_pay(order, now):")
        self.assertIn("def to_pay(order, now):\n    # what", self.text())

    # ---------- a name ----------
    def test_rename(self):
        said = self.go(what="to_pay", new="due", which="all")
        self.assertEqual(self.text(), SHOP.replace("def to_pay(", "def due(").replace("[to_pay(", "[due("))
        self.assertEqual(self.text("main.py"), 'from shop import due\n\nprint(f"to_pay: {due({})}")\n')
        self.same("README.md", "Call to_pay with an order.\n")
        self.assertEqual(said.files, ["main.py", "shop.py"])
        self.assertIn("In a text or a comment, NOT changed", said)
        for place in ("README.md:1|", "shop.py:1|", "shop.py:7|", "main.py:3|"):
            self.assertIn(place, said.split("In a text")[1])
        self.go(what="to_pay", new="due", which="README.md:1, shop.py:7")
        self.assertIn("# what due gives", self.text())
        self.assertEqual(self.text("README.md"), "Call due with an order.\n")

    def test_one_step_of_undo(self):
        desk = self.desk()
        self.go(desk, what="to_pay", new="due", which="all")
        desk.execute("undo", {"op": "back"})
        self.same()
        self.same("main.py", MAIN)

    def test_what_is_not_clear_is_not_done(self):
        for args in ({"what": "to_pay", "new": "return 5 + 3"}, {"what": "to_pay|careful", "new": "x"}, {"what": ""}, {"what": "x", "where": "../"}, {"what": "x", "where": "none.py"}, {"what": "x", "old": "a", "new": "a"}, {"what": "x", "which": "some"}):
            with self.assertRaises(ValueError, msg=args):
                self.go(**args)
        self.same()

    # ---------- looking ----------
    def test_side_by_side(self):
        self.put("old/shop.py", SHOP.replace("0.1", "0.3"))
        self.put("third.py", SHOP)
        said = self.go(what="def to_pay")
        self.assertIn("old/shop.py:5-11\n5| @money.round\n6| def to_pay(order):", said)
        self.assertIn("shop.py:5 differs from the first (- only there, + only here):\n- total -= total * 0.3\n+ total -= total * 0.1", said)
        self.assertNotIn("changed", said)
        self.assertIn("old stands here:\nold/shop.py:10|", self.go(what="to_pay", old="total -= total*0.3"))

    def test_nothing_found(self):
        said = self.go(what="to_pya", old="return total", new="return 0")
        self.assertIn("The nearest names: to_pay (", said)
        self.assertIn("What you gave as old stands in: shop.py:11", said)
        self.assertIn("another form: shop.py:15| def careful", self.go(what="CAREFUL"))
        self.same()

    def test_a_long_answer_says_what_is_left_out(self):
        for n in range(30):
            self.put(f"d/m{n}.py", "\n".join(f"value_{k} = to_pay({k}) + some_other_long_name_{k}" for k in range(20)))
        said = self.go(what="to_pay", new="due", which="all")
        self.assertEqual(len(said.files), 32)
        self.assertIn("more places", said)
        self.assertIn("In a text", said)

    # ---------- the settings ----------
    def test_settings(self):
        self.agent = {"file.project.change": "no", "file.outside.change": "no", "tool.edit_file": "off"}
        said = self.go(what="to_pay", old="return total", new="return 1")
        self.same()
        self.assertIn("NOT CHANGED (NOT RUN: The tool edit_file is not available", said)
        self.agent = {"tool.edit_file": "ask"}
        desk = self.desk()
        said = cw.run(self.root, {"what": "to_pay", "old": "return total", "new": "return 1"}, desk, yes=lambda q: False)
        self.same()
        self.assertIn("the user did not allow it", said)

    def test_changed_in_the_meantime(self):
        look = cw.Look(self.root, {"what": "to_pay", "old": "return total", "new": "return 1"})
        self.put("shop.py", SHOP + "x = 1\n")
        look.write(self.desk())
        self.assertEqual((look.say().files, self.text()), ([], SHOP + "x = 1\n"))

    def test_other_encodings(self):
        (self.root / "w.txt").write_bytes("Grüße = 1\r\nb = 2\r\n".encode("utf-16"))
        self.go(what="b", where="w.txt", old="b = 2", new="b = 3")
        self.assertEqual((self.root / "w.txt").read_bytes(), "Grüße = 1\r\nb = 3\r\n".encode("utf-16"))


class InTheChat(chat.Chat):
    """Through web/api_agent.py and the loop."""
    CALL = ("change_where", {"what": "cost", "where": "office", "old": "3.9", "new": "4.9"})

    def file(self):
        return (self.root / "office/shipping.py").read_text(encoding="utf-8")

    def test_it_is_noted_at_its_step(self):
        before = self.file()
        last = self.say("take care of the shop", chat.STEPS, self.CALL, "Shall I go on?")
        got = self.tools(last)[1]
        self.assertNotEqual(self.file(), before)
        self.assertTrue(got.startswith("[change_where, call 2: WORKED]\n1 place changed in office/shipping.py."), got)
        self.assertIn("[You are at step 1", got)
        self.assertIn("call 2: changed office/shipping.py: '3.9' -> '4.9'", self.state().get(2)["log"][0])
        kept = plan_view.load(self.app.base / "config/stack/c1/checks.json")
        self.assertIn("office/shipping.py", json.dumps(kept))
        self.assertIn("change_where", [t["function"]["name"] for t in self.server.seen[0]["tools"]])

    def test_he_is_asked(self):
        from core import approvals
        self.agent["tool.edit_file"] = "ask"
        before = self.file()
        for answer in (False, True):
            self.say("take care of the shop", self.CALL, "Done.",
                     at=lambda ev: approvals.answer(ev["id"], answer) and None if ev["type"] == "approve" else None)
            self.assertEqual(self.file() == before, not answer)

    def test_only_looking_changes_nothing(self):
        before = self.file()
        last = self.say("take care of the shop", chat.STEPS, ("change_where", {"what": "cost"}), "Shall I go on?")
        self.assertEqual(self.file(), before)
        self.assertNotIn("[You are at step", self.tools(last)[1])
        self.assertIn("looked for 'cost'", self.state().get(2)["log"][0])


for name in [n for n in dir(chat.Chat) if n.startswith("test_") and n not in vars(InTheChat)]:
    setattr(InTheChat, name, None)                    # those run in their own file


class Same(unittest.TestCase):
    def test_whole_words(self):
        self.assertIsNone(same_text.pattern("to_pay").search("to_pay_all a$to_pay"))
        self.assertTrue(same_text.pattern("f( 'a',b )").search('f("a", b)'))
        self.assertIsNone(same_text.pattern("return x").search("returnx"))
        self.assertIsNone(same_text.pattern("10").search("100"))


class Everywhere(Change):
    """A word goes out of the whole project (test "school", 12-27 20:27)."""

    def clients(self):
        self.put("clients.py", "CLIENT = 'client'\n\n\ndef find_client(rows, id):\n    \"\"\"The client with this id.\"\"\"\n    return [c for c in rows if c['client'] == id]\n")
        self.put("bank.py", "def line(client):\n    return {'client_id': client['id']}\n")
        self.put("send.py", "import bank\n\n\nclient_id = 1\nclients = []\nprint('Client', client_id)\n")
        self.put("data.json", '{"clients": [{"client": 1}]}\n')

    def test_everywhere(self):
        self.clients()
        said = self.go(what="client", new="member", everywhere=True, but="bank.py, client_id")
        self.assertEqual(self.text("clients.py"), "MEMBER = 'member'\n\n\ndef find_member(rows, id):\n    \"\"\"The member with this id.\"\"\"\n    return [c for c in rows if c['member'] == id]\n")
        self.assertEqual(self.text("bank.py"), "def line(client):\n    return {'client_id': client['id']}\n")
        self.assertEqual(self.text("send.py"), "import bank\n\n\nclient_id = 1\nmembers = []\nprint('Member', client_id)\n")
        self.assertEqual(self.text("data.json"), '{"members": [{"member": 1}]}\n')
        for part in ("9 places changed in 3 files", "find_client -> find_member", "bank.py (3)", "client_id (2)", "rename clients.py to members.py"):
            self.assertIn(part, said)
        self.assertEqual(sorted(said.files), ["clients.py", "data.json", "send.py"])

    def test_only_counts(self):
        self.clients()
        said = self.go(what="client", everywhere=True)
        self.assertIn("client_id (3)", said)
        self.assertIn("Nothing was changed", said)
        self.assertIn("def find_client", self.text("clients.py"))

    def test_whole_files_in_which(self):
        self.clients()
        said = self.go(what="client", new="member", which="bank.py")
        self.assertIn("member['id']", self.text("bank.py"))
        self.assertIn("everywhere true", said)
        self.assertIn("'client'", self.text("clients.py"))
        self.assertIn("does not stand in main.py", self.go(what="client", new="member", which="main.py, clients.py"))

    def test_two_names_become_one(self):
        self.put("a.py", "client = 1\nmember = 2\n")
        self.assertIn("Mind: in a.py there was member already", self.go(what="client", new="member", everywhere=True))


def setUpModule():
    """The soft no before a question has tests of its own (test_switches.py); here the question comes at once."""
    from unittest import mock as _mock
    from core import asking
    p = _mock.patch.object(asking, "soften", lambda access, name, args, question: question)
    p.start()
    unittest.addModuleCleanup(p.stop)
