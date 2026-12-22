"""The Pieces page: its API over real HTTP (check, save, versions, copy, dry run, run) and its logic (static/js/pieces_logic.js, with node)."""
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from core.app import App
from core.pieces import cards, chain, describe
from tests.helpers import FAKE_PREFIX
from tests import test_pieces
from web.server import make_server

SHOUT = test_pieces.SHOUT
STATIC = Path(__file__).resolve().parent.parent / "static" / "js"
WHAT = {"what": cards.WHAT}


def flow(*rows, name="price_watch", **more):
    return dict({"name": name, "about": "Looks up prices and writes them down.", "in": WHAT, "out": "file", "do": {"chain": list(rows)}}, **more)


GOOD = ({"use": "search_web", "what": "{what}"}, {"use": "write_file", "what": "PRICES.md"})


class Api(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.app = App(Path(self.tmp.name) / "base", launcher=lambda: (FAKE_PREFIX, None))
        self.srv = make_server(self.app)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def call(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/pieces{path}", data=None if body is None else json.dumps(body).encode(), headers={"X-Token": self.app.token})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            return {"status": e.code, **json.loads(e.read())}

    def check(self, *rows, **more):
        return self.call("/check", {"card": flow(*rows, **more)})

    def test_the_list(self):
        self.call("/save", {"card": SHOUT, "new": True})
        self.call("/save", {"card": flow({"use": "write_file", "what": "{what}"}, {"use": "shout_file"}), "new": True})
        page = self.call("")
        by = {c["name"]: c for c in page["pieces"]}
        self.assertEqual((by["find_in_files"]["label"], by["find_in_files"]["group"], by["find_in_files"]["own"]), ("Find in files", "find", False))
        self.assertEqual((by["fix_job"]["label"], by["fix_job"]["group"]), ("Fix", "job"))
        self.assertEqual((by["shout_file"]["group"], by["shout_file"]["used_by"], by["price_watch"]["group"]), ("tool", ["price_watch"], "flow"))
        self.assertEqual({c["group"] for c in page["pieces"]} - {g[0] for g in page["groups"]}, set())
        self.assertEqual(page["fits"]["table"]["facts"], 1)
        command = next(t for t in page["tools"] if t["name"] == "run_command")
        self.assertIn({"name": "seconds", "type": "integer"}, command["args"])
        self.assertEqual(command["need"], ["command"])

    def test_problems_stand_at_their_piece_and_the_fix_works(self):
        got = self.check({"use": "draft", "what": ""}, {"use": "check_file"}, {"use": "write_file", "what": "x.md", "from": {"from": 1}})
        self.assertEqual([p["at"] for p in got["problems"]], [1, 2])
        self.assertNotIn("piece 2", got["problems"][1]["text"])
        self.assertIn("It needs a file", got["problems"][1]["text"])
        self.assertIn('"Write file"', got["problems"][1]["text"])
        fixed = got["problems"][1]["fix"]["rows"]
        self.assertEqual([r["use"] for r in fixed], ["draft", "write_file", "check_file", "write_file"])
        self.assertEqual(fixed[3]["from"], {"from": 1})
        self.assertEqual(fixed[0]["what"], "")                       # only this piece was put right
        fixed = self.check(*fixed)["problems"]
        self.assertEqual([p["at"] for p in fixed], [1])
        self.assertEqual(self.check(*fixed[0]["fix"]["rows"])["problems"], [])

    def test_numbers_after_a_fix_still_point_at_the_same_piece(self):
        rows = [{"use": "find_in_files", "what": "abc"}, {"use": "check_facts", "what": "abc", "from": {"facts": 9}}, {"use": "check_file"}, {"use": "change_files", "what": "abc", "from": {"found": 1}},
                {"use": "write_file", "what": "abc", "from": {"from": 4}}]
        got = self.check(*rows)["problems"]
        self.assertEqual(got[0]["fix"]["say"], "Let the app choose where it comes from")
        fixed = got[1]["fix"]["rows"]
        self.assertEqual([r["use"] for r in fixed], ["find_in_files", "check_facts", "write_file", "check_file", "change_files", "write_file"])
        self.assertEqual((fixed[4]["from"], fixed[5]["from"]), ({"found": 1}, {"from": 5}))
        self.assertNotIn("fill", fixed[0])

    def test_gone_pieces_unknown_blanks_loops_and_the_careful_question(self):
        got = self.check({"use": "zip_it", "what": "abc"}, {"use": "draft", "what": "about {topic}"})["problems"]
        self.assertIn('no piece called "Zip it"', got[0]["text"])
        self.assertEqual([r["use"] for r in got[0]["fix"]["rows"]], ["draft"])
        self.assertIn("{topic}", got[1]["text"])
        self.call("/save", {"card": flow(*GOOD), "new": True})
        self.assertIn("itself", self.check({"use": "price_watch", "what": "abc"})["problems"][0]["text"])
        self.call("/save", {"card": dict(SHOUT, careful=True), "new": True})
        extra = self.check({"use": "write_file", "what": "abc"}, {"use": "shout_file"})["extras"]
        self.assertEqual([r["use"] for r in extra["rows"]], ["write_file", "ask_user", "shout_file"])

    def test_wired_says_where_each_input_comes_from(self):
        got = self.check(*GOOD, {"use": "check_file"})
        self.assertEqual([w["from"] for w in got["wired"]], [{}, {"from": 1}, {"file": 2}])

    def test_card_problems_go_to_their_field(self):
        got = self.call("/check", {"card": {"name": "X", "about": "", "in": {"a": {"type": "thing"}}, "out": "nothing", "do": {"tool": [{"tool": "", "args": {}}, {"tool": "run_command", "args": {"command": "x {b} {what}"}}]}}})
        self.assertEqual({p["field"] for p in got["card"]}, {"name", "about", "in", "out", "way"})
        self.assertEqual({p["way"] for p in got["card"] if p["field"] == "way"}, {1, 2})
        self.assertTrue(any("how it can see that it worked" in p["text"] for p in got["card"]))

    def test_save_versions_roll_back_remove(self):
        self.assertIn("version 1", self.call("/save", {"card": flow(*GOOD), "new": True})["said"])
        self.assertIn("already have", self.call("/save", {"card": flow(*GOOD), "new": True})["error"])
        self.call("/save", {"card": flow(*GOOD, {"use": "check_file"})})
        self.assertEqual([v["version"] for v in self.call("/card?name=price_watch")["versions"]], [1])
        self.assertEqual(len(self.call("/back", {"name": "price_watch", "version": 1})["card"]["do"]["chain"]), 2)
        self.assertEqual(self.call("/card?name=price_watch")["card"]["version"], 3)
        self.assertIn("taken out", self.call("/remove", {"name": "price_watch"})["said"])
        self.assertEqual(self.call("/card?name=price_watch")["status"], 400)

    def test_nothing_wrong_or_dangerous_is_saved(self):
        self.assertIn("Piece 1: It needs a file", self.call("/save", {"card": flow({"use": "check_file"}), "new": True})["error"])
        for name in ("learned", "../x", "find_in_files"):
            self.assertEqual(self.call("/save", {"card": flow(*GOOD, name=name), "new": True})["status"], 400, name)
        for path in ("/card?name=../settings", "/card?name=nothing_here"):
            self.assertEqual(self.call(path)["status"], 400)
        self.assertEqual(self.call("/check", {"card": {"do": 5}})["status"], 400)
        self.assertEqual(cards.own(self.app.base), {})

    def test_copy_and_taking_the_place_of_a_built_in_one(self):
        draft = self.call("/copy", {"name": "find_in_files"})["card"]
        self.assertEqual(draft["name"], "my_find_in_files")
        self.assertEqual(cards.own(self.app.base), {})                # a copy is only a draft
        self.assertEqual(self.call("/check", {"card": draft})["card"], [])
        self.call("/save", {"card": draft, "new": True})
        self.assertEqual(self.call("/copy", {"name": "find_in_files"})["card"]["name"], "my_find_in_files_2")
        self.assertIn("whole job is fixed", self.call("/copy", {"name": "fix_job"})["error"])
        self.assertTrue(self.call("/save", {"card": dict(draft, name="find_in_files"), "new": True, "replace": True})["card"]["replaces"])
        self.assertIn("came with the app counts again", self.call("/remove", {"name": "find_in_files"})["said"])

    def test_dry_run_shows_steps_ways_and_changes_nothing(self):
        self.call("/save", {"card": SHOUT, "new": True})
        got = self.call("/dry", {"card": flow({"use": "write_file", "what": "a list of {what}"}, {"use": "shout_file"}), "message": "cats"})
        self.assertEqual(got["message"], "Run price watch: cats")
        self.assertEqual([(s["who"], s["uses"]) for s in got["steps"]], [("model", []), ("app", [1])])
        self.assertIn("cats", got["steps"][0]["title"])
        self.assertEqual(got["steps"][1]["ways"][0]["args"], {"command": "shout (what step 1 gives)"})
        self.assertNotIn("price_watch", cards.own(self.app.base))
        self.assertIn("put right", self.call("/dry", {"card": flow({"use": "check_file"}), "message": "cats"})["error"])
        self.assertIn("Type an example", self.call("/dry", {"name": "shout_file", "message": " "})["error"])
        self.assertEqual([s["who"] for s in self.call("/dry", {"name": "shout_file", "message": "a.txt"})["steps"]], ["model", "app"])

    def test_run_gives_the_message_or_starts_a_task(self):
        self.call("/save", {"card": flow(*GOOD), "new": True})
        self.assertEqual(self.call("/run", {"name": "price_watch", "message": "bikes"}), {"message": "Run price watch: bikes"})
        self.assertEqual(self.call("/run", {"name": "find_in_files", "message": "bikes"})["status"], 400)
        given = flow({"use": "check_file", "fill": {"file": "{report}"}}, name="needs_more", **{"in": {"report": {"type": "file"}}})
        self.call("/save", {"card": given, "new": True})
        self.assertIn("cannot be started from the chat", self.call("/run", {"name": "needs_more", "message": "x"})["error"])
        with mock.patch("web.api_bench.start_task", return_value={"started": "x"}) as go:
            self.assertEqual(self.call("/run", {"name": "price_watch", "message": "bikes", "task": True})["started"], "x")
        self.assertEqual(go.call_args[0][1]["message"], "Run price watch: bikes")
        self.call("/save", {"card": flow(*GOOD, name="watch_it", words=["price watch"]), "new": True})
        self.assertEqual(self.call("/run", {"name": "watch_it", "message": "x"})["message"], "Run watch it: x")


class SameAsTheDriver(test_pieces.Driven):
    """The dry run is what the driver really plans for that message."""
    for _name in [n for n in dir(test_pieces.Driven) if n.startswith("test_")]:
        locals()[_name] = None                        # only the test below; the others run in their own files

    def test_dry_run_is_the_real_plan(self):
        card = cards.save(self.base, flow({"use": "find_in_files", "what": "{what}"}, {"use": "write_file", "what": "notes/TITLES.md about {what}"}))
        text = describe.trigger(card, f"where the shelf titles in {self.play} are and list them in a file")
        want = [s["title"] for s in describe.dry(card, text, cards.all_cards(self.base))]
        self.say(text, *self.start(), "All done.")
        self.assertEqual([s["title"] for s in self.plan()], want)


class Labels(unittest.TestCase):
    def test_every_type_group_and_kind_has_plain_words(self):
        facts = describe.facts()
        self.assertEqual(set(describe.SHORT), set(facts["types"]))
        self.assertEqual(facts["max"], chain.MAX)
        for card in cards.all_cards().values():
            self.assertIn(describe.group(card), [g[0] for g in facts["groups"]], card["name"])


@unittest.skipUnless(shutil.which("node"), "needs node")
class Logic(unittest.TestCase):
    """static/js/pieces_logic.js has no DOM: it runs in node as it is."""
    def js(self, code):
        base = tempfile.mkdtemp()
        shutil.copy(STATIC / "pieces_logic.js", Path(base) / "logic.mjs")
        every = cards.all_cards()
        for own in (SHOUT, flow(*GOOD), dict(cards.BUILT_IN["find_in_files"], name="my_find")):
            every[own["name"]] = dict(own, by="user")
        head = f"import * as L from './logic.mjs';\nconst cards = {json.dumps(every)}, facts = {json.dumps(describe.facts())};\nconst R = (use, from = {{}}, what = 'abc') => ({{ use, what, fill: {{}}, from }});\n"
        (Path(base) / "t.mjs").write_text(head + "const out = (() => {" + code + "})();\nconsole.log(JSON.stringify(out));", encoding="utf-8")
        done = subprocess.run(["node", str(Path(base) / "t.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_from_follows_its_piece_when_the_order_changes(self):
        rows = "const rows = [R('find_in_files'), R('search_web'), R('change_files', { found: 1 }), R('write_file', { from: 3 })];"
        got = self.js(rows + "const s = (x) => [x.rows.map((r) => [r.use, r.from]), x.lost]; return [s(L.insert(rows, 1, R('ask_user'))), s(L.move(rows, 0, 2)), s(L.move(rows, 2, 0)), s(L.remove(rows, 0)), s(L.move(rows, 1, 2)), rows[2].from];")
        insert, down, up, gone, same, before = got
        self.assertEqual([r[1] for r in insert[0]], [{}, {}, {}, {"found": 1}, {"from": 4}])
        self.assertEqual([r[0] for r in down[0]], ["search_web", "find_in_files", "change_files", "write_file"])
        self.assertEqual(down[0][2][1], {"found": 2})
        self.assertEqual((up[0][0], up[0][3][1], up[1]), (["change_files", {}], {"from": 1}, [{"at": 1, "slot": "found"}]))
        self.assertEqual((gone[0][1][1], gone[0][2][1], len(gone[1])), ({}, {"from": 2}, 1))
        self.assertEqual([r[0] for r in same[0]], ["find_in_files", "search_web", "change_files", "write_file"])
        self.assertEqual(before, {"found": 1})                       # the old rows are not touched

    def test_what_fits_agrees_with_the_app(self):
        """fitAt says the same as chain.check for every piece after every other one."""
        got = self.js("return Object.values(cards).flatMap((c) => [[c.name, '', L.fitAt(c, [], 0, cards, facts).ok], ...Object.keys(cards).map((p) => [c.name, p, L.fitAt(c, [R(p)], 1, cards, facts).ok])]);")
        every = cards.all_cards()
        for own in (SHOUT, flow(*GOOD), dict(cards.BUILT_IN["find_in_files"], name="my_find")):
            every[own["name"]] = dict(own, by="user")
        for name, before, ok in got:
            rows = ([{"use": before, "what": "abc"}] if before else []) + [{"use": name, "what": "abc"}]
            bad = [b for b in chain.check(rows, every)[1] if b.startswith(f"piece {len(rows)} ")]
            self.assertEqual(ok, not bad, (name, before, bad))

    def test_loops_length_and_given_inputs(self):
        got = self.js("""cards.outer = { ...cards.price_watch, name: 'outer', do: { chain: [{ use: 'price_watch' }] } };
          const given = { report: { type: 'file' } }, row = L.rowFor(cards.check_file, [], 0, cards, facts, given);
          return [L.fitAt(cards.price_watch, [], 0, cards, facts, {}, 'price_watch').never, L.fitAt(cards.outer, [], 0, cards, facts, {}, 'price_watch').never,
            L.fitAt(cards.run_tests, Array(25).fill(R('run_tests')), 3, cards, facts).never, L.fitAt(cards.check_file, [], 0, cards, facts, given).ok, row.fill, L.fitAt(cards.check_file, [], 0, cards, facts).why];""")
        self.assertEqual(got[:5], [True, True, True, True, {"file": "{report}"}])
        self.assertIn("Needs a file", got[5])

    def test_swap_offers_only_the_same_shape_and_keeps_words_and_wires(self):
        got = self.js("""const rows = [R('write_file'), { use: 'write_tests', what: 'tests', fill: {}, from: {} }];
          return [L.swaps('find_in_files', cards).map((c) => c.name), L.swaps('check_file', cards).map((c) => c.name), L.swaps('search_web', cards).map((c) => c.name), L.swap([R('search_web'), { ...R('explain', { found: 1 }), what: 'why' }], 1, 'draft', cards)[1]];""")
        self.assertIn("my_find", got[0])
        self.assertNotIn("search_web", got[0])
        self.assertEqual(got[1], [])
        self.assertNotIn("check_facts", got[2])                       # needs facts: search_web needed nothing
        self.assertEqual(got[3], {"use": "draft", "what": "why", "fill": {}, "from": {"facts": 1}})

    def test_the_card_that_is_saved(self):
        got = self.js("""return [L.flowCard({ name: 'x_y', about: ' a ', words: 'one, two words', given: { file: { type: 'file' } }, rows: [{ ...R('write_file', {}, ' {what} '), fill: { from: ' ' } }] }, cards),
          L.flowCard({ name: 'x', about: '', words: '', given: {}, rows: [R('run_tests', {}, '')] }, cards), L.slug('  Prüf das! 2x '), L.slug('2 cats'), L.shortWords('go, price check')];""")
        self.assertEqual(got[0], {"name": "x_y", "about": "a", "in": {"what": {"type": "text", "about": "what exactly, in words"}, "file": {"type": "file"}}, "out": "file",
                                  "do": {"chain": [{"use": "write_file", "what": "{what}"}]}, "words": ["one", "two words"]})
        self.assertEqual((got[1]["in"], got[1]["do"]), ({}, {"chain": [{"use": "run_tests"}]}))
        self.assertEqual(got[2:], ["pruf_das_2x", "cats", ["go"]])

    def test_problems_by_row_and_where_an_input_comes_from(self):
        got = self.js("""const s = { type: 'file' };
          return [L.byRow([{ at: 2, text: 'a' }, { at: null, text: 'b' }, { at: 9, text: 'c' }], 2), L.sourceOf(R('x'), { from: { f: 1 } }, 'f', s), L.sourceOf(R('x', { f: 1 }), { from: { f: 1 } }, 'f', s), L.sourceOf(R('x', { f: 1 }), { from: {} }, 'f', s),
            L.sourceOf({ ...R('x'), fill: { f: '{in}' } }, {}, 'f', s), L.sourceOf({ ...R('x'), fill: { f: '' } }, {}, 'f', s), L.sourceOf(R('x'), { from: {}, blanks: ['f'] }, 'f', s), L.sources([R('write_file'), R('run_tests'), R('change_files')], 3, s, cards, facts).map((x) => x.n)];""")
        self.assertEqual({k: [p["text"] for p in v] for k, v in got[0].items()}, {"all": ["b", "c"], "1": ["a"]})
        self.assertEqual([(g["how"], g["auto"]) for g in got[1:7]], [("from", True), ("from", False), ("wrong", False), ("start", False), ("words", False), ("blank", True)])
        self.assertEqual(got[7], [3, 1])

    def test_patterns_and_arguments_there_and_back(self):
        got = self.js(r"""const p = L.toPattern('1 file(s)\n C:\\x|y \n'), way = { tool: 'tool', args: { op: 'use', name: 'conv', inputs: { a: '{file}', b: '1' } }, ok: { has: 'x' }, fixes: [{ when: 'slow', set: { inputs: { a: '{file}', b: '9' } } }] };
          return [p, L.toPlain(p), L.toPlain('timed out|\\d+'), L.toPlain(''), L.toArg('integer', '900'), L.toArg('integer', '{n}'), L.toArg('object', 'A=1\nB=x=y'), L.fromArg({ A: '1' }), L.openWay(way), JSON.stringify(L.closeWay(L.openWay(way))) === JSON.stringify(way), L.renameBlank({ t: ['{a} {b}'] }, 'a', 'z')];""")
        self.assertEqual(got[1], "1 file(s)\nC:\\x|y")
        import re
        self.assertTrue(re.search(got[0], "it says 1 file(s) copied"))       # the app reads it with Python's re
        self.assertTrue(re.search(got[0], r"C:\x|y"))
        self.assertEqual(got[2:8], [None, "", 900, "{n}", {"A": "1", "B": "x=y"}, "A=1"])
        self.assertEqual((got[8]["name"], got[8]["own"], got[8]["fixes"][0]["pairs"]), ("conv", True, [["b", "9"]]))
        self.assertEqual(got[9:], [True, {"t": ["{z} {b}"]}])


if __name__ == "__main__":
    unittest.main()
