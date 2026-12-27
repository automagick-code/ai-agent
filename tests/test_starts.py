"""The program itself starts: main.py in a copy of the folder, as start.py runs it (12-27: a name that was missing in main.py was only found on his PC)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


class Starts(unittest.TestCase):
    def test_main(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = Path(tmp) / "app"
            for name in ("core", "web", "static", "catalog"):
                shutil.copytree(HERE / name, base / name, ignore=shutil.ignore_patterns("__pycache__"))
            for name in ("main.py", "start.py", "version.json"):
                shutil.copy2(HERE / name, base / name)
            for name in ("config", "Chats", "Projects", "logs"):
                (base / name).mkdir()
            (base / "config" / "home.json").write_text(json.dumps({"chats": str(base / "Chats"), "work": str(base / "Projects")}))      # so nothing outside of this folder is touched
            app = subprocess.Popen([sys.executable, str(base / "main.py"), "--quiet", "--restart", "--port=18799"], cwd=base, env={**os.environ, "LOCAL_AGENT_QUIET": "1", "HOME": tmp, "USERPROFILE": tmp})
            try:
                end, page = time.monotonic() + 40, ""
                while time.monotonic() < end and app.poll() is None and not page:
                    try:
                        page = urllib.request.urlopen("http://127.0.0.1:18799/", timeout=2).read().decode()
                    except OSError:
                        time.sleep(.3)
                log = (base / "logs" / "app.log").read_text(errors="replace") if (base / "logs" / "app.log").is_file() else ""
                self.assertIn("Symphony", page, log[-1500:])
                self.assertNotIn("Traceback", log)
            finally:
                app.kill()
                app.wait(10)

    def test_the_workshop_tries_again_after_a_mistake(self):
        import start
        from types import SimpleNamespace
        from unittest import mock
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base, runs = Path(tmp), []
            for d in ("core", "web"):
                (base / d).mkdir()
            (base / "main.py").write_text("x")

            def good(args):
                runs.append(args)
                return SimpleNamespace(wait=mock.Mock(side_effect=subprocess.TimeoutExpired("x", 1)), returncode=None)

            def sleep(_s):
                os.utime(base / "main.py", (time.time() + 99, time.time() + 99))
            with mock.patch.object(start, "BASE", base), mock.patch.object(start, "run", good), mock.patch.object(start.time, "sleep", sleep), mock.patch.object(start.logging, "error"):
                start.stay(SimpleNamespace(wait=lambda s: 1, returncode=1), ["--restart"])
            self.assertEqual(runs, [["--restart"]])
