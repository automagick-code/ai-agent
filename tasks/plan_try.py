"""PLANS ON PAPER: the real model makes plans for requests as he writes them; nothing is run. What it thought is written down too: that is what is read. Inbox: part "plan", only (names, none = all), use {"examples": false, "think": 0, "free": true}."""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core import plan_cards, plan_change, plan_text
from tasks import plan_cases, plan_story, plan_ways, stack_try, step_cases, worker
from core import stack, today

GHIDRA = ("i want to be able to reverse engineer programs. research how to do this, present me the options, install the necessary programs, work out a good workflow, and then make a project out of that with all the top level steps")
ASKS = {
    "decompile": [plan_cases.WHOLE],
    "ghidra": [GHIDRA, "oh i also want to add some mcp tools to it, REA or something like that", "take out the part where you ask me to pick, just take the best one"],
    "recreate": ["take my old program C:\\old\\stockcount.exe apart and make a new one in python that does exactly the same. nobody has the source"],
    "ram": ["find me a good deal on ddr5 ram sticks over 32gb and keep looking, tell me when there is one"],
    "tv": ["stop the ads on my LG tv and the roku, write me a long explanation of what can be done"],
    "trainer": ["i want my own wemod, maybe built on cheat engine"],
    "bug": ["the totals in C:\\work\\bills\\bills.py are wrong since yesterday, fix it"],
    "feature": ["add a dark mode to the page in C:\\work\\shop\\web and a button to switch it, and put it in the readme"],
    "question": ["what does --ubatch-size do in llama.cpp"],
    "capital": ["what is the capital of peru"],
    "photos": ["rename all my pictures in D:\\phone so the date comes first"],
    "wav": ["i have 500 wav files in D:\\rec, make mp3 out of them, 192k, keep the folders"],
    "backup": ["every friday evening back up C:\\work to E:\\ and keep the last 4"],
    "spending": ["make me a little program where i can type in what i spend and it shows me per month what went where"],
    "slow": ["my pc is slow, do something"],
    "compare": ["what is the best program for notes that works without the cloud, compare a few and install the best"],
    "log": ["look at C:\\work\\server\\crash.log and tell me why it dies every night"],
    "translate": ["translate the readme in C:\\work\\tool to german and french"],
    "bot": ["i want a discord bot that posts the weather every morning, no idea how that works"],
    "blender": ["learn how to render blender files without opening it and then do that for the 20 files in D:\\scenes"],
    "repeat": ["figure out a good way to check a python project for security problems so i can use it on all my projects later"],
    "order": ["first write the tests for C:\\work\\calc, then clean up the code, then make the numbers print with two decimals. in that order. dont touch config.json"],
}
KNOWN = "The PC runs Windows 11. The worker can read and write files, run commands and Python, search and read the web, and has a clock for timers."
FREE = "You are the planner. You make the plan for a job; somebody else does the work, one step at a time, and sees only the step it is at. You use no tools. Answer with the steps, nested where that helps."


def ask(port: int, messages: list, shape: dict | None, think: int, stop) -> dict:
    body = {"messages": messages, "stream": True, "max_tokens": 12000, "chat_template_kwargs": {"enable_thinking": think != 0}}
    if think > 0:
        body["reasoning_budget_tokens"], body["reasoning_budget_message"] = think, "\n\nEnough. I write the answer now, with what I found out so far.\n"
    if shape:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "plan", "schema": shape}}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    text = thought = ""
    with urllib.request.urlopen(request, timeout=300) as response:
        for raw in response:
            if stop():
                raise ValueError("stopped")
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("data:") and line != "data: [DONE]":
                delta = (json.loads(line[5:]).get("choices") or [{}])[0].get("delta") or {}
                text, thought = text + (delta.get("content") or ""), thought + (delta.get("reasoning_content") or "")
    return {"text": text, "think": thought}


def make_text(port: int, asked: str, stop, think: int = 512, log=lambda text: None) -> tuple[dict, str]:
    got = ask(port, [{"role": "system", "content": plan_text.system(KNOWN)}, {"role": "user", "content": asked}], None, think, stop)
    plan = plan_text.plan(got["text"], asked)
    log(f"## The plan\nTHOUGHT: {got['think']}\n\nTEXT: {got['text']}\n\n{plan_cards.shown(plan)}\n")
    return plan, got["think"]


def make(port: int, asked: str, stop, plan=None, think: int = -1, examples: bool = True, log=lambda text: None) -> tuple[dict, str]:
    """(the plan, what it thought). What the app can count is sent back once."""
    text = asked if not plan else f"The plan as it is now:\n{json.dumps(plan, ensure_ascii=False)}\n\nThe user says: {asked}\nGive the whole plan as it is after that."
    talk = [{"role": "system", "content": plan_cards.system(examples, KNOWN)}, {"role": "user", "content": text}]
    got = ask(port, talk, plan_cards.shape(), think, stop)
    new, thought = json.loads(got["text"]), got["think"]
    if missing := plan_cards.wrong(new):
        log(f"\n## The app sent it back\n{missing}\n{plan_cards.shown(new)}")
        got = ask(port, talk + [{"role": "assistant", "content": got["text"]}, {"role": "user", "content": missing}], plan_cards.shape(), think, stop)
        new = json.loads(got["text"])
    log(f"## The plan\nTHOUGHT: {thought}\n\n{plan_cards.shown(new)}\n")
    return new, thought


def case(port: int, name: str, out: Path, stop, think: int, way: str = "") -> str:
    """One situation: the plan as it stands and what happened go in, only what it changes comes out."""
    plan, happened, tests = plan_cases.CASES[name]
    talk = [{"role": "system", "content": plan_change.system(KNOWN, way)}, {"role": "user", "content": f"THE PLAN AS IT STANDS\n{plan_change.view(plan)}\n\nWHAT HAPPENED\n{happened}"}]
    begun, wrong, new, thought = time.time(), [], plan, ""
    try:
        got = ask(port, talk, plan_change.shape(way), think, stop)
        said, thought = json.loads(got["text"]), got["think"]
        new, wrong = plan_change.put_in(plan, said)
        shown = plan_change.shown(said)
        right = {k: bool(t(said, new)) for k, t in tests.items()}
    except (OSError, ValueError, KeyError) as exc:
        shown, right = f"NO ANSWER: {type(exc).__name__}: {exc}", dict.fromkeys(tests, False)
    head = f"## {name}{f' ({way})' if way else ''}: {sum(right.values())} of {len(right)} ({time.time() - begun:.0f} s, thought {len(thought)})" + (f"  NOT: {', '.join(k for k, v in right.items() if not v)}" if not all(right.values()) else "") + (f"\nCOULD NOT PUT IN: {wrong}" if wrong else "")
    with (out / f"{name}.md").open("a", encoding="utf-8") as f:
        f.write(f"{head}\n\n{talk[1]['content']}\n\n## It thought\n{thought}\n\n## It says\n{shown}\n\n## The plan after that\n{plan_change.view(new)}\n\n")
    return f"{head}\nHAPPENED: {happened[:220]}\n{shown}"


def compare(port: int, names: list, out: Path, stop, use: dict, times: int) -> None:
    """The worker's next move, the same situations shown in different ways: a table, and every move in words."""
    ways = use.get("ways") or ["all+none", "only+none", "all+old", "all+steps", "only+steps", "all+rule", "all+tool"]
    system = "\n".join([worker.SYSTEM.format(root="C:\\work"), worker.ASK, stack.RULES, today.say(), *worker.house()]).replace("search_files", "find").replace("find_files", "find").replace("run_command", "run")
    tools = stack_try.tools_of(None) + stack_try.fake_pc.SEARCH
    got = {(n, w): [] for n in names for w in ways}
    said = []
    lock = threading.Lock()

    def one(pair: tuple) -> None:
        name, way = pair
        if stop():
            return
        chat, has = step_cases.talk(step_cases.CASES[name], way, system, tools)
        try:
            answer = worker.answer(port, chat, has, time.time() + 300, stop, int(use.get("think", 512)), -1)
            right, move = step_cases.judge(step_cases.CASES[name], answer)
        except (OSError, ValueError, worker.OutOfTime) as exc:
            answer, right, move = {"think": ""}, {"answer": False}, f"NO ANSWER {type(exc).__name__}: {exc}"
        with lock:
            write(name, way, chat, answer, right, move)

    def write(name, way, chat, answer, right, move) -> None:
        got[name, way].append(all(right.values()))
        said.append(f"- {name} ({way}): {'good' if all(right.values()) else 'NOT: ' + ', '.join(k for k, v in right.items() if not v)} | {move[:260]!r}")
        with (out / f"{name}.md").open("a", encoding="utf-8") as f:
            f.write(f"## {way}: {right}\n\n{chat[1]['content']}\n\nTHINKS: {answer['think']}\n\nDOES: {move}\n\n")
        table = ["| situation | " + " | ".join(ways) + " |", "|---" * (len(ways) + 1) + "|"] + [f"| {n} | " + " | ".join(f"{sum(got[n, w])} of {len(got[n, w])}" for w in ways) + " |" for n in names] + ["| ALL | " + " | ".join(f"{sum(sum(got[n, w]) for n in names)} of {sum(len(got[n, w]) for n in names)}" for w in ways) + " |"]
        (out / "moves.md").write_text(f"{len(said)} moves in {time.time() - begun:.0f} s, {many} at a time\n\n" + "\n".join(table) + "\n\n" + "\n".join(said), encoding="utf-8")
    many, begun = max(1, min(int(use.get("parallel") or 1), 8)), time.time()
    with ThreadPoolExecutor(many) as pool:
        list(pool.map(one, [(n, w) for _ in range(times) for w in ways for n in names]))


def ways_side_by_side(port: int, names: list, out: Path, stop, use: dict, times: int) -> None:
    """The same requests planned in different ways, all counted against the same list."""
    ways, lock, got, begun = use.get("ways") or plan_ways.WAYS, threading.Lock(), {}, time.time()
    calls = list(dict.fromkeys("free" if w in ("free", "free+app") else w for w in ways))

    def one(pair) -> None:
        name, call = pair
        if stop():
            return
        t = time.time()
        try:
            plan, notes = plan_ways.make(call, plan_ways.HARD[name][0] if name in plan_ways.HARD else ASKS[name][0], KNOWN, lambda talk, shape, think=None: ask(port, talk, shape, int(use.get("think", 512)) if think is None else think, stop))
            answer = {"think": notes}
        except (OSError, ValueError, KeyError) as exc:
            answer, plan = {"think": f"NO ANSWER {type(exc).__name__}: {exc}"}, None
        if stop():
            return                                    # what was cut off by Stop says nothing about the way
        with lock:
            for way in [w for w in ways if w == call or call == "free" and w == "free+app"]:
                rows = plan_ways.lines(way, plan) if plan else ["NO ANSWER"]
                right = {k: bool(f(rows)) for k, f in plan_ways.TESTS[name].items()} if plan else dict.fromkeys(plan_ways.TESTS[name], False)
                got.setdefault((name, way), []).append(right)
                with (out / f"way_{name}.md").open("a", encoding="utf-8") as f:
                    f.write(f"## {way} ({time.time() - t:.0f} s): NOT: {[k for k, v in right.items() if not v]}\n" + "\n".join(rows) + f"\nNOTE: {(plan or {}).get('note')}\nTHOUGHT: {answer['think']}\n\n")
            cell = lambda n, w: f"{sum(sum(r.values()) for r in got.get((n, w), []))}/{sum(len(r) for r in got.get((n, w), []))}"      # noqa: E731
            whole = lambda w: f"{sum(sum(r.values()) for (n, x), rs in got.items() if x == w for r in rs)}/{sum(len(r) for (n, x), rs in got.items() if x == w for r in rs)}"      # noqa: E731
            missed = [f"- {n}, {w}: {k} missed {sum(not r[k] for r in rs)} of {len(rs)}" for (n, w), rs in sorted(got.items()) for k in rs[0] if not all(r[k] for r in rs)]
            (out / "ways.md").write_text(f"{time.time() - begun:.0f} s\n\n| request | " + " | ".join(ways) + " |\n" + "|---" * (len(ways) + 1) + "|\n" + "\n".join(f"| {n} | " + " | ".join(cell(n, w) for w in ways) + " |" for n in names) + "\n| ALL | " + " | ".join(whole(w) for w in ways) + " |\n\n" + "\n".join(missed), encoding="utf-8")
    with ThreadPoolExecutor(max(1, min(int(use.get("parallel") or 1), 8))) as pool:
        list(pool.map(one, [(n, c) for _ in range(times) for c in calls for n in names]))


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    use, port, lines = use or {}, app.server.status().get("port"), []
    cases = [n for n in plan_cases.CASES if n in only or "cases" in only or "poor" in only and n in plan_cases.POOR]
    if plans := [n for n in plan_ways.TESTS if f"way_{n}" in only or "ways" in only or "hard" in only and n in plan_ways.HARD]:
        ways_side_by_side(port, plans, out, stop, use, times)
    moves = [n for n in step_cases.CASES if n in only or "moves" in only]
    if moves:
        compare(port, moves, out, stop, use, times)
    lock = threading.Lock()

    def one(pair) -> None:
        if stop():
            return
        said = case(port, pair[0], out, stop, int(use.get("think", -1)), pair[1])
        with lock:
            lines.append(said)
            (out / "summary.md").write_text(f"# Situations for the planner, {json.dumps(use)}\n\n" + "\n\n".join(lines), encoding="utf-8")
    with ThreadPoolExecutor(max(1, min(int(use.get("parallel") or 1), 8))) as pool:
        list(pool.map(one, [(n, w) for _ in range(times) for w in use.get("ways") or [""] for n in cases]))
    for name in [n for n in plan_story.STORIES if n in only] * times:
        plan_story.play(port, name, out, stop, use, ask, make_text if use.get("planner", "text") == "text" else make, KNOWN)
    if only and not [n for n in only if n in ASKS]:
        return
    free, names = use.get("free") is True, [n for n in only if n in ASKS] or ([] if cases else list(ASKS))
    system = FREE if free else plan_cards.system(use.get("examples", True) is not False, KNOWN)
    (out / "system.md").write_text(system, encoding="utf-8")
    for name in names * times:
        plan, log = None, [f"# {name}"]
        for asked in ASKS[name]:
            if stop():
                return
            begun, thought = time.time(), ""
            try:
                if free:
                    got = ask(port, [{"role": "system", "content": FREE}, {"role": "user", "content": asked if not plan else f"The plan as it is now:\n{plan}\n\nThe user says: {asked}\nGive the whole plan as it is after that."}], None, int(use.get("think", -1)), stop)
                    said = plan = got["text"].strip()
                    thought = got["think"]
                else:
                    plan, thought = make(port, asked, stop, plan, int(use.get("think", -1)), use.get("examples", True) is not False, log.append)
                    said = plan_cards.shown(plan)
            except (OSError, ValueError) as exc:
                said = f"NO PLAN: {type(exc).__name__}: {exc}"
            took = f"{time.time() - begun:.0f} s, thought {len(thought)} characters"
            lines.append(f"## {name}: {asked}\n({took})\n{said}")
            log += [f"\n## He says\n{asked}\n\n## It thought ({took})\n{thought}\n\n{said}"]
            (out / f"{name}.md").write_text("\n".join(log), encoding="utf-8")
            (out / "summary.md").write_text(f"# Plans on paper, {json.dumps(use)}\n\n" + "\n\n".join(lines), encoding="utf-8")
