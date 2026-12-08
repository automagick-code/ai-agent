"""Stage 01 — database layer tests."""
import sqlite3

from agent_memory import db
from .base import DBTestCase


class TestInitSchema(DBTestCase):
    """init_schema is idempotent and creates all tables."""

    def test_double_init(self):
        """Calling init_schema twice does not raise."""
        db.init_schema()  # second call from setUp already ran first

    def test_all_tables_exist(self):
        """Every required table is present after init_schema."""
        with db.conn() as c:
            tables = {
                row["name"]
                for row in c.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        expected = {
            "schema_version", "settings", "projects", "goals",
            "tasks", "memories", "events", "continuations",
        }
        self.assertTrue(expected.issubset(tables), f"Missing: {expected - tables}")


class TestSettings(DBTestCase):
    """get_setting / set_setting round-trip."""

    def test_round_trip(self):
        db.set_setting("my_key", "hello")
        self.assertEqual(db.get_setting("my_key"), "hello")

    def test_missing_returns_default(self):
        self.assertIsNone(db.get_setting("no_such_key"))
        self.assertEqual(db.get_setting("x", "fallback"), "fallback")


class TestConnRollback(DBTestCase):
    """An exception inside conn() rolls back."""

    def test_rollback_on_error(self):
        with db.conn() as c:
            c.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)",
                ("rollback_test", "value"),
            )
        # Value exists after commit
        self.assertEqual(db.get_setting("rollback_test"), "value")

        try:
            with db.conn() as c:
                c.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?)",
                    ("will_fail", "value2"),
                )
                raise RuntimeError("forced error")
        except RuntimeError:
            pass
        # Rolled back — key should not exist
        self.assertIsNone(db.get_setting("will_fail"))


class TestNow(DBTestCase):
    """now() returns UTC ISO text ending in Z."""

    def test_ends_with_z(self):
        val = db.now()
        self.assertTrue(val.endswith("Z"), f"Expected 'Z' suffix, got: {val}")


class TestFTS5(DBTestCase):
    """HAS_FTS5 is a boolean — print it, never fail on either value."""

    def test_has_fts5_is_bool(self):
        result = db.HAS_FTS5
        self.assertIsInstance(result, bool)
        print(f"  FTS5 available: {result}")
