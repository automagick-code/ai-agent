"""CODING, putting a change in: exact old lines -> new lines, a new function, or a new file. The app does it, repairs the indentation when it is clear, adds a forgotten import of Python's own,
and refuses what would break the file, lose a function, or is only words that stand for code. Nothing is written here: new texts come out."""
from __future__ import annotations

import ast
import base64
import builtins
import difflib
import math
import re
from pathlib import Path

from .. import checks as syntax
from .. import textfile
from ..code import index, parse_js
from ..code.names import is_test
from . import checks, signs
from .codeview import code_files, defs, nearly
from .codework import as_bytes, decoded, flat, full, inside, keep_old, text_of

DATA = {".json", ".csv", ".tsv", ".txt", ".xml", ".yaml", ".yml", ".ini", ".log", ".db", ".sqlite", ".xlsx"}


# ---------- putting a change in ----------
HOLLOW = re.compile(r"(?:#|//|/\*|<!--|\brem\b)\s*(?:\.\.\.|…|(?:the |your |all )?(?:rest|remaining|existing|previous|original|other)\b[^\n]{0,50}(?:code|unchanged|before|here|functions?|same|stays?|lines|logic|content)|unchanged|(?:same|as) (?:as )?before|your code|implement (?:this|here|me)|add (?:your )?code)|^\s*(?:\.\.\.|…)\s*$|REPLACE_WITH|FULL_FILE_CONTENT", re.I | re.M)


def hollow(new: str, old: str) -> str:
    """Words that stand for code that is not there."""
    for m in HOLLOW.finditer(new):
        if m[0].strip() not in old:
            return f"\"{' '.join(m[0].split())[:60]}\" stands for code that you did not write. Write the real lines, all of them"
    return ""


def _tree(text: str):
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None


def empty_bodies(new: str, old: str) -> list[str]:
    """New functions that do nothing."""
    def names(text):
        tree = _tree(text)
        return {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.decorator_list
                and all(isinstance(x, ast.Pass) or isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant) or isinstance(x, ast.Raise) and "NotImplemented" in ast.unparse(x) for x in n.body)} if tree else set()
    return sorted(names(new) - names(old))


def _habit(text: str) -> tuple[bool, int]:
    """(tabs, how many spaces one step has)."""
    heads = [re.match(r"[ \t]*", x)[0] for x in text.split("\n") if x.strip() and x[0] in " \t"]
    widths = [len(h) for h in heads if "\t" not in h]
    return sum("\t" in h for h in heads) > len(heads) / 2, next((n for n in (2, 3, 4, 8) if widths and sum(w % n == 0 for w in widths) >= .9 * len(widths) and n == min(4 if min(widths) == 4 else min(widths), 8)), 4)


def as_the_file(piece: str, text: str) -> str:
    """The spaces or tabs at the start of the lines as the file has them."""
    tabs, step = _habit(text)
    out, widths = [], [len(re.match(r" *", x)[0]) for x in piece.split("\n") if x.strip() and x.startswith(" ")]
    own = math.gcd(*widths) if widths else 4
    own = own if own in (2, 3, 4, 8) else 4
    for x in piece.split("\n"):
        head = re.match(r"[ \t]*", x)[0]
        if tabs and " " in head:
            wide = len(head.replace("\t", " " * own))
            head_new = "\t" * (wide // own) + " " * (wide % own)
        elif not tabs and "\t" in head and any(y[:1] == " " for y in text.split("\n")):
            head_new = head.replace("\t", " " * step)
        else:
            head_new = head
        out.append(head_new + x[len(head):])
    return "\n".join(out)


def _moved_to(piece: str, head: str) -> str:
    """All lines moved so that the first one stands at this indentation."""
    lines = piece.split("\n")
    first = next((x for x in lines if x.strip()), "")
    now = re.match(r"[ \t]*", first)[0]
    if head.startswith(now):
        return "\n".join(head[len(now):] + x if x.strip() else x for x in lines)
    cut = len(now) - len(head)
    return "\n".join(x[cut:] if x[:cut].strip() == "" else x.lstrip() for x in lines)


def swap(name: str, text: str, old: str, new: str, spans=()) -> str:
    """old lines -> new lines. spans: the lines that were shown, when the same ones stand in several places. ValueError says what is wrong."""
    old, new = flat(old), flat(new)
    if not old.strip():
        raise ValueError("old is empty: copy the lines that are to go, exactly. Only a new function needs no old lines (\"add\")")
    variants = [old] if old in text else [old, as_the_file(old, text), old.strip("\n"), as_the_file(old.strip("\n"), text)]
    fits = next((v for v in variants if v.strip() and v in text), variants[0])
    if text.count(fits) > 1 and spans:
        lines, hits = text.split("\n"), []
        for a, b in spans:
            part = "\n".join(lines[a - 1:b])
            if part.count(fits) == 1:
                hits.append((a, b, part))
        if len(hits) == 1:
            a, b, part = hits[0]
            return "\n".join([*lines[:a - 1], swap(name, part, fits, new), *lines[b:]])
    new = as_the_file(new, text)
    if fits != old and old.strip("\n") != old:
        new = new.strip("\n")
    made = textfile.replace(text, fits, new)[0]
    if not name.endswith((".py", ".pyw")) or not syntax.fault(Path(name), made):
        return made
    at = text.find(fits)                              # the indentation, when that is all: the first way that is a program again
    if at >= 0:
        line = text[text.rfind("\n", 0, at) + 1:]
        head = re.match(r"[ \t]*", line)[0]
        start, stop = text.rfind("\n", 0, at) + 1, at + len(fits)
        body = new if text[start:at].strip() else text[start:at] + new
        lines = body.split("\n")
        for way in (_moved_to(new, head), "\n".join([head + lines[0].lstrip(), *lines[1:]]), "\n".join([head + lines[0].lstrip(), *(head + x if x.strip() else x for x in lines[1:])])):
            if not text[start:at].strip() and not syntax.fault(Path(name), text[:start] + way + text[stop:]):
                return text[:start] + way + text[stop:]
    return made


def with_import(text: str, lines: list[str]) -> str:
    """Import lines, where the others stand."""
    tree = _tree(text)
    have = {x.strip() for x in text.split("\n")}
    lines = [x for x in dict.fromkeys(lines) if x.strip() not in have]
    if not lines or tree is None:
        return text
    at = 0
    for n in tree.body:
        if isinstance(n, (ast.Import, ast.ImportFrom)) or n is tree.body[0] and isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            at = n.end_lineno
        else:
            break
    rows = text.split("\n")
    if not at:
        while at < len(rows) and rows[at].startswith("#"):
            at += 1
    after = rows[at:]
    gap = [] if not after or not after[0].strip() or re.match(r"(?:from|import)\s", after[0]) else [""]
    return "\n".join([*rows[:at], *lines, *gap, *after])


def add(name: str, text: str, new: str, into: str = "") -> str:
    """A new function or class, where such things stand in this file."""
    new = flat(new).strip("\n")
    if not name.endswith((".py", ".pyw")):
        if Path(name).suffix.lower() in (".html", ".htm", ".json", ".xml", ".bat", ".cmd"):
            raise ValueError(f"in {name} the place matters: give the old lines and the new lines")
        return text.rstrip("\n") + "\n\n" + new + "\n"
    first = next((x for x in new.split("\n") if x.strip()), "")
    new = _moved_to(new, "") if first[:1] in " \t" else new
    tree, imports = _tree(new), []
    if tree is None:
        raise ValueError(f"these lines are no valid Python: {syntax.fault(Path(name), new)}")
    whole = _tree(text)
    if whole is None:
        raise ValueError(f"{name} itself is no valid Python now: put that right first, with old and new lines")
    if not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in tree.body):
        raise ValueError("\"add\" is for whole functions or classes; for other lines give the old lines and the new lines")
    rows = new.split("\n")
    while tree.body and isinstance(tree.body[0], (ast.Import, ast.ImportFrom)):
        n = tree.body.pop(0)
        imports += rows[n.lineno - 1:n.end_lineno]
        rows[n.lineno - 1:n.end_lineno] = [""] * (n.end_lineno - n.lineno + 1)
    body = "\n".join(rows).strip("\n")
    fresh = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    args = next((n.args.args for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))), [])
    classes = [n for n in whole.body if isinstance(n, ast.ClassDef)]
    home = next((c for c in classes if c.name == str(into).strip().rstrip("()")), None)
    if home is None and args and args[0].arg in ("self", "cls"):
        if len(classes) != 1:
            raise ValueError(f"it has self, so it belongs into a class: into = one of {', '.join(c.name for c in classes)}" if classes else f"it has self, but {name} has no class")
        home = classes[0]
    there = {n.name for n in (home or whole).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    if set(fresh) & there:
        raise ValueError(f"{', '.join(sorted(set(fresh) & there))} is in {name} already: give its old lines and the new lines")
    lines = text.split("\n")
    if home:
        head = re.match(r"[ \t]*", lines[home.body[0].lineno - 1])[0]
        body = as_the_file(body, text)
        put = ["", *(head + x if x.strip() else "" for x in body.split("\n"))]
        text = "\n".join([*lines[:home.end_lineno], *put, *lines[home.end_lineno:]])
    else:
        spots = [n.end_lineno for n in whole.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))] or [n.end_lineno for n in whole.body if isinstance(n, (ast.Import, ast.ImportFrom))] or [0]
        at = max(spots)
        tail = lines[at:]
        while tail and not tail[0].strip():
            tail.pop(0)
        text = "\n".join([*lines[:at], *(["", ""] if at else []), *as_the_file(body, text).split("\n"), *(["", "", *tail] if tail else [""])])
    return with_import(text, imports)


def _loose(tree) -> tuple[set, set]:
    """(names that are used, names that get a value anywhere)."""
    used, have = set(), set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__class__", "WindowsError"}
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            (used if isinstance(n.ctx, ast.Load) else have).add(n.id)
        elif isinstance(n, ast.arg):
            have.add(n.arg)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            have.add(n.name)
        elif isinstance(n, ast.ExceptHandler) and n.name or isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            have.add(n.name)
        elif isinstance(n, ast.MatchMapping) and n.rest:
            have.add(n.rest)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            have |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, ast.Global):
            have |= set(n.names)
    return used, have


def unknown(s, name: str, old: str, new: str) -> tuple[str, str]:
    """(the text with a forgotten "import csv" put in, what is still not known in it)."""
    tree, before = _tree(new), _tree(old)
    if tree is None or any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(tree)):
        return new, ""
    used, have = _loose(tree)
    gone = used - have
    if before is not None:
        was_used, was_have = _loose(before)
        gone -= was_used - was_have
    std = sorted(gone & checks.KNOWN)
    lines = [f"import {m}" for m in std] + (["from pathlib import Path"] if "Path" in gone else [])
    new, gone = with_import(new, lines), gone - set(std) - {"Path"}
    if not gone:
        return new, ""
    said = []
    for w in sorted(gone)[:4]:
        homes = [f"{n}" for n in code_files(s) if n != name and any(d["q"] == w for d in defs(n, text_of(s, n)))] if s.d["helpers"] else []
        near = nearly(s, f"name '{w}' is not defined") if s.d["helpers"] and not homes else []
        said.append(f"nothing is called {w} in {name}" + (f"; it stands in {', '.join(homes[:3])}: import it" if homes else f" ({near[0]})" if near else ""))
    return new, "; ".join(said)


def names_in(name: str, text: str) -> set[str]:
    if name.endswith((".py", ".pyw")):
        return {d["q"] for d in defs(name, text)} if _tree(text) else set()
    return {d["name"] for d in defs(name, text)} if Path(name).suffix.lower() in index.CODE else set()


def lost(s, before: dict, after: dict) -> str:
    """Functions that would silently disappear with this change."""
    for name, new in after.items():
        old = before.get(name, "")
        if new == old or not old:
            continue
        had, has = names_in(name, old), names_in(name, new)
        fresh = has - had
        elsewhere = {q for n, t in after.items() if n != name for q in names_in(n, t) - names_in(n, before.get(n, ""))}
        for q in sorted(had - has):
            short = q.split(".")[-1]
            if q in elsewhere or short in elsewhere or q.split(".")[0] in had - has and q.split(".")[0] != q:
                continue                              # moved to another file; or its class is what goes
            asked = re.search(rf"(?<!\w){re.escape(short)}(?!\w)", s.args["goal"]) and re.search(r"\b(?:remove|delete|drop|rename|call it|instead of|replace|without|lösch\w*|weg)\b", s.args["goal"], re.I)
            heir = next((f for f in fresh if difflib.SequenceMatcher(None, f, q).ratio() > .6), "")
            used = [n for n in code_files(s) if re.search(rf"(?<!\w){re.escape(short)}(?!\w)", after.get(n, text_of(s, n)))]
            if asked and not (heir and used) or heir and not used:
                continue
            return f"{q} would be gone from {name}" + (f", and {', '.join(used[:3])} still uses it" if used else "") + ". Everything that is not to change stays: give only the lines that change"
    return ""


def _no_brackets(name: str, text: str) -> str:
    """For languages the app can not check: are all brackets closed? "" or what is not."""
    kind = Path(name).suffix.lower()
    if kind in index.JS:
        try:
            text = parse_js.blank(text)[0]
        except (IndexError, ValueError):
            return ""
    elif kind in (".html", ".htm"):
        scripts = "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script>", text, re.S | re.I))
        if len(re.findall(r"<script\b", text, re.I)) != len(re.findall(r"</script>", text, re.I)):
            return "a <script> is not closed"
        try:
            text = parse_js.blank(scripts)[0]
        except (IndexError, ValueError):
            return ""
    elif kind in (".ps1", ".css", ".c", ".cpp", ".cs", ".java", ".go", ".rs", ".php"):
        text = re.sub(r"<#.*?#>|/\*.*?\*/|\"(?:[^\"`\\\n]|[`\\].)*\"|'[^'\n]*'" + (r"|#[^\n]*" if kind == ".ps1" else r"|//[^\n]*"), "", text, flags=re.S)
    else:
        return ""
    return "; ".join(f"{text.count(a)} {a} but {text.count(b)} {b}" for a, b in ("{}", "()", "[]") if text.count(a) != text.count(b))


def broken(name: str, old: str, new: str) -> str:
    """Is the file no valid program any more? What was broken before may stay broken in another way."""
    was, now = syntax.fault(Path(name), old) if old else "", syntax.fault(Path(name), new)
    if now and now != was:
        line = re.search(r"line (\d+)", now)
        rows, n = new.split("\n"), int(line[1]) if line else 0
        around_ = "\n".join(rows[max(0, n - 4):n + 2]) if n else ""
        if not was:
            return f"with that, {name} is no valid file any more: {now}" + (f"\nIt would read there:\n{around_}" if around_ else "")
    if not now and _no_brackets(name, new) and not (old and _no_brackets(name, old)):
        return f"with that, brackets in {name} do not fit any more: {_no_brackets(name, new)}"
    return ""


def may_change(s, name: str, new_file: bool) -> str:
    """Data and tests are not changed to please a check; no notes that nobody asked for."""
    goal, kind = s.args["goal"].lower(), Path(name).suffix.lower()
    spoken = Path(name).name.lower() in goal or re.search(rf"(?<!\w){re.escape(Path(name).stem.lower())}(?!\w)", goal)
    if is_test(name) and not new_file and name not in s.d["may"]:
        return f"{name} is a test: it says how it must be. Change the program; only when the test itself is wrong take do = \"the test or check is wrong\""
    if new_file and kind in (".md", ".txt", ".rst") and s.d["kind"] != "make" and not spoken and not re.search(r"\b(?:notes?|readme|docs?|document\w*|write down|explain)\b", goal):
        return "nobody asked for a note: only the program"
    if kind in DATA and not new_file and s.d["kind"] == "fix" and not spoken and not re.search(r"\b(?:data|list|setting|config\w*|entr(?:y|ies)|values?|prices?|wording|texts?)s?\b", goal):
        return f"{name} is his data, and he does not speak of it: change the program"
    return ""


def hides(old: str, new: str) -> bool:
    """A new "except: pass" around everything: the error is not mended, only not seen any more."""
    def count(text: str) -> int:
        tree = _tree(text)
        return sum(1 for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler) and (n.type is None or ast.unparse(n.type) in ("Exception", "BaseException")) and all(isinstance(x, (ast.Pass, ast.Continue)) for x in n.body)) if tree else 0
    return count(new) > count(old)


def apply(s, changes: list[dict], spans: dict, trust: bool = False) -> dict:
    """All of these changes together, as new texts: {file: text}. ValueError says what is wrong with them; nothing is written. "~" = a guess of the app; trust: the model has heard it and means it."""
    before: dict = {}
    after: dict = {}

    def now(n: str) -> str:
        if n not in after:
            before[n] = after[n] = text_of(s, n)
        return after[n]
    if not changes:
        raise ValueError("no change was given")
    for c in changes:
        if c.get("how") not in ("replace lines", "add a function", "new file"):
            raise ValueError("how: replace lines, add a function or new file")
        name = inside(s, c.get("path") or c.get("file"))
        new_file = c["how"] == "new file"
        if not name:
            raise ValueError(f"{c.get('path') or c.get('file')!r} is no file name inside the project")
        there = full(s, name).is_file() or name in s.d["now"] or name in after
        if new_file and there:
            raise ValueError(f"{name} is there already: give the old lines and the new lines")
        if not new_file and not there:
            raise ValueError(f"there is no file {name}")
        if why := may_change(s, name, new_file):
            raise ValueError(why)
        old, new = "" if new_file else now(name), c.get("new") if c["how"] == "replace lines" else c.get("text")
        new = flat(str(new or "")).lstrip("\ufeff")
        if fence := re.fullmatch(r"\s*```\w*\n(.*?)\n?```\s*", new, re.S):
            new = fence[1]
        if why := hollow(new, old):
            raise ValueError(why)
        if c["how"] == "replace lines":
            if flat(c.get("old") or "") == new:
                raise ValueError("old and new are the same: nothing would change")
            after[name] = swap(name, old, c.get("old") or "", new, spans.get(name, ()))
        elif c["how"] == "add a function":
            after[name] = add(name, old, new, c.get("into") or "")
        else:
            if len(new.strip()) < 2:
                raise ValueError("the new file is empty")
            before.setdefault(name, "")
            after[name] = new if new.endswith("\n") else new + "\n"
    for name, new in after.items():
        if why := broken(name, before[name], new):
            raise ValueError(why)
    if why := lost(s, before, after):
        raise ValueError(why)
    for name in list(after):
        old, new = before[name], after[name]
        if name.endswith((".py", ".pyw")):
            if nothing := empty_bodies(new, old):
                raise ValueError(f"{', '.join(nothing)} does nothing yet: write what it does")
            after[name], why = unknown(s, name, old, new)
            if why and not trust:
                raise ValueError("~" + why)
            if hides(old, new) and not trust:
                raise ValueError("~this hides every error, it mends none: only the one case that is meant, and what shall happen then")
        keep_old(s, name)
        as_bytes(s, name, after[name])                # can it be written the way the file is?
    after = {n: t for n, t in after.items() if t != before[n]}
    if not after:
        raise ValueError("that changes nothing: it is like that already")
    return after


def diff(old: str, new: str, most: int = 700) -> str:
    rows = [x for x in list(difflib.unified_diff(old.split("\n"), new.split("\n"), lineterm="", n=0))[2:] if not x.startswith("@@")]
    text = "\n".join(rows)
    return text if len(text) <= most else text[:most] + "\n[...]"


SLIP = re.compile(r"^(?:NameError|ImportError|ModuleNotFoundError|IndentationError|TabError|SyntaxError|UnboundLocalError|ReferenceError|it never ends)")


def crash(said: str) -> str:
    """The error a program stopped with. "" when it only gave a wrong result."""
    rows = [x for x in re.findall(r"^\s*(?:\w+\.)*(\w*(?:Error|Exception|Interrupt)\b.*|it never ends.*)$", said or "", re.M) if not x.startswith("AssertionError")]
    return rows[-1] if rows and not re.search(r"^\s*(?:\w+\.)*AssertionError\b", said[said.rfind(rows[-1]):], re.M) else ""


def key_of(said: str) -> str:
    """The same failure, though a number, a time or a file name in it may differ."""
    rows = re.findall(r"^\s*(?:\w+\.)*\w*(?:Error|Exception|Exit|Interrupt)\b.*$|^.*it never ends.*$", said, re.M)
    return re.sub(r"\d+(?:\.\d+)?|0x[0-9a-f]+", "#", rows[-1] if rows else signs.last_words(said, 400)).strip().lower()[:300]


def written(s) -> list[str]:
    """What was changed, seen by the app: per file the functions that are new or different."""
    out = []
    for name, new in s.d["now"].items():
        was = s.d["was"].get(name)
        if was is None:
            out.append(f"{name} (new, {new.count(chr(10))} lines)")
            continue
        old = flat(decoded(base64.b64decode(was))[1])
        body = lambda text: {d["q"]: "\n".join(text.split("\n")[d["line"] - 1:d["end"]]) for d in defs(name, text) if d["kind"] != "class"}   # noqa: E731
        a, b = body(old), body(new)
        parts = [f"{q}() is new" for q in b if q not in a] + [f"{q}() changed" for q in b if q in a and a[q] != b[q]] + [f"{q}() is gone" for q in a if q not in b]
        rows = [x for x in difflib.ndiff(old.split("\n"), new.split("\n")) if x[:2] in ("+ ", "- ") and x[2:].strip()]
        out.append(f"{name}: " + (", ".join(parts[:8]) if parts else f"{max(1, sum(x[0] == '+' for x in rows))} lines changed"))
    return out
