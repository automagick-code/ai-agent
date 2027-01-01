"""THE TABS OF THE MODEL GO (his word 12-30 21:16: they still stayed open). At the end of a job web/api_agent.py closes its tab, but not when the answer ended with a question to him: he may still need the page. His model ends nearly every answer that way, and nobody closed the tab afterwards.
So: such a tab waits `browser.tabs_wait` minutes. And every few minutes, also after a new start of the app, what belongs to no chat any more goes. A tab he is looking at stays; so does everything while "Its tabs when a job is done" stands on "Leave them open"."""
from __future__ import annotations

import logging
import threading
import time

from . import bridge, browse, options

LOOK, SWEEP = 20, 180                                 # seconds between two looks; between two sweeps
_waits: dict = {}                                     # key of the chat -> (its tab, till when)


def wait(access, now=time.monotonic) -> None:
    """The answer ended with a question: the tab goes later."""
    key = browse._key(access)
    if tab := browse._tabs.get(key):
        _waits[key] = (tab, now() + 60 * float(access.opt("browser.tabs_wait")))


def busy(access) -> None:
    """He answered, the chat goes on: the tab is needed again."""
    _waits.pop(browse._key(access), None)


def look(now=time.monotonic) -> int:
    """Closes what has waited long enough."""
    n = 0
    for key, (tab, till) in list(_waits.items()):
        if browse._tabs.get(key) is not tab:
            _waits.pop(key, None)                     # closed or replaced meanwhile
        elif now() >= till and bridge.there():
            _waits.pop(key, None)
            browse._tabs.pop(key, None)
            if not tab.his:
                try:
                    tab.close()
                    n += 1
                except (bridge.Gone, ValueError, OSError):
                    pass                              # the sweep takes it
    return n


def idle(minutes: float, now=time.monotonic) -> int:
    """A job that hangs or waits keeps no tab for ever (his word 12-31 21:11: two were left, and he closes the extra ones himself)."""
    gone = [k for k, t in browse.living() if minutes and getattr(t, "used", None) is not None and now() - t.used > 60 * minutes]
    for key in gone:
        _waits.pop(key, None)
        browse.part(key)
    return len(gone)


def run(app, stop: threading.Event | None = None) -> None:
    stop, last = stop or threading.Event(), 0.0
    while not stop.wait(LOOK):
        try:
            look()
            if bridge.there() and time.monotonic() - last > SWEEP and (opt := options.Options(app.settings.load()))("browser.tabs") == "close":
                last = time.monotonic()
                idle(float(opt("browser.tabs_idle")))
                browse.tidy(None, most=int(opt("browser.tabs_most")))
        except Exception:                             # a fault here must not end it
            logging.getLogger(__name__).exception("closing the tabs of the model")


def start(app) -> None:
    threading.Thread(target=run, args=(app,), daemon=True).start()
