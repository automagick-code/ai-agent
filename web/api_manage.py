"""Page Models, "Model management": the table of his models with what to keep (core/model_compare.py), and Delete after his click. The race: web/api_race.py; the speed test: web/api_speed.py."""
from __future__ import annotations

from core import model_compare, model_origin, race

from . import idle_tests, model_away, model_renew, race_run


def get(app, req):
    scan = app.get_scan()["models"]
    st, star = app.server.status(), app.settings.load().get("starred", "")
    speeds, trying = race_run.speeds(app), {(race.now(app.base) or {}).get("key"), (model_renew.runner(app) or {}).get("key")}
    rows = [{"key": q["key"], "talks": idle_tests.talks(m), "sees": bool(q.get("mmproj"))} for m in scan for q in m["quants"] if q["key"] not in trying]
    more = {q["key"]: {"name": m["name"], "quant": q["quant"], "gb": q.get("size_gb") or 0, "race": model_origin.by_race(app.base, q["key"]), "star": q["key"] == star, "loaded": st.get("state") != "idle" and st.get("key") == q["key"]} for m in scan for q in m["quants"]}
    got = model_compare.table(app.base, rows, speeds, star, lambda k: race_run._label(app, k))
    order = {"go": 1, "open": 2}
    return {"rows": sorted(({**x, **more[x["key"]]} for x in got), key=lambda x: (not x["star"], order.get(x["advice"], 0), -(x["right"] or 0), x["name"]))}


def post(app, req):
    """{delete: key, dry: true} (what would go) | {delete: key}."""
    b = req["body"]
    if b.get("delete"):
        got = model_away.by_him(app, str(b["delete"]), b.get("dry") is True)
        return got if b.get("dry") is True else {**get(app, req), "gone": got}
    return get(app, req)


ROUTES = {("GET", "/api/manage"): get, ("POST", "/api/manage"): post}
