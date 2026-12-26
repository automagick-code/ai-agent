"""The Plan panel beside the chat: shows how the job stands, takes his clicks."""
from __future__ import annotations

from core import plan_view, turns, waits


def plan_get(app, req):
    chat = str(req["query"].get("chat", ""))
    plan = plan_view.shown(app.base, chat)
    if plan:
        until = waits.of_chat(app.base, chat)
        for i in plan["items"]:
            if i["id"] in until and i["hold"]:
                i["until"] = until[i["id"]]
                if plan.get("held") and i["path"]:
                    plan["where"] = f"It waits until {until[i['id']]['says']}. Then it goes on by itself."
        line = turns.line()
        if chat in line[1:]:
            plan["where"] = f"Waiting for its turn: the model works in another chat ({line.index(chat)} before it)."
    return {"plan": plan}


def plan_post(app, req):
    b = req["body"]
    chat, do = str(b.get("chat", "")), str(b.get("do", ""))
    plan_view.send_fix(app.base, chat, do, b.get("item"), b.get("what", ""), b.get("to"), str(b.get("where", "")), b)
    if do in ("free", "hold", "drop"):                # a plain red one waits for him only
        waits.drop(app.base, chat, b.get("item"))
    return plan_get(app, {"query": {"chat": chat}})


ROUTES = {("GET", "/api/plan"): plan_get, ("POST", "/api/plan"): plan_post}
