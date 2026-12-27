"""WHAT IS THERE ALREADY (12-26): when a step opens, a few lines say which files and tests of this job touch it and were changed before it began. The worker did steps ahead and then did them a second time, because nothing told it.
The app writes it down from the calls and matches by plain words. It is a hint, no check: nobody has to prove anything."""
from __future__ import annotations

import json
import re

from .own_words import words

KEEP, SHOWN = 400, 3                                  # rows that are kept; files that are shown
TESTS = re.compile(r"\btests\b|\btest (?:file|suite|cases?)\b|\bunittest|\bpytest|\btest_\w", re.I)
IS_TEST = re.compile(r"(?:^|/)(?:test_[^/]*|[^/]*_test|[^/]*\.(?:test|spec))\.\w+$|(?:^|/)tests/", re.I)
RAN = re.compile(r"^\s*(Ran \d+ tests?\b[^\n]{0,60}|=* ?\d+ (?:passed|failed)\b[^\n]{0,60})", re.M)
FILES = re.compile(r"\[Files in ([^\n]*?): created \d+(?: \((.*?)\))?, changed \d+(?: \((.*?)\))?, deleted \d+(?: \((.*?)\))?\.")
SMALL = set("file files main new old test tests program script app work step example sample small the and for with from into that this make made run out all one two add get set use it py md txt js json init".split())


def short(path: str, root: str = "") -> str:
    path, root = str(path).replace("\\", "/").strip().strip("\"'"), str(root).replace("\\", "/").rstrip("/")
    return path[len(root) + 1:] if root and path.lower().startswith(root.lower() + "/") else path.removeprefix("./")


def rows(call: dict, got: str, root: str = "") -> list[dict]:
    """What one call changed: [{"how", "files"}], and {"tests"} when tests ran."""
    try:
        a = json.loads(call.get("arguments") or "{}")
    except (ValueError, TypeError):
        a = {}
    a, name, got = a if isinstance(a, dict) else {}, call.get("name"), str(got)
    if name in ("write_file", "edit_file", "delete", "change_where"):
        files = [f for f in (a.get("files") if name == "change_where" else [a.get("path")]) or () if isinstance(f, str) and f.strip()]
        return [{"how": {"write_file": "written", "delete": "deleted"}.get(name, "changed"), "files": [short(f, root) for f in files[:40]]}] if files and not got.startswith("error:") else []
    if name not in ("run", "run_command"):
        return []
    out = []
    for where, *lists in FILES.findall(got)[-1:]:
        for how, names in zip(("made by a command", "changed by a command", "deleted"), lists):
            files = [short(n if re.match(r"\w:|/", n) else f"{where}/{n}", root) for x in names.split(", ") if (n := re.sub(r"\s+and \d+ more$|^and \d+ more$", "", x.strip())) and n != "..."]
            out += [{"how": how, "files": files[:40]}] if files else []
    ran = RAN.findall(got)
    return out + ([{"tests": " ".join(ran[-1].strip("= ").split())}] if ran else [])


def note(have: list, call: dict, got: str, root: str, n: int, at: int) -> list:
    return [*have, *({"n": n, "at": at, **r} for r in rows(call, got, root))][-KEEP:]


def stems(text: str) -> set[str]:
    return {(w.rstrip("s") or w)[:6] for w in words(text) if len(w) > 2 and w not in SMALL}


def asked(s, node: dict) -> str:
    """The words of a step. A small step of the app says nothing of its own: there it is what it belongs to."""
    while node.get("part") and (up := s.get(node["parent"])):
        node = up
    return f"{node['what']}\n{node.get('source') or ''}"


def touching(text: str, last: dict) -> list[str]:
    """The files that this step names, or that carry its words in their own name; the best first, then the newest."""
    low, tests, rated = text.lower().replace("\\", "/"), TESTS.search(text), []
    mine = stems(re.split(r"(?<=[\w)\"'])[.:;](?:\s|$)|complete when", text, maxsplit=1, flags=re.I)[0][:200])      # its first sentence: what comes behind it names half of the project
    for file, r in last.items():
        name = file.rsplit("/", 1)[-1]
        named = len(name) > 4 and re.search(rf"(?<![\w.-]){re.escape(name.lower())}(?!\w)", low)
        if not named and (r["how"] == "deleted" or re.match(r"[_~.]|tmp|temp", name, re.I) or IS_TEST.search(file) and not tests):
            continue                                  # its throwaway files, and tests where the step is not about tests
        same = len(stems(name) & mine)
        if named or same:
            rated.append((bool(named), same, r["n"], file))
    return [x[3] for x in sorted(rated, reverse=True)]


def told(s, node: dict) -> str:
    """The few lines under a step, "" = nothing that touches it."""
    if not node["parent"] or not s.made:
        return ""
    top = s.path(node)[0]
    mine = [r for r in s.made if r["at"] != node["id"] and (n := s.get(r["at"])) and s.path(n)[0] is top]
    last, text = {}, asked(s, node)
    for r in mine:
        for f in r.get("files") or ():
            last[f] = r
    files = touching(text, last)
    ran = next((r for r in reversed(mine) if r.get("tests")), None) if TESTS.search(text) else None
    if TESTS.search(text):
        files += [f for f, r in sorted(last.items(), key=lambda x: -x[1]["n"]) if IS_TEST.search(f) and r["how"] != "deleted" and f not in files]
    if not files and not ran:
        return ""
    step, groups = lambda r: f"step {s.number(s.get(r['at']))}, call {r['n']}", {}      # noqa: E731
    for f in files:                                   # many files of one command are one line
        groups.setdefault((last[f]["n"], last[f]["how"], f.rpartition("/")[0]), []).append(f)
    out = [f"- {'/'.join(fs[0].split('/')[-3:])}{f' and {len(fs) - 1} more beside it' if len(fs) > 1 else ''}: {how} ({step(last[fs[0]])})" for (_, how, _), fs in groups.items()]
    if len(out) > SHOWN:
        out[SHOWN:] = [f"- and {len(out) - SHOWN} more"]
    if ran:
        later = any(r.get("files") and r["n"] > ran["n"] for r in mine)
        out.append(f"- tests: {ran['tests']} ({step(ran)}{', files were changed after that' if later else ''})")
    return "\nDone in this job before this step, and it may touch it:\n" + "\n".join(out) + "\nLook at that before you do it again. Is this step done by it already: step_finished at once, in one sentence."
