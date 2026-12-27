"""The map: the most used files first, each with its most used functions, cut to a small size."""
from __future__ import annotations

from collections import defaultdict

from .names import is_test
from .views import short_args

SIZE = 4500          # characters, about 1,200-1,500 tokens
START = "[code map]"


def rank(graph, focus=()) -> dict[str, float]:
    """Files that much of the code uses, plus files that steer much of the code. focus: files in use now."""
    used, steers = _pages(graph, focus, False), _pages(graph, focus, True)
    return {n: used[n] + steers[n] for n in used}


def _pages(graph, focus, back: bool) -> dict[str, float]:
    """PageRank over files: a file that many (important) files link to is important."""
    names = list(graph.files)
    if not names:
        return {}
    to = defaultdict(lambda: defaultdict(float))
    for source, links in graph.out.items():
        a = source.split("::")[0]
        for x in links:
            b = x["to"].split("::")[0]
            if b and a != b:
                one, two = (b, a) if back else (a, b)
                to[one][two] += (1.0 if x["sure"] else 0.2) * (0.02 if is_test(a) or is_test(b) else 1.0)
    focus = [f for f in focus if f in graph.files]
    base = {n: (1 / len(focus) if n in focus else 0.0) if focus else 1 / len(names) for n in names}
    score = dict(base)
    for _ in range(25):
        new = {n: 0.15 * base[n] for n in names}
        for a in names:
            links = to.get(a)
            if links:
                total = sum(links.values())
                for b, w in links.items():
                    new[b] += 0.85 * score[a] * w / total
            else:
                for n in (focus or names):
                    new[n] += 0.85 * score[a] / len(focus or names)
        score = new
    return score


def make(graph, focus=(), size: int = SIZE) -> str:
    files = [n for n in graph.files if not is_test(n)]
    tests = [n for n in graph.files if is_test(n)]
    if not graph.files:
        return f"{START} No code files in {graph.root}."
    score = rank(graph, focus)
    used = {k: len({x["from"] for x in v if not is_test(x["from"])}) for k, v in graph.into.items()}
    lines = [f"{START} {graph.root}: {len(files)} code files" + (f" and {len(tests)} test files" if tests else "")
             + ". Most important first; (n) = used by n places."]
    left, rest = size - len(lines[0]) - 500, []
    for name in sorted(files, key=lambda n: (-score.get(n, 0), n)):
        data = graph.files[name]
        tops = sorted((d for d in data["defs"] if "." not in d["q"] or d["in_class"]),
                      key=lambda d: (-used.get(f"{name}::{d['q']}", 0), d["line"]))[:4]
        text = f"{name} ({data['lines']} lines)" + (f": {data['doc'][:90]}" if data["doc"] else "")
        for d in tops:
            n = used.get(f"{name}::{d['q']}", 0)
            args = "" if d["kind"] == "class" else f"({short_args(d)[:50]})"
            text += f"\n  {d['line']} {'class ' if d['kind'] == 'class' else ''}{d['q']}{args}" + (f" ({n})" if n else "")
        if len(text) + 1 > left:
            rest.append(name)
            continue
        left -= len(text) + 1
        lines.append(text)
    if rest:
        groups = defaultdict(int)
        for name in rest:
            groups[name.rpartition("/")[0] or "."] += 1
        lines.append("Not shown: " + ", ".join(f"{n} in {d}" for d, n in sorted(groups.items())[:12])
                     + ". op outline with path lists any file.")
    broken = [n for n, d in graph.files.items() if d.get("error")]
    if broken:
        lines.append("Do not parse right now: " + ", ".join(broken[:5]))
    return "\n".join(lines)
