"""The clock: what must wait or be repeated. The model only fills in a form (once, again and again, or when something is so); the app reckons the times, keeps the list, and starts the work.
Kept in config/lang/clock.json, so it outlives a restart. While something is on the list the app stays open without a window. What was missed because the PC was off is told, and done once."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import workflows

log = logging.getLogger(__name__)
_lock = threading.RLock()
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
UNITS = {"minutes": 1, "hours": 60, "days": 1440, "weeks": 10080}
SHORTEST, MOST, WATCH = 5, 60, 30                     # minutes between two times; entries; minutes between two looks
LATE = 10                                             # minutes: later than that and he is told that it is late


def _file(base) -> Path:
    return Path(base) / "config" / "lang" / "clock.json"


def _load(base) -> dict:
    try:
        d = json.loads(_file(base).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("rows"), list) else {"rows": [], "news": [], "last": 0}
    except (OSError, ValueError):
        return {"rows": [], "news": [], "last": 0}


def _save(base, d: dict) -> None:
    path = _file(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".new")
    spare.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(spare, path)


# ---------- times: only the app reckons ----------
def _at(day: datetime, hhmm: str) -> datetime:
    h, m = (hhmm or "09:00").split(":")
    return day.replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def _month(day: datetime, n: int) -> datetime:
    """n months later, the 31st becomes the last day there is."""
    y, m = divmod(day.month - 1 + n, 12)
    for d in range(day.day, 27, -1):
        try:
            return day.replace(year=day.year + y, month=m + 1, day=d)
        except ValueError:
            continue
    return day.replace(year=day.year + y, month=m + 1, day=min(day.day, 28))


def wrong(e: dict, now: datetime) -> str:
    """What is missing or can not be in this form; "" = it can be kept."""
    for k, form in (("time", "%H:%M"), ("date", "%Y-%m-%d")):
        if e.get(k):
            try:
                datetime.strptime(e[k], form)
            except ValueError:
                return f"{k} must look like {'09:30' if k == 'time' else '2027-01-31'}, not {e[k]!r}"
    if e["kind"] == "once":
        if e.get("wait"):
            return ""
        if not e.get("date") and not e.get("time"):
            return "when? date, time or wait must be filled in"
        when = first(e, now)
        return f"{when:%Y-%m-%d %H:%M} is over already, now it is {now:%Y-%m-%d %H:%M}" if when <= now else ""
    if e["kind"] == "again" and (e.get("every") or "none") == "none" and not e.get("weekdays"):
        return "how often? every or weekdays must be filled in"
    if e["kind"] == "when" and len(e.get("only_if") or "") < 4:
        return "only_if says what must be so"
    return ""


def first(e: dict, now: datetime) -> datetime:
    if e["kind"] == "when":
        return now + timedelta(minutes=1)
    if e["kind"] == "once":
        if e.get("wait"):
            return now + timedelta(minutes=int(e["wait"]))
        day = datetime.strptime(e["date"], "%Y-%m-%d") if e.get("date") else now
        when = _at(day, e.get("time") or "09:00")
        return when + timedelta(days=1) if not e.get("date") and when <= now else when
    return after(e, now)


def step(e: dict) -> int:
    """Minutes between two times (months are reckoned apart)."""
    return max(SHORTEST, UNITS.get(e.get("every"), 0) * max(1, int(e.get("number") or 1)))


def after(e: dict, now: datetime) -> datetime:
    """The next time after now."""
    if e["kind"] == "when":
        return now + timedelta(minutes=max(SHORTEST, step(e) if e.get("every") not in (None, "none") else WATCH))
    days = [DAYS.index(d) for d in e.get("weekdays") or [] if d in DAYS]
    if days:
        return next(t for n in range(8) if (t := _at(now + timedelta(days=n), e.get("time"))) > now and t.weekday() in days)
    if e.get("every") in ("minutes", "hours"):
        return now.replace(second=0, microsecond=0) + timedelta(minutes=step(e))
    start = _at(datetime.strptime(e["date"], "%Y-%m-%d") if e.get("date") else now, e.get("time"))
    n = max(1, int(e.get("number") or 1))
    if e.get("every") == "months":
        k = 0
        while (t := _month(start, k * n)) <= now:
            k += 1
        return t
    while start <= now:
        start += timedelta(days=n * (7 if e.get("every") == "weeks" else 1))
    return start


def says(e: dict) -> str:
    """In words, for him."""
    n, unit = max(1, int(e.get("number") or 1)), e.get("every") or "none"
    if e["kind"] == "once":
        how = "once"
    elif e.get("weekdays"):
        how = "every " + (", ".join(e["weekdays"]) if len(e["weekdays"]) < 7 else "day") + f" at {e.get('time') or '09:00'}"
    else:
        how = f"every {str(n) + ' ' + unit if n > 1 else unit[:-1]}" if unit != "none" else f"every {WATCH} minutes"
        how += f" at {e.get('time') or '09:00'}" if unit in ("days", "weeks", "months") else ""
    how = f"when {e['only_if']} (I look {how})" if e["kind"] == "when" else how
    return f"{e.get('id', '')}. {'Reminder: ' if e['do'] == 'remind' else ''}{e['what']}, {how}, next: {datetime.fromtimestamp(e['next']):%a %d %b %H:%M}"


# ---------- the list ----------
def add(base, e: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    with _lock:
        d = _load(base)
        if len(d["rows"]) >= MOST:
            raise ValueError(f"there are {MOST} things on the clock already: drop one first")
        d["last"] = d.get("last", 0) + 1
        e = {**e, "id": d["last"], "next": first(e, now).timestamp(), "made": time.time(), "ran": 0}
        d["rows"].append(e)
        _save(base, d)
        return e


def rows(base) -> list[dict]:
    return sorted(_load(base)["rows"], key=lambda e: e["next"])


def drop(base, number: int) -> dict | None:
    with _lock:
        d = _load(base)
        found = next((e for e in d["rows"] if e["id"] == number), None)
        if found:
            d["rows"].remove(found)
            _save(base, d)
        return found


def due(base, now: datetime | None = None) -> list[dict]:
    """What must happen now. The next time is written down before anything starts: a crash never makes it run again and again."""
    now, out = now or datetime.now(), []
    with _lock:
        d = _load(base)
        for e in list(d["rows"]):
            if e["next"] > now.timestamp():
                continue
            late = int((now.timestamp() - e["next"]) / 60)
            out.append({**e, "late": late if late >= LATE and e["kind"] != "when" else 0})
            if e["kind"] == "once":
                d["rows"].remove(e)
            else:
                e["next"], e["ran"] = after(e, now).timestamp(), e.get("ran", 0) + 1
        if out:
            _save(base, d)
    return out


def tell(base, chat: str, text: str, title: str = "") -> None:
    """News for him: into the chat it came from (the page fetches it), and a note from Windows."""
    with _lock:
        d = _load(base)
        d["news"] = d.get("news") or []
        d["news"].append({"id": max([time.time_ns() // 1000, *(n["id"] + 1 for n in d["news"])]), "chat": chat, "text": text, "title": title, "at": time.time()})
        d["news"] = d["news"][-100:]
        _save(base, d)
    toast(title or "Local agent", text)


def news(base, had=()) -> list[dict]:
    """What the page did not show yet; had = the ones it has now, they go from the list."""
    with _lock:
        d = _load(base)
        if had:
            d["news"] = [n for n in d.get("news", []) if n["id"] not in set(had)]
            _save(base, d)
        return d.get("news", [])


def toast(title: str, text: str) -> None:
    """A note in the corner of the screen. Values go over the environment: nothing in them can become a command."""
    if os.name != "nt" or os.environ.get("LOCAL_AGENT_QUIET"):
        return
    code = ("$x=[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]::GetTemplateContent(1);$t=$x.GetElementsByTagName('text');"
            "[void]$t.Item(0).AppendChild($x.CreateTextNode($env:LA_TITLE));[void]$t.Item(1).AppendChild($x.CreateTextNode($env:LA_TEXT));"
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", code], env={**os.environ, "LA_TITLE": title[:80], "LA_TEXT": " ".join(text.split())[:220]},
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        log.warning("no note on the screen: %s", exc)


# ---------- running ----------
def _set(base, number: int, **what) -> None:
    with _lock:
        d = _load(base)
        for e in d["rows"]:
            if e.get("id") == number:
                e.update(what)
        _save(base, d)


def _workflow(base, e: dict, want: dict, work, late: str) -> str:
    """A saved workflow whose time has come. Never two of the same at once; failed 3 times in a row: its timer stops, and he hears of it."""
    name = want["name"]
    why = workflows.busy(base, name)
    if why:
        run = workflows.running(base, name).get("id")
        if e.get("told") == run:                      # he knows already
            return ""
        _set(base, e.get("id"), told=run)
        text = f"I did not start it a second time: {why}."
        tell(base, e["chat"], f"{late}**{name}** (from the clock)\n\n{text}", name[:60])
        return text
    before = workflows.last(base, name)
    text = work(e["chat"], workflows.order(name, {**(want.get("blanks") or {}), **(e.get("blanks") or {})}))[0]
    now = workflows.last(base, name)
    if now != before and e.get("kind") != "once" and now.get("is") in ("right", "wrong"):
        bad = 0 if now["is"] == "right" else int(e.get("bad") or 0) + 1
        _set(base, e.get("id"), bad=bad)
        if bad >= workflows.FAILS and drop(base, e.get("id")):
            text += f"\n\nThis did not work {bad} times in a row, so I took it off the clock. When it is put right, say when it shall run again."
    tell(base, e["chat"], f"{late}**{name}** (from the clock)\n\n{text}", name[:60])
    return text


def ring(base, e: dict, work, is_so) -> str:
    """One entry whose time has come. work(chat, message) -> (text, waits) runs it as if he had written it now; is_so(what must be so, text) -> bool. Returns what he was told, "" = nothing."""
    late = f"(This was due {e['late']} minutes ago; the app was not running.) " if e.get("late") else ""
    if e["do"] == "remind" and e["kind"] != "when":
        tell(base, e["chat"], f"{late}Reminder: {e['what']}", "Reminder")
        return e["what"]
    try:
        if e["kind"] == "when":
            text = work(e["chat"], f"Find out, and change nothing: is this so right now: {e['only_if']}? Say what you found.")[0]
            if not is_so(e["only_if"], text):
                return ""
            drop(base, e["id"])
            if e["do"] == "remind":
                tell(base, e["chat"], f"It is so: {e['only_if']}\n\n{text}", "It happened")
                return text
        want = workflows.called(base, e["what"])      # "run the weekly report, every monday": a timer on a workflow is all there is to it
        if want:
            return _workflow(base, e, want, work, late)
        text = work(e["chat"], e["what"])[0]
    except Exception as exc:
        text = f"It did not work: {type(exc).__name__}: {str(exc)[:300]}"
    tell(base, e["chat"], f"{late}**{e['what']}** (from the clock)\n\n{text}", e["what"][:60])
    return text


def loop(app, work, is_so, wake=lambda app: None, every: float = 15) -> None:
    """The app's own thread. One thing after the other: there is one model."""
    try:
        for r in workflows.cut_off(app.base):
            tell(app.base, r.get("chat") or "", f"**{r['name']}** was cut off in the middle, because the app was closed. Say **run {r['name']}** to go on: what can not be done twice is not done twice.", r["name"][:60])
    except Exception:                                 # a fault in one entry never stops the clock
        log.exception("clock")
    while True:
        time.sleep(every)
        try:
            for e in due(app.base):
                app.ringing = True
                if e["do"] != "remind" or e["kind"] == "when":
                    if getattr(app, "resting", False):       # the window is closed and the model was unloaded for it
                        wake(app)
                    for _ in range(240):              # the model is being loaded, or a test runs
                        if app.server.status().get("state") == "ready":
                            break
                        time.sleep(15)
                ring(app.base, e, work, is_so)
        except Exception:                             # a fault in one entry never stops the clock
            log.exception("clock")
        finally:
            app.ringing = False
