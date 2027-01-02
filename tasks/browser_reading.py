"""web_fetch in a real Chromium with the real extension: his browser first, in a tab of its own that stays behind; the quick reader when that fails; a check for humans ends it (01-01 17:30). For a machine without him:
    python -m tasks.browser_reading CHROMIUM"""
from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from playwright.sync_api import sync_playwright

from core import agent_tools, agent_web, browse, bridge, browse_gate, offers_page, permissions, reading
from core.app import App
from tests.helpers import FAKE_PREFIX
from tests.test_offers import ROWS, page
from web.server import make_server

LIST = "<title>Cards</title><h1>Graphics cards</h1><p>" + "Used cards from people near you. " * 20 + "</p>" + page(ROWS) + "<script>document.body.insertAdjacentHTML('beforeend','<p>Written by a script</p>')</script>"
WALL = "<title>Just a moment...</title><p>Checking if you are a human</p><iframe src='/cdn-cgi/challenge-platform/x' title='Widget containing a Cloudflare security challenge'></iframe>"


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def do_GET(self) -> None:
        body = (WALL if "wall" in self.path else LIST).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main(exe: str) -> int:
    good, bad = [], []
    ok = lambda what, yes: (good if yes else bad).append(what) or print(("ok   " if yes else "WRONG ") + what)      # noqa: E731
    site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    with sync_playwright() as p, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = Path(tmp) / "ai-base"
        shutil.copytree(Path(__file__).resolve().parents[1] / "extension", base / "extension")
        app = App(base, launcher=lambda: (FAKE_PREFIX, None))
        app.settings.update(agent={"browser.on": True, "browser.with": "both"})
        srv, to = make_server(app), f"127.0.0.1:{site.server_address[1]}"
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        c = p.chromium.launch_persistent_context(str(Path(tmp) / "profile"), headless=False, executable_path=exe, args=["--headless=new", "--no-sandbox", f"--disable-extensions-except={base / 'extension'}",
            f"--load-extension={base / 'extension'}", f"--host-resolver-rules=MAP good.test:80 {to},MAP his.test:80 {to}"])
        end, his = time.time() + 25, c.pages[0]
        while time.time() < end and not bridge.there():
            his.wait_for_timeout(300)
        his.wait_for_timeout(2000)
        his.goto("http://his.test/mine")
        access, got = permissions.Access(app, "c1"), {}

        def call(url):
            def work():
                began = time.monotonic()
                try:
                    got["said"] = agent_tools.run(access, "web_fetch", {"url": url})
                except (ValueError, OSError) as exc:
                    got["said"] = f"ERROR {exc}"
                got["took"] = time.monotonic() - began
            t = threading.Thread(target=work)
            t.start()
            while t.is_alive():
                his.wait_for_timeout(50)
            return got["said"]
        quick = mock.Mock(side_effect=lambda *a: "the quick reader " * 40)
        with mock.patch.object(browse_gate, "PLAIN", True), mock.patch.object(agent_web, "check_url", lambda u: None), mock.patch.object(agent_web, "fetch", quick):
            said = call("http://good.test/list")
            print(f"     {got['took']:.1f} seconds, {len(said)} letters")
            ok("read in his browser, with what a script wrote", "Written by a script" in said and not quick.called)
            ok("the offers can be found in it", len(offers_page.read(agent_web.pages.get("http://good.test/list", ""), "http://good.test/list")) == 10)
            ok("his own page stands where it was", his.url == "http://his.test/mine" and his.evaluate("document.visibilityState") == "visible")
            ok("a second page", "Graphics cards" in call("http://good.test/other") and sum("good.test" in x.url for x in c.pages) == 1)
            said = call("http://good.test/wall")
            ok(f"a check for humans ends it ({said[:60]})", "human is there" in said and not quick.called)
            threading.Thread(target=lambda: reading.done(access)).start()
            his.wait_for_timeout(1500)
            ok("its tab is closed at the end", not any("good.test" in x.url for x in c.pages))
            with mock.patch.object(bridge, "there", lambda: False):
                ok("the browser is closed: the quick reader", "quick reader" in call("http://good.test/list"))
        c.close()
        srv.shutdown()
    print(f"{len(good)} of {len(good) + len(bad)}")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
