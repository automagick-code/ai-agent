"""The diary (core/diary.py): the page Activity, the box beside the chat, and the visits on the page Computer use, Browser."""
from __future__ import annotations

from core import activity_view, appdb, diary, diary_model, diary_sites, keep_way, options

from .api_activity import _n


def _say(app) -> str:
    return options.Options(app.settings.load())("activity.say")


def get(app, req):
    q = req["query"]
    if q.get("sites"):
        return diary_sites.overview(app.base)
    if q.get("site"):
        return diary_sites.visits(app.base, str(q["site"]))
    if q.get("steps"):
        return {"rows": diary.steps(app.base, str(q["steps"]))}
    if q.get("key"):
        s = diary.one(app.base, str(q["key"]))
        return {"session": {k: v for k, v in s.items() if k != "rows"}}
    return {**diary.view(app.base, q.get("day", ""), _n(q.get("days"), 1), q.get("find", ""), q.get("kind", ""), q.get("chat", ""), _n(q.get("most"), 150), _say(app) != "off"), "say": _say(app), "busy": diary_model.busy["key"], "fresh": activity_view.fresh(app.base)}


def post(app, req):
    """{seen: [replies], last: the last step he saw}, {sum: session} = the model sums it up, {stop: true} = not after all."""
    b = req["body"]
    if b.get("stop") is True:
        diary_model.busy["stop"] = True
        return {"said": ""}
    if b.get("no_way"):                               # the line under an answer: not for this website
        keep_way.no(app.base, str(b["no_way"])[:200])
        return {"said": "All right. It is not asked again for this website."}
    if b.get("keep"):                                 # {keep: session, name, site}: what worked becomes a job flow (core/keep_way.py)
        appdb.open_db(app.base)
        name = keep_way.keep(app.base, str(b["keep"]), str(b.get("name") or ""), str(b.get("site") or ""))
        return {"said": f"Kept as the job flow \"{name}\". Read and change it under Jobs, Job flows."}
    if b.get("sum"):
        if _say(app) == "off":
            raise ValueError("Switch it on first: Activity, \"The model sums it up too\".")
        st = app.server.status()
        if st.get("state") != "ready":
            raise ValueError("Load a model first.")
        if diary_model.busy["key"]:
            raise ValueError("It is summing up another one. Try again in a moment.")
        try:
            diary_model.make(app.base, st["port"], str(b["sum"]))
        except OSError as exc:
            raise ValueError(f"The model did not answer: {exc}") from exc
        return {"said": ""}
    if not isinstance(b.get("seen"), list):
        raise ValueError("That is not something the diary can do.")
    diary.seen(app.base, b["seen"], _n(b.get("last"), 0))
    return {"said": ""}


ROUTES = {("GET", "/api/diary"): get, ("POST", "/api/diary"): post}
