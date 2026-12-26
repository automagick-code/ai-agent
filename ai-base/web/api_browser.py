"""His side of the agent's own browser (Tools > Browser): the kept passwords by name, the file with those of his browser, his details, and what he said yes to in the chat, to take it back. No answer ever holds a password."""
from __future__ import annotations

from core import browser_yes, by_hand, chatstore, my_details, options, own_browser, pass_import, pass_store, site_rules
from . import api_hub


def _view(app, said: str = "") -> dict:
    titles = {str(c.get("id")): str(c.get("title") or "") for c in chatstore.load(app.base) if isinstance(c, dict)}
    exe, now, wrong = own_browser.find(), own_browser.peek(app.base), ""
    try:
        rows = pass_store.listing(app.base)
    except ValueError as exc:
        rows, wrong = [], str(exc)
    return {"rows": rows, "wrong": wrong, "said": said, "found": "" if not exe else next((n for n in ("Chrome", "Edge", "Brave") if n.lower() in exe.lower()), "a browser"), "open": bool(now and now.running()), "csv": pass_import.file(app.base),
            "details": [{"id": k, "label": label, "value": my_details.load(app.base).get(k, "")} for k, label in my_details.FIELDS],
            "sites": [{"chat": chat, "title": titles.get(chat) or "a chat that is gone", "sites": sites} for chat, sites in reversed(site_rules.load(app.base).items())]}


def get(app, req):
    return _view(app)


def _on(app):
    return options.Options(app.settings.load())("browser.on")


def bar(app, req):
    """Asked every few seconds by the page: does he work in the browser, is there a login to keep?"""
    return by_hand.view(app.base)


def post(app, req):
    """{add: {name, site, user, password, tick}}, {tick: {id, on}}, {remove: id}, {site: {chat, name}}, {import: true} (he picks the file), {delete_csv: true}, {details: {...}}, {hand: address} (he works in it himself), {done: true}, {keep: {id, yes, user}}, {close: true} or {forget: true}."""
    b, said = req["body"], ""
    if isinstance(b.get("add"), dict):
        a = b["add"]
        row = pass_store.add(app.base, a.get("name"), a.get("site"), a.get("user"), a.get("password"), a.get("tick") is True)
        said = f"Kept as {row['name']}, for {row['host']} only."
    elif isinstance(b.get("tick"), dict):
        id_, on = str(b["tick"].get("id")), b["tick"].get("on") is True
        pass_store.tick(app.base, id_, on)
        (browser_yes.given if on else browser_yes.taken_back)(app.base, id_)
    elif "remove" in b:
        pass_store.remove(app.base, str(b["remove"]))
        said = "Removed."
    elif isinstance(b.get("site"), dict):
        site_rules.remove(app.base, str(b["site"].get("chat")), str(b["site"].get("name")))
        browser_yes.taken_back(app.base, str(b["site"].get("name")))
    elif b.get("import") is True:                     # the path comes from the window he picks it in, never from the page
        said = pass_import.take(app.base, api_hub.hub_pick_file(app, req)["path"])
    elif b.get("delete_csv") is True:
        said = pass_import.delete(app.base)
    elif isinstance(b.get("details"), dict):
        my_details.save(app.base, b["details"])
        said = "Kept."
    elif "hand" in b:
        if _on(app) is not True:
            raise ValueError("Switch the agent's browser on first.")
        by_hand.start(app.base, "https://" + site_rules.typed(b["hand"]) if "://" not in str(b["hand"]) and "/" not in str(b["hand"]) and b["hand"] else str(b["hand"] or ""))
        said = "It is open. Press \"I am done\" when you are ready."
    elif b.get("done") is True:
        by_hand.done(app.base)
    elif isinstance(b.get("keep"), dict):
        said = by_hand.answer(app.base, str(b["keep"].get("id")), b["keep"].get("yes") is True, b["keep"].get("user"))
    elif b.get("close") is True:
        if own_browser.peek(app.base):
            own_browser.of(app.base).stop()
        said = "Closed."
    elif b.get("forget") is True:
        own_browser.of(app.base).forget()
        said = "The agent's browser is empty again."
    else:
        raise ValueError("Nothing to do.")
    return _view(app, said)


ROUTES = {("GET", "/api/browser"): get, ("POST", "/api/browser"): post, ("GET", "/api/browser/bar"): bar}
