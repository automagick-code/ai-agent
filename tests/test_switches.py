"""The permissions of 01-01: a switch for everything, a soft no, once / in this project / always / no / later, and a yes that still counts hours later (core/asking.py, core/grants.py)."""
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import agent_loop, approvals, asking, grants, guard, held, options_fixed, permissions, program_rules, runner, site_own, site_rules, undo
from core.policy import NotRun
from core.store import JsonStore
from web import api  # noqa: F401
from web import api_agent, api_tools


class Switches(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "app"
        self.work = Path(tmp.name) / "work"
        self.base.mkdir(), self.work.mkdir()
        self.settings = JsonStore(self.base / "config" / "settings.json", {})
        self.app = NS(base=self.base, settings=self.settings)
        self.project = None
        site_rules._chat.clear()

    def desk(self, chat="c1", smart=False, perms=None, **opt):
        self.settings.save({"agent": {"answers.smart": smart, **{k.replace("__", "."): v for k, v in opt.items()}}, "permissions": perms or {}, "folders": [str(self.work)]})
        access = permissions.Access(self.app, chat)
        return runner.Runner(self.base, access, undo.Changes(self.base, chat), said=lambda: ["x"], project=lambda: self.project)

    def ask(self, desk, name="run_command", **args):
        """The soft no first, then the question."""
        with self.assertRaisesRegex(NotRun, asking.MARK):
            desk.gate(name, args)
        return desk.gate(name, {**args, "why": "the job needs it"})

    def test_soft_no_then_the_question(self):
        desk = self.desk()
        q = self.ask(desk, command="winget install VideoLAN.VLC")
        self.assertEqual((q["about"], q["reason"]), ([("do.install", "winget install VideoLAN.VLC", "winget install VideoLAN.VLC")], "the job needs it"))
        with self.assertRaisesRegex(NotRun, asking.MARK):      # something else: the soft no again
            desk.gate("run_command", {"command": "schtasks /create /tn x"})
        self.assertIsNone(desk.gate("run_command", {"command": "echo hi"}))

    def test_always_counts_for_exactly_that_whatever_the_switch_says(self):
        desk = self.desk()
        grants.keep(self.base, self.ask(desk, command="winget install VideoLAN.VLC")["about"])
        for more in ({}, {"do__install": "yes"}, {"do__install": "no"}):
            self.assertIsNone(self.desk(**more).gate("run_command", {"command": "winget  install videolan.vlc"}))
        with self.assertRaises(NotRun):
            self.desk().gate("run_command", {"command": "winget install Other.Thing"})
        grants.drop(self.base, grants.rows(self.base)[0]["id"])
        with self.assertRaises(NotRun):
            self.desk().gate("run_command", {"command": "winget install VideoLAN.VLC"})

    def test_only_in_this_project(self):
        self.project = 7
        grants.keep(self.base, self.ask(self.desk(), command="pip install x")["about"], 7)
        self.assertIsNone(self.desk().gate("run_command", {"command": "pip install x"}))
        self.project = 8
        with self.assertRaises(NotRun):
            self.desk().gate("run_command", {"command": "pip install x"})
        grants.drop_project(self.base, 7)
        self.assertEqual(grants.rows(self.base), [])

    def test_a_file_the_second_lock_knows_his_yes(self):
        desk, file = self.desk(file__project__change="no"), self.work / "a.txt"
        file.write_text("old")
        q = self.ask(desk, "write_file", path=str(file), content="new")
        desk.execute("write_file", {"path": str(file), "content": "new"})
        self.assertEqual(file.read_text(), "new")
        desk = self.desk(file__project__change="no")      # the next step without his yes
        with self.assertRaises(NotRun):
            desk.access.writable(str(file))
        grants.keep(self.base, q["about"])
        self.assertIsNone(self.desk(file__project__change="no").gate("write_file", {"path": str(file), "content": "again"}))
        self.desk(file__project__change="no").access.writable(str(file))

    def test_his_own_words_come_first_with_smart_permissions(self):
        for said, end in ((True, True), (False, False)):
            desk = self.desk(smart=True)
            with mock.patch.object(guard, "_alone", lambda c: False), mock.patch.object(guard, "decide", lambda *a, **k: (said, "why", "quote")):
                q = desk.gate("run_command", {"command": "winget install x"})
                got = self.wait(q)
                self.assertIs(got, end)
                if not said:
                    self.assertIn(asking.MARK, agent_loop.refused(q, got))
                    again = desk.gate("run_command", {"command": "winget install x", "why": "needed"})
                    self.assertNotIn("guard", again)

    def test_his_own_settings_never_by_the_bot(self):
        desk = self.desk(smart=True)
        with mock.patch.object(guard, "_alone", lambda c: False), self.assertRaisesRegex(NotRun, asking.MARK):
            desk.gate("run_command", {"command": f"del {self.base / 'config' / 'settings.json'}"})

    def wait(self, q, **answer):
        """What approvals.wait gives back. answer: what he presses."""
        work, got = approvals.wait(q), []
        try:
            while True:
                ev = next(work)
                if ev.get("type") == "approve":
                    got.append(ev)
                    self.assertTrue(ev["switch"])
                    approvals.belongs(ev["id"], "c1")
                    api_agent.approve(self.app, {"body": {"id": ev["id"], **answer}})
        except StopIteration as end:
            return end.value

    def test_the_buttons(self):
        q = self.ask(self.desk(), command="winget install a.b")
        self.assertIs(self.wait(q, ok=True, keep="always"), True)
        self.assertEqual([r["key"] for r in grants.rows(self.base)], ["winget install a.b"])
        q = self.ask(self.desk(), command="winget install c.d")
        self.assertIsNone(self.wait(q, ok=False, later=True))
        self.assertIn("says: later", agent_loop.refused(q, None))
        row = held.listing(self.base)["items"][0]
        self.assertEqual((row["args"]["command"], row["about"][0][0]), ("winget install c.d", "do.install"))
        q = self.ask(self.desk(), command="winget install e.f")
        with mock.patch("core.steer.add"):
            self.assertIs(self.wait(q, ok=False, note="no, and never ask me about this"), False)
        with self.assertRaisesRegex(NotRun, "does not want to be asked"):
            self.desk().gate("run_command", {"command": "winget install e.f"})

    def test_a_late_yes_runs_it_and_the_chat_goes_on(self):
        desk = self.desk()
        number = self.ask(desk, command="winget install c.d")["hold"]()
        ran, went = [], threading.Event()
        with mock.patch.object(api_tools.Runner, "execute", lambda s, n, a: ran.append((a["command"], s.access.allowed)) or "done"), mock.patch("web.api_waits.go", lambda app, chat, why: went.set()), \
                mock.patch.object(api_tools.chatstore, "load", lambda b: [{"id": "c1"}]), mock.patch.object(api_tools.cards, "open_db"):
            got = api_tools.held_post(self.app, {"body": {"id": number, "ok": True, "keep": "always"}})
        self.assertEqual((got["item"]["state"], ran[0][0], ran[0][1]), ("done", "winget install c.d", {("do.install", "winget install c.d")}))
        self.assertTrue(went.is_set() and grants.rows(self.base))

    def test_websites_and_programs_go_to_their_own_lists(self):
        grants.keep(self.base, [("browser.pay", "shop.com", "pay on shop.com"), ("login", "mail.com", "sign in"), ("browser.sites", "x.org", ""), ("mode.input", "notepad", "")])
        self.assertEqual((site_own.load(self.base)["shop.com"]["pay"], site_rules.rules(self.base), program_rules.rules(self.base)), ("yes", {"mail.com": "login", "x.org": "use"}, {"notepad": "allow"}))
        self.assertEqual(grants.rows(self.base), [])
        site_rules.once("c1", "once.net")
        self.assertEqual((site_rules.fits("once.net", site_rules.listed(self.base, "c1")), site_rules.fits("once.net", site_rules.listed(self.base, "c2"))), (True, False))

    def test_the_old_whole_groups_become_switches(self):
        self.settings.save({"agent": {}, "permissions": {"delete": "ask", "input": "off", "run": "allow"}})
        options_fixed.clean(self.app)
        now = self.settings.load()
        self.assertEqual((now["permissions"]["delete"], now["permissions"]["input"], now["agent"]["do.delete"], now["agent"]["file.project.delete"]), ("allow", "ask", "no", "no"))


if __name__ == "__main__":
    unittest.main()
