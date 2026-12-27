"""THE CHECKS OF THE STACK: when a job is closed, the app looks for itself whether it is really done. It chooses the check by what happened; no model is asked, and the worker only sees the real error text.
A check never fails wrongly: whatever the app is not sure of is fine. Which file a job was to make, and the versions of installed tools: stack_check_words.py."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import time
from pathlib import Path

from . import desk_build as build
from . import desk_say as say
from . import desk_sort as sort
from . import new_tests
from .stack_check_words import installed, made_files

CODE = re.compile(r"\.(?:pyw?|[cm]?[jt]sx?|html?|css|vue|svelte|rs|go|java|kt|cs|c|cc|cpp|h|hpp|php|rb|lua|ps1|psm1|bat|cmd|sh|sql)$|(?:^|/)(?:package\.json|pyproject\.toml|setup\.cfg|Cargo\.toml|go\.mod)$", re.I)
TEST = re.compile(r"(?:^|/)(?:tests?|__tests__)/|(?:^|/)(?:test_[^/]*|[^/]*_test|tests|conftest)\.py$|\.(?:test|spec)\.[cm]?[jt]sx?$|_test\.go$", re.I)
CHANGES = {"write_file", "edit_file", "delete", "change_where"}
RUNS = {"run", "run_command", "program", "tool"}
SLOW = re.compile(r"(?:error: )?(?:Stopped after [\d.]+ seconds|stopped: it (?:said nothing|waits))")
ONCE = re.compile(r"^\s*(?:git\s+(?:push|commit|clone|init|merge|rebase|tag|mv|rm)|mkdir|md|mv|move|ren|rename|rm|del|rmdir|rd|cp|copy|New-Item|Remove-Item|Move-Item|Rename-Item)\b", re.I)
TESTING = re.compile(r"\bunittest\b|\bpytest\b|\bnpm (?:run )?test\b|\bnode --test\b")
WORD = "the worker's word"
NONE = "no check"
LATE = "tests took too long"


# ---------- what a test program said ----------
def read(whole: str) -> dict | None:
    """{"count", "part": it stopped before the end, "red": {name: [title, text]}}; None = the app can not read it. A name that ends with .* stands for everything in it (a file or a class that did not even load)."""
    text, red = sort.clean(whole), {}
    m = re.findall(r"^Ran (\d+) tests? in", text, re.M)
    if m:
        if not int(m[-1]):
            return None
        for kind, name, body in sort.BLOCK.findall(text):
            red.setdefault(_unittest_name(name), [f"{kind}: {name}", body])
        end = (re.findall(r"^(?:OK|FAILED)[^\n]*", text, re.M) or [""])[-1]
        return None if not end or end.startswith("FAILED") and not red else {"count": f"Ran {m[-1]} test{'' if m[-1] == '1' else 's'}: {end}", "part": False, "red": red}
    m = re.findall(r"^(?:=+ )?((?:\d+ (?:failed|passed|errors?|skipped|warnings?|deselected|xfailed|xpassed)[, ]*)+) in [\d.]+ ?s", text, re.M)
    if m:
        parts = re.split(r"^_{3,} (.+?) _{3,}$", re.split(r"^=+ (?:short test summary|warnings summary)", text, flags=re.M)[0], flags=re.M)
        bodies = dict(zip(parts[1::2], parts[2::2]))
        for kind, where, more in re.findall(r"^(FAILED|ERROR) (\S+?\.py(?:::[\w.:]+)?)([^\n]*)", text, re.M):
            file, _, inner = where.partition("::")
            name = file.replace("\\", "/").removesuffix(".py").replace("/", ".") + ("." + inner.replace("::", ".") if inner else ".*")
            body = next((b for t, b in bodies.items() if re.sub(r"\[.*", "", t).endswith(inner.replace("::", ".") or file)), more)
            red.setdefault(name, [f"{kind} {where}", body])
        if re.search(r"\b\d+ (?:failed|errors?)\b", m[-1]) and not red:
            return None
        return {"count": m[-1], "part": "Interrupted: " in text, "red": red}
    if re.search(r"^(?:#|\u2139) tests [1-9]", text, re.M):
        for title, body in re.findall(r"^[ \t]*(not ok \d+[^\n]*|\u2716 [^\n]*)\n((?:(?!^\s*(?:not )?ok \d|^\s*[\u2714\u2716#\u2139] ).*\n?)*)", text, re.M):
            name = re.sub(r"\s*\([\d.]+ ?ms\)\s*$|^not ok \d+(?: - )?|^\u2716 ", "", title.strip())
            name = re.sub(r"\s*\([\d.]+ ?ms\)\s*$", "", name).strip()
            if name == "failing tests:" or re.search(r"# (?:TODO|SKIP)\b", name):
                continue
            if len(body) >= len(red.get(f"js:{name}", ["", ""])[1]):
                red[f"js:{name}"] = [re.sub(r"\s*\([\d.]+ ?ms\)\s*$", "", title.strip()), re.sub(r"^\s*duration_ms[^\n]*\n", "", body, flags=re.M)]
        failed = re.search(r"^(?:#|\u2139) fail ([1-9])", text, re.M)
        return None if failed and not red else {"count": " ".join(re.findall(r"^(?:#|\u2139) ((?:tests|pass|fail) \d+)", text, re.M)), "part": False, "red": red}
    return None


def _unittest_name(title: str) -> str:
    """test_a (tests.test_x.T.test_a) [i=1] -> tests.test_x.T.test_a; before Python 3.11 the brackets end with the class."""
    m = re.match(r"(\S+) \(([\w.<>]+)\)", title)
    if not m:
        return title.strip()
    name, where = m[1], m[2]
    if "_FailedTest" in where:
        return f"{name}.*"
    if name in ("setUpClass", "tearDownClass", "setUpModule", "tearDownModule"):
        return f"{where}.*"
    return where if where.endswith("." + name) else f"{where}.{name}"


def _same(a: str, b: str) -> bool:
    return a == b or a.endswith("." + b) or b.endswith("." + a)


def covered(name: str, known) -> bool:
    """Did this one fail before? Also when its whole file or class did, or when the front of its name is another one now (a new __init__.py)."""
    if name.startswith("js:"):
        return name in known
    core = name.removesuffix(".*").split(".")
    for old in known:
        if old.endswith(".*"):
            if any(_same(".".join(core[:n]), old[:-2]) for n in range(1, len(core) + 1)):
                return True
        elif not name.endswith(".*") and _same(name, old):
            return True
    return False


def owner(name: str, files) -> str:
    """The test file a test stands in, "" = not known."""
    parts = name.removesuffix(".*").split(".")
    hits = []
    for file in files:
        path = re.sub(r"\.py$", "", file).split("/")
        long = max((n for n in range(1, len(path) + 1) if parts[:n] == path[-n:]), default=0)
        if long and file.endswith(".py"):
            hits.append((long, file))
    best = max(hits, default=(0, ""))
    return best[1] if sum(h[0] == best[0] for h in hits) == 1 else ""


def _parts_of(path: Path) -> dict:
    """{name of a test: a mark of its text}, so that a test that was only added beside them is no change of the old ones."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return {}
    mark = lambda x: hashlib.md5(x.encode("utf-8", "replace")).hexdigest()[:12]   # noqa: E731
    if path.suffix != ".py":
        return {"*": mark(text)}
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return {"*": mark(text)}
    out = {}
    for node in tree.body:
        for one in node.body if isinstance(node, ast.ClassDef) else [node]:
            if isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef)) and one.name.startswith("test"):
                out[one.name if one is node else f"{node.name}.{one.name}"] = mark(ast.dump(one))
    return out


def _wide(command) -> str:
    return " ".join(str(command or "").split())


class Checks:
    def __init__(self, root, run) -> None:
        """run(what, target="", args=()) -> .ok, .whole (and .kind, when it is a Desk)."""
        self.root, self.run = Path(root).resolve(), run
        self.jobs: dict = {}          # id -> {"files": changed ones, "installs": commands, "from": the check that opened it, "up": the job above}
        self.open: list = []          # the ids that are open, the newest last
        self.then = None              # the tests as they were before the first change: {file: {test: mark}}
        self.base = None              # {"state": ok | none | slow | unknown, "red": [...], "part", "home"}
        self.last = None              # the last run of the tests: {"print", "state", "count", "red", "alone"}
        self.awaited: list = []       # red ones that were written before their program is there
        self.green: list = []         # new test files that were without a red one once
        self.commands: dict = {}      # command -> {"bad", "good": when, "slow", "cwd"}
        self.step = self.changed = 0
        self.refused, self.failed, self._prints = False, None, None
        self.told: list = []          # commands of his that were sent back once
        self.old, self.tried = "", ""  # the program before the first change (core/new_tests.py), and which new tests were tried on it

    KEEP = ("old", "tried", "jobs", "open", "then", "base", "last", "awaited", "green", "commands", "step", "changed", "refused", "failed", "told")

    def state(self) -> dict:
        return json.loads(json.dumps({k: getattr(self, k) for k in self.KEEP}))

    def back(self, d) -> None:
        for k in self.KEEP:
            if isinstance(d, dict) and k in d:
                setattr(self, k, json.loads(json.dumps(d[k])))

    # ---------- what the worker does ----------
    def before(self, name: str, args: dict) -> None:
        """Before every tool call. Before the first change of a program the tests that are there run once; this can take up to two minutes."""
        self._prints = None
        try:
            if name in RUNS:
                self._prints = self._files()
            elif name in CHANGES and self.then is None and any(CODE.search(f) or TEST.search(f) for f in self._named(args)):
                self._baseline()
        except Exception:                             # a check never stops the work
            pass

    def call(self, name: str, args: dict, answer, ok: bool) -> None:
        """After every tool call."""
        args = args if isinstance(args, dict) else {}
        self.step += 1
        if name in CHANGES and ok:
            self._changed(self._named(args))
        elif name in RUNS:
            if self._prints is not None:
                now = self._files()
                self._changed([f for f in {*now, *self._prints} if CODE.search(f) and now.get(f) != self._prints.get(f)])
            self._command(name, args, str(answer or ""), bool(ok))
        self._prints = None

    def _command(self, name: str, args: dict, answer: str, ok: bool) -> None:
        m = re.search(r"^(?:error: )?(?:WORKED|FAILED): ([^\n]*?)(?:   \(in the folder ([^\n]*?)\))?(?:   \(it is still running\))?$", answer, re.M)
        said = [args.get("command"), args.get("target") if args.get("what") in (None, "command") else "", m[1] if m else ""]
        for command in {_wide(c) for c in said if c}:
            row = self.commands.setdefault(command, {})
            row["good" if ok else "bad"] = self.step
            row["cwd"] = (m[2] if m and m[2] else None) or str(args.get("cwd") or "")
            if not ok:
                row["slow"] = bool(re.search(SLOW.pattern + r"|it never ended", answer))
            if ok:
                self._job()["installs"] += [command] if installed(command) else []
        while len(self.commands) > 200:
            self.commands.pop(next(iter(self.commands)))

    def _named(self, args: dict) -> list[str]:
        """The files a change is about, relative to the project; what lies outside keeps its whole path."""
        out = []
        args = args if isinstance(args, dict) else {}
        for name in [*(args.get(key) for key in ("path", "from", "to", "target")), *(args.get("files") or ())]:      # files: one call changed several
            if not isinstance(name, str) or not name.strip():
                continue
            path = Path(name).expanduser()
            path = path if path.is_absolute() else self.root / path
            inside = self._short(path)
            out += [f"{inside}/{f}" for f in build.files(path)] if path.is_dir() else [inside]
            gone = f"{inside}/"
            out += [f for f in self.then or () if f.startswith(gone)]       # a folder that was deleted
        return out

    def _short(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except (ValueError, OSError):
            return path.as_posix()

    def _job(self, id_=None) -> dict:
        id_ = id_ if id_ is not None else self.open[-1] if self.open else ""
        return self.jobs.setdefault(str(id_), {"files": [], "installs": [], "from": None, "up": ""})

    def _changed(self, files: list) -> None:
        if files:
            self.changed = self.step
            job = self._job()
            job["files"] = list(dict.fromkeys([*job["files"], *files]))[-2000:]

    # ---------- the jobs ----------
    def begin(self, node: dict) -> None:
        id_ = str(node.get("id"))
        loose = self.jobs.pop("", None) if not self.open else None          # done before the first job was opened
        self.open = [i for i in self.open if i != id_]
        job, up = self._job(id_), node.get("parent")
        job["up"] = str(up) if up not in (None, "") else job["up"] or (self.open[-1] if self.open and "parent" not in node else "")
        self.open.append(id_)
        if loose:
            job["files"], job["installs"] = [*loose["files"], *job["files"]], [*loose["installs"], *job["installs"]]
        if node.get("opened_by") == "check" and self.failed and node.get("command") in (None, "", self.failed["name"]):
            job["from"] = self.failed

    def end(self, node: dict) -> None:
        """What was changed in it counts for the job above it too (check() also sees it when end() was never called)."""
        id_ = str(node.get("id"))
        was = self.open.index(id_) if id_ in self.open else len(self.open)
        up = self.jobs.get(id_, {}).get("up") or (self.open[was - 1] if was else "")
        self.open = [i for i in self.open if i != id_]
        job = self.jobs.pop(id_, None)
        if job and (up or self.open):
            above = self._job(up or self.open[-1])
            for key in ("files", "installs"):
                above[key] = list(dict.fromkeys([*above[key], *job[key]]))[-2000:]
            for one in self.jobs.values():
                if one["up"] == id_:
                    one["up"] = job["up"]

    # ---------- the check ----------
    def check(self, node: dict) -> tuple[bool, str, str]:
        """(fine, which check it was, the real error text)"""
        self.failed, names, all_ = None, [], self._with_below(str(node.get("id")))
        try:
            for one in (self._again, self._his, self._tests, self._made, self._version):
                said = one(node, all_)
                if not said:
                    continue
                if not said[0]:
                    return said
                names.append(said[1])
        except Exception as exc:                      # a fault in the check is no fault of the worker
            names.append(f"{NONE} ({type(exc).__name__})")
        real = [n for n in dict.fromkeys(names) if not n.startswith(NONE)]
        return True, ", ".join(real or names[:1]) or WORD, self._shown() if any(n.startswith("the tests") for n in real) else ""

    def _shown(self) -> str:
        """Do the new tests show the change? Said once for the same tests, never a reason to refuse."""
        try:
            now = {f: _parts_of(self.root / f) for f in build.files(self.root) if TEST.search(f) and f.endswith(".py")}
            new = {f: names for f, parts in now.items() if (names := [n for n in parts if n != "*" and n not in (self.then or {}).get(f, {})])}
            mark = hashlib.md5(repr(sorted((f, n, now[f][n]) for f, ns in new.items() for n in ns)).encode()).hexdigest()[:12] if new else ""
            if not new or mark == self.tried or self.then is None:
                return ""
            self.tried = mark
            return new_tests.look(self.root, self.old, list(now), new)
        except Exception:                             # a check never stops the work
            return ""

    def _with_below(self, id_: str) -> dict:
        """The job, with what was done in all the jobs under it."""
        out = {**self._job(id_)}
        ids, seen = [id_], {id_}
        for one in ids:
            for key, job in self.jobs.items():
                if job["up"] == one and key not in seen:
                    seen.add(key)
                    ids.append(key)
                    out["files"], out["installs"] = [*out["files"], *job["files"]], [*out["installs"], *job["installs"]]
        return {**out, "files": list(dict.fromkeys(out["files"])), "installs": list(dict.fromkeys(out["installs"]))}

    def _no(self, name: str, text: str, **what) -> tuple[bool, str, str]:
        self.failed = {"name": name, **what}
        return False, name, text.strip()

    # ---------- 1: the command that failed ----------
    def _again(self, node: dict, job: dict):
        command, why = str(node.get("command") or "").strip(), job["from"] or {}
        if why and command in ("", why["name"]):      # the stack gives the name of the check here
            command = why.get("command") or ""
        if not command or re.match(r"the (?:tests|command|file)\b|its version|no check|tests took", command):
            return None
        row = self.commands.get(_wide(command), {})
        good, bad = row.get("good", 0), row.get("bad", 0)
        if good > bad and (good >= self.changed or ONCE.search(command)):
            return True, "the command works", ""
        if ONCE.search(command):                      # done twice it would do harm, or fail because it worked before
            return True, NONE, ""
        cwd = str(row.get("cwd") or "").strip()
        there = cwd and (self.root / cwd).resolve() != self.root and (self.root / cwd).is_dir()
        said = self.run("command", f'cd "{cwd}"; {command}' if there else command)
        whole = str(said.whole or "")
        if said.ok:
            self.commands[_wide(command)] = {**row, "good": self.step}
            return True, "the command works", ""
        kind = getattr(said, "kind", "") or sort.look(command, whole, self.root).kind
        if SLOW.match(whole) and not row.get("slow"):
            return True, "the command took too long", ""
        if whole.startswith("NOT RUN") or kind in (sort.NOT_ALLOWED, sort.COMMAND) or kind == sort.MISSING and job["installs"]:
            return True, NONE, ""                     # not allowed, wrongly written, or just installed and not on the PATH of this program yet
        testing = bool(TESTING.search(command))
        tests = read(whole) if testing else None
        if tests and tests["red"] and self.base and self.base["state"] == "ok" and all(covered(n, self.base["red"]) for n in tests["red"]):
            return True, "the command (only tests fail that failed before)", ""
        return self._no("the command", f"{command}\n{say.part(whole, testing)}", command=command)

    def _his(self, node: dict, job: dict):
        """A command HE wrote down ended in a crash the last time, in a step that changed something. Test "forty", 12-27: `python main.py year 2025` broke, the worker called it "a data problem, not my task" and closed.
        Only a real crash, only his own words, each command once: when the worker says again that it is right, it is."""
        text = _wide(node.get("asked"))
        if not text or not job["files"]:
            return None
        for command, row in list(self.commands.items()):
            if row.get("bad", 0) <= row.get("good", 0) or command in self.told or row.get("slow") or ONCE.search(command) or not re.match(r"(?:python3?|py|node)\s+\S+\.\w+\s+\S", command) or not re.search(re.escape(command) + r"(?![\w./-])", text):
                continue
            cwd = str(row.get("cwd") or "").strip()
            there = cwd and (self.root / cwd).resolve() != self.root and (self.root / cwd).is_dir()
            said = self.run("command", f'cd "{cwd}"; {command}' if there else command)
            whole = str(said.whole or "")
            if said.ok:
                self.commands[command] = {**row, "good": self.step}
                continue
            if "Traceback (most recent call last)" in whole or re.search(r"^\w*SyntaxError: ", whole, re.M):
                self.told.append(command)
                return self._no("the command", f"{command}\n{say.part(whole, False)}", command=command)
        return None

    # ---------- 2: the project's tests ----------
    def _files(self) -> dict:
        out = {}
        for file in build.files(self.root):
            if not re.search(r"\.(?:pyc|log|tmp|lock)$", file):
                try:
                    now = (self.root / file).stat()
                    out[file] = (now.st_mtime_ns, now.st_size)
                except OSError:
                    pass
        return out

    def _print(self) -> str:
        return hashlib.md5(repr(sorted(self._files().items())).encode("utf-8", "replace")).hexdigest()

    def _home(self) -> str:
        """The folder of the tests that are run, "" = none of Python's."""
        homes = build.homes(self.root)
        return self._short(homes[0][1]) if homes else ""

    def _baseline(self) -> None:
        self.old = new_tests.keep(self.root, [f for f in build.files(self.root) if not re.search(r"\.(?:pyc|log|tmp|lock)$", f)])
        self.then = {f: _parts_of(self.root / f) for f in [f for f in build.files(self.root) if TEST.search(f)][:500]}
        self.base = {"state": "unknown", "red": [], "part": False, "home": ""}      # stays so when something goes wrong now
        try:
            build.tests(self.root)
        except ValueError:
            self.base["state"] = "none"
            return
        home = self._home()
        got = self._run_tests()
        self.base = {"state": got["state"], "red": list(got["red"]), "part": got["part"], "home": home}

    def _run_tests(self) -> dict:
        """The last answer again, when nothing has changed since."""
        now = self._print()
        if self.last and self.last["print"] == now:
            return self.last
        home, target = (self.base or {}).get("home") or "", ""
        if "/" in home and (self.root / home).is_dir():
            target = home                             # the same folder as the first time, also when there are others by now
        said = self.run("tests", target)
        whole = str(said.whole or "")
        kind = "" if said.ok else getattr(said, "kind", "") or sort.look("python -m unittest", whole, self.root).kind
        got = read(whole)
        if SLOW.match(whole):
            state = "slow"
        elif got is None and not said.ok or whole.startswith("NOT RUN") or kind == sort.NOT_ALLOWED:
            state, got = "unknown", None
        else:
            state = "ok"
        self.refused = self.refused or whole.startswith("NOT RUN") or kind == sort.NOT_ALLOWED
        got = got or {"count": "", "part": False, "red": {}}
        red = {n: [t, say.cut(b.strip(), 3 * say.EACH)] for n, (t, b) in list(got["red"].items())[:400]}
        self.last = {"print": self._print(), "state": state, "kind": kind, "count": got["count"], "part": got["part"], "red": red, "alone": {}}
        self.awaited = [n for n in self.awaited if covered(n, red)]
        if state == "ok" and not got["part"]:
            new = self._new_tests()
            self.green = list(dict.fromkeys([*(f for f in self.green if f in new), *(f for f in new if not any(owner(n, new) in (f, "") for n in red))]))
        return self.last

    def _new_tests(self) -> list[str]:
        return [f for f in build.files(self.root) if TEST.search(f) and f not in self.then] if self.then is not None else []

    def _touched(self, files: list) -> str:
        """What the worker did to tests that were there before."""
        edited, gone = [], []
        for file in files:
            old = (self.then or {}).get(file)
            if old is None:
                continue
            if not (self.root / file).is_file():
                gone.append(file)
                continue
            now = _parts_of(self.root / file)
            if "*" in old or "*" in now:
                edited += [] if old == now else [file]
                continue
            gone += [n for n in old if n not in now]
            edited += [n for n in old if n in now and now[n] != old[n]]
        some = lambda x: ", ".join(x[:3]) + (f" and {len(x) - 3} more" if len(x) > 3 else "")   # noqa: E731
        said = [f"old tests changed: {some(edited)}" if edited else "", f"old tests deleted: {some(gone)}" if gone else ""]
        return "; ".join(s for s in said if s)

    def _tests(self, node: dict, job: dict):
        files = job["files"]
        tests = [f for f in files if TEST.search(f)]
        program = [f for f in files if CODE.search(f) and f not in tests and not Path(f).is_absolute()]
        if not program and not tests and not (job["from"] or {}).get("tests"):
            return None
        touched = self._touched(tests)
        name = lambda text, *more: text + (f" ({'; '.join(m for m in (*more, touched) if m)})" if any((*more, touched)) else "")   # noqa: E731
        if self.refused or self.base is None:         # he does not want them run, or nobody knows how they were before
            return True, name(NONE), ""
        if self.base["state"] == "slow":
            return True, name(LATE), ""
        try:
            build.tests(self.root)
        except ValueError:
            return True, name(NONE), ""
        got = self._run_tests()
        if got["state"] == "slow":
            return True, name(LATE), ""
        known = self.base["state"] in ("ok", "none")
        if got["state"] != "ok" or not known and got["kind"] in (sort.MISSING, sort.COMMAND, sort.NOT_ALLOWED):
            return True, name(NONE), ""
        new = self._new_tests()
        red = [n for n in got["red"] if self._counts(n, got, tests, new, known)]
        if not program and not (job["from"] or {}).get("tests"):          # only tests were written: their program may come later
            early = [n for n in red if (owner(n, tests) or n.startswith("js:")) and not re.search(r"^\s*(?:E\s+)?(?:SyntaxError|IndentationError|TabError)\b", got["red"][n][1], re.M)]
            self.awaited = list(dict.fromkeys([*self.awaited, *early]))
            red = [n for n in red if n not in early]
            if early and not red:
                return True, name("the tests", f"new ones that do not pass yet: {len(early)}"), ""
        if not red:
            return True, name("the tests"), ""
        alone = self._alone(red, got)
        if alone:
            return True, name("the tests", f"failed once and passed alone: {', '.join(n.split('.')[-1] for n in red)}"), ""
        old = len(got["red"]) - len(red)
        count = got["count"] + (f"\n({old} more failed before the work began; they are not meant here)" if old else "")
        return self._no(name("the tests"), say._listed(count, [tuple(got["red"][n]) for n in red]), tests=True)

    def _counts(self, name: str, got: dict, tests: list, new: list, known: bool) -> bool:
        """Is it a red one the worker has to answer for?"""
        base = self.base
        if covered(name, base["red"]):
            return False
        file = owner(name, new)
        old = owner(name, self.then or ())
        if not name.startswith("js:"):
            end = ".".join(name.split(".")[-2:])      # the same test in another file now: it was red there
            if any(".".join(o.split(".")[-2:]) == end and not covered(o, got["red"]) for o in base["red"] if o.count(".") >= 2 and not o.endswith(".*")):
                return False
        if covered(name, self.awaited) and not ((file or old) in tests if file or old else tests):
            return False                              # written in another job, and its program is not finished
        if file and not old:
            return file in tests or file in self.green
        return known and not base["part"]             # part: the first run stopped early, so nobody knows which were red

    def _alone(self, red: list, got: dict) -> bool:
        """Red ones that come and go: up to three of them once more, each alone. True = all of them pass that way."""
        if len(red) > 3 or any(n.startswith("js:") or n.endswith(".*") for n in red):
            return False
        have, start = [f for f in build.files(self.root) if TEST.search(f)], time.monotonic()
        for n in red:
            if n not in got["alone"]:
                file = owner(n, have)
                if not file or time.monotonic() - start > 60:
                    return False
                said = self.run("tests", "::".join([file, *n.split(".")[-2:]] if n.split(".")[-2] != Path(file).stem else [file, n.split(".")[-1]]))
                answer = read(str(said.whole or ""))
                got["alone"][n] = bool(said.ok and answer and not answer["red"])
            if not got["alone"][n]:
                return False
        return True

    # ---------- 3: the file that was to be made ----------
    def _made(self, node: dict, job: dict):
        wanted = (job["from"] or {}).get("file")
        names = [wanted] if wanted else made_files(node.get("what")) if node.get("opened_by") != "check" else []
        if not names:
            return None
        have = build.files(self.root)
        for name in names:
            path = Path(name).expanduser()
            places = [path if path.is_absolute() else self.root / path]
            tail = path.name.lower()
            places += [self.root / f for f in have if f.rsplit("/", 1)[-1].lower() == tail]       # in another folder is there too
            places += [Path(f) if Path(f).is_absolute() else self.root / f for f in job["files"] if f.rsplit("/", 1)[-1].lower() == tail]
            there = [p for p in places if p.exists()]
            if not there:
                if len(have) > 6000:                  # not every file was looked at
                    return None
                return self._no("the file", f"{name} is not there", file=name)
            if tail != "__init__.py" and all(p.is_file() and not p.stat().st_size for p in there) and not re.search(r"\b(?:empty|blank|leere?[nrs]?)\b", str(node.get("what")), re.I):
                return self._no("the file", f"{name} is empty", file=name)
        return True, "the file is there" if len(names) == 1 else "the files are there", ""

    # ---------- 4: what was installed ----------
    def _version(self, node: dict, job: dict):
        """Only a program that starts and falls over counts. Not found says nothing: a fresh install is often not on the PATH of a program that runs already."""
        for command in [c for i in job["installs"][-3:] for c in installed(i)][:3]:
            row = self.commands.get(command, {})
            if row.get("good", 0) > max(row.get("bad", 0), self.changed):
                continue
            said = self.run("command", command)
            whole = str(said.whole or "")
            if said.ok:
                self.commands[command] = {"good": self.step + 1}
            elif re.search(r"^Traceback \(most recent|error while loading shared libraries|Error: Cannot find module|is not a valid Win32", whole, re.M) and getattr(said, "kind", "") != sort.NOT_ALLOWED:
                return self._no("its version", f"{command}\n{say.part(whole, False)}", command=command)
            else:
                return True, NONE, ""
        return (True, "it answers with its version", "") if job["installs"] else None
