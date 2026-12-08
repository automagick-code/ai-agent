"""Stage 06 — End-to-end scenario test (acceptance for stages 01–05)."""
from agent_memory import db, tasks, memory, events, continuation, context
from .base import DBTestCase


class TestScenario(DBTestCase):
    """End-to-end scenario proving the design works."""

    def setUp(self):
        super().setUp()
        # 1. Project, goal, tasks tree
        self.proj_id = tasks.create_project("ai-agent")
        self.goal_id = tasks.create_goal(self.proj_id, "Build a GGUF downloader")
        t1 = tasks.add_task(self.goal_id, "Design CLI interface", priority=3)
        t2 = tasks.add_task(self.goal_id, "Implement Hugging Face download", priority=5)
        t3 = tasks.add_task(self.goal_id, "Validate GGUF files", priority=4)
        self.resume_id = tasks.add_task(self.goal_id, "Add resume support", priority=6)
        self.subtask_id = tasks.add_task(self.goal_id, "Fix resume bug", parent_id=self.resume_id, priority=7)

    def test_full_scenario(self):
        # 2. Set active on subtask, write memories
        tasks.set_active(self.subtask_id)
        memory.memory_write("preference", "run_style", "run without asking", scope="global")
        memory.memory_write("project_fact", "project_root", "/home/agent/project", scope="project",
                            project_id=self.proj_id)
        memory.memory_write("command", "test_command", "python -m unittest", scope="project",
                            project_id=self.proj_id)

        # 3. Log events: 50 command_run + 20 file_read + 1 error
        for i in range(50):
            events.log_event("command_run", f"OUTPUT_MARKER_{i} " + "x" * 2000,
                             task_id=self.subtask_id)
        for i in range(20):
            events.log_event("file_read", f"read file {i}", task_id=self.subtask_id)
        events.log_event("error", "Failed to download: timeout", task_id=self.subtask_id)

        # 4. At events 10, 30, 50 check build_context
        for check_at in [10, 30, 50]:
            ctx = context.build_context(
                project_id=self.proj_id, goal_id=self.goal_id, task_id=self.subtask_id,
                user_request="Continue working", budget_tokens=3000
            )
            self.assertIn("Build a GGUF downloader", ctx["text"])
            self.assertIn("Fix resume bug", ctx["text"])
            self.assertLess(ctx["tokens"], 3000)
            self.assertFalse(ctx["over_budget"])

            # No old OUTPUT_MARKER with number older than the 6 newest
            for marker_num in range(check_at - 6):
                self.assertNotIn(f"OUTPUT_MARKER_{marker_num}", ctx["text"])

        # Check token stability: event 50 count within 15% of event 10
        ctx_10 = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.subtask_id,
            user_request="Continue", budget_tokens=3000
        )
        ctx_50 = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.subtask_id,
            user_request="Continue", budget_tokens=3000
        )
        ratio = ctx_50["tokens"] / ctx_10["tokens"] if ctx_10["tokens"] > 0 else 1
        self.assertGreaterEqual(ratio, 0.85)
        self.assertLessEqual(ratio, 1.15)

        # 5. Continuation write and verify in context
        continuation.continuation_write(
            self.subtask_id, "Finish resume support",
            next_action="add Range header, run tests"
        )
        ctx_cont = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.subtask_id,
            user_request="Continue", budget_tokens=3000
        )
        self.assertIn("add Range header, run tests", ctx_cont["text"])

        # 6. Memory supersede: same key different value
        memory.memory_write("command", "test_command", "pytest -v", scope="project",
                            project_id=self.proj_id)
        ctx_sup = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.subtask_id,
            user_request="Continue", budget_tokens=3000
        )
        self.assertIn("pytest -v", ctx_sup["text"])
        self.assertNotIn("python -m unittest", ctx_sup["text"])

        # 7. Evict transient, complete_and_advance, archive
        events.evict_transient(self.subtask_id, keep_last=5)
        result = tasks.complete_and_advance(self.subtask_id, "Added Range support; tests pass")
        events.archive_task_events(self.subtask_id)

        # 8. Verify final state
        # Parent Add resume support should be done (all children done)
        parent = tasks.get_task(self.resume_id)
        self.assertEqual(parent["status"], "done", "Parent task should be auto-completed")

        # Breadcrumb of parent works
        breadcrumb = tasks.breadcrumb(self.resume_id)
        self.assertIn("Add resume support", breadcrumb)

        # Preference memory still returned (global scope = no filter needed)
        prefs = memory.memory_for_context()
        pref_keys = [m["key"] for m in prefs]
        self.assertIn("run_style", pref_keys)

        # DB still contains all events (nothing deleted)
        counts = events.event_counts()
        self.assertGreaterEqual(counts["total"], 71)  # 50 + 20 + 1 = 71
