"""What was said on the phone page, kept in phone_page.json beside his chats: the phone asks for what is new since number N. And the chats it may show: those of the app, with what was written on the phone sorted in between."""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from .. import chatstore, home
from ..store import JsonStore
from . import talk

MOST, FILES, SHOWN = 300, 30, 80                      # rows; files for him; messages of a chat the phone gets


class Feed:
    def __init__(self, base) -> None:
        self.base, self.news = Path(base), threading.Condition()
        self.store = JsonStore(home.kept(base) / "phone_page.json", {"last": 0, "rows": []})

    def rows(self, chat: str | None = None, after: int = 0) -> list[dict]:
        return [r for r in self.store.load()["rows"] if r["v"] > after and chat in (None, r["chat"])]

    def last(self) -> int:
        return self.store.load()["last"]

    def put(self, who: str, text: str, chat: str, **more) -> int:
        """who: "me" (he) or "it". v grows with every change, so a phone that asks for what is newer gets changed rows too."""
        def add(now: dict) -> dict:
            n = now["last"] + 1
            return {"last": n, "rows": [*now["rows"], {"n": n, "v": n, "at": time.time(), "who": who, "text": str(text)[:60_000], "chat": chat, **more}][-MOST:]}
        n = self.store.change(add)["last"]
        self.ring()
        return n

    def answered(self, number: str, yes: bool) -> None:
        self.store.change(lambda now: {"last": now["last"] + 1, "rows": [{**r, "said": yes, "v": now["last"] + 1} if r.get("ask") == number else r for r in now["rows"]]})
        self.ring()

    def ring(self) -> None:
        with self.news:
            self.news.notify_all()

    # ---------- files for him ----------
    def file(self, name: str, data: bytes, text: str, chat: str) -> None:
        place = home.kept(self.base) / "phone_files"
        place.mkdir(parents=True, exist_ok=True)
        path = place / f"{time.time_ns()}.bin"
        path.write_bytes(data)
        for old in sorted(place.glob("*.bin"))[:-FILES]:
            old.unlink(missing_ok=True)
        self.put("it", text, chat, file={"name": re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[-100:] or "file", "size": len(data), "id": path.stem})

    def fetch(self, id_: str) -> bytes | None:
        """Only by a number that stands in a row."""
        if not any((r.get("file") or {}).get("id") == id_ for r in self.rows()):
            return None
        try:
            return (home.kept(self.base) / "phone_files" / f"{id_}.bin").read_bytes()
        except OSError:
            return None

    # ---------- his chats ----------
    def _saved(self) -> list[dict]:
        return [c for c in chatstore.load(self.base) if isinstance(c, dict) and c.get("id") and not str(c["id"]).startswith("try")]

    def chats(self, now: str) -> list[dict]:
        """[{id, title, at}], the newest first."""
        out = {}
        for c in self._saved():
            at = max((float(m["time"]) / 1000 for m in c.get("messages") or [] if isinstance(m, dict) and isinstance(m.get("time"), (int, float))), default=0)
            out[str(c["id"])] = {"id": str(c["id"]), "title": " ".join(str(c.get("title") or "Chat").split())[:80], "at": at}
        for r in self.rows():
            if r["chat"]:
                one = out.setdefault(r["chat"], {"id": r["chat"], "title": "", "at": 0})
                one["at"] = max(one["at"], r["at"])
                if not one["title"] and r["who"] == "me":
                    one["title"] = " ".join(r["text"].split())[:80]
        for c in out.values():
            c["title"] = c["title"] or "New chat"
        return sorted((c for c in out.values() if c["at"] or c["id"] == now), key=lambda c: -c["at"])

    def saved(self, chat: str) -> list[dict]:
        """The messages the app's page has of this chat: [{who, text, at}]."""
        c = next((c for c in self._saved() if str(c["id"]) == chat), {})
        return [{"who": "me" if m.get("role") == "user" else "it", "text": str(m.get("content") or ("(a picture)" if m.get("pics") else "")).split("\n__NOTE__")[0], "at": float(m.get("time") or 0) / 1000}
                for m in c.get("messages") or [] if isinstance(m, dict) and m.get("role") in ("user", "assistant") and str(m.get("content") or "").strip()]

    def chat(self, chat: str) -> list[dict]:
        """Both together. What came from the phone stands in the app's chat too: it is shown once."""
        mine = self.rows(chat)
        had = {(r["who"], _same(r["text"])) for r in mine}
        rest = [{**m, "n": 0, "v": 0, "chat": chat} for m in self.saved(chat) if (m["who"], _same(m["text"])) not in had]
        return sorted([*rest, *mine], key=lambda r: r["at"])[-SHOWN:]


def _same(text: str) -> str:
    return " ".join(str(text).split("\n\n(From the app: He sent along")[0].split())


def open_chat(keep, feed: Feed, chat: str) -> None:
    """From now on the phone goes on in this chat."""
    if not any(c["id"] == chat for c in feed.chats("")):
        raise ValueError("There is no such chat any more.")
    log = [{"role": "user" if m["who"] == "me" else "assistant", "content": m["text"][:20_000]} for m in feed.saved(chat)[-talk.MOST:]]
    keep.put(chat=chat, log=log, begun=time.strftime("%b %d, %H:%M"))
