"""Project commands: the commands of a project that the app runs itself, by name (tests, reset, ...).
The model never has to find or type them (12-18: it still ran the tests from the wrong folder, or with PowerShell mistakes).
Where they come from, strongest first: the user's own list (settings "project_commands": {folder: {name: command}}),
then what the app finds in the folder (the test command of sheet.suites, a reset_project.py)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .code.live import python_for

RESETS = ("reset_project.py", "reset.py")
ROUND = re.compile(r"\bround\s*([0-9]+)\b", re.I)


def _norm(path) -> str:
    return str(Path(str(path))).replace("\\", "/").rstrip("/").lower()


def found(root) -> dict[str, dict]:
    """{name: {"command": [...] or str, "cwd": folder, "from": where it came from}} for a project folder."""
    root = Path(str(root))
    out: dict[str, dict] = {}
    if not root.is_dir():
        return out
    try:
        from .sheet import suites
        tests = suites(root)
    except Exception:
        tests = []
    if tests:
        first = tests[0]
        out["tests"] = {"command": first["all"], "cwd": first["folder"], "from": "found by the app (test folder)"}
    else:
        other = _other_tests(root)
        if other:
            out["tests"] = {"command": other[0], "cwd": str(root), "from": f"found by the app ({other[1]})"}
    ops = root / "ops" / "ops.py"                  # a project's own operations script: status / install / remove / set (bench: a pretend PC)
    if ops.is_file():
        for name in ("status", "install", "remove", "set"):
            out[name] = {"command": [python_for(root), str(Path("ops") / "ops.py"), name], "cwd": str(root),
                         "from": "found by the app (ops/ops.py)", "args": True}
    for name in RESETS:
        if (root / name).is_file():
            out["reset"] = {"command": [python_for(root), name], "cwd": str(root), "from": f"found by the app ({name})"}
            break
    return out


def _other_tests(root: Path) -> tuple | None:
    """(command, where it was seen): test files next to the code, or the test command of a JavaScript, Rust or Go project (12-21: only a tests/
    folder with Python in it was known, so the model had to find out and run everything else by hand)."""
    from . import checks
    if checks._has_tests(root):
        if checks._how(root, root) == "pytest":
            return [python_for(root), "-m", "pytest", "-q", "."], "test files"
        return [python_for(root), str(Path(__file__).resolve().parent.parent / "tasks" / "unittest_here.py"), "discover", "-s", "."], "test files"
    try:
        script = str((json.loads((root / "package.json").read_text(encoding="utf-8-sig")).get("scripts") or {}).get("test") or "")
    except (OSError, ValueError, AttributeError):
        script = ""
    if script and "no test specified" not in script and shutil.which("npm"):
        return "npm test --silent", "package.json"        # a text, so Windows finds npm.cmd
    if (root / "Cargo.toml").is_file() and shutil.which("cargo"):
        return ["cargo", "test", "--quiet"], "Cargo.toml"
    if (root / "go.mod").is_file() and shutil.which("go") and any(root.rglob("*_test.go")):
        return ["go", "test", "./..."], "go.mod"
    return None


def listing(root, settings: dict | None = None) -> dict[str, dict]:
    out = found(root)
    mine = ((settings or {}).get("project_commands") or {})
    for folder, names in mine.items():
        if _norm(folder) == _norm(root) and isinstance(names, dict):
            for name, command in names.items():
                if str(command).strip():
                    out[str(name).strip().lower()] = {"command": str(command), "cwd": str(root), "from": "set by the user"}
    return out


def extra_args(name: str, message: str) -> list[str]:
    """Words for the command from the user's message: "reset ... for round 2" -> ["round2"]."""
    if name == "reset":
        hit = ROUND.search(message or "")
        if hit:
            return [f"round{hit.group(1)}"]
    return []


def shown(entry: dict, more: list[str] = ()) -> str:
    cmd = entry["command"]
    text = " ".join(f'"{c}"' if " " in str(c) else str(c) for c in cmd) if isinstance(cmd, list) else str(cmd)
    return (text + " " + " ".join(more)).strip()


_QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no terminal window flashing up on Windows


def run(entry: dict, more: list[str] = (), seconds: int = 600) -> tuple[bool, str]:
    """Runs it the same way every time: no shell rules to get wrong. (ok, what it printed)."""
    cmd = entry["command"]
    fresh = tempfile.mkdtemp(prefix="pyc-")              # its own pyc folder: a saved one is stale when a file changed twice within a second
    env = dict(os.environ, PYTHONPYCACHEPREFIX=fresh)    # (12-21: a fixed file was tested as it was before the fix; as in checks.run_tests)
    try:
        if isinstance(cmd, list):
            done = subprocess.run([*cmd, *more], cwd=entry["cwd"], env=env, capture_output=True, text=True, timeout=seconds,
                                  encoding="utf-8", errors="replace", creationflags=_QUIET)
        else:
            done = subprocess.run(f"{cmd} {' '.join(more)}".strip(), cwd=entry["cwd"], env=env, capture_output=True, text=True,
                                  timeout=seconds, shell=True, encoding="utf-8", errors="replace",
                                  creationflags=_QUIET)
    except subprocess.TimeoutExpired:
        return False, f"Stopped after {seconds} seconds."
    except OSError as exc:
        return False, f"Could not start it: {exc}"
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    text = ((done.stdout or "") + ("\n" if done.stdout and done.stderr else "") + (done.stderr or "")).strip()
    return done.returncode == 0, (text or "(it printed nothing)") + f"\nexit code {done.returncode}"
