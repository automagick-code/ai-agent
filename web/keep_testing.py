"""KEEP TESTING (his word, 12-26 16:54: "do tests unless I tell you to stop"). While the switch on Tools > Bench is on, the app gives itself one test after the other, round and round, without Claude and without anybody at the PC.
It gives way to him: does he write in a chat, dictate, or touch mouse or keyboard, the test is broken off within seconds, and the next one begins when the PC is free again: core/quiet.py, day or night, never while he or another program works (his word 12-29). Requests in the inbox go first.
Every result is one line in logs/keep_testing.md: when, what, how much of it was right, how long."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from core import model_roles, quiet
from core.store import JsonStore

GONE = re.compile(r"BROKE: (?:Connection\w*Error|RemoteDisconnected|URLError|IncompleteRead)")      # the model was taken away under it: his copy was closed (12-26 21:19), no fault of the test
HERE = 20                                             # seconds: a touch of the mouse this short ago means that he is at the PC
TRIES = 3                                             # so many times broken off for him, then the next test gets its turn: one long job stood in the way of all others for two days (12-30 to 01-01)
TIMED = {"stack": 40, "chat": 20}                     # minutes, at most
_short: dict = {}                                    # (model, kind) -> what was left when it was begun last: no progress, no second time
_last = {"his": 0.0, "mine": None, "parked": False, "load": 0.0, "own": False}                    # when he used it last; the test that this file started: (part, name, folder)


def _store(app) -> JsonStore:
    return JsonStore(Path(app.base) / "config" / "keep_testing.json")


def rounds() -> list[tuple[str, str]]:
    """Short talks and long jobs mixed. None of them needs mouse and keyboard or opens a window."""
    from tasks import chat_try, everyday, small_jobs
    talks = [("chat", n) for n in [*everyday.TALKS, *(x for x in chat_try.TALKS if x != "input" and x not in everyday.TALKS)]]
    jobs = [("stack", n) for n in ("shop", "twelve", "till", "score", "school", "trips", "logs", "club", "words", "data", "bikes", "office", "forty", "fake_mp3", "fake_labels", "fake_apart", "dry_ghidra")]
    small = [("stack", n) for n in [*small_jobs.JOBS, *small_jobs.FAKE]]      # one confusion each, minutes: three times in a round, so that they say something
    out = []
    for n, job in enumerate(jobs):                    # one long job after every second talk
        out += talks[n * 2:n * 2 + 2] + [small[n % len(small)], job]
    return out + talks[len(jobs) * 2:] + [("guard", "all"), ("leaves", "all"), ("spoken", "all"), ("learning", "all")]


def on(app) -> bool:
    return _store(app).load().get("on") is True


def switch(app, value: bool) -> None:
    from . import api_bench
    _store(app).update(on=value is True)
    if not value and api_bench._state.get("running") and _last["mine"]:
        api_bench._state["stop"] = True               # he would rather have a test broken off than wait for its end


def _he_is_here() -> bool:
    """Does one of his chats work or wait for the model? The chats of the tests are called try..., and long jobs stand in no line."""
    from core import turns
    return any(not str(chat).startswith("try") for chat in turns.line())


def _way(row, at: int = 4) -> dict | None:
    """The way that is compared, when this test belongs to a comparison: {"way", "test", "use"}."""
    return row[at] if len(row) > at and isinstance(row[at], dict) else None


WAYS = {"planner": {"plan": True}, "steps": {"plan": False}, "alone": {"bare": True}}      # with planner and steps; steps without a planner; the model alone with the same tools


def compare(app, only: list[str], ways: list[str], times: int = 1, first: bool = False) -> int:
    """Each test in each way, round after round, so that a comparison broken off halfway still says something. first: before what waits already. Results: logs/compare.jsonl."""
    from . import api_bench
    names = api_bench.parts()["stack"]["names"]
    if (bad := [x for x in only if x not in names] + [w for w in ways if w not in WAYS]) or not only or not ways:
        raise ValueError(f"Not known: {', '.join(bad) or 'nothing asked'}.")
    rows = [{"way": w, "test": n, "use": WAYS[w]} for _ in range(max(1, min(times, 5))) for n in only for w in ways]
    old = _store(app).load().get("compare") or []
    _store(app).update(compare=[*rows, *old] if first else [*old, *rows])
    return len(rows)


def _how_it_went(folder, name: str) -> dict:
    """Turns, repeats, calls sent back and words of doubt (tasks/confusion.py): two ways may both be right and one of them confuses it."""
    try:
        r = json.loads((Path(folder) / "confusion.json").read_text(encoding="utf-8"))[name]
        return {"turns": r["turns"], "same": len(r["twice"]), "back": sum(r["back"].values()), "doubts": r["doubts"], "thinking": r["thinking"]}
    except (OSError, ValueError, KeyError):
        return {}


def _write_down(app) -> None:
    """The line of the test that has ended."""
    part, name, folder, began = _last["mine"][:4]
    way = _way(_last["mine"])
    _last["mine"] = None
    _store(app).update(mine=None)
    try:
        text = (Path(folder) / "summary.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    m = re.search(rf"(?m)^## {re.escape(name)}[^:\n]*: (\d+) of (\d+) right; ([^,\n]+)", text)
    if m is None and (got := model_roles.outcome(name, text)):      # the security bot writes its own kind of line
        m = [None, got["right"], got["of"], "finished"]
    if way and not _last["parked"] and m:
        with (Path(app.base) / "logs" / "compare.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M"), "model": app.server.status().get("key", ""), "way": way["way"], "test": name, "right": int(m[1]), "of": int(m[2]), "how": m[3], "minutes": round((time.time() - began) / 60, 1), "folder": Path(folder).name, **_how_it_went(folder, name)}) + "\n")
    if not way and not _last["parked"] and part != "short":
        model_roles.keep(app.server.status(), part, name, text, (time.time() - began) / 60)
    wrong = re.search(r"(?m)^not right: (.+)$", text)
    said = f"{m[1]} of {m[2]} | {m[3]}" if m else "- | broken off, no result"
    cut = _last["parked"] or not text or bool(GONE.search(text))
    if (times := _times(app, name, cut)) >= TRIES:
        _last["parked"] = False
        said = said.split(" | ")[0] + f" | broken off {times} times, set aside"
    elif cut:
        _last["parked"] = False
        there = any(Path(folder).glob("*_kept"))
        _store(app).update(again=[part, name, Path(folder).name if there else "", *([way] if way else [])])
        said = said.split(" | ")[0] + " | parked, goes on later"
    file = Path(app.base) / "logs" / "keep_testing.md"
    new = not file.exists()
    with file.open("a", encoding="utf-8") as f:
        f.write(("# Keep testing\n| When | Test | Right | How it ended | Minutes | Not right | Folder |\n|---|---|---|---|---|---|---|\n" if new else "")
                + f"| {time.strftime('%m-%d %H:%M')} | {name}{" (" + way["way"] + ")" if way else ""}, {str(app.server.status().get("key", "")).split("/")[-1][:40]} | {said} | {(time.time() - began) / 60:.0f} | {(wrong[1] if wrong else '')[:200].replace('|', '/')} | {Path(folder).name} |\n")


def _times(app, name: str, cut: bool) -> int:
    """How often this test was broken off in a row. At TRIES it is set aside for a day; a test that ended begins at 0 again."""
    kept = _store(app).load()
    row, aside = dict(kept.get("cut") or {}), dict(kept.get("aside") or {})
    times = int(row.pop(name, 0)) + 1 if cut else 0
    if times >= TRIES:
        aside[name] = time.time()
    elif times:
        row[name] = times
    _store(app).update(cut=row, aside=aside)
    return times


def _aside(kept: dict, name: str) -> bool:
    return time.time() - float((kept.get("aside") or {}).get(name) or 0) < 86400


def _load(app) -> None:
    from . import api
    key = app.settings.load().get("starred", "")
    if key and app.find_quant(key):
        api.load(app, {"body": {"quant": key}})
        _last["own"] = True


def _he_uses(app) -> bool:
    from core import shared_model
    return _he_is_here() or shared_model.he_works(app, 15) or shared_model._last["his"] > time.time() - 15 or quiet.untouched() < HERE


def give_way(app) -> bool:
    """Every two seconds while a test runs (web/bench_inbox.py): is he back, or is the night over? The test is stopped and goes on later. A model loaded only for the tests is let go: it fills his memory."""
    from . import api_bench
    used = _he_uses(app)
    if used:
        _last["his"] = time.time()
    if not used and quiet.in_hours(quiet.Options(app.settings.load())):
        return False
    if api_bench._state.get("running") and _last["mine"]:
        if not _last["parked"]:
            api_bench._state["stop"], _last["parked"] = True, True      # it goes on with it afterwards
        return True
    if _last["own"] and not api_bench._state.get("running"):
        _last["own"] = False
        if not app.server.status().get("borrowed"):
            app.server.stop()
    return False


def step(app) -> str:
    """Every 20 seconds, from the inbox when nothing waits there."""
    from core import awake, shared_model, which_copy
    from . import api_bench, api_speed
    theirs = shared_model.his_tests(app)
    app.testing = bool(api_bench._state.get("running")) or api_speed.busy(app) or on(app) and not theirs      # his copy looks at it and begins only when this is False: web/idle_tests.py
    if on(app):
        quiet.look(app, bool(api_bench._state.get("running")) or theirs or api_speed.busy(app))
    if give_way(app):
        return "gives way"
    free = not quiet.why_not(app, _last["his"])
    if on(app) and free:
        awake.nudge()                                 # the PC must not fall asleep over it
    running = bool(api_bench._state.get("running"))
    if theirs and running and _last["mine"]:          # the tests of his copy change the model: this one is parked first and goes on after them
        api_bench._state["stop"], _last["parked"] = True, True
        return "gives way"
    if running or api_speed.busy(app):
        return "busy"
    if not _last["mine"] and (kept := _store(app).load().get("mine")):      # the app was restarted since
        _last["mine"] = tuple(kept)
    if _last["mine"]:
        _write_down(app)
    if theirs:
        return "his copy tests"
    if on(app) and free and which_copy.workshop(app.base) and app.server.status().get("state") in ("idle", "error") and not shared_model.other(app) and time.time() - _last["load"] > 600:
        _last["load"] = time.time()                   # his copy is closed: the workshop loads the model itself
        _load(app)
        return "loads the model"
    if not on(app) or app.server.status().get("state") != "ready" or not free:
        return "rests"
    kept, todo, more, way = _store(app).load(), rounds(), {}, None
    if kept.get("again"):                             # broken off for him: a long job goes on where it stood, a short talk begins anew
        part, name, run = kept["again"][:3]
        way = _way(kept["again"], 3)
        more = {**(way or {}).get("use", {}), **({"from": run} if part == "stack" and run else {})}
        _store(app).update(again=None)
    elif kept.get("compare"):                         # what was asked to be compared goes first (inbox: "compare"); it gives way to him like every other test
        way, rest = kept["compare"][0], kept["compare"][1:]
        part, name, more = "stack", way["test"], way["use"]
        _store(app).update(compare=rest)
    else:
        want = model_roles.next_test(app.base, app.server.status().get("key", ""), kept.get("roles") or [])
        want = want or _short_next(app.server.status().get("key", ""))
        if want and want[0] in api_bench.parts() and want[1] in api_bench.parts()[want[0]]["names"] and not _aside(kept, want[1]):      # a role he put first
            part, name = want
        else:
            at = int(kept.get("at") or 0)
            at = next((n for n in range(at, at + len(todo)) if not _aside(kept, todo[n % len(todo)][1])), at)
            part, name = todo[at % len(todo)]
            _store(app).update(at=(at + 1) % len(todo))
    got = api_bench.start(app, {"body": {"part": part, "only": [name], "use": {"window": 100000, "minutes": 12 if name.startswith("conf_") else TIMED.get(part, 40), "plan": True, **more}}})
    _last["mine"] = (part, name, got["started"], time.time(), *([way] if way else []))
    _store(app).update(mine=list(_last["mine"]))
    return f"started {name}"


def _short_next(key: str) -> tuple[str, str] | None:
    """The short tests this model has not done come before the next long one: they decide which model is taken for what."""
    from core.short import bank, table
    for kind in bank.KINDS if key else ():
        left = len(table.now().left(key, kind))
        if left and _short.get((key, kind)) != left:
            _short[(key, kind)] = left
            return "short", kind
    return None


def first(app, role: str) -> None:
    """Its tests come next, with the model that is loaded. The model is never changed for it (his word 12-26: leave that off)."""
    old = _store(app).load().get("roles") or []
    _store(app).update(roles=[role, *(r for r in old if r != role)][:10])


def view(app) -> dict:
    file = Path(app.base) / "logs" / "keep_testing.md"
    rows = file.read_text(encoding="utf-8").splitlines()[3:] if file.is_file() else []
    return {"on": on(app), "why": quiet.why_not(app, _last["his"]), "mine": bool(_last["mine"]), "last": [[c.strip() for c in r.strip("|").split("|")] for r in rows[-12:]][::-1], "count": len(rows)}
