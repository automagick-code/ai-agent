"""Stage 02 — task tree tests."""
from agent_memory import db, tasks
from .base import DBTestCase


class TestTaskTree(DBTestCase):
    """Build a project with goals and nested tasks; test the full lifecycle."""

    def setUp(self):
        super().setUp()
        self.project_id = tasks.create_project("TestProject")
        self.goal_id = tasks.create_goal(self.project_id, "TestGoal")
        # 4 top-level tasks
        self.t1 = tasks.add_task(self.goal_id, "Task 1", priority=1)
        self.t2 = tasks.add_task(self.goal_id, "Task 2", priority=2)
        self.t3 = tasks.add_task(self.goal_id, "Task 3", priority=3)
        self.t4 = tasks.add_task(self.goal_id, "Task 4", priority=0)
        # 2 subtasks under task 4
        self.t4a = tasks.add_task(self.goal_id, "Task 4A", parent_id=self.t4, priority=1)
        self.t4b = tasks.add_task(self.goal_id, "Task 4B", parent_id=self.t4, priority=2)

    def test_one_active_after_two_sets(self):
        """Only one task active after two set_active calls."""
        tasks.set_active(self.t1)
        self.assertEqual(tasks.get_task(self.t1)["status"], "active")
        tasks.set_active(self.t2)
        self.assertEqual(tasks.get_task(self.t1)["status"], "created")
        self.assertEqual(tasks.get_task(self.t2)["status"], "active")

    def test_breadcrumb_has_all_lines(self):
        """Breadcrumb for a subtask has Goal, Task, and Active subtask lines."""
        bc = tasks.breadcrumb(self.t4a)
        lines = bc.split("\n")
        self.assertTrue(any(l.startswith("Goal:") for l in lines))
        self.assertTrue(any(l.startswith("Task: Task 4") for l in lines))
        self.assertTrue(any(l.startswith("Active subtask:") for l in lines))

    def test_auto_complete_parent(self):
        """Completing both subtasks auto-completes the parent."""
        tasks.complete_and_advance(self.t4a, "done A")
        tasks.complete_and_advance(self.t4b, "done B")
        self.assertEqual(tasks.get_task(self.t4)["status"], "done")

    def test_complete_and_advance_returns_next(self):
        """complete_and_advance returns the next leaf; None when all done."""
        # Activate t1 first
        tasks.set_active(self.t1)
        result = tasks.complete_and_advance(self.t1, "finished")
        self.assertIsNotNone(result)
        self.assertEqual(result["title"], "Task 3")  # priority desc: t3(3), t2(2), t4(0)

    def test_complete_all_returns_none(self):
        """When all tasks are done, complete_and_advance returns None."""
        tasks.set_active(self.t1)
        tasks.complete_and_advance(self.t1, "x")
        # Continue completing until all done
        while True:
            nxt = tasks.get_active(self.goal_id)
            if not nxt:
                break
            tasks.complete_and_advance(nxt["id"], "done")
        result = tasks.complete_and_advance(self.t3, "last")
        self.assertIsNone(result)

    def test_empty_summary_raises(self):
        """Empty summary raises ValueError."""
        with self.assertRaises(ValueError):
            tasks.complete_and_advance(self.t1, "")

    def test_active_done_raises(self):
        """set_active on a done task raises ValueError."""
        tasks.set_status(self.t1, "done")
        with self.assertRaises(ValueError):
            tasks.set_active(self.t1)

    def test_bump_attempts(self):
        """bump_attempts returns 1, 2, 3."""
        self.assertEqual(tasks.bump_attempts(self.t1), 1)
        self.assertEqual(tasks.bump_attempts(self.t1), 2)
        self.assertEqual(tasks.bump_attempts(self.t1), 3)

    def test_list_children(self):
        """list_children returns subtasks ordered by priority desc."""
        children = tasks.list_children(self.t4)
        self.assertEqual(len(children), 2)
        self.assertEqual(children[0]["title"], "Task 4B")  # priority 2 first
        self.assertEqual(children[1]["title"], "Task 4A")  # priority 1 second
