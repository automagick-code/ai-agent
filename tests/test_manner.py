"""core/manner.py: Instant, Mouse and keyboard, Natural, for one program, his browser or one website; what is not set follows the wider one."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import bridge, hands, his_tab, manner, options, typist
from tests.test_hands import Fake
from web import api_browser


NATURAL = {"way": "natural"}


class Each(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / "config").mkdir()
        self.access = NS(base=self.base, chat_id="m", opt=options.Options({}), project=None)
        self.addCleanup(hands._way.clear)

    def test_website_before_browser_before_everywhere(self):
        manner.change(self.base, "browser", {"way": "hands", "speed": 5})
        manner.change(self.base, manner.place("site", "https://shop.example.com/x"), NATURAL)
        shop, other = manner.here(self.access, host="www.shop.example.com", browser=True), manner.here(self.access, host="example.org", browser=True)
        self.assertEqual((shop.way, shop("type"), shop("speed")), ("natural", "natural", 5))
        self.assertEqual((other.way, other("type"), other("speed")), ("hands", "quick", 5))
        self.assertEqual(manner.here(self.access, program="notepad.exe").way, "any")
        hands._way["m"] = "natural"                     # said in the chat: counts before all
        self.assertEqual(manner.here(self.access, host="example.org", browser=True)("type"), "natural")
        with self.assertRaises(ValueError):
            manner.change(self.base, "browser", {"way": "funny"})
        with self.assertRaises(ValueError):
            manner.change(self.base, "browser", {"speed": 100000})
        manner.change(self.base, "browser", None)
        self.assertNotIn("browser", manner.load(self.base))

    def test_one_program_is_natural_the_other_is_not(self):
        manner.change(self.base, manner.place("program", r"C:\x\Notepad.exe"), {**NATURAL, "speed": 10})
        d, filled, rests = Fake(), [], []
        d.program = lambda i: self.name
        d.act = lambda w, c, text=None: filled.append(text) or True
        with mock.patch.object(hands.his_hands, "of", lambda *a: None):
            for self.name, straight in (("other.exe", True), ("notepad.exe", False)):
                filled.clear(), rests.clear(), d.log.clear()
                h = hands.Hands(d, "m", sleep=rests.append, way="any", access=self.access, quiet=0)
                h.do({"op": "type", "window": "notes", "on": "name", "text": "Hello there."})
                self.assertEqual(bool(filled), straight, self.name)
        self.assertEqual("".join(x for x in d.log if isinstance(x, str)), "Hello there.")
        self.assertGreater(len({round(r, 4) for r in rests}), 10)      # uneven

    def test_his_key_follows_the_program(self):
        opt = self.access.opt
        self.assertEqual(typist.usual(opt, {}), (1 / opt("input.speed"), "shift"))
        self.assertEqual(typist.usual(opt, {"type": "natural", "speed": 4, "enter": "shift"}), (.25, "shift"))

    def test_the_pauses_are_random_around_the_speed(self):
        text = "The quick brown fox jumps over the lazy dog, and then it sleeps. " * 40
        for speed in (4, 8, 40):
            rests = [typist.rest(c, 1 / speed) for c in text]
            self.assertAlmostEqual(sum(rests) / len(rests) * speed, 1, delta=.25)
            self.assertGreater(len(set(rests)), len(rests) * .8)

    def test_old_answers_are_natural_now(self):
        store = manner._store(self.base)
        store.change(lambda _n: {"program a": {"type": "range", "least": 5, "most": 9}, "program b": {"way": "natural", "path": "natural", "spot": "random", "type": "even", "pace": "slow"}})
        self.assertEqual(manner.load(self.base), {"program a": {"type": "natural"}, "program b": {"way": "natural", "type": "natural"}})
        m = manner.here(self.access, program="b.exe")
        self.assertEqual((m("path"), m("pace"), m("spot")), ("natural", "normal", "random"))
        for way in ("any", "hands"):
            m = manner.Manner({"way": way}, self.access.opt)
            self.assertEqual((m("path"), m("pace"), m.typing()), ("even", "quick", None))

    def test_the_old_list_comes_along(self):
        (self.base / "config" / "program_letters.json").write_text(json.dumps(["putty"]))
        self.assertEqual(manner.letters(self.base), ["putty"])
        self.assertFalse((self.base / "config" / "program_letters.json").exists())
        self.assertEqual(manner.of(self.base, "PuTTY.exe"), {"type": "natural"})

    def test_the_page_can_set_it(self):
        app = NS(base=self.base, settings=NS(load=lambda: {}), get_scan=lambda: {"models": []})
        got = api_browser.programs_post(app, {"body": {"name": "notepad", "put": NATURAL}})
        self.assertEqual(got["rules"], [{"name": "notepad", "what": "", "own": NATURAL, "way": None}])
        got = api_browser.programs_post(app, {"body": {"name": "notepad", "way": "window"}})["rules"][0]["way"]
        self.assertEqual((got["way"], got["his"]), ("window", True))
        from core import keep_way
        self.assertEqual(keep_way._programs(self.base, [{"tool": "computer", "subject": "notepad"}]), "window, natural, command")
        self.assertEqual(keep_way._programs(self.base, [{"tool": "computer", "subject": "notepad"}, {"tool": "computer", "subject": "paint"}]), "")
        self.assertEqual(api_browser.programs_post(app, {"body": {"name": "notepad", "drop": True}})["rules"], [])
        self.assertEqual(api_browser.post(app, {"body": {"manner": {"kind": "site", "name": "example.com", "put": {"way": "natural"}}}})["manner"], {"site example.com": {"way": "natural"}})

    def test_in_the_tab(self):
        manner.change(self.base, "browser", NATURAL)
        m, sent = manner.here(self.access, host="example.org", browser=True), []
        text = "A longer text, " * 20

        def call(do, timeout=30, **a):
            sent.append((do, a))
            return {"how": "ok", "x": 400, "y": 300, "w": 120, "h": 30} if a.get("op") == "aim" else ["ok", "it", "name"] if a.get("op") == "typed" else {"how": "ok"} if do == "click" else "ok"
        tab = his_tab.Tab(lambda: [], 5)
        with mock.patch.object(bridge, "call", call):
            tab.click(1, "k", False, m)
            hand = sent[-1][1]["hand"]
            self.assertGreater(len(hand["way"]), 4)
            self.assertLess(abs(hand["dx"]), 60)
            self.assertLess(abs(hand["dy"]), 15)
            sent.clear()
            self.assertEqual(tab.fill(1, text, m.rests(text)), "it")
            typed = [a for do, a in sent if do == "type"]
            self.assertEqual("".join(a["text"] for a in typed), text)
            self.assertEqual([a["first"] for a in typed].count(True), 1)
            self.assertEqual([a["last"] for a in typed].index(True), len(typed) - 1)
            sent.clear()
            tab.click(1, "k", False, manner.Manner({}, self.access.opt))      # Instant: nothing of that
            self.assertNotIn("hand", sent[-1][1])
        self.assertLessEqual(sum(m.rests("x" * 20000)), manner.LONGEST * 1100)



class TheName(unittest.TestCase):
    """His word 01-02 01:09: it is called natural, in the saved files too."""
    def test_what_was_saved_comes_along(self):
        from core import natural_names as nn
        from core.store import JsonStore
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base, (a, b) = Path(tmp.name), nn.OLD
        put = lambda name, d: JsonStore(base / "config" / f"{name}.json").save(d)      # noqa: E731
        put("manner", {"program putty": {"way": a, "type": b, "speed": 5}, f"site {a}.com": {"way": "hands"}})
        put("site_ways", {"shop.test": {"way": a, "why": f"a {a} there", "his": True}})
        put("ways", {"program x": {"program": [{"way": a, "on": True}]}})
        settings = JsonStore(base / "config" / "settings.json")
        settings.save({"agent": {"input.way": a, "input.type": b, "keep.free": 60}})
        self.assertEqual(nn.convert(base, settings), 4)
        self.assertEqual(nn.convert(base, settings), 0)
        self.assertEqual(manner.load(base), {"program putty": {"way": "natural", "type": "natural", "speed": 5}, f"site {a}.com": {"way": "hands"}})
        self.assertEqual(JsonStore(base / "config" / "site_ways.json").load()["shop.test"], {"way": "natural", "why": f"a {a} there", "his": True})
        self.assertEqual(settings.load()["agent"], {"input.way": "natural", "input.type": "natural", "keep.free": 60})

    def test_no_other_name_in_the_code(self):
        from core import natural_names as nn
        root, found = Path(__file__).resolve().parents[1], []
        for f in [*root.glob("core/**/*.py"), *root.glob("web/*.py"), *root.glob("static/js/*.js")]:
            text = f.read_text(encoding="utf-8")
            found += [f"{f.name}: {word}" for word in nn.OLD for q in (f'"{word}"', f"'{word}'") if text.replace('got.get("' + nn.OLD[0] + '")', "").replace('("user", "' + nn.OLD[1] + '")', "").count(q)]      # what the extension calls its robot check, and a word in a test of the models
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
