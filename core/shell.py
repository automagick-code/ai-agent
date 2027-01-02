"""Runs one terminal command: PowerShell or cmd, with a time limit, and never waiting for a window nobody will click."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from . import jobkill, procs
from .options import Options

WINDOWS = os.name == "nt"
OUTPUT = 8000                 # characters of an answer that are shown; longer ones are cut in the middle. The command desk asks for more: opt.output
PLACE = Path(tempfile.gettempdir()) / "local-agent-commands"
_jobs: dict[int, dict] = {}

_PS = re.compile(r"\$(?:\w|\{|\()|(?<![\w\-])[A-Z][a-z]+-[A-Z]\w+|@['\"({]|\|\s*(?:select|where|sort|measure|foreach|group|\?|%)\b|(?:^|[;|&\n])\s*(?:ls|cat|rm|cp|mv|pwd|sleep)\b", re.M)
_CMD = re.compile(r"&&|\|\||%\w+%|>\s*nul\b|(?:^|[&|\n])\s*(?:if\s+(?:not\s+)?(?:exist|errorlevel)|for\s+/|set\s+\w+=|pushd|popd|call|@?echo\s+(?:on|off)|rem\b)"
                  r"|\bcd\s+/d\b|(?:^|[&|;\n])\s*(?:dir|del|erase|rmdir|rd|copy|move|xcopy|type|ren|mklink|findstr)\b[^|;&\n]*\s/[a-z]|^\s*\"[^\"\n]+\"\s+\S|\\\"|\^\s*\n|\^[&|<>]", re.I | re.M)


LONG = 60                                             # a time limit below this is a short try: then it is stopped as before


class Hung(ValueError):
    """It was stopped by the patience of whoever ran it (core/lang/patience.py). why: silent, question, user."""
    why = ""


class Said(str):
    """A command's answer. state: "" = it ended well, "running" = it is still going."""
    state = ""


def _trim(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit // 4]}\n[... {len(text) - limit} characters cut ...]\n{text[-limit * 3 // 4:]}"


def _kill(process: subprocess.Popen) -> None:
    procs.stop([process.pid] if WINDOWS else (procs.family(process.pid) or [process.pid]))
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


ROBOCOPY = re.compile(r"(?:^|[;&|\n{]\s*)(?:&\s*)?[\"']?robocopy(?:\.exe)?[\"']?\s[^;&|\n]*$", re.I)      # the last thing that runs


def choose(command: str, wanted: str = "auto") -> str:
    """powershell or cmd. Auto looks at how the command is written, so both ways of writing work."""
    if wanted in ("powershell", "cmd"):
        return wanted
    if _CMD.search(command) and not _PS.search(command):
        joined = re.sub(r"\"[^\"\n]*\"|'[^'\n]*'", "", command)
        plain = not _CMD.search(re.sub(r"&&|\|\|", " ", command))      # only && or || made it look like cmd
        mixed = "&&" in joined and "||" in joined
        if plain and not mixed and (";" in joined or re.match(r"\s*[^\s;&|]+\.ps1\b", joined, re.I)):      # 12-24: "python box.py add Tom 2.50; python box.py sum || exit 0": for cmd the ; belongs to 2.50. And cmd opens a .ps1 in the editor in place of running it
            return "powershell"
        return "cmd"
    return "powershell"


def _split(command: str, sign: str) -> list[str]:
    """Divided at this sign, but not inside quotes or brackets."""
    out, quote, deep, start, i = [], "", 0, 0, 0
    while i < len(command):
        c = command[i]
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c in "({[":
            deep += 1
        elif c in ")}]":
            deep -= 1
        elif not deep and command.startswith(sign, i):
            out.append(command[start:i])
            i, start = i + len(sign) - 1, i + len(sign)
        i += 1
    return [*out, command[start:]]


def _and(command: str) -> str:
    """a && b, a || b, for Windows' own PowerShell 5, which does not know them. What stands behind a ; runs in any case."""
    rows = _split(command, ";")
    if len(rows) > 1 and ("&&" in command or "||" in command):
        return "; ".join(_and(r) for r in rows if r.strip())
    if len(ors := _split(command, "||")) > 1 and "&&" not in command:
        out = ors.pop().strip()
        while ors:
            out = f"{ors.pop().strip()}; if (-not $?) {{ {out} }}"
        return out
    parts, quote, start, i = [], "", 0, 0
    while i < len(command):
        c = command[i]
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif command.startswith("&&", i):
            parts.append(command[start:i].strip())
            i, start = i + 1, i + 2
        i += 1
    parts.append(command[start:].strip())
    out = parts.pop()
    while parts:
        out = f"{parts.pop()}; if ($?) {{ {out} }}"
    return out


_HERE = re.compile(r"@(['\"])(?:`r)?`n(.*?)(?:(?:`r)?`n|\r?\n)?\1@", re.S)


def mended(command: str) -> str:
    """A longer text that begins right behind @' with a written `n in place of a new line: PowerShell refuses that every time (his picture 01-01 16:58). Nothing else is touched."""
    return _HERE.sub(lambda m: f"@{m[1]}\n" + (re.sub(r"(?:`r)?`n", "\n", m[2]) if m[1] == "'" else m[2]) + f"\n{m[1]}@", command)


def _build(command: str, shell: str, folder: Path):
    """What to start, for Windows."""
    if shell == "cmd":
        if "\n" in command:                       # cmd would only run the first line
            script = folder / "command.bat"
            script.write_text("@echo off\n" + command + "\n", encoding="utf-8")
            return f'"{script}"', True
        return command, True
    new, command = shutil.which("pwsh"), mended(command)
    if not new:
        command = _and(command)
    script = folder / "command.ps1"
    script.write_text("$ProgressPreference='SilentlyContinue'\n[Console]::OutputEncoding=[Text.Encoding]::UTF8\n$OutputEncoding=[Text.Encoding]::UTF8\n"
                      "$global:LASTEXITCODE=0\n" + command + "\n$__ok=$?\nif ($__ok) { exit 0 }\nif ($LASTEXITCODE) { exit $LASTEXITCODE }\n"
                      # a program that only wrote a remark to its error channel did not fail
                      "if ($Error.Count -and \"$($Error[0].FullyQualifiedErrorId)\" -like 'NativeCommandError*') { exit 0 }\nexit 1\n", encoding="utf-8-sig")
    return [new or "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)], False


def environment(opt, env: dict | None = None, path: list | None = None) -> dict:
    """What the command gets: the PC's own, then the Tools page, then what came with the call."""
    out = dict(os.environ, PYTHONIOENCODING="utf-8")
    extra = [*(path or []), *opt.lines("run.path")]
    for line in opt.lines("run.env"):
        name, sign, value = line.partition("=")
        if sign and name.strip():
            out[name.strip()] = value.strip()
    out.update({str(k): str(v) for k, v in (env or {}).items() if str(k).upper() != "PATH"})
    out["PATH"] = os.pathsep.join([*map(str, extra), str(Path(sys.executable).parent), out.get("PATH", "")])      # "python" works
    return out


def run(command: str, cwd: Path, timeout: float | None = None, opt=None, env: dict | None = None, path: list | None = None,
        background: bool = False, patient=None) -> Said:
    """Returns the output. A failed command raises ValueError, so repeats get noticed.
    patient: watches it in place of the time limit: patient(programs, output file, seconds) -> "" = go on, else why it must be stopped."""
    command, opt = command.strip(), opt or Options({})
    if not command:
        raise ValueError("The command is empty.")
    timeout = min(float(timeout or opt("run.seconds")), float(opt("run.most")))
    folder = PLACE / uuid.uuid4().hex[:12]
    folder.mkdir(parents=True, exist_ok=True)
    out, shell = folder / "out.txt", choose(command, opt("run.shell"))
    start, plain = _build(command, shell, folder) if WINDOWS else (command, True)
    with out.open("wb") as screen:
        before = procs.pids()
        process = subprocess.Popen(start, shell=plain, cwd=cwd, env=environment(opt, env, path), stdin=subprocess.DEVNULL, stdout=screen,
                                   stderr=subprocess.STDOUT, start_new_session=not WINDOWS, creationflags=procs.QUIET)
    jobkill.attach(process)                       # nothing stays behind when the app ends
    ran, waited, shown = f" [{shell}]" if WINDOWS else "", time.monotonic(), []
    look, most = float(opt("run.window")), getattr(opt, "output", OUTPUT)
    while process.poll() is None:
        spent = time.monotonic() - waited
        if background and spent > 1.5:
            return _keep(process, command, out, opt, f"It runs in the background{ran}.")
        if spent >= look:
            look += 2
            shown = procs.windows(procs.family(process.pid, before))
            if shown:
                return _keep(process, command, out, opt, f"It opened a window and is still running{ran}. Nobody is there to click. The window says: " + "; ".join(shown))
        if patient:
            why = patient(lambda: procs.family(process.pid, before), out, spent)
            if why:
                _kill(process)
                stop = Hung(f"{patient.said}\n{_read(out, most)}")
                stop.why = why
                raise stop
        elif spent >= timeout >= LONG:                # his word 01-01 11:49: the model decides, not the clock. A Ghidra run takes an hour
            quiet = time.time() - out.stat().st_mtime
            return _keep(process, command, out, opt, f"Still running after {timeout:g} seconds{ran}; nothing was stopped. Its last output came {quiet:.0f} seconds ago. Is that normal for this work (a big file, an install, a long analysis)? Then wait on: program, op wait, with seconds up to "
                         f"{opt('run.most')}, as often as it takes, or do other steps meanwhile. Does it hang or wait for an answer, stop it.")
        elif spent >= timeout:
            _kill(process)
            raise ValueError(f"Stopped after {timeout:g} seconds. Do not run programs that wait forever. If it only needs longer: seconds (at most "
                             f"{opt('run.most')}). If it should go on while you work: background true.\n{_read(out, most)}")
        time.sleep(0.05 if spent < 2 else 0.25)
    text, code = _read(out, most), process.returncode
    left = procs.family(process.pid, before)
    left.pop(process.pid, None)
    if left:
        shown = procs.windows(left)
        said = _keep(process, command, out, opt, f"The command ended (exit code {code}{ran}) but left running: " + ", ".join(sorted(set(left.values())))
                     + ("; its window says: " + "; ".join(shown) if shown else "") + ".", left)
        if not code:
            return said
        text = f"{said}\n{text}"
    else:
        shutil.rmtree(folder, ignore_errors=True)
    if code and code < 8 and ROBOCOPY.search(command):      # up to 7 it only says what it did (12-26: four good copies taken for failures)
        return Said(f"{text}\n(robocopy ends with {code}: that is no error. 1 = copied, 2 = more files there than here, 3 = both)")
    if code:
        raise ValueError(f"exit code {code}{ran}\n{text}")
    return Said(text or "(done, no output)")


def _read(out: Path, most: int = OUTPUT) -> str:
    try:
        return _trim(out.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n").strip(), most)
    except OSError:
        return ""


# ---------- programs that keep running ----------

def _keep(process, command: str, out: Path, opt, why: str, pids: dict | None = None) -> Said:
    number = max(_jobs, default=0) + 1
    _jobs[number] = {"process": process, "pids": pids, "command": command, "out": out, "opt": opt, "started": time.time(), "asked": 0}
    said = Said(f"{why}\nIt is program {number}: use the program tool (op look, wait or stop).\nOutput so far:\n{_read(out) or '(none)'}")
    said.state = "running"
    return said


def _alive(job: dict) -> dict[int, str]:
    if job["pids"] is None:
        return procs.family(job["process"].pid) if job["process"].poll() is None else {}
    return {p: n for pid in job["pids"] for p, n in procs.family(pid).items()}


def tidy(opt=None) -> None:
    """Background programs that have had their time, and old output."""
    for job in list(_jobs.values()):
        if time.time() - job["started"] > float((opt or job["opt"])("run.keep")) * 60:
            procs.stop(_alive(job))
    for folder in PLACE.glob("*") if PLACE.is_dir() else ():
        try:
            if time.time() - folder.stat().st_mtime > 2 * 86400 and not any(j["out"].parent == folder for j in _jobs.values()):
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            continue


def started(pid: int) -> bool:
    """Is this one of the programs the agent started?"""
    return any(pid in _alive(job) for job in _jobs.values())


UNSAVED = re.compile(r"\W*(?:\*|untitled\b|unbenannt\b)", re.I)


def program(op: str, number=None, seconds=None) -> Said:
    """The program tool."""
    op = str(op or "list").lower()
    if op == "list" or not _jobs:
        rows = [f"{n}. {'running' if _alive(j) else 'ended'} for {int(time.time() - j['started'])}s: {j['command'][:120]}" for n, j in _jobs.items()]
        return Said("\n".join(rows) or "No programs were left running.")
    try:
        job = _jobs[int(number or max(_jobs))]
    except (KeyError, ValueError):
        raise ValueError("There is no such program. op list shows them.") from None
    if op == "stop":
        open_ = next((w for w in procs.windows(_alive(job)) if UNSAVED.match(w)), "")
        if open_ and not job.get("told"):             # 12-26: Paint was stopped with the drawing still in it
            job["told"] = True
            raise ValueError(f"Not stopped: its window \"{open_[:60]}\" holds work that is not saved. Save it first, or close the window. Is it really not needed: stop once more.")
        procs.stop(_alive(job))
        time.sleep(0.3)
        left = _alive(job)
        if left:
            raise ValueError("Still running: " + ", ".join(left.values()))
        return Said(f"Stopped. Its output:\n{_read(job['out']) or '(none)'}")
    if op == "wait":
        end = time.monotonic() + min(float(seconds or 60), float(job["opt"]("run.most")))
        while _alive(job) and time.monotonic() < end:
            time.sleep(0.3)
    elif op != "look":
        raise ValueError("op is list, look, wait or stop.")
    alive = _alive(job)
    shown = procs.windows(alive)
    code = job["process"].poll()
    said = Said((f"Running: {', '.join(sorted(set(alive.values())))}." if alive else f"Ended (exit code {code}).")
                + (" Its window says: " + "; ".join(shown) if shown else "") + f"\nOutput:\n{_read(job['out']) or '(none)'}")
    said.state = "running" if alive else ""
    return said
