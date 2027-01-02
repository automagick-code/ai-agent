"""Downloads (core/downloads.py), signing in (site_own.signs) and files as links in the chat (web/api_files.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import browse, browse_gate, downloads, grants, permissions, policy, runner, shell, site_own, site_rules, undo
from core.policy import NotRun
from core.store import JsonStore
from web import api  # noqa: F401
from web import api_files


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base, self.work = Path(tmp.name) / "app", Path(tmp.name) / "work"
        self.base.mkdir(), self.work.mkdir()
        self.settings = JsonStore(self.base / "config" / "settings.json", {})
        self.app = NS(base=self.base, settings=self.settings)
        site_rules._chat.clear()
        self.set()

    def set(self, **opt):
        self.settings.save({"agent": {"browser.on": True, **{k.replace("__", "."): v for k, v in opt.items()}}, "folders": [str(self.work)]})
        self.access = permissions.Access(self.app, "c1")
        return self.access

    def put(self, name, text="x"):
        path = self.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path


class Commands(Folder):
    def ask(self, command, **opt):
        v = policy.command(self.set(**opt), command, self.work)
        return v.answer, v

    def test_running_it_asks_and_says_all_that_is_known(self):
        downloads.note(self.base, self.put("Downloads/tool.exe"), url="https://x.org/tool.exe", why="It reads the sensors of the card.", how="the browser", job="Find out why my PC is hot", chat="c1")
        said, v = self.ask("Downloads\\tool.exe /quiet")
        self.assertEqual(said, "ask")
        story = "\n".join(v.lines)
        for part in ("https://x.org/tool.exe", "It reads the sensors", "You had asked: Find out why my PC is hot", "never run until now", "x.org"):
            self.assertIn(part, story)
        self.assertEqual([a[0] for a in v.about], ["do.opened"])
        for harmless in ("dir Downloads", "Get-FileHash Downloads\\tool.exe", "echo hi"):
            self.assertEqual(self.ask(harmless)[0], "yes", harmless)
        self.assertEqual(self.ask("Downloads\\tool.exe", do__opened="yes")[0], "yes")

    def test_always_counts_for_these_very_bytes(self):
        path = self.put("Downloads/a.zip", "one")
        downloads.note(self.base, path, url="https://x.org/a.zip")
        grants.keep(self.base, self.ask("Expand-Archive Downloads/a.zip out")[1].about)
        self.assertEqual(self.ask("Expand-Archive Downloads/a.zip out")[0], "yes")
        path.write_text("two")
        downloads.note(self.base, path, url="https://x.org/a.zip")
        self.assertEqual(self.ask("Expand-Archive Downloads/a.zip out")[0], "ask")

    def test_data_may_be_read(self):
        downloads.note(self.base, self.put("Downloads/prices.csv"), url="https://x.org/prices.csv")
        self.assertEqual(self.ask("python read.py Downloads/prices.csv")[0], "yes")

    def test_everything_that_does_not_run_just_opens(self):
        """His word 01-01 23:48: a job got a list as a text or a web page, and could do nothing with it."""
        for name, text in (("list.html", "<html><script>x()</script></html>"), ("sites", "a.com\nb.com\n"), ("hosts.list", "0.0.0.0 bad.com"), ("feed.rss", "<rss/>"), ("umlaut.dat", "Gr\u00f6\u00dfe")):
            downloads.note(self.base, self.put("Downloads/" + name, text), url="https://x.org/" + name)
            for command in (f"python read.py Downloads/{name}", f"python -c \"print(open('Downloads/{name}').read())\"", f"type Downloads\\{name} | findstr com", f"Get-Content Downloads/{name} | Select-Object -First 5", f"copy Downloads\\{name} data\\{name}"):
                self.assertEqual(self.ask(command)[0], "yes", command)
            for command in (f"python Downloads/{name}", f"start Downloads\\{name}", f"mshta Downloads\\{name}", f"powershell -ExecutionPolicy Bypass -File Downloads\\{name}", f"copy Downloads\\{name} run.bat", f"cmd /c Downloads\\{name}"):
                self.assertEqual(self.ask(command)[0], "ask", command)
        for name, text in (("tool", "MZ\0\0"), ("go", "#!/bin/sh\nrm x"), ("a.py", "print(1)"), ("x.hta", "<html>"), ("m.pkl", "x"), ("c.reg", "x")):
            path = self.put("Downloads/" + name, text)
            self.assertFalse(downloads.safe(path), name)
            downloads.note(self.base, path, url="https://x.org/" + name)
            self.assertEqual(self.ask(f"python use.py Downloads/{name}")[0], "ask", name)

    def test_what_a_command_brings(self):
        r = runner.Runner(self.base, self.set(), undo.Changes(self.base, "c1"), said=lambda: ["get me the tool"])

        def fake(command, cwd, *a, **k):
            (Path(cwd) / "setup.exe").write_text("bin")
            return shell.Said("done") if hasattr(shell, "Said") else "done"
        with mock.patch.object(shell, "run", side_effect=lambda *a, **k: self._ran(fake, *a, **k)):
            said = r._command({"command": "curl -o setup.exe https://x.org/setup.exe", "why": "It is needed."})
        self.assertIn("Downloaded: setup.exe", said)
        row = downloads.rows(self.base)[0]
        self.assertEqual((row["url"], row["why"], row["job"]), ("https://x.org/setup.exe", "It is needed.", "get me the tool"))
        self.assertFalse(r.access.made_it(self.work / "setup.exe"))
        self.assertEqual(self.ask(".\\setup.exe")[0], "ask")

    def _ran(self, fake, command, cwd, *a, **k):
        fake(command, cwd)

        class Text(str):
            state = "done"
        return Text("done")

    def test_a_copied_project_and_what_comes_out_of_an_archive(self):
        self.put("repo/main.py"), self.put("repo/README.md")
        got = downloads.after_command(self.base, "git clone --depth 1 https://github.com/a/repo.git", self.work, [str(self.work / "repo" / "main.py")])
        self.assertEqual([p.name for p in got], ["main.py"])
        self.assertEqual(self.ask("python repo/main.py")[0], "ask")
        self.assertIn("do.opened", [a[0] for a in policy.command(self.access, "npm install", self.work / "repo").about])
        self.assertEqual(self.ask("type repo\\README.md")[0], "yes")
        downloads.note(self.base, self.put("b.zip"), url="https://x.org/b.zip")
        out = self.put("out/run.bat")
        downloads.after_command(self.base, "Expand-Archive b.zip out", self.work, [str(out)])
        self.assertEqual(downloads.of(self.base, out)["parent"], "b.zip")
        self.assertEqual(self.ask("out\\run.bat")[0], "ask")

    def test_an_own_script_that_reads_the_web_makes_its_own_files(self):
        self.put("get.py", "import requests\nrequests.get('https://x.org/p')\n")
        self.assertEqual(downloads.after_command(self.base, "python get.py", self.work, [str(self.put("list.csv")), str(self.put("page.html"))]), [])
        self.assertEqual(len(downloads.after_command(self.base, "python get.py", self.work, [str(self.put("t.exe"))])), 1)


class Browser(Folder):
    def tab(self, **more):
        got = {"id": 7, "url": "https://files.x.org/tool.zip", "name": "tool.zip", "size": 2_500_000, "page": "https://x.org/get", "title": "Get it", **more}
        tab = mock.Mock(files=[got], said=[], place="tab", held="", failed=False, his=False, passed=None)
        tab.url.return_value = "https://x.org/get"
        self.enterContext(mock.patch.object(browse, "tab_of", lambda a: tab))
        return tab

    def test_the_question_says_what_it_is(self):
        """Only when he switched it off: as it comes it gets the file and tells him."""
        self.tab()
        self.assertIsNone(browse_gate._gate(self.access, {"op": "download", "text": "It is the maker's own tool for the card."}))
        self.set(browser__download="ask")
        with self.assertRaisesRegex(ValueError, "why you need"):
            browse_gate._gate(self.access, {"op": "download"})
        q = browse_gate._gate(self.access, {"op": "download", "text": "It is the maker's own tool for the card."})
        self.assertIn("download tool.zip from files.x.org", q["summary"])
        self.assertIn("2.5 MB", q["detail"])
        self.assertEqual((q["reason"], q["about"]), ("It is the maker's own tool for the card.", [("browser.download", "x.org", "downloads from x.org")]))
        grants.keep(self.base, q["about"])
        self.assertEqual(site_own.load(self.base)["x.org"]["download"], "yes")
        self.assertIsNone(browse_gate._gate(self.access, {"op": "download", "text": "It is the maker's own tool for the card."}))

    def test_nothing_waits(self):
        self.tab().files = []
        with self.assertRaisesRegex(ValueError, "Press the link"):
            browse_gate._gate(self.access, {"op": "download", "text": "I need this file now."})

    def test_it_goes_into_the_project_with_its_story(self):
        tab, brought = self.tab(), self.put("../own/Symphony/tool.zip", "zip")
        self.assertIsNone(browse_gate._gate(self.access, {"op": "download", "text": "It is the maker's own tool."}))
        with mock.patch.object(browse.bridge, "call", lambda *a, **k: {"state": "complete", "path": str(brought), "size": 3}), mock.patch.object(browse, "_noted"):
            said = browse._download(self.access, tab, {"op": "download", "text": "It is the maker's own tool."})
        here = self.work / "Downloads" / "tool.zip"
        self.assertTrue(here.is_file() and not brought.exists())
        self.assertIn(str(here), said)
        self.assertIn("needs the user's yes", said)
        self.assertEqual(downloads.rows(self.base)[0]["why"], "It is the maker's own tool.")
        got = downloads.told("c1")
        self.assertEqual((got["files"][0]["name"], got["files"][0]["safe"], got["files"][0]["why"]), ("tool.zip", False, "It is the maker's own tool."))
        self.assertIn("can not run it", downloads.in_words(got)[1])
        self.assertIsNone(downloads.told("c1"))
        self.assertEqual(policy.command(self.access, f'tar -xf "{here}"', self.work).answer, "ask")
        self.assertEqual(downloads.into(self.work, "tool.zip").name, "tool (2).zip")
        self.assertEqual(downloads.into(self.work, "..\\..\\evil.exe").parent, self.work / "Downloads")

    def test_signing_in(self):
        self.assertFalse(site_own.signs(self.access, "mail.org"))     # as it comes he is asked (his word 01-01 15:39)
        self.set(browser__login="yes")
        self.assertTrue(site_own.signs(self.access, "mail.org"))
        site_own.change(self.base, "mail.org", {"login": "ask"})
        self.assertEqual((site_own.signs(self.access, "www.mail.org"), site_own.signs(self.access, "other.org")), (False, True))
        grants.keep(self.base, [("login", "mail.org", "")])
        self.assertTrue(site_own.signs(self.access, "mail.org"))
        self.assertFalse(site_own.signs(self.set(browser__login="ask"), "other.org"))


class Links(Folder):
    def setUp(self):
        super().setUp()
        for what, give in (("open_db", lambda b: None),):
            self.enterContext(mock.patch.object(api_files.appdb, what, give))
        self.enterContext(mock.patch.object(api_files.projects, "_chats", lambda b: {}))
        self.enterContext(mock.patch.object(api_files.projects, "get", lambda i: None))

    def post(self, do, path):
        return api_files.post(self.app, {"body": {"do": do, "path": path, "chat": "c1"}})

    def test_found_and_shown(self):
        self.put("research/boards.md", "# Ranking\n1. First\n"), self.put("t.csv", "a,b\n1,2\n")
        for name in ("boards.md", "research/boards.md", str(self.work / "research" / "boards.md")):
            self.assertEqual((self.post("show", name)["kind"], self.post("show", name)["text"]), ("md", "# Ranking\n1. First"))
        self.assertEqual(self.post("show", "t.csv")["rows"], [["a", "b"], ["1", "2"]])
        self.assertTrue(self.post("show", self.put("big.txt", "x\n" * 900).name)["more"])
        for bad in ("nothing.md", "", "https://x.org/a.md", ".env"):
            with self.assertRaises(ValueError):
                self.post("show", bad)

    def test_what_can_run_is_never_started(self):
        self.put("a.exe"), self.put("b.py"), self.put("c.pdf"), self.put("d.pdf.js")
        started, shown = [], []
        with mock.patch.object(api_files, "os", NS(name="nt", startfile=started.append)), mock.patch.object(api_files.downloads, "of", lambda b, p: None), mock.patch.object(api_files.subprocess, "Popen", shown.append), \
                mock.patch.object(api_files, "find", lambda app, name, chat: self.work / name):
            self.assertEqual([self.post("open", n).get("folder", False) for n in ("a.exe", "b.py", "c.pdf")], [True, False, False])
        self.assertEqual([Path(s).name for s in started], ["c.pdf"])
        self.assertEqual([s[0] for s in shown], ["explorer", "notepad.exe"])


if __name__ == "__main__":
    unittest.main()
