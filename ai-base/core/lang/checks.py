"""How the app sees that something is right: a command that ends well (and says something), or a file that is there (and holds something). Never the model's word.
Only when it is a matter of taste the user is the check."""
from __future__ import annotations

import ast
import hashlib
import os
import re
import tempfile
import uuid
from pathlib import Path

from .. import kinds
from . import peek, signs, tools
from .ask import RAW, B, T, o

SHAPE = o(says=T, python=RAW, command={**RAW, "maxLength": 1500}, path={**RAW, "maxLength": 300}, has={**RAW, "maxLength": 200}, only_taste=B)
HOW = ("The check: fill in ONE of python, command, path; the others stay \"\". - says: one short sentence to the user, who knows no programs: what is so now in his files. Nothing about the check itself. "
       "- python: the lines of a small Python program themselves (not a file name, not \"python x.py\"). They look at the real result: open the files, import and use the project's code, run a program with subprocess; and they end with asserts (assert WHAT MUST BE TRUE, \"what is wrong\"). "
       "The app writes them to a file and runs them in the job's folder; imports from there work. The best check for how something behaves: what it does counts, not how it is written, and nothing the user did not ask for (an order, a first line, a wording). "
       "- command: one plain call of a program that is there already (the tests, the program itself); it is right when it ends without an error. - path: a file that must be there. "
       "- has: words that must stand in the file or the output, copied exactly; \"\" = none needed. - only_taste: true only when no program can tell and the user must look. A check ends by itself and changes nothing.")


def norm(check: dict) -> dict:
    """The form the model fills in -> how it is run. In place."""
    if "how" in check or not check:
        return check
    if len(says := " ".join(str(check.get("says") or "").split())) > 40 and says[-60:] in " ".join(HOW.split()):      # our own words back
        check["says"] = ""
    code = check.pop("python", "") or ""
    taste = check.pop("only_taste", False)
    check["how"] = "python" if len(code.strip()) > 12 else "command" if (check.get("command") or "").strip() else "file" if (check.get("path") or "").strip() else "user" if taste else ""
    if check["how"] == "python":
        fence = re.match(r"\s*```(?:python)?\n(.*?)```", code, re.S)
        check["command"], check["path"] = fence[1] if fence else code, ""
    for key in ("command", "path", "has"):
        check[key] = (check.get(key) or "").rstrip("\n") if key != "path" else (check.get(key) or "").strip()
    return check


WINDOWS = tools.WINDOWS


_MAKES = re.compile(r"(?:^|[;&|({]\s*|\bdo\s+)(?:mkdir|md|New-Item|ni|Set-Content|Add-Content|Out-File|Copy-Item|Move-Item|Rename-Item|Expand-Archive|cp|mv|copy|move|ren|touch|tee)\b|(?<![\d&=\-<>])>{1,2}\s*(?!nul\b|\$null|/dev/null)[\"']?[\w./\\$:-]*\.\w{1,5}\b|\.write_(?:text|bytes)\(|open\([^)]*,\s*[\"'][wax]", re.I | re.M)


def always_fails(code: str) -> tuple[str, bool]:
    """(the code without a last line that always ends it as wrong, whether anything that decides is left). 12-23: four asserts, then sys.exit("count() missing"): nobody could pass that."""
    tree, cut = ast.parse(code), False
    lines = code.splitlines()
    while tree.body:
        last = tree.body[-1]
        call = last.value if isinstance(last, ast.Expr) and isinstance(last.value, ast.Call) else None
        ends = call and ast.unparse(call.func) in ("sys.exit", "exit", "quit", "SystemExit") and call.args and not (isinstance(call.args[0], ast.Constant) and call.args[0].value in (0, None, False)) and isinstance(call.args[0], ast.Constant)
        if not (ends or isinstance(last, ast.Raise)):
            break
        tree.body.pop()
        cut, lines = True, [*lines[:last.lineno - 1], lines[last.lineno - 1].encode()[:last.col_offset].decode().rstrip("; ")]
    return ("\n".join(lines).rstrip() if cut else code), bool(tree.body) and any(isinstance(n, (ast.Assert, ast.Raise)) or isinstance(n, ast.Call) and "exit" in ast.unparse(n.func) for n in ast.walk(tree))


def wrong_with(check: dict) -> str:
    """Can the app use this check? "" or why not."""
    how = norm(check).get("how")
    if re.search(r"\"(?:says|how|path|goal)\"\s*:", check.get("has") or ""):      # it ran on into the next field: no words were meant
        check["has"] = ""
    if "unittest" in (check.get("command") or "") and how == "command" and re.search(r"\btest_\w+", check.get("has") or ""):       # it names the tests only with -v
        check["has"] = re.search(r"\btest_\w+", check["has"])[0]
        if not re.search(r"\s-v\b", check["command"]):
            check["command"] = re.sub(r"(unittest(?:\s+discover)?)", r"\1 -v", check["command"], count=1)
    prose = re.match(r"\s*In [^\n]{0,200}?\brun:?\s+(.+)", check.get("command") or "", re.S)
    if prose:                                         # "In FOLDER, run: python x.py"
        check["command"] = re.sub(r"\.\s+[A-Z][^\n]*$", "", prose[1]).strip("` ")
    if how == "file" and len((check.get("command") or "").strip()) > 3 and not re.match(r"\s*(?:type|cat|Get-Content|gc|dir|ls)\b", check["command"], re.I):
        check["how"] = how = "command"                # it wrote a command and called it a file
    if how == "command" and re.match(r"\s*(?:import|from)\s+\w+|\s*(?:assert|print)\b", check.get("command") or ""):
        check["how"] = how = "python"                 # Python lines, called a command
    if how == "user" and len(check.get("says") or "") > 400:
        return "says is one short sentence"
    if how == "python":
        code = check.get("command") or ""
        try:
            compile(code, "check.py", "exec")
        except (SyntaxError, ValueError) as exc:
            return f"python holds no valid Python: {exc}"
        if not re.search(r"\bassert\b|sys\.exit|raise |check=True|unittest", code):
            return "it can not fail: end with an assert that says how it must be"
        shorter, decides = always_fails(code)
        if shorter != code:
            if not decides:
                return "this always fails, whatever is there: use assert WHAT MUST BE TRUE"
            check["command"] = code = shorter
        check["has"] = ""                             # the assert says it; words to find beside it only made checks nobody can pass (12-23: prints crash or ok, "has": crash + exported)
        if re.search(r"\.(?:py|js|ts)[\"'][^\n]{0,40}\)?\.read|\.(?:py|js|ts)[\"']\)\.read_text", code) and not re.search(r"\bnot in\b|subprocess|runpy|importlib|\.count\(", code) and not re.search(r"^\s*from (?!__future__|pathlib|datetime|json|os|sys|re)\w+", code, re.M):
            return "this reads how the code is written: look at what it does, run it or import it and use it"
        acts, _ = kinds.look(f'python -c "{code}"', Path("."))
        bad = set(acts) & {"delete", "send", "install", "packages", "admin", "registry", "stop", "power"}
        made = re.search(r"\.write_(?:text|bytes)\(|open\([^)]*,\s*[\"'][wax]|shutil\.(?:copy|move|rmtree)|os\.(?:mkdir|makedirs|remove|rename)\(|\.(?:mkdir|unlink|rename)\(", code) if "tempfile" not in code else None      # files of its own in a temporary folder are fine
        return f"a check only looks, it may not change anything: {', '.join(bad) or made[0].strip()}" if bad or made else ""
    if how == "command":
        if len((check.get("command") or "").strip()) < 3:
            return "the check has no command"
        acts, _ = kinds.look(check["command"], Path("."))
        bad = set(acts) & {"delete", "discard", "send", "install", "packages", "admin", "registry", "stop", "power", "commit"}
        if bad:
            return f"a check may not do this: {', '.join(sorted(bad))}"
        made = _MAKES.search(check["command"])        # 12-23: "mkdir texts" as the check for "the folder texts is there"
        return f"a check only looks, it may not make or change anything: {made[0].strip()}" if made else ""
    if how == "file":
        if re.search(r"\.(?:py|js|ts)$", check.get("path") or "") and len(check.get("has") or "") > 60:
            return "this reads how the code is written: look at what it does, run it or import it and use it"
        return "" if (check.get("path") or "").strip() else "the check names no file"
    if how == "program":                              # made by the app only: is it on this PC?
        return "" if check.get("path") else "which program?"
    return "" if how == "user" and check.get("says") else "fill in python, command or path"


def of_program(name: str) -> dict:
    """The app's own check for something that was got: a program is found, a package can be imported."""
    m = re.match(r"(?:the )?(Python|Node) package (\S+)", name, re.I)
    if m and m[1].lower() == "python":
        return {"says": f"the package {m[2]} can be imported", "how": "command", "command": f"python -c \"import sys; sys.path.insert(0, '.'); import {m[2].split('.')[0]}; print('ok')\"", "path": "", "has": "ok"}
    if m:
        return {"says": f"the package {m[2]} can be loaded", "how": "command", "command": f"node -e \"require('{m[2]}'); console.log('ok')\"", "path": "", "has": "ok"}
    return {"says": f"{name} is on this computer", "how": "program", "command": "", "path": re.sub(r"^the (?:program|file) ", "", name), "has": ""}


def installed(job, name: str) -> bool:
    """On the PATH, or in the list of installed programs."""
    from . import pc
    word = re.split(r"\s+\d|\s*[<>=]", name)[0].strip()
    if job.box and (job.box.program(word) or job.box.program(word.replace(" ", ""))):
        return True
    try:
        rows = pc.ThisPC(job.box).open("programs", "")["parts"] if WINDOWS and job.box else []
    except ValueError:
        return False
    return any(re.search(rf"(?mi)^\d+\| {re.escape(word)}\b", part) for part in rows)


def same(a: dict, b: dict) -> bool:
    return all((a.get(k) or "").strip() == (b.get(k) or "").strip() for k in ("how", "command", "path", "has")) and a.get("how") != "user"


def words(check: dict) -> str:
    if check.get("form"):                             # made of blanks: what is run and what must come out stands in "says"
        return check.get("says") or ""
    if check["how"] in ("command", "python"):
        return f"{check.get('says') or ''} [{check['command'].strip()[:300 if check['how'] == 'command' else 1500]}]" + (f" must say \"{check['has']}\"" if check.get("has") else "")
    return f"{check.get('says') or ''}" + (f" [{check['path']} is there" + (f" and holds \"{check['has'][:200]}\"" if check.get("has") else "") + "]" if check["how"] == "file" else "")


def plain(check: dict) -> str:
    """For the user: what it shows, and the command only when it is a short one."""
    line = (check.get("command") or "").strip()
    return (check.get("says") or "it was looked at") + (f" ({line})" if check["how"] == "command" and len(line) < 90 else "")


def _holds(text: str, has: str) -> bool:
    flat = lambda t: " ".join(t.split()).lower()   # noqa: E731
    words_ = flat(has).split()                        # "apple pear plum 1.20 1.50 0.80": all there, in a table (12-23)
    return flat(has) in flat(text) or len(words_) >= 4 and any(ch.isdigit() for ch in has) and all(re.search(rf"(?<!\w){re.escape(w.strip(',;|'))}(?!\w)", flat(text)) for w in words_ if w.strip(",;|"))


def run(s, check: dict) -> tuple[str, str, dict | None]:
    """(right | wrong | broken | need, what it said, the need). broken = the check itself does not work."""
    job = s.job
    if check["how"] == "user":
        said = s.ask_user(f"Please look: {check['says']}" + (f"\nJust now: {s.d['last']['what'][:200]}" if s.d.get("last") else "") + f"\n(Try {len(s.d.get('tries') or []) or 1}) Is it right? Say yes, or what is wrong.", ["yes"], "taste")
        from .pieces.use_tool.v1 import yes
        if yes(said):
            return "right", "you said yes", None
        s.job.d["rules"].append(said)
        return "wrong", f"the user says: {said}", None
    if check["how"] == "program":
        there = installed(job, check["path"])
        return ("right" if there else "wrong"), f"{check['path']} is {'' if there else 'not '}on this computer", None
    if check["how"] == "file":
        path = Path(check["path"]) if Path(check["path"]).is_absolute() or not job.root else job.root / check["path"]
        if not path.exists():
            return "wrong", f"{check['path']} is not there", None
        if path.is_dir():
            return ("right", f"{check['path']} is there", None) if any(path.iterdir()) else ("wrong", f"the folder {check['path']} is empty", None)
        if not path.stat().st_size:
            return "wrong", f"{check['path']} is empty", None
        if check.get("has") and not _holds(path.read_text(encoding="utf-8", errors="replace"), check["has"]):
            return "wrong", f"{check['path']} does not hold \"{check['has'][:200]}\"", None
        return "right", f"{check['path']} is there" + (f" and holds \"{check['has'][:60]}\"" if check.get("has") else ""), None
    card, line = job.box.card("run_command"), check["command"]
    if check["how"] == "python":
        file = script(job, check["command"])
        line = f'python "{file.parent / "run_check.py"}" "{file}"'
    call = {"command": line, **({"cwd": str(job.root)} if job.root else {})}
    try:
        asks = job.box.gate(card, call)
        if asks:
            from .pieces.use_tool.v1 import yes
            if not yes(s.ask_user(f"May I run this to see whether it is right?\n{check['command']}", ["yes", "no"], "yes")):
                return "broken", "you did not want this check", None
    except tools.NotRun as exc:
        return "broken", f"the settings do not allow this check: {exc}"[:400], None
    got = job.box.call(card, call)
    if got.state == "stopped":
        from .engine import Stopped
        raise Stopped()
    text = tools.bare(got.text)
    if check["how"] == "python" and re.search(r"created [1-9]|changed [1-9]|deleted [1-9]", got.text):
        try:                                          # what our own look left behind goes away again
            job.box.execute("undo", {"op": "back"})
        except Exception:
            pass
    s.d["failing"] = sorted(failing(text))            # from all of it: what goes on is cut
    if got.state == "ok":
        if check["how"] == "python" and text in ("", "(done, no output)") and re.search(r"\bassert\b|sys\.exit", check["command"]):
            return "right", "every line of it holds", None                    # its asserts are the check; words it does not print were a slip
        if check.get("has") and text in ("", "(done, no output)"):
            return "broken", f"it ends without an error and says nothing, but the check wants to read \"{check['has'][:100]}\": the command must print that itself, or has must be empty", None
        if check.get("has") and not _holds(text, check["has"]):
            return "wrong", f"it ran, but does not say \"{check['has'][:200]}\". It says:\n{signs.last_words(text)}", None
        return "right", signs.last_words(text, 300) or "it ends without an error", None
    if got.state in ("silent", "question", "window"):
        return "broken", signs.last_words(got.text, 600), None
    lost = re.search(r"can't open file '([^']+)'", text)
    if lost and Path(lost[1].replace("\\\\", "/")).name.lower() not in f"{s.args.get('goal')} {s.job.d['wish']}".lower():      # it calls a script nobody spoke of
        return "broken", f"there is no {Path(lost[1].replace(chr(92) * 2, '/')).name} here: {signs.last_words(text, 300)}", None
    if check["how"] == "python":
        frames = re.findall(r'File "([^"]+)", line \d+', text)
        slip = re.search(r"^(?:NameError|UnboundLocalError|SyntaxError|IndentationError|TypeError: unsupported operand)[: ].+", text, re.M)
        if slip and frames and re.match(r"check-\w+\.py$", re.split(r"[\\/]", frames[-1])[-1]):
            return "broken", f"the check itself has a mistake: {slip[0][:300]}", None
    sign = signs.read(text)
    if sign and sign["kind"] in ("missing", "broken", "user") and not _own(s, sign["what"]):
        return "need", signs.last_words(text), {"kind": sign["kind"], "what": sign["what"], "line": sign["line"]}
    if signs.busy(text) and re.search(r"HTTP|connect", text):
        return "need", signs.last_words(text), {"kind": "broken", "what": "the network or a server does not answer", "line": text[-200:]}
    if "<string>" in text and "SyntaxError" in text or "ParserError" in text:
        return "broken", signs.last_words(text), None
    return "wrong", signs.last_words(text, 4000 if s.d["failing"] else 1500), None


RUNNER = '''"""Runs a small program or a check. When it fails it also shows the values at that moment, so everybody sees what was compared (12-23: it looked at line 1 in place of line 2, and nobody could tell).
Beside it lies a .steps file: what the first lines put into which name. Who mends a program must see what it saw (12-23: "len(digits) == 11" for a number of 12 digits, eight tries)."""
import os, subprocess, sys, traceback, types

sys.path.insert(0, os.getcwd())
for entry in sorted(os.scandir("."), key=lambda x: x.name)[:200]:      # "import report" finds shop/report.py as well (at the end: whatever has the same name comes first)
    if entry.is_dir() and not entry.name.startswith((".", "_")) and any(n.endswith(".py") for n in os.listdir(entry.path)):
        sys.path.append(os.path.abspath(entry.path))
sys.dont_write_bytecode = True
heard, talk = [], subprocess.Popen.communicate


def listen(self, *more, **named):                     # a check that only reads what a program prints hides why it failed (12-23: "No module named fancytable" was never seen, and the program was rewritten without it)
    out = talk(self, *more, **named)
    if self.returncode and out[1]:
        heard.append(f"{self.args} ended with {self.returncode} and said:\\n" + (out[1] if isinstance(out[1], str) else out[1].decode("utf-8", "replace")).strip()[-1500:])
    return out


subprocess.Popen.communicate = listen
import glob
if glob.glob(os.path.join(os.path.dirname(sys.executable), "python*._pth")):      # the portable Python does not find the files beside a program
    start = subprocess.Popen.__init__
    HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_here.py")

    def beside(self, args, *more, **named):
        if isinstance(args, (list, tuple)) and len(args) > 1 and "python" in os.path.basename(str(args[0])).lower() and str(args[1]).lower().endswith(".py"):
            args = [args[0], HERE, *args[1:]]
        start(self, args, *more, **named)
    subprocess.Popen.__init__ = beside
if os.name == "nt":                                   # Windows finds NAME.cmd only when a shell looks for it (12-23: a program that was there was "not found" by every check)
    import shutil
    begin = subprocess.Popen.__init__

    def found(self, args, *more, **named):
        if isinstance(args, (list, tuple)) and args and not named.get("shell") and shutil.which(str(args[0])):
            args = [shutil.which(str(args[0])), *args[1:]]
        begin(self, args, *more, **named)
    subprocess.Popen.__init__ = found
PROJECT, first = os.getcwd(), subprocess.Popen.__init__


def at_home(self, args, *more, **named):              # a check starts "main.py" with its own folder of samples as cwd: the program stands in the project (12-24: five right changes were thrown away for that)
    where = named.get("cwd")
    if where and isinstance(args, (list, tuple)) and len(args) > 1:
        args = list(args)
        for i in (0, 1):
            a = str(args[i])
            if a.lower().endswith((".py", ".js", ".ps1", ".bat", ".cmd")) and not os.path.isabs(a) and not os.path.exists(os.path.join(str(where), a)) and os.path.isfile(os.path.join(PROJECT, a)):
                args[i] = os.path.join(PROJECT, a)
    first(self, args, *more, **named)


subprocess.Popen.__init__ = at_home
path = sys.argv[1]
sys.argv = [path]                                     # unittest.main() reads it: the path was taken for the name of a test
me = types.ModuleType("__main__")
sys.modules["__main__"] = me
names = me.__dict__
names["__file__"] = path
import unittest
ran, main_ = [], unittest.main


class Main(main_):
    def __init__(self, *more, **named):
        ran.append(1)
        super().__init__(*more, **named)


unittest.main = Main
steps, last, events = [], {}, [0]
HIDE = (types.ModuleType, types.FunctionType, types.BuiltinFunctionType, type)


def short(value):
    if isinstance(value, (list, dict, set, tuple)) and len(value) > 30:
        return f"{type(value).__name__} with {len(value)} entries"
    if isinstance(value, str) and len(value) > 300:
        return f"text of {len(value)} characters: {value[:80]!r}..."
    text = repr(value)[:200]
    return f"{text} ({len(value)} characters)" if isinstance(value, str) and len(value) > 3 else text


def look(frame, event, arg):
    if frame.f_code.co_filename != path:
        return None
    events[0] += 1
    try:
        for name, value in list(frame.f_locals.items()):
            if name.startswith("__") or isinstance(value, HIDE):
                continue
            said, key = short(value), (frame.f_code.co_name, name)
            if last.get(key) != said:
                last[key] = said
                steps.append(f"before line {frame.f_lineno}: {name} = {said}")
    except Exception:
        pass
    if len(steps) > 150 or events[0] > 3000:
        sys.settrace(None)
        frame.f_trace = None
        return None
    return look


bad = True
try:
    with open(path, encoding="utf-8") as f:
        code = compile(f.read(), path, "exec")
    sys.settrace(look)
    exec(code, names)
    if not ran and any(isinstance(v, type) and issubclass(v, unittest.TestCase) and v.__module__ == "__main__" for v in list(names.values())):      # tests that nobody starts show nothing
        unittest.main()
    bad = False
except SystemExit as exc:
    bad = exc.code not in (None, 0)
    if bad:
        print(exc.code)
except BaseException as exc:
    traceback.print_exception(type(exc), exc, exc.__traceback__.tb_next, limit=-3, file=sys.stdout)
finally:
    sys.settrace(None)
    try:
        with open(path + ".steps", "w", encoding="utf-8") as f:
            f.write("\\n".join(steps))
    except OSError:
        pass
if not bad:
    sys.exit(0)
for text in heard[-2:]:
    print(text)
print("The values then:")
for name, value in list(names.items()):
    if not name.startswith("__") and not isinstance(value, HIDE):
        print(f"  {name} = {str(repr(value))[:400]}")
sys.exit(1)
'''


KNOWN = set("csv json os sys re io glob math shutil sqlite3 subprocess tempfile zipfile time random hashlib itertools collections string pathlib unittest textwrap traceback statistics difflib html".split())


def invented(s, check: dict) -> str:
    """Words the check wants to see that stand nowhere: not in his files, not in what he said, not in data the check makes itself. (12-23: "make both.py faster": the check wanted the names Alice, Bob and Carol, which nobody ever had, and the program was changed until it did something else.)"""
    if check.get("how") != "python":
        return ""
    try:
        tree = ast.parse(check.get("command") or "")
    except (SyntaxError, ValueError):
        return ""
    wants, own = [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            wants += [n.value for c in ast.walk(node.test) if isinstance(c, ast.Compare) for n in ast.walk(c) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    inside = {id(n) for a in ast.walk(tree) if isinstance(a, ast.Assert) for n in ast.walk(a)}
    own = [str(n.value) for n in ast.walk(tree) if isinstance(n, ast.Constant) and id(n) not in inside]
    words_ = lambda t: set(re.findall(r"[^\W\d_]{4,}", str(t).lower()))   # noqa: E731
    asked = {w: words_(w) for w in wants if words_(w)}
    if not asked:
        return ""
    known = words_(f"{s.job.d['wish']} {s.args.get('goal') or ''} {s.args.get('thing') or ''} {' '.join(own)} {' '.join(s.job.d['rules'])} " + " ".join(str(f.get("text")) for f in s.tray["facts"]) + " ".join(str(o_.get("said")) for o_ in s.d.get("output") or []))
    room = 6_000_000
    for p in sorted(s.job.root.rglob("*")) if s.job.root and s.job.root.is_dir() else []:
        if p.is_file() and "__pycache__" not in p.parts and room > 0 and p.stat().st_size < 3_000_000:
            room -= p.stat().st_size
            known |= words_(p.name) | words_(peek.text(p))
    known |= words_(" ".join((s.d.get("texts") or {}).values()))
    gone = [w for w, parts in asked.items() if not parts & known]
    return f"^the check wants {', '.join(repr(w[:40]) for w in gone[:4])}: that stands in none of his files and he did not say it. What must come out is worked out from his files, or it is what the program gave before the change" if gone else ""


def with_imports(code: str) -> str:
    """A program that uses csv and forgot "import csv": the app puts it in (12-23: "NameError: csv", and the whole look was done anew, 25 s)."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return code
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    have = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)} | {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)} | {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))}
    have |= {(a.asname or a.name).split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    if any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)):
        return code
    lines = [f"import {m}" for m in sorted((used - have) & KNOWN)] + (["from pathlib import Path"] if "Path" in used - have else [])
    if "datetime" in used - have:
        lines.append("import datetime" if re.search(r"\bdatetime\.(?:datetime|date|timedelta|timezone)\b", code) else "from datetime import datetime")
    if not lines or re.search(r"^from __future__", code, re.M):
        return code
    return "; ".join(lines) + "\n" + code


def script(job, code: str, place=None) -> Path:
    """Python lines as a file of the app: no quoting, and the job's folder is where it looks for imports."""
    place = Path(place) if place else (job.path.parent if job and job.path else Path(tempfile.gettempdir())) / "scripts"
    place.mkdir(parents=True, exist_ok=True)
    code = with_imports(code)
    file = place / f"check-{hashlib.sha1(code.encode('utf-8', 'replace')).hexdigest()[:10]}.py"
    for path, text in ((file, code + "\n"), (place / "run_check.py", RUNNER), (place / "run_here.py", Path(__file__).with_name("run_here.py").read_text(encoding="utf-8"))):
        if not path.is_file() or path.read_text(encoding="utf-8", errors="replace") != text:      # never empty for a moment: a second program that started just then ran an empty file and "worked"
            new = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}")
            new.write_text(text, encoding="utf-8")
            try:
                os.replace(new, path)
            except PermissionError:                   # Windows: it is running right now
                new.unlink(missing_ok=True)
                path.write_text(text, encoding="utf-8")
    return file


def tests_of(root) -> dict | None:
    """The project's own tests, if it has any: what worked before must work afterwards."""
    root = Path(root) if root else None
    for folder in ("tests", "test", ".") if root and root.is_dir() else ():
        if any((root / folder).glob("test_*.py")):
            return {"says": "the project's own tests pass", "how": "command", "command": f"python -m unittest discover -s {folder} -t ." if folder != "." else "python -m unittest discover -s .", "path": "", "has": ""}
    return None


def _own(s, what: str) -> bool:
    """A package or program that this very job is to make is not "missing": it is not made yet."""
    m = re.fullmatch(r"the (?:Python package|program) (\S+)", what)
    job = s.job
    if not m or not job.root:
        return False
    name = m[1].split(".")[0].lower()
    if name in str(s.args.get("goal") or "").lower().replace("-", "_"):
        return True
    from ..workplan import moves
    return any(p.stem.lower() == name or p.parent.name.lower() == name for p in moves.files(job.root))


def failing(text: str) -> set[str]:
    """The names of the tests that fail, so two runs can be compared."""
    return set(re.findall(r"^(?:FAIL|ERROR): (\S+)", text, re.M)) | set(re.findall(r"^FAILED ([\w./\\-]+::\S+)", text, re.M))
