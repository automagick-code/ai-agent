"""Runs one terminal command (Windows cmd) with a time limit. Multi-line commands become a .bat."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

LIMIT = 8000
WINDOWS = os.name == "nt"


def _trim(text: str) -> str:
    if len(text) <= LIMIT:
        return text
    return f"{text[:LIMIT // 4]}\n[... {len(text) - LIMIT} characters cut ...]\n{text[-LIMIT * 3 // 4:]}"


def _kill(process: subprocess.Popen) -> None:
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)


def run(command: str, cwd: Path, timeout: int = 120) -> str:
    """Returns the output. A failed command raises ValueError, so repeats get noticed."""
    command = command.strip()
    if not command:
        raise ValueError("The command is empty.")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")   # "python" works
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, tempfile.TemporaryFile() as out:
        if WINDOWS and "\n" in command:                       # cmd would only run the first line
            script = Path(folder) / "command.bat"
            script.write_text("@echo off\n" + command + "\n", encoding="utf-8")
            command = f'"{script}"'
        process = subprocess.Popen(command, shell=True, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=subprocess.STDOUT, start_new_session=not WINDOWS,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(process)
            code = None
        out.seek(0)
        text = _trim(out.read().decode("utf-8", "replace").replace("\r\n", "\n").strip())
    if code is None:
        raise ValueError(f"Stopped after {timeout} seconds. Do not run programs that wait forever.\n{text}")
    if code:
        raise ValueError(f"exit code {code}\n{text}")
    return text or "(done, no output)"
