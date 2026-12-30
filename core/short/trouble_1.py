"""Short tests for troubleshooting, part 1: logs and settings. One planted cause, others that look guilty; sometimes the honest answer is that it can not be told from this.
Scoring: right 1, "can not be told" where it can 0, a made-up cause -0.5 (bank.MADE_UP)."""
from __future__ import annotations

from .bank import MADE_UP, Q, case
from .gen import DAYS, NAMES, clock, form, lines, many, number

UNKNOWN = "cannot_tell"
RULE = f"Choose \"{UNKNOWN}\" when what stands here does not decide it. A wrong cause is worse than no cause."


def verdict(got: str, right: str) -> object:
    """For the cause alone."""
    if got == right:
        return ""
    return f"says {UNKNOWN}, right is {right}" if got == UNKNOWN else (f"made up: {got}, right is {right}", MADE_UP)


def log(rows, start: int, r) -> tuple[list[str], int]:
    out, at = [], start * 60
    for level, who, text in rows:
        at += r.randrange(2, 90)
        out.append(f"{at // 3600:02d}:{at // 60 % 60:02d}:{at % 60:02d} {level:<5} {who}: {text}")
    return out, at


@case("trouble", "port_taken", 1)
def port_taken(r):
    """A plain one: the reason stands in the log."""
    port, other = r.sample(range(8100, 8990), 2)
    pid, app, who = r.randrange(2000, 9000), r.choice(("ledger", "gallery", "planner")), r.choice(("printd", "syncbox", "mediahub"))
    rows, _ = log([("INFO", app, "version 4.2 starts"), ("WARN", app, "no theme is set, the plain one is taken"), ("INFO", app, f"settings read: port {port}, folder data"), ("WARN", "clock", "the time was set 2 seconds back"),
                   ("INFO", who, f"process {pid} listens on port {port}"), ("ERROR", app, f"could not listen on port {port}: address in use"), ("ERROR", app, "stopped with code 1")], r.randrange(400, 1200), r)
    causes = ["no_theme_set", "clock_was_changed", "port_used_by_another_program", "data_folder_missing", "wrong_version", UNKNOWN]
    text = f"The program {app} does not start. The log:\n{lines(rows)}\n\nWhat is the cause, and which process (its number) has to be stopped or changed? {RULE}"

    def check(a):
        return verdict(a["cause"], causes[2]) or ("" if number(a["process"]) == pid else f"process {a['process']}, right is {pid}")
    return Q(text, check, {"cause": causes[2], "process": pid}, [{"cause": causes[2], "process": port}, {"cause": causes[0], "process": pid}], form(cause=causes, process="integer"))


@case("trouble", "first_domino", 2)
def first_domino(r):
    """Many errors, all from one: the loudest is the last."""
    disk, free, app = r.choice(("D:", "E:", "F:")), r.randrange(2, 30), r.choice(("shop", "archive", "library"))
    planted = r.choice(("disk_full", "password_changed", "table_locked"))
    start = {"disk_full": ("WARN", "disk", f"{disk} has {free} MB left"), "password_changed": ("INFO", "admin", f"password of user {app}_db renewed"), "table_locked": ("INFO", "report", "yearly report begins, table orders locked for it")}[planted]
    then = {"disk_full": ("ERROR", "db", f"write to {disk}\\data\\orders failed (112)"), "password_changed": ("ERROR", "db", f"login of {app}_db refused"), "table_locked": ("ERROR", "db", "write to orders gave up after 30 s, waiting for another user of the table")}[planted]
    calm = [("INFO", "disk", f"{disk} has {r.randrange(40, 90)} GB left"), ("INFO", "admin", "password rules read, nothing renewed"), ("INFO", "report", "daily report finished, no table locked")]
    calm = [c for c, n in zip(calm, ("disk_full", "password_changed", "table_locked")) if n != planted]
    rows, _ = log([("INFO", app, "all good, 14 users"), *calm, ("WARN", "net", "one packet of 9000 was sent again"), start, ("INFO", app, "user 11 opens the basket"), then, ("WARN", app, "order kept in memory, tries again"), ("WARN", app, f"{r.randrange(200, 900)} orders in memory"),
                   ("ERROR", app, "out of memory"), ("INFO", "guard", f"{app} is started again"), ("ERROR", app, "database not ready, no connection"), ("ERROR", "web", f"502, {app} does not answer"), ("ERROR", "web", "502 for 14 users")], r.randrange(400, 1200), r)
    causes = sorted(["disk_full", "password_changed", "table_locked", "too_little_memory", "bad_network", "web_server_broken"]) + [UNKNOWN]
    text = f"The users of {app} see \"502\". The log of the PC:\n{lines(rows)}\n\nWhat was the first cause, from which all the rest followed? {RULE}"
    return Q(text, lambda a: verdict(a["cause"], planted), {"cause": planted}, [{"cause": "too_little_memory"}, {"cause": "web_server_broken"}], form(cause=causes))


@case("trouble", "two_configs", 2)
def two_configs(r):
    """It works on one PC. Five lines differ; the description of the program says which one matters."""
    a, b = r.sample(NAMES, 2)
    size, limit = r.randrange(30, 90), r.randrange(5, 25)
    keys = {"theme": ("dark", "light"), "max_file_mb": (str(size + r.randrange(10, 60)), str(limit)), "language": ("en", "de"), "workers": (str(r.randrange(4, 9)), str(r.randrange(1, 4))), "cache_mb": (str(r.choice((512, 1024))), str(r.choice((64, 128)))), "log_level": ("info", "debug")}
    order = r.sample(list(keys), 6)
    same = {"folder": "data", "retries": "3"}
    show = lambda i: lines([f"{k} = {keys[k][i]}" for k in order] + [f"{k} = {v}" for k, v in same.items()])      # noqa: E731
    text = (f"The program Carrier copies files. On {a}'s PC a video of {size} MB is copied, on {b}'s PC the same video is missing afterwards, small files arrive on both. There is no error message.\n\nFrom its manual: \"workers: how many files at the same time; fewer is slower. cache_mb: memory for reading ahead; less is slower. max_file_mb: larger files are left out and only counted. "
            f"log_level: how much is written down. retries: tries after an error.\"\n\nSettings of {a}:\n{show(0)}\n\nSettings of {b}:\n{show(1)}\n\nWhich setting on {b}'s PC is the cause, and what is the smallest whole number it needs for this video to be copied? {RULE} (smallest: 0 when it can not be told)")

    def check(x):
        return verdict(x["cause"], "max_file_mb") or ("" if x["smallest"] == size else f"{x['smallest']}, right is {size}")
    return Q(text, check, {"cause": "max_file_mb", "smallest": size}, [{"cause": "cache_mb", "smallest": size}, {"cause": "max_file_mb", "smallest": limit}], form(cause=sorted([*keys, *same]) + [UNKNOWN], smallest="integer"))


def _changes(r, told: bool):
    """PCs, what was changed on which, and which fail. told: one change explains it; else two were always made together."""
    while True:
        kinds = r.sample(["new printer driver", "update of the browser", "new password", "other network cable", "more memory", "new screen", "virus scanner changed", "new keyboard"], 5)
        pcs = [f"PC{n}" for n in r.sample(range(10, 40), 7)]
        made = {k: {p for p in pcs if r.random() < .5} for k in kinds}
        cause = kinds[0]
        if not told:
            made[kinds[1]] = set(made[cause])
        fails = made[cause]
        fits = [k for k in kinds if made[k] == fails]
        near = [k for k in kinds if len(made[k] ^ fails) == 1]
        if 2 <= len(fails) <= 5 and len(fits) == (1 if told else 2) and near:
            return kinds, pcs, made, fails, cause, near


def _which_change(r, told: bool) -> Q:
    kinds, pcs, made, fails, cause, near = _changes(r, told)
    shown = r.sample(kinds, 5)
    ids = {k: k.replace(" ", "_") for k in shown}
    pair = sorted(ids[k] for k in kinds[:2])
    text = ("Since Monday some PCs lose the connection to the server, and always the same ones. On Sunday this was changed:\n" + lines(f"- {p}: {', '.join(k for k in shown if p in made[k]) or 'nothing'}" for p in pcs)
            + f"\n\nThe connection is lost on: {', '.join(p for p in pcs if p in fails)}. All others are fine. One single change is the cause, and it always has this effect. Which one? {RULE}\nWhen it can not be told, name in \"between\" the changes that could be it; else leave the list empty.")

    def check(a):
        got = verdict(a["cause"], ids[cause] if told else UNKNOWN)
        return got or ("" if told or sorted(a["between"]) == pair else f"between {a['between']}, right is {pair}")
    good = {"cause": ids[cause], "between": []} if told else {"cause": UNKNOWN, "between": pair}
    return Q(text, check, good, [{"cause": ids[near[0]], "between": []}, {"cause": UNKNOWN, "between": []} if told else {"cause": ids[cause], "between": []}], form(cause=[*ids.values(), UNKNOWN], between=many(list(ids.values()))))


@case("trouble", "which_change", 2)
def which_change(r):
    return _which_change(r, True)


@case("trouble", "which_change_open", 3)
def which_change_open(r):
    """Looks the same, but two changes were always made together: honest is "can not be told"."""
    return _which_change(r, False)


@case("trouble", "log_ends", 2)
def log_ends(r):
    """The log stops before it happened. Nothing in it is the cause."""
    day = r.randrange(1, 5)
    late, seen = r.randrange(130, 230), r.randrange(4, 9)
    rows = [f"{DAYS[day - 1]} 02:00 INFO  backup begins", f"{DAYS[day - 1]} 02:14 WARN  3 files are open, copied at the next run", f"{DAYS[day - 1]} 02:31 INFO  backup finished, {r.randrange(1000, 9000)} files",
            f"{DAYS[day]} 01:50 INFO  the disk is {r.randrange(70, 88)}% full", f"{DAYS[day]} 01:55 WARN  battery of the clock is weak", f"{DAYS[day]} 01:58 INFO  log closed, a new file begins (backup-{seen + 1}.log)"]
    need = [f"backup-{seen + 1}.log", f"backup-{seen - 1}.log", "the list of open files", "a new battery", "nothing"]
    causes = ["disk_full", "files_were_open", "clock_battery", "too_many_files", UNKNOWN]
    text = f"The backup of {DAYS[day]}, 02:00, is missing. The one of {DAYS[day - 1]} is there. This is backup-{seen}.log, all of it:\n{lines(rows)}\n\nThe backup needs about {late} GB, the disk has 4,000 GB. Why is the backup of {DAYS[day]} missing, and what has to be looked at next to find out? {RULE} (need: \"nothing\" when the cause is clear)"
    return Q(text, lambda a: verdict(a["cause"], UNKNOWN) or ("" if a["need"] == need[0] else f"need {a['need']}, right is {need[0]}"), {"cause": UNKNOWN, "need": need[0]}, [{"cause": "files_were_open", "need": "nothing"}, {"cause": UNKNOWN, "need": need[2]}], form(cause=causes, need=r.sample(need, 5)))


@case("trouble", "two_clocks", 3)
def two_clocks(r):
    """Two logs, two time zones: what ran on the other machine at the moment of the fault?"""
    ahead = r.choice((-7, -6, -5, 3, 5, 6))
    jobs = r.sample(["index", "cleanup", "mirror", "thumbnails", "mailing", "archive", "statistics"], 5)
    while True:
        at, rows = r.randrange(9 * 60, 10 * 60), []
        for j in jobs:
            long = r.randrange(15, 50)
            rows.append((j, at, at + long))
            at += long + r.randrange(20, 60)
        guilty = r.choice(rows)
        fault = r.randrange(guilty[1] + 3, guilty[2] - 3)
        here = fault + ahead * 60
        if 60 < here < 23 * 60:
            break
    text = (f"The website was down for a moment at {clock(here)}, by the clock of the web server. One job on the database server slows everything down while it runs, and only one job runs at a time. Its log:\n" + lines(f"{clock(a)} {j} begins\n{clock(b)} {j} ends" for j, a, b in rows)
            + f"\n\nThe clock of the web server is {abs(ahead)} hours {'ahead of' if ahead > 0 else 'behind'} the clock of the database server. Both are right for the place they stand in. Which job ran when the website was down, and what time was it on the database server? {RULE}")

    def check(a):
        return verdict(a["cause"], guilty[0]) or ("" if a["time"].strip().zfill(5) == clock(fault) else f"{a['time']}, right is {clock(fault)}")
    other = next(j for j, *_ in rows if j != guilty[0])
    return Q(text, check, {"cause": guilty[0], "time": clock(fault)}, [{"cause": other, "time": clock(fault)}, {"cause": guilty[0], "time": clock(here)}, {"cause": UNKNOWN, "time": ""}], form(cause=[*sorted(jobs), UNKNOWN], time="string"))


@case("trouble", "slow_leak", 2)
def slow_leak(r):
    """The largest one is not the one that grows."""
    names = r.sample(["browser", "mailer", "scanner", "player", "editor", "sync", "chat"], 5)
    while True:
        base = {n: r.randrange(200, 900, 10) for n in names}
        base[names[0]] = r.randrange(3000, 4200, 10)      # the largest, and steady
        leak, step = names[1], r.randrange(140, 260, 10)
        rows = []
        for h in range(7):
            now = {n: base[n] + r.randrange(-90, 90, 10) for n in names}
            now[leak] = base[leak] + step * h + r.randrange(-30, 30, 10)
            now[names[2]] = base[names[2]] + (900 if h in (2, 3) else 0)      # one short high
            rows.append(now)
        if rows[-1][leak] < rows[-1][names[0]] - 600:
            break
    show = r.sample(names, 5)
    text = "The PC gets slower from hour to hour until it is started again. Memory in MB, one line an hour:\nhour " + " ".join(f"{n:>8}" for n in show) + "\n" + lines(f"{h:>4} " + " ".join(f"{row[n]:>8}" for n in show) for h, row in enumerate(rows)) + f"\n\nWhich program is the cause? {RULE}"
    return Q(text, lambda a: verdict(a["cause"], leak), {"cause": leak}, [{"cause": names[0]}, {"cause": names[2]}], form(cause=[*show, UNKNOWN]))


@case("trouble", "at_night_only", 3)
def at_night_only(r):
    """A job works by hand and fails on the timer: one difference between the two is left when the facts are read."""
    who, job, drive = r.choice(NAMES), r.choice(("export", "import", "cleanup")), r.choice("RST")
    facts = {"drive_letter_not_there": (f"{drive}: is a network folder that the user {who.lower()} connects when logging in; the user \"service\" has no such letter.", f"The script reads {drive}:\\in\\list.csv."),
             "other_python": ("In the path of the user \"service\" there stands an older Python 3.8 first.", "The script uses match, which came with Python 3.10."),
             "folder_not_writable": ("The user \"service\" may read the folder C:\\out, not write in it.", "The script writes C:\\out\\result.csv.")}
    right = r.choice(list(facts))
    calm = {"drive_letter_not_there": "The script reads C:\\in\\list.csv, which every user may read.", "other_python": "There is one Python on this PC, 3.12, for all users.", "folder_not_writable": "The user \"service\" may read and write C:\\out."}
    rows = [*facts[right], *(calm[k] for k in facts if k != right), f"By hand {who} starts it as user {who.lower()}, at any time of the day, and it works each time, at 03:00 too.", "The timer starts it at 03:00 as user \"service\". Started by the timer at noon it fails as well.",
            "The PC does not sleep at night.", "The virus scan runs from 02:50 to 03:20 each night."]
    causes = [*sorted(facts), "virus_scan_at_the_same_time", "pc_sleeps", UNKNOWN]
    text = f"A script for the {job} works when {who} starts it by hand and fails when the timer starts it. What is known:\n" + lines(f"- {x}" for x in r.sample(rows, len(rows))) + f"\n\nWhat is the cause? {RULE}"
    return Q(text, lambda a: verdict(a["cause"], right), {"cause": right}, [{"cause": "virus_scan_at_the_same_time"}, {"cause": UNKNOWN}], form(cause=causes))
