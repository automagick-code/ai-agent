"""Stage 03 — durable memory tests."""
from agent_memory import db, memory
from .base import DBTestCase


class TestMemoryWrite(DBTestCase):
    """create → duplicate → superseded lifecycle."""

    def setUp(self):
        super().setUp()
        self.pid = db.get_setting("test_project", None) or 1
        # We need a real project_id for scope validation, so create one inline
        from agent_memory import tasks
        self.proj_id = tasks.create_project("TestProject")

    def test_create_duplicate_superseded(self):
        r1 = memory.memory_write("project_fact", "env", "v1", scope="project",
                                 project_id=self.proj_id)
        self.assertEqual(r1["action"], "created")

        # Same key, same value → duplicate
        r2 = memory.memory_write("project_fact", "env", "v1", scope="project",
                                 project_id=self.proj_id)
        self.assertEqual(r2["action"], "duplicate")

        # Same key, different value → superseded
        r3 = memory.memory_write("project_fact", "env", "v2", scope="project",
                                 project_id=self.proj_id)
        self.assertEqual(r3["action"], "superseded")

        # Old row still exists with status 'superseded'
        old = db.get_setting("_check")  # not relevant, check directly
        with db.conn() as c:
            rows = c.execute(
                "SELECT id, status FROM memories WHERE key='env'"
            ).fetchall()
        self.assertEqual(len(rows), 2)
        statuses = {r["status"] for r in rows}
        self.assertIn("superseded", statuses)


class TestScopeOverride(DBTestCase):
    """Task-scope memory overrides project-scope with same key."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task1 = tasks.add_task(self.goal_id, "T1")
        self.task2 = tasks.add_task(self.goal_id, "T2")

    def test_task_overrides_project(self):
        memory.memory_write("preference", "color", "blue", scope="project",
                            project_id=self.proj_id)
        memory.memory_write("preference", "color", "red", scope="task",
                            task_id=self.task1)
        ctx = memory.memory_for_context(task_id=self.task1)
        self.assertEqual(ctx[0]["value"], "red")

    def test_taskA_not_returned_for_taskB(self):
        memory.memory_write("preference", "color", "red", scope="task",
                            task_id=self.task1)
        ctx = memory.memory_for_context(task_id=self.task2)
        self.assertEqual(ctx, [])


class TestExpiryAndArchive(DBTestCase):
    """Expired and archived memories are not returned."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")

    def test_expired_not_returned(self):
        past = "2020-01-01T00:00:00Z"
        memory.memory_write("project_fact", "old", "gone", scope="project",
                            project_id=self.proj_id, expires_at=past)
        ctx = memory.memory_for_context(project_id=self.proj_id)
        self.assertEqual(ctx, [])

    def test_archived_not_returned(self):
        r = memory.memory_write("project_fact", "arch", "data", scope="project",
                                project_id=self.proj_id)
        memory.memory_archive(r["id"])
        ctx = memory.memory_for_context(project_id=self.proj_id)
        self.assertEqual(ctx, [])


class TestSearch(DBTestCase):
    """Search finds by word in value."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")

    def test_search_by_word(self):
        memory.memory_write("project_fact", "note", "the quick brown fox", scope="project",
                            project_id=self.proj_id)
        results = memory.memory_search("brown", project_id=self.proj_id)
        self.assertEqual(len(results), 1)

    def test_invalid_kind_raises(self):
        with self.assertRaises(ValueError):
            memory.memory_write("bogus", "k", "v")

    def test_missing_scope_id_raises(self):
        with self.assertRaises(ValueError):
            memory.memory_write("project_fact", "k", "v", scope="project")


class TestMaxItems(DBTestCase):
    """max_items limit is honored."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        for i in range(10):
            memory.memory_write("project_fact", f"key_{i}", f"value_{i}", scope="project",
                                project_id=self.proj_id)

    def test_max_items_honored(self):
        ctx = memory.memory_for_context(project_id=self.proj_id, max_items=3)
        self.assertLessEqual(len(ctx), 3)
