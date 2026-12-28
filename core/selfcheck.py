"""Does every part of the app work on THIS PC? His button on the page General, and Claude's eyes on the real Windows (12-27, 23:15): the tests run with pretend windows and pretend programs.
Only harmless things: nothing is opened, clicked, typed, played, sent or loaded from the internet, and no window title or text of his goes into the report."""
from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from pathlib import Path

LOOK = ("/api/hf/", "/api/hub/", "/api/modelpage/")   # pages that ask the internet
MOST = 25                                             # seconds for one part


def _timed(fn) -> tuple[str, str, float]:
    """(ok | not here | WRONG, what, seconds); a part that hangs does not hold up the others."""
    got: list = []

    def work() -> None:
        try:
            got[:] = ["ok", str(fn() or "")]
        except Missing as exc:
            got[:] = ["not here", str(exc)]
        except Exception as exc:
            at = exc.__traceback__
            while at and at.tb_next:
                at = at.tb_next
            where = f" ({Path(at.tb_frame.f_code.co_filename).name}:{at.tb_lineno})" if at else ""
            got[:] = ["WRONG", f"{type(exc).__name__}: {str(exc)[:200]}{where}"]
    began, t = time.monotonic(), threading.Thread(target=work, daemon=True)
    t.start()
    t.join(MOST)
    return (*(got if got else ("WRONG", f"no answer after {MOST} seconds")), round(time.monotonic() - began, 2))


class Missing(Exception):
    """Not set up on this PC. No fault."""


# ---------- the parts ----------
def _files(app) -> str:
    f = Path(app.base) / "config" / "_check.tmp"
    f.write_text("one", encoding="utf-8")
    f.unlink()
    free = shutil.disk_usage(app.base).free / 1e9
    if free < 5:
        raise ValueError(f"only {free:.1f} GB free")
    return f"{free:.0f} GB free"


def _database(app) -> str:
    import sqlite3
    from . import appdb
    db = sqlite3.connect(f"{appdb.file(app.base).as_uri()}?mode=ro", uri=True, timeout=5)
    try:
        said = db.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        db.close()
    if said != "ok":
        raise ValueError(str(said)[:200])
    return "whole"


def _windows(app) -> str:
    from . import desktop
    d = desktop.Desktop()
    all_, front = d.windows(), d.active()
    return f"{len(all_)} windows; front window known: {'yes' if front and d.kind(front) else 'no'}, its program: {'yes' if front and d.program(front) else 'no'}; quiet for {d.idle():.0f} s"


def _buttons(app) -> str:
    from . import desktop, uia
    d = desktop.Desktop()
    window = next((w["id"] for w in d.windows() if not w["small"]), 0)
    if not window:
        raise Missing("no open window to look at")
    return f"{len(uia.controls(window, 200, 8))} buttons and boxes found in the first window"


def _dictating(app) -> str:
    from . import dictate, voice, voice_server
    dictate.look(dictate.desk(), time.monotonic())
    if not voice.program(app.base) or not voice.models(app.base):
        raise Missing("no listening model")
    return f"{', '.join(voice.models(app.base))}; voice detection {'here' if voice.vad(app.base) else 'MISSING'}; {voice_server.threads()} threads"


def _listening(app) -> str:
    """Silence goes in, nothing has to come out: the listener starts and answers."""
    import io
    import wave
    from . import options, voice
    if not voice.program(app.base) or not voice.models(app.base):
        raise Missing("no listening model")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)
    opt = options.Options(app.settings.load())
    began = time.monotonic()
    said = voice.hear(app.base, buf.getvalue(), str(opt("voice.file") or "") or str(opt("voice.model")))
    return f"answered after {time.monotonic() - began:.1f} s, {voice.last['way'] or 'kept loaded'}{'; heard words in silence' if said.strip() else ''}"


def _speaking(app) -> str:
    from . import say
    here = say.here(app.base)
    if not here:
        raise Missing("only the voices of the browser")
    return f"{len(here)} voices; a sentence gave {len(say.speak(app.base, here[0], 0, 'One two three.')) // 1300} kB of sound"


def _locked(app) -> str:
    from . import secret_box
    if secret_box.open_(secret_box.seal("only a try")) != "only a try":
        raise ValueError("what was locked could not be opened again")
    return "locking and opening works"


def _programs(app) -> str:
    from .video import ffmpeg
    rows = {"git": shutil.which("git"), "node": shutil.which("node"), "ffmpeg": ffmpeg.find(app.base), "wsl": shutil.which("wsl"), "docker": shutil.which("docker"), "tailscale": shutil.which("tailscale")}
    return ", ".join(f"{k}: {'yes' if v else 'no'}" for k, v in rows.items())


def _models(app) -> str:
    scan = app.get_scan()
    rows = scan.get("models") if isinstance(scan, dict) else scan
    return f"{len(rows or [])} models; now: {app.server.status().get('state')}"


def _hardware(app) -> str:
    from . import hardware
    got = hardware.read()
    if not any(got.values()):
        raise ValueError("neither memory nor card could be read")
    return ", ".join(f"{k}: {v}" for k, v in got.items() if v)[:200]


def _page(app, route) -> str:
    try:
        route(app, {"query": {}, "body": {}})
    except Exception as exc:
        if not isinstance(exc, (ValueError, KeyError)) and type(exc).__name__ != "ApiError":      # "which one?" is an answer
            raise
        return f"asks: {str(exc)[:80]}"
    return ""


PARTS = [("Its own folder", _files), ("Database", _database), ("Memory and card", _hardware), ("Models", _models), ("Windows on the screen", _windows), ("Buttons in other programs", _buttons), ("Dictating", _dictating), ("Listening", _listening),
         ("Reading aloud", _speaking), ("Locked passwords", _locked), ("Programs", _programs)]
_now = {"running": False, "at": "", "rows": [], "what": ""}


def run(app, routes: dict) -> dict:
    _now.update(running=True, rows=[], what="", at=time.strftime("%Y-%m-%d %H:%M"))
    try:
        for name, fn in PARTS:
            _now["what"] = name
            how, what, secs = _timed(lambda fn=fn: fn(app))
            _now["rows"].append({"part": name, "how": how, "what": what, "seconds": secs})
        bad, slow, n = [], [], 0
        for (method, path), route in sorted(routes.items()):
            if method != "GET" or path.startswith(LOOK) or path == "/api/selfcheck":
                continue
            _now["what"], n = path, n + 1
            how, what, secs = _timed(lambda route=route: _page(app, route))
            if how == "WRONG":
                bad.append(f"{path}: {what}")
            elif secs > 3:
                slow.append(f"{path} {secs} s")
        _now["rows"].append({"part": "Pages", "how": "WRONG" if bad else "ok", "what": "; ".join(bad) or f"{n} answered" + (f"; slow: {', '.join(slow)}" if slow else ""), "seconds": 0})
    finally:
        _now.update(running=False, what="")
    return view()


def view() -> dict:
    return {**_now, "rows": list(_now["rows"]), "system": f"Python {sys.version.split()[0]}, {os.name}, {os.cpu_count()} cores"}
