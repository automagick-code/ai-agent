"""On which websites the agent may work in his browser: the exact name or a part of it (mail.example.com fits example.com), never a look-alike.

A list for each job (chat) in config/browser_sites.json; a website comes on it only by his yes in that chat. And his own list for all chats (config/browser_rules.json): use, login (use it and sign in) or never. Reading and searching the web are not touched by this list."""
from __future__ import annotations

import ipaddress
import json
import threading
import urllib.parse
from pathlib import Path

LOCAL = (".localhost", ".local", ".lan", ".home", ".internal", ".home.arpa", ".corp", ".intranet", ".fritz.box")
# many people have a website of their own under these names: a yes to one of them is no yes to all
SHARED = {"github.io", "gitlab.io", "pages.dev", "workers.dev", "netlify.app", "vercel.app", "web.app", "firebaseapp.com", "herokuapp.com", "onrender.com", "blogspot.com",
          "wordpress.com", "tumblr.com", "weebly.com", "wixsite.com", "neocities.org", "glitch.me", "replit.app", "repl.co", "surge.sh", "azurewebsites.net", "cloudfront.net", "amazonaws.com", "myshopify.com", "ngrok.io", "ngrok-free.app", "duckdns.org"}
SECOND = {"co", "com", "org", "net", "ac", "gov", "edu", "or", "ne", "go"}         # co.uk, com.br: endings, not websites
MOST = 200
_lock = threading.RLock()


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
    return clean(name)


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
    return any(name == one or (not _narrow(one) and name.endswith("." + one)) for one in listed)


def entry(name: str) -> str:
    """What goes on the list for a website he said yes to."""
    return name[4:] if name.startswith("www.") and "." in name[4:] else name


def odd(name: str) -> str:
    """A warning for the card: letters of other alphabets can look like the usual ones."""
    if "xn--" not in name:
        return ""
    try:
        shown = name.encode("ascii").decode("idna")
    except UnicodeError:
        shown = name
    return f"CAREFUL: this name has unusual letters in it ({shown}). It may only look like a website you know."


def _file(base) -> Path:
    return Path(base) / "config" / "browser_sites.json"


def load(base) -> dict:
    try:
        data = json.loads(_file(base).read_text(encoding="utf-8"))
        return {str(k): [str(x) for x in v] for k, v in data.items() if isinstance(v, list)}
    except (OSError, ValueError, AttributeError):
        return {}


def _save(base, data: dict) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def allow(base, chat: str, name: str) -> None:
    with _lock:
        data = load(base)
        rows = data.pop(chat, [])
        data[chat] = rows if name in rows else [*rows, name]
        _save(base, dict(list(data.items())[-MOST:]))


def remove(base, chat: str, name: str) -> None:
    with _lock:
        data = load(base)
        data[chat] = [x for x in data.get(chat, []) if x != name]
        _save(base, {k: v for k, v in data.items() if v})


def listed(base, chat: str) -> list[str]:
    """The websites of this job, with those he allowed for all."""
    own = rules(base)
    return [x for x in load(base).get(chat, []) if " " not in x] + [name for name, what in own.items() if what in ("use", "login")]


# ---------- his own list, for all chats ----------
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
    return f"login {name}" in load(base).get(chat, []) or fits(name, [one for one, what in rules(base).items() if what == "login"])
