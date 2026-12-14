import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, goals, lessons, longmode, memo


class AdvancedTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def run_job(self, request, replies, **extra):
        """Drive the real loop with a scripted model. Returns every prompt it was sent."""
        job = goals.open_for(self.base, "c")
        job.request = request
        job.start(request)

        def execute(name, args):
            if args.get("path") == "bad":
                raise ValueError("no such file")
            return "x" * 3000

        specs, run, fit = longmode.wrap(job, [], execute, lambda m, s: m)
        sent = []

        def fake(port, body, calls):
            sent.append(body["messages"])
            turn = replies(len(sent))
            if turn:
                calls[0] = {"id": str(len(sent)), "name": turn[0], "arguments": json.dumps(turn[1])}
            else:
                yield {"type": "content", "text": "ok"}

        with mock.patch.object(agent_loop, "_turn", fake):
            list(agent_loop.run(1, [{"role": "system", "content": "rules"}, {"role": "user", "content": request}],
                                specs, run, fit=fit, unfinished=job.unfinished, rebuild=True, **extra))
        return job, sent

    def test_long_job_keeps_every_tool_step(self):
        script = [("make_tasks", {"tasks": ["one", "two"]})]
        script += [("read_file", {"path": f"a{i}"}) for i in range(30)]
        script += [("finish_task", {"finding": "read them"}), None, ("finish_task", {"finding": "did two"}), None]
        job, sent = self.run_job("do one then two", lambda n: script[n - 1], must_finish=True)
        all_text = " ".join(json.dumps(m) for m in sent[-1])
        self.assertGreater(max(len(json.dumps(m)) for m in sent), 12000)      # all steps, not cut
        self.assertLess(max(len(json.dumps(m)) for m in sent), 200000)        # ...but not unbounded
        self.assertIn("a29: ok", all_text)                                    # newest tool step included
        self.assertIn("a0: ok", all_text)                                     # oldest tool step included
        self.assertIn("You are on: one", sent[20][1]["content"])
        self.assertEqual({t["status"] for t in job.state()["tasks"]}, {"done"})

    def test_failures_and_saved_memories_reach_the_prompt(self):
        lessons.add_note(self.base, "keep answers short")
        memo.add(self.base, "project_fact", "the printer driver folder is D:/drivers")
        script = [("read_file", {"path": "bad"}), None]
        _job, sent = self.run_job("update the printer driver", lambda n: script[n - 1])
        self.assertIn("D:/drivers", sent[0][1]["content"])
        self.assertIn("read_file bad: FAILED no such file", sent[1][1]["content"])

    def test_same_error_with_different_wording_stops(self):
        _job, sent = self.run_job("go", lambda n: ("read_file", {"path": "bad", "n": n}))
        self.assertEqual(len(sent), agent_loop.MAX_REPEATS)

    def test_going_in_circles_stops(self):
        _job, sent = self.run_job("go", lambda n: ("read_file", {"path": "a"}))
        self.assertEqual(len(sent), agent_loop.MAX_SAME)

    def test_junk_is_cleared_once_and_pins_survive(self):
        memo.add(self.base, "project_fact", "create a.txt: done")
        memo.add(self.base, "project_fact", "keep me")
        lessons.pin(self.base, "keep me", True)
        lessons.ensure_notes(self.base, "p")
        memo.add(self.base, "project_fact", "later fact")
        lessons.ensure_notes(self.base, "p")
        self.assertEqual(lessons.get(self.base)["findings"], ["keep me", "later fact"])
