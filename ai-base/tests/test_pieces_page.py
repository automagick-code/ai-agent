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
from core.pieces import cards, chain, describe, insides, piece_words, plan, twelve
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

    ROWS = [{"use": "research_web", "what": "prices of {what}"}, {"use": "write_or_convert", "what": "PRICES.md about {what}"}]

    def test_the_wish_becomes_a_workflow_that_is_not_saved(self):
        got, asked = self.lay({"wish": "look up prices and write them down"}, {"name": "Price Watch", "about": "Looks up prices and writes them down.", "words": [], "pieces": self.ROWS})
        self.assertIn("look up prices and write them down", asked[0])
        self.assertIn("research_web", asked[0])
        self.assertNotIn("feature_job", asked[0])                     # the model gets the short list
        self.assertEqual((got["error"], got["made"]["name"], got["made"]["plan"]), ("", "price_watch", self.ROWS))
        self.assertEqual(self.call("/plan", {"plan": got["made"]["plan"]})["problems"], [])
        self.assertEqual(cards.own(self.app.base), {})

    def test_a_change_goes_to_the_model_and_a_box_stays_whole(self):
        box = {"loop": [{"use": "write_or_convert", "what": "a plan"}], "until": "yes", "max": 2, "ask": "Good?"}
        got, asked = self.lay({"plan": [self.ROWS[0], box], "reply": "write it in a file at the end"},
                              {"name": "other", "about": "Looks up prices and writes them.", "pieces": [self.ROWS[0], {"use": "keep_step_2", "what": "as it is"}, self.ROWS[1]]})
        self.assertIn("write it in a file at the end", asked[0])
        self.assertIn("Repeat until you say yes: Write or convert a file: a plan", asked[0])
        self.assertEqual((got["change"], got["made"]["plan"]), (True, [self.ROWS[0], box, self.ROWS[1]]))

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
            self.assertIn("still working", self.call("/lay", {"wish": "look up prices"})["error"])
            self.assertFalse(self.call("/lay", {"stop": True})["running"])
            go.set()
            time.sleep(0.2)
            self.assertIsNone(self.call("/lay")["made"])


class Plan(Api):
    """The page's own rows (core/pieces/plan.py): there and back, what a step uses, what is not right yet."""
    for _name in [n for n in dir(Api) if n.startswith("test_")]:
        locals()[_name] = None

    LONG = [{"use": "research_web", "what": "{what}"}, {"loop": [{"use": "write_or_convert", "what": "a plan for {what}"}, {"use": "build_code", "what": "{what}"}], "until": "yes", "max": 2, "ask": "Good?"},
            {"loop": [{"use": "fix_broken", "what": "{what}"}], "until": "passed", "max": 4}, {"use": "do_for_each", "what": "write about each part of {what}"}, {"use": "ask_me", "what": "Done?"}]

    def test_a_saved_workflow_opens_the_way_it_was_made(self):
        got = self.call("/save", {"plan": self.LONG, "name": "long_one", "about": "", "words": ["the long one"], "new": True})
        self.assertIn("version 1", got["said"])
        self.assertEqual(self.call("/card?name=long_one")["plan"], self.LONG)
        saved = cards.own(self.app.base)["long_one"]
        self.assertEqual(saved["do"]["chain"][0]["use"], "search_web")                         # real pieces underneath
        self.assertEqual([r["use"] for r in saved["do"]["chain"][1]["loop"]][-1], "ask_user")
        self.assertEqual(saved["do"]["chain"][2]["loop"][-1]["use"], "run_tests")
        self.assertIn("research the web, then repeat", saved["about"])
        self.assertEqual(self.call("/run", {"name": "long_one", "message": "x"})["message"], "Run long one: x")
        self.assertEqual(self.call("/save", {"plan": [], "name": "nothing_in_it", "new": True})["status"], 400)

    def test_what_each_step_uses_and_does(self):
        steps = self.call("/plan", {"plan": self.LONG})["steps"]
        self.assertEqual(steps["1.loop.0"]["uses"], "Uses the facts from step 1.")
        self.assertEqual(steps["1.loop.1"]["uses"], "Uses the file from step 2.1.")
        self.assertIn("said yes to in step 2", steps["2.loop.0"]["uses"])
        self.assertIn("Back to step 2.1, up to 2 times", steps["1"]["again"])
        self.assertEqual([(x["who"], x["text"]) for x in steps["1"]["lines"]], [("you", 'You are asked: "Good?"')])
        self.assertEqual(steps["3"]["lines"][1]["sub"][0]["text"], "Writes the file.")
        wide = self.call("/plan", {"plan": [self.LONG[0], self.LONG[4], {"use": "write_or_convert", "what": "A.md"}]})["steps"]["2"]["uses"]
        self.assertEqual(wide, "Uses the facts from step 1 and your answer in step 2.")

    def test_problems_in_one_sentence_at_their_step(self):
        got = self.call("/plan", {"plan": [{"use": "research_web", "what": ""}, {"loop": [], "until": "yes", "max": 3}, {"use": "gone_tool", "what": "x"}]})
        self.assertEqual([p["path"] for p in got["problems"]], ["0", "1", "2"])
        self.assertIn("Say here", got["problems"][0]["text"])
        self.assertIn("not there any more", got["problems"][2]["text"])
        self.assertIn("Step 1: Say here", self.call("/save", {"plan": [{"use": "research_web", "what": ""}], "name": "bad_one", "new": True})["error"])
        self.call("/save", {"plan": self.LONG, "name": "long_one", "new": True})
        self.assertIn("cannot use itself", self.call("/plan", {"plan": [{"use": "long_one", "what": "x"}], "name": "long_one"})["problems"][0]["text"])
        for wrong in ("x", [3], [{"loop": [{"loop": 5}]}]):
            self.assertEqual(self.call("/plan", {"plan": wrong})["status"], 400)

    def test_an_older_workflow_opens_in_the_new_words_and_stays_as_it_is(self):
        rows = [{"use": "search_web", "what": "{what}"}, {"use": "check_facts", "what": "{what}"}, {"use": "write_file", "what": "PRICES.md", "from": {"from": 1}}, {"use": "list_parts", "what": "{what}"},
                {"each": [{"use": "build_and_test", "what": "{item}"}], "max": 5}, {"loop": [{"use": "change_files", "what": "the page"}, {"use": "run_tests"}], "until": "passed", "max": 3, "detour": [{"use": "bug_hunt", "what": "{what}"}]}, {"use": "tell_user", "what": "the result"}]
        self.assertIn("version 1", str(self.call("/save", {"card": flow(*rows, out="text"), "new": True})))
        opened = self.call("/card?name=price_watch")["plan"]
        self.assertEqual([r.get("use") or "box" for r in opened], ["research_web", "write_or_convert", "do_for_each", "box", "tell_user"])
        self.assertEqual(self.call("/plan", {"plan": opened, "name": "price_watch"})["problems"], [])
        self.call("/save", {"plan": opened, "name": "price_watch", "about": "Another line about it.", "old": "price_watch"})
        self.assertEqual(cards.own(self.app.base)["price_watch"]["do"]["chain"], rows)          # not a letter of it changed
        opened[0]["what"] = "cheap {what}"
        self.call("/save", {"plan": opened, "name": "price_watch", "about": "Another line about it.", "old": "price_watch"})
        now = cards.own(self.app.base)["price_watch"]["do"]["chain"]
        self.assertEqual([r.get("use") or "box" for r in now], [r.get("use") or "box" for r in rows])
        self.assertEqual((now[0]["what"], now[1]["what"], now[5]["detour"]), ("cheap {what}", "cheap {what}", rows[5]["detour"]))

    def test_the_left_side(self):
        self.call("/save", {"card": SHOUT, "new": True})
        page = self.call("")
        names = [c["name"] for g in page["big"] for c in g["cards"]]
        self.assertEqual(names, [n for _g, held in twelve.GROUPS for n in held] + list(piece_words.LOOPS))
        for c in (c for g in page["big"] for c in g["cards"]):
            self.assertTrue(1 <= len([x for x in c["lines"] if not x.get("again")]) <= 7 and c["when"] and c["gives"], c["name"])
        mine = {c["name"]: c for c in page["mine"]}["shout_file"]
        self.assertEqual((mine["kind"], mine["runs"]), ("tool", "shout <file>"))
        self.assertIn("Runs shout <file>", [x["text"] for x in mine["lines"]])


class Insides(unittest.TestCase):
    def test_every_step_of_the_short_list_has_plain_words(self):
        """The titles come from jobs.py and cards.py; a new or reworded step there must get its line in insides.PLAIN."""
        every = cards.all_cards()
        for name in twelve.CARDS:
            for what in ("the thing", "why it fails", "rename x everywhere", "convert a.csv to b.json", "a message to Bo", "install rich", "write a page about it", "everything about tea", "explain how it works"):
                for first, alone in ((True, True), (True, False), (False, False)):
                    rows = [r for row in twelve.under(name, what, first, alone) for r in (chain.body(row) or [row])]
                    for step in chain.steps([dict(r, **{"from": {}, "fill": {}}) for r in rows], every):
                        if not step.get("block") and not step["title"].startswith("Ask the user"):
                            self.assertIsNotNone(insides._known(step["title"]), (name, what, step["title"]))

    def test_fix_reads_like_a_story(self):
        lines = insides.of_rows([{"use": "fix_job", "what": "x"}], cards.all_cards())
        self.assertEqual([x["who"] for x in lines], ["app", "model", "model", "app", ""])
        self.assertIn("up to 3 times. Then it asks you", lines[-1]["text"])


class Clicks(unittest.TestCase):
    def test_two_clicks_at_once_both_count(self):
        app = App(Path(tempfile.mkdtemp()) / "base", launcher=lambda: (FAKE_PREFIX, None))
        load = type(app.settings).load

        def slow(store):
            got = load(store)
            time.sleep(0.01)
            return got
        from web import api_tools
        ids = ["tool.web_search", "tool.read_file", "tool.write_file", "tool.edit_file", "tool.run_command"]
        with mock.patch.object(type(app.settings), "load", slow):
            jobs = [threading.Thread(target=api_tools.save, args=(app, {"body": {"set": {i: "off"}}, "query": {}})) for i in ids]
            [j.start() for j in jobs]
            [j.join() for j in jobs]
        self.assertEqual({k: v for k, v in app.settings.load()["agent"].items() if k in ids}, dict.fromkeys(ids, "off"))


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

    def test_steps_move_in_and_out_of_boxes(self):
        got = self.js("""const r = (use) => ({ use, what: '' }), rows = [r('a'), { loop: [r('b'), r('c')], until: 'yes', max: 3 }, r('d')];
          const names2 = (x) => x.map((q) => (q.loop ? names2(q.loop) : q.use)), all = [];
          let s = { rows, path: [0] };
          while ((s = L.step(s.rows, s.path, 1))) all.push([names2(s.rows), L.numberOf(s.path)]);
          s = { rows, path: [2] };
          while ((s = L.step(s.rows, s.path, -1))) all.push([names2(s.rows), L.numberOf(s.path)]);
          return [all, names2(rows), L.step(rows, [1], 1).path, names2(L.insert(rows, [1, 'loop'], 1, r('x'))), names2(L.remove(rows, [1, 'loop', 0])), L.change(rows, [1, 'loop', 0], { what: 'q' })[1].loop[0].what, rows[1].loop[0].what];""")
        self.assertEqual(got[0], [[[["a", "b", "c"], "d"], "1.1"], [[["b", "a", "c"], "d"], "1.2"], [[["b", "c", "a"], "d"], "1.3"], [[["b", "c"], "a", "d"], "2"], [[["b", "c"], "d", "a"], "3"],
                                  [["a", ["b", "c", "d"]], "2.3"], [["a", ["b", "d", "c"]], "2.2"], [["a", ["d", "b", "c"]], "2.1"], [["a", "d", ["b", "c"]], "2"], [["d", "a", ["b", "c"]], "1"]])
        self.assertEqual(got[1:], [["a", ["b", "c"], "d"], [2], ["a", ["b", "x", "c"], "d"], ["a", ["c"], "d"], "q", ""])

    def test_words_of_the_page(self):
        got = self.js("""return [L.parts('a {what} b{item}'), L.usesSubject([{ loop: [{ use: 'x', what: '{what}' }] }]), L.usesSubject([{ use: 'x', what: 'y' }]), L.startWords('price_watch', 'x'), L.slug('Pr\u00fcf das!'), L.shortWords('abc, price check'),
          L.newRow({ name: 'loop:yes' }), L.newRow({ name: 'research_web', start: '{what}' })];""")
        self.assertEqual(got, [["a ", {"blank": "what"}, " b", {"blank": "item"}], True, False, describe.trigger({"name": "price_watch"}, "x"), "pruf_das", ["abc"],
                               {"loop": [], "until": "yes", "max": 3}, {"use": "research_web", "what": "{what}"}])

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
