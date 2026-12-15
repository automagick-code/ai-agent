"""The answers of the `code` tool, as short text: find, show, outline (see flow.py for the rest)."""
from __future__ import annotations

import difflib

from .names import is_test

LINES = 90           # most lines one answer has


class Miss(ValueError):
    """Nothing (or more than one thing) has that name. An answer for the model, not a fault of the tool."""


def place(graph, key: str) -> str:
    """name (file:line)"""
    if key not in graph.defs:
        return f"top of {key[:-2]}"
    d = graph.defs[key]
    return f"{d['q']} ({d['file']}:{d['line']})"


def short_args(d: dict) -> str:
    return d["args"].removeprefix("self, ").removeprefix("cls, ") if d["args"] not in ("self", "cls") else ""


def title(graph, key: str) -> str:
    d = graph.defs[key]
    args = "" if d["kind"] == "class" else f"({short_args(d)})"
    return f"{'class ' if d['kind'] == 'class' else ''}{d['q']}{args}  {d['file']}:{d['line']}-{d['end']}" + (
        f"  - {d['doc']}" if d["doc"] else "")


def lookup(graph, name: str) -> list[str]:
    """Every function or class this may mean: run, agent_loop.run, core/agent_loop.py:run, Class.method, /api/address."""
    name = str(name or "").strip().strip("`").removesuffix("()").replace("\\", "/")
    if name.split("?")[0] in graph.routes:
        return graph.routes[name.split("?")[0]]
    root = str(graph.root).replace("\\", "/") + "/"
    if name.lower().startswith(root.lower()):                 # a full path
        name = name[len(root):]
    file, _, q = name.replace("::", ":").rpartition(":")
    found = []
    for low in (False, True):
        fold = str.lower if low else str
        want, where = fold(q), fold(file)
        for key, d in graph.defs.items():
            if where and not f"/{fold(d['file'])}".endswith("/" + where.lstrip("/")):
                continue
            stem = d["file"].rsplit("/", 1)[-1].rsplit(".", 1)[0]
            full = fold(d["q"])
            if want == full or full.endswith("." + want) or fold(f"{stem}.{d['q']}") == want:
                found.append(key)
        if found:
            break
    exact = [k for k in found if graph.defs[k]["q"] == q]
    found = found if not exact or file else exact + [k for k in found if k not in exact]
    return sorted(found, key=lambda k: is_test(graph.defs[k]["file"]))


def one(graph, name: str) -> str:
    """The id of the one function meant. ValueError with the choices when it is not clear."""
    if not str(name or "").strip():
        raise ValueError("Give name: a function, Class.method, file.py:function or a web address.")
    found = lookup(graph, name)
    real = [k for k in found if not is_test(graph.defs[k]["file"])] or found
    if len(real) == 1:
        return real[0]
    if not found:
        raise Miss(f"No function or class named {name}." + near(graph, name))
    exact = [k for k in real if graph.defs[k]["q"] == name]
    if len(exact) == 1:
        return exact[0]
    raise Miss(f"{name} means {len(real)} things. Ask again with one of these as name:\n" + "\n".join(
        f"{graph.defs[k]['file']}:{graph.defs[k]['q']}" for k in real[:20]))


def near(graph, name: str) -> str:
    last = str(name).split(":")[-1].split(".")[-1].lower()
    names = {d["name"].lower(): d["name"] for d in graph.defs.values()}
    close = [names[n] for n in difflib.get_close_matches(last, names, 5, 0.6)]
    close += [v for k, v in names.items() if len(last) > 3 and last in k and v not in close][:5]
    stems = [f for f in graph.files if f.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower() == last]
    if stems:
        return f" That is a file: use op outline with path {stems[0]}."
    known = about(graph, name)
    if known:
        return "\n" + "\n".join(known)
    return (" Close names: " + ", ".join(close) + "." if close else "") + " For other text use search_files."


def about(graph, name: str) -> list[str]:
    """What else the word is: an argument or variable that holds a function, or a quoted name (like a tool's)."""
    file, _, word = str(name).replace("\\", "/").replace("::", ":").rpartition(":")
    word = word.removesuffix("()")
    outer, _, last = word.rpartition(".")
    lines, held = [], {}
    for (key, slot), given in graph.handed.items():
        if slot == last and given and f"/{key.split('::')[0]}".endswith(f"/{file.lstrip('/')}" if file else "") \
                and (not outer or key.endswith(outer)) and not is_test(key.split("::")[0]):
            held[key] = graph.real(given)
    if held:
        lines.append(f"{last} is an argument. What is put in it:")
        for key, given in list(held.items())[:8]:
            lines.append(f"  in {place(graph, key)}: " + ", ".join(place(graph, k) for k in given[:5]))
    spots = {True: {}, False: {}}
    for f, data in graph.files.items():
        if is_test(f) or (file and not f"/{f}".endswith("/" + file.lstrip("/"))):
            continue
        for text, scope, line, compared in data["words"] if not outer else ():
            if text == last:
                spots[compared].setdefault(f"{f}::{scope}", []).append(line)
    for compared, said in ((True, f'"{last}" in quotes is checked in:'), (False, f'"{last}" in quotes is also written in:')):
        if spots[compared]:
            lines.append(said)
            lines += [f"  {k.split('::')[0]}:{','.join(map(str, v[:4]))} in {place(graph, k).split(' (')[0]}"
                      for k, v in list(spots[compared].items())[:8 if compared else 4]]
    return lines


def _cut(lines: list[str]) -> str:
    more = len(lines) - LINES
    return "\n".join(lines[:LINES] + ([f"[{more} more lines. Ask about a smaller part.]"] if more > 0 else []))


def find(graph, name: str) -> str:
    found = lookup(graph, name)
    if not found:
        raise Miss(f"No function or class named {name}." + near(graph, name))
    return _cut([title(graph, k) for k in found] + about(graph, name))


def show(graph, name: str) -> str:
    """The text of one function only."""
    key = one(graph, name)
    d = graph.defs[key]
    text = (graph.root / d["file"]).read_text(encoding="utf-8-sig", errors="replace").split("\n")
    body = text[d["line"] - 1:d["end"]]
    kept = body[:260]
    more = f"\n[{len(body) - 260} more lines: read_file {d['file']} from line {d['line'] + 260}]" if len(body) > 260 else ""
    return f"{d['file']} lines {d['line']}-{d['end']} (the number and | are not in the file)\n" + "\n".join(
        f"{n}| {line}" for n, line in enumerate(kept, d["line"])) + more


def file_named(graph, path: str) -> str:
    want = str(path or "").replace("\\", "/").strip("/").lower()
    root = str(graph.root).replace("\\", "/").lower() + "/"
    want = want.removeprefix(root.strip("/") + "/").removeprefix("./")
    found = [f for f in graph.files if f.lower() == want] or [f for f in graph.files if want and f"/{f.lower()}".endswith("/" + want)]
    if len(found) == 1:
        return found[0]
    raise Miss(f"No code file {path} in {graph.root}." if not found else "Which one? " + ", ".join(found[:12]))


def outline(graph, path: str) -> str:
    name = file_named(graph, path)
    data = graph.files[name]
    lines = [f"{name} ({data['lines']} lines)" + (f" - {data['doc']}" if data["doc"] else "")]
    if data.get("error"):
        lines.append(f"WARNING: this file {data['error']}. The list may be old.")
    for d in data["defs"]:
        uses = len({x["from"] for x in graph.into.get(f"{name}::{d['q']}", ())})
        args = "" if d["kind"] == "class" else f"({short_args(d)})"
        lines.append(f"{'  ' * d['q'].count('.')}{d['line']}-{d['end']} {'class ' if d['kind'] == 'class' else ''}{d['name']}{args}"
                     + (f"  used by {uses}" if uses else "") + (f"  - {d['doc']}" if d["doc"] else ""))
    return _cut(lines)
