"""A small stand-in for pytest: what most simple tests take from it (raises, approx, fixtures, marks, skip, monkeypatch, capsys), with nothing but Python itself.
Only small_tests.py puts it in place of pytest, only inside its own run, and only where the real one is not installed. Whatever is not here raises Needs, and that test counts as "not run", never as failed or passed.
It runs in the project's Python, which can be older than the app's (3.8 on): nothing newer in here."""
import collections
import importlib
import inspect
import math
import re

from .small_patch import MonkeyPatch  # noqa: F401

ITSELF = "needs pytest itself"
asked = []                                            # what was wanted and is not here: small_tests.py looks after each test, also when the test swallowed the error


class Needs(AttributeError):
    """This needs more than the stand-in has."""

    def __init__(self, what):
        why = what if "need" in what or "not in" in what else "%s %s" % (what, ITSELF) if " " in what else "%s (%s)" % (ITSELF, what)
        asked.append(why)
        super().__init__(why)


class Outcome(BaseException):
    """Like in pytest no Exception, so that "except Exception" in a test does not swallow it."""


class Skipped(Outcome):
    pass


class Failed(Outcome):
    pass


class XFailed(Outcome):
    pass


def _says(kind):
    def say(reason="", allow_module_level=False, pytrace=True, msg=None):
        raise kind(reason or msg or "")
    say.Exception = kind
    return say


skip, fail, xfail = _says(Skipped), _says(Failed), _says(XFailed)


def importorskip(name, minversion=None, reason=None, exc_type=ImportError):
    if minversion:
        raise Needs("importorskip with a version")
    try:
        return importlib.import_module(name)
    except exc_type:
        raise Skipped(reason or "could not import %s" % name) from None


# ---------- raises ----------
class ExceptionInfo:
    value = None

    type = property(lambda self: type(self.value))
    tb = property(lambda self: self.value.__traceback__)

    def match(self, pattern):
        if not re.search(pattern, str(self.value)):
            raise AssertionError("Regex pattern did not match.\n  Expected regex: %r\n  Actual message: %r" % (pattern, str(self.value)))
        return True

    def __getattr__(self, name):
        raise AttributeError(name) if name.startswith("__") else Needs("ExceptionInfo." + name)


class _Raises:
    def __init__(self, expected, match):
        self.expected, self.pattern, self.info = expected, match, ExceptionInfo()

    def __enter__(self):
        return self.info

    def __exit__(self, kind, value, tb):
        if kind is None:
            raise Failed("DID NOT RAISE %s" % (self.expected,))
        if not issubclass(kind, self.expected):
            return False
        self.info.value = value
        if self.pattern is not None:
            self.info.match(self.pattern)
        return True


def raises(expected=None, *args, match=None, **more):
    if expected is None or more and not args or "check" in more:
        raise Needs("raises with more than a type and match")
    for one in expected if isinstance(expected, tuple) else (expected,):
        if not (isinstance(one, type) and issubclass(one, BaseException)):
            raise TypeError("raises: %r is no kind of exception" % (one,))
    if args:
        with _Raises(expected, None) as info:
            args[0](*args[1:], **more)
        return info
    return _Raises(expected, match)


# ---------- approx ----------
class approx:
    __hash__ = None
    __array_ufunc__ = None                            # numpy leaves the comparing to this side
    __array_priority__ = 100

    def __init__(self, expected, rel=None, abs=None, nan_ok=False):
        if hasattr(expected, "__array__"):
            raise Needs("approx with arrays")
        self.expected, self.rel, self.abs, self.nan_ok = expected, rel, abs, nan_ok

    def _near(self, got, want):
        if isinstance(want, (list, tuple, dict, set)):
            raise TypeError("approx does not look into lists inside of lists")
        if hasattr(got, "__array__") and getattr(got, "shape", ()):
            raise Needs("approx with arrays")
        if got == want:
            return True
        if isinstance(want, bool) or isinstance(got, bool) or not all(hasattr(x, "__abs__") and hasattr(x, "__sub__") for x in (got, want)):
            return False
        if _nan(want) or _nan(got):
            return self.nan_ok and _nan(want) and _nan(got)
        if math.isinf(abs(want)) or math.isinf(abs(got)):
            return False
        kind = type(want) if type(want).__name__ == "Decimal" else float
        wide = kind(str(self.abs)) if self.abs is not None else kind("1e-12")
        if self.rel is not None or self.abs is None:
            wide = max(wide, kind(str(1e-6 if self.rel is None else self.rel)) * abs(want))
        return abs(want - got) <= wide

    def __eq__(self, got):
        want = self.expected
        if isinstance(want, dict):
            return isinstance(got, dict) and set(got) == set(want) and all(self._near(got[k], want[k]) for k in want)
        if isinstance(want, (list, tuple)):
            if hasattr(got, "__array__"):
                raise Needs("approx with arrays")
            return isinstance(got, (list, tuple)) and len(got) == len(want) and all(map(self._near, got, want))
        return self._near(got, want)

    def __ne__(self, got):
        return not self == got

    def __repr__(self):
        return "approx(%r)" % (self.expected,)


def _nan(x):
    return x != x


# ---------- marks and fixtures ----------
class Mark:
    def __init__(self, name, args=(), kwargs=None):
        self.name, self.args, self.kwargs = name, args, kwargs or {}

    def __call__(self, *args, **kwargs):
        if len(args) == 1 and not kwargs and (inspect.isfunction(args[0]) or inspect.isclass(args[0])):
            args[0].pytestmark = [*marks(args[0]), self]
            return args[0]
        return Mark(self.name, self.args + args, {**self.kwargs, **kwargs})


def marks(thing):
    found = getattr(thing, "pytestmark", [])
    return list(found) if isinstance(found, (list, tuple)) else [found]


class _Marks:
    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return Mark(name)


mark = _Marks()
Param = collections.namedtuple("Param", "values marks id")


def param(*values, marks=(), id=None):
    return Param(values, list(marks) if isinstance(marks, (list, tuple)) else [marks], id)


class Fixture:
    """Not to be called: like in pytest that is a mistake of the test."""

    def __init__(self, work, scope="function", autouse=False, name=None, params=None):
        self.work, self.scope, self.autouse, self.params, self.name = work, scope, autouse, params, name or work.__name__

    def __call__(self, *args, **kwargs):
        raise Failed('Fixture "%s" called directly' % self.name)


def fixture(work=None, scope="function", params=None, autouse=False, ids=None, name=None):
    make = lambda f: Fixture(f, scope, autouse, name, params)      # noqa: E731
    return make(work) if work is not None else make


# ---------- names that stand in type hints (MonkeyPatch is one too) ----------
Captured = collections.namedtuple("CaptureResult", "out err")


class _Type:
    """Names that stand in type hints."""

    def __class_getitem__(cls, item):
        return cls


CaptureFixture = type("CaptureFixture", (_Type,), {})
FixtureRequest, LogCaptureFixture, TempPathFactory, Config, Item, Parser, Session, Metafunc, Pytester = (type(n, (_Type,), {}) for n in ("FixtureRequest", "LogCaptureFixture", "TempPathFactory", "Config", "Item", "Parser", "Session", "Metafunc", "Pytester"))


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    raise Needs("pytest." + name)
