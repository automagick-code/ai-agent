"""On which websites the agent may work in his browser: the exact name or a part of it (mail.example.com fits example.com), never a look-alike.

ONE list for all chats (his word, 12-26 16:03: "websites that the app can access and not", none for each job), in config/browser_rules.json: use, login (use it and sign in) or never. His yes in a chat puts a website on it, the page Computer use, Browser shows and changes it.
Reading and searching the web are not touched by this list."""
from __future__ import annotations

import ipaddress
import json
import re
import threading
import urllib.parse
from pathlib import Path

LOCAL = (".localhost", ".local", ".lan", ".home", ".internal", ".home.arpa", ".corp", ".intranet", ".fritz.box")
# many people have a website of their own under these names: a yes to one of them is no yes to all
SHARED = {"github.io", "gitlab.io", "pages.dev", "workers.dev", "netlify.app", "vercel.app", "web.app", "firebaseapp.com", "herokuapp.com", "onrender.com", "blogspot.com",
          "wordpress.com", "tumblr.com", "weebly.com", "wixsite.com", "neocities.org", "glitch.me", "replit.app", "repl.co", "surge.sh", "azurewebsites.net", "cloudfront.net", "amazonaws.com", "myshopify.com", "ngrok.io", "ngrok-free.app", "duckdns.org",
          "sharepoint.com", "atlassian.net", "zendesk.com", "notion.site", "substack.com", "carrd.co", "itch.io", "myportfolio.com", "square.site", "webflow.io", "framer.app"}
# pages that anybody can make, under the name of a big website: only a yes to exactly this one counts
APART = {"sites.google.com", "script.google.com", "storage.googleapis.com", "sites.google.cn"}
SECOND = {"co", "com", "org", "net", "ac", "gov", "edu", "or", "ne", "go"}         # co.uk, com.br: endings, not websites
_lock = threading.RLock()


class Name(str):
    """A website that still knows on which page of it we are: compared, kept and shown it is its name alone. path: small letters, "sch/i.html"."""
    path = ""


LANGUAGE = re.compile(r"[a-z]{2}(?:[-_][a-z]{2})?")


def area(name: str) -> str:
    """The part of the website a page lies in, "sch" of ebay.com/sch/i.html, "" = none. Not the single page: a long name or a number is one product, no part."""
    bits = [b for b in getattr(name, "path", "").split("/") if b]
    n = 2 if len(bits) > 1 and LANGUAGE.fullmatch(bits[0]) else 1
    return "/".join(bits[:n]) if bits and all(len(b) <= 30 and not re.search(r"\d{4}", b) and b.count("-") < 3 for b in bits[:n]) else ""


def place(text: str) -> str:
    """What a setting is kept under: ebay.com, search.ebay.com or ebay.com/sch."""
    text = str(text or "").strip()
    name = typed(text)
    path = "" if "://" in text else name.path         # a whole address he pasted means the website
    return entry(name) + (f"/{path}" if path else "")


def main(name: str) -> str:
    """The website a place belongs to: ebay.com for search.ebay.com and for ebay.com/sch."""
    return whole(entry(str(name).split("/")[0]))


def chain(names, host: str) -> list[str]:
    """Those of these places that count for a page, the widest first: ebay.com, search.ebay.com, search.ebay.com/sch."""
    path, own = getattr(host, "path", ""), entry(str(host))
    def counts(n: str) -> bool:
        name, _, part = n.partition("/")
        return (name == own or fits(str(host), [name])) and (not part or path == part or path.startswith(part + "/"))
    return sorted((n for n in names if counts(n)), key=lambda n: (len(n.split("/")[0]), len(n)))


def host(url: str) -> str:
    """The website of an address, as the browser writes it. ValueError when the browser may not go there at all."""
    text = str(url or "").strip()
    if any(ord(c) < 33 for c in text) or "\\" in text:
        raise ValueError("That is not a web address.")
    try:
        parts = urllib.parse.urlsplit(text)
        name, _port = parts.hostname or "", parts.port
    except ValueError:
        raise ValueError("That is not a web address.") from None
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("Only http and https pages can be opened in this browser.")
    if "@" in parts.netloc:
        raise ValueError("An address with a name before an @ hides where it really goes. It is not opened.")
    out, path = Name(clean(name)), parts.path.lower().strip("/")
    out.path = "" if ".." in path or "%" in path else path[:200]
    return out


def clean(name: str) -> str:
    """A website's name in one way of writing."""
    name = str(name or "").strip().lower().rstrip(".")
    try:
        name = name.encode("idna").decode("ascii") if not name.isascii() else name
    except UnicodeError:
        raise ValueError("That is not a website's name.") from None
    try:
        ipaddress.ip_address(name.strip("[]"))
        numbers = True
    except ValueError:
        numbers = not name or name.rsplit(".", 1)[-1].isdigit() or name.rsplit(".", 1)[-1].startswith("0x")
    if numbers:
        raise ValueError("Only websites with a name can be opened, no number addresses.")
    if "." not in name or ("." + name).endswith(LOCAL):
        raise ValueError("That address is on this computer or your network, so it is blocked.")
    if any(not part or len(part) > 63 or not all(c.isalnum() or c in "-_" for c in part) for part in name.split(".")):
        raise ValueError("That is not a website's name.")
    return name


def typed(text: str) -> str:
    """What he types on the page: a name or a whole address."""
    text = str(text or "").strip()
    return host(text if "://" in text else "https://" + text)


def _narrow(name: str) -> bool:
    parts = name.split(".")
    return name in SHARED or (len(parts) == 2 and parts[0] in SECOND and len(parts[1]) == 2)


def fits(name: str, listed) -> bool:
    return any(name == one or (not _narrow(one) and name not in APART and name.endswith("." + one)) for one in listed)


def entry(name: str) -> str:
    """What goes on the list for a website he said yes to."""
    return name[4:] if name.startswith("www.") and "." in name[4:] else name


def whole(name: str) -> str:
    """The website as a whole (his word 12-28 00:38: "approve by top level domain ... ebay.com"): signin.ebay.com and pages.ebay.co.uk give ebay.com and ebay.co.uk. Under a name that many people share it stays one step narrower."""
    if name in APART:
        return name
    parts = name.split(".")
    for n in range(2, len(parts)):
        if not _narrow(".".join(parts[-n:])):
            return ".".join(parts[-n:])
    return name


def asked(access, name: str) -> str:
    """What his yes in a chat puts on the list: the whole website, or only this part of it (browser.whole)."""
    return whole(name) if access.opt("browser.whole") is not False else entry(name)


def free(access) -> bool:
    """His setting: it may go to websites that are not on his list, to all or to some kind of them (site_groups.py; his word 12-28 20:08)."""
    from . import site_groups
    return site_groups.free(access.base, access.opt)


def may_open(access, name: str) -> bool:
    from . import site_check                          # the lists of good and bad websites; his own list comes before them
    if fits(name, _yes(access.chat_id)):
        return True
    return not never(access.base, name) and (fits(name, listed(access.base)) or not odd(name) and site_check.goes(access, name))


def fence(access) -> list | dict:
    """What the extension holds a tab to: his list, or everywhere but where he said never."""
    if not free(access):
        return listed(access.base, access.chat_id)
    own = rules(access.base)
    yes = list(_yes(access.chat_id))
    return {"never": [k for k, v in own.items() if v == "never" and k not in yes], "but": [*(k for k, v in own.items() if v != "never"), *yes]}


def odd(name: str) -> str:
    """A warning for the card: letters of other alphabets can look like the usual ones."""
    if "xn--" not in name:
        return ""
    try:
        shown = name.encode("ascii").decode("idna")
    except UnicodeError:
        shown = name
    return f"CAREFUL: this name has unusual letters in it ({shown}). It may only look like a website you know."


_chat: dict[str, dict[str, str]] = {}                 # chat -> websites he said yes to in it (once): {website: use or login}
_work: dict[str, dict[str, str]] = {}                 # chat -> websites he allowed in its project (core/grants.py); browse_gate.py puts them here


def once(chat: str, name: str) -> None:
    """His yes in a chat counts for this chat. For good: core/grants.py."""
    what, name = ("login", name[6:]) if name.startswith("login ") else ("use", name)
    mine = _chat.setdefault(chat, {})
    if mine.get(entry(name)) != "login":
        mine[entry(name)] = what


def _yes(chat: str) -> dict[str, str]:
    return {**_work.get(chat, {}), **_chat.get(chat, {})} if chat else {}


def allow(base, chat: str, name: str) -> None:
    """For good: a website, or "login " and a website."""
    what, name = ("login", name[6:]) if name.startswith("login ") else ("use", name)
    if what == "login" or rules(base).get(entry(name)) != "login":
        rule(base, name, what)


def listed(base, chat: str = "") -> list[str]:
    """The websites the agent may work on."""
    return [*(name for name, what in rules(base).items() if what in ("use", "login")), *_yes(chat)]


# ---------- the list ----------
WHAT = ("use", "login", "never")


def _rules(base) -> Path:
    return Path(base) / "config" / "browser_rules.json"


def rules(base) -> dict:
    """{website: use, login or never}. A file that can not be read allows nothing, and he is told on the page by the empty list."""
    try:
        return {str(k): v for k, v in json.loads(_rules(base).read_text(encoding="utf-8")).items() if v in WHAT}
    except (OSError, ValueError, AttributeError):
        return {}


def rule(base, name: str, what: str) -> None:
    """what "" takes the website off the list."""
    name = entry(typed(name))
    with _lock:
        data = {k: v for k, v in rules(base).items() if k != name}
        if what in WHAT:
            data[name] = what
        file = _rules(base)
        file.parent.mkdir(parents=True, exist_ok=True)
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=1), encoding="utf-8")
        temp.replace(file)


def never(base, name: str) -> bool:
    """A no counts for all of the website, unless he allowed a part of it by name."""
    own = rules(base)
    return any(what == "never" and (name == one or name.endswith("." + one)) for one, what in own.items()) and own.get(entry(name)) not in ("use", "login")


def may_sign_in(base, chat: str, name: str) -> bool:
    return fits(name, [one for one, what in [*rules(base).items(), *_yes(chat).items()] if what == "login"])
