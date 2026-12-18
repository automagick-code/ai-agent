"""Coding help: the index, lookups, live trace, and the toolkit that switches itself on."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_tools, errors, permissions, toolkit
from core.code import codemap, index, live, parse_js, tool, views

FILES = {
    "app/store.py": '"""Keeps things."""\nclass Store:\n    def save(self, x):\n        return check(x)\n\n\n'
                    'def check(x):\n    """Is it fine?"""\n    return x\n',
    "app/web.py": "from app.store import Store\nfrom app import store as st\n\n\ndef post(req):\n    s = Store()\n"
                  "    return s.save(req)\n\n\ndef each(fn):\n    return fn(1)\n\n\ndef go():\n    return each(st.check)\n\n\n"
                  "def shadow(check):\n    return check(2)\n\n\nROUTES = {('POST', '/api/save'): post}\n",
    "static/api.js": "// Helpers\nexport async function api(path, body) {\n  return fetch(path, body);\n}\n",
    "static/page.js": 'import { api } from "./api.js";\n// check( in a comment is not a call\n'
                      'const send = async (x) => {\n  const t = `a ${x} }`;\n  await api("/api/save", { x });\n};\n'
                      "class Box {\n  open(a) {\n    if (a) { send(a); }\n  }\n}\n",
    "tests/test_store.py": "import unittest\nfrom app.web import post, go\n\n\nclass T(unittest.TestCase):\n"
                           "    def test_post(self):\n        self.assertEqual(post(3), 3)\n\n"
                           "    def test_go(self):\n        self.assertEqual(go(), 1)\n",
    "main.py": "import sys\nfrom app.web import post\n\n\ndef main():\n    print('got', post(sys.argv[1]))\n\n\n"
               "if __name__ == '__main__':\n    main()\n",
    ".gitignore": "old/\n*.gen.py\n",
    "old/copy.py": "def check(x): pass\n",
    "x.gen.py": "def check(x): pass\n",
}


class App:
    def __init__(self, base, **settings):
        self.base, self.settings = base, mock.Mock(load=lambda: settings)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base, self.root = Path(self.tmp.name).resolve() / "base", Path(self.tmp.name).resolve() / "proj"
        for name, text in FILES.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.access = permissions.Access(App(self.base, folders=[str(self.root)]))

    def ask(self, **args):
        return tool.run(self.base, self.access, args)


class Lookups(Base):
    def test_callers_follow_imports_classes_and_web_addresses(self):
        said = self.ask(op="callers", name="Store.save")
        self.assertIn("app/web.py:7 in post", said)
        self.assertNotIn("guess", said)
        self.assertIn("static/page.js:5 in send  [web address]", self.ask(op="callers", name="/api/save"))

    def test_ignored_and_shadowed_names_are_not_mixed_in(self):
        self.assertEqual(self.ask(op="find", name="check").count("check("), 1)        # old/ and *.gen.py are left out
        self.assertNotIn("shadow", self.ask(op="callers", name="check"))              # its own argument

    def test_trace_goes_from_the_screen_to_the_store(self):
        said = self.ask(op="trace", name="send")
        self.assertLess(said.index("post (app/web.py:5)"), said.index("Store.save (app/store.py:3)"))
        self.assertLess(said.index("Store.save"), said.index("check (app/store.py:7)"))
        self.assertIn("check (app/store.py:7)  [handed in as an argument]  (guess)", self.ask(op="trace", name="each"))

    def test_impact_names_the_tests_and_the_address(self):
        said = self.ask(op="impact", name="check")
        self.assertIn("Store.save", said.split("2 steps away")[0])
        self.assertIn("Web addresses that reach it: /api/save", said)
        self.assertIn("tests/test_store.py", said)

    def test_show_outline_and_helpful_errors(self):
        self.assertEqual(self.ask(op="show", name="check").splitlines()[0], "app/store.py lines 7-9 (the number and | are not in the file)")
        self.assertIn("Is it fine?", self.ask(op="outline", path="store.py"))
        self.assertIn("Close names: check", self.ask(op="show", name="chek"))         # an answer, not an error
        with self.assertRaisesRegex(ValueError, "op must be one of"):
            self.ask(op="")
        (self.root / "app/two.py").write_text("def post(a): pass\n")
        self.assertIn("app/two.py:post", self.ask(op="trace", name="post"))
        self.assertIn("app/two.py", self.ask(op="show", name="post", path="app/two.py"))

    def test_map_is_small_and_leaves_tests_out(self):
        said = self.ask(op="map")
        self.assertIn("app/store.py (9 lines): Keeps things.", said)
        self.assertNotIn("test_store.py", said)
        for i in range(300):
            (self.root / f"m{i}.py").write_text(f"def f{i}(a, b):\n    return a\n" * 3)
        self.assertLess(len(self.ask(op="map")), codemap.SIZE + 300)

    def test_js_strings_comments_and_one_line_arrows(self):
        got = parse_js.parse("const a = (x) => b(x);\nfunction b(x) { return /[/}]/.test(x) ? '}' : `}${c(1)}`; }\nfunction c() {}\n")
        self.assertEqual([(d["q"], d["line"], d["end"]) for d in got["defs"]], [("a", 1, 1), ("b", 2, 2), ("c", 3, 3)])
        self.assertIn(["b", "call", "c", 2, []], got["uses"])


class Handed(Base):
    """Functions kept in variables and arguments, and names in quotes (tool names)."""

    def setUp(self):
        super().setUp()
        (self.root / "app/loop.py").write_text(
            "def wrap(run, fit):\n    def run2(a):\n        return run(a)\n\n    def fit2(m):\n        return fit(m)\n"
            "    return run2, fit2\n\n\ndef make():\n    return lambda m: cut(m)\n\n\ndef cut(m):\n    return m\n\n\n"
            "def tool(name):\n    if name == 'wipe_disk':\n        return cut(name)\n\n\n"
            "def loop(run, fit):\n    call(fit)\n    return run(1)\n\n\ndef call(fn):\n    return fn(1)\n\n\n"
            "def start(long):\n    run, fit = tool, make()\n    if long:\n        run, fit = wrap(run, fit)\n"
            "    return loop(run, fit=fit)\n")
        (self.root / "tests/test_loop.py").write_text(
            "from app import loop\n\n\ndef fake(m):\n    return m\n\n\ndef test_it():\n    loop.loop(fake, fake)\n")

    def test_an_argument_says_what_is_put_in_it(self):
        said = self.ask(op="find", name="fit", path="app/loop.py")
        self.assertIn("in loop (app/loop.py:23): make (app/loop.py:10), wrap.fit2 (app/loop.py:5)", said)
        self.assertIn("in wrap (app/loop.py:1): make", said)
        self.assertNotIn("fake", said)                                  # only a test puts that in
        self.assertNotIn("wrap.fit2", said.split("in wrap (")[1].split("\n")[0])      # set before it is wrapped

    def test_trace_goes_through_arguments(self):
        said = self.ask(op="trace", name="loop.loop", depth=1)
        self.assertIn("24: wrap.fit2 (app/loop.py:5)  [held by fit, handed on here]  (guess)", said)
        self.assertIn("25: wrap.run2 (app/loop.py:2)  [handed in as an argument]  (guess)", said)
        self.assertIn("Test files that reach it: tests/test_loop.py", self.ask(op="impact", name="cut"))

    def test_a_quoted_tool_name_leads_to_its_handler(self):
        self.assertIn("app/loop.py:19 in tool", self.ask(op="find", name="wipe_disk"))


class Faults(unittest.TestCase):
    def test_a_missing_file_is_an_answer_but_a_real_error_is_not(self):
        def odd(command, said):
            return errors.harmless("run_command", {"command": command}, said)
        self.assertTrue(odd("cd /d C:\\x && del /F a.py 2>&1 & dir /b a.py", "ERROR: exit code 1\nFile Not Found"))
        self.assertTrue(odd("del a.py", "exit code 1\nCould Not Find C:\\x\\a.py"))
        self.assertFalse(odd("python a.py", "exit code 1\nFile Not Found"))
        self.assertFalse(odd("dir x && python a.py", "exit code 1\nTraceback: file not found"))
        self.assertFalse(odd("del a.py", "exit code 1\nAccess is denied."))
        watch = errors.Watch()
        for _ in range(4):
            self.assertFalse(watch.result("code", {}, True))
        self.assertEqual(watch.messages(), [])

    def test_do_not_save_is_understood_and_respected(self):
        for text in ("Do not change anything or save memories.", "don't save any memories", "Answer without saving memories",
                     "no new memories please", "never add a memory for this", "Do not remember this", "don't write to memory"):
            self.assertTrue(errors.no_saving(text), text)
        for text in ("don't forget to save a memory", "save a memory about this", "Do not stop. Read the memory page",
                     "the memory is not full, do not worry", "Do not fail to save memories", ""):
            self.assertFalse(errors.no_saving(text), text)
        for quiet in (True, False):
            watch = errors.Watch(quiet=quiet)
            watch.result("x", {}, False)
            watch.result("x", {}, False)
            self.assertEqual("save it with the memory tool" in watch.messages()[0]["content"], not quiet)


class Fresh(Base):
    def test_changes_are_seen_and_broken_files_keep_their_list(self):
        self.ask(op="map")
        path = self.root / "app/store.py"
        path.write_text(FILES["app/store.py"] + "\n\ndef extra():\n    return check(1)\n")
        self.assertIn("in extra", self.ask(op="callers", name="check"))
        index._open.clear()
        path.write_text("def broken(:\n")
        said = self.ask(op="outline", path="app/store.py")
        self.assertIn("does not parse", said)
        self.assertIn("extra", said)

    def test_only_changed_files_are_read_again(self):
        self.ask(op="map")
        index._open.clear()
        with mock.patch.object(index, "read", side_effect=AssertionError("read again")):
            self.ask(op="map")

    def test_nothing_is_written_in_the_project(self):
        before = sorted(str(p) for p in self.root.rglob("*"))
        self.ask(op="map")
        self.assertEqual(before, sorted(str(p) for p in self.root.rglob("*")))


class Live(Base):
    def test_a_test_file_shows_what_really_ran(self):
        said = self.ask(op="live", path="tests/test_store.py", test="test_go")
        self.assertIn("ended normally", said)
        self.assertNotIn("post", said)
        self.assertLess(said.index("go (app/web.py"), said.index("check (app/store.py"))

    def test_a_script_with_words_and_one_function(self):
        said = self.ask(op="live", path="main.py", args='"hi there"', name="post")
        self.assertIn("got hi there", said)
        self.assertIn("part under post:\npost (app/web.py:5)\n  Store.save", said)
        self.assertIn("did not run. These did: main", self.ask(op="live", path="main.py", args="1", name="go"))

    def test_a_program_that_never_ends_is_stopped(self):
        (self.root / "loop.py").write_text("import time\ndef a(): time.sleep(60)\na()\n")
        calls, ended, _said = live.run(self.root, self.root / "loop.py", seconds=2)
        self.assertIn("Stopped after 2 seconds", ended)
        self.assertEqual([c[4] for c in calls], ["a"])

    def test_it_follows_the_rules_for_commands(self):
        ask = permissions.Access(App(self.base, folders=[str(self.root)], permissions={"run": "ask"}))
        off = permissions.Access(App(self.base, folders=[str(self.root)], permissions={"run": "off"}))
        args = {"op": "live", "path": "main.py"}
        self.assertIsNone(agent_tools.gate(self.access, "code", args))
        self.assertIsNotNone(agent_tools.gate(ask, "code", args))
        self.assertIsNone(agent_tools.gate(ask, "code", {"op": "map"}))
        with self.assertRaises(ValueError):
            agent_tools.gate(off, "code", args)
        (self.root / "app/wipe.py").write_text("import shutil\nshutil.rmtree('x')\n")
        full = tool.live_args(self.access, {"op": "live", "path": "wipe.py"}, str(self.root / "app"))
        self.access.modes["delete"] = "ask"
        self.assertIn("Deleting", agent_tools.gate(self.access, "code", full)["summary"])
        with self.assertRaises(ValueError):
            self.ask(op="live", path=os.path.join(self.tmp.name, "outside.py"))


def call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "function": {"name": name, "arguments": json.dumps(args)}}]}


class Toolkit(Base):
    def test_it_switches_itself_on_only_for_code(self):
        auto = toolkit.Coding(self.base, {})
        self.assertEqual(auto.note([{"role": "user", "content": "hi"}, call("read_file", path="notes.txt")]), "")
        self.assertIn("op impact", auto.note([call("edit_file", path="a.py")]))
        self.assertIn("decision", auto.prefer([call("code", op="map")]))
        self.assertTrue(toolkit.Coding(self.base, {}, self.root).active([]))
        self.assertTrue(toolkit.Coding(self.base, {"coding_help": "on"}).active([]))
        off = toolkit.Coding(self.base, {"coding_help": "off"}, self.root)
        self.assertFalse(off.active([call("code", op="map")]))
        specs = agent_tools.specs(self.access.modes)
        self.assertIn("code", [s["function"]["name"] for s in auto.tools(specs)])
        self.assertNotIn("code", [s["function"]["name"] for s in off.tools(specs)])

    def test_your_own_copy_wins_and_a_broken_one_does_not_matter(self):
        mine = self.base / "config/toolkits/coding.json"
        mine.parent.mkdir(parents=True)
        mine.write_text(json.dumps({"instructions": ["mine"]}))
        self.assertEqual(toolkit.Coding(self.base, {"coding_help": "on"}).note([]), "mine")
        mine.write_text("{oops")
        self.assertIn("op map", toolkit.Coding(self.base, {"coding_help": "on"}).note([]))

    def test_the_map_comes_once(self):
        first = tool.first_map(self.base, self.access, {"path": "main.py"}, "", [])
        self.assertIn(codemap.START, first)
        self.assertEqual(tool.first_map(self.base, self.access, {"path": "main.py"}, "", [{"role": "tool", "content": first}]), "")

    def test_the_project_around_a_file_is_found(self):
        other = self.root / "nested"
        (other / "src").mkdir(parents=True)
        (other / "package.json").write_text("{}")
        (other / "src/a.js").write_text("function a() {}\n")
        self.assertEqual(tool.root_for(self.access, "", "nested/src/a.js"), other)
        self.assertEqual(tool.root_for(self.access, str(self.root), "main.py"), self.root)


class InTheApp(Base):
    def replies(self, steps, message="how does saving work?", **settings):
        """What the model was sent on each call, when it asks for *steps* one after the other."""
        from core import agent_loop, usage
        from core.app import App as RealApp
        from web import api_agent
        app, sent = RealApp(self.base), []
        app.settings.update(folders=[str(self.root)], long_task=True, **dict({"agent": {"plan.on": False}}, **settings))

        def turn(port, body, calls):
            sent.append(json.loads(json.dumps(body)))
            if len(sent) <= len(steps):
                name, args = steps[len(sent) - 1]
                calls[0] = {"id": str(len(sent)), "name": name, "arguments": json.dumps(args)}
            else:
                yield {"type": "content", "text": "answer"}

        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000):
            list(api_agent.run(app, 1, [{"role": "user", "content": message}], None, "c"))
        return sent

    def test_looking_at_code_brings_the_map_once_and_the_instructions_at_the_end(self):
        sent = self.replies([("read_file", {"path": "main.py"}), ("code", {"op": "trace", "name": "send"}),
                             ("read_file", {"path": "app/store.py"})])
        last = sent[-1]["messages"]
        self.assertEqual(json.dumps(last).count(codemap.START), 1)
        self.assertTrue(any("Store.save (app/store.py:3)" in str(m["content"]) for m in last if m["role"] == "tool"))
        self.assertNotIn("op impact", str(sent[0]["messages"]))             # not yet code
        self.assertIn("op impact", str(last[-1]["content"]))
        self.assertTrue(all("op impact" not in str(m["content"]) for m in last[:-1]))
        for a, b in zip(sent, sent[1:]):                                    # the start stays the same: cache kept
            self.assertEqual((a["messages"][0], a["tools"]), (b["messages"][0], b["tools"]))
        for a, b in zip(sent[1:], sent[2:]):
            self.assertEqual(a["messages"][:-1], b["messages"][:len(a["messages"]) - 1])

    def test_off_means_off(self):
        sent = self.replies([("read_file", {"path": "main.py"})], coding_help="off")
        self.assertNotIn(codemap.START, json.dumps(sent))
        self.assertNotIn("op impact", json.dumps(sent))

    def test_not_found_makes_no_fix_task_and_no_nudge(self):
        sent = self.replies([("code", {"op": "find", "name": "nope1"}), ("code", {"op": "find", "name": "nope2"}),
                             ("code", {"op": "show", "name": "nope3"})], "Do not save memories. How does saving work?")
        self.assertNotIn("has now failed", json.dumps(sent))
        self.assertNotIn("fix: code", json.dumps(sent))
        self.assertIn("The user said not to save memories", json.dumps(sent[-1]))

    def test_memories_that_fit_coding_come_first(self):
        from agent_memory import db
        from core import memo, recall
        bucket = memo.open_db(self.base)
        memo.add(self.base, "decision", "the store keeps rows")
        memo.add(self.base, "command", "the store keeps rows too")
        with db.conn() as c:
            c.execute("UPDATE memories SET confidence=0.5, updated_at='2026-01-01T00:00:00Z'")
        first = recall.search(bucket, "store rows", prefer=("decision",))[0]
        other = recall.search(bucket, "store rows", prefer=("command",))[0]
        self.assertEqual((first["kind"], other["kind"]), ("decision", "command"))

    def test_the_setting_is_saved_from_the_tools_page(self):
        from core.app import App as RealApp
        from web import api_agent
        app = RealApp(self.base)
        self.assertEqual(api_agent.options_get(app, {})["coding_help"], "auto")
        api_agent.options_post(app, {"body": {"coding_help": "off"}})
        self.assertEqual(api_agent.options_post(app, {"body": {"coding_help": "nonsense"}})["coding_help"], "off")


if __name__ == "__main__":
    unittest.main()
