"""Base class for database tests — temp DB per test."""
import os
import tempfile
import unittest

from agent_memory import db


class DBTestCase(unittest.TestCase):
    """Each test gets a fresh temporary database."""

    def setUp(self):
        super().setUp()
        self._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        db.set_path(os.path.join(self._tmpdir.name, "memory.db"))
        db.init_schema()

    def tearDown(self):
        self._tmpdir.cleanup()
        super().tearDown()
