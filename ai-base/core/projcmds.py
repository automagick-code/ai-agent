"""Project commands: the commands of a project by name (tests, reset, ...), as the Tools page shows them.
Where they come from, strongest first: the user's own list (settings "project_commands": {folder: {name: command}}),
then what the app finds in the folder (the test command of sheet.suites, a reset_project.py)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .code.live import python_for

RESETS = ("reset_project.py", "reset.py")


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


def shown(entry: dict) -> str:
    cmd = entry["command"]
    text = " ".join(f'"{c}"' if " " in str(c) else str(c) for c in cmd) if isinstance(cmd, list) else str(cmd)
    return text.strip()
