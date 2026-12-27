"""His side of working in his browser (Browser, programs): is the extension there, his list of websites, his details for forms."""
from __future__ import annotations

import os

from core import bridge, browser_yes, my_details, site_rules


def _view(app, said: str = "") -> dict:
    return {"said": said, **bridge.status(), "folder": str(app.base / "extension"), "rules": [{"name": k, "what": v} for k, v in site_rules.rules(app.base).items()],
            "details": [{"id": k, "label": label, "value": my_details.load(app.base).get(k, "")} for k, label in my_details.FIELDS]}


def get(app, req):
    return _view(app)


def post(app, req):
    """{rule: {name, what}} (what: use, login, never or "" = off the list), {details: {...}}, {folder: true} opens the extension's folder."""
    b, said = req["body"], ""
    if isinstance(b.get("rule"), dict):
        name, what = site_rules.entry(site_rules.typed(b["rule"].get("name"))), str(b["rule"].get("what") or "")
        site_rules.rule(app.base, name, what)
        for one, on in ((name, what in ("use", "login")), (f"login {name}", what == "login")):      # taken back: what he wrote in a chat before counts no more
            (browser_yes.given if on else browser_yes.taken_back)(app.base, one)
    elif isinstance(b.get("details"), dict):
        my_details.save(app.base, b["details"])
        said = "Kept."
    elif b.get("folder") is True:
        if os.name == "nt":
            os.startfile(app.base / "extension")
    else:
        raise ValueError("Nothing to do.")
    return _view(app, said)


ROUTES = {("GET", "/api/browser"): get, ("POST", "/api/browser"): post}
