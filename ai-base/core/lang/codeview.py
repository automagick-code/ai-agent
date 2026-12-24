"""CODING, what the model sees: the places that may matter, only the functions of them, who calls them, names that are nearly the same.
All of it without a model. "helpers" off = the plain way: names of files, and whole files."""
from __future__ import annotations

import difflib
import math
import re
import tempfile
from pathlib import Path

from ..code import codemap, index, links, parse_js, parse_py, views
from ..code.names import is_test
from . import finders
from .codework import full, inside, text_of

SMALL, WHOLE = 8000, 2200                             # characters: a project that is shown whole; a file that is shown whole
ROOM, PLAIN_ROOM = 16000, 60000                       # characters of code in one question, with the extra tools and without
STOP = set("the and for that this with from when what have has not but you can could would should will please make made into out its it's his her our your their them they there then than was were are does did doesn dont don get gets got "
           "program programm code file files function test tests bug fix fixed error wrong right work works working also just like want wants need needs only some any all one two new add added change changed every each still always "
           "der die das und ist nicht ein eine mit von wenn auf für den dem".split())


# ---------- the map: what there is ----------
def graph(s):
    base = Path(s.job.base or (s.job.path.parent if s.job.path else tempfile.gettempdir()))
    try:
        return index.load(base, Path(s.job.root))
    except OSError:
        return links.Graph(Path(s.job.root), {})


def defs(name: str, text: str) -> list[dict]:
    """The functions and classes of a file as it is in this job."""
    kind = Path(name).suffix.lower()
    try:
        rows = (parse_py.parse(text) if kind in index.PY else parse_js.parse(text) if kind in index.JS else index._plain(text))["defs"]
    except (SyntaxError, ValueError, RecursionError):
        rows = index._plain(text)["defs"]
    lines = text.split("\n")
    out = []
    for d in rows:
        first = d["line"]
        while first > 1 and lines[first - 2].lstrip().startswith("@"):
            first -= 1
        out.append({**d, "line": first})
    return out


def code_files(s) -> list[str]:
    """Everything that can be worked on; code first, then what belongs to it."""
    names = [n for n in dict.fromkeys([*finders.files(s.job), *s.d["now"]]) if n not in s.d["was"] or s.d["was"][n] is not None or n in s.d["now"]]
    return sorted(names, key=lambda n: (Path(n).suffix.lower() not in index.CODE, is_test(n), n.count("/"), n))


def words(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[^\W\d_]\w*", str(text)):
        parts = re.split(r"_|(?<=[a-z])(?=[A-Z])", w)
        out += [x.lower() for x in {w, *parts} if len(x) > 2 and x.lower() not in STOP]
    return list(dict.fromkeys(out))


def stem(w: str) -> str:
    return re.sub(r"(?:ing|ed|es|s|en|e)$", "", w) if len(w) > 4 else w


AT = re.compile(r"File \"([^\"]+)\", line (\d+)|((?:[A-Za-z]:)?[\w./\\-]+\.(?:py|js|mjs|ts|ps1|bat)):(\d+)")


def where_it_stops(s, said: str) -> list[tuple[str, int]]:
    """The lines of his own files that an error names, the innermost last."""
    out = []
    for a, b, c, d in AT.findall(said or ""):
        name = inside(s, a or c)
        if name and (full(s, name).is_file() or name in s.d["now"]):
            out.append((name, int(b or d)))
    return list(dict.fromkeys(out))


def places(s, said: str = "", failing=(), extra: str = "") -> list[dict]:
    """The functions that may matter, best first: the error names them, the test that fails calls them, the words of the wish stand in them, or they work with one of these."""
    g, rows, marks = graph(s), {}, where_it_stops(s, f"{s.args['goal']}\n{said}")
    asked = {stem(w) for w in words(f"{extra or s.args['goal']}")}
    quoted = [q for q in re.findall(r"[\"'`]([^\"'`\n]{3,60})[\"'`]", f"{s.args['goal']} {extra}")]
    for name in code_files(s):
        text = text_of(s, name)
        if len(text) > 400_000:
            continue
        lines, taken = text.split("\n"), set()
        for d in defs(name, text) if Path(name).suffix.lower() in index.CODE else []:
            if d["kind"] == "class" and any(x["in_class"] for x in g.files.get(name, {}).get("defs", ()) if x["q"].startswith(d["q"] + ".")):
                continue
            taken |= set(range(d["line"], d["end"] + 1))
            rows[name, d["q"]] = {"file": name, "q": d["q"], "line": d["line"], "end": d["end"], "args": d.get("args", ""), "doc": d.get("doc", ""), "body": "\n".join(lines[d["line"] - 1:d["end"]]), "score": 0.0, "why": []}
        rest = "\n".join(x for i, x in enumerate(lines, 1) if i not in taken)
        rows[name, ""] = {"file": name, "q": "", "line": 1, "end": len(lines), "args": "", "doc": "", "body": rest[:60000], "score": 0.0, "why": []}
    have = {k: {stem(w) for w in words(r["body"])} for k, r in rows.items()}
    seen = {w: sum(w in v for v in have.values()) for w in asked}
    named = {k: {stem(w) for w in words(r["q"])} for k, r in rows.items()}
    called = {w: sum(w in v for v in named.values()) for w in asked}      # a word in the names of twenty functions tells little
    for k, r in rows.items():
        name_words, file_words = named[k], {stem(w) for w in words(Path(r["file"]).stem)}
        for w in asked:
            rare = math.log(1 + len(rows) / max(1, seen[w]))
            r["score"] += rare * (1.5 * (w in have[k]) + .7 * (w in file_words)) + (3 * math.log(1 + len(rows) / called[w]) / max(1, called[w] / 3) if w in name_words else 0)
        hit = [w for w in asked if w in name_words or w in have[k]]
        if hit:
            r["why"].append("has " + ", ".join(sorted(hit)[:4]))
        for q in quoted:
            if q in r["body"]:
                r["score"] += 8
                r["why"].append(f"holds \"{q[:30]}\"")
        if not r["q"]:
            r["score"] *= .6 if Path(r["file"]).suffix.lower() in index.CODE else .3
        if is_test(r["file"]):
            r["score"] *= .2
        for n, (file, line) in enumerate(reversed(marks)):
            if file == r["file"] and (r["line"] <= line <= r["end"] if r["q"] else not any(x["file"] == file and x["q"] and x["line"] <= line <= x["end"] for x in rows.values())):
                r["score"] += (30 if n == 0 else 12) * (.3 if is_test(file) else 1)
                r["why"].insert(0, "it stops here" if n == 0 else "on the way to the error")
    for test in failing:
        todo, level = [k for k in g.defs if k.split("::")[0] == test.split("::")[0] and k.split("::")[1].endswith(test.split("::")[-1])], 10.0
        for _ in range(3):
            todo = list(dict.fromkeys(x["to"] for k in todo for x in g.out.get(k, ()) if x["to"]))
            for k in todo:
                r = rows.get(tuple(k.split("::", 1)))
                if r and not is_test(r["file"]):
                    r["score"] += level
                    r["why"].append("the failing test uses it")
            level /= 2
    best = sorted(rows.values(), key=lambda r: -r["score"])[:4]
    for r in [x for x in best if x["score"] > 3 and x["q"]]:
        key = f"{r['file']}::{r['q']}"
        for other, how in [*((x["from"], "calls") for x in g.into.get(key, ())), *((x["to"], "is used by") for x in g.out.get(key, ()))]:
            o_ = rows.get(tuple(other.split("::", 1))) if other else None
            if o_ and o_ is not r and not is_test(o_["file"]):
                o_["score"] += r["score"] * .25
                o_["why"].append(f"{how} {r['q']}")
    good, many = [], {}
    for r in sorted((r for r in rows.values() if r["score"] > 0), key=lambda r: -r["score"]):
        many[r["file"]] = many.get(r["file"], 0) + 1
        if many[r["file"]] <= 5:                      # one file does not push the others out
            good.append(r)
    if not good:
        rank = codemap.rank(g)
        good = sorted((r for r in rows.values() if not is_test(r["file"])), key=lambda r: -rank.get(r["file"], 0))
    return good


def line_of(r: dict) -> str:
    why = "; ".join(dict.fromkeys(r["why"]))[:110]
    return f"{r['file']}: " + (f"{r['q']}({r['args'][:60]}), lines {r['line']}-{r['end']}" if r["q"] else "the lines outside of functions (settings, imports, the start)") + (f" - {r['doc'][:80]}" if r["doc"] else "") + (f" [{why}]" if why else "")


# ---------- what the model sees ----------
def everything(s) -> list[str]:
    """The whole project, when it is small enough to be shown whole."""
    names = [n for n in code_files(s) if Path(n).suffix.lower() in index.CODE or len(text_of(s, n)) < 1500]
    return names if sum(len(text_of(s, n)) for n in names) <= SMALL and len(names) <= 14 else []


def _around(lines: list[str], a: int, b: int, marks: list[int], most: int) -> list[tuple[int, int]]:
    """A long function: its start and what is around the marked lines."""
    if sum(len(x) + 1 for x in lines[a - 1:b]) <= most:
        return [(a, b)]
    spans = [(a, min(b, a + 14))]
    for m in marks or [a + 40]:
        spans.append((max(a, m - 35), min(b, m + 35)))
    return spans


def view(s, picked: list, room: int = 0) -> list[str]:
    """The code of these places as it is now. picked: [[file, function or ""]]. With the extra tools only the parts that matter, without them whole files."""
    helpers, out = s.d["helpers"], []
    room = room or (ROOM if helpers else PLAIN_ROOM)
    marks = where_it_stops(s, s.d.get("said", ""))
    asked = words(s.args["goal"])
    for name in dict.fromkeys(f for f, _q in picked):
        text = text_of(s, name)
        if not text.strip():
            out.append(f"=== {name}: empty")
            continue
        many = text.count("\n") + 1
        if len(text) <= min(room, WHOLE if helpers and not everything(s) else room):
            out.append(f"=== {name}, whole:\n{text.rstrip()}\n=== end of {name}")
            room -= len(text)
            continue
        lines, rows, spans = text.split("\n"), {d["q"]: d for d in defs(name, text)}, []
        if not helpers:
            cut = text[:max(room, 2000)].rsplit("\n", 1)[0]
            out.append(f"=== {name}, its first {cut.count(chr(10)) + 1} of {many} lines:\n{cut}\n=== the rest of {name} is not shown")
            room -= len(cut)
            continue
        first = min((d["line"] for d in rows.values()), default=many + 1) - 1
        if first and Path(name).suffix.lower() in index.CODE:
            spans.append((1, min(first, 45)))
        near = [n for f, n in marks if f == name]
        for q in [q for f, q in picked if f == name]:
            d = rows.get(q)
            if d:
                up = rows.get(q.rpartition(".")[0])
                if up and up["kind"] == "class":
                    start = rows.get(f"{up['q']}.__init__")
                    spans.append((up["line"], min(up["line"] + 2, up["end"])))
                    if start and start["end"] - start["line"] < 30:
                        spans.append((start["line"], start["end"]))
                spans += _around(lines, d["line"], d["end"], [n for n in near if d["line"] <= n <= d["end"]] or [i for i in range(d["line"], d["end"] + 1) if any(w in lines[i - 1].lower() for w in asked)][:4], 9000)
            else:                                     # what stands outside of functions, or a file that has none
                inner = {i for x in rows.values() for i in range(x["line"], x["end"] + 1)}
                loose = [i for i in range(1, many + 1) if i not in inner]
                hits = [i for i in loose if i in near or any(w in lines[i - 1].lower() for w in asked)][:12] or loose[:1]
                spans += [(max(1, i - 12), min(many, i + 12)) for i in hits]
        take = sorted({i for a, b in spans for i in range(a, b + 1)})
        parts, start = [], None
        for i, n in enumerate(take):
            start = n if start is None else start
            if i + 1 == len(take) or take[i + 1] > n + 3:
                chunk = "\n".join(lines[start - 1:n])
                if room - len(chunk) > 0:
                    parts.append(f"--- lines {start} to {n}:\n{chunk}")
                    room -= len(chunk)
                start = None
        out.append(f"=== {name}, {many} lines, only the parts that matter:\n" + "\n".join(parts) + f"\n=== end of the parts of {name}")
    return out


def around(s, picked: list) -> list[str]:
    """Who calls these functions, and how what they use is called. Only with the extra tools."""
    if not s.d["helpers"]:
        return []
    g, calls, uses = graph(s), [], []
    shown = {f"{f}::{q}" for f, q in picked}
    whole = {f for f, _q in picked if len(text_of(s, f)) <= WHOLE} | set(everything(s))
    for f, q in picked:
        key = f"{f}::{q}"
        if not q or key not in g.defs:
            continue
        for x in g.into.get(key, ())[:6]:
            file = x["from"].split("::")[0]
            if x["from"] not in shown and file not in whole and not is_test(file):
                rows = text_of(s, file).split("\n")
                if x["line"] <= len(rows):
                    calls.append(f"- {file} line {x['line']}, in {x['from'].split('::')[1] or 'the start'}: {rows[x['line'] - 1].strip()[:150]}")
        for x in g.out.get(key, ()):
            if x["to"] and x["to"] not in shown and x["to"].split("::")[0] not in whole:
                uses.append("- " + views.title(g, x["to"])[:170])
    return [*(["Called from:", *dict.fromkeys(calls[:10])] if calls else []), *(["What is used in there:", *dict.fromkeys(uses[:12])] if uses else [])]


def listing(s, most: int = 60) -> list[str]:
    """The files, with the names in them when the extra tools are on."""
    out = []
    for n in code_files(s)[:most]:
        text = text_of(s, n)
        rows = [d["q"] for d in defs(n, text) if d["kind"] == "class" or not d["in_class"]] if s.d["helpers"] and Path(n).suffix.lower() in index.CODE else []
        out.append(f"- {n} ({text.count(chr(10)) + 1} lines)" + (f": {', '.join(rows[:7])}{', ...' if len(rows) > 7 else ''}" if rows else ""))
    more = len(code_files(s)) - most
    return ["The files:", *out, *([f"and {more} more"] if more > 0 else [])] if out else ["The folder is empty."]


def beginnings(s, most: int = 4) -> list[str]:
    """How his files begin that a new program may have to read."""
    out = []
    for n in [n for n in code_files(s) if Path(n).suffix.lower() not in index.CODE][:most] if s.d["helpers"] else []:
        rows = [x[:160] for x in text_of(s, n).split("\n")[:6]]
        out.append(f"{n} begins:\n" + "\n".join(rows))
    return out


STARTS = re.compile(r"(?:^|[\s`$>\"'(])((?:python3?|py|node)[ ]+[\w./\\-]+\.(?:py|js)(?:[ ]+(?!(?:python3?|py|node)[ ])[^\s`|]+){0,6})")


def _call(s, line: str) -> str:
    """The command in a sentence: "python main.py birthdays crashes" is python main.py birthdays. Words that the program does not know, and stand-ins like FILE, are not part of it."""
    head, script, *rest = line.split()
    name = inside(s, script)
    if not name or not full(s, name).is_file():
        return ""
    text, out = text_of(s, name), []
    for w in rest:
        bare = w.strip("\"',;:)")
        if re.fullmatch(r"[A-Z][A-Z_]*|\[.*|<.*|\(.*", bare):
            return ""                                 # a stand-in: nobody knows what comes there
        if not (re.fullmatch(r"-{0,2}\d[\d.,:-]*", bare) or bare.startswith("-") and bare in text or re.search(rf"[\"']{re.escape(bare)}[\"']", text) or inside(s, bare) and full(s, inside(s, bare)).is_file()):
            break
        out.append(bare)
        if bare != w:
            break
    return " ".join([head, script, *out])


def calls(s, text: str) -> list[str]:
    return list(dict.fromkeys(c for m in STARTS.findall(text) if (c := _call(s, m))))


def how_started(s) -> list[str]:
    """Ways to start it, from its notes and the first words of its programs."""
    out = []
    for n in code_files(s):
        text = text_of(s, n)
        if n.lower().endswith((".md", ".txt", ".bat", ".cmd")):
            out += [m.strip() for m in STARTS.findall(text)][:4]
        elif n.endswith((".py", ".js")) and not is_test(n):
            out += [m.strip().strip("\"") for m in STARTS.findall(text[:1500])][:3] or ([f"python {n}"] if "__main__" in text else [])
    return list(dict.fromkeys(out))[:8]


def to_try(s) -> list[str]:
    """What he does himself, so the app can look what happens: the calls he names; else those of the program and the files he names."""
    goal = s.args["goal"]
    own = calls(s, goal)
    if own:
        return own[:2]
    named = [n for n in dict.fromkeys(re.findall(r"[\w-]+\.\w{1,5}\b", goal)) if full(s, n).is_file()]
    low, out = {n.lower() for n in named}, []
    for line in how_started(s):
        parts = line.split()
        if not low & {Path(w).name.lower() for w in parts}:
            continue
        spots = [i for i, w in enumerate(parts) if i > 1 and Path(w).suffix]
        for n in [n for n in named if spots and Path(n).suffix.lower() == Path(parts[spots[0]]).suffix.lower()]:      # the same call with the files he names
            out += calls(s, " ".join([*parts[:spots[0]], n, *parts[spots[0] + 1:]]))
        out += calls(s, line) if not spots or full(s, parts[spots[0]]).is_file() else []
    return sorted(dict.fromkeys(out), key=lambda c: -sum(n in c.lower() for n in low))[:3]


def test_source(s, name: str, most: int = 2500) -> str:
    """The test itself, not only its name."""
    file, _, q = name.partition("::")
    text = text_of(s, file)
    d = next((d for d in defs(file, text) if d["q"] == q), None)
    if not d:
        return ""
    lines = text.split("\n")
    up = next((x for x in defs(file, text) if x["q"] == f"{q.rpartition('.')[0]}.setUp"), None)
    return "\n".join([*(lines[up["line"] - 1:up["end"]] if up else []), *lines[d["line"] - 1:d["end"]]])[:most]


def nearly(s, said: str) -> list[str]:
    """A name that is not there, and the ones that are nearly the same."""
    out, g = [], graph(s)
    for m in re.finditer(r"name '(\w+)' is not defined|has no attribute '(\w+)'|cannot import name '(\w+)'|KeyError: ['\"]([^'\"\n]+)['\"]|(\w+) is not (?:defined|a function)|unexpected keyword argument '(\w+)'", said or ""):
        word, pool = next(x for x in m.groups() if x), {}
        for n in code_files(s):
            text = text_of(s, n)
            for i, line in enumerate(text.split("\n")[:4000] if Path(n).suffix.lower() in index.CODE else text.split("\n")[:3], 1):
                for w in re.findall(r"\w{2,}", line):
                    pool.setdefault(w, f"{n} line {i}")
        for d in g.defs.values():
            pool[d["name"]] = f"{d['file']} line {d['line']}"
        pool.pop(word, None)
        close = [w for w in pool if w.lower() == word.lower()] + difflib.get_close_matches(word, pool, 4, .72)
        if close:
            out.append(f"\"{word}\" is not there. Nearly the same: " + ", ".join(f"{w} ({pool[w]})" for w in dict.fromkeys(close[:4])))
    return out[:3]


def names_of_tests(text: str) -> list[str]:
    return re.findall(r"^\s*def (test\w*)\(", text, re.M)
