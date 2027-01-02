"""ONE MODEL FOR BOTH COPIES. The graphics card holds the big model only once, so the copy that has loaded it says so in a small file, and the other one uses it too (his word, 12-26 20:06).
- Each copy writes its own file every two seconds: the model it runs, when he used it last, and whether it needs the card for itself.
- The tests of the two copies take turns: his says "tests", the workshop parks its own and stops saying "testing", only then his begin and change the model.
- His copy comes first: when it wants to load a model and the workshop has one, the workshop lets go. The workshop loads one itself only while his copy is closed."""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.request
from pathlib import Path

from . import llama_same, which_copy

EVERY, FRESH, WANTS = 2, 10, 30                       # seconds: between two looks; so long a file counts; so long a wish counts
_last = {"his": 0.0, "wants": 0.0, "on": False}      # on: the app itself runs (main.py), not a test of the code
log = logging.getLogger(__name__)


def touched() -> None:
    """He dictates: that counts as using it, so tests give way in both copies (12-29: the words lagged behind a running test)."""
    _last["his"] = time.time()


def folder() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / which_copy.NAME


def _file(workshop: bool, where: Path | None = None) -> Path:
    return Path(where or folder()) / ("model-workshop.json" if workshop else "model-yours.json")


def other(app, where: Path | None = None) -> dict:
    """What the other copy says about itself. {} = it is closed."""
    try:
        said = json.loads(_file(not which_copy.workshop(app.base), where).read_text(encoding="utf-8"))
        return said if abs(time.time() - said["at"]) < FRESH else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _answers(port) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{int(port)}/health", timeout=2) as r:
            return r.status == 200
    except (OSError, ValueError, TypeError):
        return False


def tell(app, where: Path | None = None) -> None:
    """Writes this copy's own file."""
    llama_same.tell(app)
    from . import turns
    from .video import jobs as video_jobs
    if any(not str(c).startswith("try") for c in turns.line()) or video_jobs.busy():
        _last["his"] = time.time()
    st = app.server.status()
    own = st if st["state"] in ("starting", "ready") and (not st.get("borrowed") or st.get("outside") and not which_copy.workshop(app.base)) else None
    file = _file(which_copy.workshop(app.base), where)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps({"at": time.time(), "pid": os.getpid(), "his": _last["his"], "wants": _last["wants"], "testing": bool(getattr(app, "testing", False)), "tests": bool(getattr(app, "idle_tests", False)),
                                "model": {k: own[k] for k in ("state", "key", "label", "port", "exe", "ctx", "gpu_layers")} if own else None}), encoding="utf-8")
    for again in range(5):
        try:
            os.replace(temp, file)
            return
        except PermissionError:                       # Windows: the other copy reads it at this very moment
            if again < 4:
                time.sleep(.05)
    log.debug("the file for the other copy was busy")      # in two seconds it is written anew


def step(app, where: Path | None = None) -> str:
    """One look. What it did, for the tests and the log."""
    from . import other_backend
    if not which_copy.workshop(app.base) and other_backend.on(app.base):      # the model of another program: the workshop gets it from here too
        got = other_backend.loan(app.base)
        app.server.lend(got)
        tell(app, where)
        return "outside" if got else "the other program does not answer"
    tell(app, where)
    said, st = other(app, where), app.server.status()
    model = said.get("model") or {}
    if st["state"] in ("starting", "ready") and not st.get("borrowed"):
        if which_copy.workshop(app.base) and time.time() - float(said.get("wants") or 0) < WANTS:
            app.server.stop()                         # he needs the card
            tell(app, where)
            return "let go"
        return "own"
    if model.get("state") == "ready" and _answers(model.get("port")):
        if app.server.lend(model):
            log.info("uses the model of the other copy: %s", model.get("label"))
            return "borrowed"
        return "borrows"
    if app.server.lend(None):
        log.info("the other copy has no model any more")
        return "gone"
    return "nothing"


def make_room(app, where: Path | None = None, seconds: float = 40) -> None:
    """Before a copy loads a model of its own. His: the workshop lets go of its one. The workshop: not while his copy has one."""
    said = other(app, where) if _last["on"] or where else {}
    if not said.get("model"):
        return
    if which_copy.workshop(app.base):
        raise ValueError("Symphony has a model loaded, and the workshop uses that one too. Unload it there first, the graphics card has no room for two.")
    app.server.lend(None)
    end = time.monotonic() + seconds
    while other(app, where).get("model") and time.monotonic() < end:
        _last["wants"] = time.time()
        tell(app, where)
        time.sleep(.5)


def he_works(app, within: float, where: Path | None = None) -> bool:
    """Has he used the model in the other copy a moment ago?"""
    return bool(_last["on"] or where) and time.time() - float(other(app, where).get("his") or 0) < within


def his_tests(app, where: Path | None = None) -> bool:
    """Does his copy want the model for its own tests, or run them (web/idle_tests.py)? The workshop then parks its test and waits (12-27)."""
    return bool(_last["on"] or where) and which_copy.workshop(app.base) and other(app, where).get("tests") is True


def loop(app) -> None:
    while True:
        try:
            step(app)
        except Exception:
            log.exception("the shared model")
        time.sleep(EVERY)


def start(app) -> None:
    _last["on"] = True
    threading.Thread(target=loop, args=[app], daemon=True).start()
