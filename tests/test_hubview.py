"""The live page of the Model hub: core/devtools, webguard, hubbrowser, hubview, pageread. First against a stand-in for the browser's DevTools
socket (messages as Chromium 159 sent them here), then, where a Chromium is installed (LOCAL_AGENT_BROWSER, or google-chrome on Linux), for real."""
import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import devtools, hubbrowser, hubview, pageread, webguard
from tests import page_site

EXE = os.environ.get("LOCAL_AGENT_BROWSER") or (shutil.which("google-chrome") if os.name != "nt" else "") or ""
REPO, HOME = page_site.REPO, "https://huggingface.co/" + page_site.REPO


class FakeBrowser:
    """A DevTools endpoint: answers every call, remembers it, and can send events."""

    def __init__(self):
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.url = f"ws://127.0.0.1:{self.listener.getsockname()[1]}/devtools/browser/x"
        self.calls, self.shot, self.silent = [], b"one", set()
        self.answers = {"Page.getNavigationHistory": {"currentIndex": 0, "entries": [{"id": 1, "url": HOME, "title": "T"}]}, "Runtime.evaluate": {"result": {"value": "text"}}}
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        self.sock, _ = self.listener.accept()
        f = self.sock.makefile("rb")
        key = ""
        while (line := f.readline().strip()):
            if line.lower().startswith(b"sec-websocket-key:"):
                key = line.split(b":", 1)[1].strip().decode()
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        self.sock.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n".encode())
        while (head := f.read(2)):
            n = head[1] & 127
            n = struct.unpack(">H", f.read(2))[0] if n == 126 else struct.unpack(">Q", f.read(8))[0] if n == 127 else n
            mask, data = f.read(4), f.read(n)
            if head[0] & 15 != 1:
                continue
            m = json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
            self.calls.append((m["method"], m["params"]))
            if m["method"] == "Page.captureScreenshot":
                self.answers[m["method"]] = {"data": base64.b64encode(self.shot).decode()}
            if m["method"] not in self.silent:
                self.say({"id": m["id"], "result": self.answers.get(m["method"], {})})

    def say(self, message):
        data = json.dumps(message).encode()
        n = len(data)
        half = n // 2                                # in two pieces, as big messages may come
        for first, part in ((0x01, data[:half]), (0x80, data[half:])):
            k = len(part)
            self.sock.sendall(bytes([first]) + (bytes([k]) if k < 126 else b"\x7e" + struct.pack(">H", k) if k < 65536 else b"\x7f" + struct.pack(">Q", k)) + part)

    def event(self, method, **params):
        self.say({"method": method, "params": params, "sessionId": "S"})

    def said(self, method):
        return [p for m, p in self.calls if m == method]


def until(check, seconds=8):
    end = time.time() + seconds
    while time.time() < end and not check():
        time.sleep(0.02)
    return check()


class View(unittest.TestCase):
    def setUp(self):
        self.fake = FakeBrowser()
        self.cdp = devtools.Browser(self.fake.url)
        self.browser = SimpleNamespace(cdp=self.cdp, touched=0.0, readers=0, guard=SimpleNamespace(blocked={"10.0.0.1": webguard.BLOCKED}), running=lambda: self.cdp.alive,
                                       open=lambda: ("F", "S"), close=lambda t: None)
        self.view = hubview.View(self.browser)
        self.view.open(HOME, "me", 800, 600, 1.5)
        self.fake.event("Page.frameNavigated", frame={"id": "F", "url": HOME})
        until(lambda: self.view.frame["n"])

    def tearDown(self):
        self.cdp.close()

    def test_sharp_at_the_size_of_the_screen(self):
        self.assertEqual(self.fake.said("Emulation.setDeviceMetricsOverride")[-1], {"width": 800, "height": 600, "deviceScaleFactor": 1.5, "mobile": False})
        got = self.view.poll("me", 0, 0)
        self.assertEqual((base64.b64decode(got["frame"]["data"]), got["state"]["url"]), (b"one", HOME))

    def test_a_page_at_rest_costs_nothing(self):
        until(lambda: not self.view._shot.is_set())
        time.sleep(0.2)
        self.fake.event("Page.screencastFrame", data="AAA", sessionId=1)
        time.sleep(0.3)
        n = len(self.fake.said("Page.captureScreenshot"))
        for _ in range(5):                           # the browser repeating itself is no news
            self.fake.event("Page.screencastFrame", data="AAA", sessionId=1)
        time.sleep(0.3)
        self.assertEqual(len(self.fake.said("Page.captureScreenshot")), n)
        before = self.view.frame["n"]
        self.fake.shot = b"two"
        self.fake.event("Page.screencastFrame", data="BBB", sessionId=1)
        self.assertTrue(until(lambda: self.view.frame["n"] > before))

    def test_only_the_last_panel_is_served(self):
        self.assertIn("another window", self.view.poll("old", 0, 0)["gone"])
        with self.assertRaises(ValueError):
            self.view.input("old", [{"t": "text", "text": "x"}])

    def test_input_goes_in(self):
        self.view.input("me", [{"t": "down", "x": 5, "y": 6, "b": "left", "held": True, "n": 2}, {"t": "wheel", "x": 1, "y": 1, "dx": 0, "dy": 90},
                               {"t": "key", "down": True, "key": "a", "code": "KeyA", "vk": 65, "text": "a"}, {"t": "key", "down": True, "key": "Tab", "code": "Tab", "vk": 9}])
        until(lambda: len(self.fake.said("Input.dispatchKeyEvent")) == 2)
        mouse, keys = self.fake.said("Input.dispatchMouseEvent"), self.fake.said("Input.dispatchKeyEvent")
        self.assertEqual((mouse[0]["type"], mouse[0]["clickCount"], mouse[1]["deltaY"]), ("mousePressed", 2, 90))
        self.assertEqual([(k["type"], k.get("text")) for k in keys], [("keyDown", "a"), ("rawKeyDown", None)])

    def test_windows_and_downloads(self):
        self.fake.event("Page.windowOpen", url="https://ads.example/", userGesture=False)
        self.assertTrue(until(lambda: "pop-up" in self.view.state["message"]))
        self.fake.event("Page.windowOpen", url="https://docs.unsloth.ai/x", userGesture=True)
        self.assertTrue(until(lambda: self.fake.said("Page.navigate")[-1] == {"url": "https://docs.unsloth.ai/x"}))
        self.fake.event("Browser.downloadWillBegin", suggestedFilename="model.gguf")
        self.assertTrue(until(lambda: "Downloads are blocked" in self.view.state["message"]))
        self.fake.event("Page.frameNavigated", frame={"id": "F", "url": "chrome-error://chromewebdata/", "unreachableUrl": "http://10.0.0.1/"})
        self.assertTrue(until(lambda: self.view.state["message"] == webguard.BLOCKED))

    def test_out_of_sight_it_stops(self):
        self.view.poll("me", 0, 0)
        self.view.hide("me")
        self.assertFalse(self.view.casting)
        self.assertTrue(until(lambda: self.fake.said("Page.setWebLifecycleState")[-1] == {"state": "frozen"}))

    def test_addresses(self):
        for bad in ("file:///C:/Windows/win.ini", "chrome://settings", "javascript:alert(1)", "localhost", "view-source:https://a.com", "data:text/html,x"):
            with self.assertRaises(ValueError, msg=bad):
                self.view.go(bad)
        self.assertEqual(webguard.clean_url(" huggingface.co/a/b "), "https://huggingface.co/a/b")
        self.assertEqual(webguard.clean_url("example.com:8080/x"), "https://example.com:8080/x")

    def test_a_browser_that_dies_is_noticed(self):
        self.fake.sock.shutdown(socket.SHUT_RDWR)
        self.assertTrue(until(lambda: not self.cdp.alive))
        self.assertIn("closed", self.view.poll("me", 99, 99)["gone"])
        with self.assertRaises(devtools.Gone):
            self.cdp.call("Page.enable")


class Guard(unittest.TestCase):
    def setUp(self):
        self.port, _ = page_site.site()
        self.guard = webguard.Guard()
        self.addCleanup(self.guard.close)

    def ask(self, text):
        with socket.create_connection(("127.0.0.1", self.guard.port), timeout=10) as s:
            s.sendall(text.encode())
            out = b""
            while (more := s.recv(65536)):
                out += more
        return out.decode("utf-8", "replace")

    def test_this_computer_and_the_network_are_out_of_reach(self):
        for host in ("127.0.0.1", "localhost", "10.1.2.3", "192.168.1.1", "169.254.169.254", "[::1]", "[::ffff:127.0.0.1]", "0.0.0.0"):
            self.assertIn("502", self.ask(f"GET http://{host}:{self.port}/{REPO} HTTP/1.1\r\nHost: x\r\n\r\n").split("\r\n")[0], host)
            self.assertIn("502", self.ask(f"CONNECT {host}:{self.port} HTTP/1.1\r\nHost: x\r\n\r\n").split("\r\n")[0], host)

    def test_plain_http_is_passed_on_one_request_at_a_time(self):
        self.guard.connect = lambda host, port: socket.create_connection(("127.0.0.1", self.port))
        got = self.ask(f"GET http://huggingface.co/{REPO} HTTP/1.1\r\nHost: huggingface.co\r\nProxy-Connection: keep-alive\r\n\r\n")
        self.assertIn("200", got.split("\r\n")[0])
        self.assertIn("Speculative decoding", got)


@unittest.skipUnless(EXE, "no Chromium to try it with")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.browser = page_site.browser(Path(cls.tmp.name), EXE)
        cls.view = hubview.View(cls.browser)

    @classmethod
    def tearDownClass(cls):
        process = cls.browser.process
        cls.browser.stop()
        assert process is None or process.poll() is not None, "a browser was left behind"
        cls.tmp.cleanup()

    def open(self, url, wait):
        self.view.open(url, "me", 1000, 700, 1.5)
        self.assertTrue(until(lambda: self.view.value(wait), 15), url)

    def click(self, selector):
        for _ in range(2):                           # pictures that load while scrolling push the page down
            self.view.value(f"document.querySelector('{selector}').scrollIntoView({{block: 'center'}})")
            time.sleep(0.5)
        x, y = self.view.value(f"(() => {{ const e = document.querySelector('{selector}'), r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
        self.view.input("me", [{"t": "move", "x": x, "y": y}, {"t": "down", "x": x, "y": y, "b": "left", "held": True, "n": 1}, {"t": "up", "x": x, "y": y, "b": "left", "n": 1}])

    def test_look_type_copy_and_follow(self):
        self.open(HOME, "!!document.querySelector('#cp')")
        n = self.view.frame["n"]
        got = until(lambda: self.view.poll("me", 0, 0).get("frame"))
        self.assertTrue(base64.b64decode(got["data"]).startswith(b"\xff\xd8"))
        self.click("#cp")
        self.assertTrue(until(lambda: self.view.state["copied"] == "llama-server --spec-type draft-mtp"))
        self.click("header input")
        self.view.input("me", [{"t": "text", "text": "qwen "}, {"t": "key", "down": True, "key": "x", "code": "KeyX", "vk": 88, "text": "x"}])
        self.assertTrue(until(lambda: self.view.value("document.querySelector('header input').value") == "qwen x"))
        self.view.input("me", [{"t": "key", "down": True, "key": "a", "code": "KeyA", "vk": 65, "m": 2, "all": True}])
        self.assertTrue(until(lambda: self.view.selection() == "qwen x"))
        self.assertTrue(until(lambda: self.view.frame["n"] > n))
        self.click("a[target=_blank]")                                          # wants a new window: opens right here
        self.assertTrue(until(lambda: self.view.state["url"] == GUIDE and self.view.state["back"]))
        pages = [t for t in self.browser.cdp.call("Target.getTargets")["targetInfos"] if t["type"] == "page"]
        self.assertLessEqual(len(pages), 2)                                     # the first empty tab and ours: no pop-up stayed
        self.view.act("back")
        self.assertTrue(until(lambda: self.view.state["url"] == HOME and self.view.state["forward"]))

    def test_blocked_things(self):
        self.open(HOME, "!!document.querySelector('a[download]')")
        self.click("a[download]")
        self.assertTrue(until(lambda: "Downloads are blocked" in self.view.state["message"]))
        self.view.go("http://127.0.0.1:8765/")
        self.assertTrue(until(lambda: "blocked" in str(self.view.value("document.body.innerText"))))
        self.open("https://huggingface.co/login", "!!document.querySelector('[name=pw]')")
        self.click("[name=pw]")
        self.view.input("me", [{"t": "text", "text": "secret"}, {"t": "key", "down": True, "key": "a", "code": "KeyA", "vk": 65, "m": 2, "all": True}])
        self.assertTrue(until(lambda: self.view.value("document.querySelector('[name=pw]').value") == "secret"))
        self.assertEqual(self.view.selection(), "")                             # a password never comes back out

    def test_reading_a_page(self):
        got = pageread.read(self.browser, HOME, REPO)
        self.assertIn("| Thinking, coding | 0.6 | 0.95 | 20 | 0.0 |", got["text"])
        self.assertIn("--draft-max 3", got["text"])
        self.assertIn("`--ctx-size 131072`", got["text"])                       # stood in a folded part
        self.assertEqual((got["base"], got["guides"]), ("Qwen/Qwen3.5-35B-A3B", [GUIDE]))
        self.assertEqual([p["alt"] for p in got["pictures"]], ["MTP settings by GPU"])
        wide = struct.unpack(">I", Path(got["pictures"][0]["file"]).read_bytes()[16:20])[0]
        self.assertGreaterEqual(wide, 1490)                                     # as large as the picture really is, not as it is shown
        guide = pageread.read(self.browser, GUIDE, REPO)["text"]
        self.assertIn("24 GB cards:", guide)
        self.assertIn("--spec-draft-n-max 4", guide)                            # behind a tab that is not open

    def test_one_browser_only(self):
        first = self.browser.start()
        self.assertIs(self.browser.start(), first)

    def test_it_ends_when_nobody_looks(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            other, idle = page_site.browser(Path(tmp), EXE), hubbrowser.IDLE
            try:
                hubbrowser.IDLE = 1
                other.start()
                process = other.process
                self.assertTrue(until(lambda: process.poll() is not None, 12))
            finally:
                hubbrowser.IDLE = idle
                other.stop()


GUIDE = "https://docs.unsloth.ai/models/qwen3.5-how-to-run"

if __name__ == "__main__":
    unittest.main()
