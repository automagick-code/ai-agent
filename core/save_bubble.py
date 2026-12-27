"""After the app has made a new password and the account was made, his browser asks in a small window of its own whether to keep it. This presses Save there, through Windows, without the mouse (his word, 12-26 22:53).
Narrow on purpose: only in the seconds after a password the app itself typed, only a small window of a browser, only when it speaks of a password, only the button that saves. Everything else in his browser stays untouched."""
from __future__ import annotations

import re
import time

from . import his_browser

SAVE = re.compile(r"\s*(?:save|save password|speichern|enregistrer|guardar|salva|salvar|opslaan)\s*", re.I)
ABOUT = re.compile(r"pass ?word|passwort|kennwort|mot de passe|contrase|senha|wachtwoord", re.I)
WIDE, HIGH = 760, 640                                 # pixels: the question is small, the browser itself is not looked into


def press(desk, seconds: float = 10, sleep=time.sleep) -> bool:
    """True = pressed. desk: core/desktop.py."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for w in desk.small_windows(WIDE, HIGH):
            if not his_browser.is_browser(desk.program(w)):
                continue
            rows = desk.controls(w)
            if not any(ABOUT.search(str(c.get("name") or "")) for c in rows):
                continue
            button = next((c for c in rows if c.get("type") == "Button" and SAVE.fullmatch(str(c.get("name") or "")) and c.get("on", True)), None)
            if button and desk.act(w, button, None):
                return True
        sleep(.7)
    return False
