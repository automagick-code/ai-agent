"""The browser is started anew and brings its tabs back: are the app's own known again and closed, and do his stay? (01-01 06:55). In a real Chromium, for a machine without him:
    python -m tasks.browser_again CHROMIUM"""
from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from playwright.sync_api import sync_playwright

from core import bridge, browse, browse_gate, hands, permissions, picture_send
from core.app import App
from tasks.browser_sight import Site
from tests.helpers import FAKE_PREFIX
from web.server import make_server

HIS, OURS = "http://his.test/forum", "http://good.test/forum"


def one(p, exe: str, place: str, same: bool) -> bool:
    """place: where the app's tab stands. same: he has the very same page open himself."""
    site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = Path(tmp) / "ai-base"
        shutil.copytree(Path(__file__).resolve().parents[1] / "extension", base / "extension")
        app = App(base, launcher=lambda: (FAKE_PREFIX, None))
        app.settings.update(agent={"browser.on": True, "browser.place": place})
        srv, to = make_server(app), f"127.0.0.1:{site.server_address[1]}"
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def start(*more):
            c = p.chromium.launch_persistent_context(str(Path(tmp) / "profile"), headless=False, executable_path=exe, args=["--headless=new", "--no-sandbox", f"--disable-extensions-except={base / 'extension'}",
                f"--load-extension={base / 'extension'}", f"--host-resolver-rules=MAP good.test:80 {to},MAP his.test:80 {to}", *more])
            end = time.time() + 25
            while time.time() < end and not c.pages[0].wait_for_timeout(300) and not bridge.there():
                pass
            return c

        def aside(work, page):
            t = threading.Thread(target=work)
            t.start()
            while t.is_alive():
                page.wait_for_timeout(100)
        c = start()
        c.pages[0].wait_for_timeout(2500)
        c.pages[0].goto(OURS if same else HIS)
        access, args = permissions.Access(app, "c1"), {"op": "open", "url": OURS}
        def begin():
            for _ in range(3):                        # an order can go to the browser of the try before
                try:
                    browse_gate.gate(access, args)
                    return browse.run(access, args)
                except (ValueError, OSError):
                    time.sleep(1)
        aside(begin, c.pages[0])
        c.pages[0].wait_for_timeout(800)
        c.close()
        time.sleep(2)
        browse._tabs.clear()
        c = start("--restore-last-session")
        still = next(x for x in c.pages if x.url == "about:blank")      # one that is never closed; a new one would open in the window of the app
        still.wait_for_timeout(5000)
        for _ in range(3):                            # the first order can go to the browser that is gone; the app sweeps again and again
            aside(lambda: browse.tidy(None), still)
            still.wait_for_timeout(1000)
        left = sorted(x.url for x in c.pages if x.url.startswith("http"))
        c.close()
        srv.shutdown()
        want = [OURS] if same else [HIS]
        print("ok  " if left == want else "BAD ", f"{place}, {'the same page open himself' if same else 'another page open himself'}:", left, flush=True)
        return left == want


if __name__ == "__main__":
    browse_gate.PLAIN = True
    with sync_playwright() as play, mock.patch.object(hands, "port_of", [1]), mock.patch.object(picture_send, "sees", lambda port: False), mock.patch.object(browse.quiet, "untouched", lambda: 9999):
        good = [one(play, sys.argv[1], place, same) for place in ("window", "tab") for same in (False, True)]
    print("all good" if all(good) else "NOT GOOD")
