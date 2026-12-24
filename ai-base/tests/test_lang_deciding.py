"""DECIDE: what goes on by itself, what he is asked for, and what a yes is good for. The seam in USE A TOOL (step "allowed") is tested on a patched copy: PATCH holds the exact lines."""
import inspect
import types
import unittest
from unittest import mock

from core import permissions, runner, undo
from core.lang import deciding, engine as e, tools
from core.lang import planning as p
from tests.test_lang_plan import Plans, says, st

PATCH = [("from ... import finders, signs, tools\n", "from ... import deciding, finders, signs, tools\n"),
         ("""    what, why = "", ""
    try:
        asks = s.job.box.gate(card, c["inputs"])
""", """    word, note = deciding.already(s.job, card, c["inputs"])      # what he said yes to with the plan is not asked again; what goes beyond it is
    if word == "never":
        c["state"], c["why"] = "impossible", note
        return "never", note
    if word == "yes":
        c["granted"], s.d["agreed"] = True, exact
        return "yes", note
    if word == "ask anew":
        s.d.pop("agreed", None)
    what, why = "", ""
    try:
        asks = s.job.box.gate(card, c["inputs"])
        if asks is None and word:
            asks = {"summary": note, "detail": shown(str(s.job.box.as_call(card, c["inputs"])[1].get("command") or json.dumps(c["inputs"], ensure_ascii=False, indent=1)))}
"""),
         ('what, why = "Your settings do not allow this by itself. May I do it, just this once?", (', 'what, why = f"{note}." if word else "Your settings do not allow this by itself. May I do it, just this once?", (')]


def patched():
    from core.lang.pieces.use_tool import v2
    text = inspect.getsource(v2)
    if "deciding" not in text:                        # the lead has put it in: then the real one is tested
        for old, new in PATCH:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
    module = types.ModuleType("core.lang.pieces.use_tool.v2_patched")
    module.__package__, module.__file__ = "core.lang.pieces.use_tool", v2.__file__
    exec(compile(text, "v2_patched", "exec"), module.__dict__)
    return module


class Sorting(Plans):
    def judge(self, what, how="do", goal="g", risk="no", no=(), **agent):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent": agent}
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))
        job = self.job()
        p.new(job, goal, "everyday job", 0)
        rec = job.d["plans"][-1]
        rec["no"] = list(no)
        return deciding.judge(job, p.step(st(what, how, risk=risk)), rec)

    def test_the_sorting(self):
        for what, is_, ask in (("write a list of what is in shop into list.txt", "go on", []), ("move all pictures into 2024", "go on", []), ("delete the file notes.txt", "go on", []), ("install the program ffmpeg with winget", "ask him", ["install"]),
                               ("send the letter to the bank", "ask him", ["send"]), ("write the letter without sending it", "go on", []), ("write a text about how to install ffmpeg", "go on", []), ("stop the program that holds the port", "ask him", ["stop"]),
                               ("restart the computer", "ask him", ["power"]), ("empty the recycle bin", "ask him", ["forever"]), ("buy the domain x.org", "ask him", ["spend"]), ("set the key in the registry", "ask him", ["registry"]), ("change C:/Windows/win.ini", "ask him", None),
                               ("install the package requests with pip", "ask him", ["packages"]), ("deinstalliere das Programm foo", "ask him", ["install"]), ("run git push", "ask him", ["send"])):
            got = self.judge(what)
            self.assertEqual(got["is"], is_, f"{what}: {got}")
            if ask is not None:
                self.assertEqual(got["ask"], ask, what)

    def test_his_settings_count(self):
        self.assertEqual(self.judge("delete the file notes.txt", **{"do.delete": "ask"})["ask"], ["delete"])
        self.assertEqual(self.judge("install the program x", **{"do.install": "yes"})["is"], "go on")
        self.assertEqual(self.judge("send it", **{"do.send": "yes"})["is"], "ask him")                          # what leaves the PC is always his word
        self.assertEqual(self.judge("change notes.txt", **{"important.lock": str(self.root / "notes.txt")})["is"], "never")
        self.assertEqual(self.judge("read notes.txt", **{"important.lock": str(self.root / "notes.txt")})["is"], "go on")
        self.assertEqual(self.judge("do that", no=["do that"])["is"], "never")

    def test_other_pieces_ask_themselves(self):
        self.assertEqual(self.judge("install and send everything", "code")["is"], "go on")


class Asking(Plans):
    def test_once_with_the_plan(self):
        """He sees what needs his yes, says yes once, and nobody asks again."""
        m = says(steps={"steps": [st("make a list"), st("install the program zorp9"), st("send the list to maria")], "unknown": []})
        seen = []
        real = self.fakes["use_tool"]
        self.fakes["use_tool"] = lambda a, s: (seen.append([g["acts"] for g in s.job.d.get("granted") or []]), real(a, s))[1]
        out = self.go(m, "make a list, install zorp9 and send the list to maria")
        self.assertEqual((out["is"], len(self.told)), ("done", 1))
        self.assertIn("I need your yes for:\n- step 2: it installs or removes a program\n- step 3: something leaves this PC", self.told[0])
        self.assertEqual(seen, [[], [["install"]], [["send"]]])                    # the yes is there while its own step runs, and only then
        self.assertEqual(self.last.d["granted"], [])

    def test_a_small_plan_still_asks(self):
        m = says(steps={"steps": [st("install the program zorp9")], "unknown": []})
        out = self.go(m, "get zorp9", show="big", user=["no"])
        self.assertEqual((out["is"], out["said_no"], self.did, len(self.told)), ("impossible", True, [], 1))
        self.assertNotIn("My plan", self.told[0])

    def test_only_some_of_it(self):
        m = says(steps={"steps": [st("install the program zorp9"), st("restart the computer"), st("tidy up")], "unknown": []})
        out = self.go(m, "g", show=False, user=["yes, but only step 1"])
        self.assertEqual((out["is"], self.states()), ("partly", ["done", "failed", "done"]))

    def test_steps_that_come_later_are_looked_at_too(self):
        m = says(steps={"steps": [st("make a list")], "unknown": []}, more=[{"all_there": False, "missing": [st("install the program zorp9")]}, {"all_there": True, "missing": []}])
        out = self.go(m, "make a list and install zorp9", user=lambda q, c: "yes")
        self.assertEqual((out["is"], len(self.told)), ("done", 2))
        self.assertIn("step 2, install the program zorp9: it installs", self.told[1])

    def test_a_step_said_anew_needs_a_new_yes(self):
        self.fakes["use_tool"] = lambda a, s: {"is": "impossible", "why": "x"} if "zorp9" in a["why"] else {"is": "done", "result": "", "tool": "t", "inputs": {}}
        m = says(steps={"steps": [st("install the program zorp9")], "unknown": []}, trouble={"way": "other way", "what": "restart the computer", "how": "do", "seen_by": "", "why": ""})
        self.go(m, "get zorp9")
        self.assertIn("restart the computer: it shuts down", self.told[1])

    def test_a_locked_file_is_not_begun(self):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent": {"important.lock": str(self.root / "notes.txt")}}
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))
        out = self.go(says(steps={"steps": [st("change the milk in notes.txt")], "unknown": []}))
        self.assertEqual((out["is"], self.did), ("impossible", []))
        self.assertIn("locked by you", self.told[0])

    def test_a_small_plan_inside_has_the_yes_of_its_step(self):
        m = says(steps=lambda q: {"steps": [st("install the program zorp9"), st("restart the computer")], "unknown": []} if "only this part" in q else {"steps": [st("the big part", "plan")], "unknown": []})
        self.go(m, "g")
        self.assertEqual(len(self.told), 2)                                        # the outer step asked for nothing, so its own steps ask, both at once
        self.assertIn("- step 1", self.told[1])
        self.assertIn("- step 2", self.told[1])

    def test_buying(self):
        """Asked for when it is bought, with what and how much; a price nobody saw is not made up."""
        m = says(steps={"steps": [st("what does toner cost at tonershop?", "find out"), st("order the cheapest toner", needs=[1])], "unknown": []}, price=[{"thing": "T200", "price": "99 euros"}, {"thing": "T200 black", "price": "17.50 euros"}])
        self.fakes["find_out"] = lambda a, s: {"is": "done", "text": "T100 24.90 euros, T200 black 17.50 euros"}
        seen = []
        self.fakes["use_tool"] = lambda a, s: (seen.append(list(s.job.d["granted"])), {"is": "done", "result": "", "tool": "t", "inputs": {}})[1]
        out = self.go(m, "order the cheapest toner")
        self.assertEqual((out["is"], len(self.told)), ("done", 2))
        self.assertIn("T200 black, 17.50 euros", self.told[1])
        self.assertIn("costs money: I ask you before I buy", self.told[0])
        self.assertNotIn("I need your yes", self.told[0])
        self.assertEqual(seen[0][0]["acts"], ["spend"])


class Seam(Plans):
    """USE A TOOL with the lines of PATCH: what a yes opens, and what it does not."""
    def setUp(self):
        super().setUp()
        del self.fakes["use_tool"]
        module, before = patched(), e.load
        mock.patch.object(e, "load", lambda name, use=None: module if name == "use_tool@v2" else before(name, use)).start()

    def call(self, command, acts=(), what="the step", user="no", tool="run_command", **settings):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent": settings}
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))
        (self.top / "job.json").unlink(missing_ok=True)
        self.told, ran = [], []
        job = self.job(user=lambda q, c: (self.told.append(q), user)[1])
        job.box.execute = lambda name, args: ran.append((name, args)) or "fine"
        job.d["granted"] = [{"acts": list(acts), "what": what, "until": 1, "depth": 0}] if acts else []
        self.last = job
        out = e.run(job, "use_tool@v2", {"tool": tool, "inputs": {"command": command} if tool == "run_command" else {"path": command}, "why": what, "tries": 0, "ask": False})
        return out["is"], len(self.told), len(ran)

    def test_a_yes_is_not_asked_twice(self):
        self.assertEqual(self.call("winget install ffmpeg"), ("impossible", 1, 0))
        self.assertEqual(self.call("winget install ffmpeg", ["install"]), ("done", 0, 1))
        self.assertEqual(self.call("echo hello", ["install"]), ("done", 0, 1))

    def test_more_than_he_said_yes_to(self):
        self.assertEqual(self.call("winget install ffmpeg; Remove-Item notes.txt", ["install"]), ("impossible", 1, 0))
        self.assertIn("this call does more: it deletes files", self.told[0])
        self.assertEqual(self.call("winget install ffmpeg; git push", ["install"]), ("impossible", 1, 0))
        self.assertEqual(self.call("notes.txt", ["install"], tool="delete"), ("impossible", 1, 0))
        self.assertEqual(self.call("notes.txt", tool="delete"), ("done", 0, 1))                       # without a yes to something else his settings count, as before

    def test_what_is_locked_stays_shut(self):
        self.assertEqual(self.call("notes.txt", ["delete"], tool="delete", **{"important.lock": str(self.root / "notes.txt")}), ("impossible", 0, 0))
        self.assertEqual(self.call("taskkill /IM llama-server.exe", ["stop"]), ("impossible", 0, 0))
        self.assertNotIsInstance(self.access.opt, tools.Once)

    def test_one_yes_buys_once(self):
        self.assertEqual(self.call("tonershop order T200", ["spend"], "order toner T200 black, 17.50 euros"), ("done", 0, 1))
        self.assertEqual(self.last.d["granted"][0]["acts"], [])
        self.assertEqual(self.call("tonershop order T300", ["spend"], "order toner T200 black, 17.50 euros"), ("impossible", 1, 0))
        self.assertIn("t300", self.told[0].lower())
        self.assertEqual(self.call("tonershop order T200"), ("impossible", 1, 0))                     # nobody asked for the money before
        self.assertEqual(self.call("tonershop list", ["spend"], "order toner"), ("done", 0, 1))
        self.assertEqual(self.last.d["granted"][0]["acts"], ["spend"])

    def test_the_settings_stay_what_they_are(self):
        self.call("winget install x", ["install"])
        self.assertEqual(self.access.opt("do.install"), "no")


if __name__ == "__main__":
    unittest.main()
