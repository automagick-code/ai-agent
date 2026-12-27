"""The lock between the app and the extension in his browser (12-26, his word: nothing else may use this line).

extension/pair.json holds a code that is good ONCE. At the first contact both sides make a secret out of it and of two numbers they throw; the code is gone then. The secret stays in the extension's own storage and here, locked by
Windows (config/browser_line.json). It never goes over the line: every question and every answer only carries a sign made with it. So a program that listens on the app's address can not give orders to the browser, and one that knows
the address can not take any. What it does not stop: a program with his own Windows rights that reads the browser's own storage; that one could read his cookies too."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
from pathlib import Path

from . import secret_box

APART = 90                                            # seconds the two clocks may differ (it is the same PC)
GOOD = 1800                                           # seconds a new code can be used, when there is a secret already
_lock = threading.RLock()
_new: dict[str, str] = {}                             # base -> the secret just made, until the extension has used it
_used: dict[str, float] = {}


def sign(secret: str, *parts: str) -> str:
    return hmac.new(secret.encode(), "\n".join(parts).encode("utf-8"), hashlib.sha256).hexdigest()


def same(a, b) -> bool:
    return hmac.compare_digest(str(a or "").encode(), str(b or "").encode())


def _file(base) -> Path:
    return Path(base) / "config" / "browser_line.json"


def _pair(base) -> Path:
    return Path(base) / "extension" / "pair.json"


def seal(text: str) -> str:
    return secret_box.seal(text) if sys.platform == "win32" else "plain:" + text      # the tests also run elsewhere


def unseal(text: str) -> str:
    return text[6:] if text.startswith("plain:") and sys.platform != "win32" else secret_box.open_(text)


def _write(file: Path, data: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    temp.replace(file)


def _read(file: Path) -> dict:
    try:
        got = json.loads(file.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def secret(base) -> str:
    try:
        return unseal(str(_read(_file(base)).get("sealed") or ""))
    except (secret_box.SecretError, ValueError):
        return ""


def invite(base, port: int = 0) -> None:
    """A new code for the extension: at the first start, and when he puts it in once more (page "Your browser")."""
    if not (Path(base) / "extension" / "manifest.json").is_file():
        return
    with _lock:
        old = _read(_pair(base))
        if not (old.get("code") and time.time() < old.get("till", 0) - 300):
            old = {"code": secrets.token_urlsafe(32), "till": time.time() + GOOD}
        _write(_pair(base), {**old, "port": port or old.get("port") or _read(_pair(base)).get("port") or 0})


def prepare(base, port: int) -> None:
    """At the start: the address for the extension, and a code when there is no secret yet."""
    if not (Path(base) / "extension" / "manifest.json").is_file():
        return
    if secret(base):
        _write(_pair(base), {"port": port})
    else:
        invite(base, port)


def pair(base, body: dict) -> dict:
    with _lock:
        now, nonce = _read(_pair(base)), str(body.get("nonce") or "")
        code = str(now.get("code") or "")
        if not code or len(nonce) < 16 or secret(base) and time.time() > now.get("till", 0) or not same(body.get("proof"), sign(code, "pair", nonce)):
            raise PermissionError("no")
        mine = secrets.token_hex(16)
        _new[str(base)] = made = sign(code, "secret", nonce, mine)
        return {"nonce": mine, "proof": sign(made, "app", nonce)}


def _fits(key: str, path: str, head, text: str) -> bool:
    return bool(key) and same(head.get("X-Ext-Sign"), sign(key, "ask", path, str(head.get("X-Ext-Time") or ""), str(head.get("X-Ext-Nonce") or ""), text))


def opened(base, path: str, head, text: str) -> str:
    """The secret this question was signed with, "" = it is not from the extension. Each question counts once."""
    try:
        apart = abs(time.time() - int(head.get("X-Ext-Time") or 0) / 1000)
    except ValueError:
        return ""
    nonce = str(head.get("X-Ext-Nonce") or "")
    if apart > APART or len(nonce) < 16:
        return ""
    with _lock:
        key, fresh = secret(base), _new.get(str(base), "")
        if _fits(fresh, path, head, text):            # it has the new one: from now on only that, and the code is gone
            _write(_file(base), {"sealed": seal(fresh)})
            _write(_pair(base), {"port": _read(_pair(base)).get("port") or 0})
            _new.pop(str(base), None)
            for old in ("config/browser_extension_key", "extension/key.js"):      # of version 1.1
                (Path(base) / old).unlink(missing_ok=True)
            key = fresh
        elif not _fits(key, path, head, text):
            return ""
        for old in [n for n, at in _used.items() if time.time() - at > 3 * APART]:
            del _used[old]
        if nonce in _used:
            return ""
        _used[nonce] = time.time()
        return key


def answer(key: str, nonce: str, text: str) -> str:
    return sign(key, "answer", str(nonce), text)
