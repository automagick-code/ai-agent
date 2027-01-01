"""RUNS THE SHORT TESTS (core/short) with the model that is loaded: part "short" of web/api_bench.py, so the button, the inbox, "Keep testing" and the tests while he is away all start and stop it the same way.
After each answer a line is written; broken off at any time, it goes on with the next question that is missing. Does he use the model or, in a run he did not start himself, the PC, the question under way is dropped within a second and asked again later.
What was not right is written down with question and answer in logs/short_tests.md: a case that is faulty is found by reading it."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from core import picture_send, quiet, shared_model, turns
from core.short import ask, bank, report, store, table

BAD, REST = 3, 3                                      # so many questions in a row the server may refuse; seconds between two looks while it waits


def names() -> list[str]:
    return [*bank.KINDS, *bank.all_()]


def he_uses(app) -> bool:
    """He, not a test: in this copy or in the other one."""
    return any(not str(c).startswith("try") for c in turns.line()) or shared_model.he_works(app, 15) or shared_model._last["his"] > time.time() - 15


def held(app, by_hand: bool) -> bool:
    """Not now? A run he started himself goes on while he uses the PC, only not while he uses the model."""
    if by_hand:
        return he_uses(app)
    used = max(shared_model._last["his"], float(shared_model.other(app).get("his") or 0) if shared_model._last["on"] else 0)
    return he_uses(app) or bool(quiet.why_not(app, used))


def model(app) -> dict:
    st = app.server.status()
    exe = str(st.get("exe") or "")
    return {"key": st.get("key") or "", "label": str(st.get("label") or st.get("key") or "").split(" \u00b7 Unsloth")[0], "build": next((p for p in Path(exe).parts if p.startswith("llama.cpp")), Path(exe).parent.name) if exe else "", "state": st.get("state"), "port": st.get("port")}


def sees(app) -> bool:
    """Can the loaded model see? No answer just now counts as no: the questions come again at the next run."""
    port = app.server.status().get("port")
    return bool(port and picture_send.sees(port))


def todo(key: str, only, seeds: int = 0, again: int = 1) -> list[tuple[str, int, int]]:
    """What is missing, kind after kind. only: kinds and single cases."""
    now, out = table.now(), []
    for kind in bank.KINDS:
        cases = [c for c in only if c.split(".")[0] == kind and "." in c]
        if kind in only or cases:
            out += [x for x in now.left(key, kind, seeds, again) if kind in only or x[0] in cases]
    return out


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    """use: {"seeds": n} (else as many as are needed), {"again": n} (the same question n times: does the same model answer it the same way?), {"by_hand": true}, {"waits": true} (from the inbox: waits until he is away)."""
    from . import api_bench
    use = use or {}
    seeds, again, by_hand = int(use.get("seeds") or 0), max(1, int(use.get("again") or 1)), use.get("by_hand") is True
    who, only = model(app), tuple(only) or tuple(bank.KINDS)
    did, failed, refused, began, how = [], [], 0, time.time(), "finished"
    if any(o.split(".")[0] in bank.EYES for o in only) and not sees(app):      # it would refuse every picture, and three refusals end a run
        only = tuple(o for o in only if o.split(".")[0] not in bank.EYES)
        how = how if only else "stopped: this model can not see pictures"
    dropped = lambda: stop() or (by_hand or use.get("waits")) and held(app, by_hand)      # noqa: E731  the others are stopped from outside
    seen: set = set()
    while only and not stop():
        left = [x for x in todo(who["key"], only, seeds, again) if x not in seen]      # after the first three seeds five more may be wanted
        if not left:
            break
        api_bench._state.update(total=len(did) + len(left), done=len(did))
        for case, seed, n in left:
            while (by_hand or use.get("waits")) and not stop() and held(app, by_hand):
                api_bench._state["now"] = "waits until you do not need the model" if by_hand else "waits until you are away"
                time.sleep(REST)
            now = model(app)
            if stop():
                break
            if now["state"] != "ready" or now["key"] != who["key"]:
                how = "stopped: the model was changed"
                break
            if case not in bank.all_():               # a test of his own that he deleted meanwhile
                seen.add((case, seed, n))
                continue
            api_bench._state.update(now=f"{bank.KINDS[case.split('.')[0]][0]}: {len(did) + 1} of {len(did) + len(left) - left.index((case, seed, n))}", done=len(did))
            q = bank.make(case, seed)
            try:
                said = ask.one(now["port"], bank.CASES[case], q, dropped)
            except ask.Dropped:
                break                                 # the list is made anew, so it comes first again
            except ask.Refused as exc:
                refused += 1
                failed.append((case, seed, str(exc)))
                seen.add((case, seed, n))
                if refused >= BAD:
                    how = f"stopped: the model server did not take {BAD} questions in a row: {exc}"
                    break
                continue
            refused = 0
            points, why = bank.judge(q, said)
            did.append({**store.keep(who, case, seed, n, said, points, f"{'cut off at the limit; ' if said['cut'] and points < 1 else ''}{why}"), "think": said["think"][-1500:]})
        if how != "finished":
            break
    if stop() and how == "finished":
        how = "stopped"
    _write(app, Path(out), who, did, failed, how, time.time() - began, only)


def _write(app, out: Path, who: dict, did: list, failed: list, how: str, seconds: float, only) -> None:
    text = report.run(who, did, failed, how, seconds, only)
    (out / "summary.md").write_text(text, encoding="utf-8")
    logs = Path(app.base) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if did or failed:
        if (logs / "short_tests.md").is_file():       # the one before stays too: a run at night may be two
            shutil.copy2(logs / "short_tests.md", logs / "short_tests_before.md")
        shutil.copy2(out / "summary.md", logs / "short_tests.md")


def seconds_left(key: str, kinds=None) -> int:
    """An honest guess: what is missing, times what one took this model so far (else the others, else 40 seconds)."""
    now, total = table.now(), 0.0
    for kind in kinds or tuple(bank.KINDS):
        rows = now.by.get((key, kind)) or [r for (m, _k), rs in now.by.items() if m == key for r in rs] or now.rows
        total += len(now.left(key, kind)) * (sum(r["seconds"] for r in rows) / len(rows) if rows else 40)
    return round(total)


def more_to_come(key: str) -> bool:
    return any(table.now().left(key, k) for k in bank.KINDS)
