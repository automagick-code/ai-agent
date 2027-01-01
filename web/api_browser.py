"""His side of working in his browser (Computer use, Browser): is the extension there, his list of websites, his details for forms."""
from __future__ import annotations

from core import appdb, bridge, browser_list, browser_yes, ext_lock, flows, his_browser, link_front, manner, my_details, options, program_rules, sight_switch, site_check, site_groups, site_lists, site_mine, site_own, site_parts, site_rules, site_visits, switcher


def _sites(base, opt=options.Options({})) -> list[dict]:
    """His list, and the websites the model was on by itself; the one it was on last comes first."""
    rules, own, seen = site_rules.rules(base), site_own.load(base), site_visits.load(base)
    parts = site_parts.load(base)
    rows = [{"name": k, "parts": [{x: p.get(x, "") for x in ("id", "name", "does", "example", "by")} for p in parts.get(k, [])], "word": site_check.word(base, k, opt), "what": rules.get(k, ""), "own": own.get(k, {}), "group": site_groups.of(base, k), "at": (seen.get(k) or {}).get("at", 0), "times": (seen.get(k) or {}).get("times", 0), "did": (seen.get(k) or {}).get("did", [])[::-1]} for k in {*rules, *own, *seen, *parts}]
    return sorted(rows, key=lambda r: (-r["at"], r["name"]))


def _eyes(app) -> dict:
    """Which model looks at websites (core/sight_switch.py)."""
    have, chosen = sight_switch.eyes(app), switcher.choices(app.base).get("sight", "")
    best = "" if chosen else switcher.best(app, "sight")
    return {"models": have, "chosen": chosen, "best": next((m["label"] for m in have if m["key"] == best), "")}


def _view(app, said: str = "") -> dict:
    appdb.open_db(app.base)
    own, ranked = site_groups.load(app.base, options.Options(app.settings.load())), site_lists.look(app.base, "example.com").ranked
    return {"said": said, **bridge.status(), "state": bridge.state(app.base), "manner": manner.load(app.base), "flows": sorted({f["name"] for f in flows.listing(app.base)}), "folder": str(app.base / "extension"), "rules": _sites(app.base, options.Options(app.settings.load())),
            "known": [{"what": r["what"], "label": my_details.LABEL[r["what"]], "value": r["value"], "sites": r["sites"], "by": r.get("by", [])} for k, _l in my_details.FIELDS for r in my_details.rows(app.base) if r["what"] == k], "list": browser_list.look(app.base).get("said", ""),
            "kinds": [list(f) for f in my_details.FIELDS], "forms": [{"name": k, "what": v, **{"from": [], "fields": {}, **my_details.own(app.base, k)}} for k, v in my_details.sites(app.base).items()], "waiting": my_details.waiting(app.base),
            "groups": [{"id": g, "name": name, "help": site_groups.HELP[g], "own": own[g], "ready": g == "login" or ranked} for g, name in site_groups.GROUPS.items()], "eyes": _eyes(app), "mine": site_mine.view(app.base, options.Options(app.settings.load()))}


def get(app, req):
    return _view(app)


def post(app, req):
    """{rule: {name, what}} (what: use, login, never or "" = off the list), {forget: {what, value}} or {forget: "all"}, {look: true} looks into the browser's own list now, {connect: true} lets the extension in anew."""
    b, said = req["body"], ""
    if isinstance(b.get("own"), dict):               # what counts on this one website: {name, put}
        site_own.change(app.base, str(b["own"].get("name")), b["own"]["put"] if isinstance(b["own"].get("put"), dict) else {})
    elif isinstance(b.get("group"), dict):           # what counts on a kind of website: {id, put}
        site_groups.change(app.base, options.Options(app.settings.load()), str(b["group"].get("id")), b["group"]["put"] if isinstance(b["group"].get("put"), dict) else {})
    elif isinstance(b.get("login"), dict):           # his word whether he has a login there: {name, is: login, no or ""}
        site_mine.say(app.base, str(b["login"].get("name")), str(b["login"].get("is") or ""))
    elif isinstance(b.get("manner"), dict):         # how it uses mouse and keyboard there: {kind: browser or site, name, put}
        manner.change(app.base, manner.place(str(b["manner"].get("kind")), str(b["manner"].get("name") or "")), b["manner"]["put"] if isinstance(b["manner"].get("put"), dict) else {})
    elif isinstance(b.get("part"), dict):            # learning mode: {site, id, name, does} or {site, id, drop: true}
        site_parts.change(app.base, str(b["part"].get("site")), str(b["part"].get("id")), b["part"].get("drop") is True, **{k: b["part"][k] for k in ("name", "does") if k in b["part"]})
    elif isinstance(b.get("eyes"), str):              # the model that looks, "" = the best in the tests
        if b["eyes"] and b["eyes"] not in [m["key"] for m in sight_switch.eyes(app)]:
            raise ValueError("That model is not on this PC, or it can not see.")
        switcher.choose(app.base, "sight", b["eyes"])
    elif b.get("teach"):                              # the website opens in his browser, with the box on it
        link_front.soon(bridge.status()["browser"])
        bridge.call("lesson", 20, url="https://" + site_rules.entry(site_rules.typed(b["teach"])))
        said = "It is open in your browser. Point at things there and say what they are."
    elif isinstance(b.get("rule"), dict):
        name, what = site_rules.entry(site_rules.typed(b["rule"].get("name"))), str(b["rule"].get("what") or "")
        site_rules.rule(app.base, name, what)
        if b["rule"].get("drop") is True:
            site_visits.drop(app.base, name)
        if not what:
            site_own.drop(app.base, name)
            manner.change(app.base, manner.place("site", name), None)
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
    what, ways = program_rules.rules(app.base), {k[8:]: v for k, v in manner.load(app.base).items() if k.startswith("program ")}
    return {"rules": [{"name": k, "what": what.get(k, ""), "own": ways.get(k, {})} for k in sorted({*what, *ways})], "open": [p for p in open_ if not his_browser.is_browser(p)], "names": program_rules.KNOWN}


def programs_post(app, req):
    """{name, what}: allow, ask, never, or "" = as for all programs. {name, put: {...}}: how it uses mouse and keyboard there (core/manner.py). {name, drop: true}: off the list."""
    b = req["body"]
    if isinstance(b.get("put"), dict) or b.get("drop") is True:
        manner.change(app.base, manner.place("program", b.get("name")), None if b.get("drop") else b["put"])
        if not b.get("drop"):
            return programs_get(app, req)
    program_rules.put(app.base, req["body"].get("name"), str(req["body"].get("what") or ""))
    return programs_get(app, req)


def state(app, req):
    """Only whether the extension is there: the page asks again and again while he sets it up."""
    return {"state": bridge.state(app.base)}


ROUTES = {("GET", "/api/browser/state"): state, ("GET", "/api/programs"): programs_get, ("POST", "/api/programs"): programs_post, ("GET", "/api/browser"): get, ("POST", "/api/browser"): post}
