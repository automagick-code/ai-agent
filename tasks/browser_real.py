"""Working in his browser, tried with a real one: the app, the extension and made-up websites. python -m tasks.browser_real [path of chromium]. Needs the package playwright, so it runs on a test machine, not in the app.

A window with an empty profile stands for his browser. good.test and evil.test are made up and lead to this PC."""
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from core import agent_tools, bridge, browse, browse_gate, browser_list, ext_lock, logins, my_details, permissions
from core.app import App
from core.policy import NotRun
from tests.helpers import FAKE_PREFIX
from web import api_ext
from web.server import make_server

PAGES = {"/": "<title>Shop</title><h1>Welcome</h1><a href=/two target=_blank>Next page</a> <a href=http://evil.test/>Partner</a> <button onclick=\"r.textContent='trusted '+event.isTrusted\">Show more</button>"
              "<button onclick=\"r.textContent='said '+confirm('Really?')\">Menu</button><p id=r></p><form action=/found><input name=q aria-label=Search><button>Find</button></form><button>Buy now</button>",
         "/two": "<title>Two</title><p>second page</p><a href=/>Home</a>", "/found": "<title>Found</title><p>results</p>",
         "/login": "<title>Sign in</title><form action=/in method=post><input name=user aria-label=User value=ann><input type=password name=p aria-label=Password value=hunter22><button>Log in</button></form>", "/in": "<title>In</title><p>You are in</p>",
         "/join": "<title>Join</title><form action=/in method=post><label>First name<input name=fn></label><label>E-mail<input name=em></label><label>City<input name=ct></label><label>Password<input type=password name=p1></label><label>Once more<input type=password name=p2></label>"
                  "<label>Card number<input name=cardnumber></label><button>Create account</button></form><p id=r></p><script>for (const b of document.querySelectorAll('input')) b.oninput = (e) => { r.textContent = 'trusted ' + e.isTrusted + ' same ' + (document.forms[0].p1.value === document.forms[0].p2.value) + ' long ' + document.forms[0].p1.value.length; }</script>"}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        data = ("<title>Evil</title>evil page" if "evil" in self.headers["Host"] else PAGES.get(self.path.split("?")[0], "<p>none</p>")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.do_GET()


def main() -> int:
    site, bad = ThreadingHTTPServer(("127.0.0.1", 0), Site), []
    threading.Thread(target=site.serve_forever, daemon=True).start()

    def check(what, ok, shown=""):
        print(("ok   " if ok else "BAD  ") + what, "" if ok else str(shown)[:900], flush=True)
        ok or bad.append(what)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "ai-base"
        shutil.copytree(Path(__file__).resolve().parents[1] / "extension", base / "extension")
        app = App(base, launcher=lambda: (FAKE_PREFIX, None))
        app.settings.update(agent={"browser.on": True, "forms.remember": "all", "forms.sites": "all"})
        browse_gate.PLAIN = True                      # good.test has no https
        srv = make_server(app)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        to = f"127.0.0.1:{site.server_address[1]}"
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(str(Path(tmp) / "profile"), headless=False, **({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {"channel": "chromium"}),
                args=["--headless=new", "--no-sandbox", f"--disable-extensions-except={base / 'extension'}", f"--load-extension={base / 'extension'}", f"--host-resolver-rules=MAP good.test:80 {to},MAP evil.test:80 {to}"])
            ctx.on("dialog", lambda d: None)          # else playwright answers the small windows itself
            mine = ctx.pages[0]
            mine.goto("http://good.test/two")
            end = time.time() + 20
            while not bridge.there() and time.time() < end:
                mine.wait_for_timeout(200)
            check("the extension finds the app", bridge.there(), bridge.status())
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
                    mine.wait_for_timeout(50)         # playwright only works while it is called
                return (box.get("card") or {}).get("summary", ""), box["said"]

            def press(said, name):
                m = re.search(r"\[(\d+) [\w ]+ \"" + re.escape(name), said)
                return do("click", number=int(m[1]) if m else 0)
            card, first = do("open", url="http://good.test/")
            check("a new website asks", "good.test" in card, card)
            check("the page is read", "Welcome" in first and "DATA" in first, first)
            check("it did not come to the front", mine.evaluate("document.visibilityState") == "visible")
            _c, s = press(first, "Show more")
            check("a real press", "trusted true" in s, s)
            _c, s = press(s, "Menu")
            check("a question of the page gets a no", "Really?" in s and "answered with no" in s and "said false" in s, s)
            card, s = press(s, "Menu")
            check("the second time he is asked, then yes", "Really?" in card and "said true" in s, card + s)
            tab = browse._tabs[(str(app.base), "c1")]
            box = {}

            def mouse():
                rows = tab.run("places")
                r = next(c["rect"] for c in rows if c["name"] == "Buy now")
                box.update(at=tab.run("at", r[0] + 5, r[1] + 5), none=tab.run("at", 900, 5), focus=tab.run("focused"), enter=tab.run("enter"), bare=tab.run("bare"), size=tab.run("inner"))
            t = threading.Thread(target=mouse)
            t.start()
            while t.is_alive():
                mine.wait_for_timeout(50)
            check("what is under the mouse", box.get("at", {}).get("name") == "Buy now" and box["none"] is None and box["bare"] is True and box["size"][0] > 100, box)
            card, _ = press(s, "Buy now")
            check("buying asks", "cost money" in card, card)
            _c, s = do("read")
            _c, f = do("fill", number=int(re.search(r"\[(\d+) textbox \"Search", s)[1]), text="blue tea")
            check("filled in", "blue tea" in f, f)
            _c, s = do("open", url="http://good.test/")
            card, s = press(s, "Next page")
            check("no second window", not card and "second page" in s, card + s)
            _c, s = do("back")
            check("back", "Welcome" in s, s)
            _c, s = press(s, "Partner")
            check("another website is stopped", "NOT OPENED" in s and "evil.test" in s and "evil page" not in s, s)
            _c, s = do("open", url="http://good.test/login")
            check("no password in the text", "hunter22" not in s and "filled, not shown" in s, s)
            _c, f = do("fill", number=int(re.search(r"\[(\d+) password box", s)[1]), text="x")
            check("nothing is typed into a password box", "password box" in f, f)
            card, s = press(s, "Log in")
            check("signing in asks", "sign in on good.test" in card and "You are in" in s, card + s)
            card, s = press(do("open", url="http://good.test/login")[1], "Log in")
            check("the second time it does not", not card and "You are in" in s, card + s)
            _c, s = do("open", url="http://127.0.0.1:8765/")
            check("nothing on this PC", "NotRun" in s or "ValueError" in s, s)
            page = access.roots[0] / "timer_try.html"
            page.parent.mkdir(parents=True, exist_ok=True)
            page.write_text("<title>Timer</title><button onclick=\"r.textContent='runs'\">Buy</button><p id=r></p>")
            card, s = do("open", url=str(page))
            check("a page of the job, not asked", not card and "Timer" in s, card + s)
            card, s = press(s, "Buy")
            check("its button", not card and "runs" in s, card + s)
            page.unlink()
            mine.bring_to_front()
            _c, s = do("here")
            check("the page he has in front", "second page" in s, s)
            _c, s = do("close")
            check("his tab stays", "stays open" in s and not mine.is_closed(), s)
            # forms and passwords
            my_details.remember(base, "email", "a@x.test")
            my_details.remember(base, "email", "b@x.test")
            my_details.remember(base, "first", "Ann")
            box_ = lambda said, name: int(re.search(r"\[(\d+) [\w ]+ \"" + name, said)[1])      # noqa: E731
            _c, s = do("open", url="http://good.test/join")
            _c, f = do("details", number=box_(s, "First name"))
            check("the known one is filled in, the others are asked", "First name: Ann" in f and "a@x.test" in f and "b@x.test" in f and "does not know" in f and "Card" not in f, f)
            do("fill", number=box_(s, "E-mail"), text="a@x.test")
            check("remembered for this website", my_details.ready(base, "good.test")["email"] == "a@x.test", my_details.rows(base))
            card, f = do("new_password", number=box_(s, "Password"))
            check("a new password in both boxes, nobody sees it", not card and "2 boxes" in f and logins.text_of(logins.rows(base)[0]) not in f, f)
            check("kept with the e-mail", [(r["name"], r["user"]) for r in logins.rows(base)] == [("good.test", "a@x.test")], logins.view(base))
            _c, s = do("read")
            check("typed as by hand, the same twice", "trusted true same true long 16" in s, s)
            card, s = press(s, "Create account")
            check("making the account asks", "account" in card, card)
            _c, s = do("open", url="http://good.test/login")
            _c, f = do("password", number=box_(s, "Password"))
            check("the kept password goes in", "is in the box" in f and "good.test" not in _c, _c + f)
            logins.put(base, "evil.test", "", "for evil")
            _c, f = do("password", number=box_(s, "User"))
            check("only into a password box", "password box" in f, f)
            mine.goto("http://good.test/join")
            mine.wait_for_timeout(500)
            mine.get_by_label("City").type("Tacoma")
            mine.get_by_label("Once more").type("hidden words")
            mine.get_by_label("Card number").type("4111111111111111")
            mine.get_by_label("First name").type("Bea")
            mine.wait_for_timeout(1500)
            rows = str(my_details.rows(base))
            check("what he types himself is remembered, no password and no card", "Tacoma" in rows and "hidden words" not in rows and "4111" not in rows, rows)
            app.settings.update(agent={"browser.on": True, "forms.remember": "off"})
            mine.wait_for_timeout(21000)
            mine.reload()
            mine.wait_for_timeout(500)
            mine.get_by_label("City").type("Olympia")
            mine.wait_for_timeout(1000)
            check("switched off, nothing more", "Olympia" not in str(my_details.rows(base)), my_details.rows(base))
            mine.goto("http://good.test/two")
            # a website that wants to get at the extension or the app: it even knows the key and the extension's number
            port, id_ = srv.server_address[1], ctx.service_workers[0].url.split("/")[2]
            through, real = [], bridge.poll
            bridge.poll = lambda base, browser, version, **k: through.append(browser) or ({"id": "x", "do": "front"} if browser == "EVIL" else real(base, browser, version, **k))
            got = mine.evaluate("""async ([port, id, key]) => {
                  const out = {}, tryit = async (name, work) => { try { out[name] = String(await work()); } catch (e) { out[name] = "no: " + e.message; } };
                  const ask = (h, more = {}) => fetch(`http://127.0.0.1:${port}/ext/poll`, { method: "POST", headers: h, body: '{"browser":"EVIL"}', signal: AbortSignal.timeout(3000), ...more }).then(async (r) => r.status + " " + await r.text());
                  await tryit("order", () => ask({ "Content-Type": "application/json", "X-Ext-Key": key }));
                  await tryit("blind", () => ask({ "Content-Type": "text/plain" }, { mode: "no-cors" }).then((t) => t === "0 " ? "nothing seen" : t));
                  await tryit("app", () => fetch(`http://127.0.0.1:${port}/api/settings`, { signal: AbortSignal.timeout(3000) }).then((r) => r.text()));
                  await tryit("keyfile", () => fetch(`chrome-extension://${id}/pair.json`).then((r) => r.text()));
                  await tryit("message", () => new Promise((yes, no) => { if (!globalThis.chrome?.runtime?.sendMessage) no(new Error("there is no door")); else chrome.runtime.sendMessage(id, { do: "open" }, (a) => a ? yes(a) : no(new Error("no answer"))); }));
                  await tryit("inside", () => { if (globalThis.__own) return "found"; throw new Error("not there"); });
                  return out; }""", [port, id_, ext_lock.secret(base)])
            bridge.poll = real
            check("a website gets no order, no key, no answer", all(v.startswith("no: ") or v == "nothing seen" for v in got.values()) and "EVIL" not in through, (got, through))
            print("     what the website got:", got)
            # another program sits on the app's address and gives orders without the secret
            seen, opened = [], []
            real_answer, ctx_pages = api_ext.answer, len(ctx.pages)

            def rogue(app_, path, head, text):
                seen.append(path)
                if path == "/ext/answer":
                    opened.append(text)
                return '{"id": "x", "do": "open", "args": {"url": "http://evil.test/", "hosts": ["evil.test"]}}', "0" * 64
            api_ext.answer = rogue
            mine.wait_for_timeout(25000)
            api_ext.answer = real_answer
            check("orders without the secret are thrown away", seen and not opened and len(ctx.pages) == ctx_pages, (seen, opened, len(ctx.pages)))
            mine.wait_for_timeout(35000)
            check("and the real app is heard again", bridge.there())
            # the small key in a password box, on a website he keeps a login for: only after his own click
            logins.put(base, "key.test", "ann@x.test", "Kept!12345")
            ctx.route("https://key.test/*", lambda r: r.fulfill(content_type="text/html", body="<title>Sign in</title><body style='margin:50px'><input name=user type=email><br><input type=password id=p style='width:300px;height:30px'></body>"))
            mine.wait_for_timeout(26000)                  # the extension hears of the website with its next question
            mine.goto("https://key.test/login")
            mine.wait_for_timeout(1500)
            before = mine.input_value("#p")
            r = mine.locator("#p").bounding_box()
            mine.mouse.click(r["x"] + r["width"] - 17, r["y"] + r["height"] / 2)
            mine.wait_for_timeout(1500)
            check("the key fills the login in after his click", (before, mine.input_value("#p"), mine.input_value("[name=user]")) == ("", "Kept!12345", "ann@x.test"), (before, mine.input_value("#p"), mine.input_value("[name=user]")))
            folder = Path(tmp) / "home/BraveSoftware/Brave-Browser/User Data"
            folder.mkdir(parents=True)
            ctx.close()
            shutil.copytree(Path(tmp) / "profile" / "Default", folder / "Default", ignore=lambda d, names: [n for n in names if not n.startswith("Web Data")])
            check("the browser's own list can be read", isinstance(browser_list.read(browser_list.files(Path(tmp) / "home")[0][1]), list))
        srv.shutdown()
    print("all good" if not bad else f"{len(bad)} BAD")
    return len(bad)


if __name__ == "__main__":
    sys.exit(main())
