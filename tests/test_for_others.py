"""A version other people can install (his words 12-30, 20:51 and 21:02): installer, first start, what needs the extension, the report."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import bridge, ext_lock, may_say, new_here, options, permissions, report_problem, self_update, ways
from core.store import JsonStore

ROOT = Path(__file__).resolve().parents[1]


class Scripts(unittest.TestCase):
    def test_windows_can_read_them(self):
        for name in ("Install Symphony.bat", "Uninstall Symphony.bat"):
            raw = (ROOT / name).read_bytes()
            raw.decode("ascii")                       # cmd knows no other letters
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), name)
            self.assertEqual(raw.count(b"#PSSTART"), 1)      # the line that begins the PowerShell part; the call itself writes it in two pieces
            self.assertNotRegex(raw.decode(), r"\?\?|\s\?\s[^{]+\s:\s|&&|\|\|")      # not in the PowerShell 5.1 of Windows

    def test_the_same_folders_are_his(self):
        text = (ROOT / "Install Symphony.bat").read_text()
        self.assertEqual(set(re.findall(r"'([^']+)'", re.search(r"\$His = @\((.*?)\)", text)[1])), self_update.KEEP)
        self.assertIn(self_update.REPO, text)

    def test_the_uninstaller_names_all_of_the_program(self):
        text = (ROOT / "Uninstall Symphony.bat").read_text()
        names = lambda what: set(re.findall(r"'([^']+)'", re.search(rf"\${what} = @\((.*?)\)", text)[1]))      # noqa: E731
        ours = {p.name for p in ROOT.iterdir() if p.name not in self_update.KEEP and p.name not in ("tests", ".gitignore", ".gitattributes") and not p.name.startswith(".")}
        self.assertEqual(ours - names("Program"), set())
        self.assertEqual(names("Program") & names("Yours"), set())

    def test_downloads_have_a_fingerprint(self):
        text = (ROOT / "Install Symphony.bat").read_text()
        for one in ("Python", "Pip"):
            self.assertRegex(text, rf"\${one}Sum = '[0-9a-f]{{64}}'")
        for line in (ROOT / "catalog" / "python_extras.txt").read_text().splitlines():
            self.assertRegex(line, r"^(#.*|[\w-]+==[\d.]+)$")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "Symphony"
        (self.base / "config").mkdir(parents=True)
        self.settings = JsonStore(self.base / "config" / "settings.json", {})


class FirstStart(Base):
    def test_careful_and_in_its_own_folder(self):
        self.assertFalse(new_here.settle(self.base, self.settings))      # his copy, without the mark
        self.assertFalse((self.base / "config" / "home.json").exists())
        (self.base / "config" / "new_here").write_text("installed")
        self.assertTrue(new_here.settle(self.base, self.settings))
        self.assertEqual(json.loads((self.base / "config" / "home.json").read_text())["chats"], str(self.base / "Chats"))
        opt = options.Options(self.settings.load())
        self.assertEqual((opt("browser.sites"), opt("browser.post"), opt("browser.on")), ("ask", "ask", False))
        self.settings.update(agent={"browser.sites": "yes"})
        self.assertFalse(new_here.settle(self.base, self.settings))      # only once
        self.assertEqual(options.Options(self.settings.load())("browser.sites"), "yes")

    def test_every_careful_value_is_a_real_answer(self):
        for id_, value in new_here.CAREFUL.items():
            self.assertEqual(options.Options({"agent": {id_: value}})(id_), value, id_)
            self.assertNotEqual(options.Options({})(id_), value, id_)


class NeedsTheExtension(Base):
    def access(self):
        app = SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: {"agent": {"browser.on": True}}))
        return permissions.Access(app, "c1")

    def test_new_closed_there(self):
        access = self.access()
        with mock.patch.object(bridge, "there", lambda: False):
            self.assertEqual(bridge.state(self.base), "new")
            self.assertIn("not in your browser yet", ways.missing(access, "read", "browser"))
            self.assertIn("not set up yet", " ".join(may_say.rows(access)["gone"]))
            (self.base / "config" / "browser_line.json").write_text(json.dumps({"sealed": ext_lock.seal("s")}))
            self.assertEqual(bridge.state(self.base), "closed")      # only closed now: nothing is gray
            self.assertEqual(ways.missing(access, "read", "browser"), "")
        with mock.patch.object(bridge, "there", lambda: True):
            self.assertEqual(bridge.state(self.base), "there")


class Report(Base):
    def test_nothing_private(self):
        (self.base / "logs").mkdir()
        (self.base / "logs" / "app.log").write_text("""2026-12-30 18:00:00,123 INFO root: serving http://127.0.0.1:8765/
2026-12-30 18:00:01,123 ERROR web: could not open C:\\Users\\Paula\\Secret plans\\divorce.docx for paula@example.com
Traceback (most recent call last):
  File "C:\\Users\\Paula\\Symphony\\web\\server.py", line 44, in _send
    self.wfile.write(body)
  File "C:\\Python\\Lib\\json.py", line 9, in load
ValueError: "my locker number is 4417" at https://bank.example/konto?x=1 with sk-abcdefgh12345
""")
        with mock.patch.dict("os.environ", {"USERNAME": "Paula"}):
            said = report_problem.text(self.base)
        for secret in ("Paula", "paula", "Secret", "divorce", "4417", "bank", "abcdefgh", "example"):
            self.assertNotIn(secret, said)
        self.assertIn("ValueError at server.py:44", said)
        self.assertIn("could not open <path>", said)

    def test_without_a_log(self):
        self.assertIn("- none", report_problem.text(self.base))


if __name__ == "__main__":
    unittest.main()
