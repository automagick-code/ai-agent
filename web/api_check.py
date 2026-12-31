"""The button "Check Symphony" on the page General (core/selfcheck.py), and the same for the bench inbox: {"do": "selfcheck"} -> logs/selfcheck.json."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from core import report_problem, selfcheck


def begin(app) -> None:
    from . import api
    if selfcheck._now["running"]:
        return
    selfcheck._now.update(running=True, rows=[])

    def work() -> None:
        got = selfcheck.run(app, api.ROUTES)
        file = Path(app.base) / "logs" / "selfcheck.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(got, indent=1), encoding="utf-8")
    threading.Thread(target=work, daemon=True).start()


def get(app, req):
    return selfcheck.view()


def post(app, req):
    begin(app)
    return selfcheck.view()


def problem(app, req):
    return {"text": report_problem.text(app.base), "url": report_problem.NEW}


ROUTES = {("GET", "/api/problem"): problem, ("GET", "/api/selfcheck"): get, ("POST", "/api/selfcheck"): post}
