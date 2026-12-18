"""Run 5 (12-17): numbers copied wrong, the deliverable dropped from the plan."""
import unittest

from core.workplan import figures
from tests.test_workplan import JOB, LOOK, STEPS, World

PAGE = "MiniLM-L6-v2\n384\n42.7 ms\n69.5 ms\n31.0 docs/s\n696 MB\nbge-small-en-v1.5 137.9 ms 745 MB\nnomic 299.9 ms 1603 MB"


class Numbers(World):
    def test_a_wrong_number_in_a_step_answer_is_pointed_out(self):
        self.steps = [STEPS[1]]
        self.say(LOOK, [("web_search", {"goal": "sizes", "query": "x"})],
                 [("step_done", {"answer": "MiniLM-L6-v2 needs 69.6 MB and 42.7 ms.", "proof": "call 1"})],
                 [("step_done", {"answer": "MiniLM-L6-v2 needs 696 MB and 42.7 ms.", "proof": "call 1"})], "Done.", web=PAGE)
        said = [m for m in self.sent[2]["messages"] if m["role"] == "tool"][-1]["content"]
        self.assertIn("69.6 MB", said)
        self.assertIn("696 MB", said)
        self.assertNotIn("42.7", said.split("nearby")[0].split("69.6")[0])
        self.assertIn("696 MB", self.plan()[0]["answer"])

    def test_a_wrong_number_in_a_file_is_pointed_out(self):
        self.steps = [STEPS[1], STEPS[2]]
        path = str(self.root / "docs" / "MEANING.md")
        self.say(JOB, [("web_search", {"goal": "sizes", "query": "x"})],
                 [("step_done", {"answer": "MiniLM 696 MB, nomic 1603 MB.", "proof": "call 1"})],
                 [("write_file", {"goal": "doc", "path": path, "content": "MiniLM uses 38.7 ms and nomic about 1.6 GB."})],
                 [("write_file", {"goal": "doc", "path": path, "content": "MiniLM uses 42.7 ms and nomic about 1.6 GB."})], "Done.", web=PAGE)
        said = [m for m in self.sent[3]["messages"] if m["role"] == "tool"][-1]["content"]
        self.assertIn("38.7 ms", said)
        self.assertNotIn("1.6 GB  (", said)                       # 1603 MB, other units: counts as found
        self.assertIn("42.7 ms", (self.root / "docs" / "MEANING.md").read_text(encoding="utf-8"))

    def test_right_numbers_pass_untouched(self):
        rows = figures.unbacked("Steps 2 and 3; 384 dims; 138 ms; 745 MB; v1.5; in 2026.", [PAGE])
        self.assertEqual(rows, [])

    def test_it_can_be_switched_off(self):
        self.option(plan_numbers=False)
        self.steps = [STEPS[1]]
        self.say(LOOK, [("web_search", {"goal": "sizes", "query": "x"})],
                 [("step_done", {"answer": "MiniLM-L6-v2 needs 69.6 MB.", "proof": "call 1"})], "Done.", web=PAGE)
        self.assertIn("69.6 MB", self.plan()[0]["answer"])


class Deliverable(World):
    def test_the_file_the_user_asked_for_cannot_be_dropped(self):
        self.steps = STEPS
        self.say(JOB, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})],
                 [("step_done", {"answer": "search() ranks with BM25.", "proof": "call 1: 2"})],
                 [("change_plan", {"drop": [3], "why": "not needed"})],
                 [("web_search", {"goal": "sizes", "query": "x"})],
                 [("step_done", {"answer": "BGE small Q8 is 36.7 MB.", "proof": "call 3: 3"})],
                 [("write_file", {"goal": "doc", "path": str(self.root / "docs" / "MEANING.md"), "content": "BM25. BGE small Q8 is 36.7 MB."})], "Done.")
        self.assertIn("Not dropped: step 3", self.text(3))
        steps = self.plan()
        self.assertEqual(steps[2]["kind"], "write")
        self.assertNotEqual(steps[2]["sure"], "dropped")

    def test_the_recommendation_cannot_be_dropped(self):
        self.steps = [STEPS[0], ("decide", "Recommend whether to search by meaning")]
        self.say(LOOK, [("read_file", {"goal": "g", "path": str(self.root / "search.py")})],
                 [("step_done", {"answer": "search() ranks with BM25.", "proof": "call 1: 2"})],
                 [("change_plan", {"drop": [2], "why": "done"})],
                 [("step_done", {"answer": "Keep BM25 (step 1) and add meaning on top."})], "Keep BM25, add meaning.")
        self.assertIn("holds the recommendation", self.text(3))
        self.assertEqual(self.plan()[1]["sure"] != "dropped", True)

    def test_dropping_twice_goes_through(self):
        self.steps = [STEPS[2]]
        drop = [("change_plan", {"drop": [1], "why": "the user changed their mind"})]
        self.say(JOB, drop, drop, drop, "ok")
        self.assertEqual(self.plan()[0]["sure"], "dropped")


if __name__ == "__main__":
    unittest.main()


class Workings(World):
    def run_job(self):
        self.steps = STEPS
        return self.say(JOB,
                        [("read_file", {"goal": "see how it ranks", "path": str(self.root / "search.py")})],
                        [("step_done", {"answer": "search() in search.py ranks with BM25 through rank().", "proof": "call 1: 2-3"})],
                        [("web_search", {"goal": "sizes of small models", "query": "small embedding models gguf size"})],
                        [("step_done", {"answer": "BGE small Q8 is 36.7 MB, Nomic Q8 140 MiB.", "proof": "call 3: 1, 3"})],
                        [("write_file", {"goal": "the document", "path": str(self.root / "docs" / "MEANING.md"), "content": "BM25 now. BGE small is 36.7 MB."})],
                        "Done: the document is in docs/MEANING.md.")

    def cards(self):
        return [e for e in self.events if e.get("type") == "tool" and e.get("name") == "workings"]

    def test_each_call_says_what_the_app_did(self):
        self.run_job()
        cards = self.cards()
        self.assertEqual(len(cards), len(self.sent))
        every = "\n".join(c["result"] for c in cards)
        self.assertIn("step 1 planned: understand", every)
        self.assertIn("step 1 closed (high)", every)
        self.assertIn("answers of calls 1 left the prompt", every)
        self.assertIn("Note sent at the end:", every)
        self.assertTrue(all(c["detail"].startswith("prompt ") for c in cards))

    def test_every_prompt_is_kept(self):
        self.run_job()
        files = sorted((self.base / "config" / "prompts" / "chat1").glob("*.json"))
        self.assertEqual(len(files), len(self.sent))
        import json
        self.assertEqual(json.loads(files[-1].read_text(encoding="utf-8"))["messages"], self.sent[-1]["messages"])

    def test_switched_off_nothing_shows(self):
        self.option(show_workings=False)
        self.run_job()
        self.assertEqual(self.cards(), [])

    def test_memories_are_named(self):
        from core.workplan import workings
        sent = [{"role": "system", "content": "x\n\nThings to remember:\n- #16 run tests so\n- #21 delete asks"},
                {"role": "user", "content": "[app note] PLAN\nSaved memories that may help (check):\n- #32 use search_files\n- #7 old"}]
        self.assertEqual(workings._memories(sent), ({16, 21}, {32, 7}))
