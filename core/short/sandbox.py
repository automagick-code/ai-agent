"""Runs a function a model wrote, for the short tests: in a process of its own, in an empty folder that goes away, without a window, with a time limit, and without the internet, other programs or files outside that folder.
The guard is Python's own audit hook, set before the code runs; it can not be taken off again. It stops accidents and silly code, it is no wall against somebody who wants out: only answers to our own questions are run here, and only while the short tests run."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from ..procs import QUIET

SECONDS, MEMORY = 10, 600_000_000
RUNNER = r'''
import json, os, sys
with open("job.json", encoding="utf-8") as f:
    job = json.load(f)
real_ = lambda p: os.path.normcase(os.path.realpath(p))
home = real_(os.getcwd())
try:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (job["memory"], job["memory"]))
except (ImportError, ValueError, OSError):
    pass
import bisect, collections, copy, dataclasses, datetime, decimal, enum, fractions, functools, heapq, itertools, math, operator, random, re, statistics, string, textwrap, typing  # noqa
libs = [real_(p) for p in (sys.prefix, sys.base_prefix, os.path.dirname(os.__file__))]
NO = ("socket.", "subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile", "os.kill", "os.fork", "ctypes.", "winreg.", "webbrowser.", "urllib.", "ftplib.", "http.", "smtplib.", "shutil.", "os.remove", "os.rename", "os.rmdir", "os.truncate", "os.chmod", "os.symlink", "os.link", "msvcrt.", "_winapi.CreateProcess", "pty.")
def guard(event, args, real_=real_):
    if event.startswith(NO):
        raise PermissionError("not allowed here: " + event)
    if event == "open" and args and isinstance(args[0], (str, bytes)):
        path, how = real_(os.fsdecode(args[0])), str(args[1] or "r")
        flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
        writes = any(c in how for c in "wax+") or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
        if not path.startswith(home + os.sep) and (writes or not any(path.startswith(x) for x in libs)):
            raise PermissionError("not allowed here: " + path)
sys.addaudithook(guard)
out, room = [], {"__name__": "answer"}
real, sys.stdout = sys.stdout, open("said.txt", "w", encoding="utf-8")
try:
    exec(compile(job["code"], "answer.py", "exec"), room)
    for args in job["calls"]:
        try:
            out.append({"ok": room[job["name"]](*args)})
        except Exception as exc:
            out.append({"error": f"{type(exc).__name__}: {str(exc)[:200]}"})
except BaseException as exc:
    out = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
def plain(x):
    if isinstance(x, (set, frozenset)):
        return {"a set": sorted(map(str, x))}
    return "an object: " + type(x).__name__
real.write("\n@@" + json.dumps(out, default=plain))
real.flush()
'''


def code_of(text: str) -> str:
    """The program in an answer: the longest fenced block, or all of it when there is none."""
    blocks = re.findall(r"(?ms)^[ \t]*```[\w+-]*[ \t]*\n(.*?)^[ \t]*```", text + "\n```" * (text.count("```") % 2))
    return max(blocks, key=len) if blocks else text


def run(code: str, name: str, calls: list, seconds: float = SECONDS) -> list | str:
    """What the function gives back for each call: [{"ok": value} or {"error": text}]; a text = it did not run at all."""
    keep = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH")}
    with tempfile.TemporaryDirectory(prefix="short_test_", ignore_cleanup_errors=True) as place:
        (Path(place) / "job.json").write_text(json.dumps({"code": code, "name": name, "calls": calls, "memory": MEMORY}), encoding="utf-8")
        (Path(place) / "run_it.py").write_text(RUNNER, encoding="utf-8")
        try:
            done = subprocess.run([sys.executable, "-I", "-B", "run_it.py"], cwd=place, env=keep, stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds, creationflags=QUIET)
        except subprocess.TimeoutExpired:
            return f"it was still running after {seconds:g} seconds"
        except OSError as exc:
            raise RuntimeError(f"Python could not be started for the test: {exc}") from exc      # our fault, not the model's
    said = done.stdout.decode("utf-8", "replace").rpartition("\n@@")[2]
    try:
        got = json.loads(said)
    except ValueError:
        return "it ended without a result"
    return got if isinstance(got, list) else got["error"]
