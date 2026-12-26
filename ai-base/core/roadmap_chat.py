"""THE ROADMAP IN A CHAT: while he lists big things the model only collects them (no steps, no plan, no work); "let's do the login one" gives an ordinary plan for that one item; when that plan is through, "done" is proposed and he says it.
Called by web/api_agent.py before the work begins (before) and by core/stack_chat.py for each message of his (hear), each tool (holds, tool) and at the end (rest, offer, seen). The list: core/roadmap.py. What he means: core/roadmap_words.py."""
from __future__ import annotations

import re
import time

from . import approvals, planner, project_jobs, projects, roadmap, stack, steer
from . import roadmap_words as rw

READS = {"roadmap", "list_folder", "read_file", "search_files", "find", "find_files", "look_again", "step_finished", "note", "code", "query_database"}
COLLECT = """The user is collecting big things for the roadmap of this project. You only collect and sort: no work, no steps, no plan, no research, whatever the things are.
1. Call roadmap with op add, one entry for each separate big thing in his message; what belongs to one that is there already goes to it (to).
2. Then tell him in two or three sentences what is on it now. Ask at most two short questions in all, and only when you can not tell what a thing is. How it will be built is not asked now.
It ends when he says "that's all", or which one to begin."""
NAME = re.compile(r"^\W*(?:(?:call it|name it|it'?s|the project is|in|for)\s+)?[\"'\u201c]?([^\W_][\w .-]{1,38}?)[\"'\u201d.!]*\s*$", re.I)
NO_NAME = re.compile(r"^(?:yes|no|ok|okay|sure|go|stop|cancel|never ?mind|none|what|why|hello|hi|thanks?|that|this|let)\b", re.I)


class Road:
    def __init__(self, base, chat: str, on: bool = True) -> None:
        """on: False = the tool is switched off on the Tools page, then nothing of this happens."""
        self.base, self.chat, self.on = base, chat, on and bool(chat)
        self.sorted, self.his, self.only, self.quiet, self.note = {}, [], False, False, ""      # his: his messages; only: this reply collects; quiet: no plan is made for this message; note: goes under it

    def project(self):
        id_ = projects._chats(self.base).get(self.chat) if self.on else None
        return id_ if id_ is not None and projects.get(id_) else None

    def rows(self) -> list:
        id_ = self.project()
        return roadmap.items(self.base, id_) if id_ is not None else []

    def open(self) -> list:
        return [i for i in self.rows() if i["state"] in roadmap.OPEN]

    def collecting(self) -> bool:
        return self.on and bool(roadmap.chat(self.base, self.chat).get("on"))

    # ---------- what he means ----------
    def sort(self, text: str) -> tuple[str, dict | None]:
        if not self.on or not text.strip():
            return "", None
        asked = next((i for i in self.rows() if i.get("ask") == self.chat), None)
        if asked and rw.YES.match(text):
            return "closed", asked
        collecting = self.collecting()
        if item := rw.which(text, self.open()):
            return "begin", item
        if collecting and rw.ends(text):
            return "end", None
        if collecting and rw.BACK.match(text) and project_jobs.has_job(self.base, self.chat):
            return "back", None
        if rw.starts(text):
            return "start", None
        return ("collect" if collecting else "one" if rw.onto(text) else ""), None

    def before(self, access, text: str):
        """Generator, before the work begins: the two questions the app asks itself, and a job that is brought here. Returns "" = goes on as always, "collect" = no plan and no old job, "keep out" = the planner is not asked at all."""
        if not self.on:
            return ""
        kind, item = self.sort(text)
        if kind == "collect" and self.project() is None and not planner.said_new(text)[0] and not planner.SAID_IN.search(text) and (m := NAME.match(text)) and len(m[1].split()) <= 4 and not NO_NAME.match(m[1]):
            known = next((p for p in projects.listing() if p["name"].lower() == m[1].strip().lower()), None)
            if known:
                projects.OfChat(self.base, self.chat, None)._put(known["id"])
            elif (yield from approvals.wait({"summary": f"Make a project called \"{m[1].strip()}\"?", "detail": "The roadmap belongs to it.", "wait": 120})) is True:
                planner.folder_for(self.base, m[1].strip(), self.chat, access.trial)
        elif not kind and self.project() is not None and not self.chat.startswith("timer") and not project_jobs.has_job(self.base, self.chat) and (n := rw.many(text)) and not roadmap.chat(self.base, self.chat).get("asked"):
            roadmap.chat_set(self.base, self.chat, asked=True)
            yes = yield from approvals.wait({"summary": "Put these on a roadmap?", "detail": f"Your message seems to name {n} separate big things.\nAllow: they are only written down, in your words, and you choose later which one is built.\nDeny: the work begins as always.", "wait": 120})
            kind = "start" if yes is True else ""
        elif kind == "begin" and (p := self.elsewhere(item)) and not steer.busy(p["chat"]):
            try:
                project_jobs.take(self.base, p["chat"], self.chat)      # it was begun in another chat: its plan and results come here
                kind = "here"
            except ValueError:                        # this chat has a job of its own: hear() says so
                pass
        self.sorted[text.strip()] = kind, item
        return {"": "", "begin": "keep out", "here": "keep out", "closed": "keep out", "back": ""}.get(kind, "collect")

    def hear(self, text: str, s) -> str | None:
        """A new message of his, s = the place in the work (core/stack.py). Returns the words that count for the place; None = nothing of it is for the job that is open here."""
        first = text in self.sorted
        kind, item = self.sorted.pop(text) if first else self.sort(text)
        steps = bool(not s.over and s.here and (s.here["parent"] or s.kids(s.here)))      # a job with steps is open: it stays as it is
        self.quiet, self.only, self.note = bool(kind), kind in ("start", "collect") or kind == "one" and not steps and first, ""
        if (ask := next((i for i in self.rows() if i.get("ask") == self.chat), None)) and kind != "closed":
            self._item(ask["id"], ask="")             # he said something else: the question is over
        now = f"On it now: {roadmap.names(self.rows()) or 'nothing'}."
        if kind in ("start", "collect", "one"):
            if kind == "start":
                roadmap.chat_set(self.base, self.chat, on=True, asked=True)
            where = "" if self.project() is not None else "\nThis chat has no project yet, and a roadmap belongs to one. Ask him first how the project is called, nothing else; what he has listed is not lost, you add it then."
            self.note = (COLLECT if kind == "start" else "Still collecting for the roadmap: only roadmap add (or note, order, state), then one or two sentences. Wants he something done now instead: say that he ends the collecting with \"that's all\"." if kind == "collect"
                         else "This is for the roadmap only: put it there with roadmap add, do not begin with it and make no steps for it." + ("" if self.only else " Then go on with your step.")) + f"\n{now}{where}"
            s.nudges = 0
            return None if steps else text
        if kind == "closed":
            roadmap.state(self.base, self.project(), item["id"], "done")
            self.note = f"The app has done it already: \"{item['name']}\" is marked done on the roadmap. Say so in one sentence. {now}"
        elif kind in ("end", "back"):
            roadmap.chat_set(self.base, self.chat, on=False)
            self.note = "" if kind == "back" else f"The collecting is over, the app keeps the roadmap. {now} Tell him in one or two sentences what is on it, and that he can say \"let's do the ... one\" or click one at the right. Begin nothing by yourself."
            return text if kind == "back" or not steps else None
        elif kind == "here":
            self._begun(item)
            self.quiet = False
            return "go on"
        elif kind == "begin":
            mine = steps and (m := roadmap.MARK.search(s.path()[0]["what"])) and int(m[1]) == item["id"]
            if mine:                                  # it is the job of this chat
                self._begun(item)
                self.quiet = False
                return "go on"
            if self.elsewhere(item):
                self.note = f"\"{item['name']}\" is being worked on in another chat already. Do not begin with it here: tell him to click it on the roadmap at the right, that brings him there."
                return None if steps else text
            if steps or not first:
                self.note = f"This chat has an open job of its own, and a chat has one job at a time. Do not begin with \"{item['name']}\" here: tell him to click it on the roadmap at the right, then it gets a chat of its own."
                return None if steps else text
            if not s.over and s.here:                 # only talk was open
                s.shut(s.here, stack.DONE, "talked about it")
                s.over = True
            self._begun(item)
            self.note, self.quiet = self.brief(item), False
            return f"{text}\n\n{self.note}"
        return text

    def elsewhere(self, item: dict) -> dict | None:
        """The open plan for it in another chat."""
        p = roadmap.plan(self.base, item) if item["state"] == "working" else None
        return p if p and p["open"] and p["chat"] != self.chat else None

    def _begun(self, item: dict) -> None:
        roadmap.chat_set(self.base, self.chat, on=False)
        roadmap.state(self.base, self.project(), item["id"], "working", self.chat)

    def _item(self, id_, **what) -> None:
        roadmap.change(self.base, self.project(), lambda rows, _new: roadmap.one(rows, id_).update(what))

    def brief(self, item: dict) -> str:
        """The wish, for the planner and the worker."""
        words = "\n".join(f"\"{w['text']}\"" for w in item["words"])
        notes = "\n".join(f"- {n['text']}" for n in item["notes"])
        return (f"This is item {item['id']} of the project's roadmap: \"{item['name']}\". Make a plan for this one only, the other items stay where they are.\nHis own words about it:\n{words}" + (f"\nNotes since:\n{notes}" if notes else ""))

    def told(self) -> str:
        """Under his message, once."""
        text, self.note = self.note, ""
        return f"[The app] {text}" if text else ""

    # ---------- the tools ----------
    def holds(self, name: str) -> str:
        """While he collects no work begins. "" = go ahead."""
        return "" if name in READS or not (self.only or self.collecting()) else "The user is only collecting for the roadmap now, no work begins. Put it there with roadmap add, or tell him that \"that's all\" ends the collecting."

    def tool(self, args: dict, s, plan=None) -> str:
        """plan(s): asks the planner for the job that begins here."""
        op, id_ = str(args.get("op") or "list").lower(), self.project()
        if id_ is None:
            raise ValueError("This chat has no project yet, and a roadmap belongs to one. Ask the user how the project is called: \"new project called ...\", or the name of one that is there.")
        rows, newest = self.rows(), (self.his or [""])[-1]
        if op == "list":
            return "\n".join(roadmap.line(self.base, i) for i in rows) or "The roadmap is empty."
        if op == "add":
            return self.add(id_, args.get("items"))
        if op == "order":
            roadmap.order(self.base, id_, args.get("order") if isinstance(args.get("order"), list) else [])
            return f"The order is now: {roadmap.names(self.rows())}"
        item = roadmap.one(rows, args.get("item"))
        if op == "read":
            return roadmap.whole(self.base, item)
        if op == "note":
            if not str(args.get("text") or "").strip():
                raise ValueError("Say in text what was found out.")
            roadmap.note(self.base, id_, item["id"], args["text"])
            return f"Noted at \"{item['name']}\"."
        if op == "state":
            to = str(args.get("state") or "")
            if to not in rw.SAYS or not rw.SAYS[to].search(newest) or newest.strip().endswith("?") or to == "done" and re.search(r"\b(?:not|never|isn'?t|half|almost)\b[^.]{0,25}\b(?:done|finished|complete|ready)", newest, re.I):
                raise ValueError(f"Only the user changes that, and his last message does not say it. Ask him whether \"{item['name']}\" is {to or 'done'}.")
            roadmap.state(self.base, id_, item["id"], to)
            return f"\"{item['name']}\" is now: {roadmap.STATES[to]}."
        if op == "begin":
            if newest.strip().endswith("?") or not rw.MAY.search(newest) or (self.only and len(newest) > 200):
                raise ValueError(f"The user has not said that \"{item['name']}\" begins now. Ask him.")
            if self.elsewhere(item):
                raise ValueError("It is being worked on in another chat already. Tell him to click it on the roadmap at the right.")
            if s.over or not s.here or s.here["parent"] or s.kids(s.here):
                raise ValueError(f"This chat has an open job of its own. Tell him to click \"{item['name']}\" on the roadmap at the right: then it gets a chat of its own.")
            self._begun(item)
            self.only = self.quiet = False
            s.here.update(what=f"{s.here['what']}\n\n{self.brief(item)}", asked_plan=False)
            return f"{self.brief(item)}\n{plan(s) if plan else ''}".strip()
        raise ValueError("op is one of: list, read, add, note, order, state, begin.")

    def add(self, id_, asked) -> str:
        """His words are cut out of his messages by the app; what the model writes itself is only the name."""
        asked = [a for a in asked if isinstance(a, dict)] if isinstance(asked, list) else []
        if not asked:
            raise ValueError("Say in items which big things: name, and starts = the first words of his passage about it.")
        cut, done, wrong = rw.passages(self.his, asked), [], []

        def put(rows, new):
            for a, w in zip(asked, cut):
                name = str(a.get("name") or "")
                old = next((i for i in rows if w and any(x.get("of") == w["of"] and x.get("at") == w["at"] for x in i["words"])), None)
                if not w or old:
                    wrong.append(f"\"{name}\": " + (f"that passage is there already, as item {old['id']} {old['name']}" if old else "the user wrote nothing that begins like this. Copy the first words of his passage exactly"))
                    continue
                for i in rows:
                    for x in i["words"]:
                        rw.shorter(x, w)
                word = {**w, "when": time.time()}
                if a.get("to"):
                    i = roadmap.one(rows, a["to"])
                    i["words"].append(word)
                    done.append(f"added to {i['id']} {i['name']}")
                    continue
                rows.append({"id": new(), "name": roadmap.named(rows, name), "words": [word], "state": "idea", "notes": [], "chats": [], "at": word["when"]})
                done.append(f"{rows[-1]['id']} {rows[-1]['name']}")
        roadmap.change(self.base, id_, put)
        if not done:
            raise ValueError("Nothing was put on the roadmap. " + "; ".join(wrong))
        return f"On the roadmap, in his own words: {', '.join(done)}." + (f"\nNOT put there: {'; '.join(wrong)}." if wrong else "") + f"\nAll of it now: {roadmap.names(self.rows())}"

    # ---------- the end of a reply ----------
    def rest(self, text: str, s) -> bool:
        """It wrote to him while collecting: that is the end of the reply, nobody pushes it to go on. True = so it is."""
        if not (self.only or self.collecting()):
            return False
        if not s.over and s.here and not s.here["parent"] and not s.kids(s.here):
            s.shut(s.here, stack.DONE, stack.cut(" ".join(text.split()), stack.RESULT) or "collected")
            s.over = True
        return True

    def job(self, s) -> tuple[dict, dict] | None:
        """(the newest whole job of this chat, its item) when it came from the roadmap."""
        top = (s.kids(None) or [None])[-1]
        m = roadmap.MARK.search(top["what"]) if top else None
        item = m and next((i for i in self.rows() if i["id"] == int(m[1])), None)
        return (top, item) if item else None

    def seen(self, s) -> None:
        """How far it came is kept with the item: the chat may get another plan later."""
        if (got := self.job(s)) and got[1]["state"] == "working":
            roadmap.seen(self.base, self.project(), got[1]["id"], self.chat)

    def offer(self, s) -> str:
        """The work at an item has ended: "done" is proposed once, closing it is his."""
        got = self.job(s) if s.over else None
        if not got or got[1]["state"] != "working" or got[0].get("halted") or got[0].get("offered") or got[0]["state"] != stack.DONE:
            return ""
        top, item = got
        top["offered"] = True
        missed = sum(n["state"] == stack.MISSED for n in s.nodes if s.path(n)[0] is top)
        roadmap.note(self.base, self.project(), item["id"], f"Result: {top['result']}", self.chat)
        self._item(item["id"], ask=self.chat)
        return f"\n\nThe work on \"{item['name']}\" has ended" + (f", but {missed} step{'s were' if missed > 1 else ' was'} not done" if missed else "") + ". Is it done? Say \"yes, done\" or click it on the roadmap; until then it stays open there."
