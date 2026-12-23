"""The test bench inside the app: Tools page, tab "Bench". Start / Stop / status. The runs go through the same code as a chat
(api_agent.run), one after another in a background thread; the tests, scoring and summary are in tasks/bench.py."""
from __future__ import annotations

import json
import re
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
        from web import api_modelpics
        api_modelpics.refuse_while_busy(app)
    if app.server.status().get("state") != "ready":
        raise ValueError("No model is ready. Load one first.")
    why = b.stale(LOADED)
    if why:
        raise ValueError(why)
    tests = b.pick(body.get("tests") or ["all"])
    modes = {"both": ["rails", "driver"], "rails": ["rails"], "driver": ["driver"]}.get(str(body.get("mode") or "driver"), ["driver"])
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


def _one(app, chat_id: str, message: str, minutes: float, then=()) -> tuple[str, bool]:
    """One run, in this thread, through the same code as the chat page. (its text, timed out?)
    then: the user's next messages in the SAME chat (a reply at a decision point, "save that as a recipe"...), each after the
    reply before it; the text of all replies comes back."""
    said, late, history = [], False, []
    for msg in (message, *then):
        history.append({"role": "user", "content": msg})
        text, late = _turn(app, chat_id, list(history), minutes)
        said.append(text)
        history.append({"role": "assistant", "content": text})
        if late or _state["stop"]:
            break
    return "\n\n".join(said), late


GRACE = 180                                       # seconds a run may go on after it was asked to stop


def _turn(app, chat_id: str, messages: list, minutes: float) -> tuple[str, bool]:
    from web.api import ApiError                  # web.api first: it loads api_chat and api_agent in the right order
    from web import api_agent, api_chat
    try:
        port = api_chat.ensure_proxy(app)
    except ApiError:
        port = app.server.status()["port"]
    end, text, late, asked = time.time() + minutes * 60, [], False, 0.0
    run = api_agent.run(app, port, messages, None, chat_id)
    for ev in run:
        if ev.get("type") == "content":
            text.append(ev.get("text", ""))
        if not asked and (time.time() > end or _state["stop"]):
            late, asked = time.time() > end, time.time()
            steer.add(chat_id, "stop")
        if asked and time.time() > asked + GRACE:    # 12-21 task logtimes2: "stop" is only a message; the job ran 30 min past its limit
            run.close()
            text.append(f"\n\n[bench: stopped by the app, {minutes:g} min + {GRACE // 60} min grace were up]")
            break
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
                    b.set_driver(mode == "driver")
                    b.fresh_results()                 # 12-20: results kept by earlier tests never reach this one
                    if spec.get("before"):            # a first chat that leaves a result; the scored chat is a NEW chat
                        b.reset(spec.get("before_start") or spec["start"])
                        with _lock:
                            _state.update(now=f"round {rnd}: {test} (first chat)")
                        try:
                            _one(app, str(int(time.time() * 1000)), spec["before"], minutes)
                        except Exception:
                            pass
                    b.reset(spec["start"])
                    chat_id = str(int(time.time() * 1000))
                    with _lock:
                        _state.update(now=f"round {rnd}: {test} ({mode})", chat=chat_id)
                    t0 = time.time()
                    try:
                        text, late = _one(app, chat_id, spec["message"], minutes, spec.get("then", ()))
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


def _keep_files(message: str, out) -> None:
    """Copies the folder the task names (inside the playground) to <task log>/files, without __pycache__."""
    import shutil
    from pathlib import Path
    from tasks import bench as b
    try:
        play = Path(b.PLAY).resolve()
        for hit in re.findall(r"(?:[A-Za-z]:\\|/)[^\s\"',]+", message or ""):
            folder = Path(hit.rstrip(".,:;!?)"))
            if folder.is_dir() and folder.resolve() != play and folder.resolve().is_relative_to(play):
                shutil.copytree(folder, Path(out) / "files", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
                return
    except Exception:
        pass


def _asked_files(message: str) -> dict:
    """12-21: a task whose asked file was never written counted as "all checks passed". {check name: there?} per asked file."""
    from pathlib import Path
    from core.workplan import asks
    roots = [Path(h.rstrip(".,:;!?)")) for h in re.findall(r"(?:[A-Za-z]:\\|/)[^\s\"',]+", message or "")]
    root = next((r for r in roots if r.is_dir()), None)
    return {f"wrote {name}": (root / name.replace("\\", "/")).is_file() for name in asks.files(message)} if root else {}


def start_task(app, body: dict) -> dict:
    """12-20 user: a REAL task for the model (not a scored test): one chat through the normal path, with the same per-turn
    report as the bench (thinking, calls, app notes) in logs/tasks/<time>_<name>/. body: name, message, then (more messages),
    minutes, lock (true = folders limited to the playground, as in the bench)."""
    from tasks import bench as b
    with _lock:
        if _state["running"]:
            raise ValueError("The bench is already running.")
        from web import api_modelpics
        api_modelpics.refuse_while_busy(app)
    if app.server.status().get("state") != "ready":
        raise ValueError("No model is ready. Load one first.")
    why = b.stale(LOADED)
    if why:
        raise ValueError(why)
    name = re.sub(r"[^\w-]", "_", str(body.get("name") or "task"))[:40]
    message = str(body.get("message") or "").strip()
    if not message:
        raise ValueError("A task needs a message.")
    then = [str(x) for x in body.get("then") or []]
    minutes = max(5.0, min(float(body.get("minutes") or 60), 240.0))
    out = app.base / "logs" / "tasks" / f"{time.strftime('%Y-%m-%d_%H%M')}_{name}"
    out.mkdir(parents=True, exist_ok=True)
    test = f"task_{name}"
    b.TESTS[test] = {"group": "task", "start": "", "message": message, "then": then, "checks": lambda r: _asked_files(message)}

    def run():
        locked = body.get("lock", True) is not False
        try:
            if locked:
                b.lock_in()
            if locked and body.get("review") is True:      # try the review step itself: "then": ["yes"] answers it (unlock puts the setting back)
                b._edit_settings(lambda d: d["agent"].update({"plan.review": "big"}))
            chat_id = str(int(time.time() * 1000))
            with _lock:
                _state.update(now=f"task {name}", chat=chat_id)
            t0 = time.time()
            try:
                text, late = _one(app, chat_id, message, minutes, then)
            except Exception as exc:
                text, late = f"[task: the run failed: {exc}]", False
            b.score(test, "driver", 1, chat_id, text, late, t0, out)
            (out / "answer.md").write_text(text, encoding="utf-8")
            _keep_files(message, out)                # 12-21: a bench reset wipes the playground; the task's folder is kept here
        except Exception as exc:
            with _lock:
                _state["error"] = str(exc)
        finally:
            if locked:
                b.unlock()
            b.TESTS.pop(test, None)
            with _lock:
                _state.update(running=False, now="", chat="", done=1)

    with _lock:
        _state.update(running=True, stop=False, now="starting", done=0, total=1, folder=str(out), summary="", error="")
    threading.Thread(target=run, daemon=True).start()
    return {"started": str(out)}


ROUTES = {("GET", "/api/bench"): status, ("POST", "/api/bench/start"): start, ("POST", "/api/bench/stop"): stop}
__all__ = ["ROUTES", "json"]
