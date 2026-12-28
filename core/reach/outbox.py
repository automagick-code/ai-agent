"""What goes to his phone without a question of his: the result of a timed job, a word from the model (tool "phone"), an answer that could not be sent because the internet was gone. It is written down first, so nothing is lost by a restart; in the quiet time it waits."""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from pathlib import Path

from . import kept, way

log = logging.getLogger("reach")
KEEP, MOST = 3 * 86400, 100                           # seconds a message waits at most; messages
_lock, _sent = threading.Lock(), []


def quiet(opt, now: datetime | None = None) -> bool:
    """Between the two times he set; also over midnight."""
    try:
        a, b = (datetime.strptime(str(opt(k)).strip(), "%H:%M").time() for k in ("phone.quiet_from", "phone.quiet_to"))
    except ValueError:
        return False                                  # one of them is empty: no quiet time
    t = (now or datetime.now()).time()
    return a <= t < b if a < b else t >= a or t < b if a != b else False


def put(base, text: str, title: str = "", file: str = "", to: str = "", now: bool = False) -> None:
    """to: a way, "" = the one he chose. now: an answer he waits for, so no quiet time."""
    row = {"id": time.time_ns(), "at": time.time(), "text": str(text)[:60_000], "title": title[:80], "file": str(file), "to": to, "now": now, "tries": 0}
    kept.state(base).change(lambda d: {"outbox": [*d["outbox"], row][-MOST:]})


def waiting(base) -> int:
    return len(kept.state(base).load()["outbox"])


def many(most: int) -> bool:
    """Too many in this hour? A job that runs in circles must not ring his phone all night."""
    with _lock:
        _sent[:] = [t for t in _sent if t > time.time() - 3600]
        if len(_sent) >= most:
            return True
        _sent.append(time.time())
        return False


def _drop(base, number: int) -> None:
    kept.state(base).change(lambda d: {"outbox": [r for r in d["outbox"] if r["id"] != number]})


def _text(row: dict) -> str:
    late = f"(From {datetime.fromtimestamp(row['at']):%a %H:%M}, it could not be sent earlier.)\n" if time.time() - row["at"] > 900 else ""
    return late + row["text"]


def usual(base) -> str:
    """The connection the results of jobs go to: the one he chose, else the first that is on."""
    now = kept.config(base).load()
    on = [i for i, r in now["ways"].items() if isinstance(r, dict) and r.get("on") is True]
    return now["first"] if now["first"] in on else on[0] if on else ""


def pump(base, ways: dict, opt=None) -> None:
    """Sends what can go. opt: as it comes, the settings of the connection it goes to. ways: {id: way.Way} that are connected and know him."""
    first = kept.config(base).load()["first"]
    main = first if first in ways else next(iter(ways), "")
    for row in kept.state(base).load()["outbox"]:
        if time.time() - row["at"] > KEEP:
            log.warning("a message for the phone was older than three days and was dropped")
            _drop(base, row["id"])
            continue
        to = row["to"] or main
        w = ways.get(to)
        if not w or not row["now"] and quiet(opt or kept.opt(base, to)):
            continue
        try:
            if row["file"]:
                w.file(Path(row["file"]).name, Path(row["file"]).read_bytes(), row["text"])
            else:
                w.say(_text(row))
        except (OSError, way.Later, way.Wrong) as exc:
            if row["file"] and not Path(row["file"]).is_file():
                _drop(base, row["id"])
                continue
            log.info("the phone could not be reached: %s", exc)
            return                                    # the next round tries again, in the same order
        except ValueError as exc:                     # too big for this way: it will never go
            _drop(base, row["id"])
            put(base, f"{row['text']}\n(The file {Path(row['file']).name} could not be sent: {exc})".strip(), to=row["to"], now=row["now"])
            continue
        _drop(base, row["id"])
