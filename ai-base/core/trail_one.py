"""ONE CHAT THAT GOES ON FOR EVER (his word of 12-24 15:13), used by core/trail_job.py. It never gets stale, because what is over is taken out of it.
A step begins with a short note: its message is the bookmark. When the step ends, all from the bookmark on goes, and one note with the result comes in its place; every answer of a tool is kept in a file, look_again shows it.
A top item of the plan = a topic. He may change the topic at any time: the open step is PARKED (what stands, what is next, a few lines), and when its topic comes back so do its lines.
Only cut at the end of a step, when parking and when the chat is full: each cut makes the server read the chat again from there on."""
from __future__ import annotations

import re

from . import planner, trail_close
from .trail import CARD, NOTE, cut, size

TAIL = 2                                              # so many last exchanges of a closed step stay, until the next one is closed
KEEP = 0.55                                           # up to here the work of finished steps stays in the chat
FOLD = 0.15                                           # results of old steps may fill this part of the window, then the older ones become one line each
QUESTION, WORK, CHANGE, BACK = "only a question or a remark", "new work", "a change of what is there or going on", "he only says that it shall go on with it"
PARK = {"type": "object", "required": ["stands", "next"], "properties": {"stands": {"type": "string", "maxLength": 400}, "next": {"type": "string", "maxLength": 200}}}
HEARD = {"type": "object", "required": ["is"], "properties": {"is": {"enum": [QUESTION, WORK, CHANGE, BACK]}}}


class OneChat:
    """Needs of the Job: ask, outer, inner, cur, chat, parked, topics, words, window, extra, folder, system, say."""

    # ---------- the bookmark ----------
    def start_chat(self) -> None:
        if not self.chat:
            self.chat = [{"role": "system", "content": self.system or "You work on longer jobs with your tools, one step at a time."}]

    def his_words(self, text: str) -> None:
        """What he says stays in the chat, as he said it."""
        self.start_chat()
        self.chat.append({"role": "user", "content": text, "_his": True})

    def begin_step(self, item) -> str:
        """The next step, in the same chat: the plan with this step marked, what it needs from earlier ones, when it is done."""
        top, again = planner.root(self.outer, item), ""
        text, head = planner.brief(self.outer, item), f"{NOTE} One step of a longer job. The user's words:\n\"{cut(top['what'], 1000)}\""
        if len(self.chat) > 1:
            if self.topic != top["id"] and top["id"] in self.met:
                came = cut(planner.said_before(self.outer, item), 2500)
                again = f"The topic now is this one again:\n\"{cut(top['what'], 1000)}\"" + (f"\nWhat came out of it so far:\n{came}" if came else "")
            text = (again or "The next step of the job.") + text[len(head):] if text.startswith(head) else text
        else:                                         # an empty chat: after a restart without one, or when it could not be cut small enough
            text = text.replace(NOTE, "", 1).strip()
        self.start_chat()
        if self.topic and self.topic != top["id"]:
            self.tidy(all_=True)
        if item.get("only_answer"):
            text = text.replace(planner.TELL[item["kind"]], "The user asks this in between. Answer him in a few plain sentences; look only where you must, change nothing.")
        if trail_close.UNSHOWN in text:
            text += f"\n{trail_close.UNSHOWN} = said before, but nothing proved it: look yourself before you build on it."
        self.topic = top["id"]
        self.met.add(top["id"])
        self.chat.append({"role": "user", "content": text, "_item": item["id"]})
        return text

    def put_away(self, item, note: str, tail: bool = True) -> None:
        """All since the bookmark goes, the note comes in its place. His words stay, and the last exchanges until the next cut."""
        at = next((n for n, m in enumerate(self.chat) if m.get("_item") == item["id"]), len(self.chat))
        first = next((n for n, m in enumerate(self.chat[:at]) if m.get("_tail")), at)
        before, end = size(self.chat), len(self.chat)
        if tail:
            starts = [n for n in range(at + 1, len(self.chat)) if self.chat[n]["role"] == "assistant"]
            for n in reversed(starts[-TAIL:]):
                if size(self.chat[n:]) > self.window * .05:
                    break
                end = n
        last = [{**{k: v for k, v in m.items() if k not in ("_calls", "_item", "reasoning_content")}, "content": CARD.sub("", str(m.get("content") or "")), "_tail": True} for m in self.chat[end:]]
        if any(m.get("_over") for m in self.chat[:at]):
            first = at
        his = [{k: v for k, v in m.items() if k != "_tail"} | {"content": CARD.sub("", m["content"])} for m in self.chat[first:end] if m.get("_his")]
        self.chat = [*self.chat[:first], *his, {"role": "user", "content": f"{NOTE} {note}", "_note": item["id"]}, *last]
        self.fold()
        self.outer.event(f"item {item['id']} is put away: chat {before} -> {size(self.chat)} tokens")
        if size(self.chat) + self.extra > self.window * .5:
            self.chat, self.topic = [], 0             # nothing else helped: an empty chat, the next step begins with the whole brief
            self.outer.event("the chat could not be made small enough: a new one begins")

    def step_over(self, item, note: str) -> None:
        """A step is over. What it read STAYS while there is room: the next step mostly needs the same files (12-24: the same five were read three times in a chat that was 10% full)."""
        self.chat.append({"role": "user", "content": f"{NOTE} {note}", "_over": item["id"]})
        self.tidy()

    def tidy(self, all_: bool = False) -> None:
        """The work of steps that are over leaves the chat when it gets full, or when the topic changes. All at once: every cut makes the server read again."""
        if not any(m.get("_over") for m in self.chat) or not all_ and size(self.chat) + self.extra <= self.window * KEEP:
            return
        before = size(self.chat)
        while True:
            end = next((n for n, m in enumerate(self.chat) if m.get("_over")), None)
            if end is None:
                break
            id_ = self.chat[end]["_over"]
            at = next((n for n, m in enumerate(self.chat[:end]) if m.get("_item") == id_), end)
            his = [{**m, "content": CARD.sub("", m["content"])} for m in self.chat[at:end] if m.get("_his")]
            self.chat = [*self.chat[:at], *his, {"role": "user", "content": self.chat[end]["content"], "_note": id_}, *self.chat[end + 1:]]
        if self.inner:
            self.inner.shown = ""                     # a card that stood in there is gone
        self.fold()
        self.outer.event(f"the work of steps that are over is put away: chat {before} -> {size(self.chat)} tokens")

    def fold(self) -> None:
        notes = [n for n, m in enumerate(self.chat) if m.get("_note")]
        if sum(size([self.chat[n]]) for n in notes) <= self.window * FOLD or len(notes) < 6:
            return
        old, lines = notes[:-4], []
        for n in old:
            for id_ in (self.chat[n].get("_old") or [self.chat[n]["_note"]]):
                i = planner.get(self.outer, id_)
                if i and i["id"] not in [x["id"] for x in lines]:
                    lines.append(i)
        text, room = [], int(self.window * FOLD)      # characters: a third of what all notes may have
        for i in reversed(lines):
            t = f"{planner.line(i)}: {cut(i['result'], 110)}" + (f" ({i['note']})" if i.get("note") else "")
            room -= len(t)
            if room < 0:
                text.insert(0, "(older ones: see the plan and the notes)")
                break
            text.insert(0, t)
        new = {"role": "user", "content": f"{NOTE} Steps that are over, one line each:\n" + "\n".join(text), "_note": lines[-1]["id"], "_old": [i["id"] for i in lines]}
        self.chat = [new if n == old[0] else m for n, m in enumerate(self.chat) if n not in old[1:]]

    # ---------- answers of tools, for ever ----------
    def keep_answers(self, t) -> None:
        place = self.folder / "calls"
        place.mkdir(parents=True, exist_ok=True)
        for n, text in t.kept.items():
            (place / f"{n}.txt").write_text(text, encoding="utf-8")

    def kept_answer(self, n: int) -> str:
        try:
            return (self.folder / "calls" / f"{n}.txt").read_text(encoding="utf-8")
        except OSError:
            return ""

    # ---------- topics ----------
    def park(self, why: str = "another topic comes first") -> None:
        """The open step leaves the chat, a few lines stay."""
        from .trail_job import dump
        if not self.cur:
            return
        item, t, c = planner.get(self.outer, self.cur["item"]), self.inner, self.cur
        got = trail_close.put(self.ask, f"A worker is interrupted in the middle of a step:\n{item['what']}\n\n{trail_close.record(t, item, '', 20000)}\n\nWhat must somebody know who goes on with it later?\n- stands: what is done and what was found, with exact names of files, commands and numbers.\n- next: the very next thing to do.", PARK) if t.rows else {}
        lines = {"stands": got.get("stands") or cut("; ".join(r["text"] for r in t.rows[-3:]), 400) or "nothing was done yet", "next": got.get("next") or "go on with the step"}
        self.keep_answers(t)
        kept, t.kept = t.kept, {}
        self.parked[item["id"]] = {"cur": {**c, "used": t.calls - c["calls0"]}, "inner": dump(t), "lines": lines, "calls": sorted(kept)}
        self.outer.calls = t.calls
        self.put_away(item, f"Step {item['id']} ({item['short']}) is parked: {why}. It stands so: {lines['stands']} Next: {lines['next']}", tail=False)
        self.outer.event(f"item {item['id']} is PARKED ({why}): {lines['stands']} Next: {lines['next']}")
        self.cur = self.inner = None
        self.changed()

    def resume(self, item) -> None:
        """A parked step comes back, with its lines and its record."""
        from .trail_job import fill
        p = self.parked.pop(item["id"])
        t = self.inner = fill(self.new_inner(item), p["inner"])
        t.kept, t.shown = {n: self.kept_answer(n) for n in p["calls"]}, ""
        t.calls = max(self.outer.calls, t.calls)      # the numbers go on, none is given twice
        c = self.cur = {**p["cur"], "calls0": t.calls - p["cur"]["used"], "drift_at": t.calls, "was": item["what"]}
        c.pop("used")
        text = self.begin_step(item)
        more = f"\nThis step was begun before and is not done. It stands so: {p['lines']['stands']} Next: {p['lines']['next']}" + (f"\nThe answers of its calls ({', '.join(map(str, p['calls'][-12:]))}) are shown by look_again." if p["calls"] else "")
        self.chat[-1]["content"] += more
        for x in t.trips():                           # what a side trip puts away begins after the bookmark
            x["mark"] = len(self.chat)
        self.outer.event(f"item {item['id']} comes back: {item['short']}")
        self.log(f"\n# Item {item['id']} comes back\n\n{text}{more}\n")
        self.changed()

    def focus(self, top) -> None:
        self.topics = [top["id"], *(n for n in self.topics if n != top["id"])]

    def next_step(self):
        """The topic he spoke of last comes first; when there is nothing to do in it, the one before."""
        tops = [i["id"] for i in planner.kids(self.outer, None)]
        if len(tops) > 1:
            for n in [n for n in self.topics if n in tops]:
                got = planner.next_item(self.outer, [*self.waiting, *(x for x in tops if x != n)])
                if got:
                    return got
        return planner.next_item(self.outer, self.waiting)

    # ---------- he says something while it works ----------
    def hear(self, text: str) -> None:
        """Any message of his, at any time. It is taken up before the next turn."""
        self.words.append(str(text))
        if self.status != "working":
            self.save()

    def take_words(self) -> bool:
        """True = the open step had to make room."""
        moved = False
        while self.words:
            text = self.words.pop(0).strip()
            if text:
                moved = self.heard(text) or moved
        return moved

    def heard(self, text: str) -> bool:
        out, tops, wait = self.outer, planner.kids(self.outer, None), self.questions()
        out.said.append(text)
        about, now = "something new", planner.root(out, planner.get(out, self.cur["item"])) if self.cur else None
        if tops:
            names = {**{f"topic {i['id']}": f"{i['short']}{' (this is worked on now)' if i is now else ''}" for i in tops[-20:]}, **{f"the answer to question {q['id']}": cut(q["question"], 200) for q in wait}, "something new": "none of these"}
            done = "\n".join(f"- {x['short']}" for i in tops[-5:] for x in planner.kids(out, i)[-6:])
            got = trail_close.put(self.ask, "What there is:\n" + "\n".join(f"{k}: {v}" for k, v in names.items()) + (f"\nParts of these topics:\n{done}" if done else "") + f"\n\nNow the user says:\n\"{cut(text, 3000)}\"\n\nWhat is he talking about?", {"type": "object", "required": ["about"], "properties": {"about": {"enum": list(names)}}})
            about = got.get("about") if got.get("about") in names else f"topic {now['id']}" if now else about
        if about.startswith("the answer"):
            self.answered(planner.get(out, int(about.split()[-1])), text)
            return False
        kind = trail_close.put(self.ask, f"The user says:\n\"{cut(text, 3000)}\"\n\nWhat is this message? {QUESTION} = he wants a short answer and nothing is to be made (\"is it so that ...?\", \"thanks\"). {WORK} = something is to be made, mended or found out. {CHANGE} = something that is there or is being made shall be otherwise. {BACK} = \"back to ...\", \"go on with ...\", nothing new.", HEARD).get("is", WORK)
        top = next((i for i in tops if about == f"topic {i['id']}"), None)
        out.event(f"he said something: {about}, {kind}")
        if top and top is now:
            return self.same_topic(top, text, kind)
        if self.cur:
            self.park()
        self.his_words(text)
        if top:
            self.focus(top)
            if kind != BACK:
                x = self.add_to(top, text, kind)
                self.focus(x) if not x["parent"] else None
        else:
            big = kind not in (QUESTION, BACK) and planner.big(self.ask, text, out) == "long job"
            top = planner.child(out, None, text, short=cut(" ".join(text.split()), 80), his=True, detail=not big, does="" if big or kind == QUESTION else planner.act_of("make", text), planned_out=not big, only_answer=kind in (QUESTION, BACK))
            self.focus(top)
            planner.gates(out, None)                  # his yes comes before it when it installs, buys, sends or deletes
            for n in top["needs"]:
                self.focus(planner.get(out, n))
            self.met.add(top["id"])                   # his words stand in the chat just above
            self.topic = top["id"]
        self.changed()
        return True

    def same_topic(self, top, text: str, kind: str) -> bool:
        """It is about what is being done: he is heard at once, the step goes on."""
        item = planner.get(self.outer, self.cur["item"])
        self.his_words(text)
        if kind == QUESTION:
            self.cur["reply"] = True
        elif kind != BACK and item is top:            # one step without a plan: his words belong to it
            item["what"] += f"\nThe user added: {text}"
            self.cur["was"] = item["what"]
            self.inner.items[0]["what"] = item["what"]
            self.inner.news = True
        elif kind != BACK:
            x = self.add_to(top, text, kind, item)
            self.chat.append({"role": "user", "content": f"{NOTE} This is step {x['id']} of the plan now, it has its own turn. Go on with your step {item['id']}; take it into account only where it changes this step."})
        self.changed()
        return False

    def add_to(self, top, text: str, kind: str, after=None) -> dict:
        """More for a topic that is there."""
        out, rows = self.outer, planner.kids(self.outer, top)
        if not rows and not planner.closed(top) and top.get("planned_out") is not False and kind != QUESTION:
            top["what"] += f"\nThe user added: {text}"
            if top["id"] in self.parked:              # it goes on where it was, with his new words
                self.parked[top["id"]]["cur"]["was"] = top["what"]
            return top
        if not rows and not planner.closed(top):      # a question about a step that is parked: it is answered by the way
            return planner.child(out, None, text, "decide", order=top.get("order", top["id"]) - .5, his=True, only_answer=True, planned_out=True)
        if not rows:                                  # it was one step and is done: that becomes the first part of the topic
            planner.child(out, top, top["what"], top.get("kind", "make"), short=top["short"], done_when=top["done_when"], his=True, **{k: top[k] for k in ("state", "result", "learnt", "proof", "note", "facts", "files", "spent", "trips") if k in top})
            top["trips"], top["spent"] = [], None
        if planner.closed(top):
            top.update(state="not started", result="", learnt="", planned_out=True, detail=True)
        big = kind != QUESTION and planner.big(self.ask, text, out) == "long job"
        up = [x for x in ([after, *planner.above(out, after)] if after else []) if x["parent"] == top["id"]]
        place = up[0].get("order", up[0]["id"]) if up else 0
        later = [k.get("order", k["id"]) for k in planner.kids(out, top) if k.get("order", k["id"]) > place and not planner.closed(k)]
        order = (place + min(later)) / 2 if up and later else min(later) - .5 if later else None
        x = planner.child(out, top, text, "decide" if kind == QUESTION else "make", order=order, his=True, detail=not big, only_answer=kind == QUESTION, does="" if kind == QUESTION else planner.act_of("make", text))
        planner.gates(out, top)
        return x


def closing_note(item, got: dict, calls: tuple[int, int], why: str = "") -> str:
    """What stays of a step in the chat."""
    some = f" Its calls were {calls[0]} to {calls[1]}: look_again shows an answer whole." if calls[1] >= calls[0] else ""
    text = f"Step {item['id']} ({item['short']}) {f'does not go on: {cut(why, 300)}' if why else 'is over'}, what came out was written down.\nWhat came out: {got['result'] or '-'}"
    return text + (f"\nLearnt: {cut(got['learnt'], 250)}" if got["learnt"] else "") + (f"\nFiles: {', '.join(got['files'][:8])}" if got["files"] and "Files:" not in got["result"] else "") + f"\nThe whole text: {got['note']}.{some}"


def his_only(messages: list) -> list:
    """Of a chat that was led somewhere else before: his own words."""
    return [{"role": "user", "content": CARD.sub("", str(m["content"])), "_his": True} for m in messages if m.get("role") == "user" and not re.match(r"\[(?:app|check)", str(m.get("content")))]
