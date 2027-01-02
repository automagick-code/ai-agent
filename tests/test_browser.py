"""Working in his browser, without a browser: the line to the extension, websites, buttons, his browser for mouse and commands, his yes in the chat, the page. With a real browser: tasks/browser_real.py."""
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_tools, approvals, bridge, browse, browser_yes, click_rules, ext_lock, guard, hands, his_browser, his_tab, my_details, options, permissions, places, policy, site_own, site_rules
from core.app import App
from core.policy import NotRun
from tests.helpers import FAKE_PREFIX
from tests.test_hands import Fake
from web.server import make_server


def button(name, **more):
    return {"kind": "button", "name": name, "href": "", "around": "", "submits": False, "method": "", "secrets": 0, "card": False, "dirty": False, **more}


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "base"
        self.app = App(self.base, launcher=lambda: (FAKE_PREFIX, None))

    def access(self, **more):
        self.app.settings.update(agent=more)
        return permissions.Access(self.app, "c1")


class Line(Folder):
    """The app and the extension: orders go out, answers come back, only with the key."""

    def setUp(self):
        super().setUp()
        bridge._seen.update(at=0.0, browser="", version="")
        bridge._orders.clear()
        self.addCleanup(bridge._seen.update, at=0.0)

    def test_an_order_and_its_answer(self):
        def extension():
            job = bridge.poll(self.base, "Brave", "", hold=5)
            bridge.answer(job["id"], {"ok": True, "value": [job["do"], job["args"]]})
        threading.Thread(target=extension, daemon=True).start()
        self.assertEqual(bridge.call("state", tab=3), ["state", {"tab": 3}])
        self.assertEqual((bridge.status(), bridge._orders, bridge._answers), ({"there": True, "browser": "Brave"}, [], {}))
        bridge.answer("nobody", {"ok": True})
        self.assertEqual(bridge._answers, {})

    def test_errors_in_words(self):
        for said, kind, word in (("closed", bridge.Gone, "op open"), ("No tab with id: 5.", bridge.Gone, "op open"), ("Cannot access a chrome:// URL", ValueError, "closed to extensions"), ("unknown", ValueError, "older version"), ("Another debugger is already attached to the tab with id: 5.", ValueError, "F12")):
            threading.Thread(target=lambda s=said: bridge.answer(bridge.poll(self.base, "x", "", 5)["id"], {"ok": False, "error": s}), daemon=True).start()
            with self.assertRaisesRegex(kind, word):
                bridge.call("state", tab=5)
        bridge._seen["at"] = -1000.0
        with mock.patch.object(bridge.time, "monotonic", side_effect=iter(range(100, 10000, 10))), self.assertRaisesRegex(bridge.Gone, "Computer use, Browser"):
            bridge.call("state", tab=5)

    def test_only_the_extension_with_the_key(self):
        (self.base / "extension").mkdir(parents=True)
        (self.base / "extension" / "manifest.json").write_text('{"version": "2.0"}')
        srv = make_server(self.app)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        port, code = srv.server_address[1], ext_lock._read(ext_lock._pair(self.base))["code"]

        def post(headers, path="poll", body=None, method="POST"):
            r = urllib.request.Request(f"http://127.0.0.1:{port}/ext/{path}", headers=headers, data=json.dumps(body or {"version": "1.0"}).encode() if method == "POST" else None, method=method)
            try:
                with urllib.request.urlopen(r, timeout=10) as got:
                    return got.status, json.loads(got.read())
            except urllib.error.HTTPError as exc:
                return exc.code, {}
        ext, sign, n = {"Origin": "chrome-extension://abc"}, ext_lock.sign, "n" * 32
        self.assertEqual(post(ext, "pair", {"nonce": n, "proof": sign("wrong", "pair", n)})[0], 403)
        self.assertEqual(post({"Origin": "https://evil.test"}, "pair", {"nonce": n, "proof": sign(code, "pair", n)})[0], 403)
        got = post(ext, "pair", {"nonce": n, "proof": sign(code, "pair", n)})[1]
        key = sign(code, "secret", n, got["nonce"])
        self.assertEqual(got["proof"], sign(key, "app", n))                # the app knows the code too

        def signed(nonce, path="poll", key=key, apart=0, body=None):
            body = body or {"version": "1.0"}
            at = str(int((time.time() + apart) * 1000))
            return {**ext, "X-Ext-Time": at, "X-Ext-Nonce": nonce, "X-Ext-Sign": sign(key, "ask", f"/ext/{path}", at, nonce, json.dumps(body))}
        a, b, c, d = ("%032d" % i for i in range(4))
        self.assertEqual(post(signed(a))[1]["reload"], True)               # the app has a newer one
        self.assertEqual(ext_lock.secret(self.base), key)
        self.assertNotIn("code", ext_lock._read(ext_lock._pair(self.base)))      # good once
        self.assertEqual(post(ext, "pair", {"nonce": n, "proof": sign(code, "pair", n)})[0], 403)
        for bad in ({}, ext, signed(a), signed(b, key="x"), signed(b, apart=-600), {**signed(b), "Origin": "https://evil.test"}, signed(b, "answer"), signed(b, body={"version": "9"}), {**ext, "X-Ext-Key": self.app.token}):
            self.assertEqual(post(bad)[0], 403, bad)
        self.assertEqual(post(signed(b), method="GET")[0], 403)
        self.assertEqual(post(signed(c, "answer", body={"id": "x"}), "answer", {"id": "x"})[0], 200)
        self.assertEqual(post(signed(d, "other"), "other")[0], 400)
        ext_lock.invite(self.base)                                         # put in once more: the old one counts until the new one speaks
        self.assertEqual(post(signed("e" * 32))[0], 200)
        (self.base / "config" / "browser_extension_key").write_text("k" * 43)
        self.assertEqual(post({**ext, "X-Ext-Key": "k" * 43})[1], {"reload": True})      # version 1.1 of the extension
        self.assertEqual(post({**ext, "X-Ext-Key": "k" * 43}, "answer")[0], 403)


class Rules(unittest.TestCase):
    def test_websites(self):
        for name, listed, want in (("good.test", ["good.test"], True), ("a.good.test", ["good.test"], True), ("good.test", ["a.good.test"], False), ("badgood.test", ["good.test"], False),
                                   ("ann.github.io", ["github.io"], False), ("bob.co.uk", ["co.uk"], False), ("www.bbc.co.uk", ["bbc.co.uk"], True)):
            self.assertIs(site_rules.fits(name, listed), want, name)
        self.assertEqual(site_rules.host("HTTPS://Good.TEST./x"), "good.test")
        self.assertIn("unusual letters", site_rules.odd(site_rules.host("https://gооgle.com/")))      # two Russian letters
        for bad in ("https://1.2.3.4/", "https://[::1]/", "http://0x7f.0.0.1/", "http://pc/", "http://nas.local/", "http://fritz.box", "https://a@b.com/", "https://a.com\\@b.com/", "ftp://a.com/", "javascript:1", "https://a..com/"):
            with self.assertRaises(ValueError, msg=bad):
                site_rules.host(bad)

    def test_what_always_asks(self):
        for name in ("Buy now", "Pay $20", "Place order", "Create account", "Sign up", "Delete", "Delete my account", "Send", "Post", "Publish", "I agree", "Accept all", "Continue with Google", "Subscribe", "Confirm", "Jetzt kaufen", "Konto löschen", "Senden", "Acheter", "", "購入"):
            self.assertTrue(click_rules.reasons(button(name)), name)
        for name in ("Show more", "Next", "Menu", "Close", "Reject all", "Only necessary cookies", "Search", "2", "Filter"):
            self.assertEqual(click_rules.reasons(button(name, dirty=True)), [], name)
        self.assertEqual(click_rules.reasons(button("Log in", secrets=1, submits=True, method="post", dirty=True)), [])
        self.assertTrue(click_rules.reasons(button("Continue", secrets=1, submits=True, method="post", dirty=True)))
        self.assertTrue(click_rules.reasons(button("Continue", around="By clicking Continue you agree to our Terms of Service.")))
        self.assertTrue(click_rules.reasons(button("Do it", dirty=True)))
        self.assertTrue(click_rules.reasons(button("I agree to the terms", kind="checkbox")))
        link = lambda name, href="https://a.test/x": click_rules.reasons(button(name, kind="link", href=href))      # noqa: E731
        self.assertEqual((link("Latest posts"), link("Sign up"), link("How to delete a file on Windows 11")), ([], [], []))
        self.assertTrue(link("Delete") and link("here", "https://a.test/item?delete=5"))
        self.assertIn("human", click_rules.forbidden(button("I'm not a robot")))
        self.assertTrue(click_rules.forbidden(button("Show password")))
        self.assertTrue(click_rules.forbidden(button("mail", kind="link", href="mailto:a@b.c")))

    def test_his_own_list(self):
        with tempfile.TemporaryDirectory() as base:
            for name, what in (("https://www.mail.test/inbox", "login"), ("news.test", "use"), ("bank.test", "never"), ("open.bank.test", "use")):
                site_rules.rule(base, name, what)
            site_rules.allow(base, "c", "shop.test")
            self.assertFalse(site_rules.may_sign_in(base, "c", "shop.test"))
            site_rules.allow(base, "c", "login shop.test")
            site_rules.allow(base, "c", "shop.test")                       # a later yes to the website takes the signing in not away
            self.assertEqual(site_rules.listed(base, "c"), ["mail.test", "news.test", "open.bank.test", "shop.test"])
            self.assertEqual(site_rules.listed(base, "other"), site_rules.listed(base, "c"))
            self.assertEqual([site_rules.may_sign_in(base, "c", x) for x in ("shop.test", "a.shop.test", "mail.test", "a.mail.test", "news.test")], [True, True, True, True, False])
            self.assertEqual([site_rules.never(base, x) for x in ("bank.test", "my.bank.test", "open.bank.test", "news.test")], [True, True, False, False])
            site_rules.rule(base, "bank.test", "")
            self.assertFalse(site_rules.never(base, "bank.test"))
            self.assertRaises(ValueError, site_rules.rule, base, "127.0.0.1", "use")

    def test_his_browser_is_known_by_its_program(self):
        for yes in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "msedge.exe", "FIREFOX.EXE", r"C:\x\brave.exe", "vivaldi.exe"):
            self.assertTrue(his_browser.is_browser(yes))
        for no in ("notepad.exe", "msedgewebview2.exe", r"C:\chrome\calc.exe", ""):
            self.assertFalse(his_browser.is_browser(no))
        for bad in ("start https://x.com", "Start-Process kitchen-timer.html", "python -m webbrowser x.html", '& "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" a', "explorer http://x.com", ".\\page.html", "ii pic.svg", 'os.startfile(r"C:\\x\\k.html")'):
            self.assertTrue(his_browser.opened_by(bad), bad)
        for fine in ("curl https://x.com", "type k.html", "start notepad k.html", "taskkill /im chrome.exe", "Get-Process chrome", "copy a.html b.html", "python -m http.server", "chrome --headless --dump-dom a.html", "git add k.html"):
            self.assertEqual(his_browser.opened_by(fine), "", fine)


class Permission(Folder):
    def test_off_by_default(self):
        access = self.access()
        names = lambda a: [s["function"]["name"] for s in agent_tools.specs(a.modes, a.opt)]      # noqa: E731
        self.assertNotIn("browser", names(access))
        with self.assertRaisesRegex(NotRun, "switched off.*Computer use, Browser"):
            agent_tools.gate(access, "browser", {"op": "open", "url": "https://good.test"})
        with self.assertRaisesRegex(NotRun, "switched off"):
            browse.run(access, {"op": "read"})
        self.assertIn("browser", names(self.access(**{"browser.on": True})))
        self.assertIsNone(agent_tools.gate(access, "web_fetch", {"url": "https://anything.test"}))      # reading is not touched

    def test_a_command_never_opens_his_browser(self):
        for on, word in ((False, "switched off now"), (True, "tool browser")):
            access = self.access(**{"browser.on": on, "do.commands": "yes"})
            got = agent_tools.gate(access, "run_command", {"command": "Start-Process timer.html"})
            self.assertRegex(got["summary"] + got["hint"], "user's own browser(?s:.*)" + word)
        script = access.roots[0] / "show.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("import webbrowser\nwebbrowser.open('https://x.test')\n")
        self.addCleanup(script.unlink)
        self.assertIn("webbrowser.open", agent_tools.gate(access, "run_command", {"command": f'python "{script}"'})["detail"])

    def test_no_way_around_the_app(self):
        access = self.access()
        for bad in ("type config\\browser_extension_key", "type extension\\pair.json", "type config\\browser_line.json", 'python -c "from core import logins; print(logins.rows(1))"', "curl http://127.0.0.1:8765/api/logins", "curl http://127.0.0.1:8765/ext/poll", 'python -c "from core.secret_box import open_"', "curl http://127.0.0.1:8765/api/browser"):
            with self.assertRaises(NotRun, msg=bad):
                agent_tools.gate(access, "run_command", {"command": bad})
        for name in ("browser_extension_key", "browser_line.json", "browser_details.json", "logins.json"):
            self.assertTrue(places.secret(f"C:/x/config/{name}"), name)
        self.assertFalse(his_browser.around("python -m unittest tests.test_secret_box") or his_browser.around("git add core/secret_box.py"))

    def test_mouse_and_keyboard_refuse_his_browser(self):
        for on in (False, True):
            desk = Fake()
            desk.rows[2]["title"] = "Notes for me"
            desk.program = lambda i: r"C:\B\brave.exe" if i == 3 else r"C:\Windows\explorer.exe"
            h = hands.Hands(desk, "c", sleep=lambda s: None, access=self.access(**{"browser.on": on}))
            for args in ({"op": "look"}, {"op": "click", "x": 5, "y": 5}, {"op": "type", "text": "x"}, {"op": "key", "keys": "enter"}, {"op": "see"}, {"op": "focus"}, {"op": "scroll"}):
                with self.assertRaisesRegex(ValueError, "only in the tab of your job"):
                    h.do({**args, "window": "Notes for me"})
            self.assertNotIn("for me", h.do({"op": "windows"}))
            with self.assertRaisesRegex(ValueError, "user's own browser"):      # the Run box of Windows
                h.do({"op": "type", "window": "Notes", "text": "https://x.test"})
            desk.under = lambda x, y: 3
            with self.assertRaisesRegex(ValueError, "lies over"):
                h.do({"op": "click", "window": "Notes", "x": 150, "y": 150})
            self.assertEqual(desk.log, [])

    def ask(self, **words):
        """The question for a new website, answered by nobody: does the box come?"""
        access = self.access(**{"browser.on": True, "browser.sites": "words", **words})
        card = agent_tools.gate(access, "browser", {"op": "open", "url": "https://good.test/login"})
        self.assertIn("good.test", card["summary"])
        events, wait = [], approvals.wait(card)
        try:
            while True:
                events.append(next(wait))
                if events[-1]["type"] == "approve":
                    wait.close()
                    return "box", events[-1]
        except StopIteration as end:
            return end.value, events

    def test_his_yes_in_the_chat_and_every_doubt_ends_in_the_box(self):
        self.assertEqual(self.ask()[0], "box")                             # the bot is off
        for answer in (("ask", "not clear"), ("maybe", ""), None, 5):
            with mock.patch.object(guard, "clearly_allowed", return_value=answer):
                self.assertEqual(self.ask()[0], "box", answer)
        with mock.patch.object(guard, "clearly_allowed", side_effect=OSError("no model")):
            got, event = self.ask()
            self.assertEqual(got, "box")
            self.assertIn("did not work", event["detail"])
        with mock.patch.object(guard, "clearly_allowed", return_value=("yes", "he said so")) as asked:
            self.assertIs(self.ask()[0], True)
            self.assertEqual(asked.call_args[0], ("work on the website https://good.test", "c1", "site"))
            browser_yes.taken_back(self.base, "good.test")                 # on the page: what he wrote before counts no more
            self.assertEqual(self.ask()[0], "box")
            browser_yes.given(self.base, "good.test")
            self.assertIs(self.ask()[0], True)
            (self.base / "config" / "browser_back.json").write_text("{broken")
            self.assertEqual(self.ask()[0], "box")

    def test_with_the_real_rules_of_the_bot(self):
        access = self.access(**{"browser.on": True, "answers.smart": True})
        go = {"quote": "log in at good.test", "says": "order", "same": True, "reason": "You said so.", "decision": "go"}
        for text, want in (("please log in at good.test and look for news", True), ("read what good.test says", "box"), ("don't go to good.test", "box"), ("log in at good.test.evil.test", "box")):
            guard.heard("c1", [{"role": "user", "content": text}], access)
            with mock.patch.object(guard, "_model", lambda s, q: go):
                self.assertEqual(self.ask(**{"answers.smart": True})[0], want, text)
        guard.heard("c1", [{"role": "user", "content": "please log in at good.test"}], access)
        self.assertEqual(self.ask(**{"answers.smart": True})[0], "box")    # no model is loaded

    def tab(self, d, url="https://good.test/", text="x" * 2000):
        tab = SimpleNamespace(passed=None, wants={}, url=lambda: url, describe=lambda n: d, human_ok="", document=lambda: "L", run=lambda op, *a: {"human": "", "text": text}, state=lambda: None)
        browse._tabs[(str(self.base), "c1")] = tab
        self.addCleanup(browse._tabs.clear)
        site_rules.allow(self.base, "c1", "good.test")
        return tab

    def test_settings_do_not_take_the_questions_away(self):
        self.app.settings.update(permissions={"web": "allow"}, any_folder=True)
        access = self.access(**{"browser.on": True, "tool.browser": "on", "do.send": "yes", "answers.smart": True})
        self.tab(dict(button("Buy now"), key="k", fields=[["Name", "Ann"]], seen=True, off=False))
        site_rules.rule(self.base, "good.test", "login")
        card = agent_tools.gate(access, "browser", {"op": "click", "number": 1})
        self.assertIn("cost money", card["summary"])
        self.assertIn("Name: Ann", card["detail"])
        self.assertNotIn("guard", card)                    # paying: as long as the switch is off, always his own click
        self.assertEqual(card["about"], [("browser.pay", "good.test", "pay, buy or order something on good.test")])

    def test_he_sets_what_is_enough(self):
        """His word, 12-26 18:47: sending, an account, terms: his words in the chat can be enough, or nothing at all."""
        go = lambda access: agent_tools.gate(access, "browser", {"op": "click", "number": 1})      # noqa: E731
        self.tab(dict(button("Send"), key="k", fields=[], seen=True, off=False))
        access = self.access(**{"browser.on": True, "answers.smart": True})
        answer = {"quote": "send bob the message", "says": "order", "same": True, "reason": "You said so.", "decision": "go"}
        with mock.patch.object(guard, "_model", lambda s, q: answer):
            for text, want in (("send bob the message on good.test", True), ("what would you send bob?", False), ("send bob the message. no wait, not yet", False), ("read the page", False)):
                guard.heard("c1", [{"role": "user", "content": text}], access)
                card = go(access)
                self.assertIn("sends or posts", card["summary"])
                self.assertIs(card["guard"]()[0], want, text)
        self.assertIn("guard", go(self.access(**{"browser.on": True, "browser.post": "ask", "answers.smart": True})))      # off is off: with Smart permissions his words count for every switch
        self.assertIsNone(go(self.access(**{"browser.on": True, "browser.post": "yes"})))
        self.tab(dict(button("Buy now"), key="k", fields=[], seen=True, off=False))
        self.assertIn("cost money", go(self.access(**{"browser.on": True, "browser.post": "yes"}))["summary"])
        self.assertIsNone(go(self.access(**{"browser.on": True, "browser.pay": "yes"})))

    def test_a_check_for_humans_does_not_stop_the_page(self):
        access = self.access(**{"browser.on": True})
        tab = self.tab(dict(button("Next"), key="k", fields=[]))
        tab.run = lambda op, *a: {"human": "a check for humans", "text": "verify you are human"}
        self.assertIsNone(agent_tools.gate(access, "browser", {"op": "click", "number": 1}))

    def test_signing_in_when_it_is_off_needs_a_yes_once(self):
        access = self.access(**{"browser.on": True, "browser.login": "ask"})
        self.tab(dict(button("Log in", secrets=1, submits=True, method="post"), key="k", fields=[], login=True))
        go = lambda: agent_tools.gate(access, "browser", {"op": "click", "number": 1})      # noqa: E731
        self.assertIn("sign in on good.test", go()["summary"])
        self.assertTrue(browse._tabs[(str(self.base), "c1")].passed[4])
        site_rules.allow(self.base, "c1", "login good.test")
        self.assertIsNone(go())
        site_rules.rule(self.base, "good.test", "use")
        self.assertIn("sign in", go()["summary"])

    def test_signing_in_where_a_login_is_there(self):
        """Switched on: no question. One website can have another answer."""
        access = self.access(**{"browser.on": True, "browser.login": "yes"})
        self.tab(dict(button("Log in", secrets=1, submits=True, method="post"), key="k", fields=[], login=True))
        go = lambda: agent_tools.gate(access, "browser", {"op": "click", "number": 1})      # noqa: E731
        self.assertIsNone(go())
        site_own.change(self.base, "good.test", {"login": "ask"})
        self.assertIn("sign in on good.test", go()["summary"])

    def test_never_and_another_website(self):
        access = self.access(**{"browser.on": True})
        site_rules.allow(self.base, "c1", "bank.test")
        site_rules.rule(self.base, "bank.test", "never")
        self.assertEqual(agent_tools.gate(access, "browser", {"op": "open", "url": "https://bank.test"})["about"][0][:2], ("browser.sites", "bank.test"))      # off for this website: he is asked
        self.tab(button("Next"), url="https://bank.test/x")
        with self.assertRaisesRegex(NotRun, "not on the list"):            # he went there himself in that tab
            agent_tools.gate(access, "browser", {"op": "click", "number": 1})

    def test_mouse_and_keyboard_in_the_tab_of_the_job(self):
        """With the extension: only that tab, only what the tool browser may too."""
        access, desk = self.access(**{"browser.on": True, "browser.login": "ask"}), Fake()
        desk.rows[2]["title"] = "Shop - Brave"
        desk.program = lambda i: r"C:\\B\\brave.exe" if i == 3 else r"C:\Windows\\explorer.exe"
        desk.controls = lambda i: [{"type": "Document", "name": "", "rect": [100, 100, 1100, 800], "on": True}]
        desk.under = lambda x, y: 3
        tab, state = self.tab(button("Next")), {"at": button("Show more"), "focused": button("Search", kind="textbox"), "enter": None, "inner": [1000, 700], "wall": {"human": "", "text": "x" * 2000}, "bare": True, "places": [], "read": {}}
        tab.id, tab.show, tab.read, tab.run = 7, lambda: None, lambda: {}, lambda op, *a: state[op]
        front = {"tab": 7, "url": "https://good.test/", "title": "Shop", "hidden": False}
        h = hands.Hands(desk, "c1", sleep=lambda s: None, access=access)
        with mock.patch.object(bridge, "there", return_value=True), mock.patch.object(bridge, "call", side_effect=lambda do, *a, **k: front):
            click = {"op": "click", "window": "Shop", "x": 500, "y": 400}
            self.assertIn("Shop", h.do({"op": "windows"}))
            h.do(click)
            self.assertTrue(desk.log)
            desk.log.clear()
            for name, word in (("Buy now", "cost money"), ("I'm not a robot", "human")):
                state["at"] = button(name)
                with self.assertRaisesRegex(NotRun, word):
                    h.do(click)
            state["at"] = button("Log in", secrets=1, login=True)
            with self.assertRaisesRegex(NotRun, "Signing in needs"):
                h.do(click)
            with self.assertRaisesRegex(NotRun, "outside of the page"):    # the address bar
                h.do({**click, "y": 60})
            state["focused"] = button("Password", kind="password box")
            with self.assertRaisesRegex(NotRun, "password box"):
                h.do({"op": "type", "window": "Shop", "text": "x"})
            state["bare"] = False
            with self.assertRaisesRegex(NotRun, "password can be seen"):
                h.do({"op": "see", "window": "Shop"})
            front["tab"] = 8                                               # he went to another tab
            with self.assertRaisesRegex(NotRun, "another page in front"):
                h.do(click)
            self.assertEqual(desk.log, [])

    def test_the_page_in_front_of_him(self):
        access = self.access(**{"browser.on": True})
        with mock.patch.object(bridge, "call", return_value={"tab": 7, "url": "https://good.test/a", "hidden": False}):
            self.assertIn("work in your browser on good.test", agent_tools.gate(access, "browser", {"op": "here"})["summary"])
        for bad in (None, {"tab": 7, "url": "chrome://settings", "hidden": False}, {"tab": 7, "url": "https://good.test/", "hidden": True}):
            with mock.patch.object(bridge, "call", return_value=bad), self.assertRaisesRegex(ValueError, "no website in front"):
                agent_tools.gate(access, "browser", {"op": "here"})

    def test_a_page_of_the_job_needs_no_yes(self):
        access = self.access(**{"browser.on": True})
        file = access.roots[0] / "timer.html"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("<title>Timer</title>")
        self.addCleanup(file.unlink)
        self.assertIsNone(agent_tools.gate(access, "browser", {"op": "open", "url": str(file)}))
        url = browse._opens.pop((str(self.base), "c1"))[1]
        self.assertRegex(url, r"^http://job-\w+\.localhost:\d+/timer.html$")


class Page(Folder):
    def setUp(self):
        super().setUp()
        self.srv = make_server(self.app)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def call(self, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/browser", headers={"X-Token": self.app.token}, data=json.dumps(body).encode() if body is not None else None, method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(r, timeout=10) as got:
                text = got.read().decode()
        except urllib.error.HTTPError as exc:
            text = exc.read().decode()
        self.assertNotIn("hunter22", text)
        return json.loads(text)

    def test_his_page(self):
        got = self.call({"rule": {"name": "https://www.good.test/x", "what": "login"}})
        self.assertEqual([(r["name"], r["what"], r["own"]) for r in got["rules"]], [("good.test", "login", {})])
        self.assertFalse(got["there"])
        self.assertEqual(self.call({"rule": {"name": "good.test", "what": ""}})["rules"], [])
        self.assertEqual(set(browser_yes._back(self.base)), {"good.test", "login good.test"})
        my_details.remember(self.base, "first", "Ann", "good.test")
        got = self.call({"connect": True})
        self.assertEqual((got["known"][0]["value"], got["list"]), ("Ann", ""))
        self.assertEqual(self.call({"forget": {"what": "first", "value": "Ann"}})["known"], [])
        self.assertIn("error", self.call({}))

    def test_every_question_group_has_its_switch(self):
        group = next(g for g in options.page({})["groups"] if g["id"] == "browser")
        self.assertLessEqual({("browser.on", False), ("browser.sites", "yes"), ("browser.pay", "ask"), ("browser.post", "words")}, {(s["id"], s["value"]) for s in group["items"]})
        self.assertTrue(policy.ACT)


class Free(unittest.TestCase):
    """12-28 20:08: "the default to just let it go wherever it needs to go"."""

    def setUp(self):
        import tempfile
        from types import SimpleNamespace as NS
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "config").mkdir()
        self.set = {"browser.on": True, "browser.sites": "yes", "tool.browser": "on"}
        self.access = NS(base=self.base, chat_id="f", modes={"web": "on"}, opt=lambda k: self.set.get(k, "words" if k.startswith("browser.") else 30), project=None)

    def gate(self, url):
        from core import browse_gate
        return browse_gate._gate(self.access, {"op": "open", "url": url})

    def test_it_goes_where_it_needs_to_but_not_where_he_said_never(self):
        site_rules.rule(self.base, "evil.test", "never")
        self.assertIsNone(self.gate("https://shop.example.com/gpu"))
        self.assertIn("work in your browser on evil.test", self.gate("https://www.evil.test/")["summary"])
        self.assertIn("work in your browser on", self.gate("https://xn--ggle-55da.example.com/")["summary"])      # letters that only look like others: he is asked
        self.assertEqual(site_rules.fence(self.access), {"never": ["evil.test"], "but": []})
        self.set["browser.sites"] = "ask"
        card = self.gate("https://shop.example.com/gpu")
        self.assertEqual(card["about"][0][0], "browser.sites")
        self.assertEqual(site_rules.fence(self.access), [])

    def test_where_it_was_and_what_it_did(self):
        from core import site_visits
        from web import api_browser
        for did in ("opened shop.example.com/", "searched for 'rtx 5070'", "pressed 'Price: low to high'"):
            site_visits.note(self.base, "www.shop.example.com", did)
        site_rules.rule(self.base, "old.test", "use")
        rows = api_browser._sites(self.base)
        self.assertEqual([(r["name"], r["what"], r["times"]) for r in rows], [("example.com", "", 1), ("old.test", "use", 0)])
        self.assertEqual(rows[0]["did"][0][1], "pressed 'Price: low to high'")
        for n in range(site_visits.SITES + 5):
            site_visits.note(self.base, f"s{n}.test", "opened it")
        self.assertEqual(len(site_visits.load(self.base)), site_visits.SITES)
        site_visits.drop(self.base, "s304.test")
        self.assertNotIn("s304.test", site_visits.load(self.base))

    def test_a_private_window_when_he_says_so_or_set_it(self):
        from core import browse, site_own
        self.set["browser.private"] = "said"
        self.access.his_words = lambda: ["is there private parking?", "look at the private rooms of the hotel"]
        self.assertFalse(browse._private(self.access, "shop.example.com"))
        self.access.his_words = lambda: ["look up the price in a private window please"]
        self.assertTrue(browse._private(self.access, "shop.example.com"))
        site_own.change(self.base, "shop.example.com", {"private": "no"})
        self.assertFalse(browse._private(self.access, "shop.example.com"))

    def test_text_that_does_not_stay_is_typed(self):
        from core import browse, ways
        self.assertTrue(browse._in("1000", "$1,000"))
        self.assertFalse(browse._in("hello there", ""))
        ways.learn(self.base, "text shop.example.com", "letters", "x")
        from core import manner
        self.assertEqual(manner.of(self.base, host="www.shop.example.com", browser=True)["type"], "person")

    def test_a_button_without_words(self):
        """12-28 21:49: "cross-check the button ... looking at the HTML source"; unknown ones are pressed."""
        from core import click_rules
        d = lambda code, **more: {"kind": "button", "name": "", "code": code, "href": "", **more}
        self.assertEqual(click_rules.reasons(d("trash can")), ["this deletes something"])
        self.assertEqual(click_rules.reasons(d("swiper next")), [])
        self.assertEqual([click_rules.kind(r) for r in click_rules.reasons(d("qzx"))], ["unknown"])
        self.assertEqual([click_rules.kind(r) for r in click_rules.reasons(d("qzx", submits=True, dirty=True, method="post"))], ["post"])
        from core import options
        self.assertEqual(options.Options({})("browser.unknown"), "yes")

    def test_making_and_closing_an_account_are_two_things(self):
        from core import click_rules
        d = {"kind": "button", "around": "", "fields": []}
        for name, want in (("Create account", "account"), ("Sign up", "account"), ("Delete my account", "close"), ("Close account", "close")):
            self.assertIn(want, [click_rules.kind(r) for r in click_rules.reasons({**d, "name": name})], name)
        self.assertEqual(click_rules.reasons({**d, "name": "Cancel"}), [])
        self.assertEqual(click_rules.reasons({**d, "name": "Recertified", "kind": "checkbox"}), [])


class WholeWebsite(unittest.TestCase):
    """12-28 00:38: a yes to signin.ebay.com is a yes to ebay.com."""

    def test_the_website_of_a_name(self):
        for name, want in (("signin.ebay.com", "ebay.com"), ("www.ebay.com", "ebay.com"), ("ebay.com", "ebay.com"), ("a.b.ebay.co.uk", "ebay.co.uk"), ("ebay.co.uk", "ebay.co.uk"),
                           ("ann.github.io", "ann.github.io"), ("x.ann.github.io", "ann.github.io"), ("shop.myshopify.com", "shop.myshopify.com"), ("sites.google.com", "sites.google.com"), ("mail.google.com", "google.com")):
            self.assertEqual(site_rules.whole(name), want, name)
        self.assertFalse(site_rules.fits("sites.google.com", ["google.com"]))      # anybody can make a page there
        self.assertTrue(site_rules.fits("mail.google.com", ["google.com"]))

    def test_the_switch(self):
        from types import SimpleNamespace as NS
        self.assertEqual(site_rules.asked(NS(opt=lambda k: True), "signin.ebay.com"), "ebay.com")
        self.assertEqual(site_rules.asked(NS(opt=lambda k: False), "signin.ebay.com"), "signin.ebay.com")


if __name__ == "__main__":
    unittest.main()
