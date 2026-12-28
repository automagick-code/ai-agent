"""The services under "Models on the internet": each can be renamed, moved to another address, removed and added again, also the ready ones (his wish, 12-27). Kept in config/outside.json: "own" (his addresses), "fixed" (what he changed at a ready one, or that it is gone).
One rule stands above all of it: A KEY NEVER GOES TO ANOTHER ADDRESS. A new address begins without a key and switched off."""
from __future__ import annotations

import urllib.parse

from . import outside, outside_keys

OPS = ("add", "edit", "drop", "back")


def ready(d: dict) -> list[dict]:
    """The ready ones as they stand now, without those he removed."""
    out = []
    for id_, (name, url) in outside.FIXED.items():
        his = outside._dict(outside._dict(d.get("fixed")).get(id_))
        if his.get("gone") is not True:
            out.append({"id": id_, "kind": id_, "name": str(his.get("name") or name), "url": str(his.get("url") or url)})
    return out


def missing(base) -> list[dict]:
    """The ready ones he can add again."""
    there = {s["id"] for s in outside.load(base)["services"]}
    return [{"id": k, "name": n} for k, (n, _u) in outside.FIXED.items() if k not in there]


def _name(text, usual: str) -> str:
    return " ".join(str(text or "").split())[:40] or usual


def change(base, b: dict) -> None:
    store, now, op, id_ = outside._store(base), outside.load(base), b["op"], str(b.get("service") or "")
    on, fixed = lambda d: outside._dict(d.get("on")), lambda d: outside._dict(d.get("fixed"))      # noqa: E731
    s = next((s for s in now["services"] if s["id"] == id_), None)
    if op == "add":
        url, ids = outside._address(b.get("url")), {s["id"] for s in now["services"]}
        if len(ids - set(outside.FIXED)) >= outside.MOST_OWN:
            raise ValueError(f"At most {outside.MOST_OWN} addresses of your own.")
        id_ = next(f"own-{n}" for n in range(1, 99) if f"own-{n}" not in ids)
        outside_keys.remove(base, id_)                # a new address never gets the key of an old one
        store.change(lambda d: {"on": {**on(d), id_: False}, "own": [*(d.get("own") or []), {"id": id_, "name": _name(b.get("name"), urllib.parse.urlsplit(url).hostname), "url": url}]})
    elif op == "back" and id_ in outside.FIXED and not s:
        outside_keys.remove(base, id_)
        store.change(lambda d: {"on": {**on(d), id_: False}, "fixed": {k: v for k, v in fixed(d).items() if k != id_}})
    elif op == "edit" and s:
        url = outside._address(b["url"]) if "url" in b else s["url"]
        new, moved = {"name": _name(b.get("name"), s["name"]), "url": url}, url != s["url"]
        if moved:                                     # the key first: at no moment does it stand beside the new address
            outside_keys.remove(base, id_)
        store.change(lambda d: {**({"on": {**on(d), id_: False}} if moved else {}),
                                **({"fixed": {**fixed(d), id_: new}} if id_ in outside.FIXED else {"own": [{**x, **new} if x.get("id") == id_ else x for x in d.get("own") or []]})})
    elif op == "drop" and s:
        outside_keys.remove(base, id_)
        store.change(lambda d: {"own": [x for x in d.get("own") or [] if x.get("id") != id_], "on": {k: v for k, v in on(d).items() if k != id_}, "fixed": {**fixed(d), **({id_: {"gone": True}} if id_ in outside.FIXED else {})},
                                "roles": {k: {**outside._dict(r), "line": [x for x in outside._dict(r).get("line") or [] if x.get("service") != id_]} for k, r in outside._dict(d.get("roles")).items()}})
    else:
        raise ValueError("That can not be changed.")
