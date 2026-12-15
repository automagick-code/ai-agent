"""SQLite database layer for agent_memory — stdlib only."""
import os
import sqlite3
from contextlib import contextmanager

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_DB_PATH = os.path.join(_PACKAGE_DIR, "data", "memory.db")


def _fts5_available(db: sqlite3.Connection) -> bool:
    """Check if FTS5 extension is available."""
    try:
        db.execute("CREATE VIRTUAL TABLE temp.t USING fts5(x)")
        db.execute("DROP TABLE IF EXISTS temp.t")
        return True
    except Exception:
        return False


def _add_fts(db: sqlite3.Connection) -> None:
    """Create FTS5 virtual table for memories if available."""
    if _fts5_available(db):
        db.executescript("""
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
                USING fts5(key, value, content='memories', content_rowid='id');

            CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories
                BEGIN
                    INSERT OR REPLACE INTO memories_fts(rowid, key, value)
                    VALUES (new.id, new.key, new.value);
                END;

            CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories
                BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, key, value)
                    VALUES ('delete', old.id, old.key, old.value);
                END;

            CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories
                BEGIN
                    INSERT OR REPLACE INTO memories_fts(rowid, key, value)
                    VALUES (new.id, new.key, new.value);
                END;
        """)


# Module-level: True if FTS5 extension is available.
HAS_FTS5 = _fts5_available(sqlite3.connect(":memory:"))


def set_path(path: str) -> None:
    """Change the database file path."""
    global _DB_PATH
    _DB_PATH = path


@contextmanager
def conn():
    """Open a sqlite3 connection with row_factory and foreign_keys enabled.

    Commits on success, rolls back on error, always closes.
    Creates parent directory if needed.
    """
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    c = sqlite3.connect(_DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def now() -> str:
    """Return current UTC time as ISO text ending in Z."""
    import datetime
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_schema() -> None:
    """Create all tables idempotently. Sets schema_version on success."""
    with conn() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS schema_version (version INTEGER);

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY,
                name TEXT,
                root_path TEXT,
                created_at TEXT,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY,
                project_id INTEGER REFERENCES projects(id),
                title TEXT,
                description TEXT,
                status TEXT DEFAULT 'created',
                created_at TEXT,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY,
                goal_id INTEGER REFERENCES goals(id),
                parent_id INTEGER REFERENCES tasks(id),
                title TEXT,
                description TEXT,
                status TEXT DEFAULT 'created',
                priority INTEGER DEFAULT 0,
                acceptance_criteria TEXT,
                result_summary TEXT,
                attempts INTEGER DEFAULT 0,
                created_at TEXT,
                updated_at TEXT,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY,
                kind TEXT,
                key TEXT,
                value TEXT,
                scope TEXT,
                project_id INTEGER REFERENCES projects(id),
                goal_id INTEGER REFERENCES goals(id),
                task_id INTEGER REFERENCES tasks(id),
                confidence REAL DEFAULT 0.8,
                source TEXT,
                evidence TEXT,
                status TEXT DEFAULT 'active',
                supersedes INTEGER REFERENCES memories(id),
                retention_class TEXT,
                last_accessed_at TEXT,
                archived_at TEXT,
                expires_at TEXT,
                created_at TEXT,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY,
                project_id INTEGER REFERENCES projects(id),
                goal_id INTEGER REFERENCES goals(id),
                task_id INTEGER REFERENCES tasks(id),
                event_type TEXT,
                classification TEXT,
                content TEXT,
                summary TEXT,
                retention_class TEXT,
                archived_at TEXT,
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS continuations (
                id INTEGER PRIMARY KEY,
                task_id INTEGER REFERENCES tasks(id),
                goal_id INTEGER REFERENCES goals(id),
                objective TEXT,
                completed TEXT,
                important_files TEXT,
                next_action TEXT,
                constraints TEXT,
                open_questions TEXT,
                created_at TEXT
            );

            -- one row only (older versions added one at every start)
            DELETE FROM schema_version WHERE rowid > (SELECT min(rowid) FROM schema_version);
            INSERT INTO schema_version (version) SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM schema_version);
        """)
        # Databases made before continuations had a goal_id column.
        if "goal_id" not in [r[1] for r in db.execute("PRAGMA table_info(continuations)")]:
            db.execute("ALTER TABLE continuations ADD COLUMN goal_id INTEGER")
        have = [r[1] for r in db.execute("PRAGMA table_info(memories)")]
        for column in ("keywords", "tool"):      # added later; old databases keep their rows
            if column not in have:
                db.execute(f"ALTER TABLE memories ADD COLUMN {column} TEXT")
        if "clashes" not in have:                # the item this one disagrees with
            db.execute("ALTER TABLE memories ADD COLUMN clashes INTEGER")
        # FTS5 setup must happen inside the connection
        _add_fts(db)


def get_setting(key: str, default=None):
    """Get a settings value by key. Returns default if key is missing."""
    with conn() as db:
        row = db.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    """Store a text setting value."""
    with conn() as db:
        db.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )
