"""core/selfcheck.py: one broken part is named, the others go on, nothing of his gets into the report."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import appdb, selfcheck


class Check(unittest.TestCase):
    def test_a_broken_part_is_named(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        (base / "config").mkdir()
        appdb.open_db(base)
        app = SimpleNamespace(base=base, settings=SimpleNamespace(load=dict), get_scan=lambda: {"models": [1, 2]}, server=SimpleNamespace(status=lambda: {"state": "idle"}))

        def which(app, req):
            raise ValueError("Which one?")
        with mock.patch.object(selfcheck, "MOST", 5):
            got = selfcheck.run(app, {("GET", "/api/a"): lambda a, r: {}, ("GET", "/api/b"): which, ("GET", "/api/c"): lambda a, r: {}[1] if 0 else [][1], ("POST", "/api/d"): lambda a, r: 1 / 0, ("GET", "/api/hf/x"): lambda a, r: 1 / 0})
        rows = {r["part"]: r for r in got["rows"]}
        self.assertEqual((rows["Database"]["how"], rows["Models"]["what"], rows["Listening"]["how"], rows["Pages"]["how"]), ("ok", "2 models; now: idle", "not here", "WRONG"))
        self.assertIn("/api/c: IndexError", rows["Pages"]["what"])
        self.assertNotIn("/api/b", rows["Pages"]["what"])
        self.assertNotIn("/api/d", rows["Pages"]["what"])
        self.assertFalse(got["running"])


if __name__ == "__main__":
    unittest.main()
