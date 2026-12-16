"""Memory records, finding them, and what happens to the context (roadmap M2 to M4)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, closing, context_budget, goals, items, lastsent, longmode, memo, projects
from agent_memory import db, memory
from web.api_edit import _view


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def job(self, project="App", chat="c"):
        job = goals.open_for(self.base, chat)
        job.project_id = projects.find_or_make(project)
        job.request = "work"
        job.start("work")
        return job

    def save(self, job, text, **extra):
        out = items.apply(self.base, dict({"op": "add", "type": "fact", "text": text}, **extra), job.goal_id)
        return int(out.split("#")[1].split(".")[0].split()[0]), out


class Records(Base):
    def test_full_record(self):
        number, _ = self.save(self.job(), "build with make all", type="command", sure="low",
                              keywords="build", source="user", evidence="they said so")
        row = memory.memory_get(number)
        self.assertEqual((row["kind"], row["confidence"], row["source"], row["evidence"]),
                         ("command", 0.4, "user", "they said so"))
        self.assertIn("(unsure)", items.line(row))

    def test_replacing_task_only_temporary_and_duplicate(self):
        job = self.job()
        job.plan(["a", "b"])
        old, _ = self.save(job, "the project root is C:/old")
        new, _ = self.save(job, "the project root is C:/new", replaces=old)
        self.assertEqual((memory.memory_get(old)["status"], memory.memory_get(new)["supersedes"]), ("superseded", old))
        _only, out = self.save(job, "for now the root is D:/tmp", replaces=new, keep="task")
        self.assertIn("stays", out)
        self.assertEqual(memory.memory_get(new)["status"], "active")
        same, out = self.save(job, "The project root is C:/new.")
        self.assertEqual((same, out.split()[0]), (new, "Already"))
        temp, _ = self.save(job, "use verbose logging while debugging", days=1)
        with db.conn() as c:
            c.execute("UPDATE memories SET expires_at='2000-01-01T00:00:00Z' WHERE id=?", (temp,))
        memo.open_db(self.base)
        self.assertEqual(memory.memory_get(temp)["status"], "expired")

    def test_disagreement_is_shown_until_one_is_dropped(self):
        job = self.job()
        first, _ = self.save(job, "tests run with pytest")
        out = items.apply(self.base, {"op": "add", "type": "fact", "text": "tests run with unittest"}, job.goal_id)
        self.assertIn(f"NOT saved yet. Already there about the same thing:\n#{first}", out)
        third, _ = self.save(job, "the tests are started by run_tests.py", clashes=first)
        self.assertEqual(len(items.conflicts(job.project_id)), 1)
        self.assertIn(f"disagrees with #{first}", str(_view(type("App", (), {"base": self.base}))))
        items.apply(self.base, {"op": "drop", "id": third})
        self.assertEqual(items.conflicts(job.project_id), [])


class Finding(Base):
    def test_search_ranks_this_project_first_and_skips_others(self):
        here, other = self.job("Alpha"), self.job("Beta", "d")
        self.save(other, "beta downloader lives in get.py")
        self.save(other, "downloads must resume", keep="always")
        self.save(here, "alpha downloader lives in fetch.py", keywords="download resume")
        found = items.apply(self.base, {"op": "search", "text": "where is the downloading code"}, here.goal_id)
        self.assertIn("fetch.py", found.splitlines()[0])
        self.assertIn("downloads must resume", found)
        self.assertNotIn("get.py", found.split("From other projects")[0])      # others come last, with their name
        self.assertIn("get.py [project Beta]", found)

    def test_search_reaches_finished_task_notes(self):
        job = self.job()
        job.plan(["a", "b"])
        self.save(job, "the parser breaks on empty headers", type="error")
        job.finish("done")
        out = items.apply(self.base, {"op": "search", "text": "parser headers"}, job.goal_id)
        self.assertIn("empty headers", out)


class Context(Base):
    def chat(self):
        def turn(i, name, result):
            return [{"role": "assistant", "content": "", "tool_calls": [{"id": str(i), "type": "function",
                     "function": {"name": name, "arguments": "{}"}}]},
                    {"role": "tool", "tool_call_id": str(i), "content": result}]
        messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "job"}]
        for i, (name, result) in enumerate([("run_command", "exit code 1\n" + "e" * 4000),
                                            ("read_file", "r" * 4000), ("run_command", "exit code 0\n" + "o" * 4000),
                                            ("x", "n"), ("x", "n"), ("x", "n")]):
            messages += turn(i, name, result)
        return messages

    def test_failed_tries_leave_first_then_reads_then_output(self):
        full = context_budget.estimate(self.chat(), [])
        for ctx_tokens, gone in ((int((full - 900) / 0.25), [1, 0, 0]), (int((full - 2200) / 0.25), [1, 1, 0])):
            out = [m for m in context_budget.fit(self.chat(), [], ctx_tokens, start=0.25, keep=0.25) if m["role"] == "tool"]
            self.assertEqual([int("removed" in m["content"]) for m in out[:3]], gone)

    def test_older_chat_becomes_memories_once(self):
        job = self.job()
        asked = []
        job.ctx = 1000
        job.ask = lambda q, s: asked.append(q) or {"items": [{"type": "decision", "text": "ship as a zip file",
                                                              "keywords": "release", "keep": "project"}]}
        messages = [{"role": "user", "content": "we will ship it as a zip file " * 10}]
        messages += [{"role": "assistant", "content": "ok " * 600}] * 7
        closing.before_cut(job, messages, [])
        closing.before_cut(job, messages, [])
        self.assertEqual(len(asked), 1)
        self.assertIn("ship as a zip", items.apply(self.base, {"op": "search", "text": "release zip"}, job.goal_id))

    def test_sizes_are_listed(self):
        lastsent.save({"messages": [{"role": "user", "content": "hi\n__NOTE__ [app note] " + "m" * 300}]})
        self.assertIn("memory note 1", lastsent.text())


class SpecScenario(Base):
    """memorymanagement.txt section 18, with a pretend model."""

    def test_downloader(self):
        job = goals.open_for(self.base, "c")
        job.request = "Build a GGUF downloader: plan the tasks"
        job.project_id = projects.find_or_make("Downloader")
        job.start(job.request)
        job.ctx = 20000                       # 50 outputs pass the 70% cut point, so a cut happens
        specs, run, fit = longmode.wrap(job, [], lambda n, a: "OUT-" + a["command"] + " " + "x" * 2000,
                                        lambda m, s: m)
        script = [("make_tasks", {"tasks": ["Design CLI", "Download", "Validate", "Resume"]}),
                  ("finish_task", {"finding": "CLI designed"}), ("split_task", {"steps": ["Fix resume bug", "Test"]})]
        script += [("run_command", {"command": f"c{i}"}) for i in range(50)]
        script += [("memory", {"op": "add", "type": "fact", "text": "entry point is downloader.py"}),
                   ("finish_task", {"finding": "Fixed: missing Range header"}), None]
        sent = []

        def turn(port, body, calls):
            sent.append(json.dumps(body["messages"]))
            step = script[len(sent) - 1] if len(sent) <= len(script) else None
            if step:
                calls[0] = {"id": str(len(sent)), "name": step[0], "arguments": json.dumps(step[1])}
            else:
                yield {"type": "content", "text": "ok"}

        def tool(name, args):
            return items.apply(self.base, args, job.goal_id) if name == "memory" else run(name, args)

        with mock.patch.object(agent_loop, "_turn", turn):
            list(agent_loop.run(1, [{"role": "system", "content": "s"}, {"role": "user", "content": job.request}],
                                specs, tool, fit=fit, rebuild=True))
        last, rows = sent[-1], {t["title"]: t["status"] for t in job.rows()}
        self.assertIn("Build a GGUF downloader", last)
        self.assertEqual((rows["Fix resume bug"], rows["Test"], rows["Download"]), ("done", "active", "created"))
        self.assertIn("entry point is downloader.py", last)
        self.assertNotIn("OUT-c10 " + "x" * 700, last)                  # the finished subtask's output left
        with db.conn() as c:
            self.assertGreater(c.execute("SELECT COUNT(*) FROM events WHERE archived_at IS NOT NULL").fetchone()[0], 40)
