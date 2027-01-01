"""May this step in his browser be done? Looks at the page itself, asks him where he must be asked, and remembers exactly what was asked.

A yes counts for one press of one button as it stood there. Nothing here goes on "My list": a page does not wait. What is asked for paying, sending, an account, terms ... he sets himself
(click_rules.KINDS): the box, his words in the chat, or nothing. A new website and signing in: his words in the chat, the box, or his list under Computer use, Browser."""
from __future__ import annotations

from . import bridge, browse, browser_yes, click_rules, contacts, downloads, grants, guard, his_tab, job_pages, logins, my_details, page_sight, site_check, site_own, site_rules
from .policy import Never, NotRun
from .reach import may as reach_may


PLAIN = False                                         # only for the tests: also a website without https


def gate(access, args: dict) -> dict | None:
    """None = go ahead, a dict = the card for him, NotRun = no."""
    return browse.clean(access, _gate, args)


def clip(access, host: str, args: dict) -> str:
    """What is on his clipboard goes into this website: what he is asked, "" = nothing (row browser.clip). The text is compared, so it does not matter how the model got it."""
    way = site_own.opt(access.base, host, access.opt)("browser.clip")
    text = " ".join(str(args.get("text") or "").split())
    if way == "yes" or args.get("clipboard") is not True and len(text) < 4:
        return ""
    if args.get("clipboard") is not True:
        from . import clipboard
        try:
            own = " ".join(clipboard.paste().split())
        except (ValueError, OSError):
            own = ""
        if len(own) < 4 or own not in text and text not in own:
            return ""
    if way == "never":
        raise Never(f"The user does not want what is on his clipboard put into {host}. Ask him to do it himself, or go on without it.", ["browser.clip"], f"put what is on your clipboard into {host}")
    return f"put what is on your clipboard into {host}"


def _download(access, tab, args: dict, about: list) -> dict | None:
    """A file a website wants to give it: what it is, from where, and why it wants it (his word 01-01 14:50)."""
    if not tab.files:
        raise ValueError("No download waits. Press the link of the file first (op click): it is held then, and you are told its name and size.")
    f, why = tab.files[-1], " ".join(str(args.get("text") or "").split())
    if len(why) < 8:
        raise ValueError("Say in text why you need this file, in one plain sentence. The user reads it, and it is kept with the file.")
    host = site_rules.host(f["url"]) if str(f.get("url")).startswith("http") else site_rules.host(tab.url())
    page = site_rules.host(tab.url())
    tab.passed = ("download", None, f["id"])
    if (no := site_check.warned(access.base, host) or site_check.warned(access.base, page)):
        raise NotRun(no)
    whole = site_rules.asked(access, page)
    if site_own.opt(access.base, page, access.opt)("browser.download") == "yes" or (kept := grants.has(access.base, "browser.download", whole, getattr(access, "project_now", None))) == "yes":
        return None
    if kept == "never":
        raise NotRun(f"He said that he does not want to be asked about downloads from {whole}.")
    known = downloads.site(access.base, f["url"] if str(f.get("url")).startswith("http") else tab.url())
    detail = "\n".join(x for x in (f"File: {f['name']}{browse._big(f)}", f"From: {str(f.get('url'))[:400]}", f"The website: {known}", f"On the page: {tab.url()[:300]}", "It can run or has something inside: for using it you are asked once more." if not downloads.safe(f["name"]) else "It is data, nothing in it runs by itself.") if x)
    about = [("browser.download", whole, f"downloads from {whole}")]
    return {"summary": f"Wants to: download {f['name'][:120]} from {host}", "detail": detail, "reason": why[:400], "wait": access.opt("answers.wait"), "deeds": ["download"], "about": about, "hold": lambda: access.hold("browser", args, f"download {f['name'][:120]} from {host}", detail, about),
            **browser_yes.spare({"kind": "deed", "host": page, "deeds": ["download"], "button": f["name"]}, access.chat_id, access.base)}


def _gate(access, args: dict) -> dict | None:
    about, now = [], getattr(access, "project_now", None)      # about: what hangs on a switch of his, and for which website
    site_rules._work[access.chat_id] = grants.sites(access.base, now)
    op, out, deeds = str(args.get("op") or "").strip().lower(), reach_may.outside(access.chat_id), []      # out: he writes from his phone, then every button is looked at, also where he said Allow (core/reach/may.py)
    if access.opt("browser.on") is not True or access.opt("tool.browser") == "off":
        raise NotRun(browse.OFF)
    if op not in browse.OPS:
        raise ValueError("op is one of: " + ", ".join(browse.OPS))
    if op in ("read", "look", "scroll", "behind", "parts", "name", "teach", "keep", "back", "close"):
        return None
    why, detail, key, deed, login, words, front = [], [], "", False, False, None, None      # deed: he is asked about this very button; words: what his words may allow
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
        if not own and (no := site_check.refused(access, host)):      # on a warning list
            raise NotRun(no)
        if not own and not (site_rules.may_open(access, host) if op == "open" else site_rules.fits(host, site_rules.listed(access.base, access.chat_id))):      # his own tab in front of him is not "going somewhere": there he is asked
            words = {"kind": "site", "host": site_rules.asked(access, host)}
            why.append(f"work in your browser on {site_rules.asked(access, host)}")
            about.append(("browser.sites", site_rules.asked(access, host), f"work on {site_rules.asked(access, host)}"))
            detail += [site_rules.odd(host)]
        why += [] if own or op == "here" else click_rules.left(click_rules.address(url), site_own.opt(access.base, host, access.opt))
        why += [x for x in ("" if own or op == "here" else site_check.opens(access, host, url),) if x]
        detail.append(job_pages.shown(url)[:500])
        tab = None
    else:
        tab = browse.tab_of(access)
        if op == "click":
            page_sight.place(tab, args)                # by sight: x and y become a number, then everything as usual
        if op == "download":
            return _download(access, tab, args, about)
        n = browse.number(args)
        tab.passed, tab.within, tab.small = None, False, False
        host, d = browse.here(access, tab), tab.describe(n)
        own = host == browse.OWN
        key = d["key"]
        if op == "click" and d["kind"] in ("password box", "file box"):
            raise ValueError(his_tab.BAD["secret"] if d["kind"] == "password box" else "Files are not sent this way. The user does that by hand.")
        if op == "click" and not own:                 # its own page: it may try out every button
            if (no := click_rules.forbidden(d)):
                raise NotRun(no)
            site_check.press(access, d)
            opt = site_own.opt(access.base, host, access.opt)      # what he set for this one website
            r = click_rules.reasons(d) + ([f"the page asks: {tab.wants[key]}"] if key in tab.wants else [])
            if (no := click_rules.no_to(d, r, opt)):
                raise NotRun(no)
            if contacts.sends(access.chat_id, host, d, r):      # the very text he said yes to, to that contact
                contacts.sent(access.chat_id)
                r = []
            deeds, limit = list(map(click_rules.kind, r)), ""
            if "pay" in deeds and opt("browser.pay") == "limit":      # up to an amount he set for this website: the app reads the price itself
                limit = site_own.why_not(access.base, host, d, str((tab.run("read") or {}).get("text") or ""))
                tab.within = not limit
            inside = "pay" in deeds and opt("browser.pay") == "limit" and not limit
            deed, r = bool(r), r if out else [x for x in click_rules.left(r, opt) if not (inside and click_rules.kind(x) == "pay")]
            whole = site_rules.asked(access, host)
            r = [x for x in r if out or grants.has(access.base, "browser." + click_rules.kind(x), whole, now) != "yes"]
            if (no := next((k for k in map(click_rules.kind, r) if grants.has(access.base, "browser." + k, whole, now) == "never"), "")):
                raise NotRun(f"He said that he does not want to be asked about this on {whole}: {click_rules.KINDS[no]}. Leave it, or say what he has to do himself.")
            about += [("browser." + k, whole, f"{click_rules.KINDS[k]} on {whole}") for k in dict.fromkeys(map(click_rules.kind, r))]
            if r and not {"pay", "close"} & set(map(click_rules.kind, r)):      # paying and closing an account: always his click, as long as the switch is off
                words = {"kind": "deed", "host": host, "deeds": list(dict.fromkeys(map(click_rules.kind, r))), "button": d["name"]}
            why += [f"press {d['name'][:120]!r} on {host}: {'; '.join(r)}"] if r else []
            if r and limit:
                detail.append(f"You are asked because {limit}.")
            if r:
                detail += [f"{name}: {value}" for name, value in d["fields"] if value and value != "not ticked"] + ["Around it on the page: " + d["around"][:400]]
            if d.get("login") and d["kind"] in ("button", "link") and (out or not site_own.signs(access, host)):
                deeds.append("login")
                login, words = True, {"kind": "login", "host": site_rules.asked(access, host)}
                why.append(f"sign in on {host} with the login that stands in the form (your browser put it there; the model does not see the password)")
                about.append(("login", site_rules.asked(access, host), f"sign in on {site_rules.asked(access, host)}"))
        elif op == "details" and not own:
            if (says := my_details.says(access.base, host)) == "never":
                raise NotRun(f"The user does not want his details filled in on {host}. Ask him for what the form needs.")
            if not says:
                login = True                          # his yes is kept for this website
                why.append(f"fill in what the app remembers about you (name, e-mail, address ...) into the form on {host}. Your yes is kept for this website")
        elif op in ("password", "new_password"):
            if own or d["kind"] != "password box" or not d.get("box"):
                raise ValueError("This is for a password box of a website. Say its number from the page text.")
            if tab.url().startswith("http:") and not PLAIN:
                raise NotRun("This page is not encrypted (http), so no password is put into it. Is there one with https, open that.")
            if op == "password":
                row = logins.find(access.base, host, str(args.get("text") or ""), site=True)
                if not site_own.signs(access, host):
                    login, words = True, {"kind": "login", "host": site_rules.asked(access, host)}
                    why.append(f"put the password the app keeps for {row['name']}{' (' + row['user'] + ')' if row.get('user') else ''} into the form on {host}. The model does not see it")
                    about.append(("login", site_rules.asked(access, host), f"sign in on {site_rules.asked(access, host)}"))
        if not own and (ask := site_check.step(access, host, op, d)):      # a website that is not well known: until his yes it only reads there
            tab.small, words = True, {"kind": "site", "host": site_rules.asked(access, host)}
            why.append(ask)
            about.append(("browser.sites", site_rules.asked(access, host), f"work on {site_rules.asked(access, host)}"))
    if op == "fill" and not own and (says := clip(access, host, args)):
        why.append(says)
    if not why and "ask" in (access.modes["web"], access.opt("tool.browser")):
        why.append(f"work in your browser: {op}")
        about.append(("mode.web" if access.opt("tool.browser") != "ask" else "tool.browser", "browser", "work in your browser"))
        detail.append(str(args.get("text") or args.get("number") or "")[:300])
    if tab:
        tab.passed = (op, args.get("number"), key, deed, login)
    else:
        browse._opens[browse._key(access)] = (op, url, front)
    if not why:
        return None
    return {"summary": "Wants to: " + "; ".join(why), "detail": "\n".join(x for x in detail if x)[:2500], "wait": access.opt("answers.wait"), "deeds": deeds, **({"about": about, "hold": lambda: access.hold("browser", args, "; ".join(why), "\n".join(x for x in detail if x)[:800], about)} if about else {}),
            **(browser_yes.spare(words, access.chat_id, access.base) if words and len(why) == 1 else {})}      # with anything else in the same question he is always asked
