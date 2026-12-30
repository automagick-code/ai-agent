"""The command desk builds the command itself: how THIS project's tests are started, a program from the project's folder, and words quoted so that they arrive as they were meant."""
from __future__ import annotations

import base64
import difflib
import importlib.util
import json
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

from . import checks, desk_projects
from .code.live import python_for

WINDOWS = os.name == "nt"
START = Path(__file__).with_name("desk_start.py")
KINDS = ("tests", "build", "program", "python file", "command")
SECONDS = {"tests": 120, "build": 300, "program": 60, "python file": 60, "command": 60}
SKIP = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache"}
PORTABLE = any(Path(sys.executable).parent.glob("python*._pth"))      # the Python that comes with the app: it does not look in the folder of a script for imports
STARTS = re.compile(r"((?:^|[;&|\n(]|\bthen\b)\s*(?:&\s*)?(?:python3?|py)(?:\.exe)?\s+)(?=(?:\"[^\"\n]+\.pyw?\"|'[^'\n]+\.pyw?'|[^\s\"';|&-][^\s\"';|&]*\.pyw?)(?:\s|$|[;&|)]))", re.I)
_SINGLE = "'\u2018\u2019\u201a\u201b"                          # for PowerShell all of these are a single quote
_WORD = re.compile(r'"((?:\\"|[^"])*)"|\'((?:\'\'|[^\'])*)\'|([^\s"\']+)')


class Built:
    """What will run. words: the exact words, None for a free command (text is all there is)."""

    def __init__(self, text: str, cwd: Path, words: list | None = None, why: str = "", wish: str = "", tests: bool = False) -> None:
        self.text, self.cwd, self.words, self.why, self.wish, self.tests = text, Path(cwd), words, why, wish, tests


def words(text: str) -> list[str]:
    """A command line in words, without their quotes, for both shells. Good enough to look at; never used to run something changed."""
    out, last = [], -1
    for m in _WORD.finditer(str(text)):
        said = m[1].replace('\\"', '"') if m[1] is not None else m[2].replace("''", "'") if m[2] is not None else m[3]
        if m.start() == last and out:
            out[-1] += said                           # --name="a b"
        else:
            out.append(said)
        last = m.end()
    return out


def quote(word, windows: bool = WINDOWS) -> str:
    word = str(word)
    if not windows:
        return shlex.quote(word)
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_./\\=]*|\d{1,9}|--?[A-Za-z][A-Za-z0-9\-]*|\.{1,2}(?:[/\\][A-Za-z0-9_./\\]*)?|\.[A-Za-z][A-Za-z0-9_./\\]*", word):
        return word
    return "'" + "".join(c * 2 if c in _SINGLE else c for c in word) + "'"


def line(parts: list, windows: bool = WINDOWS) -> str:
    said = " ".join(quote(p, windows) for p in parts)
    return "& " + said if windows and said.startswith("'") else said


def hard(parts: list) -> bool:
    """Words PowerShell 5 does not hand over as they are: it drops an empty one, and does not guard a double quote or a \\ at the end."""
    return any(p == "" or '"' in p or p.endswith("\\") for p in map(str, parts[1:]))


def portable(command: str) -> str:
    """After the gate, only for the app's portable Python: the same command, started so that it finds the project's files."""
    if "desk_start.py" in command or "unittest_here.py" in command:
        return command
    command = STARTS.sub(lambda m: f'{m[1]}"{START}" ', command)
    return re.sub(r"((?:^|[;&|\n({]|\bthen\b)\s*(?:&\s*)?(?:python3?|py)(?:\.exe)?\s+)-([mc])\s+(?=[\w.\"'@$])", lambda m: f'{m[1]}"{START}" -{m[2]} ', command, flags=re.I)


def real(built: Built, windows: bool = WINDOWS, carried: bool = PORTABLE) -> str:
    """What is handed to the shell. The gate has read built.text, which says the same."""
    parts = built.words
    if parts and windows and hard(parts):
        if carried and parts[0] == "python" and (parts[1] in ("-m", "-c") or not parts[1].startswith("-")):
            parts = ["python", str(START), *parts[1:]]
        code = base64.b64encode(json.dumps(parts).encode()).decode()
        return f"python '{str(START).replace(chr(39), chr(39) * 2)}' --args {code}"
    return portable(built.text) if carried else built.text


# ---------- the project ----------
def files(root, most: int = 6000) -> list[str]:
    """Every file of the project, relative, with / ."""
    out = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        rel = Path(folder).relative_to(root).as_posix()
        out += [n if rel == "." else f"{rel}/{n}" for n in sorted(names)]
        if len(out) > most:
            break
    return out


def nearest(name: str, root, have: list | None = None) -> list[str]:
    """The project's files that can be meant by this name: the same path, the same name, the name with a slip of the finger."""
    have, name = files(root) if have is None else have, str(name).replace("\\", "/").removeprefix("./")
    try:
        name = Path(name).relative_to(Path(root)).as_posix() if Path(name).is_absolute() else name
    except ValueError:
        pass
    if name in have:
        return [name]
    base = name.rsplit("/", 1)[-1].lower()
    same = [f for f in have if f.rsplit("/", 1)[-1].lower() == base]
    if same:
        return [f for f in same if f.lower().endswith("/" + name.lower().lstrip("./"))] or same
    return [f for f in have if slip(base, f.rsplit("/", 1)[-1].lower())]


def slip(a: str, b: str) -> bool:
    """mian.py for main.py, shiping for shipping: letters swapped or one missing. Never report1 for report2: that is another program."""
    if re.findall(r"\d+", a) != re.findall(r"\d+", b) or a[-3:] != b[-3:] or min(len(a), len(b)) < 6:
        return False
    if len(a) == len(b):
        off = [n for n in range(len(a)) if a[n] != b[n]]
        return len(off) == 2 and off[1] == off[0] + 1 and a[off[0]] == b[off[1]] and a[off[1]] == b[off[0]]
    short, long = sorted((a, b), key=len)
    return len(long) - len(short) == 1 and any(long[:n] + long[n + 1:] == short for n in range(len(long)))


def python(root: Path, cwd: Path) -> str:
    """The project's own Python if it has one, else "python" (the app puts its own on the PATH)."""
    found = Path(python_for(root))
    if Path(root) not in found.parents:
        return "python"
    return found.relative_to(cwd).as_posix() if cwd in found.parents else str(found)


def has_pytest(root: Path) -> bool:
    found = Path(python_for(root))
    if Path(root) in found.parents:
        return any(found.parents[1].glob("[Ll]ib/**/site-packages/pytest"))
    return importlib.util.find_spec("pytest") is not None


def above(folder: Path, root: Path) -> Path:
    """The folder a package is imported from."""
    while (folder / "__init__.py").is_file() and folder != root and folder != folder.parent:
        folder = folder.parent
    return folder


def homes(root: Path) -> list[tuple[Path, Path]]:
    """(the folder the tests belong to, where they are)."""
    try:
        parts = [root, *sorted(p for p in root.iterdir() if p.is_dir() and p.name not in SKIP and not p.name.startswith((".", "_")) and p.name not in ("test", "tests"))[:40]]
    except OSError:
        return []
    out = []
    for home in parts:
        for name in ("tests", "test", "."):
            start = home / name if name != "." else home
            if checks._has_tests(start):
                out.append((home, start))
                break
            deeper = sorted({p.parent for p in start.rglob("test_*.py")} if name != "." and start.is_dir() else ())
            if deeper:
                out += [(home, d) for d in deeper]
                break
    return out


def _wanted(target: str) -> tuple[str, list[str]]:
    """What the model calls the tests it wants -> (a file or a folder, names inside)."""
    target = re.sub(r"^\s*(?:(?:python3?|py)\s+)?(?:-m\s+)?(?:unittest|pytest)(?:\s+discover)?\b", "", target.strip())
    said = [w for w in words(target) if w not in ("-v", "-q", "-s", "-t", "-p", "-k", "-x", "--verbose", ".", "all", "*")]
    for w in reversed(said):
        w = w.replace("\\", "/").removeprefix("./").rstrip("/")
        file, _, names = w.partition("::")
        if w and (names or "/" in file or file.endswith(".py")):
            return file, [n for n in names.split("::") if n]
    dotted = [w for w in said if w not in ("tests", "test")]
    if dotted:
        parts = [p for p in dotted[-1].split(".") if p]
        at = next((n for n, p in enumerate(parts) if re.match(r"test_|.*_test$", p)), None)
        if at is not None and (len(parts) > 1 and at + 1 < len(parts) or len(parts) == 1 or at):
            return parts[at] + ".py?", parts[at + 1:]
        return "", [dotted[-1]]
    return "", []


def tests(root: Path, target: str = "", windows: bool = WINDOWS) -> Built:
    root = Path(root)
    found, (file, names), more = homes(root), _wanted(target), ""
    if file:
        loose, file = file.endswith("?"), file.rstrip("?")
        if (root / file).is_dir():
            found, file = [(h, s) for h, s in found if (root / file) in (h, s) or (root / file) in s.parents] or found, ""
        else:
            hit = [f for f in nearest(file, root) if f.endswith(".py") and (not loose or Path(f).name == file)]
            if hit:
                more = "" if Path(hit[0]).name == Path(file).name else f"There is no {file}; this is {hit[0]}."
                path = root / hit[0]
                home = path.parent.parent if path.parent.name in ("tests", "test") else next((h for h, s in found if s == path.parent), path.parent)
                found, file = [(home, path.parent)], path.name
            elif loose:                               # "test_total": no file, so the name of one test
                names, file = [file[:-3], *names], ""
            else:
                raise ValueError(f"There is no test file {file}. " + ("There are: " + ", ".join(sorted({f"{s.relative_to(root).as_posix()}/{p.name}".removeprefix("./") for _h, s in found for p in s.glob("*test*.py")})[:20]) if found else "The project has no tests yet."))
    if not found:
        return _others(root, target, windows)
    home, start = found[0]
    if len(found) > 1:
        more += "There are more test folders, name one as target: " + ", ".join(s.relative_to(root).as_posix() for _h, s in found[1:6])
    if checks._how(home, start) == "pytest" and not has_pytest(root) and not _only_unittest(start):      # the app's own runner does the simple ones
        top = above(home, root)
        parts = [python(root, top), str(Path(__file__).with_name("small_tests.py")), start.relative_to(top).as_posix(), *(["-p", file] if file else []), *(["-k", ".".join(names)] if names else [])]
        return Built(line(parts, windows), top, parts, more, tests=True)
    if checks._how(home, start) == "pytest" and has_pytest(root):
        where = start.relative_to(root).as_posix() + (f"/{file}" if file else "")
        where = where.removeprefix("./") + "".join(f"::{n}" for n in names if file)
        parts = [python(root, root), "-m", "pytest", "-q", where, *(["-k", names[-1]] if names and not file else [])]
        return Built(line(parts, windows), root, parts, more, tests=True)
    whole = (start / "__init__.py").is_file()
    top = above(start, root) if whole else above(home, root)
    if start != top and top not in start.parents:
        top = home
    parts = [python(root, top), "-m", "unittest", "discover", "-s", start.relative_to(top).as_posix(), *(["-t", "."] if whole and start != top else [])]
    if file:
        parts += ["-p", file]
    elif not list(start.glob("test*.py")):
        parts += ["-p", "*_test.py"]
    if names:
        parts += ["-k", ".".join(names)]
    return Built(line(parts, windows), top, parts, more, tests=True)


def _only_unittest(start: Path) -> bool:
    text = "".join(p.read_text(encoding="utf-8", errors="replace") for p in list(start.glob("*test*.py"))[:40])
    return "TestCase" in text and not re.search(r"^\s*(?:import (?:[\w., ]+, *)?|from )pytest\b|^def test_", text, re.M)


def package(folder: Path) -> dict:
    try:
        return json.loads((folder / "package.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def _others(root: Path, target: str, windows: bool) -> Built:
    """Not Python: what the project itself says about its tests."""
    script = str((package(root).get("scripts") or {}).get("test") or "")
    if script and "no test specified" not in script:
        parts = ["npm", "test", "--silent", *(["--", target] if target.strip() else [])]
    elif any(re.search(r"\.test\.[cm]?js$", f) for f in files(root)):
        parts = ["node", "--test", *([target] if target.strip() else [])]
    elif other := desk_projects.tests(root, target.strip(), windows):
        parts = other
    else:
        raise ValueError("The project has no tests yet: no test_*.py, no \"test\" in the scripts of a package.json, no project of another language with tests.")
    return Built(line(parts, windows), root, parts, tests=True)


STARTED = {".py", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".ps1", ".bat", ".cmd", ".exe", ".com", ".sh", ".jar", ".rb", ".pl", ".php", ".r", ".lua", ".go", ".vbs", ".msc", ""}
OPENS = re.compile(r"""^\s*(?:&\s*)?(["']?)([^"'|;&<>\n]+?\.(?:csv|tsv|txt|md|json|xml|html?|pdf|png|jpe?g|gif|bmp|docx?|xlsx?|pptx?|log|ini|zip|mp3|mp4|wav))\1(?:\s|$)""", re.I)


def program(root: Path, target: str, args: list, windows: bool = WINDOWS) -> Built:
    root, target, have = Path(root), str(target or "").strip(), files(root)
    folder = root / target if target else None
    target = re.sub(r"^\s*(?:python3?|py|node)(?:\.exe)?\s+(?=[^-])", "", target)
    if target and not (root / target).exists() and len(said := words(target)) > 1 and nearest(said[0], root, have):
        target, args = said[0], [*said[1:], *args]        # "main.py invoice 1" in one
    if not target:
        target = next((n for n in ("main.py", "app.py", "__main__.py", "cli.py", "run.py", "manage.py") if n in have), "")
        starts = [f for f in have if f.endswith("/__main__.py")]
        alone = [f for f in have if f.endswith(".py") and "/" not in f and not re.match(r"test_|setup\.py|conftest", f)]
        target = target or (starts[0] if len(starts) == 1 else "") or (alone[0] if len(alone) == 1 else "")
        if not target and (package(root).get("scripts") or {}).get("start"):
            parts = ["npm", "start", "--silent", *(["--", *args] if args else [])]
            return Built(line(parts, windows), root, parts)
        if not target:
            raise ValueError("Which program? Say its file as target. There are: " + ", ".join([f for f in have if re.search(r"\.(?:py|js|ps1|bat|cmd|exe|sh)$", f)][:20]))
    if folder and folder.is_dir():
        if not (folder / "__main__.py").is_file():
            raise ValueError(f"{target} is a folder and has no __main__.py. Say the file to start.")
        target = f"{folder.relative_to(root).as_posix()}/__main__.py"
    if Path(target).is_absolute() and Path(target).is_file() and root not in Path(target).parents:
        path = Path(target)
        name = str(path)
    else:
        hit = nearest(target, root, have)
        if not hit:
            raise ValueError(f"There is no file {target}: you have not written it, or it was taken away. Write it first (write_file), or run the lines without a file: what \"python file\", target \"-c\", args: [the code]. In the project are: " + ", ".join(have[:30]))
        if len(hit) > 1:
            raise ValueError(f"Which {target}? " + ", ".join(hit[:12]))
        name, path = hit[0], root / hit[0]
    if path.suffix.lower() not in STARTED:            # 12-26: "python file" with use.csv as target opened the table on his screen, while he was speaking
        raise ValueError(f"{path.name} is no program: starting it would open it on the user's screen. To read it: read_file. To work on it with Python: write a script and run that.")
    kind, cwd, more = path.suffix.lower(), root, "" if path.name.lower() == Path(target.replace("\\", "/")).name.lower() else f"There is no {target}; this is {name}."
    if kind in (".py", ".pyw"):
        if root in path.parents and (path.name == "__main__.py" and path.parent != root or relative(path)):
            top = above(path.parent, root)
            module = path.relative_to(top).with_suffix("").as_posix().replace("/", ".").removesuffix(".__main__")
            parts, cwd = [python(root, top), "-m", module, *args], top
        else:
            parts = [python(root, root), name, *args]
    elif kind in (".js", ".mjs", ".cjs"):
        parts = ["node", name, *args]
    elif kind == ".sh":
        parts = ["bash", name, *args]
    elif kind == ".ps1" and not windows:
        parts = ["pwsh", "-File", name, *args]
    else:
        parts = [name if Path(name).is_absolute() else f"./{name}", *args]
    return Built(line(parts, windows), cwd, parts, more)


def typed_code(args: dict, root) -> str:
    """The Python lines of a call that has no file: in "typed", in "args", or a whole python -c "..." as target. "" = it is a usual call (12-27: 14 of 23 calls that ran nothing were of these)."""
    what, target = str(args.get("what") or "").strip().lower(), str(args.get("target") or "").strip()
    if what not in ("python", "python file", "python command", "python code", "code", "file", "script", "command"):
        return ""
    if code := compiles(target):
        return code if what != "command" else ""
    there = target and target != "-c" and not (Path(root) / target).is_dir() and nearest(target, root)
    if there or what == "command" and target:
        return ""
    for given in (args.get("typed"), args.get("args")):
        lines = [str(x) for x in given] if isinstance(given, list) else [str(given)] if given else []
        lines = lines[1:] if lines[:1] == ["-c"] else lines
        code = "\n".join(lines).strip()
        if not re.search(r"\bimport \w|\bprint\(|^\w+ ?= ?\S|^for |^with |^from \w", code, re.M):
            continue
        try:
            compile(code, "x", "exec")
            return code
        except (SyntaxError, ValueError):
            continue
    return ""


def relative(path: Path) -> bool:
    """A file inside a package that says "from . import": it only starts as a module."""
    try:
        return (path.parent / "__init__.py").is_file() and bool(re.search(r"^\s*from\s+\.+\w*\s+import\b", path.read_text(encoding="utf-8", errors="replace"), re.M))
    except OSError:
        return False


def build(what: str, target: str, args, root, windows: bool = WINDOWS) -> Built:
    """ValueError = it can not be built, with what is there instead."""
    root, what = Path(root), str(what or "command").strip().lower()
    args = words(args) if isinstance(args, str) else [str(a) for a in args or []]
    what = "command" if what in ("python command", "command line", "shell", "powershell", "cmd", "terminal") and str(target or "").strip() else what      # 12-27: "python command" with a whole command as target was sent back
    said = [str(target or "").strip(), *args]         # Python itself as the "file": {"what": "python file", "target": "python", "args": ["-c", "print(1)"]}, or -c alone (night of 12-26)
    said = said[1:] if re.fullmatch(r"(?:.*[\\/])?(?:python3?|py)(?:\.exe)?", said[0], re.I) else said
    if what in ("program", "python", "python file", "file", "script") and len(said) > 1 and said[0] in ("-c", "-m"):
        parts = [python(root, root), *said]
        return Built(line(parts, windows), root, parts)
    if re.match(r"^\W*(?:nothing|none|null|all|all tests|empty)\W*$", str(target or ""), re.I) and what != "command":
        target = ""                                   # it took "target: nothing = all" at its word, 8 of 8 times (12-24)
    if what in ("test", "tests"):
        return tests(root, " ".join([str(target or ""), *args]), windows)
    if what in ("build", "compile"):
        parts, more = desk_projects.build(root, " ".join([str(target or ""), *args]).strip(), windows)
        return Built(line(parts, windows), root, parts, more)
    if what in ("python", "python file", "file", "script") and re.match(r"(?:.*[\\/])?test_\w+\.py$", str(target or "").strip()):
        file = nearest(target, root)
        said = (root / file[0]).read_text(encoding="utf-8", errors="replace") if file else ""
        if file and "__main__" not in said and re.search(r"TestCase|^\s*(?:async )?def test_|^class Test", said, re.M):      # test_one.py that only tries something is a program (12-26)
            return tests(root, " ".join([target, *args]), windows)      # alone it would only be read, and nothing run
    if what in ("program", "python", "python file", "file", "script"):
        return program(root, target, args, windows)
    if what != "command":
        raise ValueError("what is one of: " + ", ".join(KINDS))
    text = str(target or "").strip()
    if args and re.fullmatch(r"command(?: line)?|cmd|shell|(?:powershell|pwsh)(?:\.exe)?|", text, re.I):      # target: "command", args: ["-Command", "Copy-Item ..."]: the words of the form taken for the command (review of 12-28)
        rest = [a for a in args if not re.fullmatch(r"-(?:Command|c|NoProfile|NoLogo|NonInteractive)|/c", a, re.I)]
        if len(rest) == 1 and " " in rest[0].strip():
            text, args = rest[0].strip(), []
    if not text:
        raise ValueError("The command is empty: write it as target.")
    if windows:
        text = unwrap(text)
    opened = OPENS.match(text)
    if opened and re.search(r"\.(?:html?|svg)$", opened[2], re.I):
        raise ValueError(f"{opened[2]} alone as a command would open the user's own browser. To read it: read_file. To try the page out: the tool browser, op open with its path (web_fetch with its path when that is off).")
    if opened and " -" not in opened[2] and (opened[1] or " " not in opened[2]):
        raise ValueError(f"{opened[2]} alone as a command would open it on the user's screen. To read it: read_file. He wants to see it opened: Start-Process.")
    return Built(" ".join([text, *(quote(a, windows) for a in args)]), root)


WRAPPED = re.compile(r"""^\s*(?:&\s*)?(?:powershell|pwsh)(?:\.exe)?(?:\s+-(?:NoProfile|NoLogo|NonInteractive|(?:ExecutionPolicy|ep|ex)\s+\w+))*\s+-(?:Command|c)\s+(["'])(.*)\1\s*$""", re.S | re.I)


def unwrap(text: str) -> str:
    """powershell -Command "...": the desk runs PowerShell already, and inside the quotes the outer one fills in every $name before the inner one starts (n2 and n5, 12-26: failed again and again). The inside alone means the same."""
    m = WRAPPED.match(text)
    if not m:
        return text
    sign, body = m[1], m[2]
    loose = re.sub(r"\\.|`.|" + sign * 2, "", body)
    if sign in loose:                                 # more than one text in quotes: not one wrapped command
        return text
    if sign == "'":
        return body.replace("''", "'").strip()
    return re.sub(r'\\(["$])|`(["$])|"(")', lambda m: m[1] or m[2] or m[3], body).strip()


# ---------- Python typed into a command ----------
INLINE = re.compile(r"^(\s*(?:(?:cd|Set-Location)\s+[^;&|\n]+;\s*)?)(?:&\s*)?[\"']?(?:python3?|py)(?:\.exe)?[\"']?\s+-c\s+([\"'])(.*)\2\s*$", re.S | re.I)


def unline(code: str) -> str:
    """Python on one line with its line breaks as signs (backslash n): those outside of quotes become real ones, those inside belong to the text."""
    return re.sub(r"\\n(?=[^'\"]*(?:['\"][^'\"]*['\"][^'\"]*)*$)", "\n", code[:20000])


def compiles(command: str) -> str:
    """The Python in python -c "...", in the first way it can be meant; "" when it is none."""
    m = INLINE.match(re.sub(r"([\"'])\s*(?:;|&&)\s*(?:echo|Write-Output|Write-Host)\b[^\n\"']*$", r"\1", str(command or "")))
    code = m[3] if m else ""
    for way in (code, code.replace('\\"', '"'), unline(code), unline(code.replace('\\"', '"')), code.replace("\\n", "\n"), code.replace('\\"', '"').replace("\\n", "\n"), code.replace('`"', '"').replace('""', '"')) if code.strip() else ():
        try:
            compile(way, "x", "exec")
            return way
        except (SyntaxError, ValueError):
            continue
    return ""
