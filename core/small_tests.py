"""Runs simple pytest tests where pytest is not installed (his word 12-30: "if it just gives up instead of writing tests"). The names the tests import come from small_pytest.py (and small_patch.py); small_collect.py finds and loads, small_fixtures.py holds the fixtures, small_say.py what is said.
A test that needs more than is here is "cannot": it counts neither as passed nor as failed. runtests.py takes run(); the command desk starts it alone: python small_tests.py FOLDER [-p FILE] [-k NAME], and it prints like unittest.
Runs in the project's Python (3.8 on), nothing but Python itself."""
import contextlib
import inspect
import os
import shutil
import sys
import time
import unittest

if not __package__:                                   # started alone: the files beside this one, without the app's folder on the path of the tests, where its names could stand in the way of theirs
    import types
    sys.modules.setdefault("_symphony", types.ModuleType("_symphony")).__path__ = [os.path.dirname(os.path.abspath(__file__))]
    __package__ = "_symphony"
from . import small_collect as collect, small_fixtures as fixtures, small_pytest as small, small_say as say  # noqa: E402


class Runner(fixtures.Fixtures, say.Classes):
    def __init__(self, top, start, one="", name=""):
        super().__init__()
        self.top, self.start, self.only, self.name = os.path.abspath(top), os.path.abspath(start), one, name
        self.done, self.failed, self.cannot, self.skipped = {}, {}, {}, 0
        self.conf, self.out, self.last, self.strict = {}, None, "", False

    # ---------- all of them ----------
    def run(self):
        paths, more, self.strict = collect.settings(self.top, self.start)
        sys.path[:0] = [p for p in paths if p not in sys.path]
        for what in more:
            self.cannot["(settings: %s)" % what] = small.ITSELF
        sys.modules["pytest"] = small
        try:
            for path in collect.files(self.start, self.only):
                self.file(path)
        finally:
            self.close("session")
            if self.temp:
                shutil.rmtree(self.temp, ignore_errors=True)
        return {"ran": len(self.done), "failed": self.failed, "cannot": self.cannot, "skipped": self.skipped, "small": True}

    def file(self, path):
        key = os.path.relpath(path, self.top).replace(os.sep, "/")
        with self.caught():
            try:
                confs = self.conftests(path)
                sys.modules.pop("conftest", None)
                if confs:
                    sys.modules["conftest"] = confs[-1]
                module = collect.load(path)
                why = next(filter(None, ("%s uses %s" % (os.path.basename(m.__file__), collect.hooks(m)) if collect.hooks(m) else "" for m in [*confs, module])), "")
                if why:
                    raise small.Needs(why + ", which " + small.ITSELF)
            except BaseException as exc:
                return self.count(key, exc, inside=path)
            small.asked.clear()
        table = {}
        for one in confs:
            self.gather(table, vars(one))
        up, down = (module.__dict__.pop(a, None) or getattr(module, b, None) for a, b in (("setUpModule", "setup_module"), ("tearDownModule", "teardown_module")))      # popped: unittest would run them once for each class
        self.around(table, " module", "module", up, down, lambda item: module)
        self.around(table, " function", "function", getattr(module, "setup_function", None), getattr(module, "teardown_function", None), lambda item: item["func"], lambda item: item["cls"] is None)
        self.gather(table, vars(module))
        for name, thing in list(vars(module).items()):
            if inspect.isfunction(thing) and name.startswith("test"):
                self.function(key + "::" + name, thing, None, table, small.marks(module))
            elif inspect.isclass(thing):
                self.group(key + "::" + name, thing, table, small.marks(module))
        self.close("module")

    def conftests(self, path):
        """Every conftest.py from the top down to the file."""
        folders, at = [], os.path.dirname(path)
        while True:
            folders.insert(0, at)
            if os.path.normcase(at) == os.path.normcase(self.top) or at == os.path.dirname(at):
                break
            at = os.path.dirname(at)
        out = []
        for file in (os.path.join(f, "conftest.py") for f in folders):
            if os.path.isfile(file):
                if file not in self.conf:
                    sys.modules.pop("conftest", None)
                    self.conf[file] = collect.load(file)
                out.append(self.conf[file])
        return out

    # ---------- one test ----------
    def group(self, key, cls, table, marks):
        if getattr(cls, "__test__", True) is False:
            return None
        if issubclass(cls, unittest.TestCase):
            return self.unittest(key, cls, table, [*small.marks(cls), *marks])
        if not cls.__name__.startswith("Test") or cls.__init__ is not object.__init__ or cls.__new__ is not object.__new__:
            return None
        outer = any(d.cls is not None or n.startswith(" of class") for n, ds in table.items() for d in ds if d.fix.autouse)
        table = {n: list(d) for n, d in table.items()}
        there = {n: v for c in reversed(cls.__mro__) for n, v in vars(c).items()}
        for name, scope in (("class", "class"), ("method", "function")):
            up, down = (inspect.getattr_static(cls, w + name, None) for w in ("setup_", "teardown_"))
            self.around(table, " of class " + name, scope, up and "setup_" + name, down and "teardown_" + name, (lambda item: (cls, cls)) if scope == "class" else lambda item: (item["self"], getattr(item["self"], item["func"].__name__, item["func"])))
        self.gather(table, there, cls)
        for name, thing in there.items():
            work = thing.__func__ if isinstance(thing, (staticmethod, classmethod)) else thing
            if outer and inspect.isfunction(work) and name.startswith("test"):
                self.count(key + "::" + name, small.Needs("a class in a class with a setup around it " + small.ITSELF))
            elif inspect.isfunction(work) and name.startswith("test"):
                self.function(key + "::" + name, work, cls, table, [*small.marks(cls), *marks], name, not isinstance(thing, staticmethod))
            elif inspect.isclass(thing):
                self.group(key + "::" + name, thing, table, [*small.marks(cls), *marks])
        return self.close("class")

    def function(self, key, work, cls, table, marks, name="", bound=False):
        marks = [*small.marks(work), *marks]
        if self.name and self.name not in say.dotted(key):
            return
        try:
            if inspect.iscoroutinefunction(work) or inspect.isasyncgenfunction(work):
                raise small.Needs("an async test needs a plugin of pytest")
            if inspect.isgeneratorfunction(work):
                raise small.Needs("a test with yield")
            wants, all_ = collect.arguments(work, bound), collect.cases(marks, small)
            for n in {n for _i, given, _m in all_ for n in given}:
                if n not in wants and n not in table:
                    raise small.Failed("the test has no argument %r, but parametrize gives it one" % n)
        except BaseException as exc:
            return self.count(key, exc)
        if not all_:
            self.skipped += 1
        for id_, given, more in all_:
            item = {"func": work, "cls": cls, "self": None, "given": dict(given), "table": table}
            self.one(key + id_, item, name, wants, [*more, *marks])

    def one(self, key, item, name, wants, marks):
        small.asked.clear()
        self.last, expected, wrong = key, None, None
        with self.caught():
            try:
                expected = self.look(marks, item["func"].__globals__)
                item["self"] = item["cls"]() if item["cls"] else None
                table = item["table"]
                first = [n for n in table if any(d.fix.autouse for d in table[n])]
                for n in [*sorted(first, key=lambda n: -fixtures.RANK.get(str(table[n][-1].fix.scope), 0)), *(a for m in marks if m.name == "usefixtures" for a in m.args)]:
                    self.value(n, item)
                put = {n: self.value(n, item) for n in wants}
                got = (getattr(item["self"], name) if item["cls"] else item["func"])(**put)
                if inspect.iscoroutine(got):
                    got.close()
                    raise small.Needs("an async test needs a plugin of pytest")
            except BaseException as exc:
                wrong = exc
            if expected and not isinstance(wrong, (small.Skipped, small.Needs)) and not small.asked:
                kinds = expected.kwargs.get("raises")
                if wrong is None and expected.kwargs.get("strict", self.strict):
                    wrong = small.Failed("[XPASS(strict)] " + str(expected.kwargs.get("reason", "")))
                elif wrong is not None and (kinds is None or isinstance(wrong, kinds)):
                    wrong = None
            self.count(key, wrong)
            self.close("function")

    def look(self, marks, names):
        """Is it to be left out? The mark xfail that counts, or None."""
        for m in marks:
            if m.name in collect.MARKS or m.name == "filterwarnings":
                raise small.Needs("needs " + collect.MARKS[m.name] if m.name in collect.MARKS else "mark.filterwarnings")
        for m in marks:
            if m.name == "skip" or m.name == "skipif" and _true(m, names):
                raise small.Skipped(str(m.kwargs.get("reason", "")))
        found = next((m for m in marks if m.name == "xfail" and _true(m, names)), None)
        if found and found.kwargs.get("run", True) is False:
            raise small.Skipped("xfail, not run")
        return found

    # ---------- what came out ----------
    def count(self, key, exc, inside=""):
        """exc None = it passed. inside: a whole file that did not load."""
        why = small.asked[0] if small.asked else str(exc) if isinstance(exc, small.Needs) else ""
        if not why and isinstance(exc, ImportError):
            why = say.missing("%s: %s" % (type(exc).__name__, exc), self.top)
        small.asked.clear()
        if key in self.cannot and not inside:         # it only failed to clean up behind it
            return
        if why:
            for one in ["%s::%s" % (key, n) for n in collect.names_in(inside)] if inside and not self.name else [key]:
                self.done.pop(one, None)
                self.failed.pop(one, None)
                self.cannot[one] = why
        elif isinstance(exc, (small.Skipped, unittest.SkipTest)):
            self.skipped += 1
        else:
            self.done[key] = 1
            if exc is not None and not isinstance(exc, small.XFailed):
                printed = self.out[0].getvalue().strip()[-600:] if self.out else ""
                self.failed.setdefault(key, (say.trace(exc) + ("\nPrinted:\n" + printed if printed else ""))[-2500:])

    @contextlib.contextmanager
    def caught(self):
        """What the tests print."""
        if self.out:
            yield
            return
        was, self.out = (sys.stdout, sys.stderr), (fixtures.Text(), fixtures.Text())
        sys.stdout, sys.stderr = self.out
        try:
            yield
        finally:
            (sys.stdout, sys.stderr), self.out = was, None


def _true(m, names):
    """skipif and xfail: with several conditions one that holds is enough; none at all: it counts."""
    said = [*m.args, *([m.kwargs["condition"]] if "condition" in m.kwargs else [])]
    import platform
    return not said or any(eval(c, {"os": os, "sys": sys, "platform": platform, **names}) if isinstance(c, str) else c for c in said)      # noqa: S307  the project's own test says so, as in pytest


if __name__ == "__main__":
    ARGS, NAMED, BEGUN = sys.argv[1:], {}, time.monotonic()
    for sign in ("-p", "-k"):
        if sign in ARGS:
            AT = ARGS.index(sign)
            NAMED[sign] = ARGS[AT + 1]
            del ARGS[AT:AT + 2]
    sys.argv, sys.path[0] = sys.argv[:1], os.getcwd()
    GOT = Runner(os.getcwd(), ARGS[0] if ARGS else ".", NAMED.get("-p", ""), NAMED.get("-k", "")).run()
    print(say.printed(GOT, time.monotonic() - BEGUN))
    sys.exit(1 if GOT["failed"] else 0 if GOT["ran"] else 5)
