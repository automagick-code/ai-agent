"""The agent's own browser without a browser: the protocol against a stand-in, websites, buttons, the kept passwords, his own browser, his yes in the chat, and the page. The real thing: test_browser_real.py."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import (agent_tools, approvals, browse, browser_yes, by_hand, click_rules, devtools, guard, hands, his_browser, my_details, options, own_browser, own_page, pass_import, pass_store, permissions, places, policy, secret_box, site_rules)
from core.app import App
from core.policy import NotRun
from tests.helpers import FAKE_PREFIX
from tests.test_hands import Fake
from tests.test_hubview import FakeBrowser
from web.server import make_server

LOCK = mock.patch.object(secret_box, "_crypt", lambda d, lock: bytes(b ^ 90 for b in d))


def button(name, **more):
    return {"kind": "button", "name": name, "href": "", "around": "", "submits": False, "method": "", "secrets": 0, "card": False, "dirty": False, **more}


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "base"
        self.app = App(self.base, launcher=lambda: (FAKE_PREFIX, None))
        LOCK.start()
        self.addCleanup(LOCK.stop)
        self.addCleanup(pass_store._typed.clear)

    def access(self, **more):
        self.app.settings.update(agent=more)
        return permissions.Access(self.app, "c1")


class Protocol(unittest.TestCase):
    """The tab against a stand-in for the DevTools socket."""

    def setUp(self):
        self.fake = FakeBrowser()
        self.cdp = devtools.Browser(self.fake.url)
        self.addCleanup(self.cdp.close)
        self.fake.answers |= {"Page.createIsolatedWorld": {"executionContextId": 5}, "Runtime.callFunctionOn": {"result": {"value": "ok"}},
                              "Page.getFrameTree": {"frameTree": {"frame": {"id": "T", "loaderId": "L", "url": "https://good.test/x"}}}}
        browser = SimpleNamespace(start=lambda: self.cdp, tab=lambda: ("T", "S"), guard=None, pages={"T"}, closed_popups=0)
        self.tab = own_page.Tab(browser, lambda: ["good.test"])

    def paused(self, url, frame="T", kind="Document"):
        self.fake.event("Fetch.requestPaused", requestId=url, frameId=frame, resourceType=kind, request={"url": url})
        for _ in range(100):
            for how in ("continueRequest", "failRequest"):
                if any(p["requestId"] == url for p in self.fake.said("Fetch." + how)):
                    return how
            threading.Event().wait(.02)
        self.fail("no answer")

    def test_every_new_address_is_looked_at_first(self):
        self.assertEqual(self.paused("https://good.test/a"), "continueRequest")
        self.assertEqual(self.paused("https://mail.good.test/a"), "continueRequest")
        for bad in ("https://evil.test/", "https://good.test.evil.test/", "https://notgood.test/", "https://good.test@evil.test/", "file:///C:/x", "http://127.0.0.1:8765/", "data:text/html,x"):
            self.assertEqual(self.paused(bad), "failRequest", bad)
            self.assertEqual(self.tab.held, bad)
        self.assertEqual(self.paused("https://ads.test/", frame="F"), "continueRequest")      # a frame in the page: never read

    def test_a_password_goes_only_into_the_typing_and_no_error_repeats_it(self):
        self.tab.type_secret(3, "good.test", "s3cret-word")
        call = self.fake.said("Runtime.callFunctionOn")[-1]
        self.assertEqual([a["value"] for a in call["arguments"]], [3, "good.test", "s3cret-word"])
        self.assertEqual(call["executionContextId"], 5)                    # in the world the page can not reach
        self.fake.answers["Runtime.callFunctionOn"] = {"exceptionDetails": {"text": "boom s3cret-word"}}
        with self.assertRaises(ValueError) as caught:
            self.tab.type_secret(3, "good.test", "s3cret-word")
        self.assertNotIn("s3cret", str(caught.exception))

    def test_a_question_of_the_page_gets_a_no(self):
        for kind, yes_until, want in (("confirm", 0, False), ("confirm", 1e12, True), ("prompt", 1e12, False), ("alert", 0, True)):
            self.tab.yes_until, n = yes_until, len(self.fake.said("Page.handleJavaScriptDialog"))
            self.fake.event("Page.javascriptDialogOpening", type=kind, message="Sure?")
            for _ in range(100):
                if len(self.fake.said("Page.handleJavaScriptDialog")) > n:
                    break
                threading.Event().wait(.02)
            self.assertIs(self.fake.said("Page.handleJavaScriptDialog")[-1]["accept"], want, kind)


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

    def test_his_browser_is_known_by_its_program(self):
        for yes in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "msedge.exe", "FIREFOX.EXE", r"C:\x\brave.exe", "vivaldi.exe"):
            self.assertTrue(his_browser.is_browser(yes))
        for no in ("notepad.exe", "msedgewebview2.exe", r"C:\chrome\calc.exe", ""):
            self.assertFalse(his_browser.is_browser(no))
        for bad in ("start https://x.com", "Start-Process kitchen-timer.html", "python -m webbrowser x.html", '& "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" a', "explorer http://x.com", ".\\page.html", "ii pic.svg", 'os.startfile(r"C:\\x\\k.html")'):
            self.assertTrue(his_browser.opened_by(bad), bad)
        for fine in ("curl https://x.com", "type k.html", "start notepad k.html", "taskkill /im chrome.exe", "Get-Process chrome", "copy a.html b.html", "python -m http.server", "chrome --headless --dump-dom a.html", "git add k.html"):
            self.assertEqual(his_browser.opened_by(fine), "", fine)


class Store(Folder):
    def test_locked_on_disk_and_only_names_come_out(self):
        pass_store.add(self.base, "forum", "https://good.test/login", "ann", "Pa55-word!")
        self.assertNotIn("Pa55", (self.base / "config" / "browser_passwords.json").read_text())
        self.assertNotIn("Pa55", json.dumps(pass_store.listing(self.base)))
        self.assertNotIn("sealed", json.dumps(pass_store.listing(self.base)))
        row = pass_store.find(self.base, "FORUM")
        with self.assertRaisesRegex(ValueError, "not ticked"):
            pass_store.take(self.base, row)
        pass_store.tick(self.base, row["id"], True)
        self.assertEqual(pass_store.take(self.base, row), "Pa55-word!")
        with self.assertRaises(ValueError):
            pass_store.add(self.base, "Forum", "a.test", "", "another1")

    def test_a_broken_file_is_never_written_over(self):
        file = self.base / "config" / "browser_passwords.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("{half")
        for work in (lambda: pass_store.add(self.base, "a", "a.test", "", "secret12"), lambda: pass_store.tick(self.base, "x", True), lambda: pass_store.remove(self.base, "x")):
            with self.assertRaises(ValueError):
                work()
        self.assertEqual(file.read_text(), "{half")

    def test_blotted_out_in_every_way_of_writing(self):
        secret = 'a&"ü <b>/9'
        pass_store.add(self.base, "x", "good.test", "", secret)
        import base64
        import html
        import urllib.parse
        for way in (secret, secret.upper(), html.escape(secret), urllib.parse.quote(secret), urllib.parse.quote_plus(secret), json.dumps(secret), base64.b64encode(secret.encode()).decode()):
            self.assertIn(pass_store.BLOT, pass_store.hide(self.base, f"x {way} y", "good.test"), way)

    def test_new_ones_are_strong(self):
        made = {pass_store.fresh() for _ in range(50)}
        self.assertEqual((len(made), {len(x) for x in made}, len(pass_store.fresh(12))), (50, {20}, 12))

    def test_files_of_three_browsers(self):
        self.base.mkdir(parents=True, exist_ok=True)
        for n, text in enumerate(('name,url,username,password,note\ngood,https://good.test/login,ann,"a,b""c",\napp,android://x@y/,ann,secret12,\n', "\ufeffname,url,username,password\r\nmail,https://mail.test/,bob,secret34\r\n",
                                  '"url","username","password","httpRealm","formActionOrigin","guid","timeCreated","timeLastUsed","timePasswordChanged"\n"https://fox.test","eve","secret56",,"https://fox.test","{1}","1","2","3"\n')):
            file = self.base / f"p{n}.csv"
            file.write_text(text, encoding="utf-8")
            said = pass_import.take(self.base, str(file))
            self.assertIn("1 taken in", said)
            self.assertIn("plain text", said)
            self.assertNotIn("secret", said)
        rows = {r["host"]: r for r in pass_store.listing(self.base)}
        self.assertEqual(set(rows), {"good.test", "mail.test", "fox.test"})
        self.assertFalse(any(r["tick"] for r in rows.values()))
        pass_store.tick(self.base, rows["good.test"]["id"], True)
        self.assertEqual(pass_store.take(self.base, rows["good.test"]), 'a,b"c')
        self.assertIn("1 were here already", pass_import.take(self.base, str(file)))
        self.assertIn("deleted", pass_import.delete(self.base))
        self.assertFalse(file.exists())
        with self.assertRaises(ValueError):
            pass_import.delete(self.base)
        (self.base / "other.csv").write_text("a,b\n1,2\n")
        with self.assertRaises(ValueError):
            pass_import.take(self.base, str(self.base / "other.csv"))

    def test_details_take_no_card_and_no_identity_number(self):
        my_details.save(self.base, {"first": "Ann", "last": "Lee", "phone": "+43 660 1234567", "zip": "1010", "street": "Main St 5"})
        self.assertEqual(my_details.ready(self.base)["name"], "Ann Lee")
        for key, bad in (("phone", "4111 1111 1111 1111"), ("street", "4111111111111111"), ("zip", "078-05-1120"), ("phone", "078-05-1120"), ("city", "DE89 3704 0044 0532 0130 00")):
            with self.assertRaises(ValueError, msg=bad):
                my_details.save(self.base, {key: bad})


class Permission(Folder):
    def test_off_by_default(self):
        access = self.access()
        names = lambda a: [s["function"]["name"] for s in agent_tools.specs(a.modes, a.opt)]      # noqa: E731
        self.assertNotIn("browser", names(access))
        with self.assertRaisesRegex(NotRun, "switched off.*Tools > Browser"):
            agent_tools.gate(access, "browser", {"op": "open", "url": "https://good.test"})
        with self.assertRaisesRegex(NotRun, "switched off"):
            browse.run(access, {"op": "read"})
        self.assertIn("browser", names(self.access(**{"browser.on": True})))
        self.assertIsNone(agent_tools.gate(access, "web_fetch", {"url": "https://anything.test"}))      # reading is not touched

    def test_a_command_never_opens_his_browser(self):
        for on, word in ((False, "switched off now"), (True, "tool browser")):
            access = self.access(**{"browser.on": on, "do.commands": "yes"})
            with self.assertRaisesRegex(NotRun, "user's own browser(?s:.*)" + word):
                agent_tools.gate(access, "run_command", {"command": "Start-Process timer.html"})
        script = access.roots[0] / "show.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("import webbrowser\nwebbrowser.open('https://x.test')\n")
        self.addCleanup(script.unlink)
        with self.assertRaisesRegex(NotRun, "webbrowser.open"):
            agent_tools.gate(access, "run_command", {"command": f'python "{script}"'})

    def test_no_way_around_the_app(self):
        access = self.access()
        for bad in ("type config\\browser_passwords.json", 'python -c "from core.secret_box import open_"', "curl http://127.0.0.1:8765/api/browser", "Get-Content config/agent-browser/DevToolsActivePort"):
            with self.assertRaises(NotRun, msg=bad):
                agent_tools.gate(access, "run_command", {"command": bad})
        self.assertTrue(places.secret("C:/x/config/browser_passwords.json") and places.secret("C:/x/config/agent-browser/Default/Cookies2"))
        self.assertFalse(own_browser.leftover("python -m unittest tests.test_secret_box") or own_browser.leftover("git add core/secret_box.py"))

    def test_mouse_and_keyboard_refuse_his_browser(self):
        for on in (False, True):
            desk = Fake()
            desk.rows[2]["title"] = "Notes for me"
            desk.program = lambda i: r"C:\B\brave.exe" if i == 3 else r"C:\Windows\explorer.exe"
            h = hands.Hands(desk, "c", sleep=lambda s: None, access=self.access(**{"browser.on": on}))
            for args in ({"op": "look"}, {"op": "click", "x": 5, "y": 5}, {"op": "type", "text": "x"}, {"op": "key", "keys": "enter"}, {"op": "see"}, {"op": "focus"}, {"op": "scroll"}):
                with self.assertRaisesRegex(ValueError, "his alone"):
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
        access = self.access(**{"browser.on": True, **words})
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

    def test_settings_do_not_take_the_questions_away(self):
        self.app.settings.update(permissions={"web": "allow"}, any_folder=True)
        access = self.access(**{"browser.on": True, "tool.browser": "on", "do.send": "yes", "answers.smart": True})
        d = dict(button("Buy now"), key="k", fields=[["Name", "Ann"]], seen=True, off=False)
        tab = SimpleNamespace(passed=None, wants={}, url=lambda: "https://good.test/", allowed=lambda: ["good.test"], describe=lambda n: d, human_ok="", document=lambda: "L", js=lambda b: {"human": "", "text": "x" * 2000})
        with mock.patch.object(browse, "_tab", lambda a, new=False: tab):
            card = agent_tools.gate(access, "browser", {"op": "click", "number": 1})
            self.assertIn("cost money", card["summary"])
            self.assertIn("Name: Ann", card["detail"])
            self.assertFalse({"guard", "hold"} & set(card))                # neither the bot nor "My list" answers this one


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

    def test_the_page_never_gets_a_password(self):
        got = self.call({"add": {"name": "forum", "site": "good.test", "user": "ann", "password": "hunter22", "tick": True}})
        self.assertEqual([(r["name"], r["host"], r["tick"]) for r in got["rows"]], [("forum", "good.test", True)])
        id_ = got["rows"][0]["id"]
        self.assertIn("error", self.call({"add": {"name": "forum", "site": "good.test", "password": "hunter22"}}))
        self.assertFalse(self.call({"tick": {"id": id_, "on": False}})["rows"][0]["tick"])
        self.assertIn(id_, browser_yes._back(self.base))
        site_rules.allow(self.base, "c9", "good.test")
        self.assertEqual(self.call()["sites"][0]["sites"], ["good.test"])
        self.assertEqual(self.call({"site": {"chat": "c9", "name": "good.test"}})["sites"], [])
        file = self.base / "export.csv"
        file.write_text("name,url,username,password\nx,https://x.test,a,hunter22\n")
        from web import api_hub
        with mock.patch.object(api_hub, "hub_pick_file", lambda app, req: {"path": str(file)}):
            got = self.call({"import": True})
        self.assertEqual((got["csv"], len(got["rows"])), ("export.csv", 2))
        self.assertEqual(self.call({"delete_csv": True})["csv"], "")
        self.assertFalse(file.exists())
        self.assertEqual(self.call({"details": {"first": "Ann"}})["details"][0]["value"], "Ann")
        self.assertEqual(len(self.call({"remove": id_})["rows"]), 1)
        self.assertIn("error", self.call({}))

    def test_a_login_he_used_himself(self):
        by_hand._offers.clear()
        self.addCleanup(by_hand._offers.clear)
        by_hand.offer(self.base, "good.test", "ann", "hunter22")
        by_hand.offer(self.base, "good.test", "ann", "hunter22-b")         # the first try was wrong: the newest counts
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/browser/bar", headers={"X-Token": self.app.token}), timeout=10) as got:
            text = got.read().decode()
        self.assertNotIn("hunter22", text)
        one, = json.loads(text)["offers"]
        self.assertIn("hidden", pass_store.hide(self.base, "x hunter22-b"))
        self.assertIn("Kept as good.test", self.call({"keep": {"id": one["id"], "yes": True, "user": "ann2"}})["said"])
        row = pass_store.find(self.base, "good.test")
        self.assertEqual((row["user"], row["tick"], pass_store.take(self.base, row)), ("ann2", True, "hunter22-b"))
        by_hand.offer(self.base, "good.test", "ann2", "hunter22-b")
        self.assertEqual(by_hand.view(self.base)["offers"], [])            # kept already
        by_hand.offer(self.base, "b.test", "", "hunter22-c")
        self.call({"keep": {"id": by_hand.view(self.base)["offers"][0]["id"], "yes": False}})
        self.assertEqual((by_hand.view(self.base)["offers"], len(pass_store.listing(self.base))), ([], 1))
        by_hand.offer(self.base, "c.test", "", "hunter22-d")
        with mock.patch.object(by_hand, "LAST", -1):
            self.assertEqual(by_hand.view(self.base)["offers"], [])
        self.assertIn("error", self.call({"hand": "good.test"}))           # the browser is switched off

    def test_every_question_group_has_its_switch(self):
        group = next(g for g in options.page({})["groups"] if g["id"] == "browser")
        self.assertEqual([(s["id"], s["value"]) for s in group["items"]], [("browser.on", False)])
        self.assertTrue(policy.ACT)


if __name__ == "__main__":
    unittest.main()
