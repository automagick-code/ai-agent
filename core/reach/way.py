"""What a way to his phone has to be able to do. line.py and the page know only this; a third way is one more file way_NAME.py with a class Way(way.Way)."""
from __future__ import annotations

import importlib
import pkgutil
import re
from dataclasses import dataclass, field


class Wrong(Exception):
    """It can not work like this and he has to do something: a wrong token, a wrong password. It is not tried again by itself."""


class Later(Exception):
    """Not now, and hurrying makes it worse. seconds: how long to leave it alone."""

    def __init__(self, text: str, seconds: float = 60) -> None:
        super().__init__(text)
        self.seconds = seconds


@dataclass
class Got:
    """One message that is surely from him. text: his own words. outside: [(what it is, text)] that only came along: forwarded, quoted. It is content, never his order."""
    text: str = ""
    at: float = 0.0
    outside: list = field(default_factory=list)
    files: list = field(default_factory=list)         # [(name, bytes)]
    voice: bytes = b""                                # his own voice, not yet read
    answer: tuple | None = None                       # (number of the question, True or False): he pressed a button, or answered the mail that asked
    notes: list = field(default_factory=list)         # what could not be fetched, in words for him


class Way:
    id = title = about = ""
    steps: tuple = ()                                 # how he sets it up, in plain words
    open = ""                                         # who else could read along; stands on the page as it is
    pairing = ""                                      # what he does with the code
    fields: tuple = ()                                # what he fills in: {"id", "label", "help", "secret", "hint"}
    LONGEST = 3900                                    # of one message
    CODE = (8, 600)                                   # the code for pairing: how many signs, and how many seconds it counts
    LIVE, AGAIN, line = False, 120, None              # he sees what it is doing without a message; the longest wait in seconds before the next try; its line.Line

    def __init__(self, base, conf: dict, secret, keep) -> None:
        """conf: his fields that are no secrets. secret(id) -> str. keep: kept.State of this way."""
        self.base, self.conf, self.secret, self.keep = base, conf, secret, keep

    def missing(self) -> str:
        """What he still has to fill in, "" = nothing."""
        return next((f"Fill in: {f['label']}." for f in self.fields if not f.get("free") and not (self.secret(f["id"]) if f.get("secret") else str(self.conf.get(f["id"]) or "").strip())), "")

    def listen(self, stop, got, state) -> None:
        """Works until stop.is_set(). got(Got) for each message that is surely his; state(text) when it is connected. Raises OSError (tried again), Later or Wrong."""
        raise NotImplementedError

    def say(self, text: str, ask: str = "") -> None:
        """To him. ask: the number of a question; he can answer it with yes or no."""
        raise NotImplementedError

    def file(self, name: str, data: bytes, text: str = "") -> None:
        raise NotImplementedError

    def busy(self) -> None:
        """A sign that it is being worked on, where there is one."""

    def forget(self, phone: str = "") -> None:
        """What else has to go when he takes the pairing back. phone: only this one, where a way knows several."""

    def shown(self) -> dict:
        """What the page on the PC shows beside the usual."""
        return {}

    def look(self) -> None:
        """Look now, not only at the next time."""


def every() -> dict[str, type]:
    """id -> class, the files way_*.py in this folder."""
    out = {}
    for m in sorted(pkgutil.iter_modules([str(__file__).replace("\\", "/").rsplit("/", 1)[0]]), key=lambda m: ("way_telegram", "way_page", "way_mail", "way_flow").index(m.name) if m.name in ("way_telegram", "way_page", "way_mail", "way_flow") else 9):
        if m.name.startswith("way_"):
            cls = importlib.import_module(f"{__package__}.{m.name}").Way
            out[cls.id] = cls
    return out


def plain(text: str) -> str:
    """The model writes for a page; on the phone the signs would only stand in the way."""
    text = re.sub(r"(?m)^#{1,6}\s+", "", str(text))
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\[([^\]\n]+)\]\((https?://[^)\s]+)\)", r"\1: \2", text)
    return re.sub(r"(?m)^```\w*\n?", "", text).strip()


def _long(text: str) -> int:
    return len(text.encode("utf-16-le", "replace")) // 2      # Telegram counts like that


def pieces(text: str, most: int) -> list[str]:
    """A long text in parts, cut between paragraphs, lines or words."""
    out, rest = [], text.strip()
    while _long(rest) > most:
        end = most
        while _long(rest[:end]) > most:
            end -= max(1, (_long(rest[:end]) - most + 1) // 2)
        part = rest[:end]
        at = next((n for sign in ("\n\n", "\n", ". ", " ") if (n := part.rfind(sign)) > end // 2), end - 1) + 1
        out.append(rest[:at].rstrip())
        rest = rest[at:].lstrip()
    return [p for p in [*out, rest] if p]
