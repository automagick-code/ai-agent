"""KEEPS THE HEADPHONES AWAKE (his word 01-01 00:37 and 00:40): while he uses mouse or keyboard, a hiss too quiet to hear goes to the sound output of Windows; some minutes after his last touch it ends, and the headphones may sleep.
A real hiss and not silence: many headphones, and the radio between, take silence for "nothing plays". Played by the app itself through Windows (winmm), so no window has to be open. Each piece lasts little more than a minute and is begun anew each minute: so it goes to the output that is chosen now, and ends by itself should the app end.
A sound that plays keeps Windows from going to sleep: another reason for the end after some minutes."""
from __future__ import annotations

import array
import logging
import os
import random
import threading
import time
import wave
from pathlib import Path

from . import quiet
from .options import Options

RATE, LONG, AGAIN, LOOK, TRIAL = 16000, 65, 60, 3, 3  # samples a second; seconds of a piece; when the next begins; how often it is looked at; seconds of the loud try
ASYNC, NODEFAULT, FILE = 0x1, 0x2, 0x20000
_now = {"plays": False, "at": 0.0, "level": 0, "why": "off", "loud": 0.0}
_lock = threading.Lock()


def height(level: float) -> int:
    """Loudness 1 to 10 -> how far the hiss goes up and down, of 32,767: each step is twice the one before."""
    return 2 ** (max(1, min(10, int(level))) - 1)


def sound(base, level: int, seconds: int = LONG) -> Path:
    """The file with the hiss, made once for each loudness."""
    file = Path(base) / "cache" / "awake" / f"hiss-{level}-{seconds}.wav"
    if not file.is_file():
        file.parent.mkdir(parents=True, exist_ok=True)
        top = height(level)
        part = array.array("h", (random.randint(-top, top) for _ in range(RATE * min(5, seconds)))).tobytes()
        new = file.with_suffix(".new")
        with wave.open(str(new), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            for _ in range(max(1, seconds // 5)):
                w.writeframes(part)
        os.replace(new, file)
    return file


def _play(path: Path | None) -> bool:
    """None = silence. False: there is no sound output."""
    if os.name != "nt":
        return False
    import ctypes
    return bool(ctypes.windll.winmm.PlaySoundW(None if path is None else str(path), None, 0 if path is None else ASYNC | NODEFAULT | FILE))


def stop(why: str) -> None:
    if _now["plays"]:
        _play(None)
    _now.update(plays=False, why=why)


def look(base, opt, now: float | None = None) -> None:
    """Every few seconds: should it play, and does it?"""
    now = time.monotonic() if now is None else now
    with _lock:
        if now < _now["loud"]:                        # he listens to the try
            return
        if opt("stay.on") is not True:
            return stop("off")
        rest = 60 * float(opt("stay.minutes"))
        if rest and quiet.untouched() > rest:
            return stop("rests")
        level = int(opt("stay.level"))
        if _now["plays"] and _now["level"] == level and now - _now["at"] < AGAIN:
            return
        good = _play(sound(base, level))
        _now.update(plays=good, at=now, level=level, why="plays" if good else "none")


def loud(base) -> bool:
    """Three seconds he can hear: does it go to the right headphones?"""
    with _lock:
        good = _play(sound(base, 10, TRIAL))
        _now.update(plays=False, loud=time.monotonic() + TRIAL if good else 0.0)
        return good


def state() -> str:
    """plays, rests, off, none (no sound output)."""
    return _now["why"]


def run(app, ends: threading.Event | None = None) -> None:
    ends = ends or threading.Event()
    while not ends.wait(LOOK):
        try:
            look(app.base, Options(app.settings.load()))
        except Exception:                             # a fault here must not end it
            logging.getLogger(__name__).exception("keeping the headphones awake")
            ends.wait(60)


def start(app) -> None:
    if os.name == "nt":
        threading.Thread(target=run, args=(app,), daemon=True).start()
