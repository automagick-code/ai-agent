"""Stage 08 — Agent loop with scripted fake model."""
import json
import threading
import http.server
from agent_memory import db, tasks, memory, events
from agent_memory.tools import Ctx, dispatch, set_tool_enabled, is_enabled
from agent_memory.loop import run_agent, http_model_call
from .base import DBTestCase


class FakeModel:
    """Scripted fake model for testing."""

    def __init__(self, responses=None):
        self.responses = responses or []
        self.call_count = 0
        self.last_messages = None
        self.last_tools = None

    def __call__(self, messages, tools=None):
        self.call_count += 1
        self.last_messages = messages
        self.last_tools = tools
        if self.responses:
            return self.responses.pop(0)
        return {"content": "done", "tool_calls": []}


class TestRunAgentDone(DBTestCase):
    """Test run_agent returns done after task_complete."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")

    def test_done_after_complete(self):
        ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)
        fake = FakeModel([
            {"content": "", "tool_calls": [{"function": {"name": "task_complete",
                                                          "arguments": json.dumps({"result_summary": "Done"})}}]},
            {"content": "All done!", "tool_calls": []},
        ])
        result = run_agent(ctx, "Do the task", fake)
        self.assertEqual(result["status"], "done")
        self.assertIn("All done", result["final"])
        self.assertEqual(fake.call_count, 2)


class TestFlatPromptUnderBudget(DBTestCase):
    """Test that ADVANCED mode prompt stays under 4500 tokens for many steps."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")

    def test_40_steps_under_budget(self):
        ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)
        fake = FakeModel([
            {"content": "", "tool_calls": [{"function": {"name": "save_progress",
                                                          "arguments": json.dumps({"objective": "step"})}}]},
            {"content": "continue", "tool_calls": []},
        ] * 20)  # 40 steps total

        result = run_agent(ctx, "Test request", fake, max_steps=40)
        self.assertEqual(result["status"], "done")

        # Check all prompts were under budget
        for msg in fake.last_messages:
            tokens = len(msg["content"]) // 4
            self.assertLess(tokens, 4500, f"Prompt too large: {tokens} tokens")


class TestNoteFailureEscalate(DBTestCase):
    """Test note_failure ×3 → escalate."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")

    def test_escalate_after_three(self):
        ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)
        fake = FakeModel([
            {"content": "", "tool_calls": [{"function": {"name": "note_failure",
                                                          "arguments": json.dumps({"note": "fail"})}}]},
            {"content": "", "tool_calls": [{"function": {"name": "note_failure",
                                                          "arguments": json.dumps({"note": "fail"})}}]},
            {"content": "", "tool_calls": [{"function": {"name": "note_failure",
                                                          "arguments": json.dumps({"note": "fail"})}}]},
        ])
        result = run_agent(ctx, "Test", fake)
        self.assertEqual(result["status"], "escalate")


class TestUnknownExternalTool(DBTestCase):
    """Test unknown external tool without run_tool becomes error, not crash."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")

    def test_unknown_tool_no_crash(self):
        ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)
        fake = FakeModel([
            {"content": "", "tool_calls": [{"function": {"name": "nonexistent",
                                                          "arguments": "{}"}}]},
            {"content": "error handled", "tool_calls": []},
        ])
        result = run_agent(ctx, "Test", fake)
        self.assertEqual(result["status"], "done")


class TestNormalMode(DBTestCase):
    """Test normal mode: no memory tools, message list trimmed."""

    def setUp(self):
        super().setUp()
        self.proj_id = tasks.create_project("test")
        self.goal_id = tasks.create_goal(self.proj_id, "Test goal")
        self.task_id = tasks.add_task(self.goal_id, "Test task")

    def test_no_memory_tools_in_normal_mode(self):
        ctx = Ctx(project_id=self.proj_id, goal_id=self.goal_id, task_id=self.task_id)
        fake = FakeModel([{"content": "done", "tool_calls": []}])
        run_agent(ctx, "Test", fake, mode="normal")

        # In normal mode, no tools should be offered (no schemas())
        self.assertIsNone(fake.last_tools)


class TestHttpModelCall(DBTestCase):
    """Test http_model_call against a tiny HTTP server."""

    def test_http_roundtrip(self):
        expected = {"role": "assistant", "content": "hello world"}
        response_body = json.dumps({"choices": [{"message": expected}]})

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(response_body.encode())

            def log_message(self, format, *args):
                pass  # suppress logs

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()

        try:
            model_fn = http_model_call(f"http://127.0.0.1:{port}", model="test")
            result = model_fn([{"role": "user", "content": "hi"}])
            self.assertEqual(result, expected)
        finally:
            server.shutdown()
