"""The agent's own browser: the Chrome, Edge or Brave of this PC, started with an empty profile of its own (config/agent-browser), in a window he can see.

Never his profile. Every connection goes through webguard (public addresses only). It says what it is: a browser steered by a program (--enable-automation), with nothing that hides it.
The rest (one at a time, the random port on 127.0.0.1, no downloads) is as in hubbrowser.py."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import devtools, headless, hubbrowser, webguard

NONE = "No Chrome, Edge or Brave was found on this PC, so the agent has no browser of its own."
# nothing of his: no Windows account that signs in by itself, no saving of passwords, no filling in
PREFS = {"credentials_enable_service": False, "credentials_enable_autosignin": False, "signin": {"allowed": False, "allowed_on_next_startup": False},
         "profile": {"password_manager_enabled": False}, "autofill": {"enabled": False, "profile_enabled": False, "credit_card_enabled": False}, "edge": {"services": {"signin_scoped": False}}}
DROP = ("--headless", "--disable-gpu", "--deny-permission-prompts", "--window-size", "about:blank")


def find() -> str:
    """Chrome first: Edge likes to sign in with the Windows account by itself."""
    if os.name != "nt":
        return headless.find()
    roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    order = sorted(headless._PLACES, key=lambda p: ("chrome.exe" not in p, "msedge" not in p))
    return next((str(Path(root) / place) for place in order for root in roots if root and (Path(root) / place).is_file()), "")


def _connect(host: str, port: int):
    """Public addresses, and beside them only the pages this job made itself (job_pages.py)."""
    from . import job_pages
    return job_pages.connect(host, port) or webguard.Guard._connect(host, port)


class OwnBrowser(hubbrowser.HubBrowser):
    def __init__(self, base, exe: str | None = None, guard=None) -> None:
        super().__init__(base, exe, guard)
        self.profile = self.base / "config" / "agent-browser"
        self.closed_popups, self.by_hand = 0, False   # by_hand: he works in it himself (by_hand.py)

    def exe(self) -> str:
        return self._exe if self._exe is not None else find()

    def args(self, exe: str) -> list[str]:
        kept = [a for a in super().args(exe) if not a.startswith(DROP)]
        return kept + ["--enable-automation", "--allow-browser-signin=false", "--disable-features=msImplicitSignin,msEdgeIdentityFre", "--hide-crash-restore-bubble", "--window-size=1200,900", "about:blank"]

    def _reap(self, process) -> None:
        """It stays open until the job, he or the app closes it: he may be doing something in it."""

    def _start(self) -> devtools.Browser:
        with self._lock:
            if not self.exe():
                raise ValueError(NONE)
            self.guard = self.guard or webguard.Guard(_connect)
            prefs = self.profile / "Default" / "Preferences"
            if not prefs.exists():
                prefs.parent.mkdir(parents=True, exist_ok=True)
                prefs.write_text(json.dumps(PREFS), encoding="utf-8")
            try:
                cdp = super()._start()
            except ValueError as exc:
                raise ValueError(str(exc).replace("hidden browser", "agent's browser")) from None
            cdp.on("Target.targetDestroyed", lambda p, _s: self.pages.discard(p.get("targetId")))
            self.by_hand = False
            (self.profile / "DevToolsActivePort").unlink(missing_ok=True)      # nobody else needs to know the port
            return cdp

    def _popup(self, params: dict, session: str) -> None:
        if self.by_hand:
            return
        info = params.get("targetInfo", {})
        if info.get("type") == "page" and info.get("openerId") and info["targetId"] not in self.pages:
            self.closed_popups += 1
        super()._popup(params, session)

    def tab(self) -> tuple[str, str]:
        """(target, session): the empty tab it started with, or a new one."""
        cdp = self.start()
        with self._lock:
            rows = cdp.call("Target.getTargets").get("targetInfos", [])
            free = next((t["targetId"] for t in rows if t.get("type") == "page" and t.get("url") == "about:blank" and t["targetId"] not in self.pages), None)
            target = free or cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            self.pages.add(target)
        return target, cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]


def leftover(command: str) -> bool:
    """Does a command reach for this browser or the kept passwords past the app? (policy.py refuses it.)"""
    return bool(re.search(r"browser_passwords|config[\\/]+agent-browser|DevToolsActivePort|CryptUnprotectData|(?:secret_box|pass_store)\s*(?:\.\s*(?!py\b)\w+|import)|import\s+(?:[\w,\s]*\b)?(?:secret_box|pass_store)|/api/browser\b", command, re.I))


_own: dict[str, OwnBrowser] = {}


def of(base) -> OwnBrowser:
    """The one of this app."""
    return _own.setdefault(str(base), OwnBrowser(base))


def peek(base) -> OwnBrowser | None:
    return _own.get(str(base))


__all__ = ["OwnBrowser", "find", "leftover", "of", "peek"]
