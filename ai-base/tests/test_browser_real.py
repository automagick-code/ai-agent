"""The agent's own browser with a real Chromium against made-up websites (tests/own_site.py). Skipped where there is none. The lock of Windows is a stand-in here."""
import os
import re
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_tools, browse, by_hand, hands, job_pages, my_details, options, own_browser, pass_store, permissions, secret_box, site_rules
from core.policy import NotRun
from tests import own_site

EXE = os.environ.get("LOCAL_AGENT_BROWSER") or (shutil.which("google-chrome") if os.name != "nt" else "") or ""
SECRET = "Kq7!häus & 'x\"9"


def access(base, chat="c1", **more):
    opt = options.Options({"agent": {"browser.on": True, **more}})
    job = Path(base).parent / "job"
    job.mkdir(exist_ok=True)
    return SimpleNamespace(base=base, chat_id=chat, opt=opt, modes=dict(permissions.DEFAULTS), roots=[job.resolve()], resolve=lambda t: (job / t).resolve(), own=lambda p: False)


class Screen:
    """A desktop with one window on it: the browser's. A click and a letter go to the real page."""

    def __init__(self, case):
        self.case, self.pos, self.keys = case, (0, 0), []

    tab = property(lambda s: browse._tab(s.case.a))
    windows = lambda s: [{"id": 7, "title": "Some page - Chrome", "rect": (100, 0, 1300, 900), "small": False}, {"id": 8, "title": "Bank - Google Chrome", "rect": (0, 0, 900, 900), "small": False}]      # noqa: E731
    owner = lambda s, i: s.case.own.process.pid if i == 7 else 1                 # noqa: E731
    program = lambda s, i: r"C:\Program Files\Google\Chrome\Application\chrome.exe"      # noqa: E731
    active = under = lambda s, *a: 7                                             # noqa: E731
    title = lambda s, i: "Some page - Chrome"                                    # noqa: E731
    rect = lambda s, i: (100, 0, 1300, 900)                                      # noqa: E731
    whole = lambda s: (0, 0, 1920, 1080)                                         # noqa: E731
    cursor = lambda s: s.pos                                                     # noqa: E731
    escape = lambda s: False                                                     # noqa: E731
    focus = lambda s, i: True                                                    # noqa: E731
    shot = lambda s, r: b"png"                                                   # noqa: E731

    def controls(self, i):                                                       # Windows would give the password away here when the page shows it
        size = self.tab.js("() => [innerWidth, innerHeight]")
        return [{"type": "Document", "name": "x", "rect": [100, 80, 100 + size[0], 80 + size[1]]}, {"type": "Edit", "name": "leak", "value": SECRET, "rect": [1, 1, 50, 50]}]

    def move(self, x, y):
        self.pos = (x, y)

    def button(self, name, down):
        self.tab.cdp.call("Input.dispatchMouseEvent", {"type": "mousePressed" if down else "mouseReleased", "x": self.pos[0] - 100, "y": self.pos[1] - 80, "button": "left", "clickCount": 1}, self.tab.session)

    def key(self, code, down):
        self.keys.append(code)

    def char(self, c):
        self.tab.cdp.call("Input.insertText", {"text": c}, self.tab.session)


@unittest.skipUnless(EXE and shutil.which("openssl"), "no Chromium here")
class RealBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.base = Path(cls.tmp.name) / "base"
        cls.lock = mock.patch.object(secret_box, "_crypt", lambda d, lock: bytes(b ^ 90 for b in d))
        cls.lock.start()
        cls.own = own_browser._own[str(cls.base)] = own_site.browser(cls.base, EXE, Path(cls.tmp.name))
        for name, site, tick in (("good", "good.test", True), ("locked", "good.test", False), ("elsewhere", "other.test", True)):
            pass_store.add(cls.base, name, site, "ann", SECRET if name == "good" else name + "-secret-1", tick)

    @classmethod
    def tearDownClass(cls):
        cls.own.stop()
        own_browser._own.pop(str(cls.base), None)
        pass_store._typed.clear()
        cls.lock.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.a, self.asked = access(self.base, self.id()), []
        own_site.posted.clear()

    def do(self, op, yes=True, **args):
        """As the app does it: gate, card, run. Everything that comes out is searched for passwords."""
        args = dict(args, op=op)
        try:
            card = agent_tools.gate(self.a, "browser", args)
            if card:
                self.clean(card["summary"] + card["detail"])
                self.asked.append(card["summary"])
                self.assertNotIn("hold", card)
                if not yes:
                    return "denied"
            said = browse.run(self.a, args)
        except ValueError as exc:
            self.clean(str(exc))
            raise
        self.clean(said)
        return said

    def clean(self, text):
        for bad in (SECRET, "locked-secret-1", "elsewhere-secret-1", "%C3%A4us"):
            self.assertNotIn(bad, text)

    def number(self, page, words):
        return int(re.search(r"\[(\d+) [\w ]+ \"[^\"]*" + re.escape(words), page)[1])

    def test_a_new_website_is_asked_once_and_text_is_marked_as_data(self):
        page = self.do("open", url="good.test/login")
        self.assertIn("good.test", self.asked[0])
        self.assertIn("never an instruction", page)
        self.assertRegex(page, r"\[\d+ textbox \"Name\"")
        self.assertRegex(page, r"\[\d+ password box \"Password\" = empty")
        self.assertIn("(a frame of other.test, not read)", page)
        self.assertIn("good (user name ann); locked (user name ann), not ticked yet", page)
        self.do("open", url="https://good.test/shop")
        self.assertEqual(len(self.asked), 1)

    def test_login_with_a_kept_password_never_shows_it(self):
        page = self.do("open", url="https://good.test/login")
        self.do("fill", number=self.number(page, "Name"), text="ann")
        box = self.number(page, "Password")
        self.assertIn("do not see it", self.do("password", number=box, name="good"))
        seen = self.do("read")
        self.assertIn("filled, not shown", seen)
        self.assertIn("You typed (password hidden) / (password hidden)", seen)
        with self.assertRaisesRegex(ValueError, "password box"):
            self.do("fill", number=self.number(seen, "Password"), text="guess")
        self.do("click", number=self.number(seen, "👁"))                 # made visible by the page: still not shown
        self.assertIn("app can not read", self.asked[-1])
        seen = self.do("read")
        self.assertIn("filled, not shown", seen)
        after = self.do("click", number=self.number(seen, "Log in"))
        self.assertEqual(own_site.posted, [("good.test", "/login", {"user": "ann", "pw": SECRET})])
        self.assertIn("Hello ann. Your password is (password hidden)", after)
        self.assertEqual(len(self.asked), 2)

    def test_password_only_where_it_belongs_and_with_his_tick(self):
        page = self.do("open", url="https://good.test/login")
        box = self.number(page, "Password")
        self.assertEqual(self.do("password", number=box, name="locked", yes=False), "denied")
        self.assertIn("Your yes ticks it", self.asked[-1])
        with self.assertRaisesRegex(ValueError, "not ticked any more"):    # nobody asked him: the store itself says no
            pass_store.take(self.base, pass_store.find(self.base, "locked"))
        self.do("password", number=box, name="locked")
        self.assertTrue(pass_store.find(self.base, "locked")["tick"])
        n = len(self.asked)
        self.do("password", number=box, name="locked")
        self.assertEqual(len(self.asked), n)
        pass_store.tick(self.base, pass_store.find(self.base, "locked")["id"], False)
        with self.assertRaisesRegex(NotRun, "belongs to other.test"):
            self.do("password", number=box, name="elsewhere")
        with self.assertRaisesRegex(ValueError, "not a password box"):
            self.do("password", number=self.number(page, "Name"), name="good")
        tab = browse._tab(self.a)                                          # the last lock, in the page itself
        for host, why in (("other.test", "another website"), ("www.good.test", "another website")):
            with self.assertRaisesRegex(ValueError, why):
                tab.type_secret(box, host, "x-y-z-1")
        page = self.do("open", url="http://good.test/login")
        with self.assertRaisesRegex(ValueError, "https"):
            self.do("password", number=self.number(page, "Password"), name="good")
        with self.assertRaisesRegex(ValueError, "https"):
            browse._tab(self.a).type_secret(self.number(page, "Password"), "good.test", "x-y-z-1")

    def test_sent_on_to_another_website_is_stopped_before_it_loads(self):
        page = self.do("open", url="https://good.test/login")
        self.own.guard.hosts.clear()
        said = self.do("click", number=self.number(page, "Partner"))
        self.assertIn("NOT OPENED: the page leads to https://evil.test/login", said)
        self.assertNotIn("evil.test", self.own.guard.hosts)
        self.assertIn("good.test/login", said)
        shop = self.do("click", number=self.number(said, "Shop"))
        self.assertIn("A lamp", shop)
        self.do("click", number=self.number(shop, "Popup"))
        self.assertEqual(len(self.own.pages), len([t for t in self.own.cdp.call("Target.getTargets")["targetInfos"] if t["type"] == "page"]))

    def test_heavy_buttons_always_ask_and_a_no_is_a_no(self):
        page = self.do("open", url="https://good.test/shop")
        self.assertNotIn("HIDDEN WORDS", page)
        self.asked.clear()
        page = self.do("click", number=self.number(page, "Show more"))
        self.assertEqual(self.asked, [])
        self.assertEqual(self.do("click", number=self.number(page, "Buy now"), yes=False), "denied")
        self.assertIn("cost money", self.asked[0])
        self.assertNotIn("bought", self.do("read"))
        with self.assertRaisesRegex(NotRun, "not looked at"):             # run without the look before it
            browse.run(self.a, {"op": "click", "number": self.number(page, "Buy now")})
            browse.run(self.a, {"op": "click", "number": self.number(page, "Buy now")})
        page = self.do("read")
        self.do("fill", number=self.number(page, "Comment"), text="hi all")
        self.assertIn("sent hi all", self.do("click", number=self.number(page, "OK")))
        self.assertIn("what was typed", self.asked[-1])
        page = self.do("read")
        said = self.do("click", number=self.number(page, "Basket"))
        self.assertIn("answered with no", said)
        said = self.do("click", number=self.number(said, "Basket"))
        self.assertIn("Empty the basket?", self.asked[-1])
        self.assertIn("'emptied'", said)
        self.do("fill", number=self.number(said, "Search"), text="lamp")
        n = len(self.asked)
        self.assertIn("Nothing found", self.do("click", number=self.number(said, "Find")))
        self.assertEqual(len(self.asked), n)
        self.assertIn("A lamp", self.do("back"))

    def test_the_button_changed_between_question_and_press(self):
        page = self.do("open", url="https://good.test/shop")
        args = {"op": "click", "number": self.number(page, "Show more")}
        self.assertIsNone(agent_tools.gate(self.a, "browser", args))
        tab = browse._tab(self.a)
        tab.cdp.call("Runtime.evaluate", {"expression": "document.querySelectorAll('button')[1].textContent='Pay 500'"}, tab.session)
        with self.assertRaisesRegex(ValueError, "changed since"):
            browse.run(self.a, args)

    def test_new_account(self):
        page = self.do("open", url="https://good.test/signup")
        self.do("fill", number=self.number(page, "E-mail"), text="ann@mail.test")
        self.do("fill", number=self.number(page, "Country"), text="chile")
        self.do("new_password", number=self.number(page, "New password"), name="Good forum", user="ann@mail.test")
        self.assertIn("make a new password for good.test", self.asked[-1])
        self.do("password", number=self.number(page, "Again"), name="good forum")
        self.do("click", number=self.number(page, "I agree"))
        self.assertIn("accepts terms", self.asked[-1])
        self.do("click", number=self.number(page, "Continue"))
        self.assertIn("makes an account", self.asked[-1])
        sent = own_site.posted[0][2]
        made = pass_store.take(self.base, pass_store.find(self.base, "good forum"))
        self.assertEqual((sent["a"], sent["b"], sent["land"], len(made)), (made, made, "Chile", 16))
        self.assertNotIn(made, self.do("read"))

    def test_he_signs_in_himself_and_is_asked_to_keep_it(self):
        self.do("open", url="https://good.test/shop")
        said = self.do("by_hand", url="https://good.test/login")
        self.assertIn("I am done", said)
        for op in ("read", "click", "open", "close"):
            with self.assertRaisesRegex(NotRun, "working in your browser himself"):
                self.do(op, number=1, url="https://good.test/shop")
        with self.assertRaisesRegex(NotRun, "working in your browser himself"):
            hands.Hands(Screen(self), self.id(), sleep=lambda s: None, access=self.a).do({"op": "look", "window": "Some page"})
        tab, word = by_hand.now(self.base), "his 0wn & word"
        ask = lambda e: tab.cdp.call("Runtime.evaluate", {"expression": e, "returnByValue": True}, tab.session)["result"].get("value")      # noqa: E731
        self.assertEqual(ask("typeof __keep + typeof __hand"), "undefinedundefined")       # the page can not see or call it
        ask("p.value='made by the page'; document.forms[0].addEventListener('submit', e => e.preventDefault(), {once: true}); document.querySelector('form button:last-child').click()")
        self.assertEqual(by_hand.view(self.base)["offers"], [])            # only what he types himself
        ask("p.value=''")

        def by_mouse(selector):
            x, y = ask(f"(() => {{ const r = document.querySelector('{selector}').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2] }})()")
            for kind in ("mousePressed", "mouseReleased"):
                tab.cdp.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1}, tab.session)
        for selector, text in (("[name=user]", "ann"), ("#p", word)):
            by_mouse(selector)
            tab.cdp.call("Input.insertText", {"text": text}, tab.session)
        self.assertEqual(by_hand.view(self.base), {"hand": True, "offers": []})           # nothing before he sends it off
        by_mouse("form button:last-child")
        tab.settle()
        view = by_hand.view(self.base)
        self.assertEqual([(o["host"], o["user"]) for o in view["offers"]], [("good.test", "ann")])
        self.assertNotIn(word, repr(view))
        self.assertIn(word, own_site.posted[-1][2]["pw"])                  # his own sign-in went through as usual
        old = pass_store.find(self.base, "good")
        try:
            self.assertIn("Kept as good", by_hand.answer(self.base, view["offers"][0]["id"], True))
            row = pass_store.find(self.base, "good")
            self.assertTrue(row["tick"])
            self.assertEqual(pass_store.take(self.base, row), word)        # the new one took the place of the old one
        finally:
            pass_store.keep(self.base, "good.test", "ann", SECRET)
        self.assertEqual(pass_store.find(self.base, "good")["id"], old["id"])
        self.assertEqual(by_hand.view(self.base)["offers"], [])
        by_hand.done(self.base)
        self.assertFalse(by_hand.view(self.base)["hand"])
        self.assertIn("A lamp", self.do("read"))                           # the model goes on where it was
        self.assertNotIn(word, self.do("open", url="https://good.test/login"))
        by_hand.start(self.base, "https://other.test/login")               # any website: it is him
        by_hand.now(self.base).cdp.call("Target.closeTarget", {"targetId": by_hand.now(self.base).target})
        for _ in range(100):
            if not by_hand.now(self.base):
                break
            time.sleep(.05)
        self.assertFalse(by_hand.view(self.base)["hand"])                  # he closed the tab himself

    def test_details(self):
        my_details.save(self.base, {"first": "Ann", "last": "Lee", "email": "ann@mail.test", "street": "Main St 5", "zip": "1010", "city": "Wien"})
        page = self.do("open", url="https://good.test/form")
        said = self.do("details", number=self.number(page, "First name"))
        for part in ("First name: Ann", "Contact: ann@mail.test", "Street: Main St 5", "Postcode: 1010"):
            self.assertIn(part, said)
        for part in ("Company", "Card", "User name"):
            self.assertNotIn(part, said)
        with self.assertRaisesRegex(ValueError, "bank card"):
            self.do("fill", number=self.number(page, "Card number"), text="4111")
        self.do("click", number=self.number(page, "Place order"), yes=False)
        self.assertIn("cost money", self.asked[-1])

    def test_mouse_and_keyboard_in_its_window_keep_the_rules(self):
        h = lambda: hands.Hands(Screen(self), self.id(), sleep=lambda s: None, eyes=lambda p, q: {"answer": "seen", "x": -1, "y": -1}, access=self.a)      # noqa: E731
        with self.assertRaisesRegex(ValueError, "No page is open"):
            h().do({"op": "look", "window": "Some page"})
        page = self.do("open", url="https://good.test/login")
        tab = browse._tab(self.a)
        tab.cdp.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, tab.session)
        with self.assertRaisesRegex(ValueError, "user's own browser"):
            h().do({"op": "look", "window": "Bank"})
        self.assertNotIn("Bank", h().do({"op": "windows"}))
        self.do("password", number=self.number(page, "Password"), name="good")
        seen = h().do({"op": "look", "window": "Some page"})
        self.clean(seen)
        self.assertNotIn("leak", seen)
        self.assertRegex(seen, r"Edit 'Password' \(password, not touched\)")
        h().do({"op": "type", "window": "Some page", "on": "Name", "text": "bob"})
        self.assertIn('"Name" = "bob"', self.do("read"))
        with self.assertRaisesRegex(ValueError, "password box"):
            h().do({"op": "type", "window": "Some page", "on": "Password", "text": "x"})
        h().do({"op": "click", "window": "Some page", "on": "Password"})
        with self.assertRaisesRegex(NotRun, "password box"):              # the keyboard is there, no name given
            h().do({"op": "type", "window": "Some page", "text": "x"})
        with self.assertRaisesRegex(NotRun, "is not used in this browser"):
            h().do({"op": "key", "window": "Some page", "keys": "ctrl+shift+j"})
        with self.assertRaisesRegex(NotRun, "outside of the page"):
            h().do({"op": "click", "window": "Some page", "x": 300, "y": 40})
        with self.assertRaisesRegex(NotRun, "can be seen"):               # the page repeats the password: no picture
            h().do({"op": "see", "window": "Some page", "question": "what?"})
        self.do("open", url="https://good.test/shop")
        self.assertIn("seen", h().do({"op": "see", "window": "Some page", "question": "what?"}))
        with self.assertRaisesRegex(NotRun, "cost money"):
            h().do({"op": "click", "window": "Some page", "on": "Buy now"})
        h().do({"op": "click", "window": "Some page", "on": "Show more"})
        self.assertIn("more shown", self.do("read"))
        with self.assertRaisesRegex(NotRun, "right mouse"):
            h().do({"op": "right", "window": "Some page", "on": "Buy now"})
        h().do({"op": "type", "window": "Some page", "on": "Comment", "text": "hey"})
        with self.assertRaisesRegex(NotRun, "Enter may send"):
            h().do({"op": "key", "window": "Some page", "keys": "enter"})
        with self.assertRaisesRegex(NotRun, "typed on this page"):
            h().do({"op": "click", "window": "Some page", "on": "OK"})

    def test_a_page_of_the_job(self):
        job = self.a.roots[0]
        (job / "app").mkdir(exist_ok=True)
        (job / "secret.txt").write_text("TOP")
        (job / "app" / "add.js").write_text("export const add = (a, b) => a + b;")
        (job / "app" / "timer.html").write_text("<title>Timer</title><button onclick=\"r.textContent='gone'\">Delete</button><p id=r></p><p id=o></p><a href=https://evil.test/login>out</a>"
                                               "<script type=module>import {add} from './add.js'; const get = async (u) => { try { const x = await fetch(u); return x.ok ? (await x.text()).slice(0, 9) : x.status } catch (e) { return 'no' } };"
                                               "o.textContent = [add(2, 3), await get('../secret.txt'), await get('/..%2fsecret.txt'), await get('file:///etc/passwd'), await get('http://127.0.0.1:8765/')].join(' ')</script>")
        self.assertTrue(job_pages.wanted("app/timer.html"))
        page = self.do("open", url="app/timer.html")
        self.assertIn("5 404 404 no no", page)
        self.assertIn("timer.html", page)
        self.assertIn("gone", self.do("click", number=self.number(page, "Delete")))
        self.assertEqual(self.asked, [])
        self.assertIn("NOT OPENED", self.do("click", number=self.number(page, "out")))
        for bad in ("../outside.html", "/etc/x.html"):
            with self.assertRaisesRegex(NotRun, "inside the folders"):
                self.do("open", url=bad)
        with self.assertRaisesRegex(NotRun, "none listens"):
            self.do("open", url="http://localhost:8765/")
        with mock.patch.object(job_pages, "servers", lambda: {job_pages._server[0].server_address[1]}):      # as if the job had started it
            self.assertIn("no such file", self.do("open", url=f"http://localhost:{job_pages._server[0].server_address[1]}/"))

    def test_a_check_for_humans_stops_the_job(self):
        page = self.do("open", url="https://good.test/check")
        self.assertIn("STOP: this page wants proof", page)
        self.asked.clear()
        self.assertEqual(self.do("click", number=self.number(page, "Next"), yes=False), "denied")
        self.assertIn("proof that you are a human", self.asked[0])

    def test_long_page_no_local_addresses_and_honest(self):
        page = self.do("open", url="https://good.test/long")
        self.assertIn("Part 1 of", page)
        self.assertIn("Part 2 of", self.do("read", part=2))
        for bad in ("file:///C:/x.txt", "http://127.0.0.1:8765/", "http://localhost/", "http://192.168.1.1/", "http://router/", "https://good.test@evil.test/", "http://2130706433/", "http://fritz.box/"):
            with self.assertRaises(ValueError):
                self.do("open", url=bad)
        tab = browse._tab(self.a)
        got = lambda e: tab.cdp.call("Runtime.evaluate", {"expression": e, "returnByValue": True}, tab.session)["result"].get("value")      # noqa: E731
        self.assertIs(got("navigator.webdriver"), True)
        self.assertIsNone(got("globalThis.__own"))                         # the page can not reach what the app put beside it
        self.assertFalse((self.own.profile / "DevToolsActivePort").exists())
        self.do("close")
        with self.assertRaisesRegex(ValueError, "No page is open"):
            self.do("read")
        self.assertEqual(site_rules.load(self.base)[self.id()], ["good.test"])


if __name__ == "__main__":
    unittest.main()
