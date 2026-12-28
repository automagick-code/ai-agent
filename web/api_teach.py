"""Teach a job (core/teach.py): the red sign while it runs, then the list of what was seen, the questions, and the job flow. Page Jobs, Job flows (static/js/teach.js)."""
from __future__ import annotations

from core import appdb, ask_model, flows, teach, teach_flow


def _ask(app):
    """The loaded model on this PC, None = none is loaded."""
    state = app.server.status()
    return ask_model.asker(state["port"]) if state.get("state") == "ready" else None


def view(app, req):
    draft = teach.get(app.base)
    if draft and draft["state"] == "busy" and not teach_flow.busy():      # the app was closed meanwhile
        draft["state"] = "questions" if draft.get("questions") else "lines"
        teach.put(app.base, draft)
    return {**teach.last(), "draft": draft}


def post(app, req):
    """One of: {start: name}, {pause: bool}, {say: text}, {stop: true}, {drop: true}; then with the notes {lines, name} -> questions, {answers: [text]} -> the flow, {keep: text, name}."""
    b = req["body"]
    if "start" in b:
        if teach.get(app.base):
            raise ValueError("The last lesson is not finished. Keep it or throw it away first (page Jobs, Job flows).")
        teach.start(str(b["start"] or ""))
    elif "pause" in b:
        teach.pause(b["pause"] is True)
    elif "say" in b:
        teach.say(str(b["say"]))
    elif b.get("stop") is True:
        teach.stop(app.base)
    elif b.get("drop") is True:
        teach.stop(app.base, False)
        teach.drop(app.base)
    else:
        return notes(app, req)
    return view(app, req)


def notes(app, req):
    b, draft = req["body"], teach.get(app.base)
    if not draft or draft["state"] == "busy":
        raise ValueError("The model is still writing." if draft else "There are no notes of a lesson.")
    if "name" in b:
        draft["name"] = " ".join(str(b["name"] or "").split())[:60]
        if not draft["name"]:
            raise ValueError("Give it a name.")
    if "lines" in b:
        draft.update(lines=teach_flow.clean(b["lines"]), said="")
        teach_flow.later(app.base, draft, teach_flow.ask_first, _ask(app))
    elif "answers" in b:
        for q, a in zip(draft["questions"], b["answers"] or []):
            q["a"] = " ".join(str(a or "").split())[:1000]
        teach_flow.later(app.base, draft, teach_flow.write, _ask(app))
    elif "keep" in b:
        appdb.open_db(app.base)
        flows.save(app.base, draft["name"], str(b["keep"]))
        teach.drop(app.base)
    elif b.get("back") is True:
        draft.update(state="lines", said="")
        teach.put(app.base, draft)
    return view(app, req)


ROUTES = {("GET", "/api/teach"): view, ("POST", "/api/teach"): post}
