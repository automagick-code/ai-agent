"""Stage 07 — Tool layer validation and dispatch."""
import json
from agent_memory import db, tasks, memory, events
from agent_memory.tools import Ctx, dispatch, schemas, tool_contract, set_tool_enabled, is_enabled, get_mode, set_mode
from .base import DBTestCase


class TestToolValidation(DBTestCase):
    """Test error formats and validation."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")
        self.ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)

    def test_unknown_tool(self):
        r = dispatch("nonexistent", {}, self.ctx)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "unknown tool 'nonexistent'")

    def test_disabled_tool(self):
        set_tool_enabled("task_add", False)
        try:
            r = dispatch("task_add", {"title": "x"}, self.ctx)
            self.assertFalse(r["ok"])
            self.assertEqual(r["error"], "tool 'task_add' is disabled")
        finally:
            set_tool_enabled("task_add", True)

    def test_missing_required(self):
        r = dispatch("task_add", {"description": "x"}, self.ctx)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "missing required argument 'title'")

    def test_unknown_argument(self):
        r = dispatch("task_add", {"title": "x", "bogus": 1}, self.ctx)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "unknown argument 'bogus'")

    def test_not_string(self):
        r = dispatch("task_add", {"title": 123}, self.ctx)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "title must be a string")

    def test_max_length_exceeded(self):
        long_key = "x" * 82
        r = dispatch("memory_write", {"kind": "preference", "key": long_key, "value": "v",
                                       "scope": "global"}, self.ctx)
        self.assertFalse(r["ok"])
        self.assertIn("82 characters", r["error"])
        self.assertIn("maximum is 60", r["error"])


class TestTaskCompleteAdvances(DBTestCase):
    """Test task_complete advances context."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "First task")
        self.next_id = tasks.add_task(self.goal_id, "Second task")
        self.ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)

    def test_advances_ctx(self):
        r = dispatch("task_complete", {"result_summary": "Done first"}, self.ctx)
        self.assertTrue(r["ok"])
        self.assertEqual(self.ctx.task_id, self.next_id)


class TestMemoryWriteSearch(DBTestCase):
    """Test memory_write and memory_search through dispatch."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")
        self.ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)

    def test_write_and_search(self):
        r = dispatch("memory_write", {"kind": "preference", "key": "lang", "value": "python",
                                       "scope": "global"}, self.ctx)
        self.assertTrue(r["ok"])
        r = dispatch("memory_search", {"query": "python"}, self.ctx)
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["result"]["results"]), 1)


class TestNoteFailure(DBTestCase):
    """Test note_failure escalation."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")
        self.ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)

    def test_escalate_at_three(self):
        for i in range(3):
            r = dispatch("note_failure", {"note": f"fail {i}"}, self.ctx)
            self.assertTrue(r["ok"])
        self.assertEqual(r["result"]["action"], "escalate")
        self.assertEqual(r["result"]["attempts"], 3)

    def test_escalate_at_two(self):
        db.set_setting("max_attempts", "2")
        for i in range(2):
            r = dispatch("note_failure", {"note": f"fail {i}"}, self.ctx)
        self.assertEqual(r["result"]["action"], "escalate")


class TestDisabledInSchemas(DBTestCase):
    """Test disabled tools missing from schemas()."""

    def test_missing_from_schemas(self):
        set_tool_enabled("task_add", False)
        try:
            names = [s["function"]["name"] for s in schemas()]
            self.assertNotIn("task_add", names)
        finally:
            set_tool_enabled("task_add", True)


class TestToolContract(DBTestCase):
    """Test tool_contract mentions every max_length."""

    def test_mentions_max_lengths(self):
        contract = tool_contract("task_add")
        self.assertIn("120", contract)
        self.assertIn("500", contract)
        contract = tool_contract("memory_write")
        self.assertIn("60", contract)
        self.assertIn("500", contract)


class TestModeRoundTrip(DBTestCase):
    """Test mode get/set."""

    def test_round_trip(self):
        set_mode("normal")
        self.assertEqual(get_mode(), "normal")
        set_mode("advanced")
        self.assertEqual(get_mode(), "advanced")

    def test_bad_mode_raises(self):
        with self.assertRaises(ValueError):
            set_mode("invalid")
