"""For small_tests.py: finds the test files of a project and loads them the way pytest does, and reads what stands on a test (marks, cases, arguments). Runs in the project's Python (3.8 on), nothing but Python itself."""
import ast
import importlib
import importlib.util
import inspect
import itertools
import os
import re
import sys
import textwrap
from importlib.machinery import SourceFileLoader
from unittest import mock

SKIP = {"venv", "env", "node_modules", "build", "dist", "site-packages", "__pycache__"}
PLUGIN = {"mocker": "pytest-mock", "benchmark": "pytest-benchmark", "db": "pytest-django", "django_db_setup": "pytest-django", "event_loop": "pytest-asyncio", "aiohttp_client": "pytest-aiohttp", "httpx_mock": "pytest-httpx",
          "requests_mock": "requests-mock", "respx_mock": "respx", "freezer": "pytest-freezer", "qtbot": "pytest-qt", "snapshot": "a snapshot plugin", "faker": "Faker", "httpserver": "pytest-httpserver", "page": "pytest-playwright"}
MARKS = {"asyncio": "pytest-asyncio", "anyio": "anyio", "trio": "pytest-trio", "django_db": "pytest-django", "vcr": "pytest-recording", "flaky": "a plugin that tries again", "freeze_time": "pytest-freezer", "respx": "respx"}


# ---------- the files ----------
def files(start, one=""):
    """As pytest finds them: test_*.py and *_test.py, in every folder below."""
    out = []
    for folder, below, names in os.walk(start):
        below[:] = sorted(d for d in below if not d.startswith(".") and d not in SKIP and not d.endswith(".egg-info") and not os.path.isfile(os.path.join(folder, d, "pyvenv.cfg")))
        out += [os.path.join(folder, n) for n in sorted(names) if re.match(r"test_.*\.py$|.*_test\.py$", n) and one in ("", n)]
    return out


def settings(top, start):
    """(folders for imports, what of the project's own pytest settings this runner does not follow, xfail counts strictly)"""
    folder = os.path.abspath(start)
    while True:
        for name, part in (("pytest.ini", r"pytest"), (".pytest.ini", r"pytest"), ("pyproject.toml", r"tool\.pytest(?:\.ini_options)?"), ("tox.ini", r"pytest"), ("setup.cfg", r"tool:pytest")):
            try:
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                    m = re.search(r"^\[%s\]\s*\n(.*?)(?=^\[[^\n\"']+\]\s*$|\Z)" % part, f.read(), re.M | re.S)
            except OSError:
                continue
            if m:
                text = re.sub(r"^\s*[#;].*\n", "", m[1], flags=re.M)
                path = re.search(r"^pythonpath\s*=\s*(\[[^\]]*\]|[^\n]*(?:\n[ \t]+[^\n]+)*)", text, re.M)
                more = re.findall(r"^(python_files|python_classes|python_functions|usefixtures)\s*=", text, re.M) + re.findall(r"--doctest-modules|--doctest-glob", text)
                return [os.path.normpath(os.path.join(folder, p)) for p in (re.findall(r"[\"']([^\"']+)[\"']", path[1]) or path[1].split() if path else [])], more, bool(re.search(r"^xfail_strict\s*=\s*[\"']?(?:true|1|yes|on)", text, re.M | re.I))
        if os.path.normcase(folder) == os.path.normcase(os.path.abspath(top)) or folder == os.path.dirname(folder):
            return [], [], False
        folder = os.path.dirname(folder)


def names_in(path):
    """The tests of a file that can not be loaded: read, not run."""
    out = []
    try:
        with open(path, "rb") as f:
            body = ast.parse(f.read()).body
    except (OSError, SyntaxError, ValueError):
        return out
    for x in body:
        if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name.startswith("test"):
            out.append(x.name)
        elif isinstance(x, ast.ClassDef):
            out += ["%s::%s" % (x.name, y.name) for y in x.body if isinstance(y, (ast.FunctionDef, ast.AsyncFunctionDef)) and y.name.startswith("test")]
    return out


# ---------- loading ----------
class _Explain(ast.NodeTransformer):
    """assert a == b says what a and b were, as pytest does."""

    def visit_Assert(self, node):
        t = node.test
        if node.msg or not isinstance(t, ast.Compare) or len(t.ops) != 1:
            return node
        put = lambda name, value: ast.Assign([ast.Name(name, ast.Store())], value)      # noqa: E731
        get = lambda name: ast.Name(name, ast.Load())      # noqa: E731
        new = [put("@left", t.left), put("@right", t.comparators[0]), ast.Assert(ast.Compare(get("@left"), t.ops, [get("@right")]), ast.Call(get("@said"), [get("@left"), get("@right")], []))]
        return [ast.fix_missing_locations(ast.copy_location(x, node)) for x in new]


def _said(left, right):
    short = lambda x: (lambda t: t if len(t) < 600 else t[:400] + " ... " + t[-150:])(repr(x))      # noqa: E731
    return "\n  left:  %s\n  right: %s" % (short(left), short(right))


class _Loader(SourceFileLoader):
    def get_code(self, fullname):                     # never from or into a saved pyc: this code is another one than Python's own
        path = self.get_filename(fullname)
        return compile(_Explain().visit(ast.parse(self.get_data(path), path)), path, "exec", dont_inherit=True)

    def exec_module(self, module):
        module.__dict__["@said"] = _said
        super().exec_module(module)


def load(path):
    """The module of a file. The folder above its package comes first on the path."""
    folder, name = os.path.dirname(path), os.path.basename(path)[:-3]
    while os.path.isfile(os.path.join(folder, "__init__.py")) and folder != os.path.dirname(folder):
        folder, name = os.path.dirname(folder), os.path.basename(folder) + "." + name
    if folder not in sys.path:
        sys.path.insert(0, folder)
    there = sys.modules.get(name)
    if there is not None and os.path.normcase(os.path.abspath(getattr(there, "__file__", None) or "?")) == os.path.normcase(os.path.abspath(path)):
        return there
    if "." in name:
        importlib.import_module(name.rpartition(".")[0])
    spec = importlib.util.spec_from_file_location(name, path, loader=_Loader(name, path))
    module = sys.modules[name] = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def hooks(module):
    """What in a conftest.py or test file only pytest itself can follow, "" = nothing."""
    for name, thing in vars(module).items():
        if name in ("pytest_plugins", "collect_ignore", "collect_ignore_glob"):
            return name
        if name.startswith("pytest_") and inspect.isfunction(thing) and not (name == "pytest_configure" and _only_marks(thing)):
            return name
    return ""


def _only_marks(work):
    """pytest_configure that only makes the names of marks known changes nothing."""
    try:
        body = ast.parse(textwrap.dedent(inspect.getsource(work))).body[0].body
    except (OSError, SyntaxError, IndexError):
        return False
    return all(isinstance(x, ast.Pass) or isinstance(x, ast.Expr) and (isinstance(x.value, ast.Constant) or getattr(getattr(x.value, "func", None), "attr", "") == "addinivalue_line") for x in body)


# ---------- what stands on a test ----------
def arguments(work, bound=False):
    """The names of the fixtures it wants."""
    names = [p.name for p in inspect.signature(work).parameters.values() if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY, p.POSITIONAL_ONLY)]
    free = {p.name for p in inspect.signature(work).parameters.values() if p.default is not p.empty}
    names = names[1:] if bound else names
    given = sum(1 for p in getattr(work, "patchings", []) if not p.attribute_name and p.new is mock.DEFAULT)      # @mock.patch puts these in itself
    return [n for n in names[given:] if n not in free]


def cases(marks, small):
    """[(id, {argument: value}, marks)] from its parametrize marks; one empty case when there are none."""
    out = [([], {}, [])]
    for m in [m for m in marks if m.name == "parametrize"]:
        out = [(a + [i], {**b, **v}, c + more) for a, b, c in out for i, v, more in _values(small, *m.args, **m.kwargs)]
    return [("[%s]" % "-".join(i) if i else "", v, m) for i, v, m in out]


def _values(small, argnames, argvalues, indirect=False, ids=None, scope=None):
    if indirect:
        raise small.Needs("parametrize with indirect")
    many = not isinstance(argnames, str) or "," in argnames
    names = [n.strip() for n in argnames.split(",") if n.strip()] if isinstance(argnames, str) else list(argnames)
    many = many and (len(names) != 1 or not isinstance(argnames, str))
    rows, given = [], list(ids) if ids is not None and not callable(ids) else None
    for at, row in enumerate(argvalues):
        row = row if isinstance(row, small.Param) else small.Param(tuple(row) if many else (row,), [], None)
        if len(row.values) != len(names):
            raise ValueError("parametrize: %d names and %d values in %r" % (len(names), len(row.values), row.values))
        said = row.id or (given[at] if given and at < len(given) else None)
        rows.append([str(said) if said is not None else "-".join(_id(n, v, at, ids) for n, v in zip(names, row.values)), dict(zip(names, row.values)), row.marks])
    seen = [r[0] for r in rows]
    counts = {i: itertools.count() for i in seen if seen.count(i) > 1}
    for r in rows:
        r[0] += str(next(counts[r[0]])) if r[0] in counts else ""
    return rows


def _id(name, value, at, ids):
    said = ids(value) if callable(ids) else None
    if said is not None:
        return str(said)
    if value is None or isinstance(value, (str, int, float, complex, bool)):
        return str(value).encode("unicode_escape").decode("ascii")
    return value.__name__ if isinstance(getattr(value, "__name__", None), str) else "%s%d" % (name, at)
