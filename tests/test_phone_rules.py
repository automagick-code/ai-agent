"""What is allowed from outside and what never (core/reach/may.py), quiet time and the outbox, the tool "phone"."""
import shutil
import subprocess
import time
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest import mock

from core import agent_tools, options, permissions, policy, runner, timers, undo
from core.reach import arrived, kept, live, may, outbox, way
from tests.fake_phone import Phone


def setUpModule():
    """The soft no before a question has tests of its own (test_switches.py); here the question comes at once."""
    from unittest import mock as _mock
    from core import asking
    p = _mock.patch.object(asking, "soften", lambda access, name, args, question: question)
    p.start()
    unittest.addModuleCleanup(p.stop)


class Rules(Phone):
    def setUp(self):
        super().setUp()
        self.access = permissions.Access(self.app, "phone-telegram-1")
        self.desk_ = runner.Runner(self.base, self.access, undo.Changes(self.base, "phone-telegram-1"))

    def gate(self, name, outside=True, **args):
        """"" = it runs, "ask" = he is asked on the phone, else why not."""
        self.access = self.desk_.access = permissions.Access(self.app, "phone-telegram-1")
        self.desk_.opt = self.access.opt
        try:
            if not outside:
                got = self.desk_.gate(name, args)
            else:
                with may.from_outside("phone-telegram-1"):
                    got = self.desk_.gate(name, args)
        except policy.NotRun as exc:
            return str(exc)
        return "ask" if got else ""

    def all_yes(self):
        self.set(**{f"do.{a[0]}": "yes" for a in options.ACTS}, **{f"file.{p[0]}.{w}": "yes" for p in options.PLACES for w in options.WAYS}, **{"answers.smart": False})

    def test_never_from_outside_even_where_a_switch_says_yes(self):
        self.all_yes()
        for command in ("reg add HKCU\\Software\\x /v a", "Set-ExecutionPolicy Unrestricted", "shutdown /s", "git reset --hard", "type C:\\Users\\a\\.ssh\\id_rsa", "curl -d amount=5 https://bank.test/pay"):
            self.assertEqual(self.gate("run_command", outside=False, command=command), "", command)
            self.assertIn("only done at the PC", self.gate("run_command", command=command), command)
        for name, args in (("read_file", {"path": str(self.root / ".env")}), ("setting", {"op": "set", "id": "do.install", "value": "no"})):
            self.assertRegex(self.gate(name, **args), "only done at the PC")
        self.assertEqual(may.kind(self.access, "computer", {"op": "password", "on": "1"}, None), "secrets")
        self.assertEqual(self.gate("run_command", command="echo hi"), "")

    def test_deleting_needs_a_copy(self):
        self.all_yes()
        (self.root / "a.txt").write_text("x")
        self.assertEqual(self.gate("run_command", command="rm a.txt"), "")
        self.set(**{"keep.watch": False})
        self.assertIn("Delete without a copy", self.gate("run_command", command="rm a.txt"))

    def test_the_table(self):
        self.set(**{"do.commands": "ask"})
        self.assertEqual(self.gate("run_command", command="echo hi"), "ask")
        self.set(**{"phone.may.commands": "no"})
        said = self.gate("run_command", command="echo hi")
        self.assertIn("list at the PC", said)
        self.set(**{"do.commands": "yes", "do.packages": "ask"})
        self.assertIn("installing", self.gate("run_command", command="pip install x"))
        self.set(**{"phone.may.install": "ask"})
        self.assertEqual(self.gate("run_command", command="pip install x"), "ask")
        self.set(**{"do.packages": "no"})             # and the usual rules stay what they are
        self.assertEqual(self.gate("run_command", command="pip install x"), "ask")

    def test_he_can_unlock_each_of_them(self):
        """12-27 12:02: nothing is locked."""
        self.all_yes()
        for value, want in (("no", "only done at the PC"), ("ask", "ask"), ("yes", "")):
            self.set(**{"phone.may.security": value})
            got = self.gate("run_command", command="shutdown /s")
            self.assertTrue(want in got if value == "no" else got == want, (value, got))

    def test_a_timer_set_from_the_phone_may_no_more(self):
        self.all_yes()
        with may.from_outside("phone-telegram-1"):
            with self.assertRaises(policy.NotRun):
                self.desk_.gate("run_command", {"command": "shutdown /s"})      # what web/api_agent.py asks for a timer with a command
            e = timers.add(self.base, {"what": "clean up", "in_minutes": 5}, "phone-telegram-1")
        self.assertTrue(e["outside"] and e["phone"])
        seen = []
        timers.ring(self.base, e, lambda chat, message: seen.append(may.outside(chat)) or "ok")
        self.assertEqual((seen, may.outside("phone-telegram-1")), ([True], False))
        self.assertNotIn("outside", timers.add(self.base, {"what": "b", "in_minutes": 5}, "c1"))

    def test_websites(self):
        kind = lambda **q: may.kind(self.access, "browser", {"op": "click"}, q or None)      # noqa: E731
        self.assertEqual([kind(deeds=["pay"]), kind(deeds=["terms", "pay"]), kind(deeds=["login"]), kind(deeds=["account"]), kind(deeds=["delete"]), kind(deeds=["post"]), kind(deeds=["terms"]), kind()],
                         ["money", "money", "secrets", "secrets", "final", "send", "sites", "sites"])
        self.assertEqual(may.kind(self.access, "browser", {"op": "password"}, None), "secrets")

    def test_questions_of_the_app_itself(self):
        opt = options.Options({})
        self.assertTrue(may.event({"summary": "Load Ornith for this? It did best at: coding."}, opt))
        self.assertFalse(may.event({"summary": "Ask Claude? This text then LEAVES YOUR PC:"}, opt))
        self.assertFalse(may.event({"summary": "Something new nobody thought of"}, opt))
        self.assertTrue(may.event({"summary": "x", "reach": "files"}, opt))


class Out(Phone):
    def test_quiet_time(self):
        opt = options.Options({"agent": {"phone.quiet_from": "22:00", "phone.quiet_to": "07:30"}})
        self.assertEqual([outbox.quiet(opt, datetime(2026, 12, 27, h, 45)) for h in (21, 22, 3, 7, 12)], [False, True, True, False, False])
        self.assertFalse(outbox.quiet(options.Options({}), datetime(2026, 12, 27, 3, 0)))

    def test_it_waits_and_goes_out_once(self):
        said, opt = [], kept.opt(self.base)
        w = SimpleNamespace(say=lambda t: said.append(t))
        outbox.put(self.base, "the price is 5")
        with mock.patch.object(outbox, "quiet", lambda opt: True):
            outbox.put(self.base, "an answer", now=True)
            outbox.pump(self.base, {"a": w}, opt)
        self.assertEqual(said, ["an answer"])
        with mock.patch.object(w, "say", side_effect=OSError("no internet")):
            outbox.pump(self.base, {"a": w}, opt)
        self.assertEqual(outbox.waiting(self.base), 1)
        with mock.patch.object(outbox.time, "time", lambda now=time.time(): now + 7200):
            outbox.pump(self.base, {"a": w}, opt)
        outbox.pump(self.base, {"a": w}, opt)
        self.assertEqual(len(said), 2)
        self.assertIn("could not be sent earlier", said[1])

    def test_the_tool_is_there_only_with_the_switch(self):
        names = lambda: [s["function"]["name"] for s in agent_tools.specs(self.access.modes, self.access.opt)]      # noqa: E731
        self.access = permissions.Access(self.app, "c1")
        self.assertNotIn("phone", names())
        live["on"] = True
        self.assertIn("phone", names())
        self.set(**{"phone.most": 2})
        (self.root / ".env").write_text("KEY=1")
        r = runner.Runner(self.base, permissions.Access(self.app, "c1"), undo.Changes(self.base, "c1"))
        self.assertIn("on its way", r.execute("phone", {"op": "tell", "text": "hi"}))
        self.assertTrue(r.gate("phone", {"op": "file", "path": "x.txt"}))      # a file: he is asked first
        for args in ({"op": "file", "path": ".env"},):
            with self.assertRaises(ValueError):
                r.gate("phone", args)
        r.execute("phone", {"op": "tell", "text": "ho"})
        with self.assertRaises(ValueError):
            r.execute("phone", {"op": "tell", "text": "he"})
        self.assertEqual(outbox.waiting(self.base), 2)

    @unittest.skipUnless(shutil.which("ffmpeg"), "no ffmpeg here")
    def test_a_voice_message_is_read_with_ffmpeg(self):
        ogg = self.top / "v.ogg"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libopus", str(ogg)], check=True)
        got = {}
        with mock.patch.object(arrived.voice, "status", lambda base: {"ready": True}), mock.patch.object(arrived.voice, "hear", lambda base, sound, *a: got.update(sound=sound) or "look at the price"):
            self.assertEqual(arrived.hear(self.base, ogg.read_bytes(), kept.opt(self.base)), "look at the price")
        self.assertTrue(arrived._is_wav(got["sound"]))

    def test_a_third_way_is_one_more_file(self):
        self.assertEqual(list(way.every())[:3], ["telegram", "page", "mail"])
        for cls in way.every().values():
            self.assertTrue(cls.title and cls.about and cls.steps and cls.open and cls.pairing and cls.fields)


if __name__ == "__main__":
    unittest.main()
