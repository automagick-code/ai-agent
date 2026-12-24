"""CODING, the tests of a project: the app runs them one by one and knows of each whether it passes, what it says and which values were there when it stopped.
And: the check that has proved a change becomes a test of the project, without a question to the model."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..code.names import is_test
from . import checks, finders
from .codeput import _tree, add, with_import
from .codeview import code_files
from .codework import full, python, run, text_of

RUN = r'''"""Runs the Python tests of the project in the current folder one by one and writes what came out: {name: {ok, said, values, file, line}}. Written by the app; the project is not changed."""
import importlib.util
import inspect
import json
import linecache
import os
import re
import sys
import threading
import time
import traceback
import types
import unittest

OUT, WANTED, ROOT = sys.argv[1], [w.replace("\\", "/") for w in sys.argv[2:]], os.path.abspath(os.getcwd())
SKIP = {"__pycache__", "node_modules", "venv", ".venv", "site-packages"}
MOST = 60                                             # seconds for one test
sys.dont_write_bytecode = True
rows, now = {}, {"name": "", "since": 0.0}


def write():
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)


def ours(file):
    file = os.path.abspath(file)
    return file.startswith(ROOT + os.sep) and "site-packages" not in file


def near(file):
    return os.path.relpath(file, ROOT).replace("\\", "/")


def short(value):
    try:
        text = repr(value)
    except Exception:
        return "?"
    return text if len(text) < 200 else text[:200] + "..."


def failed(name, kind, exc, tb):
    """What it says, where it stops in his own files, and the values there."""
    frames, spot = [], None
    while tb:
        frames.append((tb.tb_frame, tb.tb_lineno))
        tb = tb.tb_next
    mine = [(f, n) for f, n in frames if ours(f.f_code.co_filename)]
    said = [f'File "{near(f.f_code.co_filename)}", line {n}, in {f.f_code.co_name}\n    {linecache.getline(f.f_code.co_filename, n).strip()}' for f, n in mine[-6:]]
    said.append("".join(traceback.format_exception_only(kind, exc)).strip()[:3000])
    row = {"ok": False, "said": "\n".join(said), "values": "", "file": "", "line": 0}
    if mine:
        spot, line = mine[-1]
        row.update(file=near(spot.f_code.co_filename), line=line)
        row["values"] = f"in {spot.f_code.co_name}: " + ", ".join(f"{k} = {short(v)}" for k, v in list(spot.f_locals.items())[:14] if not k.startswith("__") and k != "self" and not isinstance(v, (types.ModuleType, types.FunctionType, type)))
    rows[name] = row


class Result(unittest.TestResult):
    file = ""

    def named(self, test):
        words = str(test.id()).split(".")
        return self.file + "::" + ".".join(words[-2:] if len(words) > 1 else words)

    def startTest(self, test):
        super().startTest(test)
        now.update(name=self.named(test), since=time.monotonic())

    def stopTest(self, test):
        super().stopTest(test)
        now.update(name="")
        write()

    def addSuccess(self, test):
        rows.setdefault(self.named(test), {"ok": True})

    def addError(self, test, err):
        name = self.named(test) if hasattr(test, "_testMethodName") else self.file + "::" + str(test.id())
        failed(name, *err)

    def addFailure(self, test, err):
        failed(self.named(test), *err)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            failed(self.named(test), *err)
            rows[self.named(test)]["said"] = f"with {subtest.params!r}:\n" + rows[self.named(test)]["said"]


def watch():
    while True:
        time.sleep(1)
        name = now["name"]
        if name and time.monotonic() - now["since"] > MOST:
            frame = sys._current_frames().get(threading.main_thread().ident)
            stack = [f for f in traceback.extract_stack(frame) if ours(f.filename)][-5:]
            rows[name] = {"ok": False, "said": "\n".join([*(f'File "{near(f.filename)}", line {f.lineno}, in {f.name}\n    {f.line}' for f in stack), f"it never ends (stopped after {MOST} seconds)"]), "values": "", "file": near(stack[-1].filename) if stack else "", "line": stack[-1].lineno if stack else 0}
            write()
            os._exit(3)


def pytest_does(file):
    """Tests in the way of pytest, when that is here."""
    try:
        import pytest
    except ImportError:
        return False

    class Hear:
        def pytest_runtest_logreport(self, report):
            name = file + "::" + ".".join(report.nodeid.split("::")[1:]).split("[")[0]
            if report.failed:
                text = report.longreprtext
                spots = [m for m in re.findall(r"^([^\s:]+\.py):(\d+): ", text, re.M)]
                rows[name] = {"ok": False, "said": text[-3000:], "values": "", "file": spots[-1][0].replace("\\", "/") if spots else "", "line": int(spots[-1][1]) if spots else 0}
            elif report.when == "call" and report.passed:
                rows.setdefault(name, {"ok": True})
    pytest.main(["-q", "-p", "no:cacheprovider", file], plugins=[Hear()])
    write()
    return True


def load(file):
    path = os.path.join(ROOT, file)
    parts, up = [os.path.splitext(os.path.basename(path))[0]], os.path.dirname(path)
    sys.path[:0] = [p for p in (up,) if p not in sys.path]
    while os.path.isfile(os.path.join(up, "__init__.py")) and up != ROOT:
        parts.insert(0, os.path.basename(up))
        up = os.path.dirname(up)
    sys.path[:0] = [p for p in (up,) if p not in sys.path]
    name = ".".join(parts)
    if len(parts) > 1:
        return importlib.import_module(name)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


files = []
for folder, dirs, names in os.walk(ROOT):
    dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
    files += [near(os.path.join(folder, n)) for n in sorted(names) if re.fullmatch(r"test_\w+\.py|\w+_test\.py|tests?\.py", n)]
files = [f for f in files if not WANTED or f in WANTED]
sys.argv = ["tests"]
sys.path[:] = [ROOT, *[p for p in sys.path if p and p != ROOT and os.path.abspath(p) != os.path.dirname(os.path.abspath(__file__))]]
threading.Thread(target=watch, daemon=True).start()
for file in files:
    with open(os.path.join(ROOT, file), encoding="utf-8", errors="replace") as f:
        text = f.read()
    if re.search(r"^\s*(?:import|from) pytest\b", text, re.M) and pytest_does(file):
        continue
    now.update(name=file + "::(the file)", since=time.monotonic())
    try:
        module = load(file)
    except BaseException as exc:                      # also a sys.exit in there
        failed(file + "::(the file)", type(exc), exc, exc.__traceback__)
        continue
    finally:
        now.update(name="")
    result = Result()
    result.file = file
    unittest.defaultTestLoader.loadTestsFromModule(module).run(result)
    for name, run in list(vars(module).items()):
        if not name.startswith("test") or not inspect.isfunction(run) or run.__module__ != module.__name__:
            continue
        key = f"{file}::{name}"
        if inspect.signature(run).parameters:         # it wants something from pytest, which is not here: nobody can say
            continue
        now.update(name=key, since=time.monotonic())
        try:
            run()
            rows[key] = {"ok": True}
        except BaseException as exc:
            failed(key, type(exc), exc, exc.__traceback__)
        now.update(name="")
write()
bad = [n for n, r in rows.items() if not r["ok"]]
print(f"{len(rows)} tests, {len(bad)} fail" + (": " + ", ".join(bad[:20]) if bad else ""))
sys.exit(1 if bad else 0)
'''


def run_all(s, files=()) -> dict:
    """{name: {ok, said, values, file, line}} of the project's Python tests, one by one. {} = there are none; "" as a name = the run itself broke."""
    if not files and not any(is_test(n) and n.endswith(".py") for n in [*finders.files(s.job), *s.d["now"]]):
        return {}
    script = checks.script(s.job, RUN, s.job.box.place)
    out, got = script.with_suffix(".json"), {}              # always the same line, so he is asked once when his settings ask
    out.unlink(missing_ok=True)
    line = f'{python(s.job.root)} "{script}" "{out}" ' + " ".join(f'"{f}"' for f in files)

    def fetch() -> None:
        try:
            got.update(json.loads(out.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        out.unlink(missing_ok=True)
    state, said, _need = run(s, {"says": "the project's tests", "how": "command", "command": line.strip(), "path": "", "has": ""}, fetch, 900)
    return got or ({"": {"ok": False, "said": said}} if state != "right" else {})


# ---------- a test for it, out of the check that has proved itself ----------
def test_from_check(s, check: dict) -> tuple[str, str] | None:
    """(file, its new text): the check that failed before and passes now, kept as a test in the way the project writes them."""
    all_ = [n for n in code_files(s) if is_test(n) and n.endswith(".py")]
    if not all_ or check.get("how") not in ("python", "command"):
        return None
    code = (check.get("command") or "").strip()
    if check["how"] == "command":
        m = re.fullmatch(r"python3?\s+([\w./\\-]+\.py)((?:\s+[\w./=:-]+|\s+\"[^\"$]*\")*)", code)
        if not m:
            return None
        parts = [m[1].replace("\\", "/"), *re.findall(r"\"([^\"]*)\"|([\w./=:-]+)", m[2])]
        parts = [p if isinstance(p, str) else p[0] or p[1] for p in parts]
        has = f"assert {check['has']!r} in done.stdout + done.stderr, done.stdout + done.stderr" if check.get("has") else "assert done.returncode == 0, done.stderr"
        code = f"import subprocess\nimport sys\ndone = subprocess.run([sys.executable, *{parts!r}], capture_output=True, text=True)\n{has}"
    tree = _tree(code)
    if tree is None or re.search(r"^\s*from \S+ import \*|sys\.exit|\bexit\(|__file__", code, re.M) or str(s.job.root) in code or len(code) > 4000:
        return None
    title = "_".join(re.findall(r"[a-z0-9]+", (check.get("says") or s.args["goal"]).lower())[:7]) or "it_works"
    changed = [Path(n).stem for n in s.d["now"]]
    home = next((n for n in all_ if any(re.search(rf"\b(?:import|from)\b[^\n]*\b{re.escape(c)}\b", text_of(s, n)) for c in changed)), None)
    plain = all(re.search(r"^def test_", text_of(s, n), re.M) and "TestCase" not in text_of(s, n) for n in all_)
    old = text_of(s, home) if home else ""
    name = title
    while f"def test_{name}(" in old:
        name += "_2"
    says = " ".join(str(check.get("says") or "").replace("\\", "/").replace('"', "'").split())[:150]
    lines = [*([f'"""{says}"""'] if says else []), *code.split("\n")]
    if plain:
        new, needs = "\n".join([f"def test_{name}():", *("    " + x if x.strip() else "" for x in lines)]), []
    else:
        new, needs = "\n".join([f"class {''.join(x.title() for x in name.split('_')[:5])}Test(unittest.TestCase):", f"    def test_{name}(self):", *("        " + x if x.strip() else "" for x in lines)]), ["import unittest"]
    if any('"""' in x or "'''" in x for x in code.split("\n")):       # moving it would change the text inside
        return None
    try:
        if home:
            return home, with_import(add(home, old, new), needs)
        folder = Path(all_[0]).parent.as_posix()
        file = f"test_{(changed or ['it'])[0]}.py"
        file = file if folder == "." else f"{folder}/{file}"
        if full(s, file).exists():
            file = file[:-3] + "_2.py"
        return (file, "\n".join([*needs, "", "", new, ""]).lstrip("\n")) if not full(s, file).exists() else None
    except ValueError:
        return None
