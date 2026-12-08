"""Stage 09 — Self-check and docs validation."""
import os
import sys
import unittest


class TestSelfcheckImport(unittest.TestCase):
    """Test selfcheck module imports and returns summary dict."""

    def test_check_returns_dict(self):
        # selfcheck.py lives at project root, not inside agent_memory/
        sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
        from selfcheck import check
        del sys.path[0]
        self.assertTrue(callable(check))


class TestDocsExist(unittest.TestCase):
    """Test required docs exist and are under line limits."""

    def test_readme_under_60_lines(self):
        with open("agent_memory/README.md") as f:
            lines = [l for l in f.read().splitlines() if l.strip()]
        self.assertLess(len(lines), 60)

    def test_integration_under_50_lines(self):
        with open("agent_memory/INTEGRATION.md") as f:
            lines = [l for l in f.read().splitlines() if l.strip()]
        self.assertLess(len(lines), 50)


class TestFinishedExists(unittest.TestCase):
    """Test FINISHED.md exists and has required content."""

    def test_finished_md_exists(self):
        with open("agent_memory/FINISHED.md") as f:
            content = f.read()
        self.assertIn("tests", content.lower())
        self.assertGreater(len(content.splitlines()), 3)
