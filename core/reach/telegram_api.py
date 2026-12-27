"""The few calls of Telegram's bot service that are needed (core.telegram.org/bots/api), with nothing but Python's own urllib. No error text ever holds the token."""
from __future__ import annotations

import json
import uuid
import urllib.error
import urllib.request

from .way import Later, Wrong

SERVER = "https://api.telegram.org"
FETCH = 20_000_000                                    # Telegram gives a bot files up to 20 MB
SEND, PICTURE = 50_000_000, 10_000_000                # and takes files up to 50 MB, pictures up to 10 MB


class Conflict(Later):
    """409: somebody else asks for the messages of this bot too."""


def _open(url: str, data: bytes | None, kind: str, seconds: float) -> bytes:
    request = urllib.request.Request(url, data=data, headers={"Content-Type": kind} if data else {})
    try:
        with urllib.request.urlopen(request, timeout=seconds) as r:
            return r.read(FETCH + 1)
    except urllib.error.HTTPError as exc:
        try:
            told = json.loads(exc.read(20_000))
        except (ValueError, OSError):
            told = {}
        said = str(told.get("description") or f"error {exc.code}")[:200]
        if exc.code in (401, 404):
            raise Wrong("Telegram does not know this token. Copy it again from BotFather, the whole line with the numbers and the colon.") from None
        if exc.code == 409:
            raise Conflict(f"Another program reads the messages of this bot too, and only one can. Close it, or make a bot of its own for Symphony. Telegram says: {said}") from None
        if exc.code == 429:
            raise Later("Telegram wants a pause.", float((told.get("parameters") or {}).get("retry_after") or 30)) from None
        if exc.code == 403:
            raise Later("You have blocked the bot, or never pressed Start in its chat.", 300) from None
        raise OSError(f"Telegram: {said}") from None
    except (OSError, ValueError) as exc:              # ValueError: a token with odd signs makes no address
        raise OSError(f"Telegram could not be reached ({type(getattr(exc, 'reason', exc)).__name__})") from None


class Bot:
    def __init__(self, token: str, server: str = "") -> None:
        self._token, self.server = token, server or SERVER

    def call(self, name: str, seconds: float = 30, **values):
        data = json.dumps({k: v for k, v in values.items() if v is not None}).encode()
        return self._result(_open(f"{self.server}/bot{self._token}/{name}", data, "application/json", seconds))

    def _result(self, raw: bytes):
        try:
            told = json.loads(raw)
        except ValueError:
            raise OSError("Telegram gave an odd answer") from None
        if not isinstance(told, dict) or told.get("ok") is not True:
            raise OSError("Telegram said no")
        return told.get("result")

    def fetch(self, file_id: str, most: int) -> bytes:
        path = str((self.call("getFile", file_id=file_id) or {}).get("file_path") or "")
        try:
            data = _open(f"{self.server}/file/bot{self._token}/{path}", None, "", 120)
        except Wrong:                                 # the token was fine a moment ago: only this file is not there any more
            raise OSError("Telegram does not have it any more") from None
        if len(data) > min(most, FETCH):
            raise ValueError("too big")
        return data

    def upload(self, name: str, field: str, file: str, data: bytes, **values) -> None:
        """A file as a form, the way a browser sends one."""
        line = uuid.uuid4().hex
        head = "".join(f"--{line}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n" for k, v in values.items() if v not in (None, ""))
        safe = file.replace('"', "'").replace("\r", " ").replace("\n", " ")
        body = f"{head}--{line}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{safe}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode() + data + f"\r\n--{line}--\r\n".encode()
        self._result(_open(f"{self.server}/bot{self._token}/{name}", body, f"multipart/form-data; boundary={line}", 300))
