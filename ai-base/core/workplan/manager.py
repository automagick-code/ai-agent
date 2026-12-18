"""The plan of one reply: makes it, gives every tool call its place, decides when a step is done, and says what comes next."""
from __future__ import annotations

import json
import re

from agent_memory import db, events, tasks

from .. import ageing, alike, context_budget, errors, items, keeping, memo, projects, recall, steer, tasktree, toolkit
from ..policy import NotRun
from . import board, claims, keep, kinds, planner, proof, store, view

NUDGES = 2              # reminders in a row with nothing new done
KEEP_ON = re.compile(r"\b(?:shall|should|can|may) i\b[^?]{0,30}\b(?:continue|proceed|go on|go ahead|start|carry on|keep going)\b|\b(?:want|like) me to\b[^?]{0,15}\b(?:continue|proceed|go on|go ahead|start|carry on|keep going)\b", re.I)
GO_ON = {"yes", "y", "ok", "okay", "go", "go on", "go ahead", "continue", "keep going", "carry on", "resume", "finish", "do it", "yes please", "sure", "proceed"}


def _spec(name: str, about: str, required: str, **props) -> dict:
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {"type": "object", "required": required.split(), "properties": props}}}


_TEXT, _LIST = {"type": "string"}, {"type": "array", "items": {"type": "string"}}
GOAL = {"type": "string", "description": "what you want from this call, one sentence"}
TOOLS = [
    _spec("step_done", "The NOW step is answered or done. answer: the complete result (exact names, numbers, paths; the raw material is removed afterwards). proof: where it "
          "stands, such as \"call 12: 38, 60-62; call 14\". step: only to close another step than NOW.", "answer", answer=_TEXT, proof=_TEXT, step={"type": "integer"}),
    _spec("change_plan", "Add steps after the NOW step, or drop open ones. add: \"kind: what\" with kind one of " + ", ".join(kinds.KINDS) + ". drop: step numbers. why: one sentence.",
          "why", add=_LIST, drop={"type": "array", "items": {"type": "integer"}}, why=_TEXT),
    _spec("look_again", "Show an earlier tool answer of this chat again, without running anything. call: its number. lines: such as 40-80 (leave out for all).", "call",
          call={"type": "integer"}, lines=_TEXT),
]
MEMORY = _spec("memory", "What is saved from earlier jobs. op: search (text: words, or a number such as #32), drop (id; only when you proved it wrong), remember (text: the user's "
               "own words, only when the user asked to remember something). Results of this job are kept by the app: do not save them.", "op", op=_TEXT, text=_TEXT, id={"type": "integer"})
OWN = {"step_done", "change_plan", "look_again"}


def _what(args: dict) -> str:
    part = str(args.get("path") or args.get("command") or args.get("query") or args.get("url") or args.get("name") or args.get("text") or args.get("sql") or args.get("op") or "")
    if args.get("text") and args.get("path"):
        part = f"\"{args['text']}\" in {args['path']}"
    if args.get("start_line") or args.get("end_line"):
        part += f" lines {args.get('start_line') or 1}-{args.get('end_line') or 'end'}"
    if args.get("op") and args.get("name"):
        part = f"{args['op']} {args['name']}"
    return " ".join(part.split())[:200]


class Plan:
    def __init__(self, lt, base, history: list, specs: list, opt, ask=None, chat: str = "", ctx: int | None = None) -> None:
        self.lt, self.base, self.history, self.opt, self.ask, self.chat, self.ctx = lt, base, history, opt, ask, chat, ctx
        self.tools = {s["function"]["name"] for s in specs}
        self.message, self.mine, self.extra = "", False, ""            # extra: one line for the note, such as "Saved as #91"
        self.nudged, self.lied, self.tail, self._force = 0, 0, "", ""
        self.start = 0
        self.held: dict[str, int] = {}                                  # what was refused, how often
        self._found: dict = {}
        self.sealed = False                                             # the job is finished: nothing is asked any more
        memo.open_db(lt.file)
        store.open_db()

    def attach(self, history: list) -> None:
        """The full history, the very list the loop goes on writing to."""
        self.history, self.start = history, len(history)
        store.forget_after(self.chat, self.count())

    # ---------- what is there ----------
    def count(self) -> int:
        return sum(1 for m in self.history if m.get("role") == "tool")

    def steps(self) -> list[dict]:
        return store.steps(self.lt.goal_id) if self.mine else []

    def now(self) -> dict | None:
        return next((s for s in self.steps() if not s["done"]), None)

    def used(self) -> set[str]:
        return {c["tool"] for s in self.steps() for c in store.calls(s["id"])}

    def allowed(self) -> list[str]:
        hands = planner.hands_off(self.message)
        return [k for k in kinds.usable(self.tools) if not (hands and k == "change") and not (hands == "all" and k == "write" and not planner.target(self.message))]

    # ---------- the start of a reply ----------
    def begin(self, message: str) -> str:
        """A new message. Returns what to show the user about the plan ("" = nothing)."""
        self.message, word = message, message.strip().lower().rstrip(".!")
        open_job = store.unfinished(self.chat)
        if self.lt.continuing and any(not s["done"] for s in store.steps(self.lt.goal_id)):
            open_job, word = self.lt.goal_id, "continue"        # an unfinished job from another chat
        waiting = False
        if open_job is not None:
            step = next((s for s in store.steps(open_job) if not s["done"]), None)
            waiting = bool(step and step["kind"] == "ask") or db.get_setting(f"asked:{self.chat}") == str(open_job)
        db.set_setting(f"asked:{self.chat}", "")
        if open_job is not None and (word in GO_ON or self.lt.carry_on() or projects.GO_ON.search(message[:200]) or waiting):
            if self.lt.goal_id != open_job:
                self.lt.resume(open_job)
                self.lt.on_new_goal(open_job)
            self.mine = True
            with db.conn() as c:
                c.execute("UPDATE wp_jobs SET chat=? WHERE goal_id=?", (self.chat, open_job))
            step = self.now()
            if waiting and step["kind"] == "ask":
                store.close(step, f"The user answered: {message[:1200]}", "", "high")
                tasktree.advance(self.lt.goal_id)
            if word not in GO_ON and planner.needed(message):
                self._plan(message, self.steps())
            return board.plan(self.steps(), self.now())
        if planner.needed(message):
            self._open()
            self._plan(message, [])
            return board.plan(self.steps(), self.now()) if self.steps() else ""
        return ""

    def _open(self) -> None:
        """This message is a job of its own from here on."""
        if self.mine:
            return
        self.lt.start(self.message or "(no text)")
        self.lt.on_new_goal(self.lt.goal_id)
        store.job(self.lt.goal_id, self.chat, self.message)
        self.mine = True

    def _plan(self, message: str, have: list[dict]) -> None:
        rows = []
        if self.ask:
            try:
                rows = planner.make(self.ask, message, self.allowed(), self._project(), [s for s in have if not s["done"]])
            except Exception:                  # no plan from the model: the first tool call makes a step
                rows = []
        for kind, what in rows:
            store.add(self.lt.goal_id, kind, what)
        tasktree.advance(self.lt.goal_id)

    def _project(self) -> str:
        project = projects.get(self.lt.project_id)
        return (project["name"] + (f" (folder {project['root_path']})" if project["root_path"] else "")) if project else ""

    # ---------- the tools ----------
    def specs(self, specs: list) -> list:
        out = []
        for spec in specs:
            f = spec["function"]
            if f["name"] == "memory":
                out.append(MEMORY)
            elif f["name"] in kinds.WORK:
                p = f["parameters"]
                out.append(dict(spec, function=dict(f, parameters=dict(p, required=["goal", *p.get("required", [])], properties={"goal": GOAL, **p["properties"]}))))
            else:
                out.append(spec)
        return out + TOOLS

    def execute(self, run):
        """run: the real tools. Returns the function the loop calls."""
        def call(name: str, args: dict) -> str:
            goal = " ".join(str(args.pop("goal", "") or "").split())
            if name in OWN:
                return getattr(self, "_" + name)(args)
            if name == "memory":
                return self._memory(args, run)
            if name not in kinds.WORK or (name == "tool" and str(args.get("op") or "find") in ("find", "look", "undo", "change")):
                return run(name, args)
            return self._work(name, args, goal, run)
        return call

    def _hold(self, key: str, why: str, tool: str = "") -> bool:
        """Say no, with the next move. After the second no it goes through (False), so nothing can get stuck here."""
        self.held[key] = self.held.get(key, 0) + 1
        if self.held[key] > int(self.opt("plan.no")):
            return False
        if tool:
            self._force = tool
        raise NotRun(why)

    def _work(self, name: str, args: dict, goal: str, run) -> str:
        self._open()
        step = self._place(name, args, goal)
        self._guard(name, args, step)
        sig, again = store.signature(name, args), None
        if name in kinds.LOOK | kinds.WEB and not (name == "code" and args.get("op") == "live"):
            again = self._twice(sig)
        if again:
            return (f"You already did exactly this: call {again['number']} of this step, and nothing has changed since. Its answer stands above. Use it, "
                    "look at another part, or call step_done.")
        number, before = self.count() + 1, self._changes()
        try:
            result = run(name, args)
        except NotRun:
            raise
        except Exception as exc:
            ok = errors.harmless(name, args, str(exc))
            self._note(step, number, name, args, sig, goal, ok, False, str(exc))
            self.lt.checkpoint(name, args, ok, str(exc))
            raise
        self._note(step, number, name, args, sig, goal, True, name in ("write_file", "edit_file", "delete", "undo") or self._changes() not in ((), before), result)
        self.lt.checkpoint(name, args, True, result)
        self.nudged = 0
        return result

    changes = None                                    # set by api_agent: undo.Changes, knows which files changed

    def _changes(self) -> tuple:
        files = getattr(self.changes, "files", None) or ()
        return (getattr(self.changes, "id", ""), len(files)) if files else ()

    def _note(self, step, number, name, args, sig, goal, ok, changed, result) -> None:
        store.call(self.lt.goal_id, step["id"], self.chat, number, name, _what(args), sig, goal or step["title"], ok, changed, proof.gist(name, f"{goal} {step['title']}", str(result), ok))

    def _twice(self, sig: str) -> dict | None:
        """The same look-up in this step, with its answer still in sight and nothing changed since."""
        now = self.now()
        rows = store.calls(now["id"]) if now else []
        for i, c in enumerate(rows):
            if c["sig"] == sig and c["ok"] and not c["folded"] and not any(x["changed"] or x["tool"] in kinds.RUN for x in rows[i + 1:]):
                return c
        return None

    def _place(self, name: str, args: dict, goal: str) -> dict:
        """The step this call is for: the NOW step, or the open one whose kind fits better. Without a plan the call makes its own step."""
        steps, now = self.steps(), self.now()
        kind = kinds.of_tool(name, args)
        if not steps or not now:
            title = goal or " ".join(self.message.split())[:200] or f"{name} {_what(args)}"
            return self._step(store.add(self.lt.goal_id, kind if kind in self.allowed() else "check", title, by_app=True))
        fits = {"web": kinds.WEB, "change": kinds.CHANGE | kinds.RUN | kinds.LOOK, "write": {"write_file", "edit_file"} | kinds.LOOK, "check": kinds.RUN | kinds.LOOK,
                "find": kinds.LOOK | kinds.RUN, "understand": kinds.LOOK | kinds.RUN, "decide": kinds.LOOK, "ask": set()}
        later = next((s for s in steps if not s["done"] and s["n"] > now["n"]), None)
        if now["kind"] in ("write", "change") and later and kind not in ("write", "change") and name in fits[later["kind"]] and kinds.enough(now["kind"], store.calls(now["id"])):
            if now["kind"] == "write":                # it is written, and the next step has begun: tick it off
                self.close(now, self._did(now), "", "high", by_app=True)
                return later
            if later["kind"] == "check" and name in kinds.RUN:
                return later
        if name in fits[now["kind"]]:
            return now
        other = next((s for s in steps if not s["done"] and name in fits[s["kind"]] and s["kind"] in ({kind} | ({"write"} if kind == "change" else set()))), None)
        return other or now

    def _step(self, task_id: int) -> dict:
        tasktree.advance(self.lt.goal_id)
        return next(s for s in self.steps() if s["id"] == task_id)

    def _guard(self, name: str, args: dict, step: dict) -> None:
        if name not in ("write_file", "edit_file", "delete"):
            return
        hands, path = planner.hands_off(self.message), str(args.get("path") or "")
        goal_file = planner.target(self.message)
        asked = bool(goal_file) and path.replace("\\", "/").lower().endswith(goal_file.replace("\\", "/").lower().lstrip("./"))
        if hands and not asked and (hands == "all" or toolkit.is_code(path)):
            raise NotRun(f"The user said not to change {'code' if hands == 'code' else 'anything'} in this job. Leave {path} as it is and go on with the plan; mention in the result what you would change.")
        if step["kind"] not in ("change", "write", "check") and not step["by_app"]:
            self._hold(f"change {step['id']}", f"The plan has no step that changes files; NOW is {board.step_line(step)}. Did the user ask for this change? Yes: change_plan with "
                       f"add [\"change: what and where\"], then send this again. No: leave it, and go on with the NOW step.")
        if name == "write_file":
            tool = claims.false(str(args.get("content") or ""), self.tools, self.used())
            if tool:
                self._hold("claim", claims.say(tool) + " Then write the file with what you found.", tool)

    # ---------- closing a step ----------
    def _step_done(self, args: dict) -> str:
        steps, wanted = self.steps(), str(args.get("step") or "").strip().lstrip("#")
        step = next((s for s in steps if str(s["n"]) == wanted), None) if wanted else self.now()
        if step is None:
            return "There is no open step. " + ("All steps are done: tell the user the result." if steps else "No plan is needed here: answer the user.")
        if step["done"]:
            now = self.now()
            return f"Step {step['n']} was closed already. " + (f"NOW is {board.step_line(now)}" if now else "All steps are done: tell the user the result.")
        answer = str(args.get("answer") or args.get("finding") or args.get("result") or "").strip()
        calls = store.calls(step["id"])
        if len(answer) < 3:
            self._hold(f"answer {step['id']}", "answer is empty. Write what you found or did in this step, complete, with exact names and numbers.")
            answer = calls[-1]["gist"] if calls else "(no answer given)"
        tool = claims.false(answer, self.tools, self.used())
        if tool and store.refuse(step["id"]) <= int(self.opt("plan.no")):
            self._force = tool
            raise NotRun("The step stays open. " + claims.say(tool))
        sure = "high"
        if not kinds.enough(step["kind"], calls):
            said, tool = kinds.missing(step["kind"], calls, self.tools)
            tries = store.refuse(step["id"])
            failed = [c for c in calls if not c["ok"]]
            if tries <= int(self.opt("plan.no")) and len(failed) < 2:
                self._force = tool if not failed else ""
                raise NotRun(f"The step stays open: {said}. " + (f"Call {tool} now for: {step['title']}. " if tool else "") + "If it really cannot be done, call step_done again and say what is in the way.")
            sure = "unverified"
        return self.close(step, answer, args.get("proof"), sure)

    def close(self, step: dict, answer: str, where, sure: str, by_app: bool = False) -> str:
        calls, text, pointed = store.calls(step["id"]), "", True
        if step["kind"] in ("decide", "ask"):
            text, pointed = self._rests_on(step, f"{where or ''} {answer}")
        elif calls:
            text, pointed = proof.copy(answer, where, calls, view.raws(self.history))
        if sure == "high" and (by_app or not pointed) and step["kind"] in ("web", "find", "understand", "decide"):
            sure = "medium"
        store.close(step, answer[:int(self.opt("plan.answer"))], text, sure)
        number = self.count() + 1
        if not by_app:                                # the request to close it leaves the prompt together with the step
            store.call(self.lt.goal_id, step["id"], self.chat, number, "step_done", "", "", "", False, False, "")
        events.archive_task_events(step["id"])
        ageing.used(self.lt.file, answer)
        tasktree.advance(self.lt.goal_id)
        self.nudged = 0
        now = self.now()
        head = f"Step {step['n']} is closed" + (" as NOT VERIFIED" if sure == "unverified" else "") + "."
        return head + ("\nNOW: " + board.step_line(now) if now else "\nAll steps are done. Tell the user the result.")

    def _rests_on(self, step: dict, text: str) -> tuple[str, bool]:
        before = [s for s in self.steps() if s["done"] and s["id"] != step["id"] and s["sure"] != "dropped"]
        named = {int(n) for n in re.findall(r"\bsteps?\s*#?(\d+)", text, re.I)} | {int(n) for part in re.findall(r"\bsteps?\s+([\d,\s and]+)", text, re.I) for n in re.findall(r"\d+", part)}
        chosen = [s for s in before if s["n"] in named] or before
        return "\n".join(f"step {s['n']}: {' '.join(s['answer'].split())[:160]}" for s in chosen[:8]), bool(named & {s["n"] for s in before})

    # ---------- the other tools ----------
    def _change_plan(self, args: dict) -> str:
        self._open()
        why, said, steps, now = " ".join(str(args.get("why") or "").split()), [], self.steps(), self.now()
        drop = args.get("drop") if isinstance(args.get("drop"), list) else [args["drop"]] if args.get("drop") else []
        for n in drop:
            step = next((s for s in steps if str(s["n"]) == str(n).strip().lstrip("#")), None)
            if step and not step["done"]:
                store.close(step, store.DROPPED + (why or "no reason given"), "", "dropped")
                said.append(f"Dropped step {step['n']}.")
        add = args.get("add") if isinstance(args.get("add"), list) else [args["add"]] if args.get("add") else []
        allowed, have = self.allowed(), list(steps)
        for i, row in enumerate(add[:planner.MOST], 1):
            kind, what = kinds.split(row)
            twin = planner.twin(kind, what, have)
            if len(what) < 4:
                continue
            if twin:
                said.append(f"Not added, step {twin['n']} already asks that" + (": it is done, its result stands above." if twin["done"] else "."))
            elif kind not in allowed:
                said.append(f"Not added: \"{kind}\" is not possible here" + (" (the user said not to change it)." if kind in ("change", "write") else "."))
            elif len([s for s in have if not s["done"]]) >= 15:
                said.append("Not added: there are already 15 open steps. Finish some first.")
                break
            else:
                store.add(self.lt.goal_id, kind, what, after=now if now and not now["done"] else None, offset=i)
                have = self.steps()
                said.append(f"Added {kind}: {what[:120]}")
        tasktree.advance(self.lt.goal_id)
        return "\n".join(said or ["Nothing changed: give add or drop."]) + "\n" + board.plan(self.steps(), self.now())

    def _look_again(self, args: dict) -> str:
        n = int(re.sub(r"\D", "", str(args.get("call") or "0")) or 0)
        raw = view.raws(self.history).get(n)
        if raw is None:
            raise ValueError(f"There is no call {n}. The calls so far: 1 to {self.count()}.")
        wanted = [x for _c, lines, _q in proof.refs("lines " + str(args.get("lines") or ""), set()) for x in lines]
        rows = proof.table(raw)
        text = "\n".join(rows[x] for x in wanted if x in rows) if wanted else proof.body(raw)
        now = self.now()
        if now:                                       # it belongs to what is being worked on now
            store.call(self.lt.goal_id, now["id"], self.chat, self.count() + 1, "look_again", f"call {n}", "", "", False, False, "")
        return text[:24000] or "(those lines are not in that answer)"

    def _memory(self, args: dict, run) -> str:
        op, text = str(args.get("op") or "search").lower(), str(args.get("text") or "").strip()
        if op in ("remember", "add"):
            said = " ".join(str(m.get("content") or "") for m in self.history if m.get("role") == "user" and not view._app(m))
            if keep.quoted(text, said):
                return keep.save_wish(self.base, text, self.lt.goal_id if self.mine else None)
            return ("NOT saved: these are not the user's own words. remember is only for what the user asked to remember, word for word. Results of this job are kept by the app when their "
                    "step is closed.")
        if op == "update":
            return "Saved memories are not rewritten. If one is wrong and you proved it: op drop with its id. The app keeps the new result."
        if op == "drop":
            row = items._live(args.get("id"))
            if row and keeping.yours(row) and f"#{row['id']}" not in self.message and "forget" not in self.message.lower():
                return f"NOT dropped: #{row['id']} is the user's own. Only the user decides about it."
        return run("memory", {k: v for k, v in dict(args, op=op).items() if k in ("op", "id", "text")})

    # ---------- the prompt ----------
    def note(self) -> str:
        now = self.now()
        return board.note(store.message(self.lt.goal_id) if self.mine else self.message, self.steps(), now, store.calls(now["id"]) if now else [], self.tools, self._extra(now), self.mine)

    def _extra(self, now: dict | None) -> list[str]:
        out = []
        about = projects.note(self.lt)
        if about:
            out.append(about)
        if self.extra:
            out.append(self.extra)
        news = [str(m["content"])[len(steer.PREFIX):] for m in self.history[self.start:] if m.get("role") == "user" and str(m.get("content") or "").startswith(steer.PREFIX)]
        if news and self.mine:
            out.append(f"The user added while you worked: \"{news[-1][:400]}\". If that changes what has to be done and the plan does not have it yet: change_plan.")
        no = self._denied()
        if no:
            out.append("The user said no to: " + "; ".join(no) + ". Leave it. Do not ask for it again and do not try it another way.")
        clash = items.conflicts(self.lt.project_id)
        if clash:
            out.append("Saved memories that disagree. Do not choose yourself: ask the user which is right.\n" + "\n".join(clash[:2]))
        key = now["id"] if now else 0
        if key not in self._found:
            self._found = {key: self._helpful(now)}
        return out + self._found[key]

    def _denied(self) -> list[str]:
        """What the user refused since their last message. It must outlive the step it happened in."""
        asked, out = {}, []
        for m in self.history:
            if m.get("role") == "user" and not view._app(m):
                asked, out = {}, []
            for c in m.get("tool_calls") or []:
                asked[c.get("id")] = c["function"]
            if m.get("role") == "tool" and "NOT RUN: The user denied this" in str(m.get("content") or "") and m.get("tool_call_id") in asked:
                f = asked[m["tool_call_id"]]
                try:
                    out.append(f"{f['name']} {_what(json.loads(f['arguments'] or '{}'))}"[:160])
                except (ValueError, AttributeError):
                    out.append(f["name"])
        return list(dict.fromkeys(out))[-5:]

    def _helpful(self, now: dict | None) -> list[str]:
        """Memories and earlier results for this step: looked up once per step, so the note stays the same."""
        if self.steps() and not now:
            return []
        query = f"{now['title']} {self.message[:400]}" if now else self.message[:800]
        system = str(self.history[0].get("content") or "") if self.history and self.history[0].get("role") == "system" else ""
        out, bucket = [], memo.open_db(self.lt.file)
        rows = recall.search(bucket, query, self.lt.project_id, skip=system, limit=int(self.opt("plan.memories")), chars=1800)
        rows = [r for r in rows if r["scope"] in ("global", "project")]
        items.sent(r["id"] for r in rows)
        if rows:
            out.append("Saved memories that may help (check what can have changed; if one helped, name its # in your answer):\n" + "\n".join("- " + items.line(r) + keep.aged(r, self._root()) for r in rows))
        if now:
            earlier = keep.before(now, self.lt.goal_id)
            if earlier:
                out.append("Looked up in an earlier job (may be out of date):\n" + "\n".join(earlier))
        return out

    def _root(self) -> str:
        return projects.folder(self.lt)

    def fit(self, trim):
        """trim: the old emergency cut, for when even the short prompt is too long."""
        def build(messages: list, specs: list) -> list:
            note, now = self.note(), self.now()
            if self.ctx and now:
                limit = int(self.ctx * int(self.opt("plan.raw")) / 100)
                if view.too_big(messages, self.chat, note, specs, limit, int(limit * 0.6), store.calls(now["id"])):
                    note = self.note()
            sent = view.build(messages, self.chat, note)
            if sent and sent[0].get("role") == "system" and board.ABOUT not in str(sent[0]["content"]):
                sent[0] = dict(sent[0], content=f"{sent[0]['content']}\n\n{board.ABOUT}")
            if self.ctx and context_budget.estimate(sent, specs) >= self.ctx * self.lt.cut_at:
                sent = trim(sent, specs)
            return sent
        build.force, build.ending, build.rule = self.force, self.ending, "plan"
        return build

    def force(self) -> dict | str | None:
        """What the next answer must be: a call to this one tool, or (when several fit) any tool call. None = free."""
        tool, self._force = self._force, ""
        if not tool or tool not in self.tools | OWN or self.opt("plan.force") is not True:
            return None
        return {"type": "function", "function": {"name": tool}} if tool in kinds.WEB else "required"

    # ---------- the model wants to stop ----------
    def ending(self, text: str) -> tuple[str, str]:
        """(a reminder to go on with, or ""; a line for the user, or "")."""
        tool = claims.false(text, self.tools, self.used())
        if tool and self.lied < 2 and (self.mine or len(text) > 200):
            self.lied += 1
            self._force = tool
            return "[check] This is an automatic note from the app, NOT the user. " + claims.say(tool), ""
        if not self.mine or not self.steps():
            return "", ""
        now = self.now()
        asks = (text.rstrip().endswith("?") or "?" in text[-200:]) and not KEEP_ON.search(text[-300:])
        if now and (now["kind"] == "ask" or (asks and not self._provable(now))):
            db.set_setting(f"asked:{self.chat}", str(self.lt.goal_id))
            return "", ""                             # it is the user's turn
        self._settle(text)
        left = [s for s in self.steps() if not s["done"]]
        if not left:
            return "", ""
        self.nudged += 1
        first = left[0]
        said, tool = kinds.missing(first["kind"], store.calls(first["id"]), self.tools)
        if self.nudged > NUDGES:
            return "", ("\n\nNot finished: " + "; ".join(f"step {s['n']}, {s['title'][:120]}" for s in left) + f" ({said}). Say \"continue\" to go on with it.")
        self._force = tool
        return ("[check] This is an automatic note from the app, NOT the user. " + f"{board.step_line(first)[0].upper()}{board.step_line(first)[1:]} is still open: {said}. "
                + (f"Call {tool} for it now. " if tool else "Do it now. ") + "If it cannot be done, call step_done and say what is in the way."), ""

    def _provable(self, step: dict) -> bool:
        return kinds.enough(step["kind"], store.calls(step["id"])) and (step["kind"] == "decide" or bool(store.calls(step["id"])))

    def _did(self, step: dict) -> str:
        """What was done in a step that changes files, from what the app saw."""
        return "; ".join(dict.fromkeys(f"{c['tool']} {c['what']}".strip() for c in store.calls(step["id"]) if c["ok"] and (c["changed"] or c["tool"] in kinds.CHANGE)))[:600]

    def _settle(self, text: str) -> None:
        """Ticks the steps the work is there for, so the model does not have to. The answer is what it just told the user."""
        for step in self.steps():
            if step["done"]:
                continue
            earlier = [s for s in self.steps() if s["n"] < step["n"]]
            if not self._provable(step) or (step["kind"] == "decide" and any(not s["done"] for s in earlier)) or step["kind"] == "ask":
                continue
            calls = store.calls(step["id"])
            if step["kind"] in ("change", "write"):
                answer = self._did(step) or text[:600]
            else:
                wanted = alike.parts(step["title"])
                lines = [x.strip() for x in re.split(r"\n+", text) if len(x.strip()) > 20]
                ranked = sorted(lines, key=lambda x: proof._score(x, wanted), reverse=True)[:5]
                answer = "\n".join(x for x in lines if x in ranked)[:1200] or text[:600]
            if len(answer.strip()) < 3:
                continue
            self.close(step, answer, "", "high", by_app=True)

    # ---------- afterwards ----------
    def finished(self) -> bool:
        return self.mine and bool(self.steps()) and self.now() is None

    def keepers(self) -> str:
        """After the last word: what of this job is worth keeping (see keep.py)."""
        if self.sealed or not self.finished() or getattr(self.lt, "no_save", False) or not self.ask:
            return ""
        self.sealed = True
        return keep.after(self.base, self.lt, self.steps(), self.ask, self.opt, self._root())


__all__ = ["OWN", "Plan", "db", "tasks"]
