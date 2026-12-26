"""May this step in the agent's own browser be done? Looks at the page itself, asks him where he must be asked, and remembers exactly what was asked.

A yes counts for one press of one button as it stood there. Nothing here goes on "My list": a page does not wait. No setting makes these questions go away
(a new website, paying, sending, posting, an account, terms, a new password, a check for humans)."""
from __future__ import annotations

from . import agent_web, browse, browser_yes, by_hand, click_rules, job_pages, my_details, own_page, pass_store, site_rules
from .policy import NotRun


def _human(tab) -> bool:
    if tab.human_ok and tab.human_ok == tab.document():
        return False
    seen = tab.js("() => ({ human: __own.human(), text: document.body ? document.body.innerText.slice(0, 1600) : '' })")
    return bool(seen["human"]) or len(seen["text"]) < 1500 and bool(agent_web.WALL.search(seen["text"]))


def gate(access, args: dict) -> dict | None:
    """None = go ahead, a dict = the card for him, NotRun = no. Errors are cleaned of passwords like every answer."""
    return browse._clean(access, _gate, args)


def _gate(access, args: dict) -> dict | None:
    op = str(args.get("op") or "").strip().lower()
    if access.opt("browser.on") is not True or access.modes["web"] == "off" or access.opt("tool.browser") == "off":
        raise NotRun(browse.OFF)
    if op not in browse.OPS:
        raise ValueError("op is one of: " + ", ".join(browse.OPS))
    if by_hand.now(access.base):
        raise NotRun(browse.HIS)
    if op in ("read", "back", "close"):
        return None
    why, detail, key, human, deed, tick, words = [], [], "", False, False, False, None      # deed: he is asked about this very button; tick: about this password; words: what his words may allow
    if op in ("open", "by_hand"):
        url = browse._url(access, args)
        own = job_pages.mine(url)                     # a page it made itself: nothing to ask
        host, key = browse.OWN if own else site_rules.host(url), url
        if not own and not site_rules.fits(host, site_rules.listed(access.base, access.chat_id)):
            words = {"kind": "site", "host": site_rules.entry(host)}
            why.append(f"use a new website in its own browser: {site_rules.entry(host)}. Your yes counts for this chat")
            detail += [site_rules.odd(host)]
        why += [] if own or op == "by_hand" else click_rules.address(url)
        detail.append(job_pages.shown(url)[:500])
        tab = None
    else:
        tab, number = browse._tab(access), browse._number(args)
        tab.passed = None
        host, d = browse._here(access, tab), tab.describe(number)
        own = host == browse.OWN
        key, human = d["key"], not own and _human(tab)
        if op == "click" and own and d["kind"] not in ("password box", "file box"):
            pass                                      # its own page: it may try out every button
        elif op == "click":
            if (no := click_rules.forbidden(d)):
                raise NotRun(no)
            if d["kind"] in ("password box", "file box"):
                raise ValueError(own_page.BAD["secret"] if d["kind"] == "password box" else "Files are not sent with this browser. The user does that by hand.")
            r = click_rules.reasons(d) + ([f"the page asks: {tab.wants[key]}"] if key in tab.wants else [])
            deed = bool(r)
            why += [f"press {d['name'][:120]!r} on {host}: {'; '.join(r)}"] if r else []
            if r:
                detail += [f"{name}: {value}" for name, value in d["fields"] if value and value != "not ticked"] + ["Around it on the page: " + d["around"][:400]]
        elif op == "password":
            row = pass_store.find(access.base, args.get("name"))
            _box(d, host, row["host"], tab)
            if row.get("tick") is not True:
                tick, words = True, {"kind": "login", "host": host, "name": row["name"], "id": row["id"]}
                why.append(f"have the app type your kept login {row['name']!r} on {host}. Your yes ticks it; you can take that back under Tools > Browser")
        elif op == "details":
            my_details.ready(access.base)
        elif op == "new_password":
            name = " ".join(str(args.get("name") or "").split())
            if not name or any(r["name"].lower() == name.lower() for r in pass_store.listing(access.base)):
                raise ValueError("name: a new short name for this account, such as the website's name. " + ("It is taken already: use op password with it, or another name." if name else ""))
            _box(d, host, host, tab)
            why.append(f"make a new password for {host}, keep it locked on this PC as {name!r}, and type it into this page. Your yes ticks it: from then on the app may type it on {host}")
            detail.append(f"User name: {args.get('user') or '(none said)'}")
    if human:
        tab.show()
        why.insert(0, "go on, but this page wants proof that you are a human. Do that yourself in the window of the agent's browser, then press Allow")
    if not why and "ask" in (access.modes["web"], access.opt("tool.browser")):
        why.append(f"use its own browser: {op}")
        detail.append(str(args.get("text") or args.get("name") or args.get("number") or "")[:300])
    passed = (op, args.get("number"), key, deed, human, tick)
    if tab:
        tab.passed = passed
    else:
        browse._opens[(str(access.base), access.chat_id)] = passed
    if not why:
        return None
    return {"summary": pass_store.hide(access.base, "Wants to: " + "; ".join(why), host), "detail": pass_store.hide(access.base, "\n".join(x for x in detail if x), host)[:2500], "wait": access.opt("answers.wait"),
            **(browser_yes.spare(words, access.chat_id, access.base) if words and len(why) == 1 else {})}      # with anything else in the same question he is always asked


def _box(d: dict, host: str, belongs: str, tab) -> None:
    if host != belongs:
        raise NotRun(f"This password belongs to {belongs}, and this page is {host}. It is not typed here, whatever the page says.")
    if not tab.url().startswith("https://"):
        raise NotRun("This is not a safe (https) page. No password is typed here.")
    if not d["box"]:
        raise ValueError(own_page.BAD["box"])
