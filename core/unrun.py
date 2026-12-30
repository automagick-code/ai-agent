"""TESTS THAT COULD NOT RUN after a change (his word 12-30: "if it just gives up ... I didn't know if it was following whatever rules"): what the user reads, and what the model is told, once in a reply. checks.py asks here.
"Could not run" is neither passed nor failed. But a test that did run before the change and can not even start now was broken by it."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

ITSELF = "needs pytest itself"                        # the same words as in small_pytest.py, which runs in another Python


def said(cannot: dict) -> str:
    """2 need pytest itself; 1 needs the package numpy"""
    what = Counter()
    for why in cannot.values():
        m = re.search(r"needs ([^,(]+)", why)
        what[m[1].strip() if m else "a fixture that is not in the project"] += 1
    return "; ".join(f"{n} need{'s' if n == 1 else ''} {x}" for x, n in what.most_common(4)) + ("; and more" if len(what) > 4 else "")


def was(name: str, cannot: dict) -> bool:
    """Could this one not run before either? Also when its whole file did not load."""
    return name in cannot or name.split("::")[0] in cannot


def lost(first: dict | None, now: dict, touched) -> dict:
    """{test: why} of those the change broke. A test the model wrote or changed itself may want a package that is not here; that is no fault of its program, unless it is a file it moved away."""
    if not first or "none" in first:
        return {}
    stems = {part.lower() for p in touched for part in (Path(p).stem, Path(p).parent.name)}
    out = {}
    for name, why in (now.get("cannot") or {}).items():
        m = re.search(r"needs the package (\w+)", why)
        if was(name, first.get("cannot") or {}) or not m and "not in the project's files" not in why:
            continue
        mine = name.split("::")[0].removesuffix(".py").replace("\\", "/").replace("/", ".").lower().split(".")
        if not any(part in stems for part in mine if re.match(r"test_|.*_test$|tests?$", part) and part not in ("test", "tests")) or m and m[1].lower() in stems:
            out[name] = why
    return out


def tell(rows: list[tuple[Path, dict]]) -> str:
    """For the model."""
    out = []
    for home, cannot in rows:
        names = list(cannot.items())
        out += [f"- {home}: {n}: {why}" for n, why in names[:12]] + ([f"- and {len(names) - 12} more in {home}"] if len(names) > 12 else [])
    return ("These tests could NOT run, so they say nothing about your changes:\n" + "\n".join(out)
            + "\n\nCheck what you changed another way: run the program on a small example, or a few lines that call it. Did you do that already, do not do it again. Install nothing for it and do not rewrite these tests; the user gets a button where one helps. "
            "Then tell the user briefly what you did, that these tests did not run, and how you checked instead.")
