"""The app's own voices (core/say.py): only what he asked for, checked, one process, gone when it breaks. With a pretend voice. And his list of programs, cookies, getting a new version when GitHub hangs up."""
import base64
import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import browse_gate, click_rules, hands, options, program_rules, say, self_update
from core.policy import NotRun
from tests.test_browser import button
from tests.test_hands import Fake

PRETEND = '''import base64, json, sys
print(json.dumps({"ready": True}), flush=True)
for line in sys.stdin:
    ask = json.loads(line)
    print(json.dumps({"error": "bad"} if ask["text"] == "break" else {"wav": base64.b64encode(f"{sys.argv[2][-6:]}|{ask['sid']}|{ask['text']}".encode()).decode()}), flush=True)
'''


class Voices(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(say.stop)
        self.base = Path(tmp.name)
        for name in ("program/x/lib/sherpa-onnx-c-api.dll", *(f"{v['file']}/tokens.txt" for v in say.VOICES.values())):
            (file := say.home(self.base) / name).parent.mkdir(parents=True, exist_ok=True)
            file.write_text("x")
        (self.base / "speaker.py").write_text(PRETEND)

    def test_it_speaks_and_breaks(self):
        with mock.patch.object(say, "__file__", str(self.base / "say.py")):
            get = lambda *a: base64.b64decode(say.speak(self.base, *a)).decode()      # noqa: E731
            self.assertEqual(get("kokoro", 3, " Hello  you. "), "n-v0_19|3|Hello you."[1:])
            first = say._now["process"]
            get("kokoro", 1, "again")
            self.assertIs(say._now["process"], first)                      # stays loaded
            get("ryan", 0, "x")
            self.assertIsNotNone(first.poll())                             # only one at a time
            with self.assertRaisesRegex(ValueError, "bad"):
                get("ryan", 0, "break")
            self.assertIn("|0|x", get("ryan", 0, "x"))                     # and it begins anew
            for bad in (("nobody", 0, "x"), ("ryan", 1, "x"), ("ryan", 0, "  ")):
                with self.assertRaises(ValueError):
                    say.speak(self.base, *bad)
        say.remove(self.base, "ryan")
        self.assertEqual(say.here(self.base), ["kokoro", "lessac"])
        self.assertTrue(sys.executable)

    def test_an_archive_can_not_write_outside(self):
        bad = self.base / "bad.tar.bz2"
        with tarfile.open(bad, "w:bz2") as t:
            info = tarfile.TarInfo("../out.txt")
            info.size = 1
            t.addfile(info, io.BytesIO(b"x"))
        with self.assertRaises(say.builds.Faulty):
            say._unpack(bad, self.base / "to")
        self.assertFalse((self.base / "out.txt").exists())


class Programs(unittest.TestCase):
    def test_his_list(self):
        with tempfile.TemporaryDirectory() as base:
            program_rules.put(base, r"C:\Windows\Notepad.exe", "never")
            program_rules.put(base, "paint", "allow")
            self.assertEqual(program_rules.rules(base), {"notepad": "never", "paint": "allow"})
            desk = Fake()
            desk.program = lambda i: r"C:\Windows\notepad.exe"
            access = SimpleNamespace(base=base, opt=options.Options({}), chat_id="c")
            h = hands.Hands(desk, "c", sleep=lambda s: None, access=access)
            with self.assertRaisesRegex(NotRun, "switched off in the user's list"):
                h.do({"op": "look", "window": "notes"})
            with mock.patch.object(hands, "_desk", desk):
                program_rules.put(base, "notepad", "ask")
                self.assertEqual(hands.rule(access, {"op": "look", "window": "notes"}), ("ask", "notepad"))
                program_rules.put(base, "notepad", "")
                self.assertEqual(hands.rule(access, {"op": "look", "window": "notes"}), ("", "notepad"))
            for bad in ("", "a|b"):
                with self.assertRaises(ValueError):
                    program_rules.put(base, bad, "ask")


class Cookies(unittest.TestCase):
    def test_only_the_necessary(self):
        opt = lambda **k: options.Options({"agent": {f"browser.{a}": b for a, b in k.items()}})      # noqa: E731
        both = button("Accept all", around="We use cookies. Accept all Reject all Settings")
        alone = button("OK", around="This site uses cookies. OK")
        self.assertEqual((click_rules.reasons(both), click_rules.reasons(alone)), (["this accepts cookies"], ["this accepts cookies"]))
        self.assertIn("necessary", click_rules.no_to(both, ["this accepts cookies"], opt()))
        self.assertEqual((click_rules.no_to(alone, ["this accepts cookies"], opt()), click_rules.left(["this accepts cookies"], opt())), ("", []))      # nothing to choose
        self.assertEqual(click_rules.no_to(both, ["this accepts cookies"], opt(cookies="yes")), "")
        self.assertIn("necessary", click_rules.no_to(both, ["this accepts cookies"], opt(cookies="never")))      # "Never" is gone (01-01): a website that insists on a click stayed shut
        self.assertEqual(click_rules.reasons(button("Reject all", around=both["around"])), [])
        terms = click_rules.reasons(button("I agree to the terms", around="cookies"))
        self.assertIn("this accepts terms", terms)
        self.assertEqual(click_rules.left(["this may cost money"], opt(pay="never")), ["this may cost money"])      # he is asked
        self.assertTrue(browse_gate)


class Update(unittest.TestCase):
    def test_github_hangs_up(self):
        asked = []

        def once(url, most):
            asked.append(url.split("/")[2])
            if len(asked) < 3:
                raise ConnectionResetError(10054, "forcibly closed")
            return b"{}"
        with mock.patch.object(self_update, "_once", once), mock.patch.object(self_update, "PAUSE", 0):
            self.assertEqual(self_update._get("https://raw.githubusercontent.com/x/master/version.json"), b"{}")
            self.assertEqual(asked, ["raw.githubusercontent.com"] * 2 + ["api.github.com"])
        with mock.patch.object(self_update, "_once", side_effect=OSError("no")), mock.patch.object(self_update, "PAUSE", 0), self.assertRaisesRegex(ValueError, "Try again"):
            self_update._get("https://codeload.github.com/x")


if __name__ == "__main__":
    unittest.main()
