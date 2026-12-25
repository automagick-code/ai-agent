"""The tools of a job: every built-in tool of the app, and every program on this PC, seen the same way: a card (what goes in, how to see that it worked) and one call.
All calls go through the app's own desk: its gate (the Tools page) and its undo. Nothing here decides what is allowed."""
from __future__ import annotations

import os
import re
import shlex
import shutil
import sys
import time
from pathlib import Path

from .. import agent_tools, procs, shell
from ..errors import harmless
from ..policy import NotRun
from . import patience, signs

WINDOWS = os.name == "nt"
# what the app knows about its own tools beyond their description. once: a second call would do it twice. blank: an empty answer is fine.
MORE = {"run_command": {"blank": True}, "write_file": {"ok": "written"}, "edit_file": {"ok": "file"}, "delete": {"ok": "gone"}, "copy_to_clipboard": {"blank": True}, "read_clipboard": {"blank": True}, "read_file": {"blank": True},
        "list_folder": {"blank": True}, "search_files": {"blank": True}, "find_files": {"blank": True}}
HELP = ("--help", "-h", "/?", "help", "")
TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def own_programs() -> set[int]:
    """The app, what started it, and its model server. What a job started is not among them."""
    me = os.getpid()
    return {me, os.getppid(), *(p for p, name in procs.family(me).items() if re.search(r"llama", name, re.I))}


def house() -> list[str]:
    """What everybody who runs a command here must know about this PC."""
    out = ["Commands run in Windows PowerShell 5: no bash (no &&, no for f in, no printf, no diff FILE FILE); python is on the PATH. A Python file starts another program with subprocess.run([shutil.which(NAME), ...]): by the bare name Windows does not find a .cmd. "
           "Out-File, Set-Content and > put a mark at the start of a text file or write it as UTF-16: text files are made with \"write a file\" or with Python."] if WINDOWS else []
    if any(Path(sys.executable).parent.glob("python*._pth")):       # the portable Python that comes with the app
        out.append("The python here does not look in the current folder nor in the script's own folder for imports. Tests are started in the project's own folder: python -m unittest discover -s FOLDER_OF_THE_TESTS. "
                   "python -c and scripts that import files of the project begin with: import sys; sys.path.insert(0, '.')")
    return out


PORTABLE = any(Path(sys.executable).parent.glob("python*._pth"))
STARTS = re.compile(r"((?:^|[;&|\n(]|\bthen\b)\s*(?:&\s*)?(?:python3?|py)(?:\.exe)?\s+)(?=(?:\"[^\"\n]+\.pyw?\"|'[^'\n]+\.pyw?'|[^\s\"';|&-][^\s\"';|&]*\.pyw?)(?:\s|$|[;&|)]))", re.I)


UNITTEST = re.compile(r"((?:^|[;&|\n(]|\bthen\b)\s*(?:&\s*)?(?:python3?|py)(?:\.exe)?\s+)-m\s+unittest(?=\s|$|[;&|)])", re.I)


def beside(command: str) -> str:
    """python main.py -> the same, started so that it finds the files beside it (run_here.py)."""
    if "run_check.py" in command or "run_here.py" in command or "unittest_here.py" in command:
        return command
    command = STARTS.sub(lambda m: f'{m[1]}"{Path(__file__).with_name("run_here.py")}" ', command)
    return UNITTEST.sub(lambda m: f'{m[1]}"{Path(__file__).parents[2] / "tasks" / "unittest_here.py"}"', command)      # 12-24: his tests could not be started here the ordinary way


SKIP = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache"}


def listing(root, most: int = 90) -> list[str]:
    """Everything in the job's folder by name, also what is no text (12-23: 4 .memo files were not listed, so it made names up). Many of a kind: a few and how many."""
    root = Path(root) if root else None
    if not root or not root.is_dir():
        return []
    names, more = [], False
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        rel = Path(folder).relative_to(root).as_posix()
        here = [f if rel == "." else f"{rel}/{f}" for f in sorted(files) if not f.startswith(".")]
        kinds: dict = {}
        for f in here:
            kinds.setdefault(Path(f).suffix.lower(), []).append(f)
        for kind, rows in kinds.items():
            names += rows if len(rows) <= 25 else [*rows[:8], f"... and {len(rows) - 8} more {kind or 'files'} in {rel}"]
        if not files and not dirs:
            names.append(f"{rel}/ (empty folder)") if rel != "." else None
        if len(names) > most * 4:
            more = True
            break
    shown = names[:most]
    return [f"The folder {root} (paths are relative to it) holds: " + (", ".join(shown) or "nothing yet") + (f" and {len(names) - most}{'+' if more else ''} more" if len(names) > most else "")]


PLAIN = set("the a an and or for with from into this that file files folder folders text make get find sort more print help date time where start run open copy move code test tests python node git".split())


def named(job) -> list[str]:
    """Programs the user speaks of that are on this PC, with what they say about themselves: so nobody has to guess how they are called. Looked up once per job."""
    if job.d.get("programs") is None:
        found = {}
        for word in dict.fromkeys(re.findall(r"[A-Za-z][\w\-]{2,30}", str(job.d["wish"])[:3000])):
            if word.lower() in PLAIN or not job.box or len(found) >= 3:
                continue
            where = job.box.program(word)
            if where and not re.search(r"[\\/](?:Windows|WindowsApps)[\\/]|^/(?:usr/)?s?bin/", where, re.I):
                found[word] = ask_help(job.box, where)[:900]
        job.d["programs"] = found
    return [f"The program {n} is on this computer; it is started by its name, {n}." + (f" It says about itself: {' / '.join(h.splitlines())}" if h else "") for n, h in job.d["programs"].items()]


def ask_help(box, program: str) -> str:
    """What a program says about itself, "" when it says nothing (or when starting it needs a yes)."""
    best = ""
    for word in [h for h in HELP if h]:
        card = {"name": "help", "kind": "program", "program": program, "inputs": {}, "call": [word]}
        try:
            if box.gate(card, {}):
                return ""
        except ValueError:
            return ""
        got = box.call(card, {}, quiet=20)
        text = "" if (said := bare(got.text)) == "(done, no output)" else said
        if got.state in ("ok", "news", "error") and len(text) > len(best) and not signs.read(text):
            best = text
        if re.search(r"usage|options|arguments", text, re.I) and len(text) > 40:
            return text
    return best


def built_in() -> dict[str, dict]:
    out = {}
    for _action, spec in agent_tools.SPECS:
        f = spec["function"]
        need = f["parameters"].get("required") or []
        out[f["name"]] = {"name": f["name"], "kind": "app", "about": f["description"], "inputs": {n: {"type": p["type"], "need": n in need} for n, p in f["parameters"]["properties"].items()}, **MORE.get(f["name"], {})}
    return out


def bare(text: str) -> str:
    """What the program itself said, without the app's remarks around it."""
    return re.sub(r"\n?\[(?:Files in |You ran exactly this|Automatic fix used|It ended well, said nothing)[^\n]*\]", "", re.sub(r"^exit code \d+[^\n]*\n", "", str(text or ""))).strip()


INLINE = re.compile(r"^(\s*(?:(?:cd|Set-Location)\s+[^;&|\n]+;\s*)?)(?:&\s*)?[\"']?(?:python3?|py)(?:\.exe)?[\"']?\s+-c\s+([\"'])(.*)\2\s*$", re.S | re.I)


def inline(command: str) -> tuple[str, str] | None:
    """(what stands before it, the code) of a command that is one long python -c "...". Its line breaks and quotes rarely survive the shell (12-23: lines\\n as text, read as drive n:)."""
    m = INLINE.match(str(command or ""))
    if not m:
        return None
    code = m[3]
    ways = [code, code.replace('\\"', '"'), code.replace('`"', '"').replace('""', '"')]
    ways += [x for w in ways if "\n" not in w for x in (unline(w), w.replace("\\n", "\n"))]
    for way in ways:
        try:
            compile(way, "x", "exec")
        except (SyntaxError, ValueError):
            continue
        return (m[1], way) if "\n" in way.strip() or way != code else None      # one plain line: as it is
    return None


def is_python(code: str) -> bool:
    try:
        compile(code, "x", "exec")
        return True
    except (SyntaxError, ValueError):
        return False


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


def no_script(command: str, folder) -> str:
    """The script this command starts, when it does not exist (12-23: "python save.py", three times, and nobody had written it)."""
    m = re.match(r"\s*(?:&\s*)?(?:python3?|py|node)(?:\.exe)?\s+[\"']?([^\s\"']+\.(?:py|js))\b", str(command or ""), re.I)
    return m[1] if m and folder and not (Path(folder) / m[1]).exists() else ""


class Once:
    """The settings, for one call he said yes to himself: what is switched off or asks first is open for exactly this call. What he locked, and what is never allowed, stays shut."""

    def __init__(self, real) -> None:
        self.real = real

    def __call__(self, id_: str):
        value = self.real(id_)
        return "yes" if str(id_).startswith(("do.", "file.", "tool.")) and value in ("no", "ask", "think", "later", "off") else value

    def __getattr__(self, name):
        return getattr(self.real, name)


class Answer:
    """What a call brought. state: ok, news (it worked, and the news is bad: tests failed, nothing found), error, held (not allowed now), window, question, silent."""

    def __init__(self, state: str, text: str, seconds: float = 0) -> None:
        self.state, self.text, self.seconds = state, text, seconds


class Box:
    def __init__(self, execute, gate=lambda name, args: None, *, cards: dict | None = None, load=lambda name: None, keep=lambda name, card: None, after=lambda *a: "", desk=None,
                 stopped=lambda: False, say=lambda text: None, quiet: float = 0, asks: float = 0, look: float = 2.0) -> None:
        """execute(name, args) -> text, raises ValueError; gate as in agent_tools. load / keep: cards of programs the app learned. desk: the runner, so commands get patience in place of a clock."""
        self.execute, self.asked_gate, self.load, self.keep, self.after, self.desk = execute, gate, load, keep, after, desk
        self.cards, self.stopped, self.say, self.quiet, self.asks, self.look = {**built_in(), **(cards or {})}, stopped, say, quiet, asks, look

    place = None                                      # where scripts of the job are kept

    def card(self, name: str) -> dict | None:
        """The card of a built-in tool, or one that was learned."""
        name = str(name or "").strip()
        return self.cards.get(name) or self.load(name)

    @staticmethod
    def program(name: str) -> str:
        """Where this program is, or ""."""
        name = str(name or "").strip().strip("\"'")
        if re.search(r"[\\/]", name) and Path(name).is_file():
            return name
        return shutil.which(name) or ""

    def learned(self, card: dict) -> None:
        self.cards[card["name"]] = card
        self.keep(card["name"], card)

    def typed(self, card: dict, args: dict) -> tuple[dict, list[str], list[str]]:
        """(the inputs in the right kind, the needed ones that are not there, what is wrong with others)."""
        out, bad = {}, []
        for name, value in (args or {}).items():
            spec = card["inputs"].get(name)
            if spec is None:
                bad.append(f"there is no input {name}")
                continue
            kind = spec.get("type") or "string"
            if value is None or value == "" and name != "content" and kind != "string":
                continue
            if kind in ("integer", "number") and isinstance(value, str) and re.fullmatch(r"\s*-?\d+(\.\d+)?\s*", value):
                value = float(value) if kind == "number" else int(float(value))
            elif kind == "boolean" and isinstance(value, str) and value.lower() in ("true", "false", "yes", "no"):
                value = value.lower() in ("true", "yes")
            elif kind == "array" and isinstance(value, str):
                value = [value]
            elif kind == "string" and isinstance(value, (int, float)) and not isinstance(value, bool):
                value = str(value)
            if not isinstance(value, TYPES[kind]) or isinstance(value, bool) and kind != "boolean":
                bad.append(f"{name} must be a {kind}, not {str(value)[:60]!r}")
                continue
            if spec.get("from") and value not in spec["from"]:
                bad.append(f"{name} must be one of {', '.join(map(str, spec['from']))}, not {str(value)[:60]!r}")
                continue
            out[name] = value
        gone = [n for n, spec in card["inputs"].items() if spec.get("need") and (n not in out or out[n] == "" and n not in ("content", "new_text"))]
        return out, gone, bad

    def line(self, card: dict, args: dict) -> str:
        """The command of a program's card, its values quoted: a value can not bring a command of its own."""
        def quote(value) -> str:
            text = str(value)
            if "\n" in text or "\r" in text or "\0" in text:
                raise ValueError("a line break can not go into a command")
            return "'" + text.replace("'", "''") + "'" if WINDOWS else shlex.quote(text)
        parts = [("& " if WINDOWS else "") + quote(card["program"])]
        for piece in card.get("call") or []:              # ["--in", "{file}"] : left out when its input was not given
            piece = [piece] if isinstance(piece, str) else list(piece)
            blanks = [b for p in piece for b in re.findall(r"\{(\w+)\}", p)]
            if any(args.get(b) in (None, "", False) for b in blanks):
                continue
            for p in piece:
                whole = re.fullmatch(r"\{(\w+)\}", p)
                if whole and args[whole[1]] is True:      # a switch: the word before it says it all
                    continue
                parts.append(quote(re.sub(r"\{(\w+)\}", lambda m: str(args[m[1]]), p)))
        return " ".join(parts)

    def as_call(self, card: dict, args: dict) -> tuple[str, dict]:
        """What really goes over the desk."""
        if card.get("kind") == "program":
            return "run_command", {"command": self.line(card, args), **({"cwd": card["cwd"]} if card.get("cwd") else {})}
        real = dict(args)
        if card["name"] == "run_command" and (found := inline(real.get("command"))):
            real["command"] = f'{found[0]}python -c "{found[1]}"'      # real line breaks: this is what the gate reads and he sees
        return card["name"], real

    def as_file(self, command: str) -> str:
        """Long Python in a command goes over a file of the app: no quoting, no line that is too long."""
        found = inline(command)
        if not found:
            return command
        from . import checks
        return f'{found[0]}python "{(file := checks.script(None, found[1], self.place)).parent / "run_check.py"}" "{file}"'

    @staticmethod
    def who(line: str) -> str:
        """The names of the programs with these numbers."""
        table = procs._table()
        rows = [f"{table[int(n)][1]} ({n})" for n in dict.fromkeys(re.findall(r"\b\d{2,7}\b", line)) if int(n) in table]
        return ": " + ", ".join(rows) if rows else ""

    @staticmethod
    def protect(command: str) -> None:
        """Nobody stops this app or its model server, whatever the settings say (12-23: to free a port, the model picked the app itself)."""
        if not re.search(r"\b(?:taskkill|tskill|Stop-Process|spps|pkill|killall|kill)\b|\bos\.kill\(|\.(?:kill|terminate)\(\)", command, re.I):
            return
        own = {str(p) for p in own_programs()}
        if own & set(re.findall(r"\b\d+\b", command)) or re.search(r"\b(?:pythonw|llama-server|local.?agent)\b|(?:/IM|-Name|-n|killall|pkill)\s+[\"']?python", command, re.I):
            raise NotRun("this would stop the app you are working in (or its model). That is never allowed. Name the number of the one program that is meant, and make sure it is another one")

    def gate(self, card: dict, args: dict) -> dict | None:
        if callable(card.get("run")):                 # a tool of the app's own code: "leaves" on its card makes it wait for a yes (use_tool, step allowed)
            return None
        name, real = self.as_call(card, args)
        asks = self.asked_gate(name, real) if name != "run_command" else None
        if name == "run_command":
            line = str(real.get("command") or "")
            self.protect(line)
            stops = re.search(r"\b(?:taskkill|tskill|Stop-Process|spps|pkill|killall)\b|(?:^|[;&|]\s*)kill\s+-?\w", line, re.I)
            try:
                asks = self.asked_gate(name, real)
            except NotRun as exc:
                if not (stops and str(exc).startswith("Think twice")):      # a second thought is not enough for this one: he is asked
                    raise
            if asks is None and stops:
                asks = {"summary": "May I stop this program? I did not start it" + self.who(line), "detail": line}      # somebody may be working with it: always his word
        return asks

    def call_once(self, card: dict, args: dict, quiet: float = 0) -> Answer:
        """A call his settings do not allow, after his own yes to exactly this one."""
        access = getattr(self.desk, "access", None)
        if access is None:
            return self.call(card, args, quiet)
        real = access.opt
        access.opt = Once(real)
        try:
            return self.call(card, args, quiet)
        finally:
            access.opt = real

    def call(self, card: dict, args: dict, quiet: float = 0) -> Answer:
        name, real = self.as_call(card, args)
        asked = real
        if name == "run_command":                     # a file changed twice in one second would run in its old form from Python's own copy
            asked = dict(real)
            real["command"] = self.as_file(real.get("command"))
            if PORTABLE:
                real["command"] = beside(str(real["command"] or ""))
            real["env"] = {"PYTHONDONTWRITEBYTECODE": "1", **(real.get("env") or {})}
        t0 = time.monotonic()
        watcher = patience.Patience(quiet or self.quiet or patience.QUIET, self.asks or patience.ASKS, stopped=self.stopped, say=self.say, look=self.look)
        if self.desk is not None:
            self.desk.patient = watcher
        try:
            text = str(card["run"](**args)) if callable(card.get("run")) else str(self.execute(name, real))
            state = "window" if "It opened a window and is still running" in text[:300] else "ok"
        except NotRun as exc:
            return Answer("held", str(exc))
        except shell.Hung as exc:
            state, text = {"user": "stopped"}.get(exc.why, exc.why), str(exc)
        except Exception as exc:
            text = str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__}: {exc}"
            state = "news" if self.news(card, name, asked, text) else "error"
        finally:
            if self.desk is not None:
                self.desk.patient = None
        try:
            self.after(name, asked, state in ("ok", "news", "window"), text)
        except Exception:                             # book-keeping never stops the work
            pass
        return Answer(state, text, round(time.monotonic() - t0, 1))

    @staticmethod
    def news(card: dict, name: str, args: dict, text: str) -> bool:
        """It did its work, and what it says is not nice: a failed test is a result, not a broken tool."""
        if re.search(r"\bRan 0 tests in|NO TESTS RAN|no tests ran|collected 0 items", text):
            return False                              # nothing was tested: that is no result (12-24: called from the wrong folder, "ended well")
        if card.get("news") and re.search(card["news"], text, re.I | re.S):
            return True
        if name == "run_command" and harmless(name, args, text):
            return True
        return bool(re.search(r"\bRan \d+ tests? in |\b\d+ (?:failed|passed)\b.*\bin [\d.]+ ?s|Tests:\s+\d+ failed", text)) and not re.search(r"ModuleNotFoundError|ImportError", text)


def checkpoint(box, name: str) -> str:
    """The number of a point to go back to. Not its name: two points with nothing between them share one place, and the later name wins."""
    try:
        m = re.search(r"\((\d+)\)", str(box.execute("undo", {"op": "checkpoint", "name": name})))
    except Exception:
        return ""
    return m[1] if m else ""


def happened(card: dict, args: dict):
    """True / False: whether a call whose answer was lost did its work. None = it can not be seen."""
    look = card.get("happened")
    if callable(look):
        return look(**args)
    if card.get("ok") == "written":
        try:
            return Path(args["path"]).read_text(encoding="utf-8").strip() == str(args.get("content") or "").strip()
        except (OSError, KeyError, UnicodeDecodeError):
            return False
    if card.get("ok") == "gone":
        return not Path(args["path"]).exists()
    return None


def proof(card: dict, args: dict, expect: dict, text: str, root) -> str:
    """"" when the call did what it says, else what is not so. expect: {"file", "has", "not"}."""
    full = lambda p: Path(p) if Path(p).is_absolute() else Path(root or ".") / p   # noqa: E731
    if card.get("ok") == "gone" and full(args["path"]).exists():
        return f"it said ok, but {args['path']} is still there"
    if card.get("ok") in ("written", "file") and not full(args["path"]).is_file():
        return f"it said ok, but {args['path']} is not there"
    if expect.get("file"):
        path = full(expect["file"])
        if not path.exists():
            return f"it said ok, but {expect['file']} is not there"
        if path.is_file() and not path.stat().st_size:
            return f"it said ok, but {expect['file']} is empty"
    if expect.get("has") and not re.search(expect["has"], text, re.I | re.S):
        return f"its answer does not contain \"{expect['has'][:80]}\""
    if expect.get("not") and re.search(expect["not"], text, re.I | re.S):
        return f"its answer contains \"{re.search(expect['not'], text, re.I | re.S)[0][:80]}\""
    if not text.strip() and not card.get("blank") and not expect:
        return "it said nothing at all"
    return ""
