"""TESTS WHILE HE IS AWAY (his word 12-27 08:41): a new model, and one with tests missing, gets its quick speed test and the tests of the kinds of work by itself. Switch: models.idle, off as it comes. Only in his own copy. They take turns with the tests of the workshop (web/keep_testing.py): those are parked for them and go on afterwards.
Away = nobody touched mouse or keyboard and nobody used the model for a quarter of an hour, and no other program keeps the PC busy (core/quiet.py, all of it can be set), nothing is downloading, no test of his own runs. A timed job that lies in the future does not count; one that is due does.
Comes he back, or is a timed job due: the test is broken off and the model that was loaded before is loaded again. A speed test goes on later where it stood; another test begins anew.
Results go where the workshop's go: the table of the speed test, and core/model_roles.py. Nothing of it lands in his chats. The settings of a model are never changed by it."""
from __future__ import annotations

import logging
import re
import time
from pathlib import Path

from core import model_roles, other_backend, quiet, race, shared_model, timers, turns, which_copy
from core.options import Options
from core.short import bank, table as short_table
from core.short.bank import KINDS as SHORT
from core.store import JsonStore
from core.quiet import untouched
from core.video import jobs as video_jobs

EVERY, TRIES = 4, 2                                   # seconds between two looks; so often one test is tried with one model
MINUTES = {"stack": 40, "chat": 20}
log = logging.getLogger("web")
_now = {"doing": None, "home": None, "used": 0.0, "text": "", "loading": "", "asked": False}      # home: the model he had loaded ("" = none), None = nothing was changed yet


def _store(app) -> JsonStore:
    return JsonStore(Path(app.base) / "config" / "idle_tests.json", {"tried": {}, "bad": {}})


def on(app) -> bool:
    from . import race_run
    return Options(app.settings.load())("models.idle") is True or race_run.on(app)


def _due(app) -> bool:
    return any(r.get("on", True) and r["next"] <= time.time() + 60 for r in timers.rows(app.base))


def busy(app) -> str:
    """Why not now, in words. "" = nobody needs the model."""
    from . import api_bench, api_speed
    if any(not str(c).startswith("try") for c in turns.line()):
        _now["used"] = time.time()
        return "a chat is working"
    if getattr(app, "ringing", False) or _due(app):
        return "a timed job is due"
    quiet.look(app, bool(_now["doing"]) or _now["home"] is not None or api_bench._state.get("running") or api_speed.busy(app) or shared_model.other(app).get("testing") is True)
    if why := quiet.why_not(app, max(_now["used"], shared_model._last["his"]), untouched()):
        return why
    if getattr(app, "resting", False):
        return "the window is closed"
    if getattr(app, "downloader", None) and app.downloader.status.get("state") == "running":
        return "a download is running"
    if video_jobs.busy():
        return "videos are being looked at"
    if not _now["doing"] and (api_bench._state.get("running") or api_speed.busy(app)):
        return "another test is running"
    return ""


NO_TALK = re.compile(r"(?:^|[-_/ ])(?:bge|e5|gte|embed\w*|nomic-embed\w*|rerank\w*|minilm)(?:[-_ .]|$)", re.I)


def talks(m: dict) -> bool:
    """A model that only compares meanings (bge-small) can not do a job: ten minutes of the night of 12-28 went into one."""
    arch = str((m.get("info") or {}).get("architecture") or "").lower()
    return "bert" not in arch and "embedding" not in arch and arch != "clip" and not NO_TALK.search(m["name"])


def missing(app) -> list[tuple[str, str, str]]:
    """(model, kind, name) of what is not done yet: the starred model first; for each the speed test, then the tests of the kinds of work, each test once."""
    from . import api_bench, api_speed
    star, kept, parts = app.settings.load().get("starred", ""), _store(app).load(), api_bench.parts()
    keys = [q["key"] for m in app.get_scan()["models"] if talks(m) for q in m["quants"]]
    done = {(r["model"], r["test"]) for r in model_roles.results() if not r["test"].startswith("short ")}
    over = lambda key, t: not short_table.now().left(key, t.split()[1]) if t.startswith("short ") else (key, t) in done      # noqa: E731  short ones: is any question left? When it is close, some come again
    tests = list(dict.fromkeys(" ".join(t) for r in model_roles.roles(app.base) for t in r["tests"] if t[0] in parts and t[1] in parts[t[0]]["names"]))
    tests += [f"short {k}" for k in SHORT if k.startswith("own_")]      # his own kinds of work belong to no role
    blind = {q["key"] for m in app.get_scan()["models"] for q in m["quants"] if not q.get("mmproj")}      # no eyes: the questions with pictures are not for it
    eyes = {f"short {k}" for k in bank.EYES}
    speed = {s["quant"] for s in api_speed.tuner(app).table.sessions() if s["state"] == "done"}
    from . import model_renew
    renew = model_renew.runner(app) or {}
    out, runner = [], race.now(app.base) or renew     # the one in the model race goes first; it alone when the switch for all others is off
    mine = runner.get("key") if runner else None
    if mine:
        from . import race_run
        quick, full = race_run.tests(app, tests), tests
    if Options(app.settings.load())("models.idle") is not True:
        keys = [k for k in keys if mine and k in (mine, renew.get("old") or star)]
    for key in sorted(keys, key=lambda k: (k != mine, k != star)):
        if key in kept["bad"]:
            continue
        if mine:
            tests = quick if key == mine else full
        out += [(key, "speed", "")] if key not in speed and not renew else []
        out += [(key, *t.split(" ", 1)) for t in tests if not over(key, t) and not (t in eyes and key in blind)]
    return [x for x in out if kept["tried"].get("|".join(x), 0) < TRIES]


def _stop(app) -> None:
    from . import api_bench, api_speed
    if _now["doing"]["kind"] == "speed":
        api_speed.tuner(app).cancel()
    else:
        api_bench._state["stop"] = True


def _runs(app) -> bool:
    from . import api_bench, api_speed
    return api_speed.busy(app) if _now["doing"]["kind"] == "speed" else bool(api_bench._state.get("running"))


def _end(app) -> None:
    """A test has ended: what it found is kept."""
    d, _now["doing"] = _now["doing"], None
    if d["kind"] == "short":                          # its answers are kept already; it may come again as long as each time brings some
        if len(short_table.now().tries.get(d["key"], ())) > d["answers"]:
            _store(app).change(lambda x: {"tried": {k: v for k, v in x["tried"].items() if k != "|".join((d["key"], "short", d["name"]))}})
        return
    if d.get("stopped"):
        return
    if d["kind"] == "speed":
        from . import race_run
        return race_run.settle(app, d["key"])
    try:
        text = (Path(d["folder"]) / "summary.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    model_roles.keep({"key": d["key"], "label": d["label"]}, d["kind"], d["name"], text, (time.time() - d["began"]) / 60)


def _load(app, key: str) -> bool:
    from . import api
    try:
        api.load(app, {"body": {"quant": key}})
        return True
    except Exception as exc:
        log.info("tests while away: %s is not loaded: %s", key, exc)
        return False


def _go_home(app) -> None:
    """The model he had is loaded again."""
    home, _now["home"], _now["loading"] = _now["home"], None, ""
    st = app.server.status()
    if home is None or st.get("key", "") == home and st["state"] in ("ready", "starting"):
        return
    if home:
        _load(app, home)
    elif st["state"] != "idle":
        app.server.stop()


def _begin(app, key: str, kind: str, name: str) -> str:
    from . import api_bench, api_speed
    st, box = app.server.status(), _store(app)
    if _now["home"] is None:
        _now["home"] = st.get("key", "") if st["state"] in ("ready", "starting") else ""
    if kind != "speed" and (st["state"] != "ready" or st.get("key") != key):
        if st["state"] == "starting":
            return "a model is loading"
        if _now["loading"] == key:                    # it was asked for, and it is not there: this PC can not run it
            box.change(lambda d: {"bad": {**d["bad"], key: str(st.get("message") or "it did not load")[:200]}})
            _now["loading"] = ""
            return "it did not load"
        _now["loading"] = key
        return "loads the model" if _load(app, key) else "it did not load"
    _now["loading"] = ""
    box.change(lambda d: {"tried": {**d["tried"], "|".join((key, kind, name)): d["tried"].get("|".join((key, kind, name)), 0) + 1}})
    folder = ""
    if kind == "speed":
        old = next((s for s in api_speed.tuner(app).table.sessions(key) if s["state"] == "paused"), None)
        if old:
            api_speed.tuner(app).resume(old["id"])
        else:
            api_speed.start(app, {"body": {"quant": key, "quick": True}})
    else:
        folder = api_bench.start(app, {"body": {"part": kind, "only": [name], "use": {"window": 100000, "minutes": MINUTES.get(kind, 40), "plan": True}}})["started"]
    _now["doing"] = {"kind": kind, "name": name, "key": key, "label": st.get("label") or key, "folder": folder, "began": time.time(), "answers": len(short_table.now().tries.get(key, ())) if kind == "short" else 0}
    return "started"


def step(app) -> str:
    """One look. Meanwhile the workshop is told whether the model is wanted here (core/shared_model.py): it parks its own test, and only when it says so this one begins."""
    from . import api_bench, api_speed
    if which_copy.workshop(app.base):
        return ""
    said, want = "", True
    try:
        said = _step(app)
        want = said in ("asks the workshop", "waits for the workshop")
        return said
    finally:                                          # until his own model is back; a test he started by hand needs the model just as much
        app.idle_tests = bool(want or _now["doing"] or _now["home"] is not None or api_speed.busy(app) or api_bench._state.get("running"))


def _step(app) -> str:
    why = ("it is switched off" if not on(app) else "the model of another program is used" if other_backend.on(app.base) else busy(app))
    shop = {} if why else shared_model.other(app)
    theirs = bool(shop.get("testing"))
    if _now["doing"]:
        why = why or ("the workshop is testing" if theirs else "")
        if _runs(app):
            if why and not _now["doing"].get("stopped"):
                _now["doing"]["stopped"] = True
                box, d = _store(app), _now["doing"]   # broken off for him is no failed try
                box.change(lambda x: {"tried": {**x["tried"], "|".join((d["key"], d["kind"], d["name"])): max(0, x["tried"].get("|".join((d["key"], d["kind"], d["name"])), 1) - 1)}})
                _stop(app)
            return why or "busy"
        _end(app)
    if why:
        _now["asked"] = False
        if _now["home"] is not None:
            _go_home(app)
        return why
    from . import model_renew, race_run
    if _now["home"] is None and (race.now(app.base) or model_renew.trial(app)) and not theirs:
        _now["home"] = (lambda st: st.get("key", "") if st["state"] in ("ready", "starting") else "")(app.server.status())
    if said := race_run.step(app, missing):
        return said
    todo = missing(app)
    if not todo:
        if _now["home"] is not None:
            _go_home(app)
        return "nothing is missing"
    if theirs or shop and _now["home"] is None and not _now.get("asked"):      # asked first, begun at a later look: the workshop has parked its test by then
        _now["asked"] = True
        return "waits for the workshop" if theirs else "asks the workshop"
    _now["asked"] = False
    return _begin(app, *todo[0])


def view(app) -> dict:
    """For the page: how much is missing, and what it does now."""
    if which_copy.workshop(app.base):
        return {"text": ""}
    d, bad = _now["doing"], _store(app).load()["bad"]
    label = {q["key"]: f"{m['name']} \u00b7 {q['quant']}" for m in app.get_scan()["models"] for q in m["quants"]}
    left = len(missing(app))
    said = f"Now: {'speed test' if d['kind'] == 'speed' else 'short tests, ' + SHORT.get(d['name'], ('one of your own',))[0] if d['kind'] == 'short' else d['name']} with {label.get(d['key'], d['key'])}. " if d else ""
    return {"text": said + (f"{left} test{'s' if left != 1 else ''} missing." if left else "No test is missing.") + (f" Did not load: {', '.join(label.get(k, k) for k in bad)}." if bad else "")}


def loop(app) -> None:
    while True:
        time.sleep(EVERY)
        try:
            _now["text"] = step(app)
        except Exception:
            log.exception("tests while away")
