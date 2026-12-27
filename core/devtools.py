"""Talks to a Chromium browser over its DevTools protocol: a small WebSocket client and request / answer / event handling. Standard library only.

Events are handled one after the other on their own thread, so a handler may itself ask the browser something."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import queue
import socket
import struct
import threading
import time
import urllib.parse
from typing import Callable

_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class Gone(ValueError):
    """The browser is no longer there."""


def _mask(data: bytes, key: bytes) -> bytes:
    n = len(data)
    return (int.from_bytes(data, "big") ^ int.from_bytes((key * (n // 4 + 1))[:n], "big")).to_bytes(n, "big") if n else b""


class Socket:
    """One WebSocket, client side (RFC 6455): text messages only."""

    def __init__(self, url: str, timeout: float = 15) -> None:
        parts = urllib.parse.urlsplit(url)
        self.sock = socket.create_connection((parts.hostname, parts.port or 80), timeout=timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {parts.path or '/'} HTTP/1.1\r\nHost: {parts.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.file = self.sock.makefile("rb")
        status = self.file.readline()
        headers = {}
        while (line := self.file.readline().strip()):
            name, _, value = line.decode("latin-1").partition(":")
            headers[name.lower()] = value.strip()
        want = base64.b64encode(hashlib.sha1((key + _GUID).encode()).digest()).decode()
        if b" 101 " not in status or headers.get("sec-websocket-accept") != want:
            self.close()
            raise Gone("the hidden browser did not accept the connection")
        self.sock.settimeout(None)
        self._lock = threading.Lock()

    def _frame(self, code: int, data: bytes) -> None:
        n = len(data)
        size = bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n)
        key = os.urandom(4)
        with self._lock:
            self.sock.sendall(bytes([0x80 | code]) + size + key + _mask(data, key))

    def send(self, text: str) -> None:
        self._frame(1, text.encode("utf-8"))

    def _exactly(self, n: int) -> bytes:
        data = self.file.read(n)
        if len(data or b"") < n:
            raise Gone("the hidden browser closed the connection")
        return data

    def receive(self) -> str:
        """The next whole message. Answers pings by itself."""
        whole = b""
        while True:
            first, second = self._exactly(2)
            n = second & 0x7F
            if n > 125:
                n = struct.unpack(">H", self._exactly(2))[0] if n == 126 else struct.unpack(">Q", self._exactly(8))[0]
            data = self._exactly(n)
            code = first & 0x0F
            if code == 8:
                raise Gone("the hidden browser closed the connection")
            if code == 9:
                self._frame(10, data)
            elif code in (0, 1, 2):
                whole += data
                if first & 0x80:
                    return whole.decode("utf-8", "replace")

    def close(self) -> None:
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


class Browser:
    """call() asks and waits, send() does not wait. on(method, handler) hears events: handler(params, session)."""

    def __init__(self, url: str) -> None:
        self.socket = Socket(url)
        self.alive = True
        self._n = 0
        self._lock = threading.Lock()
        self._waiting: dict[int, queue.Queue] = {}
        self._handlers: dict[str, list[Callable]] = {}
        self._events: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._dispatch, daemon=True).start()

    def on(self, method: str, handler: Callable) -> None:
        self._handlers.setdefault(method, []).append(handler)

    def off(self, handler: Callable) -> None:
        for handlers in self._handlers.values():
            if handler in handlers:
                handlers.remove(handler)

    def _post(self, method: str, params: dict | None, session: str, answer: queue.Queue | None) -> int:
        with self._lock:
            self._n += 1
            n = self._n
            if answer is not None:
                self._waiting[n] = answer
        message = {"id": n, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        try:
            if not self.alive:
                raise Gone("the hidden browser is closed")
            self.socket.send(json.dumps(message))
        except OSError as exc:
            self._waiting.pop(n, None)
            raise Gone("the hidden browser is closed") from exc
        return n

    def send(self, method: str, params: dict | None = None, session: str = "") -> None:
        try:
            self._post(method, params, session, None)
        except Gone:
            pass

    def call(self, method: str, params: dict | None = None, session: str = "", timeout: float = 20, give_up=None) -> dict:
        """give_up() true: the answer will not come any more, stop waiting."""
        answer: queue.Queue = queue.Queue()
        n = self._post(method, params, session, answer)
        end = time.monotonic() + timeout
        while True:
            try:
                got = answer.get(timeout=0.05 if give_up else timeout)
                break
            except queue.Empty:
                if time.monotonic() < end and not (give_up and give_up()):
                    continue
            self._waiting.pop(n, None)
            raise ValueError(f"the hidden browser did not answer in {timeout:.0f} seconds")
        if got is None:
            raise Gone("the hidden browser is closed")
        if "error" in got:
            raise ValueError(f"the hidden browser refused {method}: {got['error'].get('message', '')}")
        return got.get("result", {})

    def _read(self) -> None:
        try:
            while True:
                message = json.loads(self.socket.receive())
                if "id" in message:
                    waiting = self._waiting.pop(message["id"], None)
                    if waiting is not None:
                        waiting.put(message)
                elif message.get("method") in self._handlers:
                    self._events.put(message)
        except (OSError, ValueError):
            pass
        self.alive = False
        self._events.put(None)
        for waiting in list(self._waiting.values()):
            waiting.put(None)

    def _dispatch(self) -> None:
        while (message := self._events.get()) is not None:
            for handler in list(self._handlers.get(message["method"], [])):
                try:
                    handler(message.get("params", {}), message.get("sessionId", ""))
                except (ValueError, KeyError, OSError, AttributeError):
                    pass                                   # a page or browser that went away in the middle of an event

    def close(self) -> None:
        self.alive = False
        self.socket.close()
