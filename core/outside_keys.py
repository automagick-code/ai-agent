"""The keys of the outside services, locked by Windows (secret_box.py). The page can set and remove one and sees only that it is there and its last 4 characters.
key() is for outside_send.py and outside_clean.py alone. The file is called credentials.json, so the row "Keys and passwords" on the Permissions tab keeps the model away from it."""
from __future__ import annotations

import re
from pathlib import Path

from . import secret_box
from .store import JsonStore


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "credentials.json")


def _rows(base) -> dict:
    return {k: v for k, v in _store(base).load().items() if isinstance(v, dict) and isinstance(v.get("sealed"), str)}


def there(base, service: str) -> bool:
    return service in _rows(base)


def last4(base) -> dict[str, str]:
    """For the page: service -> the last 4 characters."""
    return {k: str(v.get("last4") or "") for k, v in _rows(base).items()}


def put(base, service: str, text) -> None:
    text = str(text or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{8,500}", text):      # also: nothing that could break the head of a request, whose error would show it
        raise ValueError("That is no key: 8 to 500 characters, no blanks.")
    try:
        sealed = secret_box.seal(text)
    except secret_box.SecretError as exc:
        raise ValueError(f"The key was not kept: {exc}.") from None
    _store(base).update(**{service: {"sealed": sealed, "last4": text[-4:] if len(text) >= 16 else ""}})


def remove(base, service: str) -> None:
    store = _store(base)
    if store.path.is_file():
        with store._lock:
            store.save({k: v for k, v in store.load().items() if k != service})


def key(base, service: str) -> str:
    """The key itself, "" = none. ValueError when Windows does not open it (another user, another PC)."""
    row = _rows(base).get(service)
    if not row:
        return ""
    try:
        return secret_box.open_(row["sealed"])
    except (secret_box.SecretError, ValueError):
        raise ValueError("Windows could not open the kept key. Set it again under Security, Connections.") from None
