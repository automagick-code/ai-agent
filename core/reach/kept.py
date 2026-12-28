"""What is kept for the ways to his phone. config/reach.json: which are on, and his fields; tokens and passwords are locked by Windows (core/outside_keys.py). phone.json beside his chats: who is trusted, how far it has read, what waits to be sent, strangers."""
from __future__ import annotations

import hmac
import secrets
import time
from pathlib import Path

from .. import home, options, outside_keys
from ..store import JsonStore

CODE_LIVES, TRIES = 600, 5                            # seconds; wrong codes until a new one is needed
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"           # none that look alike


def config(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "reach.json", {"ways": {}, "first": "", "note": False})


def state(base) -> JsonStore:
    return JsonStore(home.kept(base) / "phone.json", {"ways": {}, "outbox": [], "strangers": []})


def opt(base, way: str = "") -> options.Options:
    """The settings; way: as they count for this one connection (own.py)."""
    got = options.Options(JsonStore(Path(base) / "config" / "settings.json").load())
    mine = conf(base, way).get("own") if way else None
    if isinstance(mine, dict):
        got.saved = {**got.saved, **{k: v for k, v in mine.items() if k.startswith("phone.")}}
    return got


def conf(base, way: str) -> dict:
    row = config(base).load()["ways"].get(way)
    return row if isinstance(row, dict) else {}


def configure(base, way: str, **values) -> None:
    config(base).change(lambda now: {"ways": {**now["ways"], way: {**(now["ways"].get(way) or {}), **values}}})


def secret(base, way: str, field: str) -> str:
    return outside_keys.key(base, f"phone.{way}.{field}")


def put_secret(base, way: str, field: str, text: str) -> None:
    name, text = f"phone.{way}.{field}", "".join(str(text or "").split())      # app passwords are shown in groups of four
    outside_keys.put(base, name, text) if text else outside_keys.remove(base, name)


def there(base, way: str, field: str) -> bool:
    return outside_keys.there(base, f"phone.{way}.{field}")


class State:
    """What belongs to one way."""

    def __init__(self, base, way: str) -> None:
        self.base, self.way, self.store = base, way, state(base)

    def __call__(self, name: str, usual=None):
        return (self.store.load()["ways"].get(self.way) or {}).get(name, usual)

    def put(self, **values) -> None:
        self.store.change(lambda now: {"ways": {**now["ways"], self.way: {**(now["ways"].get(self.way) or {}), **values}}})

    # ---------- the code that makes him known ----------
    def new_code(self, signs: int = 8, lives: int = CODE_LIVES) -> str:
        code = "".join(secrets.choice(LETTERS) for _ in range(signs))
        self.put(code={"code": code, "ends": time.time() + lives, "tries": 0})
        return code

    def code(self) -> dict | None:
        row = self("code")
        return row if row and row["ends"] > time.time() and row["tries"] < TRIES else None

    def is_code(self, text: str) -> bool:
        """Right once, and then never again."""
        row = self.code()
        if not row:
            return False
        said = "".join(str(text).upper().split()).replace("-", "")
        if hmac.compare_digest(said.encode("utf-8", "replace"), row["code"].encode()):
            self.put(code=None)
            return True
        if len(said) == len(row["code"]):             # a try, not just any message
            self.put(code={**row, "tries": row["tries"] + 1})
        return False

    def stranger(self, who: str, why: str) -> None:
        """Somebody it does not listen to. He sees who and how often, never what they wrote. Only while he has switched that on."""
        if config(self.base).load()["note"] is not True:
            return
        who, why = " ".join(str(who).split())[:80] or "nobody", why[:160]

        def note(now):
            rows = [r for r in now["strangers"] if (r["way"], r["who"], r["why"]) != (self.way, who, why)]
            n = sum(r["n"] for r in now["strangers"]) - sum(r["n"] for r in rows)
            return {"strangers": [{"way": self.way, "who": who, "why": why, "n": n + 1, "at": time.time()}, *rows][:50]}
        self.store.change(note)
