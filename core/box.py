"""THE SANDBOX (his letter I, last on the list; OFF as it comes): a command runs where it can do no harm. Tool "sandbox", only there when he switched it on and the PC has one of two:
- linux: Docker (or Podman): a fresh container each time, gone afterwards.
- windows: Windows Sandbox, a part of Windows Pro, driven by its command line wsb (Windows 11 24H2 or newer). A fresh Windows each time, gone afterwards.
In both: the project's folder can be read and not changed; what the command makes for keeping goes to the folder out and lies in PROJECT/_box; no internet unless he allows it. Nothing is installed by the app: the page says what is missing."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

from . import policy, procs

OUT, MOST = "_box", 12_000
SPEC = {"type": "function", "function": {"name": "sandbox", "description": "Runs a command in a sandbox, a closed place where it can do no harm: for programs from the web, for trying something that could break things. A fresh system every time. system: linux (sh, folders /work and /out) or windows (cmd, folders C:\\work and C:\\out). "
        "work = the project's folder, only to read; what is to be kept goes into out and lies in the project's folder _box afterwards. No internet unless internet true, then the user may be asked. seconds: time limit. For ordinary work take run_command.",
        "parameters": {"type": "object", "required": ["command"], "properties": {"command": {"type": "string"}, "system": {"type": "string"}, "internet": {"type": "boolean"}, "seconds": {"type": "integer"}}}}}
_seen: dict = {}


def _do(args: list[str], seconds: float) -> tuple[int, str]:
    try:
        r = subprocess.run(args, capture_output=True, timeout=seconds, stdin=subprocess.DEVNULL, creationflags=procs.QUIET)
    except OSError as exc:
        return 127, str(exc)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r\n", "\n").strip()


def ready(opt, do=_do, which=shutil.which, fresh: bool = False) -> dict:
    """{"linux": "" = ready, else what is missing; "windows": the same; "tool": docker or podman}. Kept for a minute, for asking Docker takes a moment."""
    key = str(opt("box.image"))
    if not fresh and (hit := _seen.get(key)) and time.monotonic() - hit[0] < 60:
        return hit[1]
    tool = next((t for t in ("docker", "podman") if which(t)), "")
    linux = "Docker is not on this PC yet. Docker Desktop is free for private use; get it, start it once, then press Look again."
    if tool:
        try:
            code, said = do([tool, "image", "inspect", "--format", "{{.Os}}", key], 15)
        except subprocess.TimeoutExpired:
            code, said = 1, "it does not answer"
        linux = "" if not code else f"The image {key} is not there yet. Press \"Get the image\"." if re.search(r"no such image|not known", said, re.I) else f"{tool} is there but does not run ({said[:160]}). Start it."
    windows = "Only on Windows." if os.name != "nt" else "" if which("wsb") else "Windows Sandbox is not switched on. Press the button, tick \"Windows Sandbox\" in the list, OK, restart the PC. It needs Windows Pro and Windows 11 24H2 or newer."
    got = {"linux": linux, "windows": windows, "tool": tool}
    _seen[key] = (time.monotonic(), got)
    return got


_pull: dict = {"text": "", "said": ""}


def pull(opt, do=_do) -> None:
    """He pressed "Get the image". In the background; what comes of it stands in state()."""
    import threading
    now, image = ready(opt, fresh=True), str(opt("box.image"))
    if not now["tool"]:
        raise ValueError("Docker has to be there first.")
    if not re.fullmatch(r"[a-z0-9][\w./-]{0,120}(?::[\w.-]{1,80})?(?:@sha256:[0-9a-f]{64})?", image, re.I):
        raise ValueError("The name of the image looks wrong. Usual is python:3.12-slim")
    if _pull["text"]:
        return

    def work():
        try:
            code, said = do([now["tool"], "pull", image], 1800)
            _pull["said"] = "" if not code else said[-300:]
        except subprocess.TimeoutExpired:
            _pull["said"] = "It took longer than half an hour."
        finally:
            _pull["text"] = ""
            _seen.clear()
    _pull.update(text=f"Getting {image}", said="")
    threading.Thread(target=work, daemon=True).start()


def there(opt) -> bool:
    if opt("box.on") is not True:
        return False
    now = ready(opt)
    return not now["linux"] or not now["windows"]


def gate(access, args: dict) -> dict | None:
    """In the box it needs no yes. Only the way out of it, the internet, may."""
    if access.opt("box.on") is not True:
        raise policy.NotRun("The sandbox is switched off (page Tools, sandbox).")
    if args.get("internet") is not True:
        return None
    way = access.opt("box.net")
    if way == "no":
        raise policy.NotRun("The user has set that nothing in the sandbox gets internet. Do it without, or say what you left out.")
    return None if way == "yes" else {"summary": "Let this command use the internet, inside the sandbox? It can read this project's folder.", "detail": str(args.get("command") or "")[:4000], "wait": access.opt("answers.wait")}


def _folders(root: Path) -> Path:
    out = root / OUT
    if out.is_symlink():
        raise ValueError(f"{out} is a link. Take it away first.")
    out.mkdir(exist_ok=True)
    return out


def linux(root: Path, command: str, net: bool, seconds: float, opt, do=_do) -> tuple[int, str]:
    tool, name, out = ready(opt)["tool"], f"symphony-{uuid.uuid4().hex[:10]}", _folders(root)
    args = [tool, "run", "--rm", "--name", name, "--pull", "never", "--network", "bridge" if net else "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "512", "--memory", f"{int(opt('box.gb'))}g",
            "-v", f"{root}:/work:ro", "-v", f"{out}:/out", "-w", "/work", "-e", "HOME=/tmp", str(opt("box.image")), "sh", "-c", command]
    try:
        return do(args, seconds)
    except subprocess.TimeoutExpired as exc:
        do([tool, "kill", name], 20)
        raise ValueError(f"Stopped after {seconds:g} seconds.") from exc


def config(root: Path, out: Path, net: bool, gb: int) -> str:
    folder = lambda host, inside, ro: f"<MappedFolder><HostFolder>{escape(str(host))}</HostFolder><SandboxFolder>{inside}</SandboxFolder><ReadOnly>{ro}</ReadOnly></MappedFolder>"      # noqa: E731
    return (f"<Configuration><Networking>{'Default' if net else 'Disable'}</Networking><VGpu>Disable</VGpu><ClipboardRedirection>Disable</ClipboardRedirection><PrinterRedirection>Disable</PrinterRedirection><AudioInput>Disable</AudioInput><VideoInput>Disable</VideoInput>"
            f"<ProtectedClient>Enable</ProtectedClient><MemoryInMB>{gb * 1024}</MemoryInMB><MappedFolders>{folder(root, 'C:\\work', 'true')}{folder(out, 'C:\\out', 'false')}</MappedFolders></Configuration>")


def windows(root: Path, command: str, net: bool, seconds: float, opt, do=_do, sleep=time.sleep) -> tuple[int, str]:
    """wsb gives back only the exit code, so what the command says goes into a file in out."""
    out, mark = _folders(root), uuid.uuid4().hex[:8]
    go, said, code_file = out / f"go-{mark}.cmd", out / f"said-{mark}.txt", out / f"code-{mark}.txt"
    guard = "" if net else "ipconfig | findstr /c:\"IPv4\" >nul && (echo the sandbox has a network although it should have none & exit /b 97)\r\n"
    go.write_text(f"@echo off\r\nchcp 65001 >nul\r\n{guard}cd /d C:\\work\r\n{command}\r\n", encoding="utf-8")
    end, id_ = time.monotonic() + seconds + 120, ""
    try:
        code, text = do(["wsb", "start", "--config", config(root, out, net, int(opt("box.gb")))], 120)
        if code or not (m := re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", text, re.I)):
            raise ValueError(f"Windows Sandbox did not start: {text[:400]}")
        id_ = m[0]
        inside = f"cmd /c \"C:\\out\\{go.name} > C:\\out\\{said.name} 2>&1 & call echo %^errorlevel% > C:\\out\\{code_file.name}\""
        while not said.exists():                      # it is there a little before it takes commands
            try:
                do(["wsb", "exec", "--id", id_, "-c", inside, "-r", "System", "-d", "C:\\"], max(1, seconds))
            except subprocess.TimeoutExpired as exc:
                raise ValueError(f"Stopped after {seconds:g} seconds.\n{said.read_text(encoding='utf-8', errors='replace')[-2000:] if said.exists() else ''}") from exc
            if not said.exists():
                if time.monotonic() > end:
                    raise ValueError("Windows Sandbox started but takes no commands.")
                sleep(2)
        got = code_file.read_text(encoding="utf-8", errors="replace").strip() if code_file.exists() else ""
        return int(got) if got.isdigit() else 1 if got else 0, said.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").strip()
    finally:
        if id_:
            try:
                do(["wsb", "stop", "--id", id_], 60)
            except subprocess.TimeoutExpired:
                pass
        for f in (go, said, code_file):
            f.unlink(missing_ok=True)


def run(access, args: dict) -> str:
    command, opt = str(args.get("command") or "").strip(), access.opt
    if not command:
        raise ValueError("The command is empty.")
    now = ready(opt)
    system = str(args.get("system") or "").strip().lower() or ("linux" if not now["linux"] else "windows")
    if system not in ("linux", "windows"):
        raise ValueError("system is linux or windows.")
    if now[system]:
        other = "windows" if system == "linux" else "linux"
        raise ValueError(now[system] + (f" But system {other} is ready." if not now[other] else ""))
    root, seconds = access.roots[0], min(float(args.get("seconds") or opt("run.seconds")), float(opt("run.most")))
    before = {p: p.stat().st_mtime for p in (root / OUT).rglob("*")} if (root / OUT).is_dir() else {}
    code, said = (linux if system == "linux" else windows)(root, command, args.get("internet") is True, seconds, opt)
    new = sorted(str(p.relative_to(root)) for p in (root / OUT).rglob("*") if p.is_file() and before.get(p) != p.stat().st_mtime)
    said = said if len(said) <= MOST else f"{said[:MOST // 3]}\n... ({len(said):,} characters) ...\n{said[-MOST * 2 // 3:]}"
    text = f"[sandbox, {system}]\n{said or '(no output)'}" + (f"\nIn {OUT}: {', '.join(new[:20])}. Made by a program that was not trusted: look before you run any of it outside the sandbox." if new else "")
    if code:
        raise ValueError(f"exit code {code} {text}")
    return text
