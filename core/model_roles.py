"""WHICH MODEL FOR WHAT (his plan F, 12-26). A role is a small text file: name, about, tests, counts. Built in: catalog/model_roles; his own and those the local model writes: config/model_roles (same name = instead of the built-in one).
Every test the app runs by itself (web/keep_testing.py) leaves one line here with the model that did it, so the table fills by itself, without changing models. Both copies read the same file.
How it is scored: only tests that BOTH models did are compared, the last three runs of each. "right" = the share of the checks that were right. Closer than 5 points counts as equal, then the faster one wins where speed counts.
"never a wrong yes": one wrong yes in the last three runs and the model is out for that role."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import shared_model

CLOSE = .05
RUNS = 3


def _parse(text: str, file: str) -> dict | None:
    rows = {k.strip().lower(): v.strip() for k, v in re.findall(r"(?m)^\s*(\w+)\s*:\s*(.+)$", text)}
    tests = [tuple(t.split(None, 1)) for t in re.split(r"\s*,\s*", rows.get("tests", "")) if len(t.split(None, 1)) == 2]
    return {"id": file, "name": rows["name"], "about": rows.get("about", ""), "tests": tests, "counts": rows.get("counts", "right, then speed")} if rows.get("name") and tests else None


def roles(base) -> list[dict]:
    out = {}
    for folder in (Path(__file__).resolve().parents[1] / "catalog" / "model_roles", Path(base) / "config" / "model_roles"):
        for file in sorted(folder.glob("*.txt")) if folder.is_dir() else ():
            if (role := _parse(file.read_text(encoding="utf-8", errors="replace"), file.stem)):
                out[file.stem] = role
    return list(out.values())


def _file() -> Path:
    return shared_model.folder() / "role_results.jsonl"


def results() -> list[dict]:
    out = []
    try:
        for line in _file().read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if row.get("reset"):                  # another file stands behind this name now (web/model_renew.py)
                    out = [r for r in out if r["model"] != row["model"]]
                else:
                    out.append(row)
            except ValueError:
                pass
    except OSError:
        pass
    return out


def outcome(name: str, text: str) -> dict | None:
    """What a summary.md says: {right, of, wrong_yes}. None = the test did not come to its end."""
    if (m := re.search(r"(?m)^(\d+) cases in \d+ s.*?WRONG GO: (\d+).*?Extra boxes: (\d+)", text)):
        return {"right": int(m[1]) - int(m[2]) - int(m[3]), "of": int(m[1]), "wrong_yes": int(m[2])}
    m = re.search(rf"(?m)^## {re.escape(name)}[^:\n]*: (\d+) of (\d+) right; ([^,\n]+)", text)
    if not m or m[3].startswith(("stopped", "BROKE")) or not int(m[2]):
        return None
    missed = re.search(r"(?m)^not right: missed (\d+)", text)
    return {"right": int(m[1]), "of": int(m[2]), "wrong_yes": int(missed[1]) if missed else 0}


def keep(model: dict, part: str, name: str, text: str, minutes: float) -> bool:
    """model: {"key", "label"} as the server says it."""
    got = outcome(name, text)
    if not got or not model.get("key"):
        return False
    _file().parent.mkdir(parents=True, exist_ok=True)
    with _file().open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.time(), "model": model["key"], "label": str(model.get("label") or model["key"]).split(" · Unsloth")[0], "test": f"{part} {name}", **got, "minutes": round(minutes, 1)}) + "\n")
    return True


def instead(model: str, rows: list[dict]) -> None:
    """What this model did so far does not count any more; rows are its results now."""
    _file().parent.mkdir(parents=True, exist_ok=True)
    with _file().open("a", encoding="utf-8") as f:
        f.write("".join(json.dumps(r) + "\n" for r in [{"model": model, "reset": True}, *({**r, "model": model} for r in rows)]))


def _of(rows: list[dict], model: str, tests) -> dict[str, dict]:
    """test -> what this model did there, over its last runs."""
    out = {}
    for test in (" ".join(t) for t in tests):
        last = [r for r in rows if r["model"] == model and r["test"] == test][-RUNS:]
        if last:
            out[test] = {"right": sum(r["right"] / r["of"] for r in last) / len(last), "minutes": sum(r["minutes"] for r in last) / len(last), "wrong_yes": sum(r.get("wrong_yes", 0) for r in last), "runs": len(last)}
    return out


def better(role: dict, a: dict, b: dict) -> int:
    """1 = a, -1 = b, 0 = the same or not to be said. a and b: what _of() gave."""
    both = [t for t in a if t in b]
    if "never" in role["counts"]:
        bad = [any(x[t]["wrong_yes"] for t in x) for x in (a, b)]
        if bad[0] != bad[1]:
            return -1 if bad[0] else 1
    if len(both) * 2 < len(role["tests"]):
        return 0
    gap = sum(a[t]["right"] - b[t]["right"] for t in both) / len(both)
    if abs(gap) >= CLOSE:
        return 1 if gap > 0 else -1
    if "speed" not in role["counts"]:
        return 0
    slow, fast = sum(a[t]["minutes"] for t in both), sum(b[t]["minutes"] for t in both)
    return 0 if abs(slow - fast) < .1 * max(slow, fast, .1) else 1 if slow < fast else -1


def table(base) -> list[dict]:
    """For the page: each role with its models, the best one first."""
    rows, out = results(), []
    models = list(dict.fromkeys(r["model"] for r in rows))
    label = {r["model"]: r["label"] for r in rows}
    for role in roles(base):
        did = {m: _of(rows, m, role["tests"]) for m in models}
        did = {m: d for m, d in did.items() if d}
        order = sorted(did, key=lambda m: (-sum(better(role, did[m], did[o]) for o in did if o != m), -len(did[m])))
        out.append({**role, "tests": [" ".join(t) for t in role["tests"]], "models": [{
            "key": m, "label": label[m], "right": round(100 * sum(x["right"] for x in did[m].values()) / len(did[m])), "minutes": round(sum(x["minutes"] for x in did[m].values())), "done": len(did[m]),
            "out": "never" in role["counts"] and any(x["wrong_yes"] for x in did[m].values()),
            "weak": [t.split(None, 1)[1] for t, x in did[m].items() if x["right"] < .75], "left": [t for t in (" ".join(t) for t in role["tests"]) if t not in did[m]]} for m in order]})
    return out


def next_test(base, model: str, first: list[str]) -> tuple[str, str] | None:
    """The next test a role he put first still needs with this model. first: ids of roles."""
    rows = results()
    for role in (r for id_ in first for r in roles(base) if r["id"] == id_):
        did = _of(rows, model, role["tests"])
        if (left := [t for t in role["tests"] if " ".join(t) not in did]):
            return left[0]
    return None
