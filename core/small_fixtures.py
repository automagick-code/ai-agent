"""For small_tests.py: the fixtures of the tests that run without pytest, how long each lives, and the few built-in ones. Runs in the project's Python (3.8 on), nothing but Python itself."""
import contextlib
import inspect
import io
import os
import pathlib
import re
import tempfile

from . import small_collect as collect, small_pytest as small

RANK = {"function": 0, "class": 1, "module": 2, "session": 4}
OWN = ("tmp_path", "monkeypatch", "capsys")
REAL = {"request", "tmp_path_factory", "tmpdir", "tmpdir_factory", "caplog", "capfd", "capsysbinary", "capfdbinary", "capteesys", "recwarn", "pytestconfig", "cache", "doctest_namespace", "record_property", "record_testsuite_property", "record_xml_attribute", "testdir", "pytester", "subtests"}


class Def:
    """One fixture, and where it stands. cls: the class it was written in."""

    def __init__(self, fix, cls=None):
        self.fix, self.cls = fix, cls


class Fixtures:
    """Half of the runner. kept: the values that still live, ends: how they end; both by how long."""

    def __init__(self):
        self.kept, self.ends = {n: {} for n in RANK}, {n: [] for n in RANK}
        self.temp = None

    def gather(self, table, there, cls=None):
        for thing in list(there.values()):
            if isinstance(thing, small.Fixture):
                table.setdefault(thing.name, []).append(Def(thing, cls))

    def around(self, table, name, scope, up, down, on, when=lambda item: True):
        """setup_... and teardown_... are fixtures nobody has to ask for."""
        if not up and not down:
            return

        def work(item):
            if up and when(item):
                _call(up, on(item))
            yield
            if down and when(item):
                _call(down, on(item))
        table.setdefault(name, []).append(Def(small.Fixture(work, scope, True, name)))

    def value(self, name, item, rank=0, level=-1):
        if name in item["given"]:
            return item["given"][name]
        rows = item["table"].get(name) or []
        if len(rows) < -level:
            return self.built_in(name, item, rank)
        d = rows[level]
        if not isinstance(d.fix.scope, str) or d.fix.scope not in RANK:
            raise small.Needs("a fixture with the scope %s" % (d.fix.scope if isinstance(d.fix.scope, str) else "of a function"))
        mine = RANK[d.fix.scope]
        if mine < rank:
            raise small.Failed("ScopeMismatch: the fixture %s (%s) is wanted by one that lives longer" % (name, d.fix.scope))
        kept = self.kept[d.fix.scope]
        if id(d) not in kept:
            try:
                kept[id(d)] = (self.make(d, name, item, mine, level), None)
            except BaseException as exc:
                kept[id(d)] = (None, exc)
        got, wrong = kept[id(d)]
        if wrong is not None:
            raise wrong
        return got

    def make(self, d, name, item, rank, level):
        if d.fix.params is not None:
            raise small.Needs("a fixture with params")
        work = d.fix.work
        if name.startswith(" "):
            put = {"item": item}
        else:
            put = {a: self.value(a, item, rank, level - 1 if a == name else -1) for a in collect.arguments(work, d.cls is not None)}
        if inspect.iscoroutinefunction(work) or inspect.isasyncgenfunction(work):
            raise small.Needs("an async fixture needs a plugin of pytest")
        if d.cls is not None:
            work = work.__get__(item["self"] if rank == 0 else d.cls())
        if not inspect.isgeneratorfunction(d.fix.work):
            return work(**put)
        going = work(**put)
        got = next(going)

        def end():
            for _more in going:
                raise small.Failed('the fixture "%s" has more than one yield' % name)
        self.ends[d.fix.scope].append(end)
        return got

    def built_in(self, name, item, rank):
        if name not in OWN:
            why = "" if name in REAL else "needs " + collect.PLUGIN[name] if name in collect.PLUGIN else "its fixture %s is not in the project's files" % name
            raise small.Needs(why or "the fixture " + name + " " + small.ITSELF)
        if rank:
            raise small.Failed("ScopeMismatch: %s lives for one test only" % name)
        if name not in item["given"]:
            if name == "tmp_path":
                self.temp = self.temp or os.path.realpath(tempfile.mkdtemp(prefix="tests_"))
                got = pathlib.Path(tempfile.mkdtemp(prefix=re.sub(r"\W", "_", item["func"].__name__)[:30] + "_", dir=self.temp))
            elif name == "monkeypatch":
                got = small.MonkeyPatch()
                self.ends["function"].append(got.undo)
            else:
                got = Capsys(self)
            item["given"][name] = got
        return item["given"][name]

    def close(self, scope):
        """What lives that long ends now, the newest first."""
        while self.ends[scope]:
            try:
                with self.caught() if self.out is None else contextlib.nullcontext():
                    self.ends[scope].pop()()
            except BaseException as exc:
                self.count(self.last, exc)
        self.kept[scope].clear()


class Text(io.TextIOWrapper):
    def __init__(self):
        super().__init__(io.BytesIO(), encoding="utf-8", newline="", write_through=True)

    def getvalue(self):
        return self.buffer.getvalue().decode("utf-8", "replace").replace("\r\n", "\n")

    def take(self):
        text = self.getvalue()
        self.seek(0)
        self.truncate()
        return text


class Capsys:
    def __init__(self, runner):
        self.runner = runner

    def readouterr(self):
        return small.Captured(*(o.take() for o in self.runner.out))

    @contextlib.contextmanager
    def disabled(self):
        yield


def _call(work, on):
    """setup_module() and setup_module(module), setup_method(self) and setup_method(self, method). work: a function, or the name of a method; then on is (the object, what is given)."""
    if isinstance(work, str):
        thing, given = on
        work = getattr(thing, work)
        on = given
        if inspect.isclass(thing):                    # a classmethod has the class already
            return work()
    return work(on) if [p for p in inspect.signature(work).parameters.values() if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)] else work()
