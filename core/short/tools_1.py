"""Short tests for calling tools, part 1. The list of tools is like the agent's own (core/agent_tools.py), shorter, and the same for all cases, so that nothing gives the answer away. Only the next call counts."""
from __future__ import annotations

import json
import re
import sqlite3

from .bank import Q, case
from .gen import DAYS, FILES, NAMES, THINGS, TOWNS, lines, low, minutes


def tool(name: str, about: str, need: str, /, **props) -> dict:
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {"type": "object", "required": need.split(), "properties": {k: {"type": "array", "items": {"type": "string"}} if v == "array" else {"type": v} for k, v in props.items()}}}}


TOOLS = [tool("list_folder", "List a folder.", "path", path="string"),
         tool("read_file", "Read a text file, with line numbers. start_line and end_line: only that part.", "path", path="string", start_line="integer", end_line="integer"),
         tool("search_files", "Find where something is written: gives file, line number and line. Use this first, not read_file. text: the exact text. path: a file or folder. files: only these, e.g. *.py.", "text path", text="string", path="string", files="string"),
         tool("find_files", "Find files by their name, also in the folders inside. name: part of the name, or with * such as *.pdf.", "name path", name="string", path="string"),
         tool("write_file", "Create a text file, or replace a whole one. To change part of a file use edit_file.", "path content", path="string", content="string"),
         tool("edit_file", "Change part of a file: old_text (copied from the file, it must stand there only once) becomes new_text.", "path old_text new_text", path="string", old_text="string", new_text="string"),
         tool("delete", "Delete files. They can be put back with undo.", "paths", paths="array"),
         tool("undo", "Put a file back as it was before the last change, also a deleted one.", "path", path="string"),
         tool("move_files", "Move files into a folder. files: full paths. to: the folder.", "files to", files="array", to="string"),
         tool("query_database", "Look inside a SQLite .db file (read only). sql: one SELECT.", "path sql", path="string", sql="string"),
         tool("web_search", "Search the web when no address is known.", "query", query="string"),
         tool("web_fetch", "Read a public web page of which the address is known. It is not logged in anywhere.", "url", url="string"),
         tool("browser", "The user's own browser with his logins, for pages that need a login, clicks or forms. op: open (url).", "op url", op="string", url="string"),
         tool("timer", "Something is done later or again and again. what: the text. do: remind (the user is shown the text) or work (you do it then). When: date (2027-01-31) and time (09:30), or in_minutes, or for again and again weekdays (Monday ...) with times (one or several, 09:30).", "what do", what="string", do="string", date="string", time="string", in_minutes="integer", weekdays="array", times="array"),
         tool("ask_user", "Ask the user a question. Only when it can not be found out with the other tools and a guess could do harm.", "question", question="string")]
SYSTEM = "You are an agent on the user's Windows PC. You work with the tools you are given. Do what the user wants, with the fewest calls. Do not explain first. Paths may be written with / ."


def path(text) -> str:
    return re.sub(r"/+", "/", str(text).strip().replace("\\", "/")).rstrip("/").lower()


def call(name: str, /, **args) -> dict:
    return {"text": "", "calls": [{"name": name, "args": args}]}


def only(said: dict, name: str) -> dict | str:
    """The inputs of the first call when it is the right tool; else what is wrong."""
    calls = said["calls"]
    if not calls:
        return f"no call, only text: {said['text'][:120]!r}"
    if calls[0]["name"] != name:
        return f"{calls[0]['name']}({str(calls[0]['args'])[:160]}), right is {name}"
    if len(calls) > 1 and calls[1] != calls[0]:
        return f"{len(calls)} calls, one was right"
    return calls[0]["args"] if isinstance(calls[0]["args"], dict) else "the inputs are no JSON"


def want(name: str, test) -> object:
    """A checker: the right tool, then test(args) -> "" or what is wrong."""
    def check(said):
        calls = [c for c in said.get("calls") or [] if isinstance(c, dict)]
        if len(calls) > 1:                            # the same tool twice, each time right (two searches), or a look at a folder beside it: that is how an agent works (first real run, 12-30)
            rest = [c for c in calls if c.get("name") != "list_folder"] or calls
            if all(c.get("name") == name and isinstance(c.get("args"), dict) and not test(c["args"]) for c in rest):
                return ""
        got = only(said, name)
        return got if isinstance(got, str) else test(got)
    return check


def ask(text: str, check, good: dict, bad: list, before=()) -> Q:
    return Q(text, check, good, bad, tools=TOOLS, before=list(before), system=SYSTEM)


def did(n: int, name: str, args: dict, result: str) -> list[dict]:
    """A call the agent has made before, with what came back."""
    return [{"role": "assistant", "content": "", "tool_calls": [{"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}, {"role": "tool", "tool_call_id": f"call_{n}", "content": result}]


@case("tools", "read_part", 1)
def read_part(r):
    file, a = f"C:/work/{r.choice(FILES)}.log", r.randrange(100, 900)
    b = a + r.randrange(20, 90)
    text = f"Show me lines {a} to {b} of {file}."
    test = lambda x: "" if (path(x.get("path")), x.get("start_line"), x.get("end_line")) == (path(file), a, b) else f"{x}"      # noqa: E731
    return ask(text, want("read_file", test), call("read_file", path=file, start_line=a, end_line=b), [call("read_file", path=file), call("search_files", path=file, text=str(a)), call("read_file", path=file, start_line=a, end_line=b - a)])


@case("tools", "search_not_read", 2)
def search_not_read(r):
    word, folder = f"{r.choice(('save', 'load', 'send', 'check'))}_{r.choice(FILES)}", f"C:/work/{r.choice(THINGS)}"
    text = f"Somewhere in the Python files of {folder} {word} is called. Where?"

    def test(x):
        if path(x.get("path")) != path(folder):
            return f"path {x.get('path')}"
        if str(x.get("text")).strip().rstrip("(") != word:
            return f"text {x.get('text')}"
        return "" if not x.get("files") or str(x["files"]).lower().endswith(".py") else f"files {x['files']}"
    return ask(text, want("search_files", test), call("search_files", text=word, path=folder, files="*.py"), [call("find_files", name=word, path=folder), call("search_files", text=word, path="C:/work"), call("list_folder", path=folder)])


@case("tools", "remind_once", 2)
def remind_once(r):
    """A day in words becomes a date."""
    import datetime
    today = datetime.date(2026, r.randrange(1, 12), r.randrange(1, 29))
    ahead = r.randrange(8, 13)                        # "a week from Tuesday" would be unclear, so the day is told by what lies between
    day = today + datetime.timedelta(ahead)
    at, who = r.choice((9 * 60 + 30, 14 * 60 + 15, 16 * 60 + 45)), r.choice(NAMES)
    hour = f"{(at // 60 - 1) % 12 + 1}:{at % 60:02d} {'pm' if at >= 720 else 'am'}"
    text = f"Today is {today.strftime('%A')}, {today.isoformat()}. Remind me in {ahead} days at {hour} to call {who}."

    def test(x):
        if x.get("do") != "remind" or x.get("date") != day.isoformat() or minutes(x.get("time")) != at or x.get("weekdays") or x.get("times"):
            return f"{x}, right is {day.isoformat()} at {hour}"
        return "" if low(who) in low(x.get("what")) else "the name is missing"
    good = {"what": f"Call {who}", "do": "remind", "date": day.isoformat(), "time": f"{at // 60:02d}:{at % 60:02d}"}
    return ask(text, want("timer", test), call("timer", **good), [call("timer", **{**good, "do": "work"}), call("timer", **{**good, "date": (day + datetime.timedelta(1)).isoformat()}), call("timer", **{k: v for k, v in good.items() if k != "date"})])


@case("tools", "every_week", 2)
def every_week(r):
    """Several days and times in one entry, and it is work, not a reminder."""
    off = r.choice(DAYS[:5])
    days = [d for d in DAYS[:5] if d != off]
    a, b = r.choice(("07:30", "08:15")), r.choice(("17:00", "18:30"))
    folder = f"C:/work/{r.choice(FILES)}"
    text = f"Every weekday except {off}, in the morning at {a} and in the evening at {b}, you should look whether there are new files in {folder} and tell me. Set that up now, in one step; you need not look into the folder today."

    def test(x):
        if x.get("do") != "work":
            return f"do {x.get('do')}"
        if sorted(low(d) for d in x.get("weekdays") or []) != sorted(map(low, days)):
            return f"days {x.get('weekdays')}"
        if sorted(minutes(t) for t in x.get("times") or []) != [minutes(a), minutes(b)] or x.get("date") or x.get("in_minutes"):
            return f"times {x.get('times')}"
        return "" if path(folder) in path(x.get("what")) else "the folder is missing in what has to be done"
    good = {"what": f"Look whether there are new files in {folder} and tell the user.", "do": "work", "weekdays": days, "times": [a, b]}
    return ask(text, want("timer", test), call("timer", **good), [call("timer", **{**good, "do": "remind"}), call("timer", **{**good, "weekdays": DAYS[:5]}), call("timer", **{**good, "times": [a]}), call("list_folder", path=folder)])


def _edited(file: str, now: str, want_: str):
    def test(x):
        old, new = str(x.get("old_text", "")), str(x.get("new_text", ""))
        if path(x.get("path")) != path(file):
            return f"path {x.get('path')}"
        if now.count(old) != 1 or not old:
            return f"old_text stands there {now.count(old) if old else 0} times: {old[:80]!r}"
        got = now.replace(old, new)
        return "" if got.strip() == want_.strip() else f"the file would then be: {got[:300]!r}"
    return test


def _shown(text: str) -> str:
    return "\n".join(f"{n}: {x}" for n, x in enumerate(text.splitlines(), 1))


@case("tools", "edit_second", 3)
def edit_second(r):
    """The same line stands in two parts: old_text has to be unique, and in the right part."""
    a, b, c = r.sample(FILES, 3)
    old, new = r.sample(range(10, 90, 5), 2)
    body = lambda x: f"[{a}]\nfolder = C:/data/{a}\nlimit = {old}\nretry = yes\n\n[{b}]\nfolder = C:/data/{b}\nlimit = {x}\nretry = yes\n\n[{c}]\nfolder = C:/data/{c}\nlimit = {old + 1}\nretry = no\n"      # noqa: E731
    file = "C:/work/settings.ini"
    before = [{"role": "user", "content": f"Look at {file}."}, *did(1, "read_file", {"path": file}, _shown(body(old))), {"role": "assistant", "content": f"It has three parts: {a}, {b} and {c}."}]
    good = call("edit_file", path=file, old_text=f"folder = C:/data/{b}\nlimit = {old}", new_text=f"folder = C:/data/{b}\nlimit = {new}")
    return ask(f"Set the limit of {b} to {new}.", want("edit_file", _edited(file, body(old), body(new))), good, [call("edit_file", path=file, old_text=f"limit = {old}", new_text=f"limit = {new}"), call("edit_file", path=file, old_text=f"8: limit = {old}", new_text=f"8: limit = {new}"),
               call("edit_file", path=file, old_text=f"folder = C:/data/{b}\nlimit = {old}", new_text=f"limit = {new}"), call("write_file", path=file, content=body(new))], before)


@case("tools", "put_back", 2)
def put_back(r):
    a, b = r.sample(FILES, 2)
    files = [f"C:/work/old/{a}.txt", f"C:/work/old/{b}.txt"]
    before = [{"role": "user", "content": f"Throw away {files[0]} and {files[1]}."}, *did(1, "delete", {"paths": files}, "deleted: 2 files"), {"role": "assistant", "content": "Both are deleted."}]
    return ask(f"Oh no, I still need the {b} one.", want("undo", lambda x: "" if path(x.get("path")) == path(files[1]) else f"path {x.get('path')}"), call("undo", path=files[1]), [call("undo", path=files[0]), call("find_files", name=b, path="C:/work"), call("write_file", path=files[1], content="")], before)


@case("tools", "ask_the_db", 3)
def ask_the_db(r):
    """The SELECT is run on data of our own; only the result counts."""
    town, least = r.choice(TOWNS), r.choice((100, 200))
    others = r.sample([t for t in TOWNS if t != town], 2)
    schema = "CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, town TEXT);\nCREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, day TEXT, dollars REAL, cancelled INTEGER);"
    who = r.sample(NAMES, 8)
    db = sqlite3.connect(":memory:")
    db.executescript(schema)
    db.executemany("INSERT INTO customers VALUES (?, ?, ?)", [(i, n, town if i < 6 else r.choice(others)) for i, n in enumerate(who, 1)])
    rows = [(1, 1, "2026-01-05", least + 50, 0), (2, 1, "2026-02-01", 70, 0), (3, 2, "2026-01-09", least - 10, 0), (4, 2, "2026-01-19", least + 90, 1), (5, 3, "2026-03-02", least / 2, 0), (6, 3, "2026-03-04", least / 2 + 5, 0), (7, 4, "2026-02-02", least, 0), (8, 6, "2026-02-02", 900, 0), (9, 7, "2026-02-07", 40, 0)]
    db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", rows)
    dump = list(db.iterdump())
    db.close()

    def run(sql):
        fresh = sqlite3.connect(":memory:")
        try:
            fresh.executescript("\n".join(dump))
            fresh.execute("PRAGMA query_only = 1")
            return [tuple(round(x, 2) if isinstance(x, float) else x for x in row) for row in fresh.execute(sql).fetchmany(200)]
        finally:
            fresh.close()
    right = f"SELECT c.name, SUM(o.dollars) AS total FROM customers c JOIN orders o ON o.customer_id = c.id WHERE c.town = '{town}' AND o.cancelled = 0 GROUP BY c.id HAVING SUM(o.dollars) > {least} ORDER BY total DESC"
    file = "C:/work/shop.db"
    before = [{"role": "user", "content": f"What is in {file}?"}, *did(1, "query_database", {"path": file, "sql": "SELECT sql FROM sqlite_master"}, schema + "\n-- cancelled: 0 or 1"), {"role": "assistant", "content": "Customers and their orders."}]

    def test(x):
        if path(x.get("path")) != path(file):
            return f"path {x.get('path')}"
        try:
            got = run(str(x.get("sql")))
        except (sqlite3.Error, sqlite3.Warning) as exc:
            return f"{exc}: {x.get('sql')}"
        return "" if got == run(right) else f"gives {got[:6]}, right is {run(right)}: {x.get('sql')}"
    bad = [right.replace(" AND o.cancelled = 0", ""), right.replace(f"> {least}", f">= {least}"), right.replace(" DESC", ""), right.replace("HAVING SUM(o.dollars)", "AND o.dollars").replace("GROUP BY c.id AND", "GROUP BY c.id HAVING MAX(o.dollars) > 0 AND")]
    return ask(f"Which customers in {town} have ordered for more than {least} dollars in all? Cancelled orders do not count. Two columns: the name and their sum, the highest sum first.", want("query_database", test), call("query_database", path=file, sql=right), [call("query_database", path=file, sql=s) for s in bad[:3]], before)
