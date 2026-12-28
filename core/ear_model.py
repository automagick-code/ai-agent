"""The small model that tells voices apart (3D-Speaker CAM++, Apache 2.0: github.com/modelscope/3D-Speaker): getting it on his click, and keeping it loaded in a process of its own (core/ear.py), on the processor. It goes after five quiet minutes.
Chosen on 12-27 out of six by measuring (docs/2-APP.md): the fewest mistakes, also from far away and with people in the background, and the quickest."""
from __future__ import annotations

import base64
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import llama_builds as builds
from . import say, voice

MODEL = {"name": "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx", "size": 28281165, "sha256": "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"}
MODEL["url"] = f"{say.RELEASE}/speaker-recongition-models/{MODEL['name']}"      # written like that at GitHub
IDLE = 300                                            # seconds until it is unloaded
_lock = threading.Lock()
_now: dict = {"process": None, "lines": None, "at": 0.0}


def file(base) -> Path:
    return voice.home(base) / "ear" / MODEL["name"]


def ready(base) -> bool:
    return bool(say.library(base)) and file(base).is_file()


def view(base) -> dict:
    """What the page says before he clicks: how much, and from where."""
    return {"here": ready(base), "mb": round((MODEL["size"] + (0 if say.library(base) else say.PROGRAM["size"])) / 1e6), "from": "github.com/k2-fsa/sherpa-onnx"}


def install(base, tell=lambda t: None, stop=lambda: False, get=None) -> None:
    top = file(base).parent
    top.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(top).free < 500_000_000:
        raise ValueError("Not enough room on the disk: 500 MB must be free.")
    say.get_program(base, tell, stop, get)
    if file(base).is_file():
        return
    work = Path(tempfile.mkdtemp(dir=top, prefix=".new-"))
    try:
        builds._download(MODEL, work / "m", tell, stop, get)
        os.replace(work / "m", file(base))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def remove(base) -> None:
    with _lock:
        _end()
        shutil.rmtree(file(base).parent, ignore_errors=True)


# ---------- the process ----------
def _end() -> None:
    process = _now["process"]
    _now.update(process=None, lines=None)
    if process:
        try:
            process.kill()
            process.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        for pipe in (process.stdin, process.stdout):
            try:
                pipe.close()
            except OSError:
                pass


def _begin(base) -> None:
    _end()
    if not ready(base):
        raise ValueError("The model that tells voices apart is not here yet. Page Voice, Other voices, has a button that gets it.")
    process = subprocess.Popen([str(say.python()), str(Path(__file__).with_name("ear.py")), str(say.library(base)), str(file(base)), str(max(1, min(4, (os.cpu_count() or 4) // 2)))],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "HIGH_PRIORITY_CLASS", 0))
    lines: queue.Queue = queue.Queue()

    def listen() -> None:
        try:
            for line in process.stdout:
                lines.put(line)
        except (OSError, ValueError):                 # it was closed
            pass
        lines.put(b"")
    threading.Thread(target=listen, daemon=True).start()
    _now.update(process=process, lines=lines)
    _answer(60)


def _answer(seconds: float) -> dict:
    try:
        line = _now["lines"].get(timeout=seconds)
        got = json.loads(line) if line else {"error": "it stopped"}
    except (queue.Empty, ValueError):
        got = {"error": "it does not answer"}
    if got.get("error"):
        _end()
        raise ValueError(f"Telling voices apart does not work: {got['error']}")
    return got


def voices(base, pieces: list[bytes]) -> list[list[float]]:
    """Each piece of sound (16 bit, 16 kHz) as a row of numbers; [] for one that is too short."""
    with _lock:
        if not _now["process"] or _now["process"].poll() is not None:
            _begin(base)
        _now["at"] = time.monotonic()
        if not pieces:
            return []
        try:
            _now["process"].stdin.write((json.dumps({"pcm": [base64.b64encode(p).decode() for p in pieces]}) + "\n").encode())
            _now["process"].stdin.flush()
        except OSError as exc:
            _end()
            raise ValueError(f"Telling voices apart does not work: {exc}") from exc
        got = _answer(60)["v"]
    if not any(getattr(t, "function", None) is _rest for t in threading.enumerate()):
        _later()
    return got


def warm(base) -> None:
    """Loaded on the side when he begins to talk, so that the first sentence does not wait for it."""
    def work() -> None:
        try:
            voices(base, [])
        except (ValueError, OSError):                 # it is told with the first sentence
            pass
    if ready(base) and not _now["process"]:
        threading.Thread(target=work, daemon=True).start()


def _later() -> None:
    timer = threading.Timer(IDLE + 1, _rest)
    timer.daemon = True
    timer.start()


def _rest() -> None:
    with _lock:
        if _now["process"] and time.monotonic() - _now["at"] >= IDLE:
            return _end()
        if _now["process"]:
            _later()


def stop() -> None:
    with _lock:
        _end()
