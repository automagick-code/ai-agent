"""The tests with the real model: the long jobs (tasks/stack_try.py) and the real chat (tasks/chat_try.py). Started from the Tools page (tab Bench) or through the inbox (web/bench_inbox.py), one at a time, in a thread of their own.
Results: logs/compose/<time>/summary.md and what was said word for word beside it."""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from core import asker

LOADED = time.time()                                  # this module loads when the app starts: code newer than this is not running
_state = {"running": False, "stop": False, "part": "", "now": "", "done": 0, "total": 0, "folder": "", "error": ""}
_lock = threading.Lock()


def parts() -> dict:
    from tasks import chat_try, fake_pc, leave_try, lesson_try, spoken_try, guard_cases, guard_try, input_try, long_jobs, plan_cases, plan_story, plan_try, plan_ways, stack_try, step_cases
    from . import short_run
    return {"short": {"run": short_run.run, "names": short_run.names(), "usual": list(short_run.bank.KINDS)}, "stack": {"run": stack_try.run, "names": [*stack_try.REAL, *stack_try.FAKE, *sorted(stack_try.DRY)], "usual": ["twelve"]}, "chat": {"run": chat_try.run, "names": [*chat_try.TALKS, "own"], "usual": [x for x in chat_try.TALKS if x != "input" and not x.startswith("ev_")]},
            "plan": {"run": plan_try.run, "names": [*plan_try.ASKS, "cases", *plan_cases.CASES, "poor", "ways", "hard", *[f"way_{n}" for n in plan_ways.TESTS], "moves", *step_cases.CASES, *plan_story.STORIES], "usual": list(plan_try.ASKS)}, "input": {"run": input_try.run, "names": [], "usual": []},
            "spoken": {"run": spoken_try.run, "names": ["all"], "usual": ["all"]},
            "learning": {"run": lesson_try.run, "names": ["all"], "usual": ["all"]},
            "leaves": {"run": leave_try.run, "names": ["all"], "usual": ["all"]},
            "guard": {"run": guard_try.run, "names": ["all", *[c[0] for c in guard_cases.CASES]], "usual": ["all"]}}


def code_is_newer() -> bool:
    """The code was changed after the app was started: a test would run the old one."""
    base = Path(__file__).resolve().parents[1]
    return any(p.stat().st_mtime > LOADED + 2 for folder in ("core", "web", "tasks") for p in (base / folder).rglob("*.py"))


def results(app) -> list[Path]:
    """The folders of the tests, the newest last."""
    return sorted(p for p in (Path(app.base) / "logs" / "compose").glob("*") if p.is_dir())


def status(app, req):
    with _lock:
        out = dict(_state)
    out["tests"] = {name: part["names"] for name, part in parts().items()}
    from . import keep_testing
    out["keep"] = keep_testing.view(app)
    last = Path(out["folder"]) if out["folder"] else next(iter(results(app)[-1:]), None)
    out["folder"], out["summary"] = str(last or ""), ""
    if last and (last / "summary.md").is_file():
        out["summary"] = (last / "summary.md").read_text(encoding="utf-8", errors="replace")
    return out


def start(app, req):
    """body: part (stack | chat), only (names, none = the usual ones), times, use ({"window", "minutes", "calls", "from"}). ValueError says why not."""
    from web import api_modelpics, api_speed
    body = req["body"]
    part = parts().get(str(body.get("part") or ""))
    if not part:
        raise ValueError(f"There is no test part {body.get('part')!r}. There are: {', '.join(parts())}.")
    only, use = [str(x) for x in body.get("only") or part["usual"]], dict(body.get("use") or {})
    wrong = [x for x in only if x not in part["names"]]
    if wrong:
        raise ValueError(f"There is no test {', '.join(wrong)}. There are: {', '.join(part['names'])}.")
    times = max(1, min(int(body.get("times") or 1), 20))
    if app.server.status().get("state") != "ready":
        raise ValueError("No model is ready. Load one first.")
    api_modelpics.refuse_while_busy(app)
    api_speed.refuse_while_busy(app)
    out = Path(app.base) / "logs" / "compose" / time.strftime("%Y-%m-%d_%H%M%S")
    with _lock:
        if _state["running"]:
            raise ValueError("A test is running already.")
        out.mkdir(parents=True, exist_ok=True)
        _state.update(running=True, stop=False, part=str(body["part"]), now=", ".join(only) + (f", {times} times" if times > 1 else ""), done=0, total=1, folder=str(out), error="")

    def work():
        asker.testing()
        try:
            part["run"](app, out, tuple(only), lambda: _state["stop"], use, times)
        except Exception as exc:
            logging.getLogger(__name__).exception("test")
            _state["error"] = f"{type(exc).__name__}: {exc}"
        try:
            if _state["part"] == "short":
                return                                # no long thoughts there to read
            from tasks import confusion
            confusion.write(out)                      # what it thought is worth more than how much was right (his word, 12-27)
        except Exception:
            logging.getLogger(__name__).exception("confusion.md")
        finally:
            with _lock:
                _state.update(running=False, now="", done=1)
    threading.Thread(target=work, daemon=True).start()
    return {"started": str(out)}


def stop(app, req):
    with _lock:
        _state["stop"] = True
    return status(app, req)


def keep(app, req):
    """{on: true | false}: one test after the other until he switches it off."""
    from . import keep_testing
    keep_testing.switch(app, req["body"].get("on") is True)
    return status(app, req)


ROUTES = {("POST", "/api/bench/keep"): keep, ("GET", "/api/bench"): status, ("POST", "/api/bench/start"): start, ("POST", "/api/bench/stop"): stop}
