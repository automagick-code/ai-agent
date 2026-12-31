"""An address he clicks in Symphony's window opens in HIS browser, the one Windows has set as usual (his word 12-28 23:04: it always came up in Edge, because the app's own window is one of Edge)."""
from __future__ import annotations

import logging
import threading
import urllib.parse
import webbrowser

from core import link_front

log = logging.getLogger("links")


def post(app, req):
    """{url}: only http and https, so that a link can never start a program or a file."""
    url = str(req["body"].get("url") or "")
    part = urllib.parse.urlsplit(url)
    if part.scheme not in ("http", "https") or not part.hostname or len(url) > 4000 or any(ord(c) < 33 for c in url):
        raise ValueError("That is no address of a website.")
    was = link_front.ready()
    if not webbrowser.open(url):                      # on Windows: the usual browser
        raise ValueError("Windows did not open the browser.")
    if was:
        threading.Thread(target=_front, args=was, daemon=True).start()
    return {"ok": True}


def _front(*was) -> None:
    try:
        link_front.after(*was, say=lambda text: log.info("a link he clicked: %s", text))      # never which one
    except (OSError, ValueError) as exc:
        log.info("a link he clicked: the page is open, not in front (%s)", exc)


ROUTES = {("POST", "/api/open"): post}
