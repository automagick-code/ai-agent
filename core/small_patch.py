"""For small_tests.py: monkeypatch, what a test changes for its own time and gets put back. Runs in the project's Python (3.8 on), nothing but Python itself."""
import contextlib
import importlib
import inspect
import os
import sys

_GONE = object()


class MonkeyPatch:
    def __init__(self):
        self._back = []

    @classmethod
    @contextlib.contextmanager
    def context(cls):
        one = cls()
        try:
            yield one
        finally:
            one.undo()

    def setattr(self, target, name, value=_GONE, raising=True):
        if isinstance(target, str):
            target, name, value = *_place(target), name if value is _GONE else _wrong()
        old = getattr(target, name, _GONE)
        if raising and old is _GONE:
            raise AttributeError("%r has no attribute %r" % (target, name))
        if inspect.isclass(target):
            old = target.__dict__.get(name, _GONE)
        self._back.append(lambda: setattr(target, name, old) if old is not _GONE else delattr(target, name))
        setattr(target, name, value)

    def delattr(self, target, name=_GONE, raising=True):
        if isinstance(target, str):
            target, name = _place(target)
        if not hasattr(target, name):
            if raising:
                raise AttributeError(name)
            return
        old = target.__dict__.get(name, _GONE) if inspect.isclass(target) else getattr(target, name)
        self._back.append(lambda: old is _GONE or setattr(target, name, old))
        delattr(target, name)

    def setitem(self, there, key, value):
        self._keep(there, key)
        there[key] = value

    def delitem(self, there, key, raising=True):
        if key not in there:
            if raising:
                raise KeyError(key)
            return
        self._keep(there, key)
        del there[key]

    def _keep(self, there, key):
        old = there.get(key, _GONE)
        self._back.append(lambda: there.pop(key, None) if old is _GONE else there.__setitem__(key, old))

    def setenv(self, name, value, prepend=None):
        self.setitem(os.environ, name, str(value) + (prepend + os.environ[name] if prepend and name in os.environ else ""))

    def delenv(self, name, raising=True):
        self.delitem(os.environ, name, raising)

    def syspath_prepend(self, path):
        old = sys.path[:]
        self._back.append(lambda: sys.path.__setitem__(slice(None), old))
        sys.path.insert(0, str(path))
        importlib.invalidate_caches()

    def chdir(self, path):
        old = os.getcwd()
        self._back.append(lambda: os.chdir(old))
        os.chdir(str(path))

    def undo(self):
        while self._back:
            self._back.pop()()


def _wrong():
    raise TypeError("setattr with a name in one text takes only the value beside it")


def _place(path):
    """"os.path.join" -> (os.path, "join")"""
    front, _, name = path.rpartition(".")
    if not front:
        raise TypeError("must be the whole name with its module: %r" % path)
    parts = front.split(".")
    for n in range(len(parts), 0, -1):
        try:
            at = importlib.import_module(".".join(parts[:n]))
        except ModuleNotFoundError:
            continue
        for part in parts[n:]:
            at = getattr(at, part)
        return at, name
    raise ImportError("there is no module %r" % front)
