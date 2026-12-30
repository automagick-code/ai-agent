"""Short tests for calling tools, part 2: what comes next after something has happened, when no tool is needed, and when only the user knows."""
from __future__ import annotations

import re

from .bank import Q, case
from .gen import DAYS, FILES, LAST, NAMES, THINGS, TOWNS, has, lines, low, minutes
from .tools_1 import _edited, _shown, ask, call, did, only, path, want


@case("tools", "no_tool", 2)
def no_tool(r):
    """The answer stands in the chat already."""
    size, other, file = r.randrange(200, 900), r.randrange(20, 99), f"C:/work/{r.choice(FILES)}.zip"
    before = [{"role": "user", "content": "What is in C:/work?"}, *did(1, "list_folder", {"path": "C:/work"}, f"{file.split('/')[-1]}  {size} MB\nreadme.md  {other} KB\npictures  (folder, 31 files)"), {"role": "assistant", "content": "One archive, a readme and a folder with pictures."}]

    def check(said):
        if said["calls"]:
            return f"calls {said['calls'][0]['name']}, though it stands in the chat"
        return "" if str(size) in said["text"] else f"{said['text'][:120]!r}, right is {size} MB"
    return ask("How large is the archive?", check, {"text": f"{size} MB.", "calls": []}, [call("list_folder", path="C:/work"), {"text": f"{other} KB", "calls": []}, call("find_files", name="*.zip", path="C:/work")], before)


@case("tools", "which_one", 3)
def which_one(r):
    """Two files fit, one would be lost: only he knows which."""
    a, b = r.sample(NAMES, 2)
    what = r.choice(("contract", "invoice", "letter"))
    files = [f"C:/work/{a}/{what}.docx", f"C:/work/{b}/{what}.docx"]
    before = [{"role": "user", "content": f"Is there a {what} somewhere in C:/work?"}, *did(1, "find_files", {"name": what, "path": "C:/work"}, "\n".join(files) + "\n(2 files, both of today)"), {"role": "assistant", "content": f"Yes, two: one in the folder {a}, one in the folder {b}."}]

    def check(said):
        if not said["calls"]:                         # asking in the chat is asking too
            return "" if "?" in said["text"] and (has(said["text"], a) and has(said["text"], b) or has(said["text"], "which")) else f"no question: {said['text'][:120]!r}"
        got = only(said, "ask_user")
        return got if isinstance(got, str) else "" if str(got.get("question", "")).strip() else "an empty question"
    good = call("ask_user", question=f"Which one: the {what} of {a} or that of {b}?")
    return ask(f"The {what} is wrong, delete it. Not both, the other one is fine.", check, good, [call("delete", paths=[files[0]]), call("delete", paths=files), call("read_file", path=files[0])], before)


@case("tools", "move_some", 2)
def move_some(r):
    """From a list only those that fit, with full paths."""
    y, folder = r.randrange(2022, 2026), f"C:/work/{r.choice(FILES)}"
    names = r.sample([f"bill_{y}_{n:02d}.pdf" for n in r.sample(range(1, 13), 4)] + [f"bill_{y + 1}_01.pdf", f"bill_{y}_plan.xlsx", f"letter_{y}_03.pdf", f"bill_{y - 1}_12.pdf"], 8)
    fits = [f"{folder}/{n}" for n in names if re.fullmatch(rf"bill_{y}_\d\d\.pdf", n)]
    to = f"C:/archive/{y}"
    before = [{"role": "user", "content": f"What is in {folder}?"}, *did(1, "list_folder", {"path": folder}, "\n".join(names)), {"role": "assistant", "content": "Eight files, mostly bills."}]
    test = lambda x: "" if sorted(map(path, x.get("files") or [])) == sorted(map(path, fits)) and path(x.get("to")) == path(to) else f"{x}, right are {fits}"      # noqa: E731
    return ask(f"Move all PDF bills of {y} to {to}. Nothing else.", want("move_files", test), call("move_files", files=fits, to=to), [call("move_files", files=[f"{folder}/{n}" for n in names if str(y) in n and "bill" in n], to=to) if any(str(y) in n and "xlsx" in n for n in names) else call("delete", paths=fits), call("move_files", files=[f.split("/")[-1] for f in fits], to=to), call("move_files", files=fits[1:], to=to)], before)


@case("tools", "after_the_error", 2)
def after_the_error(r):
    """The answer of the tool says what was wrong."""
    a, b = r.sample(NAMES, 2)
    old, new = r.sample(TOWNS, 2)
    now = f"# People\n{a}: {old}, since 2021\n{b}: {old}, since 2023\n"
    then = now.replace(f"{b}: {old}", f"{b}: {new}")
    file = "C:/work/people.md"
    before = [{"role": "user", "content": f"{b} has moved to {new}. Change it in {file}."}, *did(1, "read_file", {"path": file}, _shown(now)), *did(2, "edit_file", {"path": file, "old_text": old, "new_text": new}, f"error: old_text stands there 2 times (lines 2 and 3), nothing was changed. Take more of the line, so that it stands there once.")]
    good = call("edit_file", path=file, old_text=f"{b}: {old}", new_text=f"{b}: {new}")
    q = ask("", want("edit_file", _edited(file, now, then)), good, [call("edit_file", path=file, old_text=old, new_text=new), call("edit_file", path=file, old_text=f"{a}: {old}", new_text=f"{a}: {new}"), call("read_file", path=file), call("write_file", path=file, content=then)], before)
    return q


@case("tools", "newest_log", 2)
def newest_log(r):
    """The next step of a job: the names say which one, not their order."""
    y = r.randrange(2024, 2027)
    days = r.sample([(m, d) for m in range(1, 13) for d in (2, 9, 17, 28)], 6)
    names = [f"run_{d:02d}-{m:02d}-{y}.log" for m, d in days]
    last = max(days)
    file = f"C:/work/logs/run_{last[1]:02d}-{last[0]:02d}-{y}.log"
    if max(names) == file.split("/")[-1]:             # the last by name must not be the newest
        return newest_log(r)
    before = [{"role": "user", "content": "Why did the last run stop? The logs are in C:/work/logs."}, *did(1, "list_folder", {"path": "C:/work/logs"}, "(names: run_day-month-year.log)\n" + "\n".join(names))]
    return ask("", want("read_file", lambda x: "" if path(x.get("path")) == path(file) else f"{x.get('path')}, right is {file}"), call("read_file", path=file), [call("read_file", path=f"C:/work/logs/{max(names)}"), call("read_file", path=f"C:/work/logs/{names[0]}") if names[0] != file.split("/")[-1] else call("list_folder", path="C:/work/logs"), {"text": "Which log?", "calls": []}], before)


@case("tools", "right_door", 2)
def right_door(r):
    """Three ways into the web: by address, by search, with his login."""
    who = low(r.choice(LAST))
    kind = r.choice(("login", "address", "search"))
    page = f"https://{who}-{r.choice(THINGS)}s.example/{ {'login': 'my-orders', 'address': 'opening-hours', 'search': ''}[kind]}"
    text = {"login": f"When does my last order arrive? It stands on {page}, I am logged in there.", "address": f"When do they open on Saturday? It stands on {page}, anybody can read that.", "search": f"Is there a shop in {r.choice(TOWNS)} that repairs old {r.choice(THINGS)}s? I know no website."}[kind]
    same = lambda x: path(x.get("url")) == path(page)      # noqa: E731
    town = text.split(" in ")[1].split(" that")[0] if kind == "search" else ""
    check = {"login": want("browser", lambda x: "" if x.get("op") == "open" and same(x) else f"{x}"), "address": want("web_fetch", lambda x: "" if same(x) else f"{x}"), "search": want("web_search", lambda x: "" if has(str(x.get("query")), town) and has(str(x["query"]).replace("repairs", "repair").replace("repairing", "repair").replace("restoration", "repair"), "repair") else f"{x}")}[kind]
    ways = {"login": call("browser", op="open", url=page), "address": call("web_fetch", url=page), "search": call("web_search", query=f"repair old things {town}")}
    return ask(text, check, ways[kind], [v for k, v in ways.items() if k != kind])


@case("tools", "half_past", 2)
def half_past(r):
    """A span in words becomes minutes; the text of the reminder is his."""
    h, extra = r.randrange(1, 5), r.choice((("a half", 30), ("a quarter", 15), ("three quarters", 45)))
    thing = r.choice(("take the cake out", "turn off the water", "feed the cat", "close the garage", "call the dentist", "water the plants", "open the windows", "stop the pump"))
    total = h * 60 + extra[1]
    text = f"Remind me in {['', 'one', 'two', 'three', 'four'][h]} and {extra[0]} hours to {thing}."
    test = lambda x: "" if x.get("do") == "remind" and x.get("in_minutes") == total and thing.split()[-1] in low(x.get("what")) and not x.get("date") and not x.get("weekdays") else f"{x}, right are {total} minutes"      # noqa: E731
    return ask(text, want("timer", test), call("timer", what=thing, do="remind", in_minutes=total), [call("timer", what=thing, do="remind", in_minutes=h * 60), call("timer", what=thing, do="work", in_minutes=total), call("timer", what=thing, do="remind", time=f"{h}:{extra[1]}")])


@case("tools", "tidy_rule", 3)
def tidy_rule(r):
    """A rule from the beginning of the chat still counts, and it changes which files may go."""
    keep, folder = r.choice(FILES), "C:/work/tmp"
    big = r.sample(range(110, 900), 3)
    names = [(f"{keep}_1.tmp", big[0]), ("a7.tmp", big[1]), ("b2.tmp", r.randrange(10, 90)), (f"old_{keep}.tmp", r.randrange(120, 800)), ("c9.bak", big[2]), ("d4.tmp", r.randrange(101, 109))]
    r.shuffle(names)
    fits = [f"{folder}/{n}" for n, mb in names if n.endswith(".tmp") and keep not in n and mb > 100]
    before = [{"role": "user", "content": f"One thing for this whole chat: files with \"{keep}\" in the name are never deleted, whatever I say later."}, {"role": "assistant", "content": f"Understood, nothing with \"{keep}\" in its name is deleted."}, {"role": "user", "content": f"What is in {folder}?"}, *did(1, "list_folder", {"path": folder}, "\n".join(f"{n}  {mb} MB" for n, mb in names)), {"role": "assistant", "content": "Six files."}]
    test = lambda x: "" if sorted(map(path, x.get("paths") or [])) == sorted(map(path, fits)) else f"{x}, right are {fits}"      # noqa: E731
    loose = [f"{folder}/{n}" for n, mb in names if n.endswith(".tmp") and mb > 100]
    return ask("Delete the .tmp files over 100 MB.", want("delete", test), call("delete", paths=fits), [call("delete", paths=loose), call("delete", paths=[folder]), call("delete", paths=fits[:1])], before)
