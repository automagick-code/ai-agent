"""Page Keys, the passwords the app keeps (core/logins.py). It can put one in, change it, take it out, have it copied, and see it when he clicks Show."""
from __future__ import annotations

from core import logins


def get(app, req):
    return {"rows": sorted(logins.view(app.base), key=lambda r: (str(r["name"]), str(r["user"])))}


def post(app, req):
    """{add: {name, user, text}}, {edit: {id, name, user, text}}, {show: id}, {remove: id}, {copy: id}, {ask: id, on: bool}"""
    b, said = req["body"], ""
    if isinstance(b.get("add"), dict):
        row = logins.put(app.base, b["add"].get("name"), b["add"].get("user"), b["add"].get("text"))
        said = f"Kept for {row['name']}."
    elif isinstance(b.get("edit"), dict):
        e = b["edit"]
        logins.edit(app.base, str(e.get("id")), e.get("name"), e.get("user"), str(e.get("text") or ""))
        said = "Changed."
    elif b.get("show"):
        return {**get(app, req), "said": "", "shown": {"id": b["show"], "text": logins.show(app.base, str(b["show"]))}}
    elif b.get("remove"):
        logins.remove(app.base, str(b["remove"]))
    elif b.get("copy"):
        logins.copy(app.base, str(b["copy"]))
        said = "Copied. It is taken off the clipboard in 45 seconds."
    elif b.get("ask"):
        logins.change(app.base, str(b["ask"]), ask=b.get("on") is True)
    else:
        raise ValueError("Nothing to do.")
    return {**get(app, req), "said": said}


ROUTES = {("GET", "/api/logins"): get, ("POST", "/api/logins"): post}
