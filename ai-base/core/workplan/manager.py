"""The plan of one reply: makes it, gives every tool call its place, decides when a step is done, and says what comes next."""
from __future__ import annotations

import json
import re

from agent_memory import db, events, tasks

from ..lang import chat as lang_chat
from ..pieces import compose
from .. import ageing, alike, context_budget, errors, items, keeping, memo, projects, recall, steer, tasktree, toolkit, mcp
from ..policy import NotRun
from . import asks, before, board, claims, driver, followup, halt, jobs, figures, keep, kinds, planner, proof, rails, recipes, reviewed, store, view, workings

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
    _spec("change_plan", "Add steps after the NOW step, drop open ones, or reword an open step. add: \"kind: what\" with kind one of " + ", ".join(kinds.KINDS) +
          ". drop: step numbers. edit: {step: number, what: the new wording} (the kind stays). why: one sentence.",
          "why", add=_LIST, drop={"type": "array", "items": {"type": "integer"}}, edit={"type": "object", "properties": {"step": {"type": "integer"}, "what": _TEXT}}, why=_TEXT),
    _spec("report", "Say what the tool answers above showed, before anything else. results: one entry per call that ran: call (its number), found: did THAT call find what ITS goal "
          "said (yes; partly = only some of it; no = nothing useful; it is about the call, not about the whole step), lines (the lines of that answer that show it, "
          "such as 12-14, or a short piece of the text; the app copies them exactly), note (the exact fact in a few words: names, paths, numbers). Keep everything "
          "you will need later: after the report only what you kept stays. answered: true when what is kept now answers the NOW step.",
          "results", results={"type": "array", "items": {"type": "object", "required": ["call", "found"], "properties": {
              "call": {"type": "integer"}, "found": {"type": "string", "enum": list(rails.FOUND)}, "lines": _TEXT, "note": _TEXT}}}, answered={"type": "boolean"}),
    _spec("look_again", "Show an earlier tool answer of this chat again, without running anything. call: its number. lines: such as 40-80 (leave out for all). "
          "step: instead of call, a step number: its whole result and proof.", "",
          call={"type": "integer"}, lines=_TEXT, step={"type": "integer"}),
]
MEMORY = _spec("memory", "What is saved from earlier jobs. op: search (text: words, or a number such as #32), drop (id; only when you proved it wrong), remember (text: the user's "
               "own words, only when the user asked to remember something). Results of this job are kept by the app: do not save them.", "op", op=_TEXT, text=_TEXT, id={"type": "integer"})
OWN = {"step_done", "change_plan", "look_again", "report"}


def _what(args: dict) -> str:
    part = str(args.get("path") or args.get("command") or args.get("query") or args.get("url") or args.get("name") or args.get("text") or args.get("sql") or args.get("op") or "")
    if args.get("text") and args.get("path"):
        part = f"\"{args['text']}\" in {args['path']}"
    if args.get("start_line") or args.get("end_line"):
        part += f" lines {args.get('start_line') or 1}-{args.get('end_line') or 'end'}"
    if args.get("op") and args.get("name"):
        part = f"{args['op']} {args['name']}"
    return " ".join(part.split())[:200]


class Plan(reviewed.Reviewed, driver.Driver):
    def __init__(self, lt, base, history: list, specs: list, opt, ask=None, chat: str = "", ctx: int | None = None) -> None:
        self.lt, self.base, self.history, self.opt, self.ask, self.chat, self.ctx = lt, base, history, opt, ask, chat, ctx
        self.tools = {s["function"]["name"] for s in specs}
        self._follows: dict | None = None                               # the job before this message in the same chat, when the message speaks of it
        self.message, self.mine, self.extra = "", False, ""            # extra: one line for the note, such as "Saved as #91"
        self.nudged, self.lied, self.tail, self._force = 0, 0, "", ""
        self.start = 0
        self.held: dict[str, int] = {}                                  # what was refused, how often
        self._found: dict = {}
        self.sealed = False                                             # the job is finished: nothing is asked any more
        self.pending: dict[int, int] = {}                               # call number -> its batch: answers not reported yet
        self.replan = ""                                                # something was not found: the plan must change first
        self._closing = False
        self._closed_note = ""
        self.driver = opt("plan.rails") is not True                    # the app walks a ready-made flow (driver.py); rails retired 12-20
        self._run, self._all = None, []                                          # said once with the edit after the app closed looking steps
        self.watch = workings.Watch(base, chat)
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
        if self.driver and self.chat and halt.asked(message):         # 12-22: stop is the app's own, the model is not asked
            reviewing = bool(db.get_setting(self._review_key()))
            self._keep(None)
            self.say_now = lang_chat.drop(self) or halt.now(self.chat, reviewing)
            return ""
        if lang_chat.on(self) and lang_chat.begin(self, message):     # 12-23: the language (core/lang), only when the user switched it on
            return ""
        said = self._recipe(message)                  # 12-20 saved recipes: keep a request by name, run it again by name
        if said is not None:
            return said
        message = self._recipe_run(message)
        if self.driver:
            message = self._roadmap_message(message)  # 12-21: "next step" = the next step of the project's roadmap
            if message is None:
                return ""
        self.message, word = message, message.strip().lower().rstrip(".!")
        open_job = store.unfinished(self.chat)
        if self.lt.continuing and any(not s["done"] for s in store.steps(self.lt.goal_id)):
            open_job, word = self.lt.goal_id, "continue"        # an unfinished job from another chat
        waiting = False
        if open_job is not None:
            step = next((s for s in store.steps(open_job) if not s["done"]), None)
            waiting = bool(step and step["kind"] == "ask") or db.get_setting(f"asked:{self.chat}") == str(open_job)
        earlier = followup.last(self.chat) if self.driver and word not in GO_ON else None
        if earlier and followup.wants_back(message) and before.rows(earlier["goal"]):
            followup.drop_open(earlier["goal"], "the user took it back")
            return self._follow(message, earlier, "putback")
        if waiting and self.driver and followup.own_question(message, jobs.classify):
            waiting = False                           # 12-21: a question of its own while the app waited: answered first, "continue" goes on
        db.set_setting(f"asked:{self.chat}", "")
        if open_job is not None and (word in GO_ON or self.lt.carry_on() or projects.GO_ON.search(message[:200]) or waiting):
            if self.lt.goal_id != open_job:
                self.lt.resume(open_job)
                self.lt.on_new_goal(open_job)
            self.mine = True
            self._follows = self._dstate().get("follows") if self.driver else None
            with db.conn() as c:
                c.execute("UPDATE wp_jobs SET chat=? WHERE goal_id=?", (self.chat, open_job))
            step = self.now()
            if waiting and step and step["kind"] == "ask":
                store.close(step, f"The user answered: {message[:1200]}", "", "high")
                tasktree.advance(self.lt.goal_id)
            elif waiting:                             # 12-20 ("yes" is a go-on word and the answer): the app had closed the ask step already; the reply belongs to it
                self._reply(open_job, message)
            if self.driver and word not in GO_ON and self._dstate().get("flow") not in ("app", "communicate", "") and not self._dstate().get("draft"):
                self._more_asks(message)
            elif word not in GO_ON and planner.needed(message):
                self._plan(message, self.steps())
            return board.plan(self.steps(), self.now())
        if open_job is None or db.get_setting(self._review_key()):
            shown = self.reviewed(message)            # 12-22: the plan is shown first and waits for the user's yes
            if shown is not None:
                return shown
        if earlier and not compose.maker(message) and not compose.named(message, self.base) and not re.match(r"^\s*in\s+\S*[\\/]", message, re.I) and followup.refers(message):
            flow = jobs.classify(message) or (jobs.pick(self.ask, message, earlier=earlier["message"]) if self.ask else "")
            if not flow and followup.corrects(message) and earlier["files"]:
                flow = "change"
            if flow and flow != "app":
                if followup.corrects(message):
                    followup.drop_open(earlier["goal"], "the user changed the request")
                return self._follow(message, earlier, flow)
        if earlier and open_job is not None and followup.corrects(message) and jobs.classify(message):
            followup.drop_open(open_job, "the user asked for something else instead")
        if planner.needed(message) or (self.driver and (compose.maker(message) or compose.named(message, self.base) or jobs.classify(message) or (self.ask and jobs.about_files(message)) or self._wants_work(message))):   # a known job is worth its flow, however short the message
            self._open()
            self._plan(message, [])
            return board.plan(self.steps(), self.now()) if self.steps() else ""
        return ""

    def _follow(self, message: str, earlier: dict, flow: str) -> str:
        """A follow-up is a job of its own, in the same place, and the note says what it speaks of."""
        self._follows = {k: earlier[k] for k in ("goal", "message", "files")}
        self._open()
        if not self._flow_plan(message, flow):
            self._plan(message, [])
        return board.plan(self.steps(), self.now())

    def _recipe(self, message: str) -> str | None:
        """Save / list recipes: the app does it, the model only tells the user. None = not about recipes."""
        name = recipes.wants_save(message)
        if name:
            with db.conn() as c:                      # the history is not attached yet here: the chat's last job holds the request
                row = c.execute("SELECT message FROM wp_jobs WHERE chat=? ORDER BY goal_id DESC LIMIT 1", (self.chat,)).fetchone()
            last = str(row["message"] or "") if row else ""
            kept = recipes.save(self.base, name, last) if last else ""
            self.extra = (f"The app saved the request as recipe \"{kept}\": {board._short(last, 300)}. Tell the user, and that "
                          f"\"run {kept}\" starts it again." if kept else "There is no earlier request in this chat to save as a recipe. Tell the user.")
            return ""
        if recipes.asks_list(message):
            self.extra = "SAVED RECIPES (from config/recipes.json; \"run <name>\" starts one):\n" + recipes.listing(self.base)
            return ""
        return None

    def _recipe_run(self, message: str) -> str:
        name, saved = recipes.expand(self.base, message)
        if not name:
            return message
        self.extra = f"Recipe \"{name}\" (saved by the user): {board._short(saved, 400)}"
        for m in reversed(self.history):              # the job and its steps come from the saved request
            if m.get("role") == "user" and str(m.get("content") or "").strip() == message.strip():
                m["content"] = saved + f"\n(run from the saved recipe \"{name}\")"
                break
        return saved

    def _reply(self, goal_id: int, message: str) -> None:
        asked = [s for s in store.steps(goal_id) if s["done"] and s["kind"] == "ask"]
        if not asked:
            return
        store.add_answer(asked[-1]["id"], f"The user answered: {message[:1200]}")
        if self.driver:
            st = self._dstate()
            try:
                from . import results
                saved = st.get("saved") or 0
                if saved:
                    results.add_reply(saved, message)
            except Exception:
                pass

    def _open(self) -> None:
        """This message is a job of its own from here on."""
        if self.mine:
            return
        self.lt.start(self.message or "(no text)")
        self.lt.on_new_goal(self.lt.goal_id)
        store.job(self.lt.goal_id, self.chat, self.message)
        self.mine = True
        if getattr(self, "_roadmap", None):
            from .. import roadmap
            roadmap.mark(self._roadmap["step"], roadmap.DOING, self.lt.goal_id)
            db.set_setting(f"roadmap:{self.lt.goal_id}", json.dumps(self._roadmap))

    def _plan(self, message: str, have: list[dict]) -> None:
        if self.driver and not have and self._flow_plan(message):
            return
        rows = []
        if self.ask:
            try:
                rows = planner.make(self.ask, message, self.allowed(), self._project(), [s for s in have if not s["done"]])
            except Exception:                  # no plan from the model: the first tool call makes a step
                rows = []
        if self.driver and not have and rows:
            self._own_plan(message, rows)             # 12-21: the no-match path is driven like the jobs
            rows = []
        for kind, what in rows:
            store.add(self.lt.goal_id, kind, what)
        tasktree.advance(self.lt.goal_id)

    def _project(self) -> str:
        project = projects.get(self.lt.project_id)
        return (project["name"] + (f" (folder {project['root_path']})" if project["root_path"] else "")) if project else ""

    # ---------- the tools ----------
    def specs(self, specs: list) -> list:
        if self.driver:
            return self._dspecs(specs)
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
        self._run = run

        def call(name: str, args: dict) -> str:
            goal = " ".join(str(args.pop("goal", "") or "").split())
            if self.driver and name in driver.OWN:
                return {"done": self._done, "stuck": self._stuck, "project_command": self._project_command, "look": self._look, "table": self._table}[name](args)
            if self.driver:
                self._before_file(name, args)
            if self.driver and name == "read_file" and self._full_path(str(args.get("path") or ""), folder=True):
                return self._look({"names": [str(args.get("path"))]})   # a folder: its files (the error named list_folder, not offered here)
            if self.driver and name == "run_command" and self.now() and self.now()["kind"] == "write":
                why = self.run_allowed(str(args.get("command") or ""))
                if why:
                    raise NotRun(f"Not run: {why}")
                args.setdefault("cwd", self._proot())
            if self.driver and name in ("write_file", "edit_file") and self.now():
                why = driver.off_path(self.now()["kind"], str(args.get("path") or ""), self._proot(), self.message)
                if why:
                    raise NotRun(f"Not run: {why} If the changes for this step are made, call done now.")
            if self.driver and name == "web_fetch" and self.mine:      # 12-20 bench 038 advise: the same pages opened 2-4 times
                url = " ".join(str(args.get("url") or "").split()).rstrip("/").lower()
                seen = [c for c in store.job_calls(self.lt.goal_id) if c["tool"] == "web_fetch" and str(c["what"]).rstrip("/").lower() == url]
                now = self.now()
                here = [c for c in seen if c["ok"] and now and c["task_id"] == now["id"]]
                away = [c for c in here if c["folded"]]
                if url and away:                      # 12-20 task 047: put away to save space, not "above"
                    raise NotRun(f"You opened this page already in this step (call {away[0]['number']}); it was put away to save space. "
                                 f"look_again with call {away[0]['number']} shows it again. Or call done with what you have.")
                if url and here:                      # 12-20 task: open in this step = its whole text is above
                    raise NotRun(f"You opened this page already in this step (call {here[0]['number']}): its whole text is above, "
                                 "read it there. Open another page from the search results, or call done with what you have.")
                if url and seen and not any(c["ok"] for c in seen):
                    raise NotRun(f"You tried this page already in this job (call {seen[0]['number']}) and it could not be read; it "
                                 "will not work now either. Open another page from the search results, or call done with what you have.")
            block = self._gate(name)
            if block:
                raise NotRun(block)
            if name in OWN:
                return getattr(self, "_" + name)(args)
            if name == "memory":
                return self._memory(args, run)
            if (name not in kinds.WORK and not mcp.looks_mcp(name)) or (name == "tool" and str(args.get("op") or "find") in ("find", "look", "undo", "change")):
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
        self._change_gate(name, args)
        again = self._done_before(name, args)
        if again:
            return again                              # the earlier answer again: the model asked for it, so it gets it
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
            self._kept_after(name, args, number, False, str(exc))
            raise
        self._note(step, number, name, args, sig, goal, True, name in ("write_file", "edit_file", "delete", "undo") or self._changes() not in ((), before), result)
        self.lt.checkpoint(name, args, True, result)
        self.nudged = 0
        self._kept_after(name, args, number, True, str(result))
        note, self._closed_note = self._closed_note, ""
        return f"{note}\n{result}" if note else result

    # ---------- the rails: every answer is reported or kept by the app before the work goes on ----------
    def _batch(self) -> int:
        """Which model answer the calls now running came from."""
        return max((i for i, m in enumerate(self.history) if m.get("role") == "assistant" and m.get("tool_calls")), default=-1)

    def _gate(self, name: str) -> str:
        """Why this call may not run now ("" = it may)."""
        if self.driver:
            return ""
        waiting = sorted(n for n, b in self.pending.items() if b != self._batch())
        if waiting and name not in ("report", "step_done"):
            self._force = "report"
            return (f"Not run: first report what call {workings._span(waiting)} showed (their full answers are above, once). Call report with one entry per call: "
                    "found (yes, partly or no), lines and note. Nothing else runs before that.\n" + self._where())
        if self.replan and name not in ("change_plan", "report", "step_done", "look_again") and (name in kinds.WORK or name == "memory"):
            self.held["replan"] = self.held.get("replan", 0) + 1
            if self.held["replan"] > 3:               # asked three times and not done: let it go rather than block (12-18 round 2: 13 refusals)
                self.replan, self.held["replan"] = "", 0
                return ""
            self._force = "change_plan"
            return f"Not run: {self.replan} Before any other tool: change_plan with why (how you will get the rest), and add or reword a step if needed.\n" + self._where()
        return ""

    def _kept_after(self, name: str, args: dict, number: int, ok: bool, raw: str) -> None:
        """Commands and changes are kept by the app; what was looked at waits for the model's report."""
        what = _what(args)
        try:
            if name in rails.REPORT and not (name == "code" and args.get("op") == "live"):
                if ok and not self._planned():
                    return                            # one question, no plan: light, as before
                whole = rails.short(raw) if ok else ""
                if whole and name in ("search_files", "find_files", "web_search") and rails.empty(whole) and not self.driver:   # a search that found nothing: no, replan
                    store.keep(self.chat, number, "no", f"looked for: {(store.of_chat(self.chat).get(number) or {}).get('goal') or what}. Ran {name} {what}: nothing found ({whole[:120]}).")
                    self.replan = f"Call {number} found nothing."
                    self._force = "change_plan"
                elif self.driver and ok:              # driver: no report; the answer stays while its step is open, done keeps the result
                    store.keep(self.chat, number, "seen", whole or proof.body(raw)[:300])
                elif whole:                           # short: kept whole by the app, nothing to report (12-18 run B: 11 refusals were for these)
                    store.keep(self.chat, number, "whole", whole)
                elif ok:
                    self.pending[number] = self._batch()
                    self._force = "report"
                else:
                    store.keep(self.chat, number, "fail", rails.fail_note(name, what, raw))
            elif name in kinds.RUN or name == "code":
                store.keep(self.chat, number, "run", rails.run_note(f"{name} {what}".strip(), ok, raw))
                self._autoclose()
            elif name in kinds.CHANGE:
                store.keep(self.chat, number, "edit", rails.edit_note(name, args, ok, raw))
        except Exception:                             # keeping must never stop the work
            pass

    def _change_gate(self, name: str, args: dict) -> None:
        """Files change only in a change (or write) step, and a change rests on something found. Checked before any step is made for the call."""
        if name not in ("write_file", "edit_file", "delete") or not self._planned():
            return
        path, goal_file = str(args.get("path") or ""), planner.target(self.message)
        asked = bool(goal_file) and path.replace("\\", "/").lower().endswith(goal_file.replace("\\", "/").lower().lstrip("./"))
        now = self.now()
        if not now and not asked:
            raise NotRun("Not run: all steps of the plan are done, and none of them changes files. If this change is needed: change_plan with add "
                         "[\"change: what and where\"], then send it again.\n" + self._where())
        if now and now["kind"] not in ("change", "write"):
            first = {"check": "Run the check first (run_command): the app ticks it.", "ask": "Ask the user first."}.get(
                now["kind"], "If what is kept already answers it: step_done, and the plan moves on to the next step.")
            if now["kind"] in ("find", "understand") and self._found_any():
                self._close_looking(name, args)           # 12-18 user: the fix came with (or before) step_done: accept both, the app closes the looking steps
                return self._change_gate(name, args)      # judged again from the new NOW step (no loop: no find / understand step is open now)
            raise NotRun(f"Not run: files are changed only in a change step, and NOW is {board.step_line(now)}. {first} "
                         "If the plan has no step for this change: change_plan with add [\"change: what and where\"].\n" + self._where())
        if self.driver and now and now["kind"] not in ("change", "write"):     # driver: no plan tools to point at; the step decides
            raise NotRun(f"Not run: files are changed only in a change step, and NOW is {board.step_line(now)}. Finish this step with done first.")
        if now and now["kind"] == "change" and not self.driver and not self._found_any():   # driver: the flow sets the order (12-20 rename: 16 refusals)
            raise NotRun("Not run: nothing is kept yet that this change rests on. First find the problem and report it (found yes, with the lines that show it).\n" + self._where())

    def _batch_answers(self) -> dict:
        """step_done answers sent in the batch now running: {step number or "": answer}."""
        out = {}
        i = self._batch()
        for tc in (self.history[i].get("tool_calls") or []) if i >= 0 else []:
            f = tc.get("function") or {}
            if f.get("name") != "step_done":
                continue
            a = f.get("arguments") or {}
            if isinstance(a, str):
                try:
                    a = json.loads(a)
                except Exception:
                    a = {}
            text = str(a.get("answer") or a.get("finding") or a.get("result") or "").strip()
            if text:
                out.setdefault(str(a.get("step") or "").strip().lstrip("#"), text)
        return out

    def _close_looking(self, name: str = "", args: dict | None = None) -> dict | None:
        """An edit came while find / understand steps were still open, with findings kept: the app closes them (the model's own step_done
        answer from the same batch if there is one, else what was kept), so the edit goes through. Returns the new NOW step."""
        sent, closed = self._batch_answers(), []
        kept = [c for c in store.kept(self.lt.goal_id) if c.get("found") in ("yes", "partly", "whole")]
        now = self.now()
        while now and now["kind"] in ("find", "understand"):
            answer = sent.pop(str(now["n"]), "") or (sent.pop("", "") if not closed else "")
            if not answer:
                mine = [c for c in kept if c.get("task_id") == now["id"]] or kept
                seen = [f"call {c['number']} ({c.get('goal') or c.get('name')}): " + ("read whole" if c.get("found") == "whole" else ' '.join(str(c['kept']).split())[:300])
                        for c in mine[-8:]]
                fix = f" The fix sent then: {name} {_what(args or {})}." if name else ""
                answer = "Closed by the app when the fix came. Kept findings: " + "; ".join(seen) + "." + fix
            self.close(now, answer, None, "medium", by_app=True)
            closed.append(now["n"])
            now = self.now()
        if closed:
            self._closed_note = (f"(The app closed step{'s' if len(closed) > 1 else ''} {', '.join(map(str, closed))} with what was found, "
                                 "because this fix came while they were open. Any step_done for them in this batch is not needed.)")
        return now

    def _done_before(self, name: str, args: dict) -> str:
        """The same look-up or run as earlier in this job, with nothing changed since: its kept result instead of running it again."""
        if name not in kinds.LOOK | kinds.WEB | kinds.RUN or (name == "code" and args.get("op") == "live") or not self._planned():
            return ""
        sig, rows = store.signature(name, args), store.job_calls(self.lt.goal_id)
        for i, c in enumerate(rows):
            if c["sig"] == sig and c["ok"] and c.get("kept") is not None and not any(x["changed"] for x in rows[i + 1:]):
                step = next((s for s in self.steps() if s["id"] == c["task_id"]), None)
                raw = view.raws(self.history).get(c["number"], "")
                again = rails.short(raw) or proof.body(raw)[:6000] if name in kinds.LOOK else c["kept"]
                return (f"(Not run again: this is the answer of call {c['number']}" + (f", step {step['n']}" if step else "") + f", and nothing changed since.)\n{again}")
        return ""

    def _where(self) -> str:
        """Where the job stands, in three lines: for every refusal, so the model never has to guess."""
        now = self.now()
        if not now:
            return "WHERE YOU ARE: all steps are done. NEXT: tell the user the result."
        return (f"WHERE YOU ARE: step {now['n']} of {len(self.steps())} ({now['kind']}): {board._short(now['title'], 200)}\n"
                f"TO FINISH IT: {board.finish(now, self._changed_any())}\nALLOWED NOW: {self._allowed(now)}")

    def _allowed(self, now: dict | None) -> str:
        if self.pending:
            return f"only report, for call {workings._span(sorted(self.pending))}."
        if self.replan:
            return "only change_plan (say how you will get what was not found)."
        if not now:
            return "no more tools: tell the user the result."
        fit = [t for t in kinds.KINDS[now["kind"]][1] if t in self.tools]
        files = "files may be changed (edit_file, write_file)" if now["kind"] in ("change", "write") else "files may NOT be changed in this step"
        close = ("the app ticks it after a test run that works" if now["kind"] in ("change", "check") else "step_done when it is finished")
        return (", ".join(fit) + "; " if fit else "") + f"{files}; {close}; change_plan to add, drop or reword steps."

    def _changed_any(self) -> bool:
        return any(c.get("found") == "edit" and c["ok"] for c in store.kept(self.lt.goal_id)) if self.mine else False

    def _failed_after_change(self, now: dict | None) -> str:
        """The kept output of a failing run made after the last change, while a change or check step is open."""
        if not now or now["kind"] not in ("change", "check") or not self.mine:
            return ""
        kept = store.kept(self.lt.goal_id)
        last = max((c["number"] for c in kept if c.get("found") == "edit" and c["ok"]), default=0)
        runs = [c for c in kept if c.get("found") == "run" and c["number"] > last]
        return runs[-1]["kept"] if last and runs and not runs[-1]["ok"] else ""

    def _planned(self) -> bool:
        """The job has a plan (not only steps the app made for single calls)."""
        return any(not s["by_app"] for s in self.steps())

    def _found_any(self) -> bool:
        """Something was found in this job that a change can rest on."""
        if any(s["done"] and s["kind"] in ("find", "understand", "web", "decide") and s["sure"] not in ("dropped", "unverified") for s in self.steps()):
            return True
        return any(c.get("found") in ("yes", "partly", "whole") for c in store.kept(self.lt.goal_id))

    def _autoclose(self) -> None:
        """The app ticks change and check steps from what really ran. A check after a change that fails means: undo or find out why."""
        if self._closing or not self.mine:
            return
        self._closing = True
        try:
            while True:
                now = self.now()
                if not now:
                    return
                kept = store.kept(self.lt.goal_id)
                edits = [c for c in kept if c.get("found") == "edit" and c["ok"]]
                last = max((c["number"] for c in edits), default=0)
                moved = max((c["number"] for c in kept if c.get("found") == "run" and c.get("changed")), default=0)   # a command that changed files
                runs = [c for c in kept if c.get("found") == "run" and c["number"] > max(last, moved if now["kind"] == "check" else 0)]   # (12-18: a reset)
                if now["kind"] == "change" and not self.driver:
                    mine = [c for c in edits if c["task_id"] == now["id"]]
                    if mine and any(r["ok"] for r in runs):
                        self.close(now, "\n".join(c["kept"] for c in mine), "", "high", by_app=True)
                        continue
                elif now["kind"] == "check" and not (self.driver and self._dstate().get("flow")):   # driver: its checks are judged by _judge
                    later = re.search(r"\b(?:after|again|confirm|still|now pass)", now["title"], re.I)
                    fit = [r for r in runs if (r["ok"] or not edits) and (r["task_id"] == now["id"] or rails.testlike(r["kept"]))
                           and not (later and not edits)]
                    if fit:
                        self.close(now, fit[-1]["kept"], "", "high", by_app=True)
                        continue
                return
        finally:
            self._closing = False

    def _report(self, args: dict) -> str:
        results = args.get("results")
        if isinstance(results, dict):
            results = [results]
        if not isinstance(results, list):
            results = [args] if args.get("found") else []
        waiting = sorted(self.pending)
        raws, rows = view.raws(self.history), store.of_chat(self.chat)
        given, loose, info = {}, [], []
        for e in results:
            if not isinstance(e, dict):
                continue
            n = re.sub(r"\D", "", str(e.get("call") or ""))
            if n and int(n) in self.pending:
                given[int(n)] = e
            elif n and int(n) in raws and (int(n) not in rows or "NOT RUN" in raws[int(n)][:80]):
                info.append(f"call {n} was not run (it was refused), so there is nothing to report for it.")
            elif n and int(n) in rows and rows[int(n)].get("kept") is not None:
                info.append(f"call {n} is kept already.")
            elif not n:
                loose.append(e)
        if not waiting and args.get("answered") not in (True, "true", "yes"):
            return "\n".join(info + ["Nothing is waiting for a report: every tool answer that ran is reported or kept by the app. Do not send this report again. "
                                     "NEXT: if this step's task is done, or cannot be done, call step_done now and say what you found (say plainly if it cannot be done)."]) + "\n" + self._where()
        for n in waiting:
            if n not in given and loose:
                given[n] = loose.pop(0)
        others = [self.message] + [s["answer"] for s in self.steps() if s["done"]]
        problems, done = [], []
        for n in waiting:
            row, e = rows.get(n) or {}, given.get(n)
            if e is None:
                problems.append(f"call {n} ({row.get('tool', '')} {row.get('what', '')}) has no entry.")
                continue
            found, kept, problem = rails.check(n, e, raws.get(n, ""), row.get("goal") or "", f"{row.get('tool', '')} {row.get('what', '')}".strip(), others)
            (problems.append(problem) if problem else done.append((n, found, kept, str(e.get("lines") or ""))))
        if problems and waiting:
            self.held["report"] = self.held.get("report", 0) + 1
            if self.held["report"] <= int(self.opt("plan.no")):
                self._force = "report"
                raise NotRun("Report not taken:\n- " + "\n- ".join(problems) + f"\nSend report again, with entries for call {workings._span(waiting)}.")
            got = {d[0] for d in done}
            done += [(n, rails.FOUND[rails.FOUND.index(str((given.get(n) or {}).get("found") or "yes"))] if str((given.get(n) or {}).get("found") or "yes") in rails.FOUND else "yes",
                      "(not checked) " + " ".join(str((given.get(n) or {}).get("note") or "").split())[:600], "") for n in waiting if n not in got]
        self.held["report"] = 0
        now = self.now()
        if now:
            store.call(self.lt.goal_id, now["id"], self.chat, self.count() + 1, "report", "", "", "", True, False, "")
        for n, found, kept, _lines in done:
            store.keep(self.chat, n, found, kept)
            self.pending.pop(n, None)
        said = info + [f"Kept call {n}: {rails.LABEL[found]}." for n, found, _k, _l in done]
        misses = [n for n, found, _k, _l in done if found in ("no", "partly")]
        if misses:
            self.replan = f"Call {workings._span(misses)} did not find (all of) what it looked for."
            self._force = "change_plan"
            return "\n".join(said) + f"\n{self.replan}\nNEXT: change_plan: say how you will find the rest (add a step, reword this one, or why: what you try next). No other tool before that.\n" + self._where()
        if args.get("answered") in (True, "true", "yes") and now and now["kind"] in ("find", "understand", "web"):
            mine = [c for c in store.calls(now["id"]) if c.get("found") in ("yes", "partly", "whole")]
            answer = "\n".join(f"call {c['number']} {c['tool']} {c['what']}: {c['kept']}" for c in mine) or "(nothing kept)"
            where = "; ".join(f"call {n}: {l}" for n, _f, _k, l in done if l)
            return "\n".join(said) + "\n" + self.close(now, answer, where, "high")
        return "\n".join(said) + "\n" + self._where()

    def _next_line(self) -> str:
        now = self.now()
        return ("NOW: " + board.step_line(now) + "\nNEXT: " + board.next_move(now, store.calls(now["id"]), self.tools)) if now else "All steps are done. Tell the user the result."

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
            if kind == "change" and name in ("write_file", "edit_file") and "write" in self.allowed() and planner.target(self.message):
                kind = "write"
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
        if name in ("write_file", "edit_file") and now["kind"] in ("change", "write"):
            better = self._best_change(now, f"{goal} {args.get('path') or ''}")
            if better:
                return better
        if name in fits[now["kind"]]:
            return now
        other = next((s for s in steps if not s["done"] and name in fits[s["kind"]] and s["kind"] in ({kind} | ({"write"} if kind == "change" else set()))), None)
        return other or now

    def _best_change(self, now: dict, said: str) -> dict | None:
        """An edit belongs to the open change step it is about (12-18 round 2: lending, JSON and test edits all landed in the first one,
        and the others could never close). A later step only wins when its words fit clearly better."""
        later, out = [], []
        for s in self.steps():
            if s["done"] or s["n"] < now["n"]:
                continue
            if s["kind"] == "check" and s["n"] > now["n"]:
                break
            if s["kind"] in ("change", "write"):
                later.append(s)
        mine = alike.parts(said)
        scored = sorted(((alike.close(alike.parts(s["title"]), mine), -s["n"], s) for s in later), key=lambda x: (x[0], x[1]), reverse=True)
        if not scored or scored[0][2]["id"] == now["id"]:
            return None
        here = next((x[0] for x in scored if x[2]["id"] == now["id"]), 0)
        return scored[0][2] if scored[0][0] >= here + 0.15 else None

    def _passing_after_edits(self) -> bool:
        kept = store.kept(self.lt.goal_id)
        last = max((c["number"] for c in kept if c.get("found") == "edit" and c["ok"]), default=0)
        return bool(last) and any(c.get("found") == "run" and c["ok"] and c["number"] > last for c in kept)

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

        planned = any(not s["by_app"] for s in self.steps())
        if not asked and step["kind"] not in ("change", "write", "check") and (not step["by_app"] or planned):
            self._hold(f"change {step['id']}", f"The plan has no step that changes files; NOW is {board.step_line(step)}. Did the user ask for this change? Yes: change_plan with "
                       f"add [\"change: what and where\"], then send this again. No: leave it, and go on with the NOW step.")
        if name in ("write_file", "edit_file") and not toolkit.is_code(path):   # 12-20 task hwmon: 0.0, 1.0 and test data in code were held 3x
            self._figures(f"numbers {path}", str(args.get("content") or args.get("new_text") or ""), f"this {name} for {path.replace(chr(92), '/').rsplit('/', 1)[-1]}")
        if name == "write_file":
            tool = claims.false(str(args.get("content") or ""), self.tools, self.used())
            if tool:
                self._hold("claim", claims.say(tool) + " Then write the file with what you found.", tool)

    def _sources(self) -> list[str]:
        """Everything a number may come from: the user's message, every tool answer of this chat, earlier steps' results."""
        done = [f"{s['answer']}\n{s['proof'] or ''}" for s in self.steps() if s["done"]]
        return [self.message, *view.raws(self.history).values(), *done]

    def _figures(self, key: str, text: str, what: str) -> None:
        if self.opt("plan.numbers") is False:
            return
        rows = figures.unbacked(text, self._sources())
        if rows:
            self._hold(key, figures.say(rows, what))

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
        done_before = step["kind"] in ("change", "write") and not kinds.enough(step["kind"], calls) and self._passing_after_edits()
        if not kinds.enough(step["kind"], calls) and not (step["kind"] in ("find", "understand") and self._found_any()) and not done_before:
            said, tool = kinds.missing(step["kind"], calls, self.tools)
            tries = store.refuse(step["id"])
            failed = [c for c in calls if not c["ok"]]
            if tries <= int(self.opt("plan.no")) and len(failed) < 2:
                self._force = tool if not failed else ""
                raise NotRun(f"The step stays open: {said}. " + (f"Call {tool} now for: {step['title']}. " if tool else "") + "If it really cannot be done, call step_done again and say what is in the way.")
            sure = "unverified"
        if done_before:
            sure = "medium"                           # done in an earlier step's edits; a passing run after them backs it
        if sure == "high" and step["kind"] in ("web", "find", "understand", "check"):
            self._figures(f"numbers step {step['id']}", answer, "this step's answer")
        said = self.close(step, answer, args.get("proof"), sure)
        for n in list(self.pending):                  # its answer is the report of what was still open
            store.keep(self.chat, n, "step", "(kept in the step result)")
            self.pending.pop(n, None)
        return said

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
        self.replan = ""                              # a replan belongs to the step it came from
        ageing.used(self.lt.file, answer)
        tasktree.advance(self.lt.goal_id)
        self.nudged = 0
        self._autoclose()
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
        if self.replan and (args.get("why") or args.get("add") or args.get("drop") or args.get("edit")):
            self.replan = ""
        why, said, steps, now = " ".join(str(args.get("why") or "").split()), [], self.steps(), self.now()
        drop = args.get("drop") if isinstance(args.get("drop"), list) else [args["drop"]] if args.get("drop") else []
        for n in drop:
            step = next((s for s in steps if str(s["n"]) == str(n).strip().lstrip("#")), None)
            if step and step["done"]:
                said.append(f"Step {step['n']} is already closed ({'dropped' if step['sure'] == 'dropped' else 'done'}): nothing to drop.")
                continue
            worked = [c for c in store.calls(step["id"]) if c["tool"] not in OWN] if step else []
            if worked:                                # work in it is never thrown away (12-18 run D: it dropped the step that held every finding)
                kept = [c for c in worked if c.get("found") in ("yes", "partly", "whole", "run", "edit")]
                if kept and step["kind"] in ("find", "understand", "web", "check"):
                    self.close(step, "\n".join(f"call {c['number']} {c['tool']} {c['what']}: {c['kept']}" for c in kept), "", "medium", by_app=True)
                    said.append(f"Step {step['n']} has work in it, so it was not dropped: it is closed with what was kept.")
                else:
                    said.append(f"Not dropped: step {step['n']} has work in it. Close it with step_done (what was found or done), or finish it.")
                continue
            if step and step["kind"] in ("check", "change") and self._passing_after_edits():
                if step["kind"] == "check":           # a real run after the last change passed: that is what closes it
                    kept = store.kept(self.lt.goal_id)
                    last = max((c["number"] for c in kept if c.get("found") == "edit" and c["ok"]), default=0)
                    run = [c for c in kept if c.get("found") == "run" and c["ok"] and c["number"] > last][-1]
                    self.close(step, run["kept"], "", "high", by_app=True)
                    said.append(f"Step {step['n']} was not dropped: the test run in call {run['number']} after your last change worked, so it is closed with that.")
                else:
                    self.close(step, f"Done within the earlier change steps; the test run after the last edit worked. ({why or 'no reason given'})", "", "medium", by_app=True)
                    said.append(f"Step {step['n']} was not dropped: its work was done in an earlier step and the tests pass after it, so it is closed as done.")
                continue
            keeper = self._deliverable(step, steps) if step and not step["done"] else ""
            if keeper:
                self.held[f"drop {step['id']}"] = self.held.get(f"drop {step['id']}", 0) + 1
                if self.held[f"drop {step['id']}"] <= int(self.opt("plan.no")):
                    said.append(f"Not dropped: step {step['n']} {keeper}")
                    continue
            if step and not step["done"]:
                store.close(step, store.DROPPED + (why or "no reason given"), "", "dropped")
                said.append(f"Dropped step {step['n']}.")
        change = args.get("edit") if isinstance(args.get("edit"), dict) else None
        if change and change.get("what"):
            change = dict(change, what=kinds.split(str(change["what"]))[1] if re.match(r"\s*\w+\s*:", str(change["what"])) and kinds.split(str(change["what"]))[0] in kinds.KINDS
                          and str(change["what"]).split(":")[0].strip().lower() in kinds.KINDS else change["what"])
            step = next((s for s in steps if str(s["n"]) == str(change.get("step") or (now or {}).get("n", "")).strip().lstrip("#")), None)
            if not step or step["done"]:
                said.append("Not reworded: only an open step can be reworded.")
            else:
                with db.conn() as c:
                    c.execute("UPDATE tasks SET title=? WHERE id=?", (" ".join(str(change["what"]).split())[:400], step["id"]))
                said.append(f"Step {step['n']} now reads: {step['kind']}: {' '.join(str(change['what']).split())[:200]} (what closes it stays the same: {board.finish(step)})")
            steps = self.steps()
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
        now = self.now()
        if now:                                       # its answer belongs to the step at hand, so it stays in sight with it
            store.call(self.lt.goal_id, now["id"], self.chat, self.count() + 1, "change_plan", "", "", "", True, False, "")
        if not said:
            said = [f"Noted: {why}" if why else "Nothing changed: give add, drop or edit.", "Go on with the NOW step."]
        return "\n".join(said) + "\n" + board.plan(self.steps(), now)

    def _deliverable(self, step: dict, steps: list[dict]) -> str:
        """Why this step may not be dropped ("" = it may): it is what the user asked for in the end."""
        last = [s for s in steps if not s["done"] and s["sure"] != "dropped" and not s["by_app"]]
        if step["kind"] in ("write", "change") and (planner.target(self.message) or (last and last[-1]["id"] == step["id"])):
            return "is what the user asked for in the end. Do it now (it can be the NOW step), then step_done."
        if step["kind"] == "decide":
            return "holds the recommendation or decision the user asked for. It needs no tool: call step_done with it, resting each point on a step above."
        return ""

    def _look_again(self, args: dict) -> str:
        if args.get("step") and not args.get("call"):
            wanted = str(args["step"]).strip().lstrip("#")
            step = next((s for s in self.steps() if str(s["n"]) == wanted), None)
            if not step or not step["done"]:
                raise ValueError(f"Step {wanted} has no result yet." if step else f"There is no step {wanted}.")
            now = self.now()
            if now:
                store.call(self.lt.goal_id, now["id"], self.chat, self.count() + 1, "look_again", f"step {wanted}", "", "", False, False, "")
            return board.result(step)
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
        if self.driver and self.mine and self.steps():
            return self._dnote()
        now = self.now()
        nxt = ""
        failed = self._failed_after_change(now)
        if self.pending:
            nxt = (f"call report for call {workings._span(sorted(self.pending))}: for each, found (yes, partly or no), lines (the lines that show it, such as 12-14) "
                   "and note (the exact fact: names, paths, numbers). Keep everything you will need later: after the report the full answers are gone. "
                   "answered: true if that answers the NOW step.")
        elif self.replan:
            nxt = self.replan + " change_plan now: how you will get the rest (add a step, or why: what you try next)."
        elif failed:
            nxt = (f"The test run after your change failed:\n{failed[:600]}\nFix it with edit_file, or undo the change (undo op back), or find out why; "
                   "then run the tests again. If the command itself was wrong (not the code), just run it again correctly (cwd for the folder).")
        return board.note(store.message(self.lt.goal_id) if self.mine else self.message, self.steps(), now, store.calls(now["id"]) if now else [], self.tools,
                          self._extra(now), self.mine, nxt, self._allowed(now) if self._planned() else "", self._changed_any())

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
        rows = [r for r in rows if r["scope"] in ("global", "project") and self._about_step(r, now, query)]
        items.sent(r["id"] for r in rows)
        if rows:
            out.append("Saved memories that may help (check what can have changed; if one helped, name its # in your answer):\n" + "\n".join("- " + items.line(r) + keep.aged(r, self._root()) for r in rows))
        if now:
            earlier = keep.before(now, self.lt.goal_id)
            if earlier:
                out.append("Looked up in an earlier job (may be out of date):\n" + "\n".join(earlier))
        return out

    def _about_step(self, row: dict, now: dict | None, query: str) -> bool:
        """A memory goes into a step's note only when it is about that step: a lesson or rule for a tool it uses, or a fact naming a file or
        folder of the job. Decisions, workflow and preferences stay out (12-18: a git rule and the workflow story confused round 1)."""
        kind, text = str(row.get("kind") or ""), f"{row.get('value') or ''} {row.get('tool') or ''}".lower()
        if kind in ("decision", "preference", "workflow", "user", "note"):
            return False
        fit = set(kinds.KINDS[now["kind"]][1]) if now else set()
        if row.get("tool") and row["tool"] in fit | self.used():
            return True
        if kind == "lesson":
            return any(t in text for t in fit | self.used())
        if now:                                       # a fact on the step's own subject: two or more of its words
            mine = {w for w in re.findall(r"[a-z][a-z0-9_-]{3,}", now["title"].lower())} - {"find", "that", "this", "with", "what", "which", "from", "into", "they", "them", "their", "make", "sure"}
            if len(mine & set(re.findall(r"[a-z][a-z0-9_-]{3,}", text))) >= 2:
                return True
        names = rails.names(query) | {w.lower() for w in re.findall(r"[\w.-]+\.(?:py|md|json|txt|js|ts|csv|db)\b|\b[\w-]{4,}(?=[\\/])", query)}
        names |= {p.lower() for p in re.findall(r"\b(?:in|the)\s+([\w-]{4,})\s+(?:folder|project|directory)\b", query, re.I)}
        return any(n in text for n in names)

    def _root(self) -> str:
        return projects.folder(self.lt)

    def _reopen_for_check(self, messages: list) -> None:
        """All steps are closed, but the app's own check after the answer (checks.Checker) found failing tests: open a fix step
        and a test run, so the model has the tools to fix it and the app runs the tests again (12-20 task hwmon: no tools, the
        model typed its tool calls as text three times)."""
        if self.now() or not messages:
            return
        last = messages[-1]
        text = str(last.get("content") or "") if last.get("role") == "user" else ""
        if not text.startswith("[check]") or "It checked your changes" not in text:
            return
        st = self._dstate()
        if st.get("check_reopen", 0) >= 3:
            return
        st["check_reopen"] = st.get("check_reopen", 0) + 1
        self._dsave(st)
        fix = store.add(self.lt.goal_id, "change", "Fix what the app's check found (the failing tests and lines are in the [check] "
                        "note above). Fix the code, or a test that is wrong; do not delete or weaken a test")
        again = store.add(self.lt.goal_id, "check", "Run the tests again")
        st = self._dstate()
        st.setdefault("app", {})[str(again)] = "tests"
        self._dsave(st)
        tasktree.advance(self.lt.goal_id)

    def fit(self, trim):
        """trim: the old emergency cut, for when even the short prompt is too long."""
        def build(messages: list, specs: list) -> list:
            if self.driver and self.mine:
                self._reopen_for_check(messages)      # 12-20 task hwmon: the final check found failures after the last step
                try:
                    self._drive()                     # the app's own steps (tests, reset) run here, before the model is asked
                except Exception as exc:              # never stop the reply for it: the model is told
                    self.extra += f"The app could not run its step: {exc}\n"
                if self._all:
                    specs[:] = self._offer()          # the tools for this step only (the same list the loop sends)
            note, now = self.note(), self.now()
            if self.ctx and now:
                limit = int(self.ctx * int(self.opt("plan.raw")) / 100)
                if view.too_big(messages, self.chat, note, specs, limit, int(limit * 0.6), store.calls(now["id"]), self._short()):
                    note = self.note()
            sent = self._make(messages, note)
            if self.ctx and context_budget.estimate(sent, specs) >= self.ctx * self.lt.cut_at:
                sent = self._shorten(messages, note, specs, sent)
            if self.ctx and context_budget.estimate(sent, specs) >= self.ctx * self.lt.cut_at:
                sent = trim(sent, specs)
            try:
                self.watch.see(sent, specs, self.steps(), view.raws(self.history), note)
            except Exception:                         # looking on must never stop the work
                pass
            return sent
        build.force, build.ending, build.rule, build.stopped = self.force, self.ending, "plan", self.stopped
        build.busy = lambda: bool(self.driver and self.mine and self.now())
        return build

    def _short(self) -> frozenset:
        """The steps whose result is sent shortened. Once short it stays short, so the prompt's start stays the same."""
        if not self.mine or self.lt.goal_id is None:
            return frozenset()
        try:
            return frozenset(json.loads(db.get_setting(f"short:{self.lt.goal_id}") or "[]"))
        except ValueError:
            return frozenset()

    def _make(self, messages: list, note: str) -> list:
        sent = view.build(messages, self.chat, note, self._short())
        about = driver.ABOUT if self.driver else board.ABOUT
        if sent and sent[0].get("role") == "system" and about not in str(sent[0]["content"]):
            head = driver.driver_system(str(sent[0]["content"])) if self.driver else str(sent[0]["content"])
            sent[0] = dict(sent[0], content=f"{head}\n\n{about}")
        return sent

    def _shorten(self, messages: list, note: str, specs: list, sent: list) -> list:
        """Too full: the older half of the full results is cut down, oldest first, until there is room again. Nothing is dropped."""
        goal = self.ctx * max(self.lt.cut_at - 0.15, 0.3)
        while context_budget.estimate(sent, specs) >= goal:
            full = [s["id"] for s in self.steps() if s["done"] and s["sure"] != "dropped" and s["id"] not in self._short() and len(s["answer"]) > board.SHORT]
            if not full:
                break
            short = sorted(self._short() | set(full[:max(1, len(full) // 2)]))
            db.set_setting(f"short:{self.lt.goal_id}", json.dumps(short))
            sent = self._make(messages, note)
        return sent

    def workings(self) -> dict | None:
        """What the app did before the last model call, for the chat (None when the switch is off or nothing to say)."""
        card = self.watch.take()
        return card if card and self.opt("show.workings") is not False else None

    def force(self) -> dict | str | None:
        """What the next answer must be: a call to this one tool, or (when several fit) any tool call. None = free."""
        tool, self._force = self._force, ""
        if not tool or tool not in self.tools | OWN or self.opt("plan.force") is not True:
            return None
        return {"type": "function", "function": {"name": tool}} if tool in kinds.WEB | {"report", "change_plan"} else "required"

    # ---------- the model wants to stop ----------
    def ending(self, text: str) -> tuple[str, str]:
        """(a reminder to go on with, or ""; a line for the user, or "")."""
        more, line = self._ending(text)
        if not more and self.driver:
            gone = asks.not_there(text, self._proot())
            if gone:
                line += f"\n\nChecked by the app: {', '.join(gone)} {'is' if len(gone) == 1 else 'are'} NOT there. What is said about it above is wrong."
        return more, line

    def _ending(self, text: str) -> tuple[str, str]:
        tool = claims.false(text, self.tools, self.used())
        if tool and self.lied < 2 and (self.mine or len(text) > 200):
            self.lied += 1
            self._force = tool
            return "[check] This is an automatic note from the app, NOT the user. " + claims.say(tool), ""
        if not self.mine or not self.steps():
            return "", ""
        name = claims.unbacked(text, store.job_calls(self.lt.goal_id)) if getattr(self, "lt", None) else ""
        if name and self.lied < 2:                    # 12-20: "fancylib installed" after the install failed
            self.lied += 1
            return "[check] This is an automatic note from the app, NOT the user. " + claims.say_unbacked(name), ""
        if self.driver:
            return self._dending(text)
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
            if self.pending or step["kind"] == "check":
                continue                              # unreported answers stay open; checks are ticked only by a real run
            if step["kind"] in ("find", "understand", "web") and self._planned():
                kept = [c for c in calls if c.get("found") in ("yes", "partly", "whole")]
                if not kept or any(c["tool"] in rails.REPORT and c["ok"] and c.get("kept") is None for c in calls):
                    continue                          # its answer is what was kept, never the closing words
                self.close(step, "\n".join(f"call {c['number']} {c['tool']} {c['what']}: {c['kept']}" for c in kept), "", "high", by_app=True)
                continue
            if step["kind"] in ("change", "write"):
                edits = [c["kept"] for c in calls if c.get("found") == "edit" and c["ok"]]
                answer = "\n".join(edits) or self._did(step) or text[:600]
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
        kept = ""
        if self.driver and self.finished():
            try:
                kept = self.save_result()                 # 12-20 memory: durable result of research / advise / investigate / analyze
            except Exception:
                kept = ""
        if self.sealed or not self.finished() or getattr(self.lt, "no_save", False) or not self.ask:
            return kept
        self.sealed = True
        if self.driver:                               # 12-20: with the app driving, results.py is the memory (no model-picked memories)
            return kept
        ended = keep.outcome(self.base, self.lt, self.steps(), store.kept(self.lt.goal_id))
        more = keep.after(self.base, self.lt, self.steps(), self.ask, self.opt, self._root())
        return "\n".join(x for x in (kept, ended, more) if x)


__all__ = ["OWN", "Plan", "db", "tasks"]
