"""Stage 05 — continuation records and context builder."""
from agent_memory import context, tasks, memory, events, continuation
from .base import DBTestCase


class TestEstimateTokens(DBTestCase):
    """estimate_tokens uses len(text)//4 + 1."""

    def test_empty(self):
        self.assertEqual(context.estimate_tokens(""), 1)

    def test_20_chars(self):
        # 20 // 4 + 1 = 6
        self.assertEqual(context.estimate_tokens("x" * 20), 6)


class TestContextHeaders(DBTestCase):
    """Output has headers in the right order."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task_id = tasks.add_task(self.goal_id, "T1")

    def test_headers_in_order(self):
        tasks.set_active(self.task_id)
        ctx = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id,
            user_request="Do the thing"
        )
        text = ctx["text"]
        order = []
        for header in ["=== GOAL PATH ===", "=== ACTIVE TASK ===", "=== USER REQUEST ==="]:
            pos = text.find(header)
            self.assertGreater(pos, -1, f"{header} missing from output")
            order.append(pos)
        self.assertEqual(order, sorted(order), "Headers not in expected order")

    def test_breadcrumb_and_title_appear(self):
        ctx = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id,
            user_request="Test"
        )
        self.assertIn("G", ctx["text"])  # goal title
        self.assertIn("T1", ctx["text"])  # task title

    def test_continuation_next_action_appears(self):
        continuation.continuation_write(
            self.task_id, "Build something", next_action="Fix the bug"
        )
        ctx = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id,
            user_request="Continue"
        )
        self.assertIn("Fix the bug", ctx["text"])


class TestContextBudget(DBTestCase):
    """Budget enforcement keeps within limits."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task_id = tasks.add_task(self.goal_id, "T1")

    def test_200_large_events_stay_under_budget(self):
        for i in range(200):
            events.log_event("tool_call", "x" * 5000, task_id=self.task_id)
        ctx = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id,
            user_request="Test", budget_tokens=3000
        )
        self.assertLess(ctx["tokens"], 3000)
        # No raw 5000-char content should appear
        self.assertNotIn("x" * 100, ctx["text"])

    def test_tiny_budget_keeps_required_sections(self):
        tasks.set_active(self.task_id)
        ctx = context.build_context(
            project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id,
            user_request="Tiny", budget_tokens=300
        )
        self.assertIn("=== GOAL PATH ===", ctx["text"])
        self.assertIn("=== ACTIVE TASK ===", ctx["text"])
        self.assertIn("=== USER REQUEST ===", ctx["text"])


class TestContinuationFallback(DBTestCase):
    """continuation_latest falls back to parent task."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task_id = tasks.add_task(self.goal_id, "T1")
        # Write continuation at goal level only
        continuation.continuation_write(
            self.goal_id, "Goal objective", next_action="From parent"
        )

    def test_falls_back_to_parent(self):
        result = continuation.continuation_latest(self.task_id)
        self.assertIsNotNone(result)
        self.assertEqual(result["next_action"], "From parent")
