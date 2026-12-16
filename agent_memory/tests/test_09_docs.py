"""Stage 09 — The docs stay short."""
import unittest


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
