"""THE FIRST START OF A NEW INSTALLATION (12-30 21:02, a version for others): the installer leaves the mark config/new_here. Chats and projects then stand inside Symphony's own folder, and some rows begin more careful than in the app's usual values, which suit the one it was built with.
Every one of them is an ordinary setting: it stands on its page and can be changed. A copy without the mark is never touched."""
from __future__ import annotations

import json
from pathlib import Path

MARK = "new_here"
# he has not met the app yet: it asks where the usual value is "go ahead" with something that leaves the PC or can not be taken back
CAREFUL = {"browser.sites": "ask", "browser.clip": "ask", "browser.unknown": "ask", "browser.post": "ask", "browser.account": "ask", "browser.terms": "ask", "browser.delete": "ask", "browser.confirm": "ask", "do.discard": "ask"}


def settle(base, settings) -> bool:
    base = Path(base)
    mark, home = base / "config" / MARK, base / "config" / "home.json"
    if not mark.is_file():
        return False
    if not home.is_file():
        for name in ("Chats", "Projects"):
            (base / name).mkdir(exist_ok=True)
        home.write_text(json.dumps({"chats": str(base / "Chats"), "work": str(base / "Projects")}, indent=1), encoding="utf-8")
    agent = settings.load().get("agent") or {}
    settings.update(agent={**CAREFUL, **agent})
    mark.unlink()
    return True
