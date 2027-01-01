"""HIS OWN short tests and kinds of work (his words 01-01 08:02: own tests and own categories from the start; nothing graded by him, always by the app). Kept in short_own.json beside the answers, so both copies of the app have them.
They go into the bank like all others (id <kind>.own_<number>): the same runs, the same switches, the same page. The question is the same for every seed, so three seeds are three tries."""
from __future__ import annotations

import re
import time
import uuid

from .. import shared_model
from ..store import JsonStore
from . import bank
from .gen import form, has, low, number

HOW = {"is": "The answer is exactly this", "has": "The answer contains all of this", "number": "The answer is this number"}
TEXT, RIGHT, NAME = 8000, 2000, 60
_seen: dict = {"stamp": None, "at": 0.0}


def box() -> JsonStore:
    return JsonStore(shared_model.folder() / "short_own.json", {"kinds": [], "tests": []})


def mine(id_: str) -> bool:
    return id_.split(".")[-1].startswith("own_")


def _question(t: dict) -> bank.Q:
    right = t["right"]
    if t["how"] == "number":
        want = number(right)
        return bank.Q(t["text"], lambda a: "" if abs(float(a["answer"]) - want) < 1e-9 else f"{a['answer']}, right is {right}", {"answer": want}, [{"answer": want + 1}], form(answer="number"))
    if t["how"] == "is":
        tidy = lambda x: re.sub(r"[\s.!]+$", "", low(x))      # noqa: E731
        return bank.Q(t["text"], lambda a: "" if tidy(a["answer"]) == tidy(right) else f"{str(a['answer'])[:200]}, right is {right}", {"answer": right}, [{"answer": right + " not"}], form(answer="string"))
    parts = [p.strip() for p in right.splitlines() if p.strip()]
    return bank.Q(t["text"], lambda a: "" if not (gone := [p for p in parts if not has(a, p)]) else "missing: " + ", ".join(gone), "\n".join(parts), ["nothing of it"])


def sync(now: bool = False) -> None:
    """Puts what the file says into the bank. Looked at once a second at most: the bank is asked all the time."""
    if not now and time.monotonic() - _seen["at"] < 1:
        return
    _seen["at"], file = time.monotonic(), box()
    try:
        st = file.path.stat()
        stamp = (str(file.path), st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = (str(file.path), 0, 0)
    if stamp == _seen["stamp"]:
        return
    d = file.load()
    for id_ in [i for i in bank.CASES if mine(i)]:
        del bank.CASES[id_]
    for kind in [k for k in bank.KINDS if k.startswith("own_")]:
        del bank.KINDS[kind]
    bank.KINDS.update({k["id"]: (k["name"], k.get("about") or "") for k in d["kinds"]})
    for t in d["tests"]:
        if t["kind"] in bank.KINDS:
            bank.CASES[t["id"]] = bank.Case(t["id"], t["kind"], 2, lambda _r, t=t: _question(t))
    bank.make.cache_clear()
    bank.mark.cache_clear()
    _seen["stamp"] = stamp


def _words(value, most: int, what: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"{what} is missing.")
    if len(text) > most:
        raise ValueError(f"{what} is too long: {len(text)} signs, {most} at most.")
    return text


def keep_kind(d: dict) -> str:
    """{"id"?, "name", "about"?}"""
    sync(True)
    name = " ".join(_words(d.get("name"), NAME, "The name").split())
    id_ = str(d.get("id") or "") or "own_" + uuid.uuid4().hex[:6]
    if d.get("id") and (not id_.startswith("own_") or id_ not in bank.KINDS):
        raise ValueError("Only a kind of work of your own can be changed.")
    if any(low(n) == low(name) and k != id_ for k, (n, _a) in bank.KINDS.items()):
        raise ValueError(f"There is a kind called {name} already.")
    row = {"id": id_, "name": name, "about": str(d.get("about") or "").strip()[:300]}
    box().change(lambda x: {"kinds": [*(k for k in x["kinds"] if k["id"] != id_), row] if not d.get("id") else [row if k["id"] == id_ else k for k in x["kinds"]]})
    sync(True)
    return id_


def keep_test(d: dict) -> str:
    """{"id"?, "kind", "name", "text", "how", "right"}. A test that is changed is another question: the answers to the old one do not count any more."""
    sync(True)
    kind, how = str(d.get("kind") or ""), str(d.get("how") or "")
    if kind not in bank.KINDS or kind in bank.EYES:
        raise ValueError("Choose a kind of work for it.")
    if how not in HOW:
        raise ValueError("Choose how the answer is checked.")
    row = {"kind": kind, "name": " ".join(_words(d.get("name"), NAME, "The name").split()), "text": _words(d.get("text"), TEXT, "The question"), "how": how, "right": _words(d.get("right"), RIGHT, "The right answer")}
    if how == "number":
        try:
            number(row["right"])
        except (TypeError, ValueError):
            raise ValueError("The right answer has to be a number.") from None
    old = str(d.get("id") or "")
    if old and not (mine(old) and old in bank.CASES):
        raise ValueError("Only a test of your own can be changed.")
    id_ = old if old.startswith(kind + ".") else f"{kind}.own_{uuid.uuid4().hex[:8]}"
    box().change(lambda x: {"tests": [{"id": id_, **row} if t["id"] == old else t for t in x["tests"]] if old else [*x["tests"], {"id": id_, **row}]})
    sync(True)
    from . import store
    store.judge_again()                               # only the right answer was changed: what they said is looked at once more
    return id_


def drop(id_: str) -> None:
    """A test, or a kind with all its tests."""
    sync(True)
    if not mine(id_):
        raise ValueError("Only your own can be deleted. The others have a switch.")
    box().change(lambda x: {"tests": [t for t in x["tests"] if t["id"] != id_ and t["kind"] != id_], "kinds": [k for k in x["kinds"] if k["id"] != id_]})
    sync(True)


def titles() -> dict[str, str]:
    return {t["id"]: t["name"] for t in box().load()["tests"]}


def one(id_: str) -> dict | None:
    return next((t for t in box().load()["tests"] if t["id"] == id_), None)
