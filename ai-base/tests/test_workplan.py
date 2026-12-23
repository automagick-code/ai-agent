"""Plan mode: the app keeps the plan, copies the proof, ticks off, and sends only what the open step needs. No real model: a script plays it."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import core  # noqa: F401  (puts agent_memory on the path)
from agent_memory import db
from core import agent_loop, agent_web, closing, transcript, usage
from core.app import App
from core.workplan import board, claims, keep, kinds, planner, proof, store, view
from web import api_agent


class World(unittest.TestCase):
    """A project folder, an app in plan mode, and a scripted model."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp()) / "ai-base"
        self.root = self.base.parent
        self.base.mkdir()
        (self.root / "search.py").write_text("def search(words):\n    # ranks with BM25\n    return rank(words)\n\n\ndef rank(words):\n    return sorted(words)\n", encoding="utf-8")
        self.app = App(self.base)
        self.app.settings.update(folders=[str(self.root)], long_task=True, agent={"sheet.make": "off", "keep.watch": False, "plan.rails": True, "plan.review": "off"})   # old plan-mode tests; Drive turns it off
        self.sent, self.asked, self.events, self.told = [], [], [], []
        self.steps, self.keep = [], []
        self.chat = []

    def option(self, **kw):
        agent = dict(self.app.settings.load()["agent"], **{k.replace("_", "."): v for k, v in kw.items()})
        self.app.settings.update(agent=agent)

    def ask(self, question, shape, system=""):
        self.asked.append(question)
        props = shape.get("properties", {})
        if "steps" in props:
            return {"steps": [{"kind": k, "what": w} for k, w in self.steps]}
        if "keep" in props:
            return {"keep": self.keep}
        if "project" in props:
            return {"project": "", "job": 0, "sure": True}
        return {}

    def say(self, message, *script, web="Nomic v1.5 Q8 is 140 MiB\nhttps://hf.co/nomic\nBGE small Q8 is 36.7 MB"):
        """script: one entry per model answer: text, or a list of (tool, args)."""
        turns = iter(script)

        def turn(port, body, calls):
            self.sent.append(json.loads(json.dumps(body)))
            step = next(turns, None)
            if step is None:
                raise AssertionError("the script is over, but the model is asked again:\n" + body["messages"][-1]["content"])
            if isinstance(step, str):
                yield {"type": "content", "text": step}
            else:
                i = 0
                for name, args in step:
                    if name == "__text__":            # words said in the same answer as the calls
                        yield {"type": "content", "text": args}
                        continue
                    calls[i] = {"id": f"c{len(self.sent)}_{i}", "name": name, "arguments": json.dumps(args)}
                    i += 1

        self.chat.append({"role": "user", "content": message})
        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: getattr(self, "ctx", 100000)), \
                mock.patch.object(closing, "asker", lambda port: self.ask), mock.patch.object(agent_web, "search", lambda q, opt=None: web), mock.patch.object(agent_web, "fetch", lambda u, browser=False: web):
            events = list(api_agent.run(self.app, 1, list(self.chat), None, "chat1"))
        self.left = list(turns)
        self.told = [e["text"] for e in events if e["type"] == "content"]
        self.events = events
        self.chat.append({"role": "assistant", "content": "".join(self.told).strip()})
        return "".join(self.told)

    def plan(self):
        from core import memo
        memo.open_db(self.base)
        with db.conn() as c:
            goal = c.execute("SELECT max(goal_id) g FROM wp_jobs").fetchone()["g"]
        return store.steps(goal)

    def note(self, at=-1):
        return self.sent[at]["messages"][-1]["content"]

    def text(self, at=-1):
        return "\n".join(str(m.get("content")) for m in self.sent[at]["messages"])


JOB = "Find out how our search works now and which small embedding models exist. Then write it to docs/MEANING.md. Don't change any code."
LOOK = "Find out how our search works now and which small embedding models exist, then tell me what you found. Don't change any code."
STEPS = [("understand", "How search.py finds and ranks"), ("web", "Which small embedding models run locally, and their size"), ("write", "Write the result to docs/MEANING.md")]


class WholeJob(World):
    def run_job(self):
        self.steps = STEPS
        return self.say(JOB,
                        [("read_file", {"goal": "see how it ranks", "path": str(self.root / "search.py")})],
                        [("step_done", {"answer": "search() in search.py ranks with BM25 through rank().", "proof": "call 1: 2-3"})],
                        [("web_search", {"goal": "sizes of small models", "query": "small embedding models gguf size"})],
                        [("step_done", {"answer": "BGE small Q8 is 36.7 MB, Nomic Q8 140 MiB.", "proof": "call 3: 1, 3"})],
                        [("write_file", {"goal": "the document", "path": str(self.root / "docs" / "MEANING.md"), "content": "BM25 now. BGE small is 36.7 MB."})],
                        "Done: the document is in docs/MEANING.md.")

    def test_it_goes_through_and_every_step_has_proof(self):
        self.run_job()
        steps = self.plan()
        self.assertEqual([s["done"] for s in steps], [True] * 3)
        self.assertIn("2|     # ranks with BM25", steps[0]["proof"])
        self.assertIn("BGE small Q8 is 36.7 MB", steps[1]["proof"])
        self.assertEqual(steps[0]["sure"], "high")
        self.assertEqual(self.left, [])
        self.assertTrue((self.root / "docs" / "MEANING.md").is_file())
        self.assertEqual(len([1 for q in self.asked if "Split the job" in q]), 1)

    def test_the_last_step_is_ticked_by_the_app(self):
        self.run_job()                      # the script never closes step 3
        self.assertIn("MEANING.md", self.plan()[2]["answer"])

    def test_finished_steps_leave_only_their_result(self):
        self.run_job()
        last = self.text()
        self.assertNotIn("def rank(words)", last)
        self.assertNotIn("step_done", json.dumps([m.get("tool_calls") for m in self.sent[-1]["messages"]]))
        self.assertIn("Result of step 1", last)
        self.assertIn("ranks with BM25", last)

    def test_the_start_of_the_prompt_never_changes(self):
        self.run_job()
        before = json.dumps(self.sent[2]["messages"][:3])      # system, user, result of step 1
        for body in self.sent[3:]:
            self.assertEqual(json.dumps(body["messages"][:3]), before)
        self.assertEqual(len({json.dumps(b["tools"]) for b in self.sent}), 1)

    def test_the_note_says_where_we_are(self):
        self.run_job()
        note = self.note(2)
        self.assertIn("1. [done] understand", note)
        self.assertIn("2. [NOW ] web", note)
        self.assertIn("NEXT: Call web_search", note)
        self.assertLess(len(note), 3000)

    def test_the_next_message_is_a_new_job_and_still_knows_the_results(self):
        self.run_job()
        self.steps = []
        self.say("thanks! which model was the smallest?", "BGE small.")
        self.assertIn("BGE small Q8 is 36.7 MB", self.text())
        self.assertNotIn("PLAN", self.note())


class NoShortcuts(World):
    def test_a_web_step_cannot_close_without_a_search(self):
        self.steps = [STEPS[1]]
        self.say(LOOK, [("step_done", {"answer": "Nomic, about 275 MB. From general knowledge.", "proof": ""})],
                 [("web_search", {"goal": "sizes", "query": "x"})],
                 [("step_done", {"answer": "BGE small Q8 is 36.7 MB.", "proof": "call 2: 3"})], "Finished.")
        tool = [m for m in self.sent[1]["messages"] if m["role"] == "tool"][-1]["content"]
        self.assertIn("NOT RUN", tool)
        self.assertIn("web_search", tool)
        self.assertEqual(self.sent[1]["tool_choice"]["function"]["name"], "web_search")
        self.assertNotIn("tool_choice", self.sent[2])            # a short answer is kept by the app: nothing to report
        self.assertNotIn("275", self.plan()[0]["answer"])

    def test_it_never_gets_stuck(self):
        self.steps = [STEPS[1]]
        self.say(LOOK, *[[("step_done", {"answer": "I know it: 275 MB."})]] * 3, "Finished.")
        self.assertEqual(self.plan()[0]["sure"], "unverified")
        self.assertIn("NOT VERIFIED", self.text())
        self.assertIn("could not be verified", self.note())

    def test_a_made_up_web_failure_is_caught_in_a_file(self):
        self.steps = [STEPS[2]]
        path = str(self.root / "docs" / "MEANING.md")
        self.say(JOB, [("write_file", {"goal": "doc", "path": path, "content": "I could not reach the web in this environment, so these are from memory."})],
                 [("web_search", {"goal": "sizes", "query": "x"})],
                 [("report", {"results": [{"call": 2, "found": "yes", "lines": "3", "note": "BGE small Q8 is 36.7 MB"}]})],
                 [("write_file", {"goal": "doc", "path": path, "content": "BGE small is 36.7 MB."})], "Done.")
        self.assertIn("was never called", [m for m in self.sent[1]["messages"] if m["role"] == "tool"][-1]["content"])
        self.assertEqual((self.root / "docs" / "MEANING.md").read_text(encoding="utf-8"), "BGE small is 36.7 MB.")

    def test_a_made_up_web_failure_is_caught_in_the_last_words(self):
        self.steps = [STEPS[0]]
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [('report', {'results': [{'call': 1, 'found': 'yes', 'lines': '2-3', 'note': 'search() ranks with BM25'}], 'answered': True})], "The web tools were unavailable, so this is from memory.",
                 [("web_search", {"goal": "sizes", "query": "x"})], [('report', {'results': [{'call': 3, 'found': 'yes', 'lines': '3', 'note': 'BGE small Q8 is 36.7 MB'}], 'answered': True})], "BGE small is 36.7 MB.")
        self.assertEqual(self.left, [])

    def test_stopping_early_is_pointed_out_then_the_user_is_told(self):
        self.steps = STEPS[:2]
        said = self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [('report', {'results': [{'call': 1, 'found': 'yes', 'lines': '2-3', 'note': 'search() ranks with BM25'}], 'answered': True})], "search.py ranks with BM25 in search().", "All done.", "All done, really.")
        self.assertIn("Not finished: step 2", said)
        self.assertIn("continue", said)
        self.assertEqual(self.sent[3]["tool_choice"]["function"]["name"], "web_search")
        self.assertTrue(self.plan()[0]["done"])
        self.say("continue", [("web_search", {"goal": "sizes", "query": "x"})], [('report', {'results': [{'call': 3, 'found': 'yes', 'lines': '3', 'note': 'BGE small Q8 is 36.7 MB'}], 'answered': True})], "BGE small Q8 is 36.7 MB.")
        self.assertTrue(all(s["done"] for s in self.plan()))

    def test_code_stays_untouched_when_the_user_said_so(self):
        self.steps = [STEPS[0]]
        before = (self.root / "search.py").read_text(encoding="utf-8")
        self.say(LOOK, [("edit_file", {"goal": "g", "path": str(self.root / "search.py"), "old_text": "BM25", "new_text": "x"})],
                 [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [('report', {'results': [{'call': 2, 'found': 'yes', 'lines': '2-3', 'note': 'search() ranks with BM25'}], 'answered': True})], "It ranks with BM25 in search.")
        self.assertEqual((self.root / "search.py").read_text(encoding="utf-8"), before)

    def test_a_change_needs_a_place_in_the_plan(self):
        self.steps = [("understand", "Find out why the ranking in search.py is wrong")]
        edit = ("edit_file", {"goal": "fix it", "path": str(self.root / "search.py"), "old_text": "sorted(words)", "new_text": "sorted(set(words))"})
        self.say("Look into search.py and find out why the ranking is wrong, then tell me.", [("read_file", {"goal": "see it", "path": str(self.root / "search.py")}), edit],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "6-7", "note": "rank() returns sorted(words), doubles stay"}]})],
                 [("change_plan", {"add": ["change: remove doubles in rank() of search.py"], "why": "asked for"})],
                 [("step_done", {"answer": "rank() keeps doubles: return sorted(words)."})], [edit],
                 [("step_done", {"answer": "rank() now returns sorted(set(words))."})], "rank() in search.py sorted doubles; changed.")
        self.assertIn("Files are changed only in a change step", self.text(1))
        self.assertEqual([s["kind"] for s in self.plan()], ["understand", "change"])
        self.assertIn("sorted(set(words))", (self.root / "search.py").read_text(encoding="utf-8"))


    def test_asking_may_i_go_on_is_not_a_question(self):
        self.steps = STEPS[:2]
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})],
                 [("report", {"results": [{"call": 1, "found": "yes", "lines": "2-3", "note": "search() ranks with BM25"}], "answered": True})],
                 "search.py ranks with BM25 in search(). Shall I continue with the next step?",
                 [("web_search", {"goal": "sizes", "query": "x"})],
                 [("report", {"results": [{"call": 3, "found": "yes", "lines": "3", "note": "BGE small Q8 is 36.7 MB"}], "answered": True})], "BGE small Q8 is 36.7 MB.")
        self.assertTrue(all(s["done"] for s in self.plan()))


class SmallThings(World):
    def test_hi_makes_no_plan_and_asks_nothing(self):
        self.say("hi", "Hello!")
        self.assertEqual(self.asked, [])
        with db.conn() as c:
            self.assertEqual(c.execute("SELECT count(*) n FROM wp_jobs").fetchone()["n"], 0)

    def test_one_tool_call_makes_its_own_step(self):
        self.say("what does search.py do?", [("read_file", {"goal": "what search.py does", "path": str(self.root / "search.py")})], "It ranks words with BM25 in search().")
        step = self.plan()[0]
        self.assertEqual((step["title"], step["done"]), ("what search.py does", True))
        self.assertIn("BM25", step["proof"])

    def test_please_remember_is_saved_by_the_app(self):
        self.say("please remember I prefer short answers", "I will.")
        with db.conn() as c:
            row = c.execute("SELECT * FROM memories").fetchall()[-1]
        self.assertEqual((row["value"], row["scope"], row["source"], row["kind"]), ("I prefer short answers", "global", "user", "preference"))
        self.assertIn("The app did it", self.note())
        self.chat = []
        self.say("hello there", "Hi")
        self.assertIn("I prefer short answers", self.sent[-1]["messages"][0]["content"])

    def test_the_model_cannot_save_its_own_words(self):
        self.say("look at search.py please", [("memory", {"op": "remember", "text": "The user loves embeddings"})], "ok")
        self.assertIn("NOT saved", self.text())

    def test_the_same_look_twice_is_not_run(self):
        read = ("read_file", {"goal": "a", "path": str(self.root / "search.py")})
        self.say("what does search.py do?", [read], [("report", {"results": [{"call": 1, "found": "yes", "lines": "1-3", "note": "search() ranks with BM25"}]})],
                 [("read_file", {"goal": "again", "path": str(self.root / "search.py")})], "Ranks with BM25.")
        self.assertIn("You already did exactly this: call 1", self.text())

    def test_an_old_answer_can_be_looked_at_again(self):
        self.steps = STEPS[:2]
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [("step_done", {"answer": "BM25 in search()", "proof": "call 1: 2"})],
                 [("look_again", {"call": 1, "lines": "6-7"})], [("web_search", {"goal": "x", "query": "x"})], [('report', {'results': [{'call': 4, 'found': 'yes', 'lines': '3', 'note': 'BGE small Q8 is 36.7 MB'}], 'answered': True})], "BGE small is 36.7 MB.")
        self.assertIn("return sorted(words)", self.text(3))

    def test_a_question_to_the_user_waits_for_the_answer(self):
        self.steps = [("ask", "Which folder is meant"), ("find", "Where rank is defined")]
        self.say("Find rank in the right folder and report where it is defined, then list the callers.", "Which folder do you mean?")
        self.say("the main one", [("search_files", {"goal": "rank", "text": "def rank", "path": str(self.root)})], [('report', {'results': [{'call': 1, 'found': 'yes', 'lines': '6', 'note': 'rank is defined in search.py line 6'}], 'answered': True})], "rank is defined in search.py line 6.")
        steps = self.plan()
        self.assertIn("the main one", steps[0]["answer"])
        self.assertTrue(steps[1]["done"])

    def test_a_tool_that_failed_is_evidence_of_a_failure(self):
        def broken(q, opt=None):
            raise ValueError("Search failed. HTTP 500")
        self.steps = [STEPS[1]]
        turns = [[("web_search", {"goal": "a", "query": "x"})], [("web_search", {"goal": "b", "query": "y"})], [("step_done", {"answer": "The web search failed twice with HTTP 500."})], "It failed."]
        self.say_failing(turns, broken)
        self.assertEqual(self.plan()[0]["sure"], "unverified")
        self.assertIn("HTTP 500", self.plan()[0]["answer"])

    def say_failing(self, turns, broken):
        turns = iter(turns)

        def turn(port, body, calls):
            self.sent.append(json.loads(json.dumps(body)))
            step = next(turns)
            if isinstance(step, str):
                yield {"type": "content", "text": step}
            else:
                calls[0] = {"id": f"c{len(self.sent)}", "name": step[0][0], "arguments": json.dumps(step[0][1])}
        self.chat.append({"role": "user", "content": LOOK})
        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000), mock.patch.object(closing, "asker", lambda port: self.ask), \
                mock.patch.object(agent_web, "search", broken):
            list(api_agent.run(self.app, 1, list(self.chat), None, "chat1"))

    def test_old_way_still_there(self):
        self.option(plan_on=False)
        self.say("hi", "Hello!")
        self.assertIn("make_tasks", json.dumps(self.sent[-1]["tools"]) + "make_tasks")
        self.assertNotIn("step_done", json.dumps(self.sent[-1]["tools"]))


class LongTerm(World):
    def test_one_good_result_is_kept_after_the_job(self):
        self.steps, self.keep = STEPS[:2], [{"step": 1, "text": "search() in search.py ranks with BM25 through rank()."}]
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [("step_done", {"answer": "search() in search.py ranks with BM25 through rank().", "proof": "call 1: 2-3"})],
                 [("web_search", {"goal": "x", "query": "x"})], [('report', {'results': [{'call': 3, 'found': 'yes', 'lines': '3', 'note': 'BGE small Q8 is 36.7 MB'}], 'answered': True})], "BGE small is 36.7 MB.")
        with db.conn() as c:
            row = dict(c.execute("SELECT * FROM memories WHERE kind='project_fact'").fetchone())
        self.assertEqual(row["confidence"], 0.95)
        self.assertIn("search.py", row["source"])
        self.assertIn("BM25", row["evidence"])
        self.assertEqual(self.events[-1]["name"], "memory")

    def test_invented_and_dead_tool_memories_are_refused(self):
        self.steps = STEPS[:2]
        self.keep = [{"step": 1, "text": "The web tools are not available in this environment, use memory."}]
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [("step_done", {"answer": "search() ranks with BM25 via rank().", "proof": "call 1: 2-3"})],
                 [("web_search", {"goal": "x", "query": "x"})], [('report', {'results': [{'call': 3, 'found': 'yes', 'lines': '3', 'note': 'BGE small Q8 is 36.7 MB'}], 'answered': True})], "BGE small is 36.7 MB.")
        with db.conn() as c:
            self.assertIsNone(c.execute("SELECT * FROM memories WHERE kind='project_fact'").fetchone())

    def test_a_finished_job_hands_on_no_details(self):
        self.steps = STEPS[:1]
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [("step_done", {"answer": "BM25 through rank().", "proof": "call 1: 2"})], "Done.")
        self.chat = []
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [("step_done", {"answer": "BM25 through rank().", "proof": "call 1: 2"})], "Done.")
        self.assertNotIn("Looked up in an earlier job", self.text(-3))      # 12-18: a finished job's details confused the next one


class ByMeaning(World):
    def test_other_words_are_found_when_the_small_model_is_there(self):
        from core import items, meaning, memo, recall
        base = self.base
        bucket = memo.open_db(base)
        for text in ("Laptop charger lives in the blue drawer", "The parser reads tokens", "Paint dries slowly outside", "Guitar strings need changing", "Rent goes out monthly",
                     "Cats sleep on keyboards", "Tea needs four minutes", "Bikes rust near salt", "Bread rises overnight"):
            items.apply(base, {"op": "add", "type": "fact", "text": text, "keep": "always", "different": True})

        def embed(texts):
            return [[1.0, 0.0] if "charger" in t or "power brick" in t else [0.1, 0.995] for t in texts]
        self.assertEqual(recall.search(bucket, "where is my power brick"), [])
        with mock.patch.object(meaning, "ready", lambda: True), mock.patch.object(meaning, "embed", embed):
            self.assertEqual([r["value"] for r in recall.search(bucket, "where is my power brick")], ["Laptop charger lives in the blue drawer"])
            said = items.apply(base, {"op": "add", "type": "fact", "text": "The power brick can be found with the blue things", "keep": "always"})
        self.assertIn("NOT saved yet", said)

    def test_the_small_model_is_recognised(self):
        from core import meaning
        for name in ("bge-small-en-v1.5-q8_0.gguf", "nomic-embed-text-v1.5.Q8_0.gguf", "embeddinggemma-300m-Q8_0.gguf"):
            self.assertTrue(meaning.NAME.search(name), name)
        for name in ("Ornith-1.5-35B-A3B-Q4_K_M.gguf", "Qwen3-30B.gguf"):
            self.assertFalse(meaning.NAME.search(name), name)


class Ageing(World):
    def test_only_what_never_helped_is_put_away(self):
        from core import ageing, items, memo
        bucket = memo.open_db(self.base)
        for text, source in (("The old parser sat in legacy.py", "agent"), ("The cache key is a hash of the file", "agent"), ("I like tea", "user")):
            items.apply(self.base, {"op": "add", "type": "fact", "text": text, "keep": "always", "source": source, "different": True})
        with db.conn() as c:
            ids = [r["id"] for r in c.execute("SELECT id FROM memories ORDER BY id DESC LIMIT 3")][::-1]
            c.execute("UPDATE memories SET created_at='2026-01-01T00:00:00Z', updated_at='2026-01-01T00:00:00Z'")
        ageing._open(self.base)
        with db.conn() as c:
            c.executemany("INSERT OR IGNORE INTO used_days VALUES (?)", [(f"2026-0{m}-{d:02d}",) for m in (2, 3) for d in range(1, 29)])
        ageing.used(self.base, f"As #{ids[1]} says, it is a hash.")
        ageing.run(self.base, 30)
        with db.conn() as c:
            left = {r["id"] for r in c.execute("SELECT id FROM memories WHERE status='active'")}
        self.assertNotIn(ids[0], left)
        self.assertLessEqual({ids[1], ids[2]}, left)


class Pieces(unittest.TestCase):
    def test_what_needs_a_plan(self):
        for text in ("hi", "hello, how are you today?", "read a.txt", "please remember I prefer short answers"):
            self.assertFalse(planner.needed(text), text)
        for text in (JOB, "fix the bug in main.py and run the tests", "1. do this\n2. do that thing as well please"):
            self.assertTrue(planner.needed(text), text)

    def test_repeats_and_reports_are_left_out_of_a_plan(self):
        rows = [{"kind": "understand", "what": "How the search in recall.py works"}, {"kind": "find", "what": "How search in recall.py works now"},
                {"kind": "web", "what": "Small embedding models and their size"}, {"kind": "decide", "what": "Report the findings to the user"}]
        made = planner.tidy(rows, JOB, list(kinds.KINDS))
        self.assertEqual([k for k, _w in made], ["understand", "web", "write"])          # and the file the user named is added

    def test_false_claims(self):
        tools = {"web_search", "web_fetch", "read_file"}
        for text in ("I could not reach the web in this environment", "Web tools returned nothing that session", "The web tools aren't available", "I can't read web pages"):
            self.assertEqual(claims.false(text, tools, set()), "web_search", text)
            self.assertEqual(claims.false(text, tools, {"web_search"}), "")
        for text in ("our web server failed", "The web search found three models.", "search.py is not used"):
            self.assertEqual(claims.false(text, tools, set()), "", text)

    def test_proof_is_copied_not_believed(self):
        raw = "[read_file, call 4: WORKED]\n[a.py: lines 1-3 of 3. The number and | before each line are not in the file.]\n1| x = 1\n2| port = 8765\n3| y = 2"
        call = {"number": 4, "tool": "read_file", "what": "a.py", "ok": 1}
        self.assertEqual(proof.copy("the port is 8765", "call 4: 2", [call], {4: raw}), ("call 4 read_file a.py\n  2| port = 8765", True))
        text, pointed = proof.copy("the port is 8765", "trust me", [call], {4: raw})
        self.assertIn("port = 8765", text)
        self.assertFalse(pointed)

    def test_wishes(self):
        self.assertEqual(keep.wishes("Remember: never use tabs. Then fix x."), ["Never use tabs"])
        for text in ("do you remember my name?", "I remember when it broke", "remember when we did this"):
            self.assertEqual(keep.wishes(text), [], text)


if __name__ == "__main__":
    unittest.main()
