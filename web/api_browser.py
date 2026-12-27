"""His side of working in his browser (Browser, programs): is the extension there, his list of websites, his details for forms."""
from __future__ import annotations

from core import bridge, browser_list, browser_yes, ext_lock, my_details, site_rules


def _view(app, said: str = "") -> dict:
    return {"said": said, **bridge.status(), "folder": str(app.base / "extension"), "rules": [{"name": k, "what": v} for k, v in site_rules.rules(app.base).items()],
            "known": [{"what": r["what"], "label": my_details.LABEL[r["what"]], "value": r["value"], "sites": r["sites"]} for k, _l in my_details.FIELDS for r in my_details.rows(app.base) if r["what"] == k], "list": browser_list.look(app.base).get("said", "")}


def get(app, req):
    return _view(app)


def post(app, req):
    """{rule: {name, what}} (what: use, login, never or "" = off the list), {forget: {what, value}} or {forget: "all"}, {look: true} looks into the browser's own list now, {connect: true} lets the extension in anew."""
    b, said = req["body"], ""
    if isinstance(b.get("rule"), dict):
        name, what = site_rules.entry(site_rules.typed(b["rule"].get("name"))), str(b["rule"].get("what") or "")
        site_rules.rule(app.base, name, what)
        for one, on in ((name, what in ("use", "login")), (f"login {name}", what == "login")):      # taken back: what he wrote in a chat before counts no more
            (browser_yes.given if on else browser_yes.taken_back)(app.base, one)
    elif isinstance(b.get("forget"), dict) and b["forget"].get("what"):
        my_details.forget(app.base, str(b["forget"]["what"]), str(b["forget"].get("value")))
    elif b.get("forget") == "all":
        my_details.forget(app.base)
    elif b.get("look") is True:
        said = str(browser_list.look(app.base, most=0).get("said") or "Switch it on first.")
    elif b.get("connect") is True:                    # he may have put it in once more: then it needs a new code
        ext_lock.invite(app.base)
    else:
        raise ValueError("Nothing to do.")
    return _view(app, said)


ROUTES = {("GET", "/api/browser"): get, ("POST", "/api/browser"): post}
