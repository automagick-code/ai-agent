"""Saved results (core/workplan/results.py): what the app kept from finished research / advise / investigate / analyze jobs.
Tools page, tab "Results": see them, delete one."""
from __future__ import annotations

from core import memo, projects
from core.workplan import results


def _all(app) -> dict:
    memo.open_db(app.base)
    names = {p["id"]: p["name"] for p in projects.listing()}
    rows = results.listing()
    for r in rows:
        r["project"] = names.get(r["project_id"], "") if r["project_id"] else ""
    return {"results": rows, "rules": f"Results without a project go after {results.LOOSE_DAYS} days nobody used them; a project's "
                                       f"results sleep after {results.ASLEEP_DAYS} days without use (then they show only inside it)."}


def results_get(app, req):
    return _all(app)


def results_delete(app, req):
    memo.open_db(app.base)
    if not results.delete(int(req["body"].get("id") or 0)):
        raise ValueError("No such result.")
    return _all(app)


ROUTES = {("GET", "/api/results"): results_get, ("POST", "/api/results/delete"): results_delete}
