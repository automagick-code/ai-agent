"""ffmpeg: is it here, get it (only by his click), and run it. It measures, cuts and joins; the app has no video code of its own.
Looked for on this PC first (PATH), then in runtime/ffmpeg. The build comes from Gyan Doshi's page on GitHub, one of the two that ffmpeg.org names for Windows; license GPLv3."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from core import jobkill, llama_builds as builds

REPO, PAGE = "GyanD/codexffmpeg", "github.com/GyanD/codexffmpeg"
# nobody waits for a window, and his other programs come first
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
MISSING = "ffmpeg is not on this PC yet. The user can get it with one click: Settings, General, Updates, \"Get ffmpeg\". Finding copies (op copies) works without it."


class Stopped(ValueError):
    """He pressed Stop."""


def home(base) -> Path:
    return Path(base) / "runtime" / "ffmpeg"


def find(base, name: str = "ffmpeg") -> str:
    """The path of ffmpeg or ffprobe, "" = not here. Both must come from the same place."""
    own = next((str(p) for n in (f"{name}.exe", name) for p in sorted(home(base).glob(f"program/**/{n}")) if p.is_file()), "")
    if own:
        return own
    return (shutil.which(name) or "") if shutil.which("ffmpeg") and shutil.which("ffprobe") else ""


def need(base, name: str = "ffmpeg") -> str:
    exe = find(base, name)
    if not exe:
        raise ValueError(MISSING)
    return exe


def status(base) -> dict:
    exe, info = find(base), {}
    try:
        info = json.loads((home(base) / "program" / "from.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {"ready": bool(exe), "path": exe, "own": exe.startswith(str(home(base))), "tag": info.get("tag", ""), "from": PAGE, "mb": 113}


def newest(get=builds._get) -> dict:
    """The newest finished version (the daily ones are called 2026-10-12-git-...)."""
    try:
        with get(f"https://api.github.com/repos/{REPO}/releases?per_page=40", {"Accept": "application/vnd.github+json"}) as r:
            rows = json.loads(r.read())
    except OSError as exc:
        raise ValueError(f"GitHub could not be reached: {exc}. Try again later.") from exc
    for r in rows:
        tag = str(r.get("tag_name") or "")
        a = next((a for a in r.get("assets") or [] if a.get("name") == f"ffmpeg-{tag}-essentials_build.zip"), None)
        if a and re.fullmatch(r"\d+(?:\.\d+)+", tag) and not r.get("draft"):
            sha = str(a.get("digest") or "").removeprefix("sha256:")
            if not sha:
                raise ValueError(f"GitHub lists no fingerprint for {a['name']}, so it can not be checked. Nothing was downloaded.")
            at = str(r.get("published_at") or "")
            return {"tag": tag, "at": at, "date": at[:10], "page": r.get("html_url") or "", "files": [{"name": a["name"], "url": a["browser_download_url"], "size": int(a.get("size") or 0), "sha256": sha}]}
    raise ValueError("None of the last releases has the file for Windows.")


def install(base, tell=lambda t: None, stop=lambda: False, get=builds._get) -> str:
    """Into runtime/ffmpeg/program; a bad download leaves nothing behind."""
    top = home(base)
    top.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(top).free < 1_000_000_000:
        raise ValueError("Not enough room on the disk: 1 GB must be free.")
    tell("Looking for the newest version")
    release = newest(get)
    file, work = release["files"][0], Path(tempfile.mkdtemp(dir=top, prefix=".new-"))
    try:
        builds._download(file, work / "f.zip", tell, stop, get)
        tell("Unpacking")
        builds._unpack(work / "f.zip", work / "program")
        for extra in (work / "program").rglob("ffplay*"):      # a player, not needed, 100 MB
            extra.unlink()
        exe = next((p for n in ("ffmpeg.exe", "ffmpeg") for p in (work / "program").rglob(n) if p.is_file()), None)
        if not exe:
            raise builds.Faulty("There is no ffmpeg in the download.")
        tell("Trying it")
        if "ffmpeg version" not in go([str(exe), "-version"], seconds=60)[0]:
            raise builds.Faulty("The ffmpeg that was downloaded does not start.")
        (work / "program" / "from.json").write_text(json.dumps({"tag": release["tag"], "at": release["at"], "page": release["page"]}), encoding="utf-8")
        if (top / "program").exists():                # moved aside as a whole: while it is at work that fails, and the old one stays complete
            try:
                os.replace(top / "program", work / "old")
            except OSError as exc:
                raise ValueError("ffmpeg is at work right now. Try again when it is done.") from exc
        try:
            os.replace(work / "program", top / "program")
        except OSError:
            if (work / "old").exists():
                os.replace(work / "old", top / "program")
            raise
        return release["tag"]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def remove(base) -> None:
    shutil.rmtree(home(base), ignore_errors=True)


def go(command: list, stop=lambda: False, seconds: float = 0, cwd=None, line=None, raw: bool = False) -> tuple:
    """Runs a program to its end: (what it wrote, what it said). stop() is asked four times a second. line: gets every line of its first stream while it runs (progress).
    raw: the first stream as bytes (a picture)."""
    try:
        p = subprocess.Popen([str(c) for c in command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, creationflags=QUIET)
    except OSError as exc:
        raise ValueError(f"{Path(str(command[0])).name} does not start: {exc}") from exc
    jobkill.attach(p)                                 # Windows: it ends with the app
    out, err, begun = [], [], time.monotonic()

    def read(stream, to, each=None):
        for part in iter(stream.readline if each else lambda: stream.read(1 << 16), b""):
            to.append(part)
            if each:
                each(part.decode("utf-8", "replace").strip())
        stream.close()
    threads = [threading.Thread(target=read, args=a, daemon=True) for a in ((p.stdout, out, line), (p.stderr, err))]
    for t in threads:
        t.start()
    why = None
    while p.poll() is None:
        if stop():
            why = Stopped("Stopped.")
        elif seconds and time.monotonic() - begun > seconds:
            why = ValueError(f"{Path(str(command[0])).stem} took longer than {int(seconds)} seconds and was ended.")
        if why:
            p.kill()
            p.wait()
            break
        try:
            p.wait(.25)
        except subprocess.TimeoutExpired:
            pass
    for t in threads:
        t.join(10)
    if why:
        raise why
    said = b"".join(err).decode("utf-8", "replace")
    if p.returncode:
        raise ValueError(f"{Path(str(command[0])).stem} could not do it: " + (" / ".join([x.strip() for x in said.splitlines() if x.strip()][-3:])[-400:] or f"code {p.returncode}"))
    got = b"".join(out)
    return (got if raw else got.decode("utf-8", "replace")), said


def run(base, args: list, stop=lambda: False, tell=None, length: float = 0, cwd=None, level: str = "error", raw: bool = False) -> tuple:
    """ffmpeg with these arguments. tell(0..1): how far it is, when length (seconds of the result) is known."""
    def line(text):
        if tell and length and (m := re.fullmatch(r"out_time_us=(\d+)", text)):
            tell(min(1.0, int(m[1]) / 1e6 / length))
    more = ["-progress", "pipe:1"] if tell and length else []
    return go([need(base), "-hide_banner", "-nostdin", "-loglevel", level, "-y", *more, *args], stop, cwd=cwd, line=line if more else None, raw=raw)


def clock(seconds: float, exact: bool = False) -> str:
    """75.5 -> 1:15, or 1:15.500"""
    ms = round(max(0, seconds) * 1000)
    s, ms = divmod(ms, 1000)
    text = f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"
    return text + (f".{ms:03}" if exact and ms else "")


def seconds_of(text, name: str = "time") -> float:
    """1:02:03.5, 62.5 or "1:02" -> seconds"""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        got = float(text)
    else:
        m = re.fullmatch(r"\s*(?:(?:(\d+):)?(\d+):)?(\d+(?:[.,]\d+)?)\s*s?\s*", str(text or ""))
        if not m:
            raise ValueError(f"{name} is \"{text}\". Write a time like 1:02 or 1:02:03.5 or seconds like 62.5.")
        got = int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + float(m[3].replace(",", "."))
    if not 0 <= got < 1e6:
        raise ValueError(f"{name} is \"{text}\". That is no time in a video.")
    return got
