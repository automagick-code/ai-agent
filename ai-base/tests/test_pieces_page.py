"""The Pieces page: its API over real HTTP (check, save, versions, copy, dry run, run) and its logic (static/js/pieces_logic.js, with node)."""
import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from core.app import App
from core.pieces import cards, chain, describe, look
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
        self.assertEqual((by["find_in_files"]["label"], by["find_in_files"]["group"], by["find_in_files"]["own"]), ("Find in my files", "find", False))
        self.assertEqual((by["fix_job"]["label"], by["fix_job"]["group"]), ("Fix it", "job"))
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
        self.assertIn('"Write a document"', got["problems"][1]["fix"]["say"])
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
        self.assertEqual(got[0]["fix"]["say"], "Let the app put it right")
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
        self.assertIsNone(extra)                                    # a careful tool piece asks by itself

    def test_problems_inside_boxes_and_their_fixes(self):
        got = self.check({"use": "search_web", "what": "abc"}, {"loop": [{"use": "draft", "what": ""}, {"use": "check_file"}], "detour": [{"use": "change_files", "what": "{item}"}, {"use": "zip_it", "what": "abc"}]},
                         {"each": [{"use": "write_file", "what": ""}]}, {"loop": [{"use": "change_files", "what": "abc"}], "until": "yes"}, {"loop": []}, {"use": "write_file", "what": "abc", "from": {"from": 1}})
        by = {}
        for p in got["problems"]:
            by.setdefault(p["path"], []).append(p)
        self.assertEqual(set(by), {"1.loop.0", "1.loop.1", "1.detour.0", "1.detour.1", "2", "2.each.0", "3", "4"})
        self.assertIn("only works inside", by["1.detour.0"][0]["text"])
        self.assertIn("Nothing in here yet", by["4"][0]["text"])
        file = by["1.loop.1"][0]["fix"]["rows"]
        self.assertEqual([r["use"] for r in file[1]["loop"]], ["draft", "write_file", "check_file"])
        self.assertEqual(by["2.each.0"][0]["fix"]["rows"][2]["each"][0]["what"], "{item}")
        parts = by["2"][0]["fix"]["rows"]
        self.assertEqual((parts[2]["use"], parts[6]["from"]), ("list_parts", {"from": 1}))
        self.assertEqual(by["3"][0]["fix"]["rows"][3]["loop"][-1]["use"], "ask_user")
        self.assertEqual([r["use"] for r in by["1.detour.1"][0]["fix"]["rows"][1]["detour"]], ["change_files"])

    def test_what_stands_before_a_box_counts_inside_it(self):
        got = self.check({"use": "search_web", "what": "abc"}, {"loop": [{"use": "check_facts", "what": "abc"}, {"use": "change_files", "what": "abc"}, {"use": "run_tests"}]})
        self.assertEqual(got["problems"], [])
        self.assertEqual(got["wired"][1]["loop"][0]["from"], {"facts": -1})
        self.assertIn("Only the end", self.check({"loop": [{"use": "run_tests"}]})["problems"][0]["text"])

    def test_used_by_and_taking_out_look_into_boxes(self):
        self.call("/save", {"card": dict(SHOUT, name="loud"), "new": True})
        self.call("/save", {"card": flow({"use": "list_parts", "what": "{what}"}, {"each": [{"use": "loud"}]}, out="output"), "new": True})
        self.assertEqual({c["name"]: c for c in self.call("")["pieces"]}["loud"]["used_by"], ["price_watch"])
        self.assertIn("used by: Price watch", self.call("/remove", {"name": "loud"})["error"])
        self.assertIn("Piece 1.1: ", self.call("/save", {"card": flow({"loop": [{"use": "check_file"}]}), "new": True})["error"])

    def test_dry_run_shows_a_box_with_its_steps_inside(self):
        rows = [{"use": "search_web", "what": "{what}"}, {"loop": [{"use": "check_facts", "what": "abc"}, {"use": "change_files", "what": "abc"}, {"use": "run_tests"}], "max": 2, "detour": [{"use": "bug_hunt", "what": "{what}"}]}]
        steps = self.call("/dry", {"card": flow(*rows), "message": "cats"})["steps"]
        self.assertEqual([s["n"] for s in steps], [1, 2])
        self.assertIn("at most 2 times", steps[1]["title"])
        inside, down = steps[1]["boxes"]
        self.assertEqual([(s["n"], s["uses"]) for s in inside["steps"]], [("2.1", [1]), ("2.2", ["2.1"]), ("2.3", [])])
        self.assertIn("one level down", down["title"])
        self.assertEqual([s["n"] for s in down["steps"]], ["2.4", "2.5"])
        self.assertIn("cats", down["steps"][0]["title"])

    def test_wired_says_where_each_input_comes_from(self):
        got = self.check(*GOOD, {"use": "check_file"})
        self.assertEqual([w["from"] for w in got["wired"]], [{}, {"from": 1}, {"file": 2}])

    def test_card_problems_go_to_their_field(self):
        got = self.call("/check", {"card": {"name": "X", "about": "", "in": {"a": {"type": "thing"}}, "out": "nothing", "do": {"tool": [{"tool": "", "args": {}}, {"tool": "run_command", "args": {"command": "x {b}"}}]}}})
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
        self.assertEqual([s["plain"] for s in self.call("/dry", {"card": flow({"use": "check_facts", "what": "the prices of {what}", "fill": {"facts": "x"}}, {"use": "run_tests"}), "message": "cats"})["steps"]], ["Check the facts: the prices of cats", "Run the tests"])
        self.assertEqual(len(self.call("/dry", {"card": flow({"use": "write_file", "what": "NEWS.md"}, **{"in": {}}), "message": ""})["steps"]), 1)      # no subject needed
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


class Lay(Api):
    """"What should it do?": the model (a stand-in here) lays the pieces in the background."""
    for _name in [n for n in dir(Api) if n.startswith("test_")]:
        locals()[_name] = None

    def lay(self, body, *answers, ready=True):
        asked, answers = [], list(answers)

        def ask(question, shape, system=""):
            asked.append(question)
            got = answers.pop(0) if len(answers) > 1 else answers[0]
            if isinstance(got, Exception):
                raise got
            return got
        state = {"state": "ready", "port": 5} if ready else {"state": "idle"}
        with mock.patch("core.closing.deep_asker", return_value=ask), mock.patch.object(self.app.server, "status", return_value=state):
            got = self.call("/lay", body)
            for _ in range(200):
                if not got.get("running"):
                    break
                time.sleep(0.02)
                got = self.call("/lay")
        return got, asked

    ROWS = [{"use": "search_web", "what": "prices of {what}"}, {"use": "write_file", "what": "PRICES.md about {what}"}]

    def test_the_wish_becomes_a_workflow_that_is_not_saved(self):
        got, asked = self.lay({"wish": "look up prices and write them down"}, {"name": "Price Watch", "about": "Looks up prices and writes them down.", "words": [], "pieces": self.ROWS})
        self.assertIn("look up prices and write them down", asked[0])
        self.assertEqual((got["error"], got["card"]["name"], [r["use"] for r in got["card"]["do"]["chain"]]), ("", "price_watch", ["search_web", "write_file"]))
        self.assertEqual(self.call("/check", {"card": got["card"]})["problems"], [])
        self.assertEqual(cards.own(self.app.base), {})

    def test_a_change_goes_to_the_model_with_the_old_workflow(self):
        rows = [self.ROWS[0], {"use": "ask_user", "what": "Is this right?"}, self.ROWS[1]]
        got, asked = self.lay({"card": flow(*GOOD, name=""), "reply": "ask me before it writes"}, {"name": "other", "about": "Looks up prices, asks, writes.", "pieces": rows})
        self.assertIn("ask me before it writes", asked[0])
        self.assertIn("PRICES.md", asked[0])
        self.assertEqual((got["change"], got["card"].get("name"), len(got["card"]["do"]["chain"])), (True, "", 3))

    def test_plain_words_when_it_cannot(self):
        self.assertIn("No model is loaded", self.lay({"wish": "look up prices"}, {}, ready=False)[0]["error"])
        self.assertIn("Say in a few words", self.lay({"wish": " "}, {})[0]["error"])
        self.assertIn("other words", self.lay({"wish": "look up prices"}, {"pieces": []})[0]["error"])
        self.assertIn("did not answer", self.lay({"wish": "look up prices"}, OSError("refused"))[0]["error"])

    def test_a_stopped_one_never_comes_back(self):
        go = threading.Event()

        def ask(*_a):
            go.wait(5)
            return {"name": "late", "about": "Comes too late to count.", "pieces": self.ROWS}
        with mock.patch("core.closing.deep_asker", return_value=ask), mock.patch.object(self.app.server, "status", return_value={"state": "ready", "port": 5}):
            self.assertTrue(self.call("/lay", {"wish": "look up prices"})["running"])
            self.assertIn("still laying", self.call("/lay", {"wish": "look up prices"})["error"])
            self.assertFalse(self.call("/lay", {"stop": True})["running"])
            go.set()
            time.sleep(0.2)
            self.assertIsNone(self.call("/lay")["card"])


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
        head += "const names = (rows) => rows.map((r) => (r.loop ? ['loop', names(r.loop), names(r.detour || [])] : r.each ? ['each', names(r.each)] : r.use));\n"
        (Path(base) / "t.mjs").write_text(head + "const out = (() => {" + code + "})();\nconsole.log(JSON.stringify(out));", encoding="utf-8")
        done = subprocess.run(["node", str(Path(base) / "t.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_from_follows_its_piece_when_the_order_changes(self):
        rows = "const rows = [R('find_in_files'), R('search_web'), R('change_files', { found: 1 }), R('write_file', { from: 3 })];"
        got = self.js(rows + "const s = (x) => [x.rows.map((r) => [r.use, r.from]), x.lost, x.at]; return [s(L.insert(rows, [], 1, R('ask_user'))), s(L.move(rows, [0], [], 2)), s(L.move(rows, [2], [], 0)), s(L.remove(rows, [0])), s(L.move(rows, [1], [], 2)), rows[2].from];")
        insert, down, up, gone, same, before = got
        self.assertEqual([r[1] for r in insert[0]], [{}, {}, {}, {"found": 1}, {"from": 4}])
        self.assertEqual([r[0] for r in down[0]], ["search_web", "find_in_files", "change_files", "write_file"])
        self.assertEqual((down[0][2][1], down[2]), ({"found": 2}, [1]))
        self.assertEqual((up[0][0], up[0][3][1], up[1]), (["change_files", {}], {"from": 1}, [{"path": [0], "slot": "found"}]))
        self.assertEqual((gone[0][1][1], gone[0][2][1], len(gone[1])), ({}, {"from": 2}, 1))
        self.assertEqual([r[0] for r in same[0]], ["find_in_files", "search_web", "change_files", "write_file"])
        self.assertEqual(before, {"found": 1})                       # the old rows are not touched

    def test_in_and_out_of_boxes(self):
        got = self.js("""const rows = [R('search_web'), { loop: [R('check_facts', { facts: -1 }), R('run_tests')], until: 'passed', max: 3, detour: [R('explain', { found: -1 })] }, R('write_file', { from: 1 })];
          const s = (x) => [names(x.rows), x.at, x.lost.length];
          const into = L.move(rows, [0], [1, 'loop'], 0, true), more = L.insert(rows, [], 0, R('ask_user'), true);
          return [s(into), into.rows[0].loop[1].from, s(L.move(rows, [1, 'loop', 0], [], 3, true)), L.move(rows, [1, 'loop', 0], [], 3, true).rows.at(-1).from, more.rows[2].loop[0].from, more.rows[2].detour[0].from, more.rows[3].from,
            s(L.move(rows, [1], [1, 'loop'], 1, true)), s(L.unwrap(rows, [1], true)), L.unwrap(rows, [1], true).rows[1].from, L.move(rows, [2], [], 0, false).rows[2].loop[0].from];""")
        self.assertEqual(got[0], [[["loop", ["search_web", "check_facts", "run_tests"], ["explain"]], "write_file"], [0, "loop", 0], 2])   # detour and write_file lost theirs
        self.assertEqual(got[1], {"facts": 1})
        self.assertEqual(got[2], [["search_web", ["loop", ["run_tests"], ["explain"]], "write_file", "check_facts"], [3], 0])
        self.assertEqual(got[3:7], [{"facts": 1}, {"facts": -2}, {"found": -2}, {"from": 2}])
        self.assertEqual(got[7], [["search_web", ["loop", ["check_facts", "run_tests"], ["explain"]], "write_file"], [1], 0])               # never into itself
        self.assertEqual(got[8][0], ["search_web", "check_facts", "run_tests", "explain", "write_file"])
        self.assertEqual(got[9:], [{"facts": 1}, {}])                # far false: the app of now cannot name a piece outside the box

    def test_one_step_up_or_down_walks_through_every_place(self):
        got = self.js("""let rows = [R('ask_user'), { loop: [R('run_tests')], until: 'passed', max: 3, detour: [R('explain')] }, { each: [], max: 3 }], at = [0]; const seen = [];
          for (const by of [1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1, -1]) { const to = L.nextPlace(rows, at, by); if (!to) { seen.push('end'); continue; } const x = L.move(rows, at, to.list, to.at); rows = x.rows; at = x.at; seen.push(L.numberOf(rows, at)); }
          return [seen, names(rows)];""")
        self.assertEqual(got[0], ["1.1", "1.2", "1.2", "1.3", "2", "2.1", "3", "end", "2.1", "2", "1.3", "1.2", "1.2", "1.1", "1"])
        self.assertEqual(got[1], ["ask_user", ["loop", ["run_tests"], ["explain"]], ["each", []]])

    def test_what_fits_agrees_with_the_app(self):
        """fitAt says the same as chain.check for every piece after every other one, and in a box behind it."""
        got = self.js("""const all = Object.keys(cards), at = (rows, list, i) => all.map((n) => L.fitAt(cards[n], rows, list, i, cards, facts).ok);
          return [all, at([], [], 0), all.map((p) => at([R(p)], [], 1)), all.map((p) => at([R(p), { loop: [], until: 'passed', max: 3 }], [1, 'loop'], 0)), all.map((p) => L.fitBox('box:each', [R(p)], [], 1, cards, facts).ok)];""")
        every = cards.all_cards()
        for own in (SHOUT, flow(*GOOD), dict(cards.BUILT_IN["find_in_files"], name="my_find")):
            every[own["name"]] = dict(own, by="user")
        names, first, after, boxed, each = got

        def wrong(rows, path):
            return [b for b in chain.check(rows, every)[1] if look.place(b)[0] == path]
        row = lambda n: {"use": n, "what": "abc"}   # noqa: E731
        for i, name in enumerate(names):
            self.assertEqual(first[i], not wrong([row(name)], "0"), name)
            for j, before in enumerate(names):
                self.assertEqual(after[j][i], not wrong([row(before), row(name)], "1"), (before, name))
                self.assertEqual(boxed[j][i], not wrong([row(before), {"loop": [row(name)]}], "1.loop.0"), (before, name))
            self.assertEqual(each[i], not wrong([row(name), {"each": [row("ask_user")]}], "1"), name)

    def test_loops_length_and_given_inputs(self):
        got = self.js("""cards.outer = { ...cards.price_watch, name: 'outer', do: { chain: [{ each: [{ use: 'price_watch' }], max: 3 }] } };
          const given = { report: { type: 'file' } }, row = L.rowFor(cards.check_file, [], [], 0, cards, facts, given);
          return [L.fitAt(cards.price_watch, [], [], 0, cards, facts, {}, 'price_watch').never, L.fitAt(cards.outer, [], [], 0, cards, facts, {}, 'price_watch').never,
            L.fitAt(cards.run_tests, Array(25).fill(R('run_tests')), [], 3, cards, facts).never, L.fitAt(cards.check_file, [], [], 0, cards, facts, given).ok, row.fill, L.fitAt(cards.check_file, [], [], 0, cards, facts).why];""")
        self.assertEqual(got[:5], [True, True, True, True, {"file": "{report}"}])
        self.assertIn("Needs a file", got[5])

    def test_swap_offers_only_the_same_shape_and_keeps_words_and_wires(self):
        got = self.js("""const rows = [R('write_file'), { use: 'write_tests', what: 'tests', fill: {}, from: {} }];
          return [L.swaps('find_in_files', cards).map((c) => c.name), L.swaps('check_file', cards).map((c) => c.name), L.swaps('search_web', cards).map((c) => c.name), L.swap([R('search_web'), { ...R('explain', { found: 1 }), what: 'why' }], [1], 'draft', cards)[1]];""")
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

    def test_a_box_goes_through_the_page_and_back_unchanged(self):
        rows = cards.BUILT_IN["build_and_test"]["do"]["chain"] + cards.BUILT_IN["build_in_parts"]["do"]["chain"]
        self.assertEqual(self.js(f"return L.clean({json.dumps(rows)}.map(L.toRow));"), rows)
        got = self.js("return [L.flowCard({ name: 'x', given: {}, rows: [{ each: [R('write_file', {}, '{item} {what}')], max: 2 }] }, cards), L.clean([{ loop: [R('run_tests')], until: 'yes', max: 1, detour: [] }])];")
        self.assertEqual((got[0]["out"], list(got[0]["in"])), ("file", ["what"]))
        self.assertNotIn("detour", got[1][0])

    def test_every_page_file_can_be_read_and_finds_what_it_imports(self):
        import re
        texts = {p.name: p.read_text(encoding="utf-8") for p in STATIC.glob("*.js")}
        for name in [n for n in texts if n.startswith("pieces")]:
            done = subprocess.run(["node", "--input-type=module", "--check"], input=texts[name], capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(done.returncode, 0, f"{name}: {done.stderr}")
            for wanted, source in re.findall(r"^import \{([^}]+)\} from \"\./([\w.]+)\"", texts[name], re.M):
                for one in wanted.split(","):
                    one = one.strip().split(" as ")[0]
                    self.assertRegex(texts[source], rf"export (?:async )?(?:function|const|let) {re.escape(one)}(?![\w$])", f"{name} wants {one} from {source}")

    def test_names_subject_and_the_big_pieces(self):
        big = (STATIC / "pieces_big.js").read_text(encoding="utf-8").replace("export const", "const")
        got = self.js(big + """\nreturn [L.NAMES, BIG.map((b) => b.name), BIG.filter((b) => cards[b.name]).map((b) => [b.name, firstWords(cards[b.name], false), firstWords(cards[b.name], true)]),
          L.parts('a {what} b{item}'), L.usesSubject([{ each: [R('x', {}, '{what}')] }]), L.usesSubject([R('x')]), L.aboutOf([R('research_and_decide'), { each: [] }, R('tell_user')]), L.startWords('price_watch', 'x')];""")
        self.assertEqual(got[0], describe.NAMES)
        every = cards.all_cards()
        self.assertEqual([n for n in got[1] if n not in every and n != "box:each"], [])
        self.assertFalse(set(got[1]) & set(describe.INNER))
        self.assertEqual(set(describe.INNER) - set(every), set())
        for name, words, inside in got[2]:                            # a new piece is right at once
            self.assertEqual(look.look([{"use": name, "what": words}], every, WHAT)["problems"], [], name)
            self.assertNotIn("{what}", inside)
        self.assertEqual(got[3:], [["a ", {"blank": "what"}, " b", {"blank": "item"}], True, False, "Does this: research it, then do each part, then tell me.", describe.trigger({"name": "price_watch"}, "x")])

    def test_the_examples_fit_as_they_are(self):
        text = (STATIC / "pieces_templates.js").read_text(encoding="utf-8").replace("export const", "const")
        got = self.js(text + "\nreturn TEMPLATES.map((t) => [t, L.flowCard({ ...t, given: {}, rows: t.rows.map(L.toRow) }, cards)]);")
        self.assertEqual(len(got), 4)
        for template, card in got:
            self.assertEqual(look.look(card["do"]["chain"], cards.all_cards(), card["in"])["problems"], [], template["title"])
            self.assertEqual(cards.problems(card, cards.all_cards()), [], template["title"])
            describe.dry(card, "a shop page", cards.all_cards())

    def test_problems_by_row_and_where_an_input_comes_from(self):
        got = self.js("""const s = { type: 'file' };
          return [L.byRow([{ path: '1.each.0', text: 'a' }, { path: '', text: 'b' }, { path: '9', text: 'c' }], [R('x'), { each: [R('x')] }]), L.sourceOf(R('x'), { from: { f: 1 } }, 'f', s), L.sourceOf(R('x', { f: 1 }), { from: { f: 1 } }, 'f', s), L.sourceOf(R('x', { f: 1 }), { from: {} }, 'f', s),
            L.sourceOf({ ...R('x'), fill: { f: '{in}' } }, {}, 'f', s), L.sourceOf({ ...R('x'), fill: { f: '' } }, {}, 'f', s), L.sourceOf(R('x'), { from: {}, blanks: ['f'] }, 'f', s), L.sources([R('write_file'), R('run_tests'), R('change_files'), R('x')], [3], s, cards, facts).map((x) => x.n), L.sourceOf(R('x', { f: 0 }), {}, 'f', { optional: true }), L.sourceOf({ ...R('x'), fill: { f: '{item}' } }, {}, 'f', s).how];""")
        self.assertEqual({k: [p["text"] for p in v] for k, v in got[0].items()}, {"all": ["b", "c"], "1.each.0": ["a"]})
        self.assertEqual([(g["how"], g["auto"]) for g in got[1:7]], [("from", True), ("from", False), ("wrong", False), ("start", False), ("words", False), ("blank", True)])
        self.assertEqual(got[7:], [[3, 1], {"how": "none", "n": 0, "auto": False}, "words"])

    def test_patterns_and_arguments_there_and_back(self):
        got = self.js(r"""const p = L.toPattern('1 file(s)\n C:\\x|y \n'), way = { tool: 'tool', args: { op: 'use', name: 'conv', inputs: { a: '{file}', b: '1' } }, ok: { has: 'x' }, types: { b: 'integer' }, fixes: [{ when: 'slow', set: { inputs: { a: '{file}', b: '9' } } }] };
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
