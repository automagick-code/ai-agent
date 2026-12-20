"""The test bench inside the app: Tools page, tab "Bench". Start / Stop / status. The runs go through the same code as a chat
(api_agent.run), one after another in a background thread; the tests, scoring and summary are in tasks/bench.py."""
from __future__ import annotations

import json
import threading
import time

from core import steer

_state = {"running": False, "stop": False, "now": "", "done": 0, "total": 0, "folder": "", "summary": "", "error": "", "chat": ""}
_lock = threading.Lock()


LOADED = time.time()                # this module loads when the app starts: code newer than this is not running


def _bench():
    from tasks import bench
    return bench


def status(app, req):
    with _lock:
        out = dict(_state)
    b = _bench()
    out["tests"] = list(b.TESTS)
    out["groups"] = {t: spec.get("group", "") for t, spec in b.TESTS.items()}
    if not out["summary"]:
        last = sorted((app.base / "logs" / "bench").glob("*/summary.md")) if (app.base / "logs" / "bench").is_dir() else []
        if last:
            out["summary"] = last[-1].read_text(encoding="utf-8")
            out["folder"] = str(last[-1].parent)
    return out


def start(app, req):
    body = req["body"]
    b = _bench()
    with _lock:
        if _state["running"]:
            raise ValueError("The bench is already running.")
    if app.server.status().get("state") != "ready":
        raise ValueError("No model is ready. Load one first.")
    why = b.stale(LOADED)
    if why:
        raise ValueError(why)
    tests = b.pick(body.get("tests") or ["all"])
    modes = {"both": ["rails", "driver"], "rails": ["rails"], "driver": ["driver"]}.get(str(body.get("mode") or "both"), ["rails", "driver"])
    runs = max(1, min(int(body.get("runs") or 3), 50))
    minutes = max(5.0, min(float(body.get("minutes") or 40), 240.0))
    if not tests:
        raise ValueError("Pick at least one test.")
    out = app.base / "logs" / "bench" / time.strftime("%Y-%m-%d_%H%M")
    out.mkdir(parents=True, exist_ok=True)
    with _lock:
        _state.update(running=True, stop=False, now="starting", done=0, total=runs * len(tests) * len(modes), folder=str(out), summary="", error="")
    threading.Thread(target=_loop, args=(app, b, tests, modes, runs, minutes, out), daemon=True).start()
    return status(app, req)


def stop(app, req):
    with _lock:
        _state["stop"] = True
        chat = _state["chat"]
    if chat:
        steer.add(chat, "stop")
    return status(app, req)


def _one(app, chat_id: str, message: str, minutes: float) -> tuple[str, bool]:
    """One run, in this thread, through the same code as the chat page. (its text, timed out?)"""
    from web.api import ApiError                  # web.api first: it loads api_chat and api_agent in the right order
    from web import api_agent, api_chat
    try:
        port = api_chat.ensure_proxy(app)
    except ApiError:
        port = app.server.status()["port"]
    end, text, late = time.time() + minutes * 60, [], False
    for ev in api_agent.run(app, port, [{"role": "user", "content": message}], None, chat_id):
        if ev.get("type") == "content":
            text.append(ev.get("text", ""))
        if not late and (time.time() > end or _state["stop"]):
            late = time.time() > end
            steer.add(chat_id, "stop")
    return "".join(text), late


def _loop(app, b, tests, modes, runs, minutes, out):
    was, rows = b.driver_now(), []
    with _lock:
        _state["now"] = "the app's own tests on this PC (a few minutes)"
    _state["selftest"] = b.selftest(out)
    b.lock_in()
    try:
        for rnd in range(1, runs + 1):
            for test in tests:
                for mode in modes:
                    if _state["stop"]:
                        return
                    spec = b.TESTS[test]
                    b.reset(spec["start"])
                    b.set_driver(mode == "driver")
                    chat_id = str(int(time.time() * 1000))
                    with _lock:
                        _state.update(now=f"round {rnd}: {test} ({mode})", chat=chat_id)
                    t0 = time.time()
                    try:
                        text, late = _one(app, chat_id, spec["message"], minutes)
                    except Exception as exc:          # one broken run must not stop the bench
                        text, late = f"[bench: the run failed: {exc}]", False
                    rows.append(b.score(test, mode, rnd, chat_id, text, late, t0, out))
                    with _lock:
                        _state["done"] += 1
                        _state["summary"] = b.summary(rows, out)
    except Exception as exc:
        with _lock:
            _state["error"] = str(exc)
    finally:
        b.set_driver(was)
        b.unlock()
        with _lock:
            _state.update(running=False, now="", chat="")


ROUTES = {("GET", "/api/bench"): status, ("POST", "/api/bench/start"): start, ("POST", "/api/bench/stop"): stop}
__all__ = ["ROUTES", "json"]
