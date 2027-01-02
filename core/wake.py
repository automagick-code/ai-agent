"""HIS BROWSER IS CLOSED, and a job needs it: the app opens it, minimized, behind his windows (his word 01-01 13:25: "his regular browser first, opened when closed"). It starts as it always does, with his tabs and his logins; nothing comes to the front.
Only the browser the extension was in before. Never the workshop's copy, never one that is running (the extension is off there then), and not again for a while: when he closes it, it stays closed.
A running browser of this kind keeps a file "lockfile" in its folder of profiles; Windows takes it away when the browser ends, however it ends. Hidden ones of the app have folders of their own, so they do not count."""
from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from pathlib import Path

from . import bridge, ext_lock, headless, which_copy
from .store import JsonStore

log = logging.getLogger(__name__)
WAIT, REST = 30, 900                                  # seconds until the extension has to answer; until it may be opened once more
KINDS = {"brave": ("brave.exe", r"BraveSoftware\Brave-Browser\User Data"), "edge": ("msedge.exe", r"Microsoft\Edge\User Data"), "chrome": ("chrome.exe", r"Google\Chrome\User Data")}
_one = threading.Lock()
_last = {"at": -1e9}


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "browser_last.json")


def remember(base, browser: str) -> None:
    """The extension said hello from this browser."""
    kind = next((k for k in KINDS if k in str(browser).lower()), "")
    if kind and _store(base).load().get("kind") != kind:
        _store(base).change(lambda _d: {"kind": kind})


def _program(base) -> tuple[str, Path] | None:
    """(the program, its folder of profiles) of the browser that had the extension."""
    kind = str(_store(base).load().get("kind") or "")
    if os.name != "nt" or kind not in KINDS:
        return None
    exe, profiles = KINDS[kind]
    place = next((p for p in headless.places() if p.lower().endswith(exe)), "")
    return (place, Path(os.environ.get("LOCALAPPDATA", "")) / profiles) if place else None


def why_not(access) -> str:
    """"" = it can be opened now."""
    if access.opt("browser.on") is not True or access.opt("browser.wake") is not True:
        return "his browser is closed, and opening it is switched off"
    if which_copy.workshop(access.base) or not ext_lock.secret(access.base) or not (found := _program(access.base)):
        return "his browser is closed"
    if (found[1] / "lockfile").exists():
        return "his browser is open, but the extension in it does not answer"
    if time.monotonic() - _last["at"] < REST:
        return "his browser was closed again a short while ago, so it stays closed for now"
    return ""


def _start(program: str) -> None:
    info = subprocess.STARTUPINFO()
    info.dwFlags, info.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 7      # minimized, and the window he works in keeps the front
    subprocess.Popen([program], startupinfo=info, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)      # no jobkill: it stays when the app ends


def up(access) -> str:
    """Is it there, or can it be opened? "" = it is there now; else why not."""
    from . import live
    with _one:                                        # two jobs at once: it is opened once
        if bridge.there():
            return ""
        if why := why_not(access):
            return why
        program = _program(access.base)[0]
        _last["at"] = time.monotonic()
        log.info("his browser is closed, a job needs it: %s", program)
        try:
            _start(program)
        except OSError as exc:
            return f"his browser could not be opened ({exc})"
        end = time.monotonic() + WAIT
        while not bridge.there() and time.monotonic() < end and not live.stopped():
            time.sleep(.3)
        return "" if bridge.there() else "his browser was opened, but the extension in it did not answer in time"
