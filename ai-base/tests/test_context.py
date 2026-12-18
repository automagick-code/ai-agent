"""What stays in the prompt, and for how long: results of closed steps, the open step's answers, memories, and what happens at a cut.
Scripted model, no server. Sizes are in the app's own estimate (characters / 3)."""
import json
import unittest

import core  # noqa: F401  (puts agent_memory on the path)
from agent_memory import db
from core import context_budget
from tests.test_workplan import World

BIG = "\n".join(f"line {i}: model{i} is {i * 7} MB and takes {i * 3} ms per text" for i in range(1, 160))     # about 9,000 characters


def tokens(body):
    return context_budget.estimate(body["messages"], body["tools"])


class Staying(World):
    def many_steps(self, n):
        self.steps = [("web", f"Question {i}: sizes of family {i}") for i in range(1, n + 1)]
        script = []
        for i in range(1, n + 1):
            script += [[("web_search", {"goal": f"family {i}", "query": f"family {i}"})],
                       [("step_done", {"answer": f"Family {i}: model{i} is {i * 7} MB.", "proof": f"call {2 * i - 1}: {i + 1}"})]]
        return self.say("Look up the sizes of these model families one by one and tell me: " + ", ".join(f"family {i}" for i in range(1, n + 1)) + ".",
                        *script, "Here are the sizes.", web=BIG)

    def test_the_prompt_stays_small_over_many_steps(self):
        self.many_steps(8)
        sizes = [tokens(b) for b in self.sent]
        self.assertLess(max(sizes) - min(sizes), 4500, sizes)            # each big answer leaves when its step closes
        last = self.text()
        for i in range(1, 9):                                            # but every step's result is still there
            self.assertIn(f"Family {i}: model{i} is {i * 7} MB.", last)
        self.assertEqual(last.count("line 100: model100"), 0)           # and none of the raw pages

    def test_the_open_steps_answers_stay_until_it_closes(self):
        self.many_steps(2)
        during = self.text(1)                                            # after the search, before step_done
        self.assertIn("line 100: model100", during)
        self.assertNotIn("line 100: model100", self.text(2))


class OpenStep(World):
    ctx = 24000

    def test_a_long_step_keeps_only_what_was_reported(self):
        self.steps = [("web", "Sizes of all model families")]
        script = []
        for i in range(1, 6):
            script += [[("web_search", {"goal": f"page {i}", "query": f"families page {i}"})],
                       [("report", {"results": [{"call": 2 * i - 1, "found": "yes", "lines": f"{100 + i}", "note": f"model{100 + i} size"}]})]]
        self.say("Look up the sizes of all model families online and tell me what you find.", *script,
                 [("look_again", {"call": 1, "lines": "100-101"})],
                 [("step_done", {"answer": "model100 is 700 MB.", "proof": "call 1: 101"})], "model100 is 700 MB.", web=BIG)
        before_last = self.text(10)
        self.assertEqual(before_last.count("line 50: model50"), 0)                 # no full page stays after its report
        for i in range(1, 6):
            self.assertIn(f"model{100 + i} is {(100 + i) * 7} MB", before_last)    # but every kept line does
        self.assertIn("line 100: model100", self.text(11))                       # look_again brings an old answer back
        sizes = [tokens(b) for b in self.sent]
        self.assertLess(max(sizes) - min(sizes), 5500, sizes)


class Memories(World):
    def remember(self, text):
        from core import items
        said = items.apply(self.base, {"op": "add", "text": text, "keep": "project"})
        with db.conn() as c:
            return c.execute("SELECT max(id) FROM memories WHERE status='active'").fetchone()[0]

    def test_a_matching_memory_goes_into_the_note(self):
        first = self.remember("Embedding model sizes: look on huggingface.co, the GGUF file list shows each size.")
        self.steps = [("find", "How search.py ranks"), ("web", "Sizes of small embedding models")]
        self.say("Find out how search.py ranks, then look up the sizes of small embedding models and tell me.",
                 [("read_file", {"goal": "g", "path": str(self.root / "search.py")})], [("step_done", {"answer": "BM25 in search().", "proof": "call 1: 2"})],
                 [("web_search", {"goal": "sizes", "query": "embedding model sizes gguf"})], [("step_done", {"answer": "BGE small Q8 is 36.7 MB.", "proof": "call 3: 3"})], "BGE small is 36.7 MB.")
        notes = [b["messages"][-1]["content"] for b in self.sent]
        self.assertTrue(any(f"#{first}" in n and "step 2 of 2" in n for n in notes))
        cards = "\n".join(e["result"] for e in self.events if e.get("name") == "workings")
        self.assertIn(f"+#{first}", cards)


if __name__ == "__main__":
    unittest.main()


class AtTheCut(World):
    ctx = 11500

    def job(self):
        long = "The ranking is done by rank() which sorts the words; nothing else happens there. " * 30
        self.steps = [("find", f"Part {i} of search.py") for i in range(1, 7)]
        script = []
        for i in range(1, 7):
            script += [[("read_file", {"goal": f"part {i}", "path": str(self.root / "search.py"), "start_line": i, "end_line": i + 1})],
                       [("step_done", {"answer": f"Part {i}: " + long, "proof": "call 1: 2"})]]
        script += [[("look_again", {"step": 1})], "It ranks with rank()."]
        self.say("Read search.py part by part and tell me how it ranks: part 1, part 2, part 3, part 4, part 5, part 6.", *script)

    def test_no_step_result_is_lost_when_the_prompt_gets_full(self):
        self.job()
        end = self.text(-2)
        for i in range(1, 7):
            self.assertIn(f"Part {i}:", end)
        self.assertIn("shortened to save space", end)
        self.assertIn("Things to remember", self.sent[-1]["messages"][0]["content"])
        self.assertTrue(self.sent[-1]["messages"][-1]["content"].startswith("[app note]"))
        self.assertLess(max(tokens(b) for b in self.sent), self.ctx * 0.7)

    def test_a_shortened_result_can_be_seen_whole(self):
        self.job()
        self.assertGreaterEqual(self.text().count("nothing else happens there"), 30)
        cards = "\n".join(e["result"] for e in self.events if e.get("name") == "workings")
        self.assertIn("shortened", cards)

    def test_short_stays_short(self):
        self.job()
        heads = [json.dumps(b["messages"][:3]) for b in self.sent]
        changes = sum(1 for a, b in zip(heads, heads[1:]) if a != b)
        self.assertLessEqual(changes, 4)


if __name__ == "__main__":
    unittest.main()
