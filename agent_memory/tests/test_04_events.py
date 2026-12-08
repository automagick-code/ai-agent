"""Stage 04 — events and eviction tests."""
from agent_memory import db, events
from .base import DBTestCase


class TestEventRules(DBTestCase):
    """Each rule gives the right classification."""

    def test_all_rules_have_classification(self):
        for etype, (cls, ret) in events.EVENT_RULES.items():
            self.assertIn(cls, ("transient", "task_scoped", "durable"))
            self.assertIn(ret, ("transient", "task_lived", "long_lived", "permanent"))

    def test_unknown_raises(self):
        with self.assertRaises(ValueError):
            events.log_event("bogus_type", "content")


class TestLogEvent(DBTestCase):
    """Content truncation and default summary."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task_id = tasks.add_task(self.goal_id, "T1")

    def test_default_summary_no_newline_max_200(self):
        long_content = "\n".join(f"Line {i}" for i in range(100))
        eid = events.log_event("user_message", long_content, task_id=self.task_id)
        with db.conn() as c:
            row = c.execute("SELECT summary FROM events WHERE id=?", (eid,)).fetchone()
        self.assertNotIn("\n", row["summary"])
        self.assertLessEqual(len(row["summary"]), 200)

    def test_content_truncated_to_20000(self):
        big = "x" * 30000
        eid = events.log_event("tool_call", big, task_id=self.task_id)
        with db.conn() as c:
            row = c.execute("SELECT content FROM events WHERE id=?", (eid,)).fetchone()
        self.assertLessEqual(len(row["content"]), 20000)


class TestEvictTransient(DBTestCase):
    """evict_transient keeps only keep_last newest transient events."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task_id = tasks.add_task(self.goal_id, "T1")

    def test_evict_transient_keeps_last_5(self):
        for i in range(30):
            events.log_event("command_run", f"cmd {i}", task_id=self.task_id)
        archived = events.evict_transient(self.task_id, keep_last=5)
        self.assertEqual(archived, 25)
        counts = events.event_counts(self.task_id)
        self.assertEqual(counts["total"], 30)
        self.assertEqual(counts["active"], 5)


class TestArchiveTaskEvents(DBTestCase):
    """archive_task_events leaves durable events unarchived."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task_id = tasks.add_task(self.goal_id, "T1")

    def test_durable_events_untouched(self):
        events.log_event("model_response", "resp", task_id=self.task_id)  # transient
        events.log_event("decision", "important", task_id=self.task_id)   # durable
        archived = events.archive_task_events(self.task_id)
        self.assertEqual(archived, 1)  # only the transient one archived
        counts = events.event_counts(self.task_id)
        self.assertEqual(counts["active"], 1)  # durable event remains active


class TestRecentEvents(DBTestCase):
    """recent_events hides archived by default."""

    def setUp(self):
        super().setUp()
        from agent_memory import tasks
        self.proj_id = tasks.create_project("P")
        self.goal_id = tasks.create_goal(self.proj_id, "G")
        self.task_id = tasks.add_task(self.goal_id, "T1")

    def test_hides_archived_by_default(self):
        eid = events.log_event("model_response", "resp", task_id=self.task_id)
        with db.conn() as c:
            c.execute("UPDATE events SET archived_at=? WHERE id=?",
                      (db.now(), eid))
        rows = events.recent_events(self.task_id)
        self.assertEqual(len(rows), 0)

    def test_shows_archived_with_flag(self):
        events.log_event("user_message", "msg", task_id=self.task_id)
        eid = events.log_event("model_response", "resp", task_id=self.task_id)
        with db.conn() as c:
            c.execute("UPDATE events SET archived_at=? WHERE id=?",
                      (db.now(), eid))
        rows = events.recent_events(self.task_id, include_archived=True)
        self.assertEqual(len(rows), 2)


class TestEventCounts(DBTestCase):
    """event_counts returns correct totals."""

    def test_basic_counts(self):
        counts = events.event_counts()
        self.assertIn("total", counts)
        self.assertIn("active", counts)
        self.assertIn("archived", counts)
        self.assertEqual(counts["total"], counts["active"] + counts["archived"])
