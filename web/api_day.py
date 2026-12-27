"""Page Jobs, What it did (core/day.py, core/day_say.py)."""
from __future__ import annotations

import time

from core import day, day_say

_busy = {"day": "", "stop": False}


def get(app, req):
    date = str((req.get("query") or {}).get("day") or time.strftime("%Y-%m-%d"))
    return {**day.of(app.base, date), "sum": day_say.kept(app.base, date), "busy": _busy["day"], "evening": day_say.evening_view(app.base)}


def post(app, req):
    """{sum: day}, {stop: true} or {evening: {on, time}}."""
    b = req["body"]
    if b.get("stop") is True:
        _busy["stop"] = True
        return {"ok": True}
    if isinstance(b.get("evening"), dict):
        return {"evening": day_say.evening_set(app.base, b["evening"].get("on") is True, str(b["evening"].get("time") or ""))}
    date = str(b.get("sum") or "")
    day.span(date)
    st = app.server.status()
    if st.get("state") != "ready":
        raise ValueError("Load a model first.")
    if _busy["day"]:
        raise ValueError("It is being summed up already.")
    _busy.update(day=date, stop=False)
    try:
        day_say.make(app.base, st["port"], date, lambda: _busy["stop"])
    except OSError as exc:
        raise ValueError(f"The model did not answer: {exc}") from exc
    finally:
        _busy["day"] = ""
    return get(app, {"query": {"day": date}})


ROUTES = {("GET", "/api/day"): get, ("POST", "/api/day"): post}
