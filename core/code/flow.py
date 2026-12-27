"""How the code hangs together, as short text: callers, trace, impact."""
from __future__ import annotations

from .names import is_test
from .views import LINES, _cut, one, place, title

HOW = {"web": "web address", "ref": "passes it on / uses it", "handed in": "handed in as an argument"}


def _mark(link: dict) -> str:
    how = HOW.get(link["how"], "")
    if link["how"].startswith("in "):
        how = f"held by {link['how'][3:]}, handed on here"
    return (f"  [{how}]" if how else "") + ("" if link["sure"] else "  (guess)")


def callers(graph, name: str) -> str:
    key = one(graph, name)
    links = sorted(graph.into.get(key, ()), key=lambda x: (is_test(x["from"]), x["from"], x["line"]))
    if not links:
        return f"{title(graph, key)}\nNo callers found. It may be started from outside (a button, a web address, " \
               "a setting) or through a variable. Try op live, or search_files for its name."
    lines = [title(graph, key), "Used by:"]
    for x in links:
        lines.append(f"  {x['from'].split('::')[0]}:{x['line']} in {place(graph, x['from']).split(' (')[0]}{_mark(x)}")
    return _cut(lines)


def helper(graph, key: str) -> bool:
    """A small function used all over (like $ or now): it would only fill up a trace."""
    d = graph.defs[key]
    return d["end"] - d["line"] < 25 and len({x["from"] for x in graph.into.get(key, ()) if not is_test(x["from"])}) >= 20


def trace(graph, name: str, depth: int = 3) -> str:
    """What happens after this: the functions it leads to, in the order they are written."""
    start = one(graph, name)
    for level in range(max(1, min(int(depth or 3), 6)), 0, -1):      # as deep as fits in one answer
        lines = _tree(graph, start, level)
        if len(lines) <= LINES:
            break
    return _cut(lines)


def _tree(graph, start: str, depth: int) -> list[str]:
    seen, left_out, body = set(), [], []

    def walk(key: str, level: int) -> None:
        seen.add(key)
        told = set()
        links = graph.out.get(key, ())
        called = {x["to"] for x in links if x["how"] != "ref"}
        for x in links:
            pad, what = "  " * level, x["to"] or x["name"]
            if what in told or (x["how"] == "ref" and (what in called or graph.defs[what]["kind"] == "class")):
                continue
            told.add(what)
            if not x["to"]:
                body.append(f"{pad}{x['line']}: {x['name']}(...) is an argument; what runs depends on the caller. op live shows it")
                continue
            if helper(graph, what) and what != start:
                left_out.append(graph.defs[what]["q"])
                continue
            kids = any(k["to"] and not helper(graph, k["to"]) for k in graph.out.get(what, ()))
            again = " ..." if kids and (what in seen or level >= depth) else ""
            body.append(f"{pad}{x['line']}: {place(graph, what)}{_mark(x)}{again}")
            if what not in seen and level < depth:
                walk(what, level + 1)

    walk(start, 1)
    if not body:
        return [title(graph, start), "It calls nothing else in this project."
                + (f" (Only small helpers: {', '.join(dict.fromkeys(left_out))})" if left_out else "")]
    lines = [title(graph, start), "Leads to (line of the call, in written order; not every line runs every time):"]
    if any(line.endswith("...") for line in body):
        lines.append("(... = goes further: already shown, or trace that one)")
    if left_out:
        lines.append("(small helpers left out: " + ", ".join(list(dict.fromkeys(left_out))[:10]) + ")")
    return lines + body


def impact(graph, name: str) -> str:
    """Everything that reaches this, nearest first, and the tests that cover it."""
    key = one(graph, name)
    seen, level, rings, guess = {key}, [key], [], False
    while level and len(rings) < 6:
        after = []
        for k in level:
            for x in graph.into.get(k, ()):
                if x["from"] not in seen:
                    seen.add(x["from"])
                    after.append(x["from"])
                    guess = guess or not x["sure"]
        if after:
            rings.append(after)
        level = after
    real = [[k for k in ring if not is_test(k)] for ring in rings]
    tests = sorted({k.split("::")[0] for ring in rings for k in ring if is_test(k)})
    lines = [title(graph, key)]
    for n, ring in enumerate(real):
        if ring:
            lines.append("Uses it directly (check these):" if n == 0 else f"{n + 1} steps away:")
            lines += [f"  {place(graph, k)}" for k in sorted(ring)[:25]]
            if len(ring) > 25:
                lines.append(f"  and {len(ring) - 25} more")
    if not any(real):
        lines.append("Nothing else in the project's code was found using it.")
    addresses = [a for a, keys in graph.routes.items() if seen & set(keys)]
    if addresses:
        lines.append("Web addresses that reach it: " + ", ".join(sorted(addresses)[:15]))
    lines.append("Test files that reach it: " + (", ".join(tests[:15]) or "none found"))
    if guess:
        lines.append("Some links are guesses by name.")
    return "\n".join(lines[:LINES * 2])
