"""LATER: something must wait, be repeated, or happen when something is so. The model fills in the form, the app reckons the times and says what it wrote down; what he did not say is asked, not made up.
args: thing (his words for it), message (all he wrote)"""
from __future__ import annotations

from datetime import datetime

from ... import clock
from ...ask import N, T, l, o, one
from ...engine import END, Loop, app, model

NAME, WHAT = "later", "Puts something on the clock: once later, again and again, or as soon as something is so"
WHY = "One form for all three; the app checks it and reckons"
FORM = o(kind=one("once", "again", "when"), date={"type": "string", "maxLength": 12}, time={"type": "string", "maxLength": 6}, wait=N, every=one("none", "minutes", "hours", "days", "weeks", "months"), number=N, weekdays=l(one(*clock.DAYS), 7),
         only_if=T, do=one("remind", "work"), what=T, unclear=T)


def read(s):
    now = datetime.now()

    def ok(g) -> str:
        if g.get("unclear"):
            return ""
        return clock.wrong(g, now) or ("" if len(g.get("what") or "") > 2 else "what is empty")
    got = s.ask([f"Now it is {now:%A}, {now:%Y-%m-%d}, {now:%H:%M}.", f"The user writes: \"\"\"{s.args.get('message') or s.args['thing']}\"\"\"", f"This is about: {s.args['thing']}", *(f"Before that he wrote: {b[:300]}" for b in (s.job.d.get("before") or [])[-2:]), *(f"He added: {a}" for a in s.d.get("said", [])), "",
                 "- kind: once = one time later; again = again and again; when = as soon as something is so (a price falls, a file arrives, a page changes).",
                 "- date: YYYY-MM-DD, time: HH:MM (24 hours); \"\" when he does not say it. In the evening = 19:00, in the morning = 09:00, noon = 12:00, tonight = 20:00. - wait: minutes from now when he says \"in ...\" (in 2 hours = 120), else 0.",
                 "- every and number: every 2 weeks = weeks, 2; every day = days, 1; none, 0 when it is once. - weekdays: only when he names days (on workdays = Monday to Friday).",
                 "- only_if: only for \"when\": what must be so, as one complete sentence with names and figures; else \"\".",
                 "- do: remind = he is told, and does it himself: everything outside of this computer (call somebody, put the bins out, take a pill). work = this app does it or looks it up then, on the computer or on the web (the news, a copy of a folder, a price). - what: what he is reminded of, or the whole work as he would write it at that time, without the time words.",
                 "- unclear: a short question to him when he does not say at all when, or how often; else \"\"."], FORM, think=True, ok=ok)
    if got and not got.get("unclear"):
        s.d["entry"] = {k: got.get(k) for k in ("kind", "date", "time", "wait", "every", "number", "weekdays", "only_if", "do", "what")}
        return "ok", str(s.d["entry"])[:200]
    s.d["ask"] = got.get("unclear") or "When exactly? Give me a day and a time, or how often."
    return "he must say it", s.d["ask"]


def asks(s):
    said = s.ask_user(f"{s.d['ask']}" + (f" (question {len(s.d['said']) + 1})" if s.d.get("said") else ""), [], "user")
    s.d.setdefault("said", []).append(said)
    return ("no", said) if said.strip().lower() in ("no", "never mind", "leave it", "stop") else ("he said it", said)


def note(s):
    try:
        e = clock.add(s.job.base, {**s.d["entry"], "chat": s.job.d.get("chat") or ""})
    except ValueError as exc:
        s.d["why"] = str(exc)
        return "full", str(exc)
    s.d["text"] = f"It is on the clock.\n{clock.says(e)}\n\nSay **forget {e['id']}** to drop it, or **what is on the clock** to see all. The app must be running then; if it was not, I do it when it starts."
    return "ok", clock.says(e)


def close(s):
    if s.d.get("text"):
        s.end("done", result=s.d["text"], text=s.d["text"])
    else:
        why = s.d.get("why") or ("you said no" if s.d.get("said") else "I did not understand when")
        s.end("impossible", why=why, text=f"Nothing was put on the clock: {why}.")
    return "ok", s.out["is"]


def table() -> Loop:
    return Loop(NAME, "Later", WHAT, "read", "close", 1, {
        "read": model("When, how often, and what then?", read, {"ok": "note", "he must say it": "asks"}, 3, "close"),
        "asks": app("Asks you when", asks, {"he said it": "read", "no": "close"}, 2, "close", uses="A question to you"),
        "note": app("Reckons the time and writes it down", note, {"ok": "close", "full": "close"}, 1, "close", uses="The app's clock"),
        "close": app("Says what is on the clock", close, {"ok": END}, 1, END),
    })
