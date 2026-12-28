"""The short orders that begin with /. The app does them itself, without the model."""
from __future__ import annotations

import re
import time

from .. import appdb, flows, timers
from . import outbox, talk

HELP = """Just write what is to be done, as in the chat on the PC.
/status  what it is doing now
/stop  stop the work
/new  begin a new chat
/jobs  your timed jobs and job flows; /jobs 2 or /jobs NAME starts one"""


def _ago(seconds: float) -> str:
    return f"{int(seconds)} seconds" if seconds < 90 else f"{int(seconds / 60)} minutes"


def status(line) -> str:
    base, st, out = line.app.base, line.app.server.status(), []
    out.append(f"Working on: {line.what} (for {_ago(time.time() - line.since)}). {line.doing}".strip() if line.what else "Not working on anything of yours.")
    if n := line.queue.qsize():
        out.append(f"{n} more message{'s' if n > 1 else ''} in line.")
    if n := len(line.asks):
        out.append(f"{n} question{'s' if n > 1 else ''} waiting for your answer.")
    out.append(f"Model: {st.get('label') or 'loaded'}." if st.get("state") == "ready" else "No model is loaded right now; one is loaded when you write.")
    coming = [e for e in timers.rows(base) if e.get("on", True)]
    out.append(f"Next timed job: {coming[0]['what'][:80]}, {time.strftime('%a %H:%M', time.localtime(coming[0]['next']))}." if coming else "No timed jobs.")
    if outbox.quiet(line.opt()):
        out.append("It is your quiet time: results of timed jobs wait until it is over.")
    return "\n".join(out)


def _flows(base) -> list[dict]:
    appdb.open_db(base)
    return flows.listing(base)


def jobs(line, which: str) -> str:
    base = line.app.base
    rows, ways = timers.rows(base), _flows(base)
    if not which:
        out = ["Timed jobs:"] + [timers.line(e)[:300] for e in rows] if rows else ["No timed jobs."]
        out += ["", "Job flows:"] + [f["name"] for f in ways] if ways else ["No job flows."]
        return "\n".join(out + (["", "Start one: /jobs and its number or name."] if rows or ways else []))
    if line.opt()("phone.only_talk") is True:
        return "This connection is only for messages, so nothing is started from here. You can change that at the PC, under Security, Trusted connections."
    plain = lambda t: " ".join(re.findall(r"\w+", str(t).lower()))      # noqa: E731
    want = plain(which)
    if hit := next((e for e in rows if str(e["id"]) == want), None) or next((e for e in rows if plain(e["what"]) == want), None):
        timers.change(base, hit["id"], now_=True, phone=True)
        return f"Started: {hit['what'][:120]}. You get the result here."
    fits = [f for f in ways if plain(f["name"]) == want] or [f for f in ways if want and want in plain(f["name"])]
    if len(fits) != 1:
        return "Several job flows fit: " + ", ".join(f["name"] for f in fits) if fits else f"There is no timed job or job flow \"{which[:60]}\". /jobs shows them."
    line.add(f"Do the job flow {fits[0]['name']}.")
    return f"Started: the job flow {fits[0]['name']}."


def do(line, text: str) -> str:
    """The answer to an order."""
    word, _, rest = text.strip().partition(" ")
    word = word.lower().partition("@")[0]             # /stop@name_of_the_bot
    if word == "/stop":
        return line.halt()
    if word == "/status":
        return status(line)
    if word == "/new":
        line.halt()
        talk.new(line.keep)
        return "A new chat. What is to be done?" if not rest.strip() else (line.add(rest.strip()) or "A new chat. I begin.")
    if word == "/jobs":
        return jobs(line, rest.strip())
    return HELP if word in ("/help", "/start") else f"I do not know {word[:30]}.\n{HELP}"
