"""Who may speak on the phone page. PAIRING: the PC shows a code (as a QR code). The phone never sends it: it sends a proof that it knows it, and both sides make the same long key out of it. So a code or key is in no log and no address line.
AFTER THAT every call is signed with that key (HMAC-SHA256) over what it asks, its content, a number that counts only once and a word of this start of the server. A call that was recorded and sent once more is worth nothing. No cookie: another web page in his browser could make it be sent along; a signature it can not make."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time

from .. import outside_keys
from . import kept

WRONG, WITHIN, OUT = 10, 600, 900                     # so many wrong calls in so many seconds = that address is not heard for so long
MOST = 20_000                                         # numbers that are remembered; then a new word is given out and the phone signs again
PHONES = 8


class No(Exception):
    """status, and what the phone is told. Never which part was wrong."""

    def __init__(self, status: int, text: str, **more) -> None:
        super().__init__(text)
        self.status, self.more = status, more


def mac(key: str, *parts: str) -> str:
    return hmac.new(key.encode(), "\n".join(parts).encode(), hashlib.sha256).hexdigest()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(str(a).encode("utf-8", "replace"), str(b).encode("utf-8", "replace"))


class Guard:
    """One for each time the page is open."""

    def __init__(self, base, keep) -> None:
        self.base, self.keep, self.lock = base, keep, threading.RLock()
        self.word, self.used, self.bad, self.keys, self.seen = secrets.token_hex(12), set(), {}, {}, {}

    # ---------- too many wrong ones ----------
    def shut(self, who: str) -> bool:
        with self.lock:
            rows = self.bad.get(who) or []
            return len(rows) >= WRONG and time.monotonic() - rows[-1] < OUT

    def wrong(self, who: str, why: str) -> None:
        with self.lock:
            now = time.monotonic()
            if len(self.bad) > 500:                   # somebody with many addresses must not fill the memory
                self.bad.clear()
            old = self.bad.get(who) or []
            self.bad[who] = [*(t for t in old if now - t < WITHIN), now][-WRONG:]
            if len(old) < WRONG:                      # written down for him, but not a thousand times
                self.keep.stranger(who, why)

    # ---------- the phones ----------
    def phones(self) -> list[dict]:
        return self.keep("phones") or []

    def pair(self, who: str, body: dict, label: str) -> dict:
        """{nonce, proof} -> {id, nonce, proof}: the same key on both sides, never sent."""
        nonce, proof = str(body.get("nonce") or ""), str(body.get("proof") or "")
        with self.lock:
            row = self.keep.code()
            if not row or not re.fullmatch(r"[0-9a-f]{32}", nonce):
                self.wrong(who, "tried to pair, but there was no open code")
                raise No(403, "This code does not count any more. Make a new one at the PC: Security, Trusted connections.")
            if not same(proof, mac(row["code"], "pair", nonce)):
                self.keep.put(code={**row, "tries": row["tries"] + 1})
                self.wrong(who, "tried to pair with a wrong code")
                raise No(403, "That is not the code. Look again, or make a new one at the PC.")
            self.keep.put(code=None)                  # right once, and then never again
            if len(self.phones()) >= PHONES:
                raise No(403, f"There are {PHONES} phones already. Remove one at the PC first.")
            id_, mine = secrets.token_hex(8), secrets.token_hex(16)
            key = mac(row["code"], "key", nonce, mine)
            outside_keys.put(self.base, f"phone.page.{id_}", key)
            self.keys[id_] = key
            self._write([*self.phones(), {"id": id_, "name": label, "since": time.time(), "seen": time.time()}])
            return {"id": id_, "nonce": mine, "proof": mac(key, "hello", nonce)}

    def _write(self, rows: list) -> None:
        self.keep.put(phones=rows, user="page" if rows else None, name=f"{len(rows)} phone{'s' if len(rows) > 1 else ''}" if rows else "")

    def drop(self, id_: str = "") -> None:
        """One phone, or all of them."""
        with self.lock:
            for p in [p for p in self.phones() if p["id"] == id_ or not id_]:
                outside_keys.remove(self.base, f"phone.page.{p['id']}")
                self.keys.pop(p["id"], None)
            self._write([p for p in self.phones() if id_ and p["id"] != id_])

    def _key(self, id_: str) -> str:
        if not any(p["id"] == id_ for p in self.phones()):      # looked up each time: a phone he removed is out at once
            return ""
        if id_ not in self.keys:
            try:
                self.keys[id_] = outside_keys.key(self.base, f"phone.page.{id_}")
            except ValueError:                        # Windows does not open it (another user, another PC)
                return ""
        return self.keys[id_]

    # ---------- each call ----------
    def check(self, who: str, method: str, path: str, head, body: bytes) -> str:
        """The number of the phone, or No."""
        id_, count, sign, word = (str(head.get(f"X-{n}") or "") for n in ("Phone", "Count", "Sign", "Word"))
        with self.lock:
            key = self._key(id_) if re.fullmatch(r"[0-9a-f]{16}", id_) else ""
            right = same(sign, mac(key or secrets.token_hex(32), method, path, word, count, hashlib.sha256(body).hexdigest()))
            if not key or not right or not re.fullmatch(r"[0-9a-f]{16,32}", count):
                self.wrong(who, "called without being paired")
                raise No(401, "This phone is not paired.")
            if not same(word, self.word):             # the app was started anew: the phone signs again with the new word
                raise No(409, "Once more.", word=self.word)
            if (id_, count) in self.used:
                self.wrong(who, "sent a recorded call once more")
                raise No(403, "That call was here already.")
            self.used.add((id_, count))
            if len(self.used) > MOST:
                self.word, self.used = secrets.token_hex(12), set()
            if time.time() - self.seen.get(id_, 0) > 60:
                self.seen[id_] = time.time()
                self.keep.put(phones=[{**p, "seen": time.time()} if p["id"] == id_ else p for p in self.phones()])
        return id_
