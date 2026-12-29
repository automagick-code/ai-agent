"""LISTS OF GOOD AND BAD WEBSITES, kept on this PC (his word 12-28 22:02): how well known a website is, and whether it stands on a warning list. Nothing is fetched before his first click; from then on by itself: warning lists each day, the ranking each month.
config/site_lists.json: {auto, off: [ids], own: [{id, name, url, kind}], got: {id: {at, n, mb, tag, tried, error}}}. The lists themselves: cache/site_lists/ID.bin, eight bytes for each website (a fingerprint of its name) in order, so a look takes no time and a million need 12 MB.
A new list takes the place of the old one only when it is whole. What follows from a look: site_check.py. Where the lists come from: site_feeds.py. Fetching: site_update.py."""
from __future__ import annotations

import hashlib
import re
import struct
import threading
import time
from array import array
from bisect import bisect_left
from pathlib import Path
from typing import NamedTuple

from . import site_feeds as feeds_, site_rules
from .store import JsonStore

EMPTY = {"auto": False, "off": [], "own": [], "got": {}}
MAGIC = b"SYL1"
_lock, _state, _loaded = threading.RLock(), {}, {}    # base -> (stamp of the file, its values); path -> (stamp, names, ranks)


class Found(NamedTuple):
    rank: int = 0                                     # 0 = not in the ranking
    bad: tuple = ()                                   # the names of the lists it stands on
    ads: tuple = ()
    good: tuple = ()
    ranked: bool = False                              # is there anything that says who is well known?


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_lists.json", EMPTY)


def _stamp(path: Path):
    try:
        s = path.stat()
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def state(base) -> dict:
    path = Path(base) / "config" / "site_lists.json"
    stamp, kept = _stamp(path), _state.get(str(base))
    if not kept or kept[0] != stamp:
        d = _store(base).load() if stamp else dict(EMPTY)
        kept = _state[str(base)] = (stamp, {k: d[k] if isinstance(d.get(k), type(v)) else v for k, v in EMPTY.items()})
    return kept[1]


def change(base, work) -> None:
    _store(base).change(work)
    _state.pop(str(base), None)


def feeds(base) -> list[dict]:
    return [*feeds_.FEEDS, *({"about": "A list you added.", "home": "", "license": "", "mb": 0, "days": 1, "least": 1, **o, "urls": [o["url"]], "own": True} for o in state(base)["own"])]


# ---------- on this PC ----------
def path_of(base, id_: str) -> Path:
    return Path(base) / "cache" / "site_lists" / f"{id_}.bin"


def _print(name: str) -> int:
    return int.from_bytes(hashlib.blake2b(name.encode(), digest_size=8).digest(), "little")


def write(base, id_: str, names: list[str], ranked: bool) -> None:
    rows = sorted({_print(n) << 20 | i for i, n in enumerate(names, 1)}) if ranked else sorted({_print(n) for n in names})
    body = array("Q", (r >> 20 for r in rows) if ranked else rows).tobytes() + (array("I", (r & 0xFFFFF for r in rows)).tobytes() if ranked else b"")
    path = path_of(base, id_)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(MAGIC + struct.pack("<I?", len(rows), ranked) + hashlib.blake2b(body, digest_size=8).digest() + body)
    for n in range(20):
        try:
            temp.replace(path)
            break
        except PermissionError:                       # Windows, while somebody reads the old one
            if n == 19:
                raise
            time.sleep(.05)
    _loaded.pop(str(path), None)


def _read(path: Path) -> tuple[array, array]:
    """A file that is not whole counts as not there."""
    names, ranks = array("Q"), array("I")
    try:
        data = path.read_bytes()
        count, ranked = struct.unpack("<I?", data[4:9])
        body = data[17:]
        if data[:4] == MAGIC and len(body) == count * (12 if ranked else 8) and hashlib.blake2b(body, digest_size=8).digest() == data[9:17]:
            names.frombytes(body[:count * 8])
            ranks.frombytes(body[count * 8:])
    except (OSError, struct.error):
        pass
    return names, ranks


def names_of(base, id_: str) -> tuple[array, array]:
    path = path_of(base, id_)
    stamp, kept = _stamp(path), _loaded.get(str(path))
    if kept and kept[0] == stamp:
        return kept[1], kept[2]
    with _lock:
        got = _read(path) if stamp else (array("Q"), array("I"))
        _loaded[str(path)] = (stamp, *got)
    return got


def _at(names: array, print_: int) -> int:
    i = bisect_left(names, print_)
    return i if i < len(names) and names[i] == print_ else -1


def look(base, host: str) -> Found:
    """The website itself, then each name above it up to the website as a whole: a.b.evil.com, b.evil.com, evil.com. Never above that: github.io says nothing about ann.github.io."""
    host, top = site_rules.entry(host), site_rules.whole(host)
    parts, up = host.split("."), max(0, host.count(".") - top.count("."))
    prints = [_print(".".join(parts[n:])) for n in range(up + 1)]
    rank, on, ranked, off = 0, {"bad": [], "ads": [], "good": []}, False, state(base)["off"]
    for f in feeds(base):
        if f["id"] in off:
            continue
        names, ranks = names_of(base, f["id"])
        ranked = ranked or bool(len(names)) and f["kind"] in ("rank", "good")
        at = next((i for p in prints if (i := _at(names, p)) >= 0), -1)
        if at >= 0 and f["kind"] == "rank":
            rank = ranks[at]
        elif at >= 0:
            on[f["kind"]].append(f["name"])
    return Found(rank, tuple(on["bad"]), tuple(on["ads"]), tuple(on["good"]), ranked)


# ---------- what he sets ----------
def switch(base, id_: str, on: bool) -> None:
    if id_ not in {f["id"] for f in feeds(base)}:
        raise ValueError("There is no such list.")
    change(base, lambda d: {"off": [x for x in d["off"] if x != id_] + ([] if on else [id_])})


def add(base, name: str, url: str, kind: str) -> dict:
    url, name = str(url or "").strip(), " ".join(str(name or "").split())[:40]
    if kind not in ("bad", "ads", "good"):
        raise ValueError("Say what kind of list it is.")
    if not re.fullmatch(r"https://[^\s/@]+/\S*", url) or len(url) > 500:
        raise ValueError("Type the address of the list. It begins with https://")
    if url in {u for f in feeds(base) for u in f["urls"]}:
        raise ValueError("This list is there already.")
    if len(state(base)["own"]) >= 20:
        raise ValueError("Twenty lists of your own are the most.")
    row = {"id": "own" + hashlib.blake2b(url.encode(), digest_size=5).hexdigest(), "name": name or url.split("/")[2], "url": url, "kind": kind}
    change(base, lambda d: {"own": [*d["own"], row]})
    return next(f for f in feeds(base) if f["id"] == row["id"])


def drop(base, id_: str) -> None:
    """One of his own lists goes."""
    if id_ not in {o["id"] for o in state(base)["own"]}:
        raise ValueError("There is no such list.")
    path_of(base, id_).unlink(missing_ok=True)
    change(base, lambda d: {"own": [o for o in d["own"] if o["id"] != id_], "off": [x for x in d["off"] if x != id_], "got": {k: v for k, v in d["got"].items() if k != id_}})
