"""May this step in his browser be done? Looks at the page itself, asks him where he must be asked, and remembers exactly what was asked.

A yes counts for one press of one button as it stood there. Nothing here goes on "My list": a page does not wait. No setting makes these questions go away
(paying, sending, posting, an account, terms, a check for humans). A new website and signing in: his words in the chat, the box, or his list under Tools > Browser."""
from __future__ import annotations

from . import agent_web, bridge, browse, browser_yes, click_rules, contacts, his_tab, job_pages, my_details, site_rules
from .policy import NotRun


def _human(tab) -> bool:
    if tab.human_ok and tab.human_ok == tab.document():
        return False
    seen = tab.run("wall") or {}
    text = str(seen.get("text") or "")
    return bool(seen.get("human")) or len(text) < 1500 and bool(agent_web.WALL.search(text))


def gate(access, args: dict) -> dict | None:
    """None = go ahead, a dict = the card for him, NotRun = no."""
    return browse.clean(access, _gate, args)


def _gate(access, args: dict) -> dict | None:
    op = str(args.get("op") or "").strip().lower()
    if access.opt("browser.on") is not True or access.modes["web"] == "off" or access.opt("tool.browser") == "off":
        raise NotRun(browse.OFF)
    if op not in browse.OPS:
        raise ValueError("op is one of: " + ", ".join(browse.OPS))
    if op in ("read", "back", "close"):
        return None
    why, detail, key, human, deed, login, words, front = [], [], "", False, False, False, None, None      # deed: he is asked about this very button; words: what his words may allow
    if op in ("open", "here"):
        if op == "here":
            seen = bridge.call("front")
            if not seen or not str(seen["url"]).startswith("http") or seen.get("hidden"):
                raise ValueError("The user has no website in front of him now (or a private window, which is not touched). Ask him for the address.")
            url, front = seen["url"], seen["tab"]
            site_rules.host(url)
        else:
            url = browse.address(access, args)
        own = job_pages.mine(url)                     # a page it made itself: nothing to ask
        host = browse.OWN if own else site_rules.host(url)
        if not own and site_rules.never(access.base, host):
            raise NotRun(f"The user has put {host} on his list of websites you never touch in the browser. Do not try another way.")
        if not own and not site_rules.fits(host, site_rules.listed(access.base, access.chat_id)):
            words = {"kind": "site", "host": site_rules.entry(host)}
            why.append(f"work in your browser on {site_rules.entry(host)}. Your yes puts it on your list of websites")
            detail += [site_rules.odd(host)]
        why += [] if own or op == "here" else click_rules.address(url)
        detail.append(job_pages.shown(url)[:500])
        tab = None
    else:
        tab, n = browse.tab_of(access), browse.number(args)
        tab.passed = None
        host, d = browse.here(access, tab), tab.describe(n)
        own = host == browse.OWN
        key, human = d["key"], not own and _human(tab)
        if op == "click" and d["kind"] in ("password box", "file box"):
            raise ValueError(his_tab.BAD["secret"] if d["kind"] == "password box" else "Files are not sent this way. The user does that by hand.")
        if op == "click" and not own:                 # its own page: it may try out every button
            if (no := click_rules.forbidden(d)):
                raise NotRun(no)
            r = click_rules.reasons(d) + ([f"the page asks: {tab.wants[key]}"] if key in tab.wants else [])
            if contacts.sends(access.chat_id, host, d, r):      # the very text he said yes to, to that contact
                contacts.sent(access.chat_id)
                r = []
            deed = bool(r)
            why += [f"press {d['name'][:120]!r} on {host}: {'; '.join(r)}"] if r else []
            if r:
                detail += [f"{name}: {value}" for name, value in d["fields"] if value and value != "not ticked"] + ["Around it on the page: " + d["around"][:400]]
            if d.get("login") and d["kind"] in ("button", "link") and not site_rules.may_sign_in(access.base, access.chat_id, host):
                login, words = True, {"kind": "login", "host": host}
                why.append(f"sign in on {host} with the login that stands in the form (your browser put it there; the model does not see the password). Your yes is kept on your list")
        elif op == "details":
            my_details.ready(access.base)
    if human:
        tab.show()
        why.insert(0, "go on, but this page wants proof that you are a human. Do that yourself in the tab, then press Allow")
    if not why and "ask" in (access.modes["web"], access.opt("tool.browser")):
        why.append(f"work in your browser: {op}")
        detail.append(str(args.get("text") or args.get("number") or "")[:300])
    if tab:
        tab.passed = (op, args.get("number"), key, deed, human, login)
    else:
        browse._opens[browse._key(access)] = (op, url, front)
    if not why:
        return None
    return {"summary": "Wants to: " + "; ".join(why), "detail": "\n".join(x for x in detail if x)[:2500], "wait": access.opt("answers.wait"),
            **(browser_yes.spare(words, access.chat_id, access.base) if words and len(why) == 1 else {})}      # with anything else in the same question he is always asked
