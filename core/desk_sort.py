"""Why did a command fail? By plain code, from what the shells, Python, unittest, pytest and Node really print.
The one thing that matters: was the COMMAND wrong (the desk mends that) or does the program or its tests fail (that is the worker's work, nobody else touches it).
In doubt the program is to blame: a command mended for no reason hides a fault, a fault handed back costs one more look."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NamedTuple

from . import desk_build as build
from . import signs

COMMAND, PROGRAM, MISSING, NOT_ALLOWED, UNSURE = "the command was wrong", "the program or its tests fail", "something is missing on this PC", "not allowed", "unsure"
KNOWN = set("""requests numpy pandas flask django fastapi yaml PIL bs4 pytest lxml matplotlib scipy sklearn torch tensorflow openpyxl docx pptx reportlab PyPDF2 pypdf fitz sqlalchemy psycopg2 pymysql pymongo redis jinja2 click rich typer pydantic httpx aiohttp
uvicorn starlette dotenv dateutil pytz tzdata tqdm selenium playwright cv2 pygame PyQt5 PyQt6 PySide6 wx kivy win32api win32com win32gui pythoncom psutil colorama tabulate markdown pygments cryptography paramiko boto3 xlsxwriter xlrd xlwt nltk spacy transformers
seaborn plotly networkx sympy numba cython setuptools pkg_resources wheel pip mypy black ruff flake8 pylint coverage hypothesis tox nox attr attrs serial usb keyboard mouse pyautogui pynput pystray tkinterdnd2 customtkinter simplejson orjson ujson toml tomli chardet unidecode
feedparser mutagen pydub pyaudio sounddevice whisper openai anthropic tiktoken faiss chromadb duckdb polars pyarrow capstone unicorn keystone pefile frida ghidra jpype pyhidra""".split())
PROGRAMS = set("git node npm npx yarn pnpm java javac mvn gradle docker ffmpeg ffprobe cargo rustc go gcc g++ clang make cmake nmake msbuild dotnet php ruby perl lua sqlite3 psql mysql magick pandoc 7z curl wget code uv poetry conda gh az aws kubectl terraform nasm objdump gdb adb analyzeHeadless".split())
BASH = set("export source grep egrep sed awk head tail touch which chmod chown sudo test [ [[ then fi do done esac local declare read xargs wc uniq tr cut basename dirname ln man bash sh zsh true false printf env nohup time unset let cat ls rm cp mv find for if while until function".split())
OURS = re.compile(r"local-agent-commands|[\\/]command\.(?:ps1|bat)|^line$|^<|-Command", re.I)
LIB = re.compile(r"site-packages|dist-packages|<frozen|[\\/]lib(?:64)?[\\/]python\d|[\\/]Python\d*[\\/](?:.*[\\/])?Lib[\\/]|python\d+\.zip|[\\/](?:desk_start|unittest_here)\.py$", re.I)
INLINE = re.compile(r"^<(?:string|stdin)>$")
LAST = re.compile(r"^((?:[A-Za-z_]\w*\.)*[A-Z]\w*(?:Error|Exception|Exit|Interrupt|Warning|NotFound|Expired|Missing|Failure|Invalid)|(?:[A-Za-z_]\w*\.)+[A-Z]\w*)(?::\s?(.*))?$", re.M)


class Why(NamedTuple):
    kind: str
    why: str                                          # one line for the model
    cause: str = ""                                   # for the fixes: folder, script, module, relative, no tests, quoting, bash, word, usage, start ..
    name: str = ""                                    # the file, module or word it is about


def sort_failure(command: str, output: str, root=None, cwd=None) -> str:
    return look(command, output, root, cwd).kind


def clean(output: str) -> str:
    """What the program said: without the app's remarks, and without the frame PowerShell 5 puts around the first line a program writes to its error channel."""
    text = re.sub(r"^(?:error: )?exit code -?\d+[^\n]*\n?", "", str(output or "").replace("\r\n", "\n"))
    text = re.sub(r"\n?\[(?:Files in |You ran exactly this|Automatic fix used|It ended well, said nothing)[^\n]*\]", "", text)
    text = re.sub(r"\x1b\[[\d;]*m", "", text)
    return re.sub(r"^[^\n:]+ : (?P<said>[^\n]*)\n(?:At [^\n]+\n)?(?:[ \t]*\+[^\n]*\n)+?[^\n]*FullyQualifiedErrorId\s*: NativeCommandError[^\n]*\n?(?:[ \t]*\n)?", lambda m: m["said"] + "\n", text, flags=re.M)


def code_of(output: str) -> int | None:
    m = re.match(r"(?:error: )?exit code (-?\d+)", str(output or ""))
    return int(m[1]) if m else None


def look(command: str, output: str, root=None, cwd=None) -> Why:
    command, text = str(command or ""), clean(output)
    root = Path(root) if root else None
    cwd = Path(cwd) if cwd else root
    at = _Where(command, root, cwd)
    if re.match(r"(?:error: )?(?:NOT RUN|stopping programs is not allowed|this would stop the app)", text) or re.search(r"switched (?:this |it )?off on the Tools page", text):
        return Why(NOT_ALLOWED, "it was not allowed to run")
    if re.match(r"(?:error: )?(?:Stopped after [\d.]+ seconds|stopped: it (?:said nothing|waits))", text):
        return Why(PROGRAM, "it never ended: it runs forever, waits for somebody to type, or needs more seconds", "time")
    for step in (_before_anything, _tests, _trace, _node, _shell, _usage, _own):
        found = step(at, text, output)
        if found:
            return found
    return Why(UNSURE, "it failed, and the app does not know this message")


class _Where:
    """What is known about the command: its words, its folder, the project."""

    def __init__(self, command: str, root, cwd) -> None:
        self.command, self.root = command, root
        self.words = [w.replace("\\", "/") for w in build.words(command)]
        self.low = command.lower()
        m = re.match(r"\s*(?:cd|Set-Location|pushd)\s+(?:/d\s+|-Path\s+)?(\"[^\"]+\"|'[^']+'|[^;&|\n]+?)\s*(?:;|&&|\n)", command, re.I)
        self.cd = m[1].strip("\"'") if m else ""
        try:
            self.cwd = (cwd / self.cd).resolve() if cwd and self.cd and (cwd / self.cd).is_dir() else cwd
        except OSError:
            self.cwd = cwd
        m = re.search(r"(?:^|[;&|\n]\s*)(?:&\s*)?[\"']?(?:[^\s\"';|&]*[\\/])?(?:python[\d.]*|py|node|bash|sh|pwsh)(?:\.exe)?[\"']?\s+(?:-[uBIEsS]\s+|-File\s+)*(\"[^\"\n]+\"|'[^'\n]+'|[^\s\"';|&-][^\s;|&]*)", command, re.I)
        self.script = m[1].strip("\"'").replace("\\", "/") if m else ""
        m = re.search(r"(?:python[\d.]*|py)(?:\.exe)?[\"']?\s+(?:-[uBIEsS]\s+)*-m\s+([\w.\-/\\]+)", command, re.I)
        self.module = m[1] if m else ""
        self.testing = bool(re.search(r"\bunittest\b|\bpytest\b|\bpy\.test\b", command, re.I))
        self._files = None

    @property
    def files(self) -> list[str]:
        if self._files is None:
            self._files = build.files(self.root) if self.root and self.root.is_dir() else []
        return self._files

    def says(self, name: str) -> bool:
        """Does this stand in the command itself? Else some program said it about something of its own."""
        name = str(name).replace("\\", "/").strip("\"' ").lower()
        return bool(name) and re.search(r"(?<![\w])" + re.escape(name.rsplit("/", 1)[-1] or name) + r"(?![\w])", self.low.replace("\\", "/")) is not None

    def own_program(self) -> bool:
        """It starts a program of the project, no tool from outside."""
        if self.module and not self.testing:
            first = self.module.split(".")[0]
            return first not in KNOWN and first not in sys.stdlib_module_names if not self.root else any(f.startswith((first + "/", first + ".py")) for f in self.files)
        if self.script and not self.testing:
            return not Path(self.script).is_absolute() or self.root is None or self.root in Path(self.script).parents
        first = next((w for w in self.words if w != "&"), "")
        return bool(re.match(r"\.{1,2}/|.*\.(?:ps1|bat|cmd)$", first))

    def homes(self, module: str) -> list[str]:
        """The project's folders this module can be imported from ("" = the project's folder)."""
        way = module.replace(".", "/")
        return sorted({f[:-len(tail)].rstrip("/") for f in self.files for tail in (way + ".py", way + "/__init__.py") if f == tail or f.endswith("/" + tail)}, key=lambda p: (p.count("/"), p))


def _ps(text: str) -> list[tuple[str, str, str]]:
    """PowerShell's own errors: (what it says, the file it stands in, its id)."""
    out = []
    for m in re.finditer(r"At ([^\n]+?):\s*\d+ char:\s*\d+", text):
        block = text[m.start():m.start() + 1500].split("\n\n")[0]
        found = re.search(r"CategoryInfo\s*:\s*(\w+)[^\n]*\n?[^\n]*\n?\s*\+\s*FullyQualifiedErrorId\s*:\s*([^\n]+)", block)
        out.append((" ".join((text[max(0, m.start() - 600):m.start()].rsplit("\n\n", 1)[-1] + " " + block).split()), m[1], f"{found[1]} {found[2]}" if found else ""))
    return out


def _before_anything(at, text: str, output) -> Why | None:
    """The shell did not understand the line at all, or the first cd went nowhere: what came after says nothing."""
    m = re.search(r"The argument '([^']+)' to the -File parameter does not exist", text)
    if m:
        return Why(COMMAND, f"there is no file {m[1]}", "script", m[1])
    m = re.search(r"Cannot bind argument to parameter '(\w+)' because it is (null|an empty string)", text)
    if m and at.command:
        return Why(PROGRAM, f"a variable in it is empty: nothing arrived for {m[1]}. Look which $name was never filled")
    for said, file, id_ in _ps(text):
        if id_.startswith("ParserError") or re.search(r"is not a valid statement separator|Missing (?:expression|closing|statement block|'\(')|Unexpected token|missing the terminator|operator is reserved for future use|\(&\) character is not allowed", said):
            if not OURS.search(file):
                return Why(PROGRAM, f"{file} has a mistake in its own lines" + (". Before a colon the name stands in brackets: \"${name}: text\"" if "Variable reference is not valid" in said else ""))
            bash = re.search(r"'&&'|'\|\|'|'<'|<<|after keyword|Missing '\('|\$\{?\w+%", said + at.command) and not re.search(r"-c\s+[\"']", at.command)
            start = re.search(r"Unexpected token '([^']+)' in expression or statement", said)
            return Why(COMMAND, "PowerShell does not understand this line: " + _short(said), "start" if start and re.match(r"\s*[\"']", at.command) else "bash" if bash else "quoting", start[1] if start else "")
        if "SetLocation" in id_ and OURS.search(file) and at.cd:
            return Why(COMMAND, f"there is no folder {at.cd} here", "folder", at.cd)
    if at.cd and (re.search(r"^(?:\S+: (?:line )?\d+: )?cd: (?:can't cd to )?[^\n]+", text, re.M) or re.search(r"^The system cannot find the path specified\.", text)):
        return Why(COMMAND, f"there is no folder {at.cd} here", "folder", at.cd)
    m = re.search(r"^(?:/bin/)?(?:sh|bash)(?:: -c)?: (?:line )?\d+: (?:-c: )?(?:Syntax error|syntax error|unexpected EOF)[^\n]*", text, re.M)
    if m and not at.script:
        return Why(COMMAND, "the shell does not understand this line: " + m[0], "quoting")
    return None


def _short(text: str, most: int = 160) -> str:
    text = " ".join(str(text).split())
    m = re.search(r"~\s+(.*?)\s*\+ CategoryInfo", text)
    return (m[1] if m else text)[:most]


# ---------- tests ----------
BLOCK = re.compile(r"^={60,}\n(ERROR|FAIL): ([^\n]+)\n(.*?)(?=^={60,}\n|^-{60,}\nRan \d+ test|\Z)", re.M | re.S)
NONE = re.compile(r"^Ran 0 tests in|^NO TESTS RAN|\bno tests ran\b|^collected 0 items\s*$|^(?:ERROR: )?(?:file or directory not found|not found): |^No tests found", re.M | re.I)


def _tests(at, text: str, output) -> Why | None:
    if m := re.search(r"^TESTS NOT RUN: ([^\n]+)", text, re.M):      # small_tests.py: they need more than it has
        return Why(MISSING, f"the tests say nothing about the program, {m[1]}. Check your change another way, and say in your answer that these tests did not run", "package", "pytest")
    ran = re.findall(r"^Ran (\d+) tests? in", text, re.M)
    if ran and int(ran[-1]):
        blocks = BLOCK.findall(text)
        if not blocks:
            return None if re.search(r"^OK\b", text, re.M) else Why(PROGRAM, "tests fail")
        if any(kind == "FAIL" for kind, _n, _b in blocks):
            return Why(PROGRAM, f"tests ran and {len(blocks)} of them fail")
        whys = []
        for _kind, name, body in blocks:
            never = "_FailedTest" in name or "Failed to import test module" in body
            why = _trace(at, body, "") if "Traceback" in body or "SyntaxError" in body else None
            gone = re.search(r"AttributeError: (?:module|type object) '([\w.]+)' has no attribute '(\w+)'", body)
            if never and gone and not _own_frames(at, body):
                why = Why(COMMAND, f"there is no test {gone[2]} in {gone[1]}", "no tests", gone[2])
            whys.append(why if why and (never or why.cause in ("module", "folder", "package")) else Why(PROGRAM, "a test ends with an error"))
        for kind in (PROGRAM, COMMAND, MISSING, UNSURE):
            hit = next((w for w in whys if w.kind == kind), None)
            if hit:
                return hit
    m = re.search(r"^(?:=+ )?.*?\b(\d+) (?:failed|errors?)\b.*?\bin [\d.]+ ?s", text, re.M)
    if m:
        ends = re.findall(r"^E\s+((?:\w+\.)*\w*(?:Error|Exception)\b[^\n]*)", text, re.M)
        gone = [re.search(r"No module named '([\w.]+)'", e) for e in ends]
        if re.search(r"\b\d+ failed\b", m[0]) or not ends or not all(gone):
            return Why(PROGRAM, "tests fail: " + m[0].strip("= "))
        return _module(at, gone[0][1], _pytest_file(text))
    if re.search(r"^Tests:\s+.*\b[1-9]\d* failed|^(?:#|\u2139) fail [1-9]|^\s*[1-9]\d* failing\b|^not ok \d+|^test result: FAILED|^--- FAIL:|^FAIL\s+\S+", text, re.M):
        if (m := re.search(r"Cannot find (?:module|package) '([^'./][^']*)'", text)) and not re.search(r"AssertionError|ERR_ASSERTION|expect\(", text):
            return Why(MISSING, f"the Node package {m[1]} is not installed here", "package", m[1])
        return Why(PROGRAM, "tests ran and some of them fail")
    if NONE.search(text) and (at.testing or re.search(r"\btest\b", at.command)):
        return Why(COMMAND, "no test was found this way, so nothing was tested", "no tests")
    if re.search(r"^(?:ERROR: usage: |usage: )[^\n]*\n(?:.*\n)*?[^\n]*error: ", text, re.M) and at.testing:
        return Why(COMMAND, "the test program does not know this way to call it: " + (re.search(r"error: ([^\n]+)", text) or [""])[0], "no tests")
    return None


def _pytest_file(text: str) -> str:
    rows = re.findall(r"^([\w./\\-]+\.py):\d+: in ", text, re.M)
    return rows[-1] if rows else ""


# ---------- Python ----------
def _lib(at, file: str) -> bool:
    if INLINE.match(file):
        return False
    if file.startswith("<"):
        return True
    if at.root:
        path = Path(file)
        if at.root in path.parents or not path.is_absolute() and "\\" not in file:
            return bool(re.search(r"[\\/]\.?venv[\\/]|site-packages", file))
    return bool(LIB.search(file))


def _own_frames(at, text: str) -> list[str]:
    return [f for f in re.findall(r'^\s*File "([^"\n]+)", line \d+', text, re.M) if not _lib(at, f)]


def _trace(at, text: str, output) -> Why | None:
    trace, broken = text.rfind("Traceback (most recent call last)"), re.search(r'^\s*File "([^"\n]+)", line \d+\n(?:.*\n){0,3}?(?:SyntaxError|IndentationError|TabError): [^\n]*', text, re.M)
    if trace < 0 and not broken:
        return None
    text = text[trace if trace >= 0 else broken.start():]
    ends = [m for m in LAST.finditer(text)]
    name, said = (ends[0][1].rsplit(".", 1)[-1], (ends[0][2] or "").strip()) if ends else ("", "")
    frames = re.findall(r'^\s*File "([^"\n]+)", line \d+', text, re.M)
    own = [f for f in frames if not _lib(at, f)]
    inline = bool(own) and bool(INLINE.match(own[0]))
    if name in ("SyntaxError", "IndentationError", "TabError"):
        file = frames[-1] if frames else ""
        if INLINE.match(file) and (len(own) == 1 or inline):
            return Why(COMMAND, f"the Python inside the command does not arrive whole ({name}: {said})", "quoting")
        if at.script and Path(file.replace("\\", "/")).name == Path(at.script).name and Path(at.script).suffix.lower() not in (".py", ".pyw", ""):
            return Why(COMMAND, f"{at.script} is no Python file", "start", at.script)
        return Why(PROGRAM, f"{Path(file.replace(chr(92), '/')).name} has a {name}: {said}")
    if inline and own and INLINE.match(own[-1]) and name == "NameError":
        return Why(COMMAND, f"the Python inside the command does not arrive whole, or lacks an import ({said})", "quoting")
    if name == "ModuleNotFoundError" or name == "ImportError" and "No module named" in said:
        m = re.search(r"No module named ['\"]?([\w.]+)", said)
        return _module(at, m[1] if m else "", own[-1] if own else "", said)
    if name == "ImportError" and "attempted relative import" in said:
        return Why(COMMAND, "this file belongs to a package: it starts with python -m PACKAGE.NAME from the folder above", "relative", at.script)
    if name == "EOFError" and "reading a line" in said:
        return Why(PROGRAM, "it asks for something to be typed, and nothing (more) came. Give the answers as typed: [\"first line\", \"second line\"], with what \"python file\"; in a test, replace input by a function that gives the answers")
    if not own and name == "ImportError" and "Start directory is not importable" in said:
        return Why(COMMAND, "there is no such folder with tests here", "no tests", (re.search(r"importable: '([^']+)'", said) or ["", ""])[1])
    if name == "FileNotFoundError" and own:
        return _no_file(at, (re.search(r"No such file or directory: ['\"](.+?)['\"]$", said) or ["", ""])[1], own)
    if not own:
        return Why(COMMAND, f"the test program can not be called like this ({name}: {said})", "no tests") if at.testing else Why(UNSURE, f"{name}: {said}")
    return Why(PROGRAM, f"{Path(own[-1].replace(chr(92), '/')).name}: {name}{': ' + said if said else ''}"[:200])


def _module(at, module: str, importer: str = "", said: str = "") -> Why:
    """No module named x: started in the wrong place, not installed, or not written yet?"""
    top = module.split(".")[0]
    if not importer and (re.search(rf"-m\s+{re.escape(module)}(?!\w)", at.command) or at.testing and at.says(module)):      # the command itself names it
        home = at.homes(module)
        return Why(COMMAND, f"there is no module {module} to start from this folder", "no tests" if at.testing else "module", module) if home or top not in KNOWN else Why(MISSING, f"the Python package {top} is not installed here", "package", top)
    if at.root:
        homes = at.homes(module)
        if "is not a package" in said:
            return Why(PROGRAM, f"No module named {module}: {top} is a file, not a package")
        if homes:
            file = importer.replace("\\", "/")
            base = at.root.as_posix().rstrip("/") + "/"
            here = file[len(base):] if file.lower().startswith(base.lower()) else file
            started = "" if at.cwd is None or at.root == at.cwd else at.cwd.relative_to(at.root).as_posix() if at.root in at.cwd.parents else None
            script = Path(at.script).parent.as_posix().replace(".", "", 1) if at.script and not Path(at.script).is_absolute() else None
            looked = {started} if script is None or at.module else {"/".join(x for x in (started, script) if x)}
            if re.search(r"(?<!-m )\b(?:pytest|py\.test)\b", at.command):
                looked = set()                        # pytest by its own name does not look in the folder it was started in
            for home in homes:
                if home not in looked and (home == "" or here.startswith(home + "/") or INLINE.match(here)):
                    return Why(COMMAND, f"{module} is the project's own, but it is not found from where this was started", "module", module)
            for home in homes:
                if home in ("src", "lib", "python") and home not in looked:
                    return Why(COMMAND, f"{module} is the project's own and lies in {home}, which has to be named", "module", module)
            return Why(PROGRAM, f"{here or 'a file'} imports {module}, but it lies in {homes[0] or 'the main folder'}")
        if at.homes(top):
            return Why(PROGRAM, f"{module} does not exist in the project (yet)")
        asked = any(re.search(rf"(?<![\w-]){re.escape(top)}(?![\w-])", (at.root / f).read_text(encoding="utf-8", errors="replace"), re.I) for f in at.files if re.fullmatch(r"(?:.*/)?(?:requirements[\w-]*\.txt|pyproject\.toml|Pipfile|setup\.(?:py|cfg))", f))
        if top in KNOWN or top in sys.stdlib_module_names or asked:
            return Why(MISSING, f"the Python package {top} is not installed here", "package", top)
        return Why(PROGRAM, f"there is no {module} in the project, and it is no package the app knows: not written yet, or not installed")
    if top in KNOWN or top in sys.stdlib_module_names:
        return Why(MISSING, f"the Python package {top} is not installed here", "package", top)
    if at.cd or re.match(r"(?:.*/)?(?:tests?|scripts?|tools|bin)/", at.script or ""):
        return Why(COMMAND, f"{module} is not found from where this was started", "module", module)
    return Why(UNSURE, f"{module} is not found: started in the wrong folder, not installed, or not written yet", "module", module)


def _no_file(at, file: str, own: list) -> Why:
    """The program looks for a file: is it only started in the wrong folder, or did the command name the file wrong?"""
    crash = Why(PROGRAM, f"{Path(own[-1].replace(chr(92), '/')).name} does not find {file or 'a program it starts'}")
    if not file or INLINE.match(own[0]) and not at.root:
        return crash if not at.says(file) else Why(UNSURE, crash.why, "path", file)
    if not at.root:
        return Why(UNSURE, crash.why, "path", file) if at.cd or at.says(file) else crash
    if Path(file).is_absolute():
        return crash
    name = file.replace("\\", "/").removeprefix("./")
    if (at.cwd / name).exists():
        return crash
    if (at.root / name).is_file() and at.cwd != at.root:
        return Why(COMMAND, f"{file} is there, but not in the folder this was started in", "folder", file)
    if at.script and (at.cwd / at.script).parent != at.cwd and ((at.cwd / at.script).parent / name).is_file():
        return Why(COMMAND, f"{file} lies beside {at.script}: it has to be started in that folder", "folder", file)
    if at.says(name) and len([f for f in at.files if f.rsplit("/", 1)[-1] == name.rsplit("/", 1)[-1]]) == 1:
        return Why(COMMAND, f"{file} is in another folder", "path", file)
    return crash


# ---------- Node ----------
def _node(at, text: str, output) -> Why | None:
    m = re.search(r"Cannot find (?:module|package) '([^']+)'", text)
    if m:
        name = m[1].replace("\\", "/")
        if re.search(r"requireStack: \[\]", text) and at.says(name):
            return Why(COMMAND, f"there is no file {m[1]}", "script", name)
        if re.match(r"\.|/|[A-Za-z]:", name):
            return Why(PROGRAM, f"the program looks for {m[1]}, which is not there")
        return Why(MISSING, f"the Node package {m[1]} is not installed here", "package", m[1])
    if re.search(r"Missing script: ", text) or re.search(r"ENOENT[^\n]*package\.json|Could not read package\.json", text):
        return Why(COMMAND, "npm does not know this here: " + (re.search(r"(?:Missing script|ENOENT|Could not read)[^\n]*", text) or [""])[0][:120], "npm")
    if re.search(r"^\[eval\][:\d]", text, re.M) and "SyntaxError" in text:
        return Why(COMMAND, "the code inside the command does not arrive whole", "quoting")
    if re.search(r"^\s+at .*[\\/:\w.-]+\.(?:[cm]?js|tsx?|jsx):\d+:\d+\)?$", text, re.M) or re.search(r"^\S+\.(?:[cm]?js|tsx?):\d+\n", text, re.M):
        return Why(PROGRAM, "the program ends with an error: " + (re.search(r"^\w*Error[^\n]*", text, re.M) or [""])[0][:120])
    return None


# ---------- the shell ----------
def _shell(at, text: str, output) -> Why | None:
    for said, file, id_ in _ps(text):
        if not OURS.search(file):
            return Why(PROGRAM, f"{file}: {_short(said)}")
        if "NamedParameterNotFound" in id_ or re.search(r"parameter cannot be found that matches|PositionalParameterNotFound", said + id_):
            return Why(COMMAND, "PowerShell does not know this switch: " + _short(said), "bash")
        if re.search(r"PathNotFound|ItemNotFound", id_) or "because it does not exist" in said:
            return Why(COMMAND, _short(said), "path", (re.search(r"path '([^']+)'", said) or ["", ""])[1])
        if re.search(r"UnauthorizedAccess|PSSecurityException|PermissionDenied", id_) or re.search(r"running scripts is disabled|is denied", said):
            return Why(NOT_ALLOWED, _short(said))
    word = _unknown(at, text)
    if word is not None:
        return word
    m = re.search(r"^\S*(?:python[\d.]*|py)(?:\.exe)?[\"']?: can't open file ['\"]([^'\"]+)['\"]", text, re.M | re.I)
    if m:
        name = m[1].replace("\\\\", "/").replace("\\", "/")
        return Why(COMMAND, f"there is no file {name.rsplit('/', 1)[-1]} in that folder", "script", name) if at.says(name) else Why(PROGRAM, f"the program starts {name}, which is not there")
    m = re.search(r"^\S*(?:python[\d.]*|py)(?:\.exe)?: (?:Error while finding module specification for '([^']+)'|No module named ([\w.\-/\\]+))", text, re.M | re.I)
    if m:
        name = (m[1] or m[2]).rstrip(".")
        if name == "pytest":
            return Why(MISSING, "pytest is not installed here. Run the tests with what: tests; the app has a small runner of its own for simple pytest tests", "package", name)
        if not at.says(name.replace(".__main__", "")):
            return Why(PROGRAM, f"the program starts the module {name}, which is not there")
        if name.endswith(".py") or "/" in name or "\\" in name:
            return Why(COMMAND, "after -m stands a module without .py, or the file is started without -m", "module file", name)
        if name.endswith(".__main__") or "cannot be directly executed" in text:
            return Why(COMMAND, f"{name.removesuffix('.__main__')} is a package and can not be started by itself", "module", name.removesuffix(".__main__"))
        if name.split(".")[0] in KNOWN:
            return Why(MISSING, f"the Python package {name} is not installed here", "package", name)
        return Why(COMMAND, f"there is no module {name} to start from this folder", "module", name)
    if re.search(r"^(?:fatal: not a git repository|git: '[^']+' is not a git command|error: pathspec |fatal: pathspec )", text, re.M):
        return Why(COMMAND, text.strip().split("\n")[0][:160], "git")
    if not at.own_program():
        if re.search(r"^(?:ERROR: )?(?:Access is denied|Permission denied)|requires elevation|: Permission denied$", text, re.M):
            return Why(NOT_ALLOWED, "Windows or the system does not allow it")
        if re.search(r"^(?:The system cannot find the (?:file|path) specified|The filename, directory name, or volume label syntax is incorrect|File Not Found)|^\S+: (?:cannot access |cannot open |can't open |cannot stat )?[^\n]*: No such file or directory$", text, re.M):
            return Why(COMMAND, "a file or folder in the command is not there: " + (re.search(r"[^\n]*(?:cannot find|incorrect|Not Found|No such)[^\n]*", text) or [""])[0].strip()[:140], "path")
        if re.search(r"\b(?:unrecognized|unknown|invalid|illegal) (?:option|argument|switch|parameter)|Invalid switch|The syntax of the command is incorrect", text, re.I):
            return Why(COMMAND, "a switch in the command is wrong: " + (re.search(r"[^\n]*(?:option|argument|switch|parameter|syntax)[^\n]*", text, re.I) or [""])[0].strip()[:140], "usage")
    elif re.search(r"^(?:/bin/)?(?:sh|bash): (?:line )?\d+: \S+: Permission denied", text, re.M):
        return Why(COMMAND, "this file is not started by its name alone", "start")
    return None


def _unknown(at, text: str) -> Why | None:
    """The shell does not know a word. Only when the word stands in the command: a program can say the same about something it starts itself."""
    flat = " ".join(text.split())
    m = (re.search(r"The term '([^']+)' is not recognized as (?:the|a) name", flat) or re.search(r"'\"?([^'\"]+)\"?' is not recognized as an internal or external command", flat) or re.search(r"ObjectNotFound: \((.+?):String\) \[\], *CommandNotFound", flat)
         or re.search(r"^(?:\S*sh|/bin/sh)(?:: line)?:? ?\d*:? ([^\s:]+): (?:command )?not found", text, re.M) or re.search(r"^(?:\S*sh): (?:line )?\d+: ([^\s:]+): No such file or directory", text, re.M))
    if not m:
        return None
    word = m[1].strip()
    if word.lower() not in at.low:
        return Why(PROGRAM, f"the program itself calls {word}, which is not known here")
    name = word.replace("\\", "/").rsplit("/", 1)[-1]
    plain = re.sub(r"\.(?:exe|cmd|bat)$", "", name, flags=re.I).lower()
    if at.root and any(f.rsplit("/", 1)[-1].lower() == name.lower() for f in at.files) or re.search(r"\.(?:py|js|ps1|sh|bat|cmd)$", word, re.I):
        return Why(COMMAND, f"a file is not started by its name alone: {word}", "start", word)
    if plain in ("pytest", "py.test", "unittest", "pip", "pip3", "python3", "python", "py", "mypy", "ruff", "black"):
        return Why(COMMAND, f"{word} is not known by this name here", "word", plain)
    if plain in BASH or "=" in word or word.startswith(("$", "-", "(")) or plain in signs.CODE:
        return Why(COMMAND, f"{word} belongs to another shell or to code, it is no command here", "bash", word)
    if plain in {p.lower() for p in PROGRAMS}:
        return Why(MISSING, f"the program {word} is not on this PC", "program", word)
    near = build.difflib.get_close_matches(plain, ["python", "pytest", "node", "npm", "git", "pip"], 1, 0.75)
    if near:
        return Why(COMMAND, f"{word} is written wrong: {near[0]}?", "word", plain)
    return Why(MISSING, f"the program {word} is not on this PC", "program", word)


def _usage(at, text: str, output) -> Why | None:
    if not signs.USAGE.search(text) and not re.search(r"^\s*usage\b", text, re.I | re.M):
        return None
    line = (re.search(r"[^\n]*(?:error: |required|unrecognized|invalid|unknown|no such)[^\n]*", text, re.I) or re.search(r"[^\n]*usage[^\n]*", text, re.I) or [""])[0].strip()[:160]
    if not at.own_program():
        return Why(COMMAND, f"it is called in another way: {line}", "usage")
    if not re.search(r"^\s*usage\b", text, re.I | re.M):
        return None                                   # "invalid value 3": the program's own words about its own work
    if re.search(r"invalid choice|unrecognized arguments?|no such (?:command|option)|unknown (?:command|option|argument)", text, re.I):
        return Why(UNSURE, f"the program does not know this (called wrong, or not built in yet): {line}", "usage")
    return Why(COMMAND, f"the program is called in another way: {line}", "usage") if code_of(output) in (2, None) else Why(UNSURE, f"the program shows how it is called: {line}", "usage")


def _own(at, text: str, output) -> Why | None:
    last = text.strip().split("\n")[-1][:160]
    if at.script and last.lower().startswith(Path(at.script.replace("\\", "/")).name.lower() + ": "):
        return Why(PROGRAM, f"the program says no: {last}")
    if at.own_program():
        said = text.strip().split("\n")[-1][:160]
        return Why(PROGRAM, "the program ends with an error" + (f": {said}" if said else " and says nothing"))
    if re.search(r"\berror(?:\[E\d+\]| TS\d+|:)|\bBUILD FAILED\b|\d+ errors? generated|^\S+\.\w+:\d+:\d+:", text, re.M | re.I) and not at.testing:
        return Why(PROGRAM, (re.search(r"[^\n]*error[^\n]*", text, re.I) or ["it finds mistakes in the project"])[0].strip()[:160])
    if (found := signs.read(text)) and found["kind"] == "missing" and re.match(r"(?:Java|JDK|JRE|Node|Python|\.NET|Visual|Docker|Git|ffmpeg|the file)", found["what"]):
        return Why(MISSING, found["line"][:160], "program", found["what"])
    return None
