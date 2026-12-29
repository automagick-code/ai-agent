"""Page Models, "Model race" (web/race_run.py)."""
from __future__ import annotations

from core import race

from . import race_run


def get(app, req):
    return race_run.view(app)


def post(app, req):
    """{look: true} | {add: "maker/model"} | {go: repo, on} (try this one next) | {skip: repo} | {remove: repo} (its files too) | {stop: repo} | {forget: repo}."""
    b = req["body"]
    row = lambda k: next((r for r in race.rows(app.base) if r["repo"] == b.get(k)), None)      # noqa: E731
    if b.get("look"):
        race_run.look_soon(app)
    elif b.get("add"):
        race_run.add(app, str(b["add"]))
    elif r := row("go"):
        if not r.get("quant"):
            raise ValueError(f"It does not fit this PC: {r.get('why')}")
        race.put(app.base, r["repo"], state="found", go=b.get("on") is not False, his=True)
    elif r := row("skip"):
        race.put(app.base, r["repo"], state="skipped", go=False, no=True, why="You do not want it")
    elif r := row("stop"):
        app.downloader.cancel()
        race.put(app.base, r["repo"], state="skipped", go=False, no=True, why="Stopped by you")
    elif r := row("remove"):
        said = race_run._away(app, r)
        if said:
            raise ValueError(said)
        race.put(app.base, r["repo"], state="gone")
    elif r := row("forget"):
        race.drop(app.base, r["repo"])
    return get(app, req)


ROUTES = {("GET", "/api/race"): get, ("POST", "/api/race"): post}
