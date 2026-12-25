"""THE RUNNER FOR LONG JOBS: 5 to 10 projects behind one message. core/planner.py makes the tree of items; here the app hands them out one by one.
All of them are done in ONE chat that goes on for ever (core/trail_one.py): what a closed item brought into it is taken out again, its result stays. Each item has its own inner trail (side trips, clipping: core/trail.py). What came out goes on to the later items (core/trail_close.py).
How the model is called, how tools run and how the user is asked is given from outside:
  worker(messages, tools) -> {"text", "think", "calls": [{"id", "name", "arguments"}]}      execute(call) -> text ("error: ..." = it failed)
  ask(question, shape, system) -> dict (a place of its own on the server)                    tell_user(question) -> his words, or None = he is away
Everything is in one JSON file, written after every turn and every call: Job(path, ...) with a file that is there goes on where it stood, also in the middle of an item."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import planner, plantree, trail_close, trail_view
from .loops.engine import Stopped
from .trail import NOTE, WANT, Trail, cut, flat, size
from .trail_chat import AGAIN, READS
from .trail_one import OneChat, closing_note, his_only

LOOK_EVERY = 12                                       # calls between two questions "is this still the step?"
STUCK = 3                                             # so often an item may get stuck, then the user is asked
INNER = 100000                                        # numbers of side trips in the picture, so they never meet those of the plan
LEAVE = {"type": "object", "required": ["is"], "properties": {"is": {"enum": ["go on with it", "leave it out"]}}}
FITS = {"type": "object", "required": ["why", "is"], "properties": {"why": {"type": "string", "maxLength": 240}, "is": {"enum": ["the plan still fits", "the plan must change"]}}}
DOING, WAITS, OVER, HALT, PAUSE, NOWAY = "working", "waits for the user", "finished", "stopped", "paused", "does not go on"


# ---------- a trail as data ----------
def pack(x):
    if isinstance(x, (set, frozenset)):
        return {"_set": sorted((pack(y) for y in x), key=str)}
    if isinstance(x, (list, tuple)):
        return [pack(y) for y in x]
    if isinstance(x, dict):
        return {k: pack(v) for k, v in x.items()} if all(isinstance(k, str) for k in x) else {"_pairs": [[pack(k), pack(v)] for k, v in x.items()]}
    return x if x is None or isinstance(x, (str, int, float, bool)) else str(x)


def unpack(x):
    if isinstance(x, list):
        return [unpack(y) for y in x]
    if isinstance(x, dict):
        if list(x) == ["_set"]:
            return set(unpack(x["_set"]))
        if list(x) == ["_pairs"]:
            return {unpack(k): unpack(v) for k, v in x["_pairs"]}
        return {k: unpack(v) for k, v in x.items()}
    return x


def dump(trail) -> dict:
    return {k: pack(v) for k, v in vars(trail).items() if k not in ("ask", "log")}


def fill(trail, d: dict):
    vars(trail).update({k: unpack(v) for k, v in d.items()})
    return trail


class Job(OneChat):
    """path: the file of this job. folder: where its notes lie; workers must be allowed to read there. root: the folder of the work. known: text, or a function that gives it (what lies in the folder, the system).
    show(job): called when something changed (publish() below). until(job, item) -> True: pause before this item.
    say(text): an answer for the user while it works. prove: a "make" step is sent back when core/trail.py says so (its open parts); nothing is sent back only to be proved (his word, 12-24 15:06): it is marked."""

    def __init__(self, path, ask, worker, execute, tell_user=lambda q: None, *, tools=(), folder=None, root: str = "", system: str = "", known="", window: int = 32000, most: int = 60, stopped=lambda: False,
                 log=lambda text: None, show=lambda job: None, pick_up=None, until=lambda job, item: False, want: bool = True, room: int = 36000, say=lambda text: None, prove: bool = True) -> None:
        self.path, self.folder = Path(path), Path(folder) if folder else Path(path).with_suffix("")
        self.ask, self.worker, self.execute, self.tell_user, self.log = ask, worker, execute, tell_user, log
        self.root, self.system, self.known_, self.window, self.most, self.stopped, self.show, self.pick_up_, self.until, self.room = str(root), system, known, window, most, stopped, show, pick_up, until, room
        self.tools = [*self.with_want(tools, want), AGAIN]
        self.extra = len(json.dumps(self.tools)) // 3
        self.outer, self.inner, self.cur = Trail(ask, log, window), None, None
        self.waiting, self.answers, self.status, self.seconds, self.turns = [], {}, "new", 0.0, 0
        self.say, self.prove = say, prove
        self.chat, self.parked, self.topics, self.topic, self.met, self.words = [], {}, [], 0, set(), []
        self.load()

    @staticmethod
    def with_want(tools, want: bool) -> list:
        """He says what he looks for in a file or a page, and only that comes back into his chat."""
        tools = json.loads(json.dumps(list(tools)))
        for x in tools if want else ():
            if x["function"]["name"] in ("read_file", "web_fetch"):
                p = x["function"]["parameters"]
                p["properties"]["want"], p["required"] = WANT, [*p.get("required", []), "want"]
        return tools

    # ---------- the file ----------
    def save(self) -> None:
        d = {"version": 1, "status": self.status, "seconds": round(self.seconds), "turns": self.turns, "waiting": self.waiting, "answers": {str(k): v for k, v in self.answers.items()}, "words": self.words, "chat": pack(self.chat), "parked": pack(self.parked), "topics": self.topics, "topic": self.topic, "met": pack(self.met), "outer": dump(self.outer),
             "current": {**{k: pack(v) for k, v in self.cur.items()}, "inner": dump(self.inner)} if self.cur else None}
        trail_view.save(self.path, d)

    def load(self) -> bool:
        d = trail_view.load(self.path, {})
        if not d.get("outer"):
            return False
        fill(self.outer, d["outer"])
        self.outer.window = self.window
        self.status, self.seconds, self.turns = d.get("status", ""), d.get("seconds", 0), d.get("turns", 0)
        self.waiting, self.answers = d.get("waiting") or [], {int(k): v for k, v in (d.get("answers") or {}).items()}
        self.words, self.chat, self.parked, self.topics, self.topic, self.met = [*(d.get("words") or []), *self.words], unpack(d.get("chat") or []), unpack(d.get("parked") or {}), d.get("topics") or [], d.get("topic", 0), set(unpack(d.get("met")) or ())
        c = d.get("current")
        if c and planner.get(self.outer, c["item"]) and any(m.get("_item") == c["item"] for m in self.chat):
            inner = c.pop("inner")
            self.cur = {k: unpack(v) for k, v in c.items()}
            self.inner = fill(trail_close.Inner(self.ask, self.log, self.window), inner)
            self.inner.quiet = bool(inner.get("quiet"))
            self.inner.window = self.window           # another model may be loaded by now
        return True

    def changed(self) -> None:
        self.save()
        try:
            self.show(self)
        except OSError:
            pass

    def known(self) -> str:
        return str(self.known_() if callable(self.known_) else self.known_)

    # ---------- how it begins ----------
    def begin(self, text: str, auto: bool = False) -> dict:
        """A new job. The plan is made in run(), so a stop while planning costs nothing."""
        if self.outer.items:
            raise ValueError("This job has begun already.")
        ready = bool(planner.listed(text))
        top = planner.take(self.outer, text) if ready else planner.begin(self.outer, text)
        top["planned_out"] = ready
        if auto and not ready and not planner.PLAN_IT.search(text):      # it simply begins. Three plans in a row for five small files got in their own way (12-24); a plan comes when he asks for one
            top.update(planned_out=True, detail=True, does=planner.act_of("make", text))
            self.outer.event("no plan: it can simply be done")
        self.his_words(text)
        self.topics, self.topic, self.met = [top["id"]], top["id"], {top["id"]}
        self.changed()
        return top

    def from_small(self, small, text: str = "", chat: list | None = None) -> dict:
        """A job that began small has grown (planner.grown): its trail becomes the past of a planned one. What is done stays done, what was begun is told, side trips and what was learnt stay.
        chat: the chat of the small job; it goes on, with his words in it and the work put away."""
        if self.outer.items:
            raise ValueError("This job has begun already.")
        out, old = self.outer, [i for i in small.items if not i["trip"]]
        text = text or "\n".join(small.said) or "\n".join(i["what"] for i in old)
        top = planner.begin(out, text)
        out.said, out.rows, out.kept, out.calls = list(dict.fromkeys([*small.said, *out.said])), list(small.rows), dict(small.kept), small.calls
        files = sorted({m[1] for r in small.rows if not r["bad"] for m in [re.match(r"call \d+: (?:changed|wrote|deleted) (.+?)(?:: |$)", r["text"])] if m})
        trips = [t for t in small.items if t["trip"]]
        learnt = " | ".join(t["learnt"] for t in trips if t["learnt"])
        file = self.note("0-before", "# What was done before the plan was made\n\nThe user: " + text + "\n\n## How it stands\n" + "\n".join(f"- {i['what']}: {i['state']}. {i['result']}" for i in old) +
                         "\n\n## What was learnt\n" + (learnt or "-") + "\n\n## Files that were changed\n" + ("\n".join(f"- {f}" for f in files) or "-") + "\n\n## Every call\n" + "\n".join(r["text"] for r in small.rows) + "\n")
        last = next((r["text"] for r in reversed(small.rows) if r["run"]), "")
        past = planner.child(out, top, "What was done before the plan was made", "make", his=True, done_when="")
        done, left = [i for i in old if planner.closed(i)], [i for i in old if not planner.closed(i)]
        for i in done:
            planner.child(out, top, i["what"], "make", short=i["short"], done_when=i["done_when"], his=True, state=i["state"], result=i["result"], learnt=i["learnt"], proof=i["proof"])
        planner.finish(out, past, cut(f"{'Files changed: ' + ', '.join(files) + '. ' if files else 'No file was changed. '}" + (f"The last command: {cut(last, 220)} " if last else ""), 430) + f" All of it: {file}", cut(learnt, 250), shown=True)
        past["trips"] = [{k: t.get(k) for k in ("what", "state", "result", "learnt", "why", "kind")} for t in trips]
        if len(left) > 1:                             # several wishes of his: each stays, and is split when its turn comes if it is a big one
            for i in left:
                begun = i["state"] in ("a part is missing", "changed") or i is left[0]
                x = planner.child(out, top, i["what"], "make", short=i["short"], done_when=i["done_when"], his=True, detail=not begun, does=planner.act_of("make", i["what"]), needs=[past["id"]])
                x["so_far"] = i["state"]
            planner.gates(out, top)
        top["planned_out"] = len(left) != 1
        if left:                                      # finish() closes a parent whose steps are all done: this one is not
            top.update(state="not started", result="", learnt="")
        self.keep_answers(small)
        self.start_chat()
        self.chat += his_only(chat or []) or [{"role": "user", "content": text, "_his": True}]
        self.chat.append({"role": "user", "content": f"{NOTE} The job has grown, so it gets a plan. What was done until now was put away: {past['result']}", "_note": past["id"]})
        self.topics, self.topic, self.met = [top["id"]], top["id"], {top["id"]}
        out.event(f"the job has grown: a plan is made. {len(done)} items were done already, {len(left)} are open")
        self.changed()
        return top

    def make_plan(self, top) -> None:
        made = planner.plan(self.ask, self.outer, top, self.known())
        past = next((k for k in planner.kids(self.outer, top) if k["what"] == "What was done before the plan was made"), None)
        for x in made if past else ():
            if x is not past and not planner.closed(x):
                planner.need(self.outer, x, past["id"])
        if past and not made:                         # one step is no plan, but the past must reach the worker
            x = planner.child(self.outer, top, top["what"], "make", done_when=top["done_when"], his=True, does=planner.act_of("make", top["what"]), needs=[past["id"]])
            planner.gates(self.outer, top)
            self.outer.event(f"no plan was needed: item {x['id']} is the rest of it")
        top["detail"], top["planned_out"] = not planner.kids(self.outer, top), True

    # ---------- the user ----------
    def questions(self) -> list[dict]:
        """What waits for him."""
        rows = [planner.get(self.outer, n) for n in self.waiting]
        return [{"id": i["id"], "question": planner.question(self.outer, i)} for i in rows if i and not planner.closed(i)]

    def answer(self, id_: int, text: str) -> None:
        """His answer to a question that waited. While the job runs it is taken up before the next turn."""
        self.answers[int(id_)] = str(text)
        if self.status != DOING:
            self.save()

    def take_answers(self) -> None:
        for n in list(self.answers):
            text, item = self.answers.pop(n), planner.get(self.outer, n)
            if item and not planner.closed(item) and text.strip():
                self.answered(item, text)

    def answered(self, item, text: str) -> None:
        planner.answer(self.outer, item, text)
        self.waiting = [n for n in self.waiting if n != item["id"]]
        for x in [x for x in self.outer.items if x["id"] == item.get("stuck_for") and not planner.closed(x)]:      # he was asked how it goes on
            got = trail_close.put(self.ask, f"A step does not go on:\n{x['what']}\n\nThe user was asked:\n{item['what']}\n\nHe answered:\n\"{cut(text, 1500)}\"\n\nShall the step be left out, or does he want it done (again, or in another way)?", LEAVE)
            x["stuck"] = 0
            if got.get("is") == "leave it out" and x["parent"]:
                for y in [x, *planner.under(self.outer, x)]:
                    if not planner.closed(y):
                        y.update(state="dropped", result=f"dropped: the user said: {cut(text, 200)}")
                self.outer.event(f"item {x['id']} is left out, he said so")
            elif got.get("is") == "leave it out":     # the whole job is one step, and he does not want it any more
                x.update(state="dropped", result=f"dropped: the user said: {cut(text, 200)}")
        self.changed()

    def ask_him(self, item) -> None:
        text = self.tell_user(planner.question(self.outer, item))
        if text is None or not str(text).strip():
            self.waiting.append(item["id"])
            self.outer.event(f"the user is away: item {item['id']} waits, the rest goes on")
            self.changed()
        else:
            self.answered(item, str(text))

    def corrected(self) -> None:
        """What he changed in the panel. Items he added get what the planner needs."""
        if self.pick_up_:
            self.pick_up_(self)
        top = next((i for i in self.outer.items if not i["trip"] and not i["parent"]), None)
        for i in self.outer.items:
            if not i["trip"] and not i.get("planned"):
                i.update({"kind": "make", "detail": True, "act": "", "allowed": None, "needs": [], "his": True, "planned": True, "order": i["id"], "does": planner.act_of("make", i["what"]), "parent": i["parent"] or (top["id"] if top is not i else None)})
                planner.gates(self.outer, planner.get(self.outer, i["parent"])) if i["parent"] else None

    # ---------- the loop ----------
    def run(self) -> str:
        """Until it is finished, waits for the user, or is stopped. Returns .status; call it again to go on."""
        t0 = time.time()
        self.status, self.waiting = DOING, []         # who was away is asked anew
        try:
            self.status = self.steps()
        except Stopped:
            self.status = HALT
        except BaseException:
            self.status = "broke off"
            raise
        finally:
            self.seconds += time.time() - t0
            self.changed()
        return self.status

    def steps(self) -> str:
        out, idle = self.outer, 0
        while True:
            if self.stopped():
                return HALT
            self.corrected()
            self.take_answers()
            self.take_words()
            if self.cur:
                self.work(planner.get(out, self.cur["item"]))
                continue
            for i in planner.blocked(out):            # he said no: another way, or nothing of it
                if not planner.closed(i):
                    no = next((g for g in (planner.get(out, n) for n in i["needs"]) if g and g.get("act") and g["allowed"] is not True and planner.closed(g)), None)
                    self.mark(i, planner.revise(self.ask, out, i, f"The user did not allow it. He said: \"{no['result'] if no else ''}\""))
                    self.changed()
            fresh = next((i for i in planner.kids(out, None) if not planner.closed(i) and i.get("planned_out") is False), None)
            if fresh:
                if self.until(self, fresh):
                    return PAUSE
                self.make_plan(fresh)
                self.changed()
            item = self.next_step()
            if not item:
                plantree.close_parents(out)
                if not out.open():
                    return OVER
                if planner.blocked(out) and idle < 5:
                    idle += 1
                    continue
                return WAITS if self.waiting else NOWAY
            idle = 0
            if self.until(self, item):
                return PAUSE
            if planner.root(out, item)["id"] not in self.topics[:1]:
                self.focus(planner.root(out, item))
            if item.get("kind") == "ask the user":
                self.ask_him(item)
            elif planner.kids(out, item):             # all its steps were dropped
                item.update(state="dropped", result="dropped: all its steps were dropped")
                self.changed()
            elif item.get("detail") is False:
                if not planner.split(self.ask, out, item, self.known()):
                    item["detail"] = True
                self.changed()
            else:
                self.open_item(item)

    def his(self, item) -> str:
        return planner.root(self.outer, item)["what"]

    def new_inner(self, item):
        t = trail_close.Inner(self.ask, self.log, self.window)
        t.quiet, t.pushed = item.get("kind") != "make", 2       # so often less it is sent back for a proof
        t.calls = t.looked = self.outer.calls         # the numbers of the calls go on through the whole chat
        t.news = True
        return t

    def open_item(self, item) -> None:
        if item["id"] in self.parked:
            return self.resume(item)
        self.inner = self.new_inner(item)
        self.inner.add(item["what"], short=item["short"], done_when=item["done_when"])
        text = self.begin_step(item)
        if item.get("so_far_note"):
            more = f"\nThis step was begun before. What was found then stands in {item['so_far_note']}: read it first."
            self.chat[-1]["content"] += more
            text += more
        self.cur = {"item": item["id"], "was": item["what"], "calls0": self.inner.calls, "drifts": 0, "drift_at": self.inner.calls, "back": 0, "empty": 0, "over": False, "seconds": 0.0, "turns": 0}
        self.outer.event(f"item {item['id']} begins: {item['short']}")
        self.log(f"\n# Item {item['id']}: {item['what']}\n\n{text}\n")
        self.changed()

    # ---------- one item ----------
    def tell(self, text: str) -> None:
        """Something for the worker, always at the end of its chat: what was sent stays as it is (the server's cache)."""
        text, last = text if text.startswith("[") else f"{NOTE} {text}", self.chat[-1]
        self.log(f"[to the worker] {text}\n")
        if last["role"] == "user" and not last.get("_his"):      # written a moment ago, not sent yet
            last["content"] += f"\n\n{text}"
        else:
            self.chat.append({"role": "user", "content": text})

    def work(self, item) -> None:
        c, t = self.cur, self.inner
        t0 = time.time()
        try:
            self.unfinished(c, t)
            while self.cur:
                if self.stopped():
                    raise Stopped()
                self.corrected()
                self.take_answers()
                if self.take_words():
                    return                            # another topic: this step is parked
                if planner.closed(item) or item["what"] != c["was"]:
                    what = "it is closed" if planner.closed(item) else "it begins anew"
                    self.outer.event(f"item {item['id']} was changed by the user while it was worked on: {what}")
                    self.keep_answers(t)
                    self.outer.calls = t.calls
                    self.put_away(item, f"The user changed step {item['id']} ({item['short']}): {what}. Its work was put away.", tail=False)
                    self.cur = self.inner = None
                    self.changed()
                    return
                last = self.chat[-1]
                if last["role"] == "assistant" and not last.get("tool_calls"):      # also after a restart: it had said its last word
                    self.ending(item, str(last.get("content") or ""))
                else:
                    self.turn(c, t)
                    if self.cur:
                        self.between(item)
                self.changed()
        finally:
            c["seconds"] += time.time() - t0
            if item["id"] in self.parked:
                self.parked[item["id"]]["cur"]["seconds"] = c["seconds"]
            if item.get("spent"):
                item["spent"]["seconds"] = round(c["seconds"])

    def unfinished(self, c: dict, t) -> None:
        """Cut off in the middle of a turn: the calls that have no answer get one, so nothing is done twice without a look."""
        m = next((k for k in range(len(self.chat) - 1, -1, -1) if self.chat[k]["role"] != "tool"), 0)
        calls = self.chat[m].get("tool_calls") or []
        have = {x.get("tool_call_id") for x in self.chat[m + 1:]}
        for n, call in enumerate(calls):
            if call["id"] not in have:
                got = "error: the app was stopped while this ran, nobody knows how far it came. Look how things stand before you do it again."
                t.note({"id": call["id"], **call["function"]}, got, self.root)
                self.chat.append({"role": "tool", "tool_call_id": call["id"], "content": got, "_call": t.calls})

    def turn(self, c: dict, t) -> None:
        clips = t.clips
        self.tidy()
        self.chat = t.fits(self.chat, self.extra)
        said = self.worker(t.sent(self.chat), self.tools)
        self.turns, c["turns"] = self.turns + 1, c["turns"] + 1
        text, calls = str(said.get("text") or ""), said.get("calls") or []
        t.words(text)
        self.log(f"## Item {c['item']}, turn {c['turns']} ({size(self.chat)} tokens{', clipped before it' if t.clips > clips else ''})\n" + (f"THINKS: {said['think'].strip()}\n\n" if str(said.get("think") or "").strip() else "") + (f"SAYS: {text.strip()}\n" if text.strip() else ""))
        if not calls:
            self.chat.append({"role": "assistant", "content": text})
            return
        for n, x in enumerate(calls):
            x["id"] = x.get("id") or f"c{self.turns}_{n}"
        self.chat.append({"role": "assistant", "content": text, "tool_calls": [{"id": x["id"], "type": "function", "function": {"name": x["name"], "arguments": x["arguments"] or "{}"}} for x in calls], "_calls": list(range(t.calls + 1, t.calls + 1 + len(calls)))})
        start, wants = len(self.chat) - 1, False
        self.save()
        for x in calls:
            got = self.call(x, t)
            self.log(f"CALL {t.calls + 1}: {x['name']} {x['arguments']}\n\n```\n{got[:4000]}\n```\n")
            self.chat.append({"role": "tool", "tool_call_id": x["id"], "content": got, "_call": t.calls + 1})
            wants = t.note(x, got, self.root) or wants
            self.save()
            if self.stopped():
                raise Stopped()
        self.chat = t.after(self.chat, wants, start)

    def call(self, x: dict, t) -> str:
        a = t.words_of(x)
        if x["name"] in READS and t.full(self.chat, self.extra):
            return "error: not read: your chat is full. Work with what you have, or say now what came out."
        if x["name"] == "look_again":
            n = a.get("call")
            return t.kept.get(n) or self.kept_answer(n) or "error: there is no such call" if type(n) is int else "error: say which call, as a number"
        want = str(a.pop("want", "") or "")
        got = str(self.execute({**x, "arguments": json.dumps(a, ensure_ascii=False)} if want else x))
        if want and not got.startswith("error:"):
            if x["name"] == "web_fetch":              # a page has no line numbers: they are only put on for the question
                got = "\n".join(f"{n}| {y}" for n, y in enumerate((y for y in got.split("\n") if y.strip()), 1))[:88000]
            got = t.focus(got, want, str(a.get("path") or a.get("url") or "").replace(self.root, "").strip("\\/") if self.root else str(a.get("path") or a.get("url") or ""))
            if x["name"] == "web_fetch":
                got = re.sub(r"(?m)^\d+\| ", "", got)
        most = max(6000, int(self.window * .3) * 3)   # one answer must never fill the whole chat
        return got if len(got) <= most else got[:most] + f"\n[the rest was left out: {len(got) - most} characters. Ask for the part that you need]"

    def between(self, item) -> None:
        """After a turn with calls: is it still the step, and is it enough?"""
        c, t = self.cur, self.inner
        if self.chat[-1]["role"] == "assistant":
            return
        used = t.calls - c["calls0"]
        if used >= self.most and c["over"]:
            self.ending(item, "")                     # it was told to stop and did not
        elif used >= self.most:
            c["over"] = True
            self.outer.event(f"item {item['id']}: {used} calls, it must come to an end")
            self.tell(f"This step has taken {used} calls, that is enough. Use no tool any more. Say now what came out, where it stands, and what is still missing.")
        elif t.calls - c["drift_at"] >= LOOK_EVERY and not t.trips():
            c["drift_at"] = t.calls
            self.drifts(item, trail_close.drift(self.ask, t, item, self.his(item)))

    def drifts(self, item, got: dict, words: str = "") -> bool:
        """True = it is not about the step, and that was dealt with: a note for the worker, the second time the item is closed as stuck."""
        c = self.cur
        self.inner.event(f"still the step? {got.get('is', 'no answer')}: {got.get('looks_at', '')}")
        if got.get("is") != trail_close.OFF:
            return False
        c["drifts"] += 1
        c["off"] = f"{got['looks_at']}: {got['why']}"
        self.outer.event(f"item {item['id']} DRIFTS ({c['drifts']}): {c['off']}")
        if c["drifts"] > 1 or c["over"]:
            self.stuck(item, f"The worker lost its way twice. It looked into: {c['off']}", words)
        else:
            self.tell(f"You are not on your step any more. You look into: {got['looks_at']}. Why that is wrong: {got['why']}\nYour step is still: {item['what']}\nDone when: {item['done_when'] or 'its result is there'}\nLeave the other thing and go back to this.")
        return True

    def ending(self, item, words: str) -> None:
        """The worker says it is ready."""
        c, t, kind = self.cur, self.inner, item.get("kind", "make")
        if not words.strip() and not c["over"] and c["empty"] < 2:
            c["empty"] += 1
            return self.tell("You said nothing. Go on with your step, or say in a few sentences what came out.")
        if c.pop("reply", False) and words.strip():   # he had asked something in between
            self.say(words.strip())
            return self.tell("The question is answered. Go on with your step.")
        if item.get("only_answer"):
            self.say(words.strip())
            return self.finish(item, {"state": trail_close.DONE, "facts": [], "result": cut(words, trail_close.RESULT), "learnt": "", "files": [], "missing": "", "shown": True}, words)
        if kind == "research" and not c["over"] and words.strip() and self.drifts(item, trail_close.drift(self.ask, t, item, self.his(item), words), words):
            return None
        if kind == "make" and self.prove and not c["over"]:
            more = t.finished()
            if more:
                return self.tell(more)
        got = trail_close.close_item(self.ask, t, item, words, self.room)
        again = c["back"] < 2 and not c["over"]
        self.inner.event(f"closing: {got['state']}, {sum(bool(f['call']) for f in got['facts'])} of {len(got['facts'])} statements shown{', missing: ' + got['missing'] if got['missing'] else ''}")
        if got["state"] == trail_close.HIS and c.get("asked", 0) < 3:
            c["asked"] = c.get("asked", 0) + 1
            return self.his_word(item, got, words)
        if got["state"] in (trail_close.NO, trail_close.HIS):
            return self.stuck(item, got["missing"] or cut(words, 400), words, got)
        if got["state"] == trail_close.PART:
            if again:
                c["back"] += 1
                return self.tell(f"The step is not done yet. Missing: {got['missing'] or item['done_when'] or item['what']}\nGo on with it. If it can not be done, say why.")
            return self.stuck(item, f"a part is missing: {got['missing']}", words, got)
        return self.finish(item, got, words)

    def note(self, name: str, text: str) -> str:
        """Into the folder of the job. Returns the place as the workers name it."""
        self.folder.mkdir(parents=True, exist_ok=True)
        file = self.folder / f"{re.sub(r'[^A-Za-z0-9]+', '-', name).strip('-').lower()[:50]}.md"
        file.write_text(text, encoding="utf-8")
        try:
            return file.relative_to(self.root).as_posix() if self.root else str(file)
        except ValueError:
            return str(file)

    def shut(self, item, got: dict, words: str, state: str = "", why: str = "") -> None:
        """The item is over: notes, side trips and times are kept, its work leaves the chat."""
        t, c = self.inner, self.cur
        # every way into this item writes its own notes, so what an earlier one found stays
        got["note"] = self.note(f"{item['id']}-{item['short'][:35]}{'-' + str(item['tries'] + 1) if item.get('tries') else ''}", trail_close.write_note(t, item, got, words, state))
        item["tries"] = item.get("tries", 0) + 1
        item["trips"] = [*item.get("trips", []), *({k: x.get(k) for k in ("what", "state", "result", "learnt", "why", "kind")} for x in t.items if x["trip"])]
        old = item.get("spent") or {}
        item["spent"] = {"calls": old.get("calls", 0) + t.calls - c["calls0"], "turns": old.get("turns", 0) + c["turns"], "clips": old.get("clips", 0) + t.clips, "seconds": round(c["seconds"])}
        self.outer.calls = t.calls
        self.keep_answers(t)
        self.step_over(item, closing_note(item, got, (c["calls0"] + 1, t.calls), why))
        self.cur = self.inner = None

    def finish(self, item, got: dict, words: str) -> None:
        learnt = " | ".join(dict.fromkeys(x for x in [got["learnt"], *(t["learnt"] for t in self.inner.items if t["trip"])] if x))
        self.shut(item, got, words)
        first = next((f for f in got["facts"] if f["call"]), None)
        item.update(facts=got["facts"], files=got["files"], note=got["note"], proof={"call": first["call"], "line": first["line"]} if first else None)
        planner.finish(self.outer, item, f"{got['result']} All of it: {got['note']}", cut(learnt, 400), shown=got["shown"])
        self.changed()
        if item.get("kind") in ("research", "decide", "try out") and not item.get("only_answer") and self.outer.open():
            self.fits(item)

    def fits(self, item) -> None:
        """Does what came out change the plan?"""
        top = planner.root(self.outer, item)
        rows = "\n".join("  " * (planner.level(self.outer, x) - 2) + planner.line(x) + f": {cut(x['what'], 200)}" for x in planner.under(self.outer, top) if not planner.closed(x))
        got = trail_close.put(self.ask, f"The user's words:\n\"{cut(top['what'], 3000)}\"\n\nWhat is still open in the plan:\n{cut(rows, 9000)}\n\nJust now item {item['id']} was done ({item['what']}). What came out:\n{item['result']}\n\n"
                              "Can the open items stay as they are? A headline that is worked out later is no reason to change. \"the plan must change\" = only when an open item is now wrong, impossible or not needed, or when a step is missing without which it does not go on.", FITS)
        if got.get("is") == "the plan must change" and top.get("turned", 0) < 15:
            top["turned"] = top.get("turned", 0) + 1
            planner.revise(self.ask, self.outer, item, f"{got['why']}\nIts result: {cut(item['result'], 900)}")
            self.changed()

    def mark(self, item, changed: list) -> None:
        """A question to him that came out of a stuck item: his answer goes back to that item."""
        for q in changed or []:
            if q is not item and q.get("kind") == "ask the user" and not q.get("act") and q["id"] in item["needs"]:
                q["stuck_for"] = item["id"]

    def stuck(self, item, why: str, words: str = "", got: dict | None = None) -> None:
        """It does not go on this way: the planner decides, after some times the user."""
        got = got or trail_close.close_item(self.ask, self.inner, item, words, self.room)
        got = {**got, "missing": why}
        self.shut(item, got, words, "it did not go on", why)
        item["so_far_note"], item["stuck"] = got["note"], item.get("stuck", 0) + 1
        self.outer.event(f"item {item['id']} does not go on ({item['stuck']}): {cut(why, 200)}")
        found = "; ".join(f["fact"] for f in got["facts"] if f["call"])
        reason = why + (f"\nWhat was found on the way: {cut(found, 700)}" if found else "")
        self.changed()
        if item["stuck"] >= STUCK or not item["parent"]:
            item["tried"] = [*item.get("tried", []), cut(why, 300)][-3:]
            self.mark(item, [planner.ask_him(self.outer, item, why)])
        else:
            self.mark(item, planner.revise(self.ask, self.outer, item, reason))
        self.changed()

    def his_word(self, item, got: dict, words: str) -> None:
        """The worker needs something that only the user knows."""
        question = got["missing"] or cut(words, 500)
        text = self.tell_user(question)
        self.outer.event(f"item {item['id']} asks the user: {cut(question, 200)} -> {'he is away' if not text else cut(text, 200)}")
        if text and str(text).strip():
            self.outer.said.append(str(text))
            return self.tell(f"[the user answers] {text}")
        self.park(f"it waits for an answer of the user: {cut(question, 200)}")
        q = planner.child(self.outer, planner.get(self.outer, item["parent"]), question, "ask the user", order=item.get("order", item["id"]) - .5, short=f"Ask the user: {cut(question, 65)}", done_when="the user has answered")
        planner.need(self.outer, item, q["id"])
        self.waiting.append(q["id"])                  # he was asked just now
        self.changed()


# ---------- the panel ----------
def picture(job, running: bool | None = None) -> dict:
    """The outer plan for core/trail_view.py, the side trips of a worker under its item. The current item is marked as begun, so the panel knows where it is."""
    from types import SimpleNamespace
    out, cur, rows, sure = job.outer, job.cur, [], set()
    tops = planner.kids(out, None)
    n = INNER
    for i in [x for k in tops for x in (k, *planner.under(out, k))]:
        now = bool(cur) and cur["item"] == i["id"]
        rows.append({**i, "state": "a part is missing" if now else i["state"]})
        if i.get("kind") == "ask the user" and planner.closed(i):
            sure.add(i["id"])                         # he said it himself
        for t in i.get("trips") or []:
            n += 1
            rows.append({"id": n, "parent": i["id"], "trip": True, "what": t["what"], "state": "closed" if t["state"] == "closed" else "dropped", "result": t.get("result") or "", "learnt": t.get("learnt") or "", "why": t.get("why") or ""})
        if now and job.inner:
            at = {}
            for t in job.inner.items:
                if t["trip"]:
                    at[t["id"]] = 2 * INNER + t["id"]
                    rows.append({**t, "id": at[t["id"]], "parent": at.get(t["parent"], i["id"])})
    inner = job.inner if cur else None
    events = [*out.events, *([{**e, **e} for e in inner.events] if inner else [])]
    like = SimpleNamespace(items=rows, said=out.said, events=events, calls=inner.calls if inner else out.calls, window=job.window, start=out.start)
    v = trail_view.view(like, job.chat or None, running=job.status == DOING if running is None else running, more=job.extra)
    for r in v["items"]:
        r["sure"] = r["sure"] or r["id"] in sure
    spent = [i.get("spent") or {} for i in out.items]
    v.update(clips=sum(s.get("clips", 0) for s in spent) + (inner.clips if inner else 0), job={"status": job.status, "questions": job.questions()})
    return v


def publish(base, chat: str, job) -> None:
    """For Job(show=...): the same file that the panel reads now."""
    try:
        trail_view.save(trail_view.place(base, chat), picture(job))
    except OSError:
        pass


def pick_up(base, chat: str, job) -> list[str]:
    """For Job(pick_up=...): his corrections in the panel. Those of side trips go to the worker's trail, the others into the plan."""
    path = trail_view.fix_place(base, chat)
    with trail_view._lock:
        fixes = trail_view.load(path, [])
        if not fixes:
            return []
        inside = lambda f: isinstance(f.get("item"), int) and f["item"] > INNER
        told = trail_view.apply_fixes(job.outer, [f for f in fixes if not inside(f)])
        if job.inner:
            told += trail_view.apply_fixes(job.inner, [{**f, "item": f["item"] - 2 * INNER} for f in fixes if inside(f)])
        trail_view.save(path, [])
    return told


# ---------- to be read ----------
def told(job) -> str:
    """The whole job for a person: the tree with results, side trips, times."""
    out = [f"{job.status}, {round(job.seconds)} s, {job.turns} turns, {job.inner.calls if job.inner else job.outer.calls} calls", ""]

    def walk(up, deep: int) -> None:
        for i in planner.kids(job.outer, up):
            pad, s = "  " * deep, i.get("spent")
            out.append(f"{pad}- {planner.line(i)} ({i.get('kind', 'his words')}" + (f"; {s['seconds']} s, {s['turns']} turns, {s['calls']} calls{', clipped ' + str(s['clips']) + ' times' if s['clips'] else ''}" if s else "") + ")")
            if i["result"] and not planner.kids(job.outer, i):
                out.append(f"{pad}  => {i['result']}")
            if i["learnt"] and not planner.kids(job.outer, i):
                out.append(f"{pad}  learnt: {i['learnt']}")
            out.extend(f"{pad}  side trip: {t['what']} -> {t.get('result') or t['state']}" for t in i.get("trips") or [])
            walk(i, deep + 1)
    walk(None, 0)
    return "\n".join(out + ([""] + [f"QUESTION {q['id']}: {q['question']}" for q in job.questions()] if job.waiting else []))
