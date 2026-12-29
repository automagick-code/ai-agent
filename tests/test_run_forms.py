"""How a command runs right: kept, used before the command, forgotten again; for one project or everywhere (core/run_forms.py, core/ways_desk.py, core/learn.py)."""
import os
import time
import unittest
from pathlib import Path

from core import cards, learn, run_forms, ways_desk
from core.desk_sort import NOT_ALLOWED
from tests.test_desk_run import NO, Fake, World

USAGE = "exit code 2\nusage: frob\nerror: unrecognized arguments"


class Reading(unittest.TestCase):
    def form(self, text, **env):
        return run_forms.Form(text, Path("/work"), env)

    def test_what_it_is_about(self):
        for text, thing in (("python scripts/report.py x", "file:report"), ("python -m scripts.report", "file:report"), ("cd a; .venv\\Scripts\\python.exe b\\report.py", "file:report"), ("& 'C:/x y/git.exe' push", "program:git"), ("python -m pytest -q", "tests"), ("pytest", "tests"),
                            ("$env:A='1'; python main.py 2>&1 | Select-Object -Last 5", "file:main"), ("A=1 frob x", "program:frob"), ("python -c \"print(1)\"", ""), ("frob a; frob b", ""), ("frob a > b.txt", ""), ("./build.ps1", "file:build")):
            self.assertEqual(self.form(text).thing, thing, text)
        self.assertEqual((self.form("cd a && A=1 python x.py").cwd.as_posix(), self.form("$env:A='1 2'; python x.py").env), (Path("/work/a").resolve().as_posix(), {"A": "1 2"}))

    def test_the_same_wish(self):
        same = lambda a, b: run_forms.same_wish(self.form(a), self.form(b))      # noqa: E731
        for a, b in (("python scripts/report.py x", "python -m scripts.report x"), ("frob --lits a.txt", "frob --list data/a.txt"), ("git puhs origin", "git push origin"), ("python x.py", "cd data; python ../x.py"), ("python x.py", ".venv/bin/python x.py")):
            self.assertTrue(same(a, b), a)
        for a, b in (("frob a.txt", "frob b.txt"), ("winget install x", "winget search x"), ("python a.py", "python b.py"), ("python x.py", "python x.py"), ("frob a", "frob a b"), ("python x.py one", "python x.py two")):
            self.assertFalse(same(a, b), a)

    def test_a_plain_exchange(self):
        plain = lambda a, b: run_forms.plain(self.form(a), self.form(b))      # noqa: E731
        for a, b in (("frob --lits x", "frob --list x"), ("frob -help", "frob --help"), ("python x.py", "cd data; python ../x.py")):
            self.assertTrue(plain(a, b), a)
        for a, b in (("tar -tzf a.gz", "tar -xzf a.gz"), ("frob --json x", "frob x"), ("frob x", "frob --yes x"), ("frob --color x", "frob --no-color x"), ("frob -v", "frob -V")):
            self.assertFalse(plain(a, b), a)


@unittest.skipIf(os.name == "nt", "these commands are written for Linux")
class Kept(World):
    def setUp(self):
        super().setUp()
        ways_desk._open.clear()
        ways_desk._told.clear()

    def all(self):
        return [(r["project_id"], f) for r in cards.every() for f in r["card"].get("fixes") or []]

    def run_(self, command, fake=None, *answers, **more):
        return self.desk(*(answers or [NO]), **({"execute": fake} if fake else {}), **more).run("command", command)

    def test_the_model_found_it_itself(self):
        (self.root / "data/show.py").write_text("print('rows', len(open('../data.json').read()))\n")
        (self.root / "data.json").write_text("{}")
        (self.root / "main.py").write_text("import os\nprint('mode', os.environ['MODE'])\n")
        self.assertFalse(self.run_("python main.py").ok)
        self.assertTrue(self.run_("MODE=fast python main.py").ok)
        [(where, one)] = self.all()
        self.assertEqual((where, one["about"], one["env"], one["failed"][0]["form"]), (1, "file:main", {"MODE": "fast"}, "python main.py"))
        said = self.run_("python main.py")                          # the next time it runs right at once
        self.assertTrue(said.ok and "mode fast" in said, said)
        self.assertIn("The app knew that \"python main.py\" fails in this project", said)
        self.assertEqual(self.all()[0][1]["times"], 2)

    def test_code_changed_in_between_proves_nothing(self):
        self.assertFalse(self.run_("python main.py boom").ok)
        later = time.time() + 5
        os.utime(self.root / "main.py", (later, later))
        self.assertTrue(self.run_("A=1 python main.py say").ok)
        self.assertEqual(self.all(), [])

    def test_a_program_counts_everywhere_and_two_forms_stand_in_one_line(self):
        fake = Fake(said={"frob --lits x": USAGE, "frob --lsit x": USAGE, "frob --list x": "fine"})
        for command in ("frob --lits x", "frob --lsit x", "frob --list x"):
            said = self.run_(command, fake)
        self.assertTrue(said.ok)
        [(where, one)] = self.all()
        self.assertEqual((where, one["whole"], [f["form"] for f in one["failed"]]), (None, "frob --list x", ["frob --lits x", "frob --lsit x"]))
        self.number, fake.ran = 2, []
        for command in ("frob --lits x", "frob --lsit x", "frob --lsit y"):
            self.run_(command, Fake(said=dict(fake.answers["said"], **{"frob --list y": "fine"})) if command.endswith("y") else fake)
        self.assertEqual(fake.ran, ["frob --list x"] * 2)

    def test_another_wish_is_told_not_done(self):
        fake = Fake(said={"frob --json x": USAGE, "frob x": "fine"})
        self.run_("frob --json x", fake)
        self.run_("frob x", fake)
        fake.ran = []
        said = self.run_("frob --json x", fake, strict=True)
        self.assertTrue(said.whole.startswith("NOT RUN: This form is known to fail everywhere"), said.whole)
        self.assertIn("What worked: frob x", said.whole)
        self.assertEqual(fake.ran, [])
        self.run_("frob --json x", fake, strict=True)               # once more: it runs as it stands there
        self.assertEqual(fake.ran[0], "frob --json x")

    def learned(self, **said):
        fake = Fake(said={"frob --lits x": USAGE, "frob --list x": "fine", **said})
        self.run_("frob --lits x", fake)
        self.run_("frob --list x", fake)
        fake.ran = []
        return fake

    def age(self, **more):
        row = next(r for r in cards.every() if r["card"].get("fixes"))
        row["card"]["fixes"][0].update(more)
        cards.quiet(row["id"], row["card"])

    def test_after_some_weeks_it_is_tried_again_and_forgotten(self):
        fake = self.learned()
        self.age(at=time.time() - 31 * 86400)
        self.assertTrue(self.run_("frob --lits x", fake).ok)
        self.assertEqual(fake.ran, ["frob --lits x", "frob --list x"])      # it still fails: the date is new again
        fake.ran = []
        self.run_("frob --lits x", fake)
        self.assertEqual(fake.ran, ["frob --list x"])
        self.age(at=time.time() - 31 * 86400)
        self.run_("frob --lits x", Fake(other="fine"))
        self.assertEqual(self.all(), [])

    def test_the_kept_form_does_not_work_any_more(self):
        self.learned()
        fake = Fake(said={"frob --list x": USAGE, "frob --lits x": "fine"})
        said = self.run_("frob --lits x", fake)
        self.assertEqual((said.ok, said.command, fake.ran), (True, "frob --lits x", ["frob --list x", "frob --lits x"]))
        self.assertEqual(self.all(), [])

    def test_a_missing_file_that_is_there_now(self):
        self.assertTrue(self.run_("python mian.py").ok)
        self.assertEqual(self.all()[0][0], 1)
        (self.root / "mian.py").write_text("print('its own file')\n")
        self.assertIn("its own file", self.run_("python mian.py"))
        self.assertEqual(self.all(), [])

    def test_nothing_is_put_in_that_does_more_and_no_secrets(self):
        fake = Fake(said={"frob --lits x": USAGE, "API_KEY=abc frob --list x": "fine"})
        self.run_("frob --lits x", fake)
        self.run_("API_KEY=abc frob --list x", fake)
        self.assertEqual(self.all(), [])
        cards.save("rm", "program", {"fixes": [{"find": "rm a", "put": "rm -rf b", "whole": "rm -rf b", "plain": True, "about": "program:rm", "at": time.time()}]}, "", "", project_id=1)
        fake = Fake()
        self.run_("rm a", fake)
        self.assertNotIn("rm -rf b", fake.ran)

    def test_the_gate_is_asked_for_the_right_form(self):
        self.learned()
        self.gated = []
        self.run_("frob --lits x", Fake(other="fine"))
        self.assertEqual(self.gated, ["frob --list x"])
        from core.policy import NotRun

        def no(name, args):
            raise NotRun("no")
        fake = Fake()
        self.assertEqual((self.run_("frob --lits x", fake, gate=no).kind, fake.ran), (NOT_ALLOWED, []))

    def test_two_projects_and_his_click(self):
        for number in (1, 2):
            self.number = number
            self.run_("python main.py read orders.csv")
        [(where, one)] = self.all()
        self.assertEqual((where, one["put"]), (None, "data/orders.csv"))
        row = next(r for r in cards.every() if r["card"].get("fixes"))
        seen = learn.listing([row], {2: "Shop"})[0]
        self.assertEqual((seen["state"], seen["home"]), ("every", "Shop"))
        learn.place(row["id"], 0, one["put"], "here")
        self.assertEqual(self.all()[0][0], 2)
        self.number = 1
        self.run_("python main.py read orders.csv")
        self.assertEqual(sorted(w for w, _o in self.all()), [1, 2])      # his word stands: it does not go everywhere by itself
        row = next(r for r in cards.every() if r["project_id"] == 1)
        learn.place(row["id"], 0, one["put"], "off")
        self.assertEqual(learn.known("python main.py read orders.csv", self.root, self.root, 1), [])
        learn.place(row["id"], 0, one["put"], "every")
        self.assertTrue(learn.known("python main.py read orders.csv", self.root, self.root, 9))
        with self.assertRaises(ValueError):
            learn.place(row["id"], 5, "x", "off")

    def test_a_way_with_a_program_that_is_not_here(self):
        fake = Fake(said={"frob x": USAGE})
        said = self.run_("frob x", fake, {"mend": "a corrected command", "command": "nosuchthing frob x", "why": "x"})
        self.assertEqual(fake.ran, ["frob x"])
        self.assertIn("nosuchthing is not on this PC", said)


if __name__ == "__main__":
    unittest.main()
