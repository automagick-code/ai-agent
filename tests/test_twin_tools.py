"""Tools of the agent that do the same: not made a second time, joined with his click (core/tool_twins.py)."""
import os
import unittest

from core import appdb, cards, options, project_tools, projects, tool_twins
from core.policy import NotRun
from tests.test_desk_run import World
from tests.test_learn import Base

RUNNER = "import subprocess, sys\n# runs all\nresult = subprocess.run([sys.executable, '-m', 'unittest', 'discover'])\nsys.exit(result.returncode)\n"


class Reading(unittest.TestCase):
    def test_only_a_test_run(self):
        for text in ("python -m unittest discover -s tests", "cd app && python -m pytest -q {file}", "npm test", "cargo test", "python run_all_tests.py", "python tests/test_shop.py", "echo go; pytest", "dotnet test {project}", ".venv/Scripts/python -m pytest -x"):
            self.assertTrue(tool_twins.only_tests(text), text)
        for text in ("python -m pytest --cov=app", "pytest --junitxml=a.xml", "python main.py", "python -m unittest; python build.py", "npm run test:e2e", "python contest.py", "pytest > out.txt", "python latest.py", "echo hi", ""):
            self.assertFalse(tool_twins.only_tests(text), text)
        self.assertTrue(tool_twins.only_tests_code(RUNNER))
        self.assertFalse(tool_twins.only_tests_code(RUNNER + "open('report.txt', 'w').write('x')\n"))
        self.assertFalse(tool_twins.only_tests_code("print('hi')\n"))


@unittest.skipIf(os.name == "nt", "these commands are written for Linux")
class Making(Base):
    def setUp(self):
        super().setUp()
        appdb.open_db(self.base)
        self.id = projects.find_or_make("work", str(self.root))
        self.desk.project = lambda: self.id
        self.desk.said = lambda: ["Please make tools for this"]

    def make(self, **args):
        with self.assertRaises(NotRun) as seen:
            self.desk.gate("tool", {"op": "make", "about": "x", **args})
        return str(seen.exception)

    def test_a_test_tool_is_not_made_and_its_command_is_kept(self):
        said = self.make(name="run_my_tests", command="python run_tests.py", value={"cwd": "app"})
        self.assertIn('the tool run does that already: what "tests"', said)
        self.assertEqual(project_tools.tests_of(self.base, self.id), {"command": "python run_tests.py", "cwd": "app"})
        self.assertEqual(project_tools.of(self.base, self.id), {})            # it is no tool
        self.assertEqual(project_tools.all_tests(self.base, {self.id: "work"})[0]["name"], "work")
        project_tools.put_tests(self.base, self.id, "")
        self.assertEqual(project_tools.all_tests(self.base, {self.id: "work"}), [])
        self.assertIn("would only run tests", self.make(name="tt2", code=RUNNER))
        self.assertIn("would only run tests", self.make(name="tt3", command="pytest {file}", test={"file": "a"}))
        self.assertEqual(project_tools.tests_of(self.base, self.id), {})      # with a blank it is no command

    def test_the_same_under_another_name(self):
        cards.save("smaller", "recipe", {"about": "x", "command": "magick '{in}' {out}"}, "made", "", status="kept")
        self.assertIn("smaller does exactly this already", self.make(name="shrink", command="magick  {source} {target}"))
        self.desk.gate("tool", {"op": "make", "name": "bigger", "about": "x", "command": "echo {in} {out}", "test": {"in": "a", "out": "b"}})
        self.desk.gate("tool", {"op": "make", "name": "smaller", "about": "better", "command": "echo '{in}' {out}", "test": {"in": "a", "out": "b"}})


class Joining(Base):
    def rows(self):
        return [r for r in cards.every() if r["kind"] in ("recipe", "script")]

    def groups(self, **states):
        return tool_twins.groups(self.base, options.Options({"agent": states}), cards.every(), cards.rates(), {1: "Shop"})

    def test_six_test_tools_become_one_and_come_back(self):
        for n in range(6):
            cards.save(f"tests_{n}", "recipe", {"about": "x", "command": "npm test" if n % 2 else "python -m pytest -q"}, "made", "", project_id=n % 3 or None, status="kept")
            for _ in range(3):
                cards.note_call(f"tests_{n}", {}, n == 2, "x", None, "c")
        cards.save("other", "recipe", {"about": "x", "command": "echo hi"}, "made", "", status="kept")
        [group] = self.groups()
        self.assertEqual((group["tests"], len(group["ids"]), group["keep"]), (True, 6, "tests_2"))
        self.assertNotEqual(self.groups(**{"tool.tests_2": "off"})[0]["keep"], "tests_2")
        self.assertIn("tests_2 stays", tool_twins.join(self.base, group["ids"]))
        self.assertEqual([r["name"] for r in self.rows()], ["other", "tests_2"])
        self.assertEqual(self.groups(), [])
        with self.assertRaises(ValueError):
            tool_twins.join(self.base, group["ids"])
        [one] = tool_twins.joined(cards.every())
        self.assertEqual(len(one["gone"]), 5)
        cards.save("tests_0", "recipe", {"about": "new", "command": "echo new"}, "made", "", status="kept")      # that name is taken now
        said = tool_twins.apart(one["id"])
        self.assertIn("Not back, because there is a new tool of that name: tests_0", said)
        self.assertEqual((len(self.rows()), tool_twins.joined(cards.every())[0]["gone"]), (7, ["tests_0"]))

    def test_the_same_in_two_projects_counts_everywhere_then(self):
        for project in (1, 2):
            cards.save("small", "recipe", {"about": "x", "command": "magick {a} {b}"}, "made", "", project_id=project, status="kept")
        [group] = self.groups()
        self.assertEqual(group["names"], ["small (every project)", "small (Shop)"])
        tool_twins.join(self.base, group["ids"])
        self.assertEqual([r["project_id"] for r in self.rows()], [None])
        tool_twins.apart(self.rows()[0]["id"])
        self.assertEqual(sorted(r["project_id"] for r in self.rows()), [1, 2])


@unittest.skipIf(os.name == "nt", "these commands are written for Linux")
class Running(World):
    def test_the_kept_command_runs_the_tests(self):
        project_tools.put_tests(self.runner.base, 1, "python check.py all")
        self.assertIn("discover -s tests", self.desk().run("tests").command)      # the app finds them itself
        (self.root / "run_tests.py").write_text("print('my own way')\n")
        project_tools.put_tests(self.runner.base, 1, "python run_tests.py")
        self.assertIn("my own way", self.desk().run("tests"))
        self.assertIn("-p test_shipping.py", self.desk().run("tests", "test_shipping").command)


if __name__ == "__main__":
    unittest.main()
