"""THE APP SEARCHES ITSELF (his word, 12-24 16:18 and 16:40): the worker says what it looks for, plain code lists the files, searches them and hands over the lines, whole functions.
Only when no word of it is found anywhere, a model with an empty context is asked where it could be (trail.focus does that for one file, find() below for a folder)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import places as places_

SPEC = {"type": "function", "function": {"name": "find", "description": "Finds something in the project: the app lists the files, searches all of them and shows the place with its lines, a function whole. Say what you look for: a name, a word or text that stands in it, or a file name. Use this first, before you read files.",
        "parameters": {"type": "object", "required": ["what"], "properties": {"what": {"type": "string", "description": "A name or a text, for example \"def to_pay\" or \"careful\". Several: a|b"}, "where": {"type": "string", "description": "A file or a folder, only when you know it."}}}}}
ALL = re.compile(r"^\W*(?:all|\*|everything|whole(?: file)?|all (?:of it|content|contents|lines)|full(?: file| content)?|the whole file)?\W*$", re.I)
BEGIN = r"(?:async\s+)?(?:def|class|function|fn|func|interface|struct|enum|type)\s+"
WORDS_OF_CODE = re.compile(rf"^(?:{BEGIN}|(?:const|let|var)\s+)", re.I)
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".task", ".idea", ".vscode"}
NO_TEXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".exe", ".dll", ".pyc", ".db", ".gguf", ".mp3", ".mp4", ".woff", ".woff2", ".ttf", ".7z", ".gz"}
FILLER = set("the a an of in to and or for with that this is are it its where how what which when code part function method lines line file does do done from by on at be calculated computed handled".split())
MOST_FILES, MOST_BYTES, BLOCK = 4000, 1_500_000, 80


def parts(want: str) -> list[str]:
    """"def to_pay|def goods" -> to_pay, goods. Without the words that only say what kind of thing it is."""
    out = []
    for x in re.split(r"\s*(?:\||,|;|\band\b)\s*", str(want)):
        x = re.sub(r"\\(.)", r"\1", x)              # "\.lines\(" is meant as .lines(
        x = WORDS_OF_CODE.sub("", x.strip().strip("`'\"")).strip().rstrip("(): ").strip()
        if len(x) > 1 and x not in out:
            out.append(x)
    return out


def deep(line: str) -> int:
    return len(line) - len(line.lstrip())


def block(lines: list[str], n: int) -> tuple[int, int]:
    """The function or class that begins in line n (from 0): to where the text is as far left again. Braces close on the same depth, so this holds for them too."""
    left, end = deep(lines[n]), n
    for k in range(n + 1, len(lines)):
        if lines[k].strip():
            if deep(lines[k]) <= left:
                if re.match(r"\s*[})\]]", lines[k]):
                    end = k
                    if not re.search(r"[{(\[]\s*:?\s*$", lines[k]):
                        break
                    continue
                break
            end = k
    first = n
    while first and lines[first - 1].strip().startswith(("@", "#", "//")) and deep(lines[first - 1]) == left:
        first -= 1
    return first, end


def around(lines: list[str], n: int) -> tuple[int, int]:
    """A line inside of a function: the whole function when it is short, else some lines around."""
    k = n
    while k >= 0:
        if re.match(rf"\s*(?:export\s+)?{BEGIN}", lines[k]) and (k == n or deep(lines[k]) < max(1, deep(lines[n]))):
            a, b = block(lines, k)
            if a <= n <= b and b - a <= 40:
                return a, b
            break
        k -= 1
    return max(0, n - 3), min(len(lines) - 1, n + 3)


def places(lines: list[str], what: str) -> tuple[int, list[tuple[int, int]]]:
    """(how good, [(first, last)]) in one file. 3 = it is defined here, 2 = the very word stands here, 1 = all of its words stand in one line, 0 = nothing."""
    name = re.escape(what)
    at = [n for n, x in enumerate(lines) if re.search(rf"(?:{BEGIN}{name}\b|^\s*(?:export\s+)?(?:const|let|var)\s+{name}\s*=|^{name}\s*(?::[^=]+)?=[^=]|^\s*\[+{name}\]+\s*$)", x)]
    if at:
        return 3, [block(lines, n) for n in at]
    edge = (r"(?<![A-Za-z0-9])" if what[:1].isalnum() else "", r"(?![A-Za-z0-9])" if what[-1:].isalnum() else "")
    at = [n for n, x in enumerate(lines) if re.search(edge[0] + name + edge[1], x, re.I)] or [n for n, x in enumerate(lines) if what.lower() in x.lower() and len(what) > 3]
    if at:
        return 2, [around(lines, n) for n in at]
    words = [w for w in re.findall(r"[a-z0-9]{3,}", what.lower()) if w not in FILLER]
    at = [n for n, x in enumerate(lines) if all(w in x.lower() for w in words)] if len(words) > 1 else []
    return (1, [around(lines, n) for n in at]) if at else (0, [])


def in_file(lines: list[str], want: str) -> list[int] | None:
    """The numbers (from 0) of the lines he wants of one file. None = plain code does not find all of it."""
    keep: set = set()
    for what in parts(want):
        good, spans = places(lines, what)
        if not good:
            return None
        for a, b in spans[:12]:
            keep.update(range(a, b + 1))
    return sorted(keep) or None


# ---------- a whole folder ----------
def files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    out = []
    for folder, inside, names in os.walk(root):
        inside[:] = sorted(d for d in inside if d not in SKIP)
        out += [Path(folder) / n for n in sorted(names) if Path(n).suffix.lower() not in NO_TEXT]
        if len(out) > MOST_FILES:
            break
    return out[:MOST_FILES]


def read(path: Path) -> list[str]:
    try:
        if path.stat().st_size > MOST_BYTES:
            return []
        raw = path.read_bytes()
    except OSError:
        return []
    return [] if b"\0" in raw[:2000] else raw.decode("utf-8", "replace").splitlines()


def show(name: str, lines: list[str], spans: list[tuple[int, int]], room: int) -> str:
    keep, out, before = sorted({n for a, b in spans for n in range(a, b + 1)}), [], None
    for n in keep:
        if before is not None and n != before + 1:
            out.append("   ...")
        text = f"{n + 1}| {lines[n][:300]}"
        room -= len(text) + 1
        if room < 0:
            out.append(f"   [more of it from line {n + 1} on: read_file]")
            break
        out.append(text)
        before = n
    return f"{name}:\n" + "\n".join(out)


def find(root, what: str, where: str = "", ask=None, allowed=lambda path: not places_.secret(path), most: int = 6000) -> str:
    """The answer for the worker. ask(question, shape) -> dict or None: only when nothing is found. allowed(path): may he read it?"""
    root = Path(root).resolve()
    start = (Path(where) if Path(where).is_absolute() else root / where) if where else root
    note = ""
    if start.exists() and not start.resolve().is_relative_to(root):
        raise ValueError("That is outside of the project. For a file elsewhere: read_file.")
    start = start.resolve()
    if not start.exists():
        note, start = f"[there is no {where}, so the whole project was searched]\n", root
    if not str(what).strip():
        raise ValueError("Say what you look for.")
    paths = [p for p in files(start) if allowed(p)]
    texts = {p: read(p) for p in paths}

    def name(p: Path) -> str:
        try:
            return p.relative_to(root).as_posix()
        except ValueError:
            return str(p)
    out, room = [], most
    for one in parts(what) or [str(what).strip()]:
        hits = sorted(((g, p, s) for p, x in texts.items() for g, s in [places(x, one)] if g), key=lambda h: -h[0])
        same = [name(p) for p in paths if one.lower() in p.name.lower()]
        if not hits and not same:
            got = guess(ask, one, texts, name) if ask and " " in one.strip() else None      # a single name that is nowhere is nowhere: guessing led it astray (12-24)
            if got:
                p, spans, why = got
                text = show(name(p), texts[p], spans, room)
                out.append(f"\"{one}\" stands nowhere word for word. This is probably it ({why}):\n{text}")
                room -= len(text)
            else:
                out.append(f"\"{one}\" was not found in {len(paths)} files. Other words for it? The files: " + ", ".join(name(p) for p in paths[:40]) + (" ..." if len(paths) > 40 else ""))
            continue
        best = [h for h in hits if h[0] == hits[0][0]] if hits else []
        shown = 0
        for _, p, spans in best:
            if room < 300 or shown >= 4:
                break
            text = show(name(p), texts[p], spans[:8], room)
            out.append(text)
            room -= len(text)
            shown += 1
        rest = [f"{name(p)} ({', '.join(str(a + 1) for a, _ in s[:4])})" for g, p, s in [*best[shown:], *(h for h in hits if h[0] != hits[0][0])]]
        if rest:
            out.append(f"\"{one}\" stands also in: " + ", ".join(rest[:12]) + (f" and {len(rest) - 12} more files" if len(rest) > 12 else ""))
        if same:
            out.append("Files with that name: " + ", ".join(same[:12]))
    return note + "\n\n".join(out)


GUESS = {"type": "object", "required": ["file", "first", "last", "why"], "properties": {"file": {"type": "string"}, "first": {"type": "integer"}, "last": {"type": "integer"}, "why": {"type": "string", "maxLength": 120}}}


def guess(ask, what: str, texts: dict, name) -> tuple | None:
    """No word of it stands anywhere ("where the discount is worked out", and the file says rebate): a model sees the names in the files and picks one place."""
    table, by = [], {}
    for p, lines in texts.items():
        by[name(p)] = p
        names = [f"{n + 1} {x.strip()[:80]}" for n, x in enumerate(lines) if re.match(rf"\s*(?:export\s+)?(?:{BEGIN}|#+ |(?:const|let)\s)", x)]
        table.append(f"{name(p)} ({len(lines)} lines): " + "; ".join(names[:40]))
    text = "\n".join(table)[:24000]
    try:
        got = ask(f"The files of a project, with the lines where something begins:\n{text}\n\nSomebody looks for: {what}\n\nWhere is it most likely? file: exactly as above, \"\" when nothing fits. first, last: its lines. why: a few words.", GUESS)
    except ValueError:
        return None
    p = by.get(str((got or {}).get("file") or ""))
    if not p or not texts[p]:
        return None
    first = got["first"] if type(got.get("first")) is int else 1
    first = min(max(first, 1), len(texts[p])) - 1
    return p, [block(texts[p], first)], str(got.get("why") or "")[:120]
