"""His side of working in his browser (Tools > Browser): is the extension there, his list of websites, what he said yes to in chats, his details for forms."""
from __future__ import annotations

import os

from core import bridge, browser_yes, chatstore, my_details, site_rules


def _view(app, said: str = "") -> dict:
    titles = {str(c.get("id")): str(c.get("title") or "") for c in chatstore.load(app.base) if isinstance(c, dict)}
    return {"said": said, **bridge.status(), "folder": str(app.base / "extension"), "rules": [{"name": k, "what": v} for k, v in site_rules.rules(app.base).items()],
            "details": [{"id": k, "label": label, "value": my_details.load(app.base).get(k, "")} for k, label in my_details.FIELDS],
            "sites": [{"chat": chat, "title": titles.get(chat) or "a chat that is gone", "sites": sites} for chat, sites in reversed(site_rules.load(app.base).items())]}


def get(app, req):
    return _view(app)


def post(app, req):
    """{rule: {name, what}} (what: use, login, never or "" = off the list), {site: {chat, name}} takes a yes back, {details: {...}}, {folder: true} opens the extension's folder."""
    b, said = req["body"], ""
    if isinstance(b.get("rule"), dict):
        site_rules.rule(app.base, b["rule"].get("name"), str(b["rule"].get("what") or ""))
    elif isinstance(b.get("site"), dict):
        name = str(b["site"].get("name"))
        site_rules.remove(app.base, str(b["site"].get("chat")), name)
        browser_yes.taken_back(app.base, name)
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
