"""His side of working in his browser (Computer use, Browser): is the extension there, his list of websites, his details for forms."""
from __future__ import annotations

from core import bridge, browser_list, browser_yes, ext_lock, his_browser, my_details, program_rules, site_own, site_rules


def _view(app, said: str = "") -> dict:
    return {"said": said, **bridge.status(), "folder": str(app.base / "extension"), "rules": [{"name": k, "what": v, "own": site_own.load(app.base).get(k, {})} for k, v in site_rules.rules(app.base).items()],
            "known": [{"what": r["what"], "label": my_details.LABEL[r["what"]], "value": r["value"], "sites": r["sites"], "by": r.get("by", [])} for k, _l in my_details.FIELDS for r in my_details.rows(app.base) if r["what"] == k], "list": browser_list.look(app.base).get("said", ""),
            "kinds": [list(f) for f in my_details.FIELDS], "forms": [{"name": k, "what": v, **{"from": [], "fields": {}, **my_details.own(app.base, k)}} for k, v in my_details.sites(app.base).items()], "waiting": my_details.waiting(app.base)}


def get(app, req):
    return _view(app)


def post(app, req):
    """{rule: {name, what}} (what: use, login, never or "" = off the list), {forget: {what, value}} or {forget: "all"}, {look: true} looks into the browser's own list now, {connect: true} lets the extension in anew."""
    b, said = req["body"], ""
    if isinstance(b.get("own"), dict):               # what counts on this one website: {name, put}
        site_own.change(app.base, str(b["own"].get("name")), b["own"]["put"] if isinstance(b["own"].get("put"), dict) else {})
    elif isinstance(b.get("rule"), dict):
        name, what = site_rules.entry(site_rules.typed(b["rule"].get("name"))), str(b["rule"].get("what") or "")
        site_rules.rule(app.base, name, what)
        if not what:
            site_own.drop(app.base, name)
        for one, on in ((name, what in ("use", "login")), (f"login {name}", what == "login")):      # taken back: what he wrote in a chat before counts no more
            (browser_yes.given if on else browser_yes.taken_back)(app.base, one)
    elif isinstance(b.get("forget"), dict) and b["forget"].get("what"):
        my_details.forget(app.base, str(b["forget"]["what"]), str(b["forget"].get("value")))
    elif isinstance(b.get("form"), dict) and b["form"].get("name"):
        my_details.decide(app.base, site_rules.typed(b["form"]["name"]), str(b["form"].get("what") or ""))
    elif isinstance(b.get("limit"), dict) and b["limit"].get("name"):      # what this one website may have
        my_details.limit(app.base, str(b["limit"]["name"]), b["limit"].get("from"), b["limit"].get("fields"))
    elif b.get("forget") == "all":
        my_details.forget(app.base)
    elif b.get("look") is True:
        said = str(browser_list.look(app.base, most=0).get("said") or "Switch it on first.")
    elif b.get("connect") is True:                    # he may have put it in once more: then it needs a new code
        ext_lock.invite(app.base)
    else:
        raise ValueError("Nothing to do.")
    return _view(app, said)


def programs_get(app, req):
    """His list for mouse and keyboard, and what has a window now, so he can pick."""
    try:
        from core.desktop import Desktop
        desk = Desktop()
        open_ = sorted({program_rules.name(desk.program(w["id"])) for w in desk.windows()} - {""})
    except (OSError, ValueError, RuntimeError, AttributeError):
        open_ = []
    return {"rules": [{"name": k, "what": v} for k, v in program_rules.rules(app.base).items()], "letters": program_rules.letters(app.base), "open": [p for p in open_ if not his_browser.is_browser(p)], "names": program_rules.KNOWN}


def programs_post(app, req):
    """{name, what}: allow, ask, never, or "" = off the list. {name, letters: true | false}: type letter by letter there."""
    if "letters" in req["body"]:
        program_rules.put_letters(app.base, req["body"].get("name"), req["body"]["letters"] is True)
        return programs_get(app, req)
    program_rules.put(app.base, req["body"].get("name"), str(req["body"].get("what") or ""))
    return programs_get(app, req)


ROUTES = {("GET", "/api/programs"): programs_get, ("POST", "/api/programs"): programs_post, ("GET", "/api/browser"): get, ("POST", "/api/browser"): post}
