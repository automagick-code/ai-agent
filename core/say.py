"""Voices that sound better than those of Windows, all on this PC (his word, 12-26 22:11: "the voices that are available are awful"). The program is sherpa-onnx (Apache 2.0), the voices are Kokoro and Piper; each is
downloaded only on his click, from GitHub, and checked by its fingerprint. The one in use stays loaded in a process of its own (speaker.py), on the processor, and goes after five quiet minutes."""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path

from . import llama_builds as builds
from . import voice

RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
PROGRAM = {"name": "sherpa-onnx-v1.13.5-win-x64-shared-MT-Release.tar.bz2", "size": 24499217, "sha256": "70b7193e40ce5c393a218c6383069a64cf6479962ae87cdc19373b8b57e3f285", "url": f"{RELEASE}/v1.13.5/sherpa-onnx-v1.13.5-win-x64-shared-MT-Release.tar.bz2"}
VOICES = {
    "kokoro": {"title": "Kokoro", "about": "11 voices, American and British. Sounds best. Needs a moment longer.", "file": "kokoro-en-v0_19", "size": 319625534, "sha256": "912804855a04745fa77a30be545b3f9a5d15c4d66db00b88cbcd4921df605ac7",
               "speakers": ["Mixed, American woman", "Bella, American woman", "Nicole, American woman, soft", "Sarah, American woman", "Sky, American woman", "Adam, American man", "Michael, American man", "Emma, British woman", "Isabella, British woman", "George, British man", "Lewis, British man"]},
    "lessac": {"title": "Piper Lessac", "about": "One American woman. Clear and quick.", "file": "vits-piper-en_US-lessac-high", "size": 115545841, "sha256": "8619d204c7005866fe4f420181dfa79622af6a6222389f0b0818d2af31e0db0e", "speakers": ["Lessac, American woman"]},
    "ryan": {"title": "Piper Ryan", "about": "One American man. Clear and quick.", "file": "vits-piper-en_US-ryan-high", "size": 115630708, "sha256": "6a71edf4d308b9cb2eaeadc8d1f3c6bf96120ecb7fe52c29a2b6e139c59760ed", "speakers": ["Ryan, American man"]},
}
LISTEN = "https://k2-fsa.github.io/sherpa/onnx/tts/all/English/kokoro-en-v0_19.html"
IDLE, LONGEST = 300, 600                              # seconds until it is unloaded; letters in one piece
_lock = threading.Lock()
_now: dict = {"id": "", "process": None, "lines": None, "at": 0.0}


def home(base) -> Path:
    return voice.home(base) / "speak"


def library(base) -> Path | None:
    return next(iter(sorted(home(base).glob("program/**/lib/*sherpa-onnx-c-api.*"))), None)


def folder(base, id_: str) -> Path:
    return home(base) / VOICES[id_]["file"]


def here(base) -> list[str]:
    return [k for k in VOICES if (folder(base, k) / "tokens.txt").is_file()] if library(base) else []


def view(base) -> dict:
    there = here(base)
    return {"voices": [{"id": k, "title": v["title"], "about": v["about"], "mb": round(v["size"] / 1e6), "here": k in there, "speakers": v["speakers"]} for k, v in VOICES.items()], "listen": LISTEN, "from": "github.com/k2-fsa/sherpa-onnx"}


def _unpack(file: Path, to: Path) -> None:
    try:
        with tarfile.open(file, "r:bz2") as t:
            t.extractall(to, filter="data")           # nothing outside of the folder, no links out of it
    except (tarfile.TarError, OSError) as exc:
        raise builds.Faulty(f"{file.name} can not be unpacked: {exc}") from exc


def get_program(base, tell=lambda t: None, stop=lambda: False, get=None) -> None:
    """The library alone; telling voices apart (core/ear_model.py) uses the same one."""
    if library(base):
        return
    home(base).mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=home(base), prefix=".new-"))
    try:
        builds._download(PROGRAM, work / "p.tar.bz2", tell, stop, get)
        tell("Unpacking")
        _unpack(work / "p.tar.bz2", work / "program")
        os.replace(work / "program", home(base) / "program")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def install(base, id_: str, tell=lambda t: None, stop=lambda: False, get=None) -> None:
    if id_ not in VOICES:
        raise ValueError("There is no such voice.")
    top = home(base)
    top.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(top).free < 2_000_000_000:
        raise ValueError("Not enough room on the disk: 2 GB must be free.")
    work = Path(tempfile.mkdtemp(dir=top, prefix=".new-"))
    try:
        get_program(base, tell, stop, get)
        v = VOICES[id_]
        if not (folder(base, id_) / "tokens.txt").is_file():
            name = v["file"] + ".tar.bz2"
            builds._download({"name": name, "url": f"{RELEASE}/tts-models/{name}", "size": v["size"], "sha256": v["sha256"]}, work / "v.tar.bz2", tell, stop, get)
            tell("Unpacking")
            _unpack(work / "v.tar.bz2", work / "v")
            shutil.rmtree(folder(base, id_), ignore_errors=True)
            os.replace(work / "v" / v["file"], folder(base, id_))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def remove(base, id_: str) -> None:
    if id_ in VOICES:
        with _lock:
            _end()
            shutil.rmtree(folder(base, id_), ignore_errors=True)


# ---------- the one that is loaded ----------
def _end() -> None:
    process = _now["process"]
    _now.update(id="", process=None, lines=None)
    if process:
        try:
            process.kill()
            process.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass


def python() -> Path:
    exe = Path(sys.executable)
    return exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file() else exe


def _begin(base, id_: str) -> None:
    _end()
    lib = library(base)
    if not lib or id_ not in here(base):
        raise ValueError("This voice is not here yet. Page Voice, Reading aloud, has a button that gets it.")
    process = subprocess.Popen([str(python()), str(Path(__file__).with_name("speaker.py")), str(lib), str(folder(base, id_)), str(max(2, min(6, (os.cpu_count() or 4) // 2)))],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    lines: queue.Queue = queue.Queue()

    def listen() -> None:
        for line in process.stdout:
            lines.put(line)
        lines.put(b"")
    threading.Thread(target=listen, daemon=True).start()
    _now.update(id=id_, process=process, lines=lines)
    _answer(60)


def _answer(seconds: float) -> dict:
    try:
        line = _now["lines"].get(timeout=seconds)
        got = json.loads(line) if line else {"error": "it stopped"}
    except (queue.Empty, ValueError):
        got = {"error": "it does not answer"}
    if got.get("error"):
        _end()
        raise ValueError(f"The voice does not work: {got['error']}")
    return got


def speak(base, id_: str, speaker: int, text: str, speed: float = 1.0) -> str:
    """The sound as base64 of a WAV file."""
    text = " ".join(str(text or "").split())[:LONGEST]
    if id_ not in VOICES or not 0 <= speaker < len(VOICES[id_]["speakers"]):
        raise ValueError("There is no such voice.")
    if not text:
        raise ValueError("Nothing to say.")
    with _lock:
        if _now["id"] != id_ or not _now["process"] or _now["process"].poll() is not None:
            _begin(base, id_)
        _now["at"] = time.monotonic()
        _now["process"].stdin.write((json.dumps({"text": text, "sid": speaker, "speed": max(.5, min(2.5, speed))}) + "\n").encode())
        _now["process"].stdin.flush()
        got = _answer(120)
    if not any(getattr(t, "function", None) is _rest for t in threading.enumerate()):
        _later()
    return got["wav"]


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
