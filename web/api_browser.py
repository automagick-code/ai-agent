"""His side of working in his browser (Computer use, Browser): is the extension there, his list of websites, his details for forms."""
from __future__ import annotations

from core import appdb, bridge, browser_list, browser_yes, ext_lock, flows, his_browser, ladder, link_front, manner, my_details, options, program_rules, sight_switch, site_check, site_groups, site_lists, site_mine, site_own, site_parts, site_rules, site_visits, switcher, ways
from core import typist


def _sites(base, opt=options.Options({})) -> list[dict]:
    """His list, and the websites the model was on by itself; the one it was on last comes first. Each main website is one row, with its parts below it (his word 01-01 06:48): search.ebay.com, ebay.com/sch."""
    rules, own, seen, learned = site_rules.rules(base), site_own.load(base), site_visits.load(base), ladder.known(base)
    typed = {n[5:]: r["at"] for n, r in ways.learned(base).items() if n.startswith("text ") and r["way"] == "letters"}
    shown, hands = site_parts.load(base), {n[5:] for n in manner.load(base) if n.startswith("site ")}
    names = {*rules, *own, *seen, *shown, *hands, *(n for n, r in learned.items() if r["way"] != "tools" or "/" in n or r.get("his")), *typed, *(p for d in seen.values() for p in d.get("parts") or {})}
    below: dict = {}
    for n in names:
        main = site_rules.main(n)
        below.setdefault(main, set()).update({n} - {main})

    def row(k: str, visit: dict) -> dict:
        return {"name": k, "what": rules.get(k, ""), "own": own.get(k, {}), "at": visit.get("at", 0) if visit.get("at", 0) > 1 else 0, "times": visit.get("times", 0), "way": {x: learned[k].get(x) for x in ("way", "his", "at", "why")} if k in learned else None, "typed": typed.get(k, 0)}

    def whole(k: str) -> dict:
        d = seen.get(k) or {}
        return {**row(k, d), "parts": [{x: p.get(x, "") for x in ("id", "name", "does", "example", "by")} for p in shown.get(k, [])], "word": site_check.word(base, k, opt), "group": site_groups.of(base, k), "did": d.get("did", [])[::-1],
                "below": [{**row(n, (d.get("parts") or {}).get(n) or {}), "parts": [{x: p.get(x, "") for x in ("id", "name", "does", "example", "by")} for p in shown.get(n, [])]} for n in sorted(below[k])]}
    return sorted(map(whole, below), key=lambda r: (-r["at"], r["name"]))


def _part(app, b: dict) -> None:
    """{of: the website, name: search.ebay.com, ebay.com/sch or only /sch} puts a part below it; drop: true takes it off, with all that was set or found out there."""
    of, text = str(b.get("of") or ""), str(b.get("name") or "").strip()
    page = site_rules.typed(text) if "://" in text else ""      # a pasted address: the part that page lies in
    name = site_rules.place(of + text if text.startswith("/") else f"{page}/{site_rules.area(page)}".rstrip("/") if page else text)
    if site_rules.main(name) != of or name == of:
        raise ValueError(f"A part of {of} looks like search.{of} or {of}/search.")
    if b.get("drop") is True:
        _off(app, name)
    site_visits.part(app.base, name, b.get("drop") is not True)


def _off(app, name: str) -> None:
    site_own.drop(app.base, name)
    manner.change(app.base, f"site {name}", None)
    ladder.forget(app.base, name)
    ways.learn(app.base, f"text {name}", "")
    if "/" not in name:
        site_rules.rule(app.base, name, "")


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
        typist.follow(app)
    elif isinstance(b.get("below"), dict):
        _part(app, b["below"])
    elif isinstance(b.get("way"), dict):             # what works there, his word; "" = it finds out by itself
        name = site_rules.place(str(b["way"].get("name")))
        ladder.put(app.base, name, str(b["way"].get("way") or ""), "", True)
    elif b.get("typed"):                              # found out that text only stays when it is typed: forget that
        ways.learn(app.base, f"text {site_rules.place(str(b['typed']))}", "")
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
        if b["rule"].get("drop") is True:            # its parts go too, but never one he forbade
            kept = site_rules.rules(app.base)
            for r in next((r["below"] for r in _sites(app.base) if r["name"] == name), []):
                if kept.get(r["name"]) != "never":
                    _off(app, r["name"])
            ladder.forget(app.base, name)
            site_visits.drop(app.base, name)
        if not what and site_rules.main(name) == name:      # at a part this only means: may it work there, as for the website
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
    what, hands = program_rules.rules(app.base), {k[8:]: v for k, v in manner.load(app.base).items() if k.startswith("program ")}
    works = {k[8:]: v for k, v in ways.learned(app.base).items() if k.startswith("program ")}
    return {"rules": [{"name": k, "what": what.get(k, ""), "own": hands.get(k, {}), "way": works.get(k)} for k in sorted({*what, *hands, *works})], "open": [p for p in open_ if not his_browser.is_browser(p)], "names": program_rules.KNOWN}


def programs_post(app, req):
    """{name, what}: allow, ask, never, or "" = as for all programs. {name, put: {...}}: how it uses mouse and keyboard there (core/manner.py). {name, way}: what works there, "" = it finds out by itself (core/ways.py). {name, drop: true}: off the list."""
    b = req["body"]
    if isinstance(b.get("way"), str) or b.get("drop") is True:
        ways.learn(app.base, manner.place("program", b.get("name")), str(b.get("way") or ""), "", True)
        if not b.get("drop"):
            return programs_get(app, req)
    if isinstance(b.get("put"), dict) or b.get("drop") is True:
        manner.change(app.base, manner.place("program", b.get("name")), None if b.get("drop") else b["put"])
        typist.follow(app)
        if not b.get("drop"):
            return programs_get(app, req)
    program_rules.put(app.base, req["body"].get("name"), str(req["body"].get("what") or ""))
    return programs_get(app, req)


def state(app, req):
    """Only whether the extension is there: the page asks again and again while he sets it up."""
    return {"state": bridge.state(app.base)}


ROUTES = {("GET", "/api/browser/state"): state, ("GET", "/api/programs"): programs_get, ("POST", "/api/programs"): programs_post, ("GET", "/api/browser"): get, ("POST", "/api/browser"): post}
