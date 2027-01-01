"""Pages that come in late, frames, the data behind a page and pressing by sight, tried with a real browser and the real extension. python -m tasks.browser_sight [path of chromium] [folder for the pictures]. Needs playwright, so it runs on a test machine, not in the app."""
import json
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from playwright.sync_api import sync_playwright

from core import site_parts, agent_tools, bridge, browse, browse_gate, hands, permissions, picture_send, pictures
from core.app import App
from core.policy import NotRun
from tests.helpers import FAKE_PREFIX
from web.server import make_server

OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else None
ITEMS = [{"title": f"Graphics card number {n}", "price": 100 + n, "stock": n % 3, "seller": {"name": f"seller{n}"}} for n in range(1, 31)]
ROWS = "".join(f"<article class='post p{n}'><h3><a href=/t/{n}>Thread {n}: RTX {3000 + n}</a></h3><span class=price>${100 + n}</span><span class='by a{n}'>ann{n}</span><button>Save</button></article>" for n in range(1, 21))
PAGES = {
    "/late": "<title>Late</title><nav>" + "<p>Menu entry of the shop</p>" * 20 + "</nav><div id=root><div class=spinner style='width:40px;height:40px;background:red'>.</div></div><script>setTimeout(async () => { const d = await (await fetch('/api/items?token=verysecret')).json(); "
             "root.innerHTML = d.items.map((i) => '<p>' + i.title + '</p>').join(''); }, 2500)</script>",
    "/frame": "<title>Outer</title><p>Outer words of this page</p><iframe src=http://widget.test/inner width=500 height=200></iframe><iframe src=http://ads.test/inner width=500 height=200></iframe>",
    "/boxed": "<title>Boxed</title><p>" + "Words of a page that is there. " * 40 + "</p><form><input name=m><div class=cf-turnstile style='width:300px;height:65px'><canvas></canvas></div></form><script>fetch('/api/items')</script>",
    "/walled": "<title>Just a moment...</title><p>Verify you are human</p><div class=cf-turnstile style='width:300px;height:65px'><canvas></canvas></div><script>fetch('/api/items')</script>",
    "/more": "<title>More</title><p>A list that grows with a button</p><button onclick=\"fetch('/api/items?page=2').then((x) => x.json()).then((d) => r.textContent = d.items.length + ' came')\">Show more</button><p id=r></p>",
    "/inner": "<p>The price list inside the frame: 42 dollars</p><input type=password value=hunter22><button>Order</button>",
    "/draw": "<title>Draw</title><body style='margin:0'><canvas id=c width=600 height=400 style='background:#dde'></canvas><p id=r></p><script>c.onclick = (e) => { r.textContent = 'hit ' + e.offsetX + ',' + e.offsetY + ' ' + e.isTrusted; }</script>",
    "/sight": "<title>Sight</title><body style='margin:20px;font:16px sans-serif'><h1>Cards for sale</h1><button onclick=\"r.textContent='pressed A'\">Show A</button> <button onclick=\"r.textContent='pressed B'\">Show B</button> <button>Buy now</button><p id=r></p><div style='height:3000px'></div><button>Far down</button>",
    "/stay": "<title>Stay</title><p>A page with a form</p><input aria-label=Name><script>addEventListener('beforeunload', (e) => { e.preventDefault(); e.returnValue = 'x'; });</script>",
    "/pops": "<title>Pops</title><p>A page that opens others</p><button onclick=\"window.open('/forum')\">Open one more</button>",
    "/forum": f"<title>Forum</title><body style='font:16px sans-serif'><header><a href=/>Home</a></header><div class=list>{ROWS}</div><footer>About us</footer>",
    "/forum2": "<title>Other forum</title><body style='font:16px sans-serif'><div class=list>" + ROWS.replace("Thread", "Topic").replace("RTX", "Radeon") + "</div>",
}


ASKED: list = []


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        ASKED.append(path)
        data, kind = (json.dumps({"items": ITEMS, "sessionToken": "verysecret"}), "application/json") if path == "/api/items" else (PAGES.get(path, "<p>none</p>"), "text/html; charset=utf-8")
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(data.encode())


def main() -> int:
    site, bad = ThreadingHTTPServer(("127.0.0.1", 0), Site), []
    threading.Thread(target=site.serve_forever, daemon=True).start()
    out = OUT

    def check(what, ok, shown=""):
        print(("ok   " if ok else "BAD  ") + what, "" if ok else str(shown)[:1500], flush=True)
        ok or bad.append(what)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "ai-base"
        shutil.copytree(Path(__file__).resolve().parents[1] / "extension", base / "extension")
        app = App(base, launcher=lambda: (FAKE_PREFIX, None))
        app.settings.update(agent={"browser.on": True})
        browse_gate.PLAIN = True
        srv = make_server(app)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        to = f"127.0.0.1:{site.server_address[1]}"
        with sync_playwright() as p, mock.patch.object(hands, "port_of", [1]), mock.patch.object(picture_send, "sees", lambda port: True):
            ctx = p.chromium.launch_persistent_context(str(Path(tmp) / "profile"), headless=False, **({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {"channel": "chromium"}),
                args=["--headless=new", "--no-sandbox", f"--disable-extensions-except={base / 'extension'}", f"--load-extension={base / 'extension'}", "--host-resolver-rules=" + ",".join(f"MAP {h}.test:80 {to}" for h in ("good", "widget", "ads"))])
            mine = ctx.pages[0]
            end = time.time() + 20
            while not bridge.there() and time.time() < end:
                mine.wait_for_timeout(200)
            access = permissions.Access(app, "c1")

            def do(op, **a):
                box, args = {}, {"op": op, **a}

                def work():
                    try:
                        box["card"] = agent_tools.gate(access, "browser", args)
                        box["said"] = browse.run(access, args)
                    except (ValueError, NotRun) as exc:
                        box["said"] = f"{type(exc).__name__}: {exc}"
                t = threading.Thread(target=work)
                t.start()
                while t.is_alive():
                    mine.wait_for_timeout(50)
                return (box.get("card") or {}).get("summary", ""), box["said"]

            def keep(said, name):
                m = pictures.ON_PAGE.search(said)
                if m and out:
                    out.mkdir(parents=True, exist_ok=True)
                    shutil.copy(pictures.path(app.base, "c1", m[2], True), out / name)
                return m
            _c, s = do("open", url="http://good.test/late")
            check("a page that comes in late is waited for", "Graphics card number 30" in s, s)
            check("text, data and picture come with the page", "DATA BEHIND THIS PAGE" in s and "/api/items" in s and bool(keep(s, "late.jpg")), s)
            check("without a second load", ASKED.count("/late") == 1, ASKED)
            _c, s = do("behind")
            check("and none for a question about it", ASKED.count("/late") == 1, ASKED)
            check("the data behind it is found", "/api/items" in s and "items, 30" in s, s)
            check("without the key", "verysecret" not in s, s)
            _c, s = do("behind", text="card number 17")
            check("one entry of it", '"price":117' in s and "number 18" not in s, s)
            _c, s = do("open", url="http://good.test/more")
            check("no data, no line about it", "DATA BEHIND" not in s and "Picture of the page" in s, s)
            _c, s = do("click", number=1)
            check("a press is heard too, and the same page gives no second picture", "30 came" in s and "page=2" in s and "Picture of the page" not in s, s)
            _c, s = do("open", url="http://good.test/boxed")
            check("a page with a captcha box in a form is read", "DATA BEHIND" in s, s)
            _c, s = do("open", url="http://good.test/walled")
            check("a check in place of the page is not", "DATA BEHIND" not in s, s)
            _c, s = do("behind")
            check("also not when asked for", "stands in place" in s, s)
            _c, s = do("open", url="http://good.test/frame")
            check("a frame is read", "42 dollars" in s and "widget.test inside" in s and "hunter22" not in s, s)
            check("advertising is not", "a frame of ads.test inside" not in s, s)
            _c, s = do("open", url="http://good.test/sight")
            _c, s = do("look")
            check("the picture has come", bool(keep(s, "sight.jpg")) and "button 'Show B'" in s and "Far down" not in s.split("does not count")[0], s)
            check("how far down it is", "op scroll goes on" in s, s)
            n = int(re.search(r"(\d+) button 'Show B'", s)[1])
            _c, s = do("click", number=n)
            check("a number of the picture is pressed", "pressed B" in s, s)
            tab, box = browse._tabs[(str(app.base), "c1")], {}

            def where():
                box["size"], box["rows"] = tab.run("inner"), tab.run("places")
            t = threading.Thread(target=where)
            t.start()
            while t.is_alive():
                mine.wait_for_timeout(50)
            at = lambda name: (lambda r: {"x": round((r[0] + r[2] / 2) / box["size"][0] * 1000), "y": round((r[1] + r[3] / 2) / box["size"][1] * 1000)})(next(c["rect"] for c in box["rows"] if c["name"] == name))      # noqa: E731
            _c, s = do("click", **at("Show A"))
            check("a place is pressed", "pressed A" in s, s)
            card, s = do("click", **at("Buy now"))
            check("buying asks, by sight too", "cost money" in card, card + s)
            _c, s = do("scroll", amount=2)
            check("scrolling", s.startswith("Scrolled"), s)
            _c, s = do("open", url="http://good.test/draw")
            size = box["size"]
            app.settings.update(agent={"browser.on": True, "browser.unknown": "yes", "browser.confirm": "yes"})
            card, s = do("click", x=round(100 / size[0] * 1000), y=round(50 / size[1] * 1000))
            m = re.search(r"hit (\d+),(\d+) true", s)
            check("a drawing is pressed at just that spot", bool(m) and abs(int(m[1]) - 100) < 4 and abs(int(m[2]) - 50) < 4, card + s)
            learning(do, check, keep, app, mine, tab, access, ctx)
            few(do, check, ctx, access)
            ctx.close()
        srv.shutdown()
    print("all good" if not bad else f"{len(bad)} BAD")
    return len(bad)


def learning(do, check, keep, app, mine, tab, access, ctx):
    """He points, the app finds all that are alike, also on another page of the website."""
    _c, s = do("open", url="http://good.test/forum")
    _c, s = do("parts")
    check("what repeats is found", "stands 20 times" in s and "Thread 1: RTX 3001" in s, s)
    n = int(re.search(r"\[(\d+)\] stands 20", s)[1])
    _c, s = do("name", number=n, text="thread: one offer")
    check("the model names it, as a guess", "20 on this page" in s and site_parts.of(app.base, "good.test")[0]["by"] == "model", s)
    _c, s = do("teach")
    page = next(p for p in ctx.pages if p.url.endswith("/forum"))
    page.bring_to_front()
    page.wait_for_timeout(500)

    def show(selector, name, does, press=()):
        r = page.locator(selector).first.bounding_box()
        page.mouse.move(r["x"] + 5, r["y"] + 5)
        page.mouse.click(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
        page.wait_for_timeout(200)
        page.keyboard.type(name)
        page.keyboard.press("Tab")
        page.keyboard.type(does)
        if OUT:
            page.screenshot(path=str(OUT / f"teach_{name}.png"))
        page.keyboard.press("Enter")
        page.wait_for_timeout(900)
    show(".p3 h3 a", "title", "opens the whole thread")
    check("nothing was pressed while he pointed", page.url.endswith("/forum"), page.url)
    show(".p3 .price", "price", "what it costs")
    rows = site_parts.of(app.base, "good.test")
    check("what he showed is kept", {(p["name"], p["by"]) for p in rows} == {("thread", "model"), ("title", "he"), ("price", "he")}, rows)
    _c, s = do("read")
    check("read by its parts", re.search(r"7\. title: Thread 7: RTX 3007 \[\d+\]; price: \$107", s) and "title = opens the whole thread" in s, s[-2500:])
    _c, s = do("open", url="http://good.test/forum2")
    check("also on a page it has not seen", re.search(r"7\. title: Topic 7: Radeon 3007 \[\d+\]; price: \$107", s), s[-2500:])
    check("the box goes along to the next page", page.evaluate("Boolean(document.querySelector('symphony-teach'))"))
    _c, s = do("look")
    keep(s, "forum.jpg")
    check("the page itself can not reach it", page.evaluate("globalThis.__teach === undefined && document.querySelector('symphony-teach').shadowRoot === null"))


def few(do, check, ctx, access) -> None:
    """Never an endless number of tabs (12-31 21:11)."""
    from core import tab_keeper
    there = lambda: [p.url for p in ctx.pages if "good.test" in p.url]      # noqa: E731
    do("close")                                       # the one in which he was teaching
    do("open", url="http://good.test/pops")
    for _ in range(6):
        do("click", number=1)
    still = ctx.new_page()                            # his own tab, the one he looks at
    still.wait_for_timeout(1500)
    before = len(there())
    browse.tidy(None, most=4)
    still.wait_for_timeout(1000)
    check("a website opens many: no more than four stay", before > 4 and 1 < len(there()) <= 4, (before, there()))
    for _k, t in browse.living():
        t.used = time.monotonic() - 9999
    tab_keeper.idle(30)
    browse.tidy(None, most=4)
    still.wait_for_timeout(1000)
    check("nobody uses them while the job hangs: all go", not there() and not still.is_closed(), there())
    asked = []
    ctx.on("dialog", lambda d: asked.append(d.type))      # nobody answers it, as on his PC
    for how in ("closed by the app", "left over, taken by the sweep"):      # 01-01 06:55: three tabs were still there in the morning
        do("open", url="http://good.test/stay")
        do("fill", number=1, text="Ann")
        still.bring_to_front()
        key = browse._key(access)
        browse.part(key) if how.startswith("closed") else (browse._tabs.pop(key), browse.tidy(None))
        still.wait_for_timeout(1500)
        check(f"a page that asks \"Leave?\" goes too: {how}", not there(), (there(), asked))
        print("   asked:", asked)
    still.close()


if __name__ == "__main__":
    sys.exit(main())
