"""Timers: something is done later, or again and again, by this PC's clock. The model or the user only says when; the app reckons the times, keeps the list and starts the work.
Kept in config/timers.json, so it outlives a restart. What was missed because the app was not running is done once, late, and said to be late.

One timer: id, what, do (remind = only show the text, work = the model does it), kind (once, again), date, time, wait (minutes), every, number, weekdays, on, chat (where the answer goes), folder, next, ran.
For him: name, about, fields, phone_when, next_job (core/job_form.py); times = several times of the day. What a run found: core/job_results.py."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import home as own_home, job_form, job_results, job_runs, offers, offers_run, timers_owed

log = logging.getLogger(__name__)
_lock = threading.RLock()
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
UNITS = {"minutes": 1, "hours": 60, "days": 1440, "weeks": 10080, "months": 0}
SHORTEST, MOST = 5, 60                                # minutes between two times; timers
TELLS = {"change": "when its answer has changed", "works": "when it works (again)", "fails": "when it fails", "always": "each time"}
LATE = 10                                             # minutes: later than that and he is told that it is late
MARK = "timer-"                                       # chats of their own, in which the work is done


def file(base) -> Path:
    return own_home.kept(base) / "timers.json"


def _load(base) -> dict:
    """A broken file is put aside, never written over."""
    path = file(base)
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(d, dict) and isinstance(d.get("rows"), list):
            return {"news": [], "last": 0, **d}
    except FileNotFoundError:
        return {"rows": [], "news": [], "last": 0}
    except ValueError:
        pass
    os.replace(path, path.with_name(f"timers.broken-{int(time.time())}.json"))
    log.warning("the list of timers could not be read, it was put aside")
    return {"rows": [], "news": [], "last": 0}


def _save(base, d: dict) -> None:
    path = file(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".new")
    spare.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(spare, path)


# ---------- times: only the app reckons ----------
def form(args: dict) -> dict:
    """What the model or the page filled in, as a timer. ValueError says in plain words what is missing."""
    text = lambda k: str(args.get(k) or "").strip()   # noqa: E731
    e = {"what": text("what")[:2000], "do": text("do").lower() or "work", "date": text("date"), "time": text("time"), "every": text("every").lower()}
    e.update(job_form.extras(args))
    if (several := job_form.times(args.get("times"))):
        e["time"] = several[0]
    if args.get("phone") is True and "phone_when" not in e:      # the result goes to his phone too (core/reach)
        e["phone"] = True
    if text("workflow"):                              # a workflow file (core/planner.py): what may be empty
        e["workflow"] = text("workflow")[:500]
        e["do"], e["what"] = "work", e["what"] or f"Workflow {Path(e['workflow']).stem}"
    if e["do"] == "check":                            # a command by the app alone, the model is not asked
        e["command"], e["tell"], e["then"] = text("command")[:2000], text("tell").lower() or "change", text("then")[:2000]
        if not e["command"]:
            raise ValueError("which command? Fill in command.")
        if e["tell"] not in TELLS:
            raise ValueError(f"tell is one of: {', '.join(TELLS)}.")
        e["what"] = e["what"] or f"Check: {e['command'][:80]}"
    if e["do"] == "watch":                            # one value, looked at again and again (core/watches.py)
        from . import watches
        e.update(watches.fields(args))
    if not e["what"]:
        raise ValueError("what is to be done? Fill in what.")
    if e["do"] not in ("remind", "work", "check", "watch", "day"):       # day: only the page "What it did" sets it (core/day_say.py)
        raise ValueError("do is remind (only show the text), work (do it), watch (look at one value again and again) or check (the app runs a command, without the model).")
    try:
        e["wait"], e["number"] = int(args.get("in_minutes") or 0), max(1, int(args.get("number") or 1))
    except (TypeError, ValueError):
        raise ValueError("in_minutes and number are whole numbers.") from None
    if e["every"] and not e["every"].endswith("s"):
        e["every"] += "s"
    if e["every"] and e["every"] not in UNITS:
        raise ValueError(f"every is one of: {', '.join(UNITS)}.")
    given = args.get("weekdays") or []
    given = given.replace(",", " ").split() if isinstance(given, str) else given
    e["weekdays"] = []
    for d in given if isinstance(given, list) else []:
        full = next((x for x in DAYS if len(str(d).strip()) >= 2 and x.lower().startswith(str(d).strip().lower())), None)
        if not full:
            raise ValueError(f"{d!r} is no weekday. They are: {', '.join(DAYS)}.")
        if full not in e["weekdays"]:
            e["weekdays"].append(full)
    for k, how, like in (("time", "%H:%M", "09:30"), ("date", "%Y-%m-%d", "2027-01-31")):
        if e[k]:
            try:
                e[k] = datetime.strptime(e[k], how).strftime(how)
            except ValueError:
                raise ValueError(f"{k} must look like {like}, not {e[k]!r}.") from None
    if len(several) > 1:                              # several times a day: one job, not one for each time
        if e["weekdays"] or e["every"] in ("", "days") and e["number"] == 1:
            e["weekdays"], e["every"], e["times"] = e["weekdays"] or list(DAYS), "", several
        else:
            raise ValueError("Several times go with every day, or with weekdays.")
    e["kind"] = "again" if e["every"] or e["weekdays"] else "once"
    if e["do"] == "watch" and e["kind"] == "once":
        raise ValueError("How often is it to look? Fill in every, or weekdays.")
    if e["kind"] == "once" and e["wait"] <= 0 and not e["date"] and not e["time"]:
        raise ValueError("when? Fill in in_minutes, or date and time, or for again and again: every or weekdays.")
    return e


def _at(day: datetime, hhmm: str) -> datetime:
    h, m = (hhmm or "09:00").split(":")
    return day.replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def _month(day: datetime, n: int) -> datetime:
    """n months later; the 31st becomes the last day there is."""
    y, m = divmod(day.month - 1 + n, 12)
    for d in range(day.day, 27, -1):
        try:
            return day.replace(year=day.year + y, month=m + 1, day=d)
        except ValueError:
            continue
    return day.replace(year=day.year + y, month=m + 1, day=min(day.day, 28))


def upcoming(e: dict, now: datetime, first: bool = False) -> datetime:
    """The next time after now."""
    if len(e.get("times") or ()) > 1:
        return min(upcoming({**e, "time": t, "times": []}, now, first) for t in e["times"])
    if e["kind"] == "once":
        if e.get("wait"):
            return now + timedelta(minutes=e["wait"])
        when = _at(datetime.strptime(e["date"], "%Y-%m-%d") if e.get("date") else now, e.get("time"))
        return when + timedelta(days=1) if not e.get("date") and when <= now else when
    n, start = max(1, int(e.get("number") or 1)), _at(datetime.strptime(e["date"], "%Y-%m-%d") if e.get("date") else now, e.get("time"))
    if e.get("weekdays"):
        begin = max(now, start - timedelta(minutes=1)) if e.get("date") else now
        return next(t for k in range(9) if (t := _at(begin + timedelta(days=k), e.get("time"))) > now and t >= begin and DAYS[t.weekday()] in e["weekdays"])
    if e["every"] in ("minutes", "hours"):
        if first and (e.get("time") or e.get("date")) and start > now:
            return start
        return now.replace(second=0, microsecond=0) + timedelta(minutes=max(SHORTEST, UNITS[e["every"]] * n))
    if e["every"] == "months":
        k = 0
        while (t := _month(start, k * n)) <= now:
            k += 1
        return t
    if not e.get("date"):                             # every 3 days: counted from the last time, not from any midnight
        start = start if first else start + timedelta(minutes=UNITS[e["every"]] * n)
    while start <= now:                               # the first of "every 3 days" without a date is tomorrow, not in 3 days
        start += timedelta(minutes=UNITS[e["every"]] * (n if e.get("date") or not first else 1))
    return start


def says(e: dict) -> str:
    """When, in words, for him."""
    n, unit = max(1, int(e.get("number") or 1)), e.get("every") or ""
    if e["kind"] == "once":
        return "once"
    if e.get("weekdays"):
        at = e.get("times") or [e.get("time") or "09:00"]
        return ("every day" if len(e["weekdays"]) == 7 else "every " + ", ".join(e["weekdays"])) + f" at {', '.join(at[:-1]) + ' and ' + at[-1] if len(at) > 1 else at[0]}"
    if unit == "minutes":
        n = max(n, SHORTEST)
    return f"every {f'{n} {unit}' if n > 1 else unit[:-1]}" + (f" at {e.get('time') or '09:00'}" if unit in ("days", "weeks", "months") else "")


def line(e: dict) -> str:
    when = f"next: {datetime.fromtimestamp(e['next']):%a %d %b %Y %H:%M}" if e.get("on", True) else "switched off"
    return f"{e['id']}. {dict(remind='Reminder', check='Check', watch='Watch', day='Summary').get(e['do'], 'Work')}: {e['name'] + ': ' if e.get('name') else ''}{e['what']} ({says(e)}, {when})"


# ---------- the list ----------
def add(base, args: dict, chat: str = "", folder: str = "", now: datetime | None = None) -> dict:
    from .reach import MARK as PHONE, may
    now, e = now or datetime.now(), form(args)
    if chat.startswith(PHONE):                        # set from his phone: he is told there
        e["phone"] = True
    if may.outside(chat):                             # and it may do no more than he may from there
        e["outside"] = True
    when = upcoming(e, now, True)
    if when <= now:
        raise ValueError(f"{when:%Y-%m-%d %H:%M} is over already; now it is {now:%Y-%m-%d %H:%M}.")
    with _lock:
        d = _load(base)
        if e.get("next_job") and not any(r["id"] == e["next_job"] for r in d["rows"]):
            raise ValueError("The job that is to come after it is not there.")
        if len(d["rows"]) >= MOST:
            raise ValueError(f"there are {MOST} timers already: remove one first.")
        d["last"] += 1
        e = {**e, "id": d["last"], "on": True, "chat": chat, "folder": folder, "next": when.timestamp(), "ran": 0}
        d["rows"].append(e)
        _save(base, d)
    return e


def edit(base, number, args: dict) -> dict:
    """What he changed on the page, or the model with op change: only what is given. A job that comes after itself, also by way of others, is refused."""
    with _lock:
        d = _load(base)
        e = next((r for r in d["rows"] if str(r["id"]) == str(number)), None)
        if not e:
            raise ValueError(f"There is no timer {number}.")
        new = {**e, **job_form.extras(args)}
        if str(args.get("what") or "").strip():
            new["what"] = str(args["what"]).strip()[:2000]
        if args.get("next_job") == "":
            new.pop("next_job", None)
        at, seen_ = new.get("next_job"), {new["id"]}
        while at:
            if at in seen_:
                raise ValueError("These jobs would start each other round and round.")
            seen_.add(at)
            row = next((r for r in d["rows"] if r["id"] == at), None)
            if not row:
                raise ValueError("The job that is to come after it is not there.")
            at = row.get("next_job")
        if (several := job_form.times(args.get("times"))):
            if new["kind"] != "again" or not (new.get("weekdays") or new.get("every") == "days" and int(new.get("number") or 1) == 1):
                raise ValueError("Only a job of every day or of weekdays has times of the day.")
            new.update(time=several[0], times=several if len(several) > 1 else [], weekdays=new.get("weekdays") or list(DAYS), every="")
            new["next"] = upcoming(new, datetime.now()).timestamp()
        e.clear()
        e.update(new)
        _save(base, d)
        return dict(e)


def join(base, ids) -> dict:
    """Entries that are the same job at other times become one: the oldest stays, with all their times."""
    with _lock:
        d = _load(base)
        group = next((g for g in job_form.twins(d["rows"]) if set(map(int, ids)) <= set(g)), None)
        if not group or len(set(ids)) < 2:
            raise ValueError("These are not the same job any more. Please look again.")
        mine = sorted((r for r in d["rows"] if r["id"] in set(map(int, ids))), key=lambda r: r["id"])
        first, on = mine[0], [r for r in mine if r.get("on", True)] or mine
        several = sorted({t for r in on for t in (r.get("times") or [r.get("time") or "09:00"])})
        first.update(what=job_form.timeless(first["what"]), times=several if len(several) > 1 else [], time=several[0], weekdays=first.get("weekdays") or list(DAYS), every="", ran=sum(r.get("ran", 0) for r in mine), on=any(r.get("on", True) for r in mine))
        for k in ("name", "about", "fields", "phone_when", "phone", "next_job"):
            first.setdefault(k, next((r[k] for r in mine if r.get(k)), None))
            if first[k] is None:
                del first[k]
        first["next"] = upcoming(first, datetime.now()).timestamp()
        gone = {r["id"] for r in mine[1:]}
        d["rows"] = [r for r in d["rows"] if r["id"] not in gone]
        for r in d["rows"]:
            if r.get("next_job") in gone:
                r["next_job"] = first["id"]
        _save(base, d)
        return dict(first)


def again(base, number, title: str) -> dict:
    """The same job for something else (job_form.use_again). It is switched off until he has filled in its fields."""
    with _lock:
        d = _load(base)
        e = next((r for r in d["rows"] if str(r["id"]) == str(number)), None)
        if not e or e["do"] != "work":
            raise ValueError("Only a job the model does can be used again.")
        if len(d["rows"]) >= MOST:
            raise ValueError(f"there are {MOST} timers already: remove one first.")
        d["last"] += 1
        new = {**job_form.use_again(e, " ".join(str(title or "").split()) or f"{job_form.name(e)} 2"), "id": d["last"], "ran": 0, "next": upcoming(e, datetime.now()).timestamp()}
        d["rows"].append(new)
        _save(base, d)
        return dict(new)


def rows(base) -> list[dict]:
    with _lock:
        return sorted(_load(base)["rows"], key=lambda e: e["next"])


def waiting(base) -> bool:
    """Is anything to come? Then the app stays, also without a window."""
    return file(base).is_file() and any(e.get("on", True) for e in rows(base))


def remove(base, number) -> dict:
    with _lock:
        d = _load(base)
        found = next((e for e in d["rows"] if str(e["id"]) == str(number)), None)
        if not found:
            raise ValueError(f"There is no timer {number}.")
        d["rows"].remove(found)
        _save(base, d)
        offers.forget(base, found["id"])              # the next job may get its number
        return found


def change(base, number, on: bool | None = None, now_: bool = False, phone: bool | None = None) -> dict:
    """Switches one on or off, or makes it due now. phone: its result goes to his phone, from now on or (with now_) this one time."""
    with _lock:
        d, now = _load(base), datetime.now()
        e = next((e for e in d["rows"] if str(e["id"]) == str(number)), None)
        if not e:
            raise ValueError(f"There is no timer {number}.")
        if on is not None:
            e["on"] = on
            if on and e["next"] <= now.timestamp():   # what passed while it was off is not made up for
                when = upcoming(e, now)
                if when <= now:
                    raise ValueError("Its time is over. Make a new one.")
                e["next"] = when.timestamp()
        if now_:
            e["on"], e["next"] = True, now.timestamp()
            if phone:
                e["phone_now"] = True
        elif phone is not None:
            e["phone"] = phone
            e["phone_when"] = "always" if phone else "never"
        _save(base, d)
        return e


def run_now(base, number) -> None:
    """His click: now, whatever its times are. One that is switched off runs this once and stays off."""
    e = next((r for r in rows(base) if str(r["id"]) == str(number)), None)
    off = bool(e) and not e.get("on", True)
    change(base, number, now_=True)
    if off:
        with _lock:
            d = _load(base)
            for r in d["rows"]:
                if str(r["id"]) == str(number):
                    r["once"] = True
            _save(base, d)


def due(base, now: datetime | None = None) -> list[dict]:
    """What must happen now. The next time is written down before anything starts: a crash never makes it run again and again."""
    now, out = now or datetime.now(), []
    with _lock:
        if not file(base).is_file():
            return []
        d = _load(base)
        for e in list(d["rows"]):
            if not e.get("on", True) or e["next"] > now.timestamp():
                continue
            late = int((now.timestamp() - e["next"]) / 60)
            out.append(timers_owed.note(d, {**e, "late": late if late >= LATE else 0, "phone": e.pop("phone_now", False) or e.get("phone", False)}, e["next"]))
            if e["kind"] == "once":
                d["rows"].remove(e)
            else:
                e["next"], e["ran"] = upcoming(e, now).timestamp(), e.get("ran", 0) + 1
                if e.pop("once", False):
                    e["on"] = False
        if out:
            _save(base, d)
    return out


# ---------- the model's tool ----------
def tool(base, args: dict, chat: str = "", folder: str = "") -> str:
    op = str(args.get("op") or "").strip().lower()
    if op == "add":
        if chat.startswith(MARK):
            raise ValueError("This work was itself started by a timer, so it may not set new ones. Say in your answer what the user should set.")
        if str(args.get("do") or "").strip().lower() == "day":
            raise ValueError("The summary of the day is switched on by the user: Jobs, Timed jobs.")
        there = [r for r in rows(base) if folder and r.get("folder") == folder and r["do"] == "work"] if str(args.get("do") or "work").lower() == "work" else []
        if (twin := next((r for r in there if job_form.same({**r, "weekdays": [], "every": "", "number": 1, "date": ""}) == job_form.same({"do": "work", "what": args.get("what"), "folder": folder, "workflow": args.get("workflow"), "fields": r.get("fields")})), None)):
            raise ValueError(f"This job is there already: number {twin['id']}, {says(twin)}. One job can have several times: op change, id {twin['id']}, times with all of them.")
        e = add(base, args, chat, folder)
        also = f"\nThis project has other jobs too ({', '.join(job_form.name(r) for r in there)}): say plainly what this new one is for and why it is not part of them." if there else ""
        return f"Set: {line(e)}{also}\nTell the user in one line what will happen and when. He can see, stop or remove it {stands(base, e)}."
    if op == "change":
        return f"Changed: {line(edit(base, args.get('id'), args))}"
    if op == "list":
        return "\n".join(map(line, rows(base))) or "There are no timers."
    if op == "remove":
        return f"Removed: {line(remove(base, args.get('id')))}"
    raise ValueError("op is add, change, list or remove.")


# ---------- news for him ----------
def bring(base, chat: str, text: str, **more) -> None:
    """Something for the page to put into this chat. title: it makes the chat when there is none (core/reach)."""
    with _lock:
        d = _load(base)
        d["news"].append({"id": max([time.time_ns() // 1000, *(n["id"] + 1 for n in d["news"])]), "chat": chat, "text": text, "at": time.time(), **more})
        d["news"] = d["news"][-100:]
        _save(base, d)


def tell(base, chat: str, text: str, title: str, **more) -> None:
    """Into the chat it came from (the page fetches it), into what the model of that chat is told next, and a note from Windows."""
    from . import undo
    chat, phone = chat or "timers", more.pop("phone", False)      # the page makes a chat of that name
    bring(base, chat, text, **more)
    if phone:
        from .reach import on, outbox
        if on():
            outbox.put(base, text, title)
    if not chat.startswith("job-") and not more.get("run"):                   # there the result itself stands in the chat
        undo.say(base, chat, f"A timer rang meanwhile, and the user was shown this: {text[:1500]}")
    toast(title, text)


def news_kept(base) -> list[dict]:
    """What waits for a page, only to look at."""
    with _lock:
        return [dict(n) for n in _load(base)["news"]] if file(base).is_file() else []


def news(base, had=(), chats=None) -> list[dict]:
    """What the page did not show yet. had = the ones it has now, they go from the list."""
    with _lock:
        if not file(base).is_file():
            return []
        d = _load(base)
        if had:
            d["news"] = [n for n in d["news"] if n["id"] not in set(had)]
            _save(base, d)
        out = [dict(n) for n in d["news"] if chats is None or not n.get("go") or n["chat"] in chats]      # two windows: "go on" is for the one that has the chat
        mine = {n["id"] for n in out}
        if any([n.pop("go", None) for n in d["news"] if n["id"] in mine]):      # "go on" is sent by one page, once
            _save(base, d)
        return out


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
def project_of(e: dict, listing: list[dict], chats: dict) -> dict | None:
    """The project a job belongs to: its folder is the one of the project or lies in it, else the chat that made it is one of the project's. It stands only there (his word 01-02 01:07)."""
    parts = lambda p: tuple(x.lower() for x in re.split(r"[\\/]+", str(p or "").strip("\\/")) if x)      # noqa: E731
    mine = parts(e.get("folder"))
    hits = [p for p in listing if (root := parts(p.get("root_path"))) and mine[:len(root)] == root]
    if hits:
        return max(hits, key=lambda p: len(parts(p["root_path"])))
    return next((p for p in listing if p["id"] == chats.get(str(e.get("chat") or ""))), None) if not mine else None


def stands(base, e: dict) -> str:
    """Where he finds it, in words."""
    from . import appdb, projects
    try:
        appdb.open_db(base)
        found = project_of(e, projects.listing(), projects._chats(base))
    except (OSError, ValueError):
        found = None
    return f"under Jobs, Projects, {found['name']}" if found else "under Jobs, Timed jobs"


def order(e: dict) -> str:
    """The message the model gets when the time has come."""
    flow = f"\n\nFollow the workflow in the file {e['workflow']}, one step after the other, as it stands there. A step fails: mend it, and write what worked into that file." if e.get("workflow") else ""
    return (f"{e['what']}{flow}{job_form.order(e, e.get('given', '')) if e['do'] == 'work' else ''}\n\n(This was started by a timer the user set, {says(e)}. Nobody is at the PC: ask nothing, do what can be done, and give at the end the whole result itself (the list, the table, the text he wants, also when it goes into a file), then what you could not do. He may write to you while you work: his words count, and then you may ask him."
            + (f" Work in the folder {e['folder']}" if e.get("folder") else "") + ")")


def of(base, chat: str) -> dict:
    """The job whose run works in this chat, {} = none."""
    return next((r for r in [*rows(base), *(_load(base).get("owed") or [])] if str(r["id"]) == chat[len(MARK):].split("-")[0]), {}) if chat.startswith(MARK) else {}


def _worked(work, e: dict, chat: str, message: str) -> str:
    if not e.get("outside"):
        return work(chat, message)
    from .reach import may, own                       # he set it from his phone: what is never done from outside is not done this way either
    with may.from_outside(chat, own.way_of(e.get("chat") or "")):
        return work(chat, message)


def check(base, e: dict, work) -> None:
    """The app runs the command and tells him only when it matters. then = what the model does with it at that moment."""
    from . import waits
    ok, said = waits.command(base, e["command"], e.get("folder") or "")
    now, before = {"ok": ok, "said": said[:20000]}, e.get("last")
    with _lock:
        d = _load(base)
        row = next((r for r in d["rows"] if r["id"] == e["id"]), None)
        if row:
            row["last"] = now
            _save(base, d)
    first = before is None
    if not {"change": not first and before != now, "works": ok and (first or not before["ok"]), "fails": not ok and (first or before["ok"]), "always": True}[e["tell"]]:
        return
    text = f"**Check: {e['what']}**\n\n{'It works' if ok else 'It FAILED'}. The command said:\n```\n{said[-1500:] or '(nothing)'}\n```"
    if e.get("then"):
        try:
            text += "\n\n" + _worked(work, e, f"{MARK}{e['id']}-{int(time.time())}", order({**e, "what": f"{e['then']}\n\nThis check led to it: {e['command']}\nIt {'works' if ok else 'failed'} and said:\n{said[-4000:]}"}))
        except Exception as exc:
            text += f"\n\nWhat should follow did not work: {str(exc)[:300] or type(exc).__name__}"
    job_results.add(base, e, job_form.name(e), {"found": True, "short": f"{'It works' if ok else 'It failed'}: {e['what']}"[:400], "items": [], "text": text}, not ok, bool(e.get("phone")))
    tell(base, e.get("chat") or "", text, e["what"][:60], phone=e.get("phone"))


def ring(base, e: dict, work) -> None:
    """One timer whose time has come. work(chat, message) -> text runs the message in a chat of its own."""
    late = f"(This was due {e['late']} minutes ago; the app was not running or was busy.)\n\n" if e.get("late") else ""
    if e["do"] == "check":
        return check(base, e, work)
    if e["do"] == "remind":
        return tell(base, e.get("chat") or "", f"{late}Reminder: {e['what']}", "Reminder", phone=e.get("phone"))
    chat = f"{MARK}{e['id']}-{int(time.time())}"
    try:
        if e.get("folder"):                           # it works in its project
            from . import appdb, projects
            appdb.open_db(base)
            found = next((p for p in projects.listing() if p["root_path"] and Path(p["root_path"]) == Path(e["folder"])), None)
            projects.OfChat(base, chat, None)._keep(found and found["id"])
            at = job_form.home(e)
            if at and projects.OfChat(base, at, None).id is None:      # what he writes below the results is work in the same project
                projects.OfChat(base, at, None)._keep(found and found["id"])
        if e["do"] == "watch":
            from . import appdb, watches
            appdb.open_db(base)
            text = watches.done(base, e, chat, _worked(work, e, chat, watches.order(base, e)))
            if not text:
                return None
            job_results.add(base, e, job_form.name(e), {"found": True, "short": text.strip("*# ").splitlines()[0][:400], "items": [], "text": text}, False, bool(e.get("phone")))
            return tell(base, e.get("chat") or "", late + text, e["what"][:60], phone=e.get("phone"))
        text, bad = _worked(work, e, chat, order(e)), False
    except Exception as exc:
        log.exception("timer %s", e["id"])
        text, bad = str(exc) if str(exc) == "You stopped it." else f"It did not work: {str(exc)[:300] or type(exc).__name__}", True
    got, name = job_results.read(text), job_form.name(e)
    got = offers_run.end(base, e, chat, got, bad) if e["do"] == "work" else got
    if e["do"] != "work":                             # a watch that failed
        return tell(base, e.get("chat") or "", f"{late}**{name}**\n\n{text}", name, phone=e.get("phone"))
    when = job_form.phone(e)
    send = when == "always" or when == "found" and (got["found"] is True or bad) or e.get("phone") is True and when == "never"      # the last: "do it now" from his phone
    done = job_runs.ended(chat)
    row, short, at = job_results.add(base, {**e, **done}, name, got, bad, send), job_results.words(got, name), job_form.home(e)
    whole = late + short + (f"\n\n{got['text']}" if got["text"] and got["text"] != got["short"] else "")
    if at:                                            # the page draws the run: the result, its files, and the steps folded (job_run.js)
        tell(base, at, whole, name, phone=False, named=name, job=e["id"], run={k: row[k] for k in ("id", "job", "name", "at", "bad", "found", "short", "items", "text", "run", "began", "files", "spent") if k in row})
    else:
        toast(name, short)
    if send:
        from .reach import on, outbox
        if on():
            outbox.put(base, late + short, name)
    follow(base, e, row, work)


def follow(base, e: dict, row: dict, work) -> None:
    """The job that comes after this one, with what this one found."""
    depth = e.get("depth", 0) + 1
    if not e.get("next_job") or row["bad"] or e.get("next_when") == "found" and not row["found"] or depth > job_form.NEXT:
        return
    after = next((r for r in rows(base) if r["id"] == e["next_job"]), None)
    if after:
        ring(base, {**after, "given": f"{row['name']}\n{job_results.words(row)}\n\n{row['text']}", "depth": depth}, work)


def homes(base) -> None:
    """The chat a job belongs to: does the one that made it not exist any more, or is it not known (set up on the page, joined, changed), it is the oldest chat of the same project."""
    from . import appdb, chatstore, old_chats, projects
    chats = [c for c in chatstore.load(base) if isinstance(c, dict) and c.get("id") and not c.get("job")]
    there = {str(c["id"]) for c in chats}
    lost = [e for e in rows(base) if e["do"] == "work" and e.get("shows") not in ("own", "none") and str(e.get("chat") or "") not in there and not old_chats.there(base, str(e.get("chat") or ""))]
    if not lost:
        return
    appdb.open_db(base)
    by: dict = {}
    for c in sorted(chats, key=lambda c: min((m["time"] for m in c.get("messages") or [] if isinstance(m, dict) and isinstance(m.get("time"), (int, float))), default=9e15)):
        if c["id"] != "timers" and (p := projects.get(projects.OfChat(base, str(c["id"]), None).id)) and p.get("root_path"):
            by.setdefault(str(Path(p["root_path"])), str(c["id"]))
    with _lock:
        d = _load(base)
        for e in d["rows"]:
            if any(e["id"] == x["id"] for x in lost):
                e["chat"] = e.get("folder") and by.get(str(Path(e["folder"]))) or e.get("chat") or ""
        _save(base, d)


def tidy(base, days: int = 7) -> None:
    """The chats of old rings go."""
    for home in ("transcripts", "stack", "thinking"):
        for p in (own_home.kept(base) / home).glob(MARK + "*"):
            try:
                if p.stat().st_mtime < time.time() - days * 86400:
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError:
                pass


def loop(app, work, ready, every: float = 10) -> None:
    """The app's own thread, one timer after the other: there is one model. ready(say) waits until the model is loaded and nobody uses it. What a restart cut off comes first (timers_owed.py)."""
    tidy(app.base)
    try:
        homes(app.base)
    except Exception:
        log.exception("the chats of timed jobs")
    try:
        before = timers_owed.left(app.base)
    except Exception:
        log.exception("timed jobs that were cut off")
        before = []
    while True:
        time.sleep(every)
        try:
            rows, before = sorted([*before, *due(app.base)], key=lambda e: e["do"] != "remind"), []      # a reminder never waits for work
        except Exception:
            log.exception("timers")
            continue
        for e in rows:
            one(app, e, work, ready)


def one(app, e: dict, work, ready) -> None:
    """A fault in one timer never stops the others, and he is told of it."""
    def say(why: str) -> None:
        timers_owed.here["why"][e["id"]] = why
        if e["id"] in timers_owed.here["skip"]:
            raise InterruptedError
    try:
        if e["do"] == "check" and not e.get("then"):      # nobody has to wait for it
            threading.Thread(target=ring, args=(app.base, e, work), daemon=True).start()
            return
        app.ringing = True
        if e["do"] == "day":
            from . import day_say
            day_say.evening(app, e, ready)
            return
        if e["do"] in timers_owed.KINDS:
            try:
                say("starts in a moment")
                ready(say)
            except ValueError as exc:
                tell(app.base, job_form.home(e), f"**{job_form.name(e)}**\n\nIt did not run: {exc}", job_form.name(e), phone=e.get("phone"), named=job_form.name(e), job=e["id"])
                return
            timers_owed.begin(app.base, e)
        ring(app.base, e, work)
    except InterruptedError:                          # he stopped it while it waited
        log.info("timer %s was stopped while it waited", e["id"])
    except Exception:
        log.exception("timer %s", e["id"])
    finally:
        app.ringing = False
        timers_owed.done(app.base, e)
