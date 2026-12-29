"""The phone page (core/reach/way_page.py): pairing, signed calls, and all that must be turned away. Tailscale is pretended; the door is a real one."""
import hashlib
import http.client
import json
import secrets
import socket
import unittest
from unittest import mock

from core.reach import kept, page_net, page_server, page_sign, way_page
from tests.fake_phone import Phone

NAME = "my-pc.tail1.ts.net"


def free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Page(Phone):
    def setUp(self):
        super().setUp()
        self.port = free()
        self.enterContext(mock.patch.object(page_net, "serve", lambda port: NAME))
        self.off = self.enterContext(mock.patch.object(page_net, "unserve"))
        self.enterContext(mock.patch.object(page_net, "program", lambda: ""))
        self.id = self.post(add="page")["added"]
        self.post(way=self.id, set={"port": str(self.port)})

    def begin(self):
        self.post(way=self.id, on=True)
        self.until(lambda: self.view(self.id)["url"])

    def raw(self, method, path, body=b"", **heads):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        head = {"Host": f"{NAME}:{self.port}", "Origin": f"https://{NAME}:{self.port}", **{k.replace("_", "-"): v for k, v in heads.items()}}
        c.request(method, path, body if method == "POST" else None, {k: v for k, v in head.items() if v})
        r = c.getresponse()
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data

    def pair(self, code=""):
        code = code or next(w for w in self.post(way=self.id, pair=True)["ways"] if w["id"] == self.id)["code"]
        nonce = secrets.token_hex(16)
        status, got = self.raw("POST", "/pair", json.dumps({"nonce": nonce, "proof": page_sign.mac(code, "pair", nonce)}).encode(), User_Agent="Mozilla Android")
        if status != 200:
            return status, got
        key = page_sign.mac(code, "key", nonce, got["nonce"])
        self.assertEqual(got["proof"], page_sign.mac(key, "hello", nonce))
        return got["id"], key

    def signed(self, who, method, path, body=None, count="", word=""):
        raw = body if isinstance(body, bytes) else json.dumps(body or {}).encode() if method == "POST" else b""
        word, count = word or self.raw("GET", "/hello")[1]["word"], count or secrets.token_hex(12)
        return {"X_Phone": who[0], "X_Count": count, "X_Word": word, "X_Sign": page_sign.mac(who[1], method, path, word, count, hashlib.sha256(raw).hexdigest())}, raw

    def call(self, who, method, path, body=None):
        heads, raw = self.signed(who, method, path, body)
        return self.raw(method, path, raw, **heads)

    def test_talk_and_what_is_new(self):
        self.begin()
        me = self.pair()
        v = self.view(self.id)
        self.assertEqual([p["name"] for p in v["phones"]], ["Android phone"])
        self.assertEqual(v["code"], "")
        self.model.script[:] = ["It is 5 degrees."] * 2
        status, first = self.call(me, "GET", "/chat")
        self.assertEqual(status, 200)
        for _ in range(2):                            # the answer got lost, he presses once more: done once
            self.assertEqual(self.call(me, "POST", "/say", {"text": "How cold is it?", "mark": "a1"})[0], 200)
        rows = []
        self.until(lambda: rows.extend(self.call(me, "GET", f"/news?after={first['last']}&stamp=x&chat=")[1]["rows"]) or any("5 degrees" in r["text"] for r in rows))
        whole = self.call(me, "GET", "/chat")[1]
        self.assertEqual([r["text"] for r in whole["rows"] if r["who"] == "me"], ["How cold is it?"])
        self.assertEqual(self.call(me, "GET", "/chats")[1]["now"], whole["chat"])
        for path in ("/jobs", "/today"):
            self.assertEqual(self.call(me, "GET", path)[0], 200)
        got = self.call(me, "POST", "/new")[1]
        self.assertEqual((got["rows"], got["chat"] == whole["chat"]), ([], False), (whole["chat"], got["chat"]))

    def test_what_is_turned_away(self):
        self.begin()
        me = self.pair()
        heads, raw = self.signed(me, "POST", "/stop")
        self.assertEqual(self.raw("POST", "/stop", raw, **heads)[0], 200)
        self.assertEqual(self.raw("POST", "/stop", raw, **heads)[0], 403)      # recorded and sent once more
        heads, raw = self.signed(me, "POST", "/say", {"text": "hello"})
        self.assertEqual(self.raw("POST", "/say", b'{"text": "delete all"}', **heads)[0], 401)
        heads, raw = self.signed(me, "GET", "/chat")
        self.assertEqual(self.raw("GET", "/chats", **heads)[0], 401)           # signed for something else
        self.assertEqual(self.raw("GET", "/chat")[0], 401)
        self.assertEqual(self.raw("GET", "/chat", Tailscale_Funnel_Request="?1", **heads)[0], 403)
        self.assertEqual(self.raw("GET", "/", Host="evil.example.com")[0], 403)
        self.assertEqual(self.raw("POST", "/stop", b"{}", Origin="https://evil.example.com")[0], 403)
        self.assertEqual(self.raw("POST", "/stop", b"{}", Origin="")[0], 403)
        for path in ("/api/settings", "/api/chat", "/../config/settings.json", "/js/app.js", "/phone/index.html"):
            self.assertIn(self.raw("GET", path)[0], (404, 403), path)
        heads, raw = self.signed(me, "GET", "/chat", word="0" * 24)
        status, got = self.raw("GET", "/chat", **heads)
        self.assertEqual((status, len(got["word"])), (409, 24))
        self.assertTrue(kept.state(self.base).load()["strangers"])

    def test_wrong_codes_lock_the_door(self):
        self.begin()
        self.post(way=self.id, pair=True)
        self.assertEqual(self.pair("WRONGWRONGWRONG1")[0], 403)
        for _ in range(page_sign.WRONG):
            self.pair("WRONGWRONGWRONG1")
        self.assertEqual(self.raw("GET", "/hello")[0], 429)
        self.assertEqual(self.raw("GET", "/hello", X_Forwarded_For="100.64.0.9")[0], 200)      # another device is still heard
        self.assertFalse(self.view(self.id)["phones"])

    def test_a_code_counts_once_and_a_removed_phone_is_out(self):
        self.begin()
        code = next(w for w in self.post(way=self.id, pair=True)["ways"] if w["id"] == self.id)
        self.assertTrue(code["qr"].startswith("<svg"))
        me = self.pair(code["code"])
        self.assertEqual(self.pair(code["code"])[0], 403)
        two = self.pair()
        self.post(way=self.id, drop=me[0])
        self.assertEqual(self.call(me, "GET", "/chat")[0], 401)
        self.assertEqual(self.call(two, "GET", "/chat")[0], 200)
        self.assertEqual(self.call(two, "POST", "/leave")[0], 200)
        self.assertEqual(self.call(two, "GET", "/chat")[0], 401)
        for text in (kept.State(self.base, self.id).load() if hasattr(kept.State, "load") else {},):
            self.assertNotIn(two[1], json.dumps(text))

    def test_only_this_pc_and_only_while_it_is_on(self):
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.port), 1)
        self.begin()
        self.assertEqual(self.desk.lines[self.id].way.server.server_address[0], "127.0.0.1")
        self.assertIn("default-src 'none'", page_server.HEADS["Content-Security-Policy"])
        for path, (name, _kind) in page_server.FILES.items():
            self.assertEqual(self.raw("GET", path)[0], 200, name)
        self.post(way=self.id, on=False)
        self.until(lambda: self.off.called)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.port), 1)

    def test_what_tailscale_says(self):
        with mock.patch.object(page_net, "program", lambda: "x"):
            for state, word in (({"BackendState": "Stopped"}, "not connected"), ({"BackendState": "Running", "Self": {"DNSName": ""}}, "MagicDNS")):
                with mock.patch.object(page_net, "_json", lambda *a, s=state: s), self.assertRaisesRegex(OSError, word):
                    page_net._name()
        with self.assertRaisesRegex(OSError, "not on this PC"):
            page_net._name()
        self.assertEqual(way_page.Way.CODE[0], 16)


class Setup(unittest.TestCase):
    """12-28 23:04: "node not found", and links that only opened in Edge."""

    def steps(self, **more):
        me = {"BackendState": "Running", "Self": {"UserID": 7, "DNSName": NAME + "."}, "User": {"7": {"LoginName": "him@example.com"}}, "CurrentTailnet": {"MagicDNSEnabled": True}, "Peer": {"k": {"OS": "android", "HostName": "pixel"}}, "CertDomains": [NAME], **more}
        with mock.patch.object(page_net, "program", lambda: "tailscale"), mock.patch.object(page_net, "_json", lambda *a: me):
            return page_net.steps()

    def test_it_says_what_is_missing_and_for_which_account(self):
        self.assertTrue(all(s["ok"] for s in self.steps()))
        missing = [s for s in self.steps(CertDomains=None) if not s["ok"]]
        self.assertEqual([s["text"] for s in missing], ["HTTPS is on"])
        self.assertIn("him@example.com", missing[0]["more"])
        self.assertEqual([s["text"] for s in self.steps(Peer={}) if not s["ok"]], ["Your phone is connected"])
        self.assertEqual(len(self.steps(BackendState="NeedsLogin")), 2)

    def test_a_link_opens_in_his_browser_and_nothing_else_does(self):
        from web import api_open
        with mock.patch("webbrowser.open", return_value=True) as opened:
            api_open.post(None, {"body": {"url": "https://login.tailscale.com/admin/dns"}})
            for bad in ("file:///C:/Windows/notepad.exe", "calc.exe", "javascript:1", "https://", "https://a.b/\nx"):
                with self.assertRaises(ValueError):
                    api_open.post(None, {"body": {"url": bad}})
        opened.assert_called_once_with("https://login.tailscale.com/admin/dns")

