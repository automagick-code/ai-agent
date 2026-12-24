"""THE CHECK AS BLANKS (coding). The user, 12-24: a check must not be a program or a command that the model writes freely; it fills in blanks, the app does the rest. So nothing can be started that is not there, and no figure comes out of the model's head.
1 WHAT IS RUN: picked from a list the app made (programs of the project and how they are started, functions), with what, and small sample files. 2 the app runs it once and shows what it says now. 3 WHAT MUST COME OUT: words and figures, each figure with its formula;
the app reckons it, and every number in the formula must stand in his words, in his files or in the samples. What comes out already now is refused at once: it would show nothing.
It runs in a copy of the project in a temporary folder: his files are never touched. Out of the blanks the app builds the check (Python lines, as checks.py runs them)."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from . import codeview, finders, signs, tables
from .ask import RAW, B, T, either, l, o, one

SKIP = "shutil.ignore_patterns('.git', 'node_modules', '.venv', 'venv', '__pycache__')"
MADE = {"date", "datetime", "timedelta", "time", "Decimal", "Path"}      # what may be made for a function that wants it
ROUNDS = 3

# what every check begins with. "say" = what came out
HEAD = f'''import os, re, shutil, subprocess, sys, tempfile
here = os.path.join(os.path.realpath(tempfile.mkdtemp()), "copy")
shutil.copytree(os.getcwd(), here, ignore={SKIP})
os.chdir(here)
say = ""
'''
PUT = '''os.makedirs(os.path.dirname(os.path.abspath({name!r})), exist_ok=True)
with open({name!r}, "w", encoding="utf-8", newline="") as f: f.write({text!r})
'''
CALL = '''done = subprocess.run({parts}, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=here, stdin=subprocess.DEVNULL, timeout=60)
say = done.stdout + done.stderr
'''
LOOK = r'''def figures(t):
    out = set()
    for x in re.findall(r"-?\d+(?:[.,]\d+)*", t.replace("\u2212", "-")):
        for y in (x.replace(",", ""), x.replace(".", "").replace(",", ".")):
            try: out.add(round(float(y), 4))
            except ValueError: pass
    return out
flat = lambda t: " ".join(t.lower().split())
def stands(text, words, figure):
    rows = text.splitlines() + [text] if figure is None else text.splitlines() or [text]
    return any(flat(words) in flat(r) and (figure is None or any(abs(x - figure) < 0.0051 for x in figures(flat(r).replace(flat(words), " ", 1) if words.strip() else r))) for r in rows)
for x_ in (here + os.sep, (here + os.sep).replace("\\", "\\\\"), here): say = say.replace(x_, "")      # his files by their own names, and the same words each time
for x_ in ("done", "got", "f", "here"): globals().pop(x_, None)
def read(name):
    return open(name, encoding="utf-8-sig", errors="replace").read() if os.path.isfile(name) else None
'''
LOOK_CHECK, LOOK = LOOK, LOOK.partition("for x_ in (here")[0]
NODE = r'''const fs = require("fs"), vm = require("vm");
let code = fs.readFileSync(process.argv[2], "utf8");
if (/\.html?$/i.test(process.argv[2])) code = [...code.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi)].map(m => m[1]).join("\n;\n");
const any = new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => "" : k === "length" ? 0 : any, apply: () => any, construct: () => any, set: () => true });
const box = { console, document: any, window: any, localStorage: any, navigator: any, setTimeout: () => 0, setInterval: () => 0, fetch: () => any, module: { exports: {} }, exports: {}, require };
vm.createContext(box);
const calls = JSON.parse(process.argv[3]);
vm.runInContext(code + "\n;globalThis.__out = (" + calls.map(c => c[0] + "(" + c[1].map(x => JSON.stringify(x)).join(", ") + ")").join(", ") + ");", box);
console.log(typeof box.__out === "string" ? box.__out : JSON.stringify(box.__out));
'''


# run once to see what it says now: the answer goes over a file, whole
LOOK_RUN = """{lines}
for x_ in (here + os.sep, (here + os.sep).replace(chr(92), chr(92) * 2), here): say = say.replace(x_, "")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "says.txt"), "w", encoding="utf-8") as f: f.write(say)
"""


# ---------- 1 what can be run ----------
def programs(s) -> list[str]:
    """How something is started here: the programs with their language in front."""
    out = []
    for n in codeview.code_files(s):
        low, text = n.lower(), codeview.text_of(s, n)
        if codeview.is_test(n):
            continue
        if low.endswith((".py", ".pyw")) and ("__main__" in text or not re.search(r"^(?:def|class) ", text, re.M) and re.search(r"\bprint\(|sys\.argv|input\(", text)):
            out.append(f"python {n}")
        elif low.endswith(".js") and s.job.box.program("node") and re.search(r"process\.argv|console\.log", text):
            out.append(f"node {n}")
        elif low.endswith(".ps1") and s.job.box.program("powershell"):
            out.append(f"powershell {n}")
    return out[:12]


def functions(s) -> dict[str, tuple[str, str]]:
    """"file: name(args)" -> (file, name). Those of the places first, then the rest."""
    near, rest = {}, {}
    wanted = {(f, q) for f, q in s.d["places"]}
    for n in codeview.code_files(s):
        low = n.lower()
        if codeview.is_test(n) or not low.endswith((".py", ".js", ".html", ".htm")) or not low.endswith(".py") and not s.job.box.program("node"):
            continue
        text = codeview.text_of(s, n)
        rows = codeview.defs(n, text) if not low.endswith((".html", ".htm")) else [{"q": m[1], "args": m[2], "kind": "function"} for m in re.finditer(r"\bfunction\s+(\w+)\s*\(([^)]*)\)", text)]
        for d in rows:
            if d["kind"] == "class" or "." in d["q"] or d["q"].startswith("__") or d["q"] == "main":
                continue
            (near if (n, d["q"]) in wanted or (n, "") in wanted else rest)[f"{n}: {d['q']}({d.get('args', '')[:80]})"] = (n, d["q"])
    return dict(list({**near, **rest}.items())[:24])


def literal(text: str) -> str:
    """The values for a function, as Python writes them, made of plain things only. ValueError says what is wrong."""
    try:
        tree = ast.parse(f"[{text}]", mode="eval").body
    except (SyntaxError, ValueError):
        raise ValueError(f"with: {text[:80]!r} are no values as Python writes them, like 3, \"a\", [1, 2]") from None
    for n in ast.walk(tree):
        fine = isinstance(n, (ast.Constant, ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Load, ast.UnaryOp, ast.USub)) or isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in MADE or isinstance(n, ast.Name) and n.id in MADE | {"true", "false", "null"} or isinstance(n, ast.keyword)
        if not fine:
            raise ValueError(f"with: only values, nothing that is worked out ({ast.unparse(n)[:60]})")
    return re.sub(r"\b(true|false|null)\b", lambda m: {"true": "True", "false": "False", "null": "None"}[m[1]], text) if re.search(r"\b(?:true|false|null)\b", text) else text


def js_values(text: str) -> list:
    return list(ast.literal_eval(f"[{literal(text)}]"))


def small(name: str) -> str:
    """The name of a sample file: inside of the copy, nothing else."""
    name = str(name or "").strip().strip("\"'").replace("\\", "/").removeprefix("./")
    if not name or re.match(r"[A-Za-z]:|[/~]", name) or ".." in name.split("/") or re.search(r"[<>|\"*?:\n]", name):
        raise ValueError(f"samples: {name[:60]!r} is no name of a file in the project's folder")
    return name


def body(s, g: dict, can: dict) -> str:
    """The Python lines that do what the blanks say. ValueError = what is wrong with them."""
    out = [HEAD]
    for x in g.get("samples") or []:
        if str(x.get("file") or "").strip():
            name = small(x["file"])
            if re.search(r"\.(?:py|pyw|js|html?|ps1|bat|cmd)$", name, re.I):
                raise ValueError(f"samples: {name} is a program. Samples are data; the program is the one of the project")
            out.append(PUT.format(name=name, text=x.get("text") or ""))
    if g["way"] == "start the program":
        for k, c in enumerate(g.get("calls") or []):
            kind, file = c["program"].split(" ", 1)
            args = [str(a) for a in c.get("args") or []]
            if args and (args[0].endswith(Path(file).name) or args[0] in ("python", "node", "powershell")):
                raise ValueError("args: only what stands behind the name of the program")
            far = next((a for a in args if re.match(r"[A-Za-z]:[\\/]|\\\\|~", a)), "")
            if far:
                raise ValueError(f"args: {far} is outside of the project. Name a sample file or a folder in the copy, like in or out")
            parts = {"python": f"[sys.executable, {file!r}", "node": f"['node', {file!r}", "powershell": f"['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', {file!r}"}[kind] + "".join(f", {a!r}" for a in args) + "]"
            out.append(CALL.format(parts=parts))
        if not g.get("calls"):
            raise ValueError("calls: at least one")
        return "".join(out)
    rows = [(can[c["function"]], str(c.get("with") or "")) for c in g.get("uses") or []]
    if not rows:
        raise ValueError("uses: at least one")
    if rows[0][0][0].lower().endswith((".js", ".html", ".htm")):
        if len({f for (f, _n), _w in rows}) > 1:
            raise ValueError("uses: functions of one file only")
        text = json.dumps([[n, js_values(w)] for (_f, n), w in rows])
        out.append(f"with open('_call_.js', 'w', encoding='utf-8') as f: f.write({NODE!r})\n" + CALL.format(parts=f"['node', '_call_.js', {rows[0][0][0]!r}, {text!r}]") + "os.remove('_call_.js')\n")
        return "".join(out)
    out.append("import importlib\nfrom datetime import date, datetime, time, timedelta\nfrom decimal import Decimal\nfrom pathlib import Path\nsys.path.insert(0, here)\n")
    for (file, name), w in rows:
        module = re.sub(r"(?:/__init__)?\.pyw?$", "", file).replace("/", ".")
        out.append(f"got = getattr(importlib.import_module({module!r}), {name!r})({literal(w)})\n")
    out.append("say = got if isinstance(got, str) else repr(got)\n")
    return "".join(out)


# ---------- 3 what must come out ----------
def counted(text: str, files) -> str:
    """count("tea", "s.txt") -> how often it stands there, counted by the app (12-24: the model counted the tea in its own sample wrong three times in a row: 506 s)."""
    def one_(m) -> str:
        name = m[2].replace("\\", "/")
        if (body_ := files(name)) is None:
            raise ValueError(f"figure: there is no file {name} to count in")
        return str(len(re.findall(rf"(?<!\w){re.escape(m[1])}(?!\w)", body_, re.I)))
    return re.sub(r"count\(\s*[\"']([^\"']+)[\"']\s*,\s*[\"']([^\"']+)[\"']\s*\)", one_, text)


def figure(formula: str, files=lambda name: None) -> float | None:
    """The app reckons. None = no figure is wanted."""
    text = counted(str(formula or "").strip().rstrip("=").strip(), files)
    if not text:
        return None
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", text.replace("^", "**").replace("\u00d7", "*").replace("\u00f7", "/"))

    def go(e):
        if isinstance(e, ast.Constant) and isinstance(e.value, (int, float)) and not isinstance(e.value, bool):
            return e.value
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, (ast.USub, ast.UAdd)):
            return -go(e.operand) if isinstance(e.op, ast.USub) else go(e.operand)
        if isinstance(e, ast.BinOp) and type(e.op) in tables._OPS:
            return tables._OPS[type(e.op)](go(e.left), go(e.right))
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in tables._CALLS and not e.keywords:
            return tables._CALLS[e.func.id](*(go(x) for x in e.args))
        raise ValueError(f"figure: {formula[:80]!r} is no formula. Only numbers and + - * / ( ), like 160*20 + 20*20*1.25")
    try:
        return round(float(go(ast.parse(text, mode="eval").body)), 4)
    except (SyntaxError, ZeroDivisionError, OverflowError, TypeError):
        raise ValueError(f"figure: {formula[:80]!r} is no formula. Only numbers and + - * / ( ), like 160*20 + 20*20*1.25") from None


WORDS = {"half": (.5, 1.5), "quarter": (.25, .75, 1.25), "third": (3, .3333, 1.3333), "double|twice": (2,), "dozen": (12,), "one": (1,), "two": (2,), "three": (3,), "four": (4,), "five": (5,), "six": (6,), "seven": (7,), "eight": (8,), "nine": (9,), "ten": (10,)}


def _numbers(text: str) -> set[float]:
    space: dict = {}
    exec("import re, os\n" + LOOK, space)            # noqa: S102  the app's own text above
    return {abs(x) for x in space["figures"](text)}


def known(s, g: dict) -> set[float]:
    """Every number that may stand in a formula: from his words, his files, the program, the samples."""
    said = f"{s.args['goal']} {s.job.d.get('wish') or ''} {' '.join(s.job.d['rules'])} {json.dumps(g, ensure_ascii=False)}"
    his = _numbers(f"{s.args['goal']} {s.job.d.get('wish') or ''}")
    out = _numbers(said) | {0, 1, 2, 100, 1000, 60, 24, 7, 12} | {round(y, 4) for x in his if x <= 100 for y in (x / 100, 1 - x / 100, 1 + x / 100)}
    out |= {y for w, some in WORDS.items() if re.search(rf"\b(?:{w})\b", said, re.I) for y in some}
    room = 3_000_000
    for n, p in finders.files(s.job).items():
        if room > 0 and p.stat().st_size < 1_000_000 and not codeview.is_test(n):
            room -= p.stat().st_size
            out |= _numbers(codeview.text_of(s, n))
    return out


def tail(rows: list[dict], never: list[str], clean: bool) -> str:
    out = [LOOK_CHECK]
    if clean:
        out.append("assert 'Traceback (most recent call last)' not in say, 'it stops with an error: ' + say[-1500:]\n")
    for r in rows:
        where = f"(read({r['file']!r}) or '')" if r["file"] else "say"
        if r["file"]:
            out.append(f"assert read({r['file']!r}) is not None, {r['file'] + ' is not there afterwards'!r}\n")
        if r["words"].strip() or r["figure"] is not None:
            out.append(f"assert stands({where}, {r['words']!r}, {r['figure']!r}), {'must say: ' + plain(r)!r} + chr(10) + 'it says: ' + {where}[-1500:]\n")
    out += [f"assert flat({w!r}) not in flat(say), {'must not say: ' + w!r} + chr(10) + 'it says: ' + say[-1500:]\n" for w in never]
    return "".join(out)


def plain(r: dict) -> str:
    n = "" if r["figure"] is None else f"{r['figure']:g}" if r["figure"] == int(r["figure"]) else f"{r['figure']:.4f}".rstrip("0")
    return " ".join(x for x in (r["words"].strip(), n) if x) or f"{r['file']} is there"


def what_runs(g: dict) -> str:
    """For him and for the model: the calls in one line."""
    if g["way"] == "start the program":
        return ", then ".join(" ".join([c["program"], *(f'"{a}"' if " " in str(a) or not str(a) else str(a) for a in c.get("args") or [])]) for c in g["calls"])
    return ", then ".join(f"{c['function'].split(': ')[1].split('(')[0]}({c.get('with') or ''})" for c in g["uses"])


# ---------- the two questions ----------
def ask(s, wish: list[str], code: list[str], tests: list[str], run) -> tuple[str, dict | str]:
    """("check", the check) | ("test", its name) | ("nothing to do", why) | ("none", why). run(python lines) -> what it says: the app runs it as it is now."""
    d, can, starts, told = s.d, functions(s), programs(s), []
    if d.get("why_new"):
        told.append(f"The app about the last check: {d['why_new'][:1200]}")
    made = (d["kind"] == "make" or bool(d["now"])) and not d.get("missing")      # it is there: one only looks whether it is right
    for _round in range(ROUNDS):
        forms = [*([o(way=one("a test that fails already"), test=one(*tests))] if tests else []),
                 *([o(way=one("start the program"), samples=l(o(file=T, text=RAW), 3), calls=l(o(program=one(*starts), args=l({**RAW, "maxLength": 300}, 8)), 4, 1))] if starts else []),
                 *([o(way=one("use a function"), samples=l(o(file=T, text=RAW), 3), uses=l(o(function=one(*can), **{"with": {**RAW, "maxLength": 1500}}), 4, 1))] if can else [])]
        if not forms:
            return "none", "there is nothing here that can be run"
        built: dict = {}

        def ok(g) -> str:
            built.clear()
            if g["way"] == "a test that fails already":
                return ""
            try:
                built["code"] = body(s, g, can)
            except (ValueError, KeyError, SyntaxError) as exc:
                return str(exc)
            if any(built["code"] == x for x in d.setdefault("ran_forms", [])) and told:
                return "^just that was run already. " + told[-1][:300]
            return ""
        g = s.ask([*wish, *codeview.listing(s, 40), *([f"It is started with: {'; '.join(codeview.how_started(s))}"] if codeview.how_started(s) else []), *code, "", *told, "",
                   "The app will run the program and look at what comes out. " + ("One question: what shall it run, so that one sees whether the new program does what he wants?" if made else "One question: what shall it run, so that one sees what he speaks of?" if d["kind"] == "fix" else "One question: what shall it run, so that one sees whether the new thing is there?"),
                   *(["- a test that fails already: when one of them shows just this."] if tests else []),
                   *(["- start the program: calls = one or several after the other, as he would do it. program = one of the list; args = what stands behind it, one by one. What the LAST call says is looked at."] if starts else []),
                   *(["- use a function: uses = one or several after the other; function = one of the list; with = the values, as Python writes them: 3, \"a\", [1, 2]. What the LAST one gives back is looked at."] if can else []),
                   "- samples: small files of your own when his do not show it, or when it must be seen with other data: file = its name, text = what stands in it. They are only there for this look. [] when his own files show it. Few rows, plain numbers.",
                   "- It runs in a copy: his files stay as they are. His own data and his own call are the best."], either(*forms), ok=ok, tokens=2500, think=bool(told))
        if g.get("way") == "a test that fails already":
            return "test", g["test"]
        if not g.get("way") or not built:
            return ("nothing to do", d["fine_already"]) if d.get("fine_already") else ("none", "no usable answer came")
        d["ran_forms"].append(built["code"])
        now = run(built["code"])
        got, rows, shows = must(s, wish, code, g, now)
        if got == "other":
            told.append(f"The app ran {what_runs(g)}. It says:\n{signs.last_words(now, 700)}\nThat does not show it: {shows}")
            continue
        if got == "right already" and d.get("missing"):      # something was called missing, and it is there
            return "nothing to do", shows
        if got == "right already":
            told.append(f"The app ran {what_runs(g)}. It says:\n{signs.last_words(now, 700)}\nThat is right as it is: {shows}. So this shows nothing of what he speaks of; what else?")
            d["fine_already"] = shows
            continue
        if not rows:
            return "none", "no usable answer came"
        says = f"{what_runs(g)}: " + "; ".join(([f"{r['file']} holds " if r["file"] else ""][0] + plain(r)) for r in rows["must"][:3]) if rows["must"] else f"{what_runs(g)} runs without an error"
        return "check", {"says": says[:300], "how": "python", "command": built["code"] + tail(rows["must"], rows["never"], True), "path": "", "has": "", "form": True}
    return ("nothing to do", d["fine_already"]) if d.get("fine_already") else ("none", "three looks showed nothing of it")


def must(s, wish: list[str], code: list[str], g: dict, now: str) -> tuple[str, dict | None, str]:
    """The app has run it. Now: what must it say? Each figure is reckoned by the app out of numbers that are there."""
    d, numbers, rows = s.d, known(s, g), {}
    made = (d["kind"] == "make" or bool(d["now"])) and not d.get("missing")
    new = d["kind"] != "fix"

    def files(name: str):
        return next((x.get("text") or "" for x in g.get("samples") or [] if small(x.get("file") or "-") == name), None) or (codeview.text_of(s, name) if codeview.full(s, name).is_file() else None)

    def ok(a) -> str:
        rows.clear()
        if a.get("is") != "it must say something else":
            return "" if len(a.get("why") or "") > 5 else "why: one sentence"
        out = []
        for m in a.get("must") or []:
            try:
                f, file = figure(m.get("figure"), files), small(m["file"]) if str(m.get("file") or "").strip() else ""
            except ValueError as exc:
                return str(exc)
            strange = [x for x in re.findall(r"\d+(?:\.\d+)?", re.sub(r"count\([^)]*\)", "", str(m.get("figure") or ""))) if float(x) not in numbers]
            if strange:
                return f"~figure: where does {strange[0]} come from? It stands neither in his words nor in his files nor in the samples. Write the whole formula out of numbers that stand there, the app reckons it"
            loose = [x for x in _numbers(m.get("words") or "") if x not in numbers and not any(abs(x - y) < .0051 for y in _numbers(now))]
            if loose:
                return f"words: {loose[0]:g} stands nowhere. A figure that must come out belongs into figure, as a formula"
            if not (m.get("words") or "").strip() and f is None and not file:
                return "must: words, a figure or a file"
            out.append({"words": (m.get("words") or "").strip(), "figure": f, "file": file})
        never = [w for w in a.get("never") or [] if w.strip()]
        crash = "Traceback (most recent call last)" in now or bool(re.search(r"^\w*Error: ", now, re.M))
        if not out and not never and not crash:
            return "must: what must it say?"
        space: dict = {}
        exec("import re, os\n" + LOOK, space)        # noqa: S102
        there = [r for r in out if not r["file"] and space["stands"](now, r["words"], r["figure"])]
        if not made and not crash and out and len(there) == len(out) and not any(space["flat"](w) in space["flat"](now) for w in never):
            return f"^it says that already now ({plain(there[0])}), so this would show nothing. " + ("When it is there already, say so: this is right already. " if d.get("missing") else "") + f"What is different when he has what he wants? When nothing is, take the other answers"
        rows.update(must=out, never=never)
        return ""
    a = s.ask([*wish, *code, "", *(f"The sample {x['file']}:\n{x.get('text') or ''}" for x in g.get("samples") or [] if x.get("file")), f"The app ran: {what_runs(g)}", f"It says now:\n{signs.last_words(now, 2500) or '(nothing)'}", "",
               "One question: what must it say when he has what he wants?",
               "- it must say something else: must = what has to stand there then, one entry for each thing (mostly one or two). words = the words in front of the figure or the text itself, as the program writes it (\"Ann:\", \"to pay:\"); \"\" when only the figure counts. "
               "figure = how it is worked out, as a formula out of his numbers, for example 160*20 + 20*20*1.25; the APP reckons it, never you. How often a word stands in a file: count(\"tea\", \"s.txt\"), the APP counts, never you. \"\" when there is none. file = \"\" for what it says; a file name when it must be written into a file.",
               "- never: words that must not stand there any more. Mostly [].", "- An error that must go away: must = what it says in place of it, or [] when that can not be known.",
               *(["- this is right already: when it says just what he wants."] if not made else []), "- this does not show it: when something else must be run to see it. why = what."] + (["- For something new: how he would see that it is there."] if new else []),
              either(o(**{"is": one("it must say something else")}, must=l(o(words=T, figure=T, file=T), 4), never=l(T, 3)), o(**{"is": one(*([] if made else ["this is right already"]), "this does not show it")}, why=T)), ok=ok, tokens=1500, think=d["kind"] == "fix" or new)
    if a.get("is") == "this does not show it":
        return "other", None, a.get("why") or ""
    if a.get("is") == "this is right already":
        return "right already", None, a.get("why") or ""
    return "must", rows or None, ""
