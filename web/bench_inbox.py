"""Bench inbox: lets Claude (or anyone with access to the app's folder) run the tests with the real model, or a restart, without the window.
Requests are files in config/bench_inbox/*.json, taken in name order, one at a time:
    {"do": "restart"}                                 restarts the app (same model comes back); waits until nothing runs
    {"do": "memory", "minutes": 180}   (minutes: a line each minute in logs/memory.jsonl)
    {"do": "memory"}                                  what fills the main memory, only looked at: logs/memory.json
    {"do": "race"}                                    looks for new models that fit this PC (nothing is fetched); the list: logs/race.json
    {"do": "stop"}                                    stops the test or the speed test that runs now (works while busy)
    {"do": "compose", "set": "lang", "part": "stack", "only": ["twelve"], "use": {"window": 100000, "minutes": 25}, "times": 1}
                                                      a test with the real model: part "stack" = tasks/stack_try.py, part "chat" = tasks/chat_try.py, part "guard" = tasks/guard_try.py; result in logs/compose/<time>/
    {"do": "short", "kinds": ["trouble", "plan"], "seeds": 5, "again": 1, "now": false}
                                                      the short tests (core/short) with the loaded model; no kinds = all, single cases such as "plan.van" too; no seeds = as many as are needed; again 2 = each question twice (does it answer the same?);
                                                      it waits while he uses the PC ("now": true = only while he uses the model); result: logs/short_tests.md with every wrong answer. {"do": "short", "judge": true}: only judges the kept answers anew, after a checker was mended
    {"do": "speed", "quant": "", "ctx": "", "kv": "", "full": false} the speed test, quick or full; result in logs/speed/
A taken request moves to config/bench_inbox/done/ with its outcome added. Every 20 s the app writes config/bench_inbox/status.json:
when it started, the model's state, what runs now, the newest result folder. The model's own tools cannot write in config/,
so the model cannot start a test itself."""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

from core import shared_model

from . import keep_testing

log = logging.getLogger(__name__)
EVERY = 20


def folder(app) -> Path:
    return Path(app.base) / "config" / "bench_inbox"


def status(app) -> dict:
    from web import api_bench
    server = app.server.status()
    return {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "app_started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(api_bench.LOADED)),
            "code_newer_than_app": api_bench.code_is_newer(), "model": server.get("state"), "model_key": server.get("key", ""),
            "bench": {k: api_bench._state.get(k) for k in ("running", "now", "done", "total", "folder", "error")},
            "last_bench": str(next(iter(api_bench.results(app)[-1:]), "")),
            "keep_testing": keep_testing.on(app), "waiting": sorted(p.name for p in folder(app).glob("*.json") if p.name != "status.json")}


def _finish(path: Path, req: dict, outcome: str) -> None:
    done = path.parent / "done"
    done.mkdir(exist_ok=True)
    (done / path.name).write_text(json.dumps(dict(req, outcome=outcome, at=time.strftime("%Y-%m-%d %H:%M:%S")), indent=1), encoding="utf-8")
    path.unlink()


def busy(app) -> bool:
    """A test runs, or requests wait in the inbox: the app must not quit for a missing window."""
    from web import api_bench, api_speed
    if api_bench._state.get("running") or api_speed.busy(app) or keep_testing.on(app):
        return True
    try:
        return any(p.suffix == ".json" and p.name != "status.json" for p in folder(app).iterdir())
    except OSError:
        return False


def step(app) -> str:
    """One look at the inbox: takes the first request if it can run now. Returns what happened (for tests and the log)."""
    from web import api_bench, api_control, api_speed
    box = folder(app)
    box.mkdir(parents=True, exist_ok=True)
    try:
        (box / "status.json").write_text(json.dumps(status(app), indent=1), encoding="utf-8")
    except Exception:
        log.exception("bench inbox: could not write the status")
    waiting = sorted(p for p in box.glob("*.json") if p.name != "status.json")
    if not waiting:
        did = keep_testing.step(app)
        return "empty" if did == "rests" else did
    for path in waiting:                              # 12-21: a stop request works while something runs (logtimes2 ran 4 h)
        try:
            req = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if str(req.get("do") or "") == "keep" and req.get("on") is not True:
            keep_testing.switch(app, False)
            _finish(path, req, "keep testing: off")
            return "keep"
        if str(req.get("do") or "") == "selfcheck":
            from . import api_check
            api_check.begin(app)
            _finish(path, req, "looking: logs/selfcheck.json")
            return "selfcheck"
        if str(req.get("do") or "") == "memory":      # only looks: what fills the main memory
            from core import ram_use
            (Path(app.base) / "logs" / "memory.json").write_text(json.dumps(ram_use.look()), encoding="utf-8")
            if req.get("minutes"):
                threading.Thread(target=ram_use.record, args=(Path(app.base) / "logs" / "memory.jsonl", int(req["minutes"])), daemon=True).start()
            _finish(path, req, "looked: logs/memory.json")
            return "memory"
        if str(req.get("do") or "") == "race":        # only looks for new models and writes the list down; nothing is fetched
            _finish(path, req, "looking: logs/race.json")
            threading.Thread(target=_race, args=(app,), daemon=True).start()
            return "race"
        if str(req.get("do") or "") == "voice":       # works while a test runs: that is what is measured
            from . import voice_measure
            voice_measure.run(app, req)
            _finish(path, req, "measuring: logs/voice_speed.json")
            return "voice"
        if str(req.get("do") or "") == "stop":
            busy = bool(api_bench._state.get("running"))
            api_bench._state["stop"] = True
            if api_speed.busy(app):
                busy = True
                api_speed.tuner(app).cancel()
            _finish(path, req, "stopping the run (it ends within a minute)" if busy else "nothing was running")
            return "stop"
    if api_bench._state.get("running") or api_speed.busy(app):
        app.testing = True
        if shared_model.his_tests(app):               # a test of "keep testing" is parked for the tests of his copy, a wanted one is ended first
            keep_testing.step(app)
        return "busy"
    if shared_model.his_tests(app):
        return keep_testing.step(app)
    app.testing = True                                # said before it begins: his copy looks at it (web/idle_tests.py)
    path = waiting[0]
    try:
        req = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        _finish(path, {}, f"not read: {exc}")
        return "bad"
    what = str(req.get("do") or "")
    if what == "keep":                                # {"do": "keep", "on": true}: one test after the other until it is switched off (web/keep_testing.py)
        keep_testing.switch(app, req.get("on") is True)
        _finish(path, req, "keep testing: " + ("on" if req.get("on") is True else "off"))
        return "keep"
    if what == "compare":                             # {"do": "compare", "only": ["twelve"], "ways": ["planner", "steps", "alone"], "times": 3}: goes along with keep testing (web/keep_testing.py)
        try:
            _finish(path, req, f"in the line: {keep_testing.compare(app, [str(x) for x in req.get('only') or []], [str(x) for x in req.get('ways') or keep_testing.WAYS], int(req.get('times') or 1), req.get('first') is True)} tests")
        except (ValueError, TypeError) as exc:
            _finish(path, req, f"refused: {exc}")
        return "compare"
    if what == "restart":
        _finish(path, req, "restarting")
        api_control.restart(app, {"body": {}})
        return "restart"
    if what == "symphony":                            # once: tools/make_symphony.py
        import subprocess
        import sys
        _finish(path, req, "making Symphony")
        subprocess.Popen([sys.executable, str(Path(app.base) / "tools" / "make_symphony.py")], cwd=app.base)
        app.shutdown()
        return "symphony"
    if what == "speed":                               # 12-21: the quick speed test (logs/speed/speed_<n>.md)
        try:
            sid = api_speed.start_quick(app, str(req.get("quant") or ""), req.get("ctx") or "", str(req.get("kv") or ""), req.get("full") is not True)
            _finish(path, req, f"started: speed test {sid}")
            return "speed"
        except ValueError as exc:
            _finish(path, req, f"refused: {exc}")
            return "refused"
    if what == "short":
        return _short(app, path, req)
    if what == "compose":                             # the name is from its first use; "set" is always "lang"
        if app.server.status().get("state") != "ready":
            return "waiting for the model"
        try:
            _finish(path, req, f"started: {api_bench.start(app, {'body': req})['started']}")
            return "compose"
        except (ValueError, TypeError) as exc:
            _finish(path, req, f"refused: {exc}")
            return "refused"
    _finish(path, req, f"unknown request: {what!r}")
    return "unknown"


def _short(app, path: Path, req: dict) -> str:
    from core.short import store
    from web import api_bench
    if req.get("judge") is True:
        _finish(path, req, f"judged anew: {store.judge_again()} verdicts changed")
        return "short"
    if app.server.status().get("state") != "ready":
        return "waiting for the model"
    try:
        kinds = [str(x) for x in req.get("kinds") or []]
        use = {"seeds": max(0, min(int(req.get("seeds") or 0), 8)), "again": max(1, min(int(req.get("again") or 1), 5)), "by_hand": req.get("now") is True, "waits": True}
        _finish(path, req, f"started: {api_bench.start(app, {'body': {'part': 'short', 'only': kinds, 'use': use}})['started']}")
        return "short"
    except (ValueError, TypeError) as exc:
        _finish(path, req, f"refused: {exc}")
        return "refused"


def loop(app) -> None:
    while True:
        try:
            step(app)
        except Exception:
            log.exception("bench inbox")
        for _ in range(EVERY // 2):                   # he is back: that can not wait for the next look
            time.sleep(2)
            try:
                if keep_testing.give_way(app):
                    break
            except Exception:
                log.exception("giving way")


def _race(app) -> None:
    """What would the model race take on this PC? For Claude, who shows him the list."""
    from core import race

    from . import race_run
    try:
        race_run.look(app)
        out = {"said": race.store(app.base).load()["said"], "room": race_run.room(), "rows": race.rows(app.base)}
    except (ValueError, OSError, KeyError) as exc:
        out = {"said": f"It could not look: {type(exc).__name__}: {exc}"}
    (app.base / "logs" / "race.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
