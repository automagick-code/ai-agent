"""Looks after the model's changes: is the file still valid code, and do the project's tests still pass?
The tests run once before its first change, so a test that failed already is not blamed on it."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import warnings
from pathlib import Path

from . import approvals, live, pytest_offer, shell, unrun
from . import home as own_home
from .code import faults, index
from .code.live import python_for
from .code.tool import SIGNS

ROUNDS, SECONDS = 3, 240
CHANGES = {"write_file", "edit_file", "delete"}


# ---------- one file ----------

def _node(path: Path, text: str) -> str:
    """JavaScript is only checked when Node is installed."""
    node = shutil.which("node")
    if not node:
        return ""
    said = ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for kind in (".mjs", ".cjs"):            # valid as one of the two is valid
            file = Path(folder) / f"check{kind}"
            file.write_text(text, encoding="utf-8")
            try:
                done = subprocess.run([node, "--check", str(file)], capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=20, stdin=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except (OSError, subprocess.TimeoutExpired):
                return ""
            if not done.returncode:
                return ""
            if not said:
                line = re.search(r"check\.\wjs:(\d+)", done.stderr)
                error = re.search(r"^\w*Error: .*$", done.stderr, re.M)
                said = (f"line {line[1]}: " if line else "") + (error[0] if error else "does not parse")
    return said


def fault(path: Path, text: str) -> str:
    """Why this is not valid, or ""."""
    kind = path.suffix.lower()
    text = text.removeprefix("﻿")
    try:
        if kind in index.PY:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(text, str(path), "exec", dont_inherit=True)
        elif kind == ".json" and text.strip() and not path.name.startswith(("tsconfig", "jsconfig")) and ".vscode" not in path.parts:
            json.loads(text)
        elif kind == ".toml":
            tomllib.loads(text)
        elif kind in (".js", ".mjs", ".cjs"):
            return _node(path, text)
    except SyntaxError as exc:
        return f"line {exc.lineno}: {exc.msg}" + (f": {exc.text.strip()[:160]}" if exc.text else "")
    except (ValueError, RecursionError, MemoryError) as exc:
        return str(exc)[:300]
    return ""


def syntax(path: Path, text: str, before: str | None = None) -> str:
    """A line for the tool's answer."""
    if path.suffix.lower() not in index.PY | {".json", ".toml", ".js", ".mjs", ".cjs"}:
        return ""
    said = fault(path, text)
    if not said:
        return "\nSyntax check: ok." if path.suffix.lower() in index.PY | {".json", ".toml"} else ""
    old = before is not None and bool(fault(path, before))
    return (f"\nSYNTAX CHECK FAILED: the file was saved, but {said}. "
            + ("It was already broken before this change." if old else "Fix this first."))


# ---------- the project's tests ----------

def _has_tests(folder: Path) -> bool:
    try:
        return any(re.fullmatch(r"test_\w+\.py|\w+_test\.py|tests?\.py", p.name) for p in folder.iterdir() if p.is_file())
    except OSError:
        return False


def find_tests(path: Path, top: Path) -> tuple[Path, Path] | None:
    """(the folder the tests belong to, where they are) for a file: the nearest one above it, not higher than top."""
    for folder in path.parents:
        if folder.name.lower() not in ("test", "tests"):
            for name in ("tests", "test", "."):
                if _has_tests(folder / name):
                    return folder, (folder / name).resolve()
        if folder == top or (folder / ".git").exists() or folder == folder.parent:
            try:                       # none above it: a part of the same project that has tests
                for part in sorted(p for p in folder.iterdir() if p.is_dir() and p.name not in index.SKIP
                                   and not p.name.startswith("."))[:40]:
                    if part.name.lower() not in ("test", "tests") and _has_tests(part / "tests"):
                        return part, (part / "tests").resolve()
            except OSError:
                pass
            break
    return None


def _how(home: Path, start: Path) -> str:
    """unittest, unless the tests are written for pytest."""
    if any((home / n).is_file() for n in ("pytest.ini", "conftest.py")) or (start / "conftest.py").is_file():
        return "pytest"
    texts = []
    for p in sorted(start.glob("*test*.py"))[:40]:
        try:
            texts.append(p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    if any(re.search(r"^\s*(?:import (?:[\w., ]+, *)?|from )pytest\b", t, re.M) for t in texts):
        return "pytest"
    return "unittest" if any("TestCase" in t for t in texts) else "pytest"


def run_tests(home: Path, start: Path, seconds: int = SECONDS) -> dict:
    """{ran, failed: {test: why}, cannot: {test: why it could not run}} or {none: why there is no result}."""
    top = home
    while (top / "__init__.py").is_file() and top != top.parent:       # a package is imported from the folder above it
        top = top.parent
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        job, out, said = (Path(folder) / n for n in ("job.json", "out.json", "said.txt"))
        job.write_text(json.dumps({"top": str(top), "start": str(start), "how": _how(home, start), "out": str(out),
                                   "package": start != home and (start / "__init__.py").is_file()}), encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        with said.open("wb") as screen:
            try:          # its own pyc folder: a saved one can be stale when a file changed twice within a second
                process = subprocess.Popen([python_for(home), "-I", "-X", "utf8", "-X", f"pycache_prefix={Path(folder) / 'pyc'}",
                                            str(Path(__file__).with_name("runtests.py")), str(job)],
                                           cwd=top, env=env, stdin=subprocess.DEVNULL, stdout=screen, stderr=subprocess.STDOUT,
                                           start_new_session=os.name != "nt",
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError as exc:
                return {"none": f"the tests could not be started: {exc}"}
            try:
                process.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                shell._kill(process)
                return {"none": f"the tests were still running after {seconds} seconds"}
        try:
            return json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            tail = said.read_text(encoding="utf-8", errors="replace").strip()[-1500:]
            return {"ran": 0, "failed": {"(the test run itself crashed)": tail}, "crashed": True}


def _stamp(home: Path) -> str:
    """Changes whenever a code file does."""
    seen = [(str(p), size, changed) for p, size, changed in index.files(home)]
    return hashlib.sha256(repr(seen).encode()).hexdigest()


class Checker:
    """One per reply. Every method the loop calls is a generator, so the screen shows what is going on."""

    def __init__(self, base: Path, access, top=None, on: bool = True) -> None:
        self.base, self.access, self.on = base, access, on
        self.top = Path(top).resolve() if top else None
        self.first: dict[Path, dict] = {}        # home -> the result before the first change
        self.homes: dict[Path, Path] = {}        # home -> where its tests are
        self.refused: set[Path] = set()
        self.dirty: set[Path] = set()
        self.files: dict[Path, bool] = {}        # changed files -> was it valid before?
        self.names: dict[Path, list] = {}        # folder of a project -> the mistakes that stood in its code before the first change (core/code/faults.py)
        self.rounds = 0
        self.moved: set[Path] = set()            # changed by a command, not by a tool
        self.told = False                        # that tests could not run: said to the model once in a reply

    def _project(self, path: Path) -> Path:
        """The folder around it that looks like a project, not all of his projects."""
        top = self._top(path)
        return next((f for f in path.parents if (f == top or top in f.parents) and any((f / s).exists() for s in SIGNS)), top if top == self.top else path.parent)

    def _path(self, name: str, args: dict) -> Path | None:
        if not self.on or name not in CHANGES or not args.get("path"):
            return None
        try:
            return self.access.writable(args["path"])
        except (ValueError, OSError):
            return None

    def _top(self, path: Path) -> Path:
        if self.top and self.top in path.parents:
            return self.top
        return next((r for r in self.access.roots if r in path.parents), path.parent)

    def _store(self, home: Path) -> Path:
        return own_home.kept(self.base) / "checks" / f"{hashlib.sha1(str(home).lower().encode()).hexdigest()[:12]}.json"

    def _known(self, home: Path, stamp: str) -> dict | None:
        try:
            saved = json.loads(self._store(home).read_text(encoding="utf-8"))
            return saved["result"] if saved["stamp"] == stamp and not saved["result"].get("cannot") else None      # pytest or a package may be here by now
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _keep(self, home: Path, stamp: str, result: dict) -> None:
        if "none" in result or stamp != _stamp(home):      # changed while they ran: not worth keeping
            return
        try:
            file = self._store(home)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps({"home": str(home), "stamp": stamp, "result": result}), encoding="utf-8")
        except OSError:
            pass

    def _may(self, home: Path):
        """Running tests is running a program, so the Terminal commands permission counts."""
        mode = self.access.modes["run"]
        if mode == "off":
            return False
        if mode == "ask":
            answer = yield from approvals.wait({"summary": "Wants to run the project's tests, before and after its changes",
                                                "detail": str(home)})
            return answer is True
        return True

    def before(self, name: str, args: dict):
        """Just before a change. The first one in a project: how do its tests stand now?"""
        path = self._path(name, args)
        if path is None:
            return
        if path not in self.files and path.is_file():
            try:
                self.files[path] = not fault(path, path.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                pass
        if path.suffix.lower() not in index.PY | index.JS:
            return
        root = self._project(path)
        if root not in self.names:
            self.names[root] = (yield from live.call("Looking through the code once before the first change", faults.look, root))
        found = find_tests(path, self._top(path))
        if not found or found[0] in self.homes or found[0] in self.refused:
            return
        home, start = found
        if not (yield from self._may(home)):
            self.refused.add(home)
            return
        stamp = _stamp(home)
        result = self._known(home, stamp)
        if result is None:
            result = yield from live.call("Running the project's tests once before the first change", run_tests, home, start)
            self._keep(home, stamp, result)
        self.homes[home], self.first[home] = start, result

    def after(self, name: str, args: dict) -> None:
        path = self._path(name, args)
        if path is None:
            return
        self.files.setdefault(path, True)
        if path.suffix.lower() in index.PY | index.JS:
            found = find_tests(path, self._top(path))
            if found and found[0] not in self.refused:
                self.homes.setdefault(*found)
                self.dirty.add(found[0])

    def by_command(self, path: Path) -> None:
        """A command or script changed this file. Only counts where the tests were already run before the first change."""
        if self.on and path.suffix.lower() in index.PY | index.JS:
            found = find_tests(path, self._top(path))
            if found and found[0] in self.first:
                self.moved.add(path)
                self.homes.setdefault(*found)
                self.dirty.add(found[0])

    def _broken(self) -> list[str]:
        out = []
        for path, valid in self.files.items():
            try:
                said = fault(path, path.read_text(encoding="utf-8", errors="replace")) if valid and path.is_file() else ""
            except OSError:
                continue
            if said:
                out.append(f"{path}: {said}")
        return out

    def finish(self):
        """The model thinks it is done. Returns what it still has to fix, or "". Shows the result on the page."""
        if not self.dirty and not self.rounds and not self.names:
            broken = self._broken()
            if not broken:
                return ""
        else:
            broken = self._broken()
        trouble, shown, left_out = [f"This file is no longer valid: {b}" for b in broken], list(broken), []
        for root, before in [] if broken else self.names.items():      # what nobody ran yet: a name that is not there any more, a call that does not fit
            left = yield from live.call("Looking through the code after the changes", faults.new, root, before)
            if left:
                yield self._say(False, f"{len(left)} places that can not work", "\n".join(left[:20]))
                shown += left[:4]
                trouble.append("Found without running it, new since your changes (such a line fails when it is reached, also when all tests pass):\n" + "\n".join(f"- {x}" for x in left[:20]))
        for home in sorted(self.dirty):
            start, first = self.homes[home], self.first.get(home)
            if first and "none" in first:
                yield self._say(None, f"Tests not run: {first['none']}", "")
                left_out.append((home, {"all of them": first["none"]}))
                continue
            stamp = _stamp(home)
            now = yield from live.call("Running the project's tests after the changes", run_tests, home, start)
            self._keep(home, stamp, now)
            if "none" in now:
                if (first or {}).get("ran"):         # they did finish before the change
                    trouble.append(f"The tests in {home} finished before your changes. Now: {now['none']}. "
                                   "Something may hang or wait forever.")
                    shown.append(now["none"])
                else:
                    left_out.append((home, {"all of them": now["none"]}))
                yield self._say(False if first and first.get("ran") else None, f"Tests: {now['none']}", "")
                continue
            before, gone = (first or {}).get("cannot") or {}, unrun.lost(first, now, {*self.files, *self.moved})
            cannot = {k: v for k, v in (now.get("cannot") or {}).items() if k not in gone}
            now = {**now, "ran": now["ran"] + len(gone), "failed": {**now["failed"], **gone}}
            if cannot:
                left_out.append((home, cannot))
            if not now["ran"] and not now["failed"] and not cannot:
                continue
            old = set((first or {}).get("failed") or {})
            never = {k for k in now["failed"] if k not in old and unrun.was(k, before)}      # they run for the first time: nobody knows since when they fail
            new = {k: v for k, v in now["failed"].items() if k not in old and k not in never}
            still = len(now["failed"]) - len(new) - len(never)
            fewer = (first or {}).get("ran", 0) + len(before) - now["ran"] - len(cannot)
            line = f"{now['ran'] - len(now['failed'])} of {now['ran']} tests pass" if now["ran"] else "Tests not run"
            line += f"; {len(new)} broken by the changes" if new else ""
            line += f"; {still} failed before the changes too" if still else ""
            line += f"; {len(never)} fail that could not run before" if never else ""
            line += f"{'; ' if now['ran'] else ': '}{unrun.said(cannot)}" if cannot else ""
            line += f"; {fewer} fewer tests than before" if fewer > 0 and not now.get("crashed") else ""
            offer = (yield from live.call("Looking whether pytest can be installed", pytest_offer.due, self.base, home)) if any(unrun.ITSELF in v for v in cannot.values()) and not getattr(self.access, "trial", False) else None
            yield self._say(not new, line, "\n\n".join([*(f"{k}\n{v}" for k, v in (new or now["failed"]).items()), *(["Could not run:\n" + "\n".join(f"{k}: {v}" for k, v in cannot.items())] if cannot else [])])[:4000], offer)
            if new:
                shown += list(new)
                told = "\n\n".join(f"### {k}\n{v}" for k, v in list(new.items())[:6])[:9000]
                trouble.append(f"{len(new)} test(s) in {home} passed or did not exist before your changes and fail now: "
                               + ", ".join(list(new)[:20]) + f"\n\n{told}")
        self.dirty.clear()
        more = unrun.tell(left_out) if left_out and not self.told else ""
        self.told = self.told or bool(more)
        note = "[check] This is an automatic note from the app, NOT the user. "
        if not trouble:
            self.rounds = 0
            return note + more if more else ""
        self.rounds += 1
        if self.rounds > ROUNDS:
            self.rounds = 0
            self.files.clear()
            yield {"type": "content", "text": f"\n\nNOT finished: after {ROUNDS} tries to fix it, this still fails: "
                   + "; ".join(shown[:8]) + ". You can press Undo, or tell me how to go on."}
            return ""
        self.dirty |= {h for h in self.homes if h not in self.refused and any(str(h) in t for t in trouble)}
        return (note + "It checked your changes.\n\n" + "\n\n".join(trouble)
                + "\n\nFind the cause and fix it in the code. Do not delete or weaken a test to make it pass. If the user's "
                "request makes a test out of date, update that test and say so. Then tell the user briefly what you did." + (f"\n\n{more}" if more else ""))

    @staticmethod
    def _say(ok, line: str, result: str, offer: dict | None = None) -> dict:
        return {"type": "checked", "name": "tests", "detail": line, "ok": ok is not False, "result": result or line, **({"offer": offer} if offer else {})}
