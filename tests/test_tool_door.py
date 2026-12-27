"""12-27 07:46: a tool the agent made uses tools of an MCP server inside (core/tool_door.py), against the real small server."""
import json
import urllib.error
import urllib.request
from core import recipes, tool_door
from core.policy import NotRun
from tests import test_mcp

CODE = '''"""Says things twice."""
from __future__ import annotations
import argparse
from symphony import tool
p = argparse.ArgumentParser(); p.add_argument("--word"); a = p.parse_args()
for n in range(2):
    print(n, tool("t__echo", text=a.word + str(n)))
'''


class Door(test_mcp.Base):
    def setUp(self):
        super().setUp()
        self.stdio()
        test_mcp.servers.get(self.base, "t").start(self.opt)

    def make(self, code=CODE, name="twice"):
        return self.desk.execute("tool", {"op": "make", "name": name, "about": "says it twice", "code": code, "inputs": {"word": "what"}, "where": "always"})

    def use(self):
        return {"op": "use", "name": "twice", "inputs": {"word": "hi"}}

    def test_it_works_and_only_as_allowed(self):
        self.make()
        self.set(tool__dot__twice="on")
        question = self.desk.gate("tool", self.use())                      # new MCP tools stand on Ask
        self.assertIn("t__echo", question["summary"])
        self.on("echo")
        self.set(tool__dot__twice="on", tool__dot__t__echo="on")
        self.assertIsNone(self.desk.gate("tool", self.use()))
        said = self.desk.execute("tool", self.use())
        self.assertTrue("0 " in said and "hi0" in said and "hi1" in said, said)
        self.set(tool__dot__t__echo="off")
        with self.assertRaises(NotRun):
            self.desk.gate("tool", self.use())

    def test_names_are_checked_when_it_is_made(self):
        for code, why in (('from symphony import tool\ntool("t__nothing")', "no MCP tool called t__nothing"), ('from symphony import tool\nn = "t__echo"\ntool(n)', "plain text"), ('from symphony import tool\ntool("run_command", command="x")', "no MCP tool called run_command")):
            with self.assertRaisesRegex(ValueError, why):
                self.make(code, "other")
        self.assertEqual(tool_door.uses("def tool(x): pass\ntool('a')"), [])

    def test_the_door_itself(self):
        self.on("echo")
        with tool_door.Door(self.access, ["t__echo"], self.opt) as env:
            def ask(name, word, **more):
                r = urllib.request.Request(env["SYMPHONY_DOOR"], json.dumps({"name": name, "args": {"text": "x"}}).encode(), {"X-Word": word, **more})
                return json.loads(urllib.request.urlopen(r, timeout=20).read())
            self.assertTrue(ask("t__echo", env["SYMPHONY_WORD"])["ok"])
            self.assertFalse(ask("t__where", env["SYMPHONY_WORD"])["ok"])      # not in the script
            for word, more in (("wrong", {}), (env["SYMPHONY_WORD"], {"Origin": "https://evil.example"})):
                with self.assertRaises(urllib.error.HTTPError):
                    ask("t__echo", word, **more)
        with self.assertRaises(OSError):
            urllib.request.urlopen(env["SYMPHONY_DOOR"], timeout=3)          # shut after the run

    def test_the_script_finds_its_helper(self):
        code = tool_door.ready(CODE)
        self.assertLess(code.index("__future__"), code.index("sys.path.insert"))
        self.assertLess(code.index("sys.path.insert"), code.index("from symphony"))
        self.assertEqual(tool_door.ready(code), code)
        self.assertEqual(tool_door.ready("print(1)"), "print(1)")
        compile(code, "x", "exec")
        self.assertTrue(recipes.write_script(self.base, "x", code))
