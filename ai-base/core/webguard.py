"""The only way out for the hidden browser: a small proxy on this PC that connects to public addresses and to nothing else.

The browser is told to send everything through here, so a page (or a link, a redirect, a script on it) cannot reach this computer,
this app or the home network, whatever name it uses: the address is looked up HERE and that very address is connected to."""
from __future__ import annotations

import ipaddress
import re
import select
import socket
import threading
import urllib.parse
from typing import Callable

BLOCKED = "That address is on this computer or your network, so it is blocked."


def look_up(host: str, port: int) -> list[str]:
    """The public addresses of a name. ValueError when it has none, or when any of them is local."""
    try:
        found = list(dict.fromkeys(item[4][0].split("%")[0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Could not find {host}.") from exc
    for text in found:
        ip = ipaddress.ip_address(text)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise ValueError(BLOCKED)
    return found


def clean_url(text: str) -> str:
    """What was typed in the address bar as an http(s) address, or ValueError."""
    text = text.strip()
    if not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:(?!\d)", text):
        text = "https://" + text
    parts = urllib.parse.urlsplit(text)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("Only http and https pages can be opened here.")
    if not parts.hostname or " " in parts.netloc or ("." not in parts.hostname and ":" not in parts.hostname):
        raise ValueError("That is not a web address.")
    return text


class Guard:
    """connect(host, port) -> socket is replaceable for tests. blocked = names that were refused lately."""

    def __init__(self, connect: Callable | None = None) -> None:
        self.connect = connect or self._connect
        self.blocked: dict[str, str] = {}
        self.listener = socket.create_server(("127.0.0.1", 0), backlog=128)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    @staticmethod
    def _connect(host: str, port: int) -> socket.socket:
        last: Exception = ValueError(f"Could not reach {host}.")
        for address in look_up(host, port):
            try:
                return socket.create_connection((address, port), timeout=10)
            except OSError as exc:
                last = exc
        raise ValueError(f"Could not reach {host}: {last}")

    def close(self) -> None:
        try:
            self.listener.close()
        except OSError:
            pass

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(client,), daemon=True).start()

    def _serve(self, client: socket.socket) -> None:
        far = None
        try:
            client.settimeout(30)
            head = b""
            while b"\r\n\r\n" not in head:
                more = client.recv(65536)
                if not more or len(head) > 200_000:
                    return
                head += more
            line, rest = head.split(b"\r\n", 1)
            method, target, version = line.decode("latin-1").split(" ", 2)
            tunnel = method == "CONNECT"
            parts = urllib.parse.urlsplit("//" + target if tunnel else target)
            host, port = parts.hostname or "", parts.port or (443 if tunnel else 80)
            try:
                if not host or not (tunnel or parts.scheme == "http"):
                    raise ValueError(BLOCKED)
                far = self.connect(host, port)
            except (OSError, ValueError) as exc:
                if len(self.blocked) > 200:
                    self.blocked.clear()
                self.blocked[host] = str(exc)
                body = str(exc).encode()
                client.sendall(b"HTTP/1.1 502 Blocked\r\nContent-Type: text/plain\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
                return
            if tunnel:
                client.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                early = head.split(b"\r\n\r\n", 1)[1]
                if early:
                    far.sendall(early)
            else:                                     # plain http: one request per connection, so the next one is checked again
                headers, body = rest.split(b"\r\n\r\n", 1) if b"\r\n\r\n" in rest else (rest.rstrip(b"\r\n"), b"")
                upgrade = re.search(rb"(?im)^upgrade:", headers)
                keep = [h for h in headers.split(b"\r\n") if h and not re.match(rb"(?i)proxy-" if upgrade else rb"(?i)(proxy-|connection:|keep-alive:)", h)]
                path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
                far.sendall(f"{method} {path} {version}\r\n".encode("latin-1") + b"\r\n".join(keep + ([] if upgrade else [b"Connection: close"])) + b"\r\n\r\n" + body)
            self._pump(client, far)
        except (OSError, ValueError):
            pass
        finally:
            for s in (client, far):
                if s is not None:
                    s.close()

    @staticmethod
    def _pump(a: socket.socket, b: socket.socket) -> None:
        a.settimeout(60)
        b.settimeout(60)
        while True:
            ready, _, _ = select.select([a, b], [], [], 300)
            if not ready:
                return
            for s in ready:
                data = s.recv(65536)
                if not data:
                    return
                (b if s is a else a).sendall(data)
