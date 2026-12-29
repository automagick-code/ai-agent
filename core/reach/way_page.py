"""THE PHONE PAGE (his wish, 12-27: "a secure way to communicate with it ... Brave's on my phone"; no holes in the firewall, something in the middle that keeps nothing): a small page of Symphony's own in the browser of his phone, brought there by Tailscale, encrypted from the phone to this PC.
page_net.py: Tailscale. page_server.py: the door, on 127.0.0.1 only. page_sign.py: pairing and signatures. page_calls.py: what can be asked. page_feed.py: what was said. qr.py: the picture for the camera. static/phone/: the page."""
from __future__ import annotations

import threading
import time

from . import page_net, page_server, qr, talk, way
from .page_feed import Feed
from .page_sign import Guard

PORT, OURS = 8767, (8137, 8138, 8765, 8766)
_one = threading.Lock()                               # after a change the old one closes its door before the new one opens it


class Way(way.Way):
    id, title = "page", "Phone page"
    about = "The most private one: a page of this app that you open in your phone's browser, Brave for example. You see the answer while it is written, yes and no are buttons, and photos and dictating work. It can not ring your phone, because a web page needs outside servers for that: for the ringing, switch Telegram on beside it."
    steps = ("Get Tailscale (free for personal use) on this PC from tailscale.com/download, and on your phone from its app store. Sign in on both with the SAME account. On the phone, leave it switched on.",
             "Switch the phone page on, at the top right. A list appears here that checks each thing by itself and says what is still missing. The Tailscale name of this PC gets into a public list of certificates, so give it no name that says too much.",
             "Is all of it green, press \"Make the code\" and point your phone's camera at the picture. Open the address in Brave.",
             "If you like, make it an app. Android: Brave's menu (three dots), \"Add to Home screen\"; is it missing, \"Customize menu\" at the bottom of that menu switches it on. iPhone: Brave can not do it; press \"Add a phone\" here, scan the code with Safari, then Share, \"Add to Home Screen\".")
    open = ("Nothing is opened in your firewall or router, and Windows asks nothing: the page listens on this PC only, and Tailscale brings it to your own devices. What you write is encrypted from the phone to this PC. Tailscale can not read or keep it; it does see your account, your devices with their names and internet addresses, and which of them connect when. "
            "Your chats stay on this PC only. On the phone is nothing but its key. It works while the PC is on and awake (see \"Keep the PC awake\" below).")
    pairing = "Point your phone's camera at the picture and open the address. Or open the address by hand and type this code:"
    CODE, LIVE, AGAIN = (16, 300), True, 15                      # signs and seconds; LIVE: he sees what it does, so no "still at it" messages
    fields = ({"id": "port", "label": "Port", "help": "The last number of the address. Change it only when this page tells you to.", "free": True, "hint": str(PORT)},)

    def __init__(self, base, conf: dict, secret, keep) -> None:
        super().__init__(base, conf, secret, keep)
        self.feed, self.guard, self.server = Feed(base), Guard(base, keep), None
        self.seen: tuple = (0.0, [])                  # how far the setup is, and when that was looked at
        self.line, self.got, self.closed, self.lock, self.polls, self.brought, self.marks = None, None, threading.Event(), threading.RLock(), {}, {}, []

    def port(self) -> int:
        said = str(self.conf.get("port") or PORT)
        if not said.isdigit() or not 1024 <= int(said) <= 65535 or int(said) in OURS:
            raise ValueError(f"The port is a number from 1024 to 65535, and none that the app uses itself ({', '.join(map(str, OURS))}).")
        return int(said)

    def missing(self) -> str:
        self.port()
        return ""

    # ---------- the door ----------
    def listen(self, stop, got, state) -> None:
        try:
            port, set_ = self.port(), False
        except ValueError as exc:
            raise way.Wrong(str(exc)) from None
        while not _one.acquire(timeout=.3):
            if stop.is_set():
                return
        try:
            self.got = got
            while not stop.is_set():
                name = page_net.serve(port)           # again each minute: Tailscale was switched off, or he took its page away
                set_ = True
                if self.server and self.server.host != f"{name}:{port}":
                    self._close()                     # the PC got another name
                if not self.server:
                    self.closed.clear()
                    try:
                        self.server = page_server.Server(self, port, name)
                    except OSError as exc:
                        raise OSError(f"Port {port} is not free ({exc.strerror or exc}). Take another one below") from None
                state(f"Ready at {self.server.origin}")
                stop.wait(60)
        finally:
            self._close()
            if set_ and stop.is_set():
                page_net.unserve(port)                # what it set at Tailscale is taken back
            _one.release()

    def _close(self) -> None:
        self.closed.set()
        self.feed.ring()
        if self.server:
            self.server.close()
            self.server = None

    # ---------- speaking: it stands on the page, the phone fetches it ----------
    def here(self) -> str:
        """The chat the phone is in."""
        with self.lock:
            return talk.chat(self.keep)

    def say(self, text: str, ask: str = "") -> None:
        self.feed.put("it", text, self.here(), **({"ask": ask} if ask else {}))

    def file(self, name: str, data: bytes, text: str = "") -> None:
        self.feed.file(name, data, text, self.here())

    # ---------- for the page on the PC ----------
    def forget(self, phone: str = "") -> None:
        self.guard.drop(phone)

    def _setup(self) -> list:
        """Asked anew every few seconds while he works through it."""
        if time.monotonic() - self.seen[0] > 4 or not self.seen[1]:
            self.seen = (time.monotonic(), page_net.steps())
        return self.seen[1]

    def shown(self) -> dict:
        code, srv = self.keep.code(), self.server
        url = f"{srv.origin}/" if srv else ""
        return {"setup": [] if srv or not self.conf.get("on") else self._setup(), "url": url, "qr": qr.svg(f"{url}#{code['code']}") if code and url else "", "phones": [{k: p.get(k) for k in ("id", "name", "since", "seen")} for p in self.guard.phones()]}
