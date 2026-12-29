"""Page Models, Model management: newer files of his models (core/model_news.py, web/model_watch.py, web/model_renew.py). A newer version of a family stands in the list of the race."""
from __future__ import annotations

from pathlib import Path

from core import model_news

from . import idle_tests, model_renew, model_watch

ORDER = {"getting": 0, "testing": 0, "found": 1, "in": 2, "worse": 3}


def get(app, req):
    d, st = model_news.store(app.base).load(), app.downloader.status
    rows = []
    for key, r in d["rows"].items():
        if r.get("state") not in ("getting", "testing") and not any(q["key"] == key for m in app.get_scan()["models"] for q in m["quants"]):
            model_news.drop(app.base, key)            # he deleted that model
            continue
        rows.append({**{k: r.get(k) for k in ("state", "label", "repo", "gb", "date", "title", "said", "text", "go", "old_gb", "ended", "back", "more")}, "key": key, "old": any(Path(p).is_file() for p in r.get("old") or [])})
    go = model_renew.runner(app)
    return {"rows": sorted(rows, key=lambda r: (ORDER.get(r["state"], 9), r["label"] or "")), "looked": d["looked"], "said": d["said"], "looking": model_watch._busy["looking"],
            "left": len(idle_tests.missing(app)) if go else 0, "done": st.get("done", 0), "total": st.get("total", 0)}


def post(app, req):
    """{look: true} | {get: key, on} (fetch and test it) | {no: key} | {stop: key} | {back: key} | {delete_old: key}: his clicks."""
    b, rows = req["body"], model_news.store(app.base).load()["rows"]
    key = next((b[k] for k in ("get", "no", "stop", "back", "delete_old") if b.get(k)), "")
    if key and key not in rows:
        raise ValueError("That is not in the list any more.")
    if b.get("look"):
        model_watch.look_soon(app)
    elif b.get("get"):
        model_news.put(app.base, key, state="found", go=b.get("on") is not False, later=0, again=0, text="")
    elif b.get("no"):
        model_news.drop(app.base, key, no=True)
    elif b.get("stop"):
        model_renew.stop(app, key)
    elif b.get("back"):
        model_renew.back(app, key)
    elif b.get("delete_old"):
        model_renew.delete_old(app, key)
    return get(app, req)


ROUTES = {("GET", "/api/models/news"): get, ("POST", "/api/models/news"): post}
