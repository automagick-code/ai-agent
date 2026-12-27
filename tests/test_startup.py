"""The app must load the way main.py loads it: a fresh Python with no path set by hand."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


class LaunchTests(unittest.TestCase):
    def test_every_module_loads_on_its_own(self):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        names = [f"{folder}.{p.stem}" for folder in ("core",) for p in sorted((BASE / folder).glob("*.py"))
                 if p.stem != "__init__"]
        for name in ["web.server", *names]:
            # -I and only BASE on the path: what main.py has on the portable Windows Python
            code = f"import sys; sys.path.insert(0, {str(BASE)!r}); import {name}"
            run = subprocess.run([sys.executable, "-I", "-c", code], cwd=BASE, env=env,
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, f"{name}: {run.stderr[-500:]}")
