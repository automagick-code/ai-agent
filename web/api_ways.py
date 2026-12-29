"""The page Ways (core/ways.py): for each kind of work what is tried first and what then, everywhere or for one project, program or website; and what was found out by itself."""
from __future__ import annotations

from core import appdb, flows, ladder, manner, permissions, program_rules, projects, site_own, site_rules, ways


def _view(app) -> dict:
    appdb.open_db(app.base)
    access = permissions.Access(app)
    have, found = ways.load(app.base), []
    for name, r in sorted(ladder.known(app.base).items()):
        found.append({"id": name, "name": name, "way": r["way"], "why": r.get("why", ""), "at": r.get("at", 0), "his": bool(r.get("his")), "site": True})
    for name, r in sorted(ways.learned(app.base).items()):
        found.append({"id": name, "name": name.split(" ", 1)[1], "way": r["way"], "why": r.get("why", ""), "at": r["at"], "his": False, "site": False})
    listed = [{"id": p["id"], "name": p["name"]} for p in projects.listing()]
    return {"kinds": [{"id": k, "label": label, "ways": list(w)} for k, (label, w) in ways.KINDS.items()], "labels": ways.LABEL, "usual": {k: ways.rows(access, k)[0] if "all" not in have or k not in have["all"] else have["all"][k] for k in ways.KINDS},
            "places": have, "missing": {k: {w: why for w in own if (why := ways.missing(access, k, w))} for k, (_l, own) in ways.KINDS.items()}, "found": found, "projects": listed, "flows": sorted({f["name"] for f in flows.listing(app.base)}),
            "programs": sorted({*program_rules.rules(app.base), *(n[8:] for n in manner.load(app.base) if n.startswith("program "))}), "sites": sorted({*site_rules.rules(app.base), *site_own.load(app.base)})}


def get(app, req):
    return _view(app)


def post(app, req):
    """{place: all, browser, project, program or site, name, work: the kind of work, rows: [{way, on, text, flow}] or null = as for the wider place}, {drop: place} takes all of a place off, {forget: name}, {site: name, way}: what works on a website."""
    b = req["body"]
    if b.get("drop"):
        for kind in ways.KINDS:
            ways.change(app.base, str(b["drop"]), kind, None)
    elif b.get("forget"):
        ways.learn(app.base, str(b["forget"]), "")
    elif b.get("site"):
        ladder.put(app.base, str(b["site"]), str(b.get("way") or ""), "", True)
    else:
        ways.change(app.base, ways.place(str(b.get("place") or ""), str(b.get("name") or "")), str(b.get("work") or ""), b["rows"] if isinstance(b.get("rows"), list) else None)
    return _view(app)


ROUTES = {("GET", "/api/ways"): get, ("POST", "/api/ways"): post}
