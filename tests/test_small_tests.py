"""Tests written for pytest where pytest is not installed (core/small_tests.py), what the model and he are told when some can not run (core/unrun.py), and the offer to install it (core/pytest_offer.py). Every project here has a Python of its own without pytest."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import checks, desk_build, pytest_offer, unrun
from tests.test_checks import BAD, GOOD, InTheApp as Chat

SIMPLE = '''
import os
import pytest
from calc import add

seen = []

def setup_module():
    seen.append("module")

def test_add():
    assert add(1, 2) == 3 and seen == ["module"]

def test_wrong():
    assert add(1, 2) == 4

@pytest.mark.parametrize("a, b, want", [(1, 2, 3), pytest.param(1, 1, 3, id="odd")])
def test_many(a, b, want):
    assert add(a, b) == want

@pytest.mark.skip(reason="later")
def test_later():
    assert False

@pytest.mark.skipif("os.name == 'nothing'", reason="x")
def test_here():
    pass

@pytest.mark.xfail
def test_known():
    assert False

@pytest.mark.xfail(strict=True)
def test_known_but_passes():
    pass

def test_said():
    pytest.skip("not now")

def test_fails():
    pytest.fail("no good")

def test_raises():
    with pytest.raises(ValueError, match="^no .*5$") as e:
        raise ValueError("no 5")
    assert e.value.args == ("no 5",)

def test_raises_nothing():
    with pytest.raises(ValueError):
        pass

def test_near():
    assert 0.1 + 0.2 == pytest.approx(0.3) and [1.1] != pytest.approx([1]) and {"a": 1.05} == pytest.approx({"a": 1}, abs=0.1)

class TestShop:
    def setup_method(self):
        self.box = []

    @pytest.fixture
    def full(self):
        self.box.append(1)
        yield self.box
        seen.append("emptied")

    def test_full(self, full):
        assert full == [1]

    def test_empty(self):
        assert self.box == [] and "emptied" in seen
'''
FIXTURES = '''
import os, sys

def test_all(tmp_path, monkeypatch, capsys, shop, twice):
    (tmp_path / "a").write_text("x")
    monkeypatch.setenv("SHOP", "1")
    monkeypatch.setattr("os.path.exists", lambda p: "pretend")
    print("hello")
    assert (os.path.exists(1), capsys.readouterr().out, shop, twice) == ("pretend", "hello\\n", ["open"], 4)

def test_put_back(shop):
    assert os.path.exists("/") is True and "SHOP" not in os.environ and shop == ["open"] and os.environ["AUTO"] == "1"
'''
CONFTEST = '''
import pytest

@pytest.fixture(scope="session")
def shop():
    return ["open"]

@pytest.fixture
def two():
    return 2

@pytest.fixture
def twice(two):
    return two * 2

@pytest.fixture(autouse=True)
def auto(monkeypatch):
    monkeypatch.setenv("AUTO", "1")
'''
MORE = '''
import pytest

def test_fine():
    pass

async def test_async():
    pass

def test_log(caplog):
    pass

def test_warns():
    with pytest.warns(UserWarning):
        pass

def test_hidden():
    try:
        pytest.deprecated_call()
    except Exception:
        pass

def test_mock(mocker):
    pass
'''


def python_without(folder: Path) -> None:
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(folder / ".venv")], check=True)


class Alone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        python_without(cls.root)
        (cls.root / "calc.py").write_text(GOOD, encoding="utf-8")

    def go(self, **files):
        with tempfile.TemporaryDirectory(dir=self.root, prefix="tests_") as folder:
            for name, text in files.items():
                (Path(folder) / f"{name}.py").write_text(text, encoding="utf-8")
            got = checks.run_tests(self.root, Path(folder))
        self.assertNotIn("none", got)
        short = lambda d: {k.partition("::")[2] or Path(k).name: v for k, v in d.items()}      # noqa: E731
        return got["ran"], short(got["failed"]), short(got.get("cannot") or {})

    def test_what_simple_tests_take(self):
        ran, failed, cannot = self.go(test_a=SIMPLE)
        self.assertEqual(sorted(failed), ["test_fails", "test_known_but_passes", "test_many[odd]", "test_raises_nothing", "test_wrong"])
        self.assertEqual((ran, cannot), (13, {}))
        self.assertRegex(failed["test_wrong"], r"left:  3\s+right: 4")
        self.assertNotIn("small_tests", failed["test_wrong"])

    def test_fixtures(self):
        self.assertEqual(self.go(conftest=CONFTEST, test_a=FIXTURES), (2, {}, {}))

    def test_what_it_can_not_is_neither_failed_nor_passed(self):
        ran, failed, cannot = self.go(test_a=MORE)
        self.assertEqual((ran, failed, sorted(cannot)), (1, {}, ["test_async", "test_hidden", "test_log", "test_mock", "test_warns"]))
        self.assertIn("pytest-mock", cannot["test_mock"])
        for conftest in ("def pytest_addoption(parser): pass\n", "pytest_plugins = ['x']\n"):
            self.assertEqual(self.go(conftest=conftest, test_a="def test_a(): pass\n")[::2], (0, {"test_a": mock.ANY}))
        ran, failed, cannot = self.go(conftest="def pytest_configure(config):\n    config.addinivalue_line('markers', 'slow: x')\n", test_a="def test_a(): pass\n")
        self.assertEqual((ran, cannot), (1, {}))

    def test_a_package_that_is_not_here(self):
        ran, failed, cannot = self.go(test_a="import numpy_x\ndef test_a(): pass\ndef test_b(): pass\n", test_b="def test_c(): assert 0\n", test_c="def test_d(:\n")
        self.assertEqual((ran, sorted(failed), sorted(cannot)), (2, ["test_c", "test_c.py"], ["test_a", "test_b"]))
        self.assertIn("the package numpy_x", cannot["test_a"])
        ran, failed, cannot = self.go(test_u="import unittest, numpy_x\nclass T(unittest.TestCase):\n    def test_a(self): pass\n")
        self.assertEqual((ran, failed, list(cannot)), (0, {}, ["test_u"]))

    def test_unittest_among_them(self):
        text = ("import unittest, pytest\ndef test_f(): pass\nclass A(unittest.TestCase):\n    def setUp(self): self.a = 1\n    def test_ok(self):\n        with pytest.raises(KeyError): {}[1]\n"
                "    def test_no(self): self.assertEqual(self.a, 2)\n    @unittest.skip('x')\n    def test_sk(self): pass\n")
        ran, failed, cannot = self.go(test_a=text)
        self.assertEqual((ran, list(failed), cannot), (3, ["A::test_no"], {}))

    def test_from_the_command_desk(self):
        (self.root / "test_calc.py").write_text(SIMPLE, encoding="utf-8")
        self.addCleanup((self.root / "test_calc.py").unlink)
        built = desk_build.tests(self.root, "test_calc.py::test_wrong")
        said = subprocess.run(built.words, cwd=built.cwd, capture_output=True, text=True)
        self.assertEqual((said.returncode, "Ran 1 test in" in said.stdout, "FAIL: test_wrong (test_calc.test_wrong)" in said.stdout), (1, True, True), said.stderr)


class Told(Chat):
    """The change of the chat in tests/test_checks.py, with tests for pytest."""

    def setUp(self):
        super().setUp()
        python_without(self.root)
        (self.root / "tests" / "test_calc.py").write_text("from calc import add\n\ndef test_add():\n    assert add(1, 2) == 3\n" + MORE.replace("def test_mock(mocker):\n    pass\n", ""), encoding="utf-8")
        pip = mock.patch.object(pytest_offer, "_python", return_value=(0, "pip 25"))
        self.python = pip.start()
        self.addCleanup(pip.stop)

    def lines(self, events):
        return [e for e in events if e["type"] == "checked"]

    def test_told_once_and_the_reply_ends(self):
        sent, events = self.reply([self.write(GOOD + "# one\n"), None, self.write(GOOD + "# two\n"), None])
        told = [m["content"] for m in sent[-1] if m["role"] == "user" and "could NOT run" in m["content"]]
        self.assertEqual((len(sent), len(told)), (4, 1))
        self.assertIn("test_log", told[0])
        self.assertIn("another way", told[0])
        self.assertEqual(self.lines(events)[0]["detail"], "2 of 2 tests pass; 3 need pytest itself; 1 needs a plugin of pytest")

    def test_broken_ones_and_those_that_could_not_run_together(self):
        sent, _events = self.reply([self.write(BAD), None, self.write(GOOD), None])
        self.assertIn("1 test(s)", sent[2][-1]["content"])
        self.assertIn("could NOT run", sent[2][-1]["content"])
        self.assertEqual(len(sent), 4)

    def test_one_offer_for_a_project_and_no_is_kept(self):
        _sent, events = self.reply([self.write(GOOD + "# one\n"), None])
        offer = self.lines(events)[0]["offer"]
        self.assertEqual((offer["home"], offer["own"]), (str(self.root), True))
        _sent, events = self.reply([self.write(GOOD + "# two\n"), None])
        self.assertNotIn("offer", self.lines(events)[0])
        pytest_offer.no(self.base, self.root)
        self.assertEqual([x["is"] for x in pytest_offer.view(self.base, self.root)], ["no"])

    def test_it_is_put_only_where_it_was_shown(self):
        with self.assertRaises(ValueError):           # never offered
            pytest_offer.install(self.base, str(self.root), pytest_offer.where(self.root)["python"])
        at = pytest_offer.due(self.base, self.root)
        self.python.reset_mock()
        with self.assertRaises(ValueError):
            pytest_offer.install(self.base, str(self.root), "/another/python")
        self.python.assert_not_called()
        pytest_offer.install(self.base, str(self.root), at["python"])
        self.assertEqual(self.python.call_args[0], (at["python"], "-m", "pip", "install", "--no-input", "--disable-pip-version-check", "pytest"))
        self.python.return_value = (1, "error\nno network")
        with self.assertRaisesRegex(ValueError, "no network"):
            pytest_offer.install(self.base, str(self.root), at["python"])

    def test_no_offer_where_nothing_can_be_installed(self):
        self.python.return_value = (1, "No module named pip")
        self.assertIsNone(pytest_offer.due(self.base, self.root))

    def test_tests_that_hang_before_the_change_are_told_too(self):
        with mock.patch.object(checks, "run_tests", return_value={"none": "the tests were still running after 240 seconds"}):
            sent, events = self.reply([self.write(GOOD + "# one\n"), None])
        self.assertIn("still running", sent[-1][-1]["content"])
        self.assertEqual((len(sent), len(self.lines(events))), (3, 1))

    def test_the_program_wants_a_package_now(self):
        """The tests ran before the change: that one is broken, not "could not run"."""
        sent, _events = self.reply([self.write("import numpy_x\n" + GOOD), None, self.write(GOOD), None])
        self.assertIn("fail now", sent[2][-1]["content"])
        self.assertIn("numpy_x", sent[2][-1]["content"])


for name in [n for n in dir(Chat) if n.startswith("test_")]:      # those run in their own file
    setattr(Told, name, None)


class Words(unittest.TestCase):
    def test_lost(self):
        first, why = {"ran": 2, "failed": {}, "cannot": {"tests/test_b.py": "needs the package z, which is not installed"}}, "needs the package calc, which is not installed"
        now = {"cannot": {"tests/test_a.py::test_x": why, "tests/test_b.py::test_y": why, "tests/test_new.py::test_z": why.replace("calc", "numpy")}}
        self.assertEqual(list(unrun.lost(first, now, [Path("tests/test_new.py")])), ["tests/test_a.py::test_x"])
        self.assertEqual(unrun.said({"a": why, "b": "needs pytest itself (pytest.warns)", "c": "the fixture caplog needs pytest itself"}), "2 need pytest itself; 1 needs the package calc")


if __name__ == "__main__":
    unittest.main()
