"""LISTENING WITHOUT LOADING THE MODEL EACH TIME (his word, 12-27 18:08: "it takes quite a while to actually fill in"). whisper.cpp brings a small server along (whisper-server, in the same download). It is started when he begins to talk, keeps the listening model in memory, only answers on this PC, and goes after ten quiet minutes.
Short pieces are also read as short ones (audio_ctx): else each sentence costs as much as 30 seconds of sound. Whatever goes wrong here, core/voice.py listens the old way, so nothing is lost."""
from __future__ import annotations

import atexit
import http.client
import logging
import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import doubts, jobkill

log = logging.getLogger(__name__)
IDLE = 600                                            # seconds without a word, then the memory is free again
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FIRST = getattr(subprocess, "HIGH_PRIORITY_CLASS", 0)      # a language model beside it keeps every core busy; listening is short and he waits for it (12-27 19:12: 10 to 15 seconds)
LEAST, SPARE = 512, 128                               # audio_ctx: 50 for each second; with less room it begins to invent words, measured, see docs/2-APP.md
_lock = threading.RLock()
_now: dict = {"proc": None, "port": 0, "key": None, "at": 0.0, "bad": {}, "timer": None}
_two: dict = {**_now, "bad": {}}                       # the bigger model for the second listening, when he chose one (voice.second); it stands beside the quick one


@atexit.register
def _bye() -> None:
    stop()


class Away(Exception):
    """It can not be used now; the old way is taken."""


def exe(base) -> Path | None:
    from . import voice
    top = voice.folder(base)
    return next((p for n in ("whisper-server.exe", "whisper-server") for p in sorted(top.glob(f"**/{n}"))), None)


def threads() -> int:
    """All real cores but one: listening is short, and he waits for it."""
    n = os.cpu_count() or 4
    return max(2, min(10, n // 2 - 1 if n >= 8 else n // 2))


def room(seconds: float) -> int:
    """How much of the 30 seconds is looked at; 0 = all."""
    need = int(seconds * 50) + SPARE
    return 0 if need > 1300 else max(LEAST, need)


def stop(only: dict | None = None) -> None:
    with _lock:
        for now in (only,) if only is not None else (_now, _two):
            proc = now["proc"]
            now.update(proc=None, port=0, key=None)
            if proc and proc.poll() is None:
                proc.kill()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    pass


def _begin(base, model: Path, vad: Path | None, _now: dict = _now) -> None:
    from .server import free_port
    program = exe(base)
    key = (str(program), str(model), str(vad))
    if not program or not model.is_file():
        raise Away("there is no whisper-server")
    if _now["proc"] and _now["proc"].poll() is None and _now["key"] == key:
        return
    if _now["bad"].get(key, 0) > time.monotonic():
        raise Away("it did not start a moment ago")
    stop(_now)
    port = free_port()
    command = [str(program), "-m", str(model), "--host", "127.0.0.1", "--port", str(port), "-t", str(threads()), "-l", "en" if ".en." in model.name else "auto", "-nt", *(["--vad", "-vm", str(vad)] if vad else [])]
    proc = subprocess.Popen(command, cwd=str(program.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET | FIRST)
    try:
        jobkill.attach(proc)
    except Exception as exc:                          # it only means that it is not closed by itself when the app crashes
        log.info("whisper-server: %s", exc)
    _now.update(proc=proc, port=port, key=key, at=time.monotonic())
    end = time.monotonic() + 40
    while time.monotonic() < end and proc.poll() is None:
        try:
            con = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            con.request("GET", "/")
            con.getresponse().read()
            con.close()
            _later(_now)
            return
        except OSError:
            time.sleep(.1)
    stop(_now)
    _now["bad"][key] = time.monotonic() + 600         # not again with every sentence
    raise Away("it did not start")


def _later(_now: dict = _now) -> None:
    def look() -> None:
        with _lock:
            if _now["proc"] and time.monotonic() - _now["at"] >= IDLE:
                return stop(_now)
            if _now["proc"]:
                _later(_now)
    timer = _now["timer"] = threading.Timer(IDLE / 4, look)
    timer.daemon = True
    timer.start()


def warm(base, model: Path, vad: Path | None) -> None:
    """On the side, when he switches the headphones on: the first sentence does not wait for it."""
    def work() -> None:
        try:
            with _lock:
                _begin(base, model, vad)
                _now["at"] = time.monotonic()
        except (Away, OSError) as exc:
            log.info("whisper-server: %s", exc)
    threading.Thread(target=work, daemon=True).start()


def _form(fields: dict, sound: bytes) -> tuple[bytes, str]:
    mark, out = uuid.uuid4().hex, b""
    for name, value in fields.items():
        out += f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    out += f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode() + sound + f"\r\n--{mark}--\r\n".encode()
    return out, f"multipart/form-data; boundary={mark}"


_rich: dict[str, bool] = {}


def rich(program) -> bool:
    """Can this one say how sure it was, without reckoning the language each time? (That would take twice as long; measured 12-28.) An older one gives the text only."""
    if str(program) not in _rich:
        try:
            done = subprocess.run([str(program), "--help"], capture_output=True, timeout=30, cwd=str(Path(program).parent), stdin=subprocess.DEVNULL, creationflags=QUIET)
            _rich[str(program)] = b"no-language-probabilities" in done.stdout + done.stderr
        except (OSError, subprocess.SubprocessError):
            _rich[str(program)] = False
    return _rich[str(program)]


def hear(base, sound: bytes, model: Path, vad: Path | None, seconds: float, names: str = "", heat: float = 0.0, second: bool = False) -> str:
    """second: the bigger model beside the quick one. The text, and in .words how sure it was of each word (core/doubts.py). heat: more than 0 = it may guess otherwise, for other choices."""
    now = _two if second else _now
    with _lock:
        _begin(base, model, vad, now)
        body, kind = _form({**({"response_format": "verbose_json", "no_language_probabilities": "true"} if rich(exe(base)) else {"response_format": "text"}), "audio_ctx": room(seconds), "temperature": f"{heat:.1f}", **({"prompt": names} if names else {})}, sound)
        try:
            con = http.client.HTTPConnection("127.0.0.1", now["port"], timeout=30 + seconds * 4)
            con.request("POST", "/inference", body, {"Content-Type": kind})
            got = con.getresponse()
            text = got.read().decode("utf-8", "replace")
            con.close()
        except (OSError, http.client.HTTPException) as exc:
            stop(now)
            raise Away(str(exc)) from exc
        now["at"] = time.monotonic()
        if got.status != 200 or text.lstrip().startswith('{"error"'):
            raise Away(text[:200])
    return doubts.read(text)
