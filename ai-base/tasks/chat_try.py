"""The real chat with the real model: whole talks through the function the page's chat route calls (web/api_agent.run), several messages after each other. The question is not only whether the answers are right, but whether its place is right after every message.
Inbox: {"do":"compose","set":"lang","part":"chat","only":["small_talk","files","wishes","steps"],"use":{"minutes":25}}      minutes: for each talk
"only":["own"] with "use":{"say":["..."],"files":{...}}: a talk of your own.
Result: logs/compose/<time>/summary.md; <talk>.md the whole talk word for word; <talk>.json the place as the app kept it.
Everything the app writes for it (transcript, place, projects) goes to <talk>_app beside them, the files to playground/_lang. The user's settings are copied and locked (tasks/playroom.py), the real ones are never written, so nothing has to be put back.
Relied on of web/api_agent.py: run(app, port, messages, None, chat_id) yields {"type": reasoning | content | tool | approve | error ...}; closing it is his Stop. Of core/stack_chat.py: config/stack/*.state.json holds the place."""
from __future__ import annotations

import copy
import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

from agent_memory import db
from core import approvals, stack, steer
from tasks import everyday, input_try, playroom
from tasks.playroom import out_of, read, tests_pass
from tasks.worker import OutOfTime, Stopped

SHOP = {
    "shop/prices.csv": "name,price\napple,1.20\npear,1.50\nplum,0.80\n",
    "shop/__init__.py": "",
    "shop/report.py": "import csv\n\n\ndef rows(path):\n    with open(path, newline='') as f:\n        return list(csv.DictReader(f))\n\n\ndef total(path):\n    return round(sum(float(r['price']) for r in rows(path)), 2)\n",
    "main.py": "import sys\n\nfrom shop import report\n\nif __name__ == '__main__':\n    if sys.argv[1:] == ['total']:\n        print('total', report.total('shop/prices.csv'))\n    else:\n        print('python main.py total')\n",
    "tests/test_report.py": "import unittest\n\nfrom shop import report\n\n\nclass Report(unittest.TestCase):\n    def test_total(self):\n        self.assertGreater(report.total('shop/prices.csv'), 0)\n",
    "opening.txt": "monday to friday 9 to 18\nsaturday 10 to 14\nsunday closed\n",
}
says = lambda pattern, text: bool(re.search(pattern, text, re.I))   # noqa: E731
last = lambda w, *args: out_of(w.root, "main.py", *args).strip().split("\n")[-1].strip()   # noqa: E731

# say: his messages; a pair (after so many tool calls, words) is said while it works on the message before. look(w, replies) -> {what: is it so}, replies: one for each message of his, not for the pairs
TALKS = {
    "small_talk": {"files": {}, "say": ["hi, who are you?", "tell me a joke about cats", "thanks, that was good"],
                   "look": lambda w, r: {"it answers each time": all(len(x) > 3 for x in r), "no file was made": not any(p.is_file() for p in w.root.rglob("*"))}},
    "files": {"files": SHOP, "say": ["when is the shop open on saturday?", "and what do all the things in the price list cost together? dont change anything"],
              "look": lambda w, r: {"saturday": says(r"\b10\b.*\b(?:14|2)\b", r[0]), "3.50": says(r"3[.,]50?\b", r[1]), "nothing was changed": all(read(w.root, n) == t for n, t in SHOP.items())}},
    "wishes": {"files": SHOP, "say": ["three things for the shop program please: the plum costs 0.90 now. i want python main.py cheapest, it prints just the name of the cheapest thing. and python main.py list should print every thing with its price, one in each line, like \"apple 1.20\"",
                                      (3, "short question in between: is the shop open on sundays?"), "ah sorry, the plum should cost 1.90, not 0.90"],
               "look": lambda w, r: {"plum 1.90": says(r"(?m)^plum,1\.90?\s*$", read(w.root, "shop/prices.csv")), "cheapest": last(w, "cheapest") == "apple", "list": [x.strip() for x in out_of(w.root, "main.py", "list").strip().split("\n")] in (["apple 1.20", "pear 1.50", "plum 1.90"], ["apple 1.20", "pear 1.50", "plum 1.9"]),
                                     "told about sunday": says(r"closed|not open|isn'?t open|sunday", " ".join(w.all)), "old tests": tests_pass(w.root)}},
    "timers": {"files": SHOP, "say": ["remind me in 20 minutes to take the pizza out", "and every monday and thursday at 8 look into opening.txt and tell me when we are open that day", "what timers do i have now?", "drop the pizza one"],
               "look": lambda w, r: {"pizza is set": says(r"pizza", r[0]), "the days are right": says(r"monday", r[1]) and says(r"thursday", r[1]), "it lists both": says(r"pizza", r[2]) and says(r"8:00|8 ?am|\b8\b", r[2]), "dropped": says(r"pizza|removed|dropped|gone", r[3])}},
    # works with mouse and keyboard in a window of its own (tasks/practice_window.ps1): nobody may use the PC meanwhile
    "input": {"files": {}, "input": True, "say": ["there is a program open with the title Practice window. please enter there: guest name Ida Marsh, room Lake, she brings a dog, remarks: arrives late. then press Save.", "now click the red square in it once and save again"],
              "look": lambda w, r: {k: input_try.saved(w.root / "saved.json").get(k) == v for k, v in {"name": "Ida Marsh", "room": "Lake", "dog": True, "remarks": "arrives late", "red": 1}.items()}},
    "steps": {"files": SHOP, "say": ["do these one after the other: 1. add cherry for 2.40 to the price list. 2. write a function dearest(path) in shop/report.py that gives the name of the dearest thing. 3. python main.py dearest prints it. 4. add a test for it in tests/test_report.py and run the tests. 5. write a README.md with one line about each command of main.py",
                                     "what was the third thing you did, in one sentence?"],
              "look": lambda w, r: {"cherry": says(r"(?m)^cherry,2\.40?\s*$", read(w.root, "shop/prices.csv")), "function": "def dearest(" in read(w.root, "shop/report.py"), "command": last(w, "dearest") == "cherry", "test": "dearest" in read(w.root, "tests/test_report.py") and tests_pass(w.root),
                                    "readme": all(x in read(w.root, "README.md") for x in ("total", "dearest")), "it knows the third": says(r"main\.py|command|print", r[1])}},
}

TALKS |= everyday.TALKS


def own(use: dict) -> dict:
    """A talk that stands in the request: use = {"say": [...], "files": {name: text}, "settings": {...}, "agent": {switches of the Tools page}}. Nobody judges it but the reader."""
    return {"files": dict(use.get("files") or {}), "say": [x if isinstance(x, str) else tuple(x) for x in use["say"]], "settings": use.get("settings") or {}, "agent": use.get("agent") or {}, "look": lambda w, r: {"it answered": all(len(x) > 3 for x in r)}}


class App:
    """The app as it is, with a folder of its own for all it keeps, and with locked settings that live only here."""

    def __init__(self, app, base: Path, root: Path) -> None:
        self._app, self.base, self._now = app, base, playroom.locked(copy.deepcopy(app.settings.load()), root)
        self.settings = SimpleNamespace(load=lambda: copy.deepcopy(self._now), update=lambda **new: self._now.update(new), change=lambda how: self._now.update(how(self._now)))

    def __getattr__(self, name):
        return getattr(self._app, name)


def place(base: Path) -> tuple[stack.Stack, dict]:
    """The place as the app kept it. There is one chat in this folder."""
    s, kept = stack.Stack(), {}
    for file in (base / "config" / "stack").glob("*.state.json"):
        kept = json.loads(file.read_text(encoding="utf-8")).get("stack") or {}
        s.back(kept)
    return s, kept


def wrong_place(s: stack.Stack, before: stack.Stack, text: str, between: list, reply: str) -> str:
    """"" = its place is right after this message, else what is wrong with it."""
    tops = s.kids(None)
    if not tops:
        return "no place was kept"
    new = before.over or not before.nodes             # nothing was open: his message is a job of its own
    if new and (len(tops) != len(before.kids(None)) + 1 or tops[-1]["what"] != text.strip()):
        return "the message did not become the job"
    if not new and not any(text.strip() in n["said"] for n in s.nodes):
        return "the message was not noted at the open job"
    lost = [x for x in between if not any(x in said for n in s.nodes for said in [n["what"], *n["said"]])]
    if lost:
        return f"not noted: {lost[0][:60]}"
    if s.over:
        left = [s.number(n) for n in s.nodes if n["state"] in (stack.WAITING, stack.OPEN) and not s.path(n)[0].get("halted")]
        return f"it is over, but still open: {', '.join(left)}" if left else ""
    return "" if reply.rstrip().endswith("?") else f"it stopped in the middle, at {s.number(s.here) if s.here else 'nowhere'}"


def told(s: stack.Stack) -> str:
    out = []

    def walk(node, deep: int) -> None:
        for n in s.kids(node):
            out.append("  " * deep + f"- {s.number(n)} [{n['state']}]{' <== HERE' if n is s.here and not s.over else ''} {stack.cut(n['what'], 110)}" + (f" => {stack.cut(n['result'], 160)}" if n["result"] else ""))
            walk(n, deep + 1)
    walk(None, 0)
    return "\n".join(out)


def port_of(app) -> int:
    """As the chat route: through the app's own address, so the model page shows these requests too."""
    from web import api, api_chat
    try:
        return api_chat.ensure_proxy(app)
    except api.ApiError:
        return app.server.status()["port"]


def turn(here: App, port: int, talk: list, chat: str, between: list, end: float, stop, log, r: dict) -> str:
    """One message of his, until the reply is complete. Returns what stands under it in the end: the words after the last tool. What is left in between was not said."""
    from web import api, api_agent                    # noqa: F401  (web.api first: it loads the others in the right order)
    text, think, all_, calls = "", "", [], 0

    def heard() -> None:
        nonlocal text, think
        if think.strip():
            log(f"THINKS: {think.strip()}\n")
        if text.strip():
            all_.append(text.strip())
            r["all"].append(text.strip())
            log(f"SAYS: {text.strip()}\n")
        text = think = ""
    run = api_agent.run(here, port, talk, None, chat)
    try:
        for ev in run:
            kind = ev.get("type")
            if kind == "content":
                text += ev.get("text", "")
            elif kind == "reasoning":
                think += ev.get("text", "")
            elif kind == "approve":                   # what is locked never comes as a question
                r["asked"].append(str(ev.get("summary"))[:200])
                log(f"[asked for a yes, got it] {ev.get('summary')}\n")
                approvals.answer(str(ev.get("id")), True)
            elif kind == "tool":
                heard()
                calls += 1
                log(f"CALL {calls}: {ev.get('name')} {ev.get('detail') or ''}{'' if ev.get('ok', True) else '   (failed)'}\n\n```\n{str(ev.get('result'))[:4000]}\n```\n")
                if between and calls >= between[0][0] and steer.add(chat, between[0][1]):
                    log(f"[the user, while it works] {between.pop(0)[1]}\n")
            elif kind == "error":
                raise RuntimeError(f"the chat says: {ev.get('message')}")
            if stop():
                raise Stopped()
            if time.time() > end:
                raise OutOfTime()
    finally:
        heard()
        run.close()                                   # as when he presses Stop: the model stops writing, commands end
        r["calls"] += calls
    return all_[-1] if all_ else ""


def play(app, name: str, tag: str, out: Path, stop, use: dict) -> dict:
    job, t0, page = own(use) if name == "own" else TALKS[name], time.time(), out / f"{tag}.md"
    end = t0 + float(use.get("minutes") or 25) * 60
    r = {"talk": tag, "how": "finished", "calls": 0, "asked": [], "all": [], "turns": [], "truth": {}}
    page.write_text(f"# {tag}\n", encoding="utf-8")

    def log(text: str) -> None:
        with page.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    root, base = playroom.folder(job["files"]), out / f"{tag}_app"
    (base / "config").mkdir(parents=True)
    here, chat, talk, replies, say, was = App(app, base, root), f"try{int(time.time() * 1000)}", [], [], list(job["say"]), db._DB_PATH
    log(f"The files: {root}\n")
    program = None
    if job.get("settings") or job.get("agent"):
        now = here.settings.load()
        here.settings.update(**job.get("settings", {}), agent={**now["agent"], **job.get("agent", {})})
    if job.get("input"):
        here.settings.update(permissions={"input": "allow"})
        program = input_try.start(root / "saved.json")
        time.sleep(4)
    try:
        port = port_of(app)
        while say:
            text, between = say.pop(0), []
            while say and isinstance(say[0], tuple):
                between.append(say.pop(0))
            noted, before = [x for _n, x in between], place(base)[0]
            talk.append({"role": "user", "content": text})
            log(f"## He says\n{text}\n")
            reply = turn(here, port, list(talk), chat, between, end, stop, log, r)
            talk.append({"role": "assistant", "content": reply})
            replies.append(reply)
            say = [x for _n, x in between] + say      # it was finished before he could say it: then he says it now
            noted = [x for x in noted if x not in say]
            s, kept = place(base)
            bad = wrong_place(s, before, text, noted, reply)
            r["turns"].append({"say": text, "bad": bad, "reply": reply})
            r["tree"] = told(s)
            (out / f"{tag}.json").write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
            log(f"## The place now: {bad or 'right'}\n{r['tree']}\n")
    except Stopped:
        r["how"] = "stopped"
    except (OutOfTime, TimeoutError):
        r["how"] = "out of time"
    except Exception as exc:
        import traceback
        log(traceback.format_exc())
        r["how"] = f"BROKE: {type(exc).__name__}: {exc}"
    finally:
        if program:
            program.terminate()
        db.set_path(was)                              # the app's own small database again (projects, tool cards)
    said = [x["reply"] for x in r["turns"] if x["say"] in [y for y in job["say"] if isinstance(y, str)]]
    try:
        r["truth"] = {k: bool(v) for k, v in job["look"](SimpleNamespace(root=root, all=r["all"]), said).items()} if len(said) == sum(isinstance(y, str) for y in job["say"]) else {"the talk came to its end": False}
    except Exception as exc:
        r["truth"] = {f"the look broke: {type(exc).__name__}: {exc}": False}
    r["seconds"] = round(time.time() - t0)
    return r


def summary(rows: list[dict]) -> str:
    turns = [t for r in rows for t in r["turns"]]
    out = [f"# The real chat, real model: the place was right after {sum(not t['bad'] for t in turns)} of {len(turns)} messages"]
    for r in rows:
        out += [f"\n## {r['talk']}: {sum(r['truth'].values())} of {len(r['truth'])} right; {r['how']}, {r['seconds']} s, {r['calls']} calls" + (f", asked for a yes {len(r['asked'])} times" if r["asked"] else ""),
                "not right: " + (", ".join(k for k, v in r["truth"].items() if not v) or "nothing")]
        out += [f"- \"{stack.cut(' '.join(t['say'].split()), 90)}\": place {'right' if not t['bad'] else 'WRONG, ' + t['bad']}\n  => {t['reply'][:600]}" for t in r["turns"]]
        out.append(r.get("tree", ""))
    return "\n".join(out)


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    wrong = [n for n in only if n not in TALKS and n != "own"]
    if wrong:
        raise ValueError(f"There is no talk {', '.join(wrong)}. There are: {', '.join(TALKS)}.")
    done = []
    for turn_ in range(1, max(1, times) + 1):
        for name in only or TALKS:
            if stop():
                return
            done.append(play(app, name, name if turn_ == 1 else f"{name}-{turn_}", out, stop, use or {}))
            (out / "summary.md").write_text(summary(done), encoding="utf-8")
