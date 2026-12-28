"""The page "Outside help": keys, services, roles, projects, a try, and what was sent (core/outside.py). A key comes in here and never goes out again."""
from __future__ import annotations

from core import appdb, outside, outside_chain, outside_clean, outside_keys, outside_services, projects

TRY = "This is a test. Answer with one word: ready."


def _view(app) -> dict:
    now, last = outside.load(app.base), outside_keys.last4(app.base)
    appdb.open_db(app.base)
    have = [{"id": outside.ALL, "name": "All"}, {"id": outside.NO_PROJECT, "name": "Chats without a project"}, *({"id": str(p["id"]), "name": p["name"]} for p in projects.listing())]
    roles = []
    for id_, title in outside.ROLES.items():
        r = now["roles"][id_]
        roles.append({"id": id_, "title": title, "on": r["on"], "several": r["several"], "ready": bool(outside.line(app.base, id_)),
                      "line": [dict(x, why=outside.why_not(app.base, now, x), free=any(s["id"] == x["service"] and outside.free(s, x["model"]) for s in now["services"])) for x in r["line"]]})
    return {"services": [dict(s, key=s["id"] in last, last4=last.get(s["id"], ""), local=outside.local(s["url"]), own=s["id"] not in outside.FIXED) for s in now["services"]], "missing": outside_services.missing(app.base), "roles": roles,
            "contacts": [dict(c, why=outside.why_not(app.base, now, {"service": c["id"], "model": "", "paid": False}), free=any(s["id"] == c["service"] and outside.free(s, c["model"]) for s in now["services"])) for c in now["contacts"]],
            "projects": [{**p, "own": p["id"] in now["projects"], **{f: (now["projects"].get(p["id"]) or now["projects"].get(outside.ALL) or {}).get(f, False) for f in outside.FLAGS}} for p in have],
            "numbers": {k: {"value": now[k], "min": low, "max": high} for k, (_u, low, high) in outside.NUMBERS.items()}, "sent": outside_chain.sent(app.base)}


def get(app, req):
    return _view(app)


def post(app, req):
    """{op: key, service, key} (empty = remove it), {op: try, role}, else core/outside.py change()."""
    b, said = req["body"], ""
    if b.get("op") == "key":
        if b.get("service") not in {s["id"] for s in outside.load(app.base)["services"]}:
            raise ValueError("There is no such service.")
        if str(b.get("key") or "").strip():
            outside_keys.put(app.base, b["service"], b["key"])
        else:
            outside_keys.remove(app.base, b["service"])
    elif b.get("op") == "try" and b.get("role") in outside.ROLES:
        rows = outside.line(app.base, b["role"])
        if not rows:
            raise ValueError("Not ready yet: switch on the role and a service with its key, and choose a model.")
        try:
            got = outside_chain.ask(app.base, b["role"], rows, TRY)
            said = f"It answered: {outside_clean.secrets(app.base, got['text'])[:200]}  ({got['said']})" + (f". Refused before: {'; '.join(got['before'])}" if got["before"] else "")
        except outside_chain.Nobody as exc:
            said = "This one is asked by the local model, in the way you wrote down. Try it in a chat: ask it something by name." if rows[0]["service"]["kind"] == "way" else f"No answer. {exc}"
    else:
        outside.change(app.base, b)
    return {**_view(app), "said": said}


ROUTES = {("GET", "/api/outside"): get, ("POST", "/api/outside"): post}
