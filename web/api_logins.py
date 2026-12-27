"""Page Keys, the passwords the app keeps (core/logins.py). None of them ever goes to the page: it can put one in, take one out, or have it copied to the clipboard."""
from __future__ import annotations

from core import logins


def get(app, req):
    return {"rows": sorted(logins.view(app.base), key=lambda r: (str(r["name"]), str(r["user"])))}


def post(app, req):
    """{add: {name, user, text}}, {remove: id}, {copy: id}, {ask: id, on: bool}"""
    b, said = req["body"], ""
    if isinstance(b.get("add"), dict):
        row = logins.put(app.base, b["add"].get("name"), b["add"].get("user"), b["add"].get("text"))
        said = f"Kept for {row['name']}."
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
