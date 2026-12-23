"""The driver walks a chain of puzzle pieces (core/pieces) the way it walks a job: every piece becomes one or more steps; pieces that run a
tool are run by the app, way after way, and a failing one gets a small fix loop before the user is asked."""
from __future__ import annotations

import json
import re
from pathlib import Path

from agent_memory import db

from .. import projects, roadmap, tasktree
from ..deepweb import job as deepweb
from ..pieces import cards as piece_cards
from ..pieces import chain, compose, knowhow, maker, ways
from . import appjob, board, jobs, store

FIX_ROUNDS = 2


class NeedsYes(Exception):
    """The permission rules want the user's yes for this call: the app cannot give it, the normal question has to come up."""

    def __init__(self, tool: str, args: dict):
        super().__init__(tool)
        self.tool, self.args_ = tool, args


class PieceWork:
    ask_deep = None                                   # set by api_agent: asks the model with time to think
    gate_of_tools = None                              # set by api_agent: the same permission check as for the model's own calls

    def _compose_plan(self, message: str) -> bool:
        """A request no job fits: pieces in a row, picked by the model, checked and mended by the app."""
        base = getattr(self, "base", None)
        mine = compose.named(message, base) if base else None
        makes = compose.maker(message)
        if makes and (not mine or re.search(r"\b(?:change|edit|modify)\b", message, re.I)):
            rows, bad = chain.check([{"use": makes, "what": message}], piece_cards.all_cards(base))
            return not bad and self._piece_plan(message, rows, [], "the app's own maker")
        if mine:
            rows, bad = chain.check([{"use": mine["name"], "what": compose.what_of(mine, message)}], piece_cards.all_cards(base))
            return not bad and self._piece_plan(message, rows, [], f"the user's own piece {mine['name']}")
        if not self.ask:
            return False
        rows, said = compose.make(self.ask_deep or self.ask, message, base, "tests" in self._commands(), self._piece_usable)
        return bool(rows) and self._piece_plan(message, rows, said, "pieces the model picked")

    def _model_route(self, message: str) -> bool | None:
        """12-21: the model picks the job or the pieces (49 messages: right nearly always; the keyword rules were wrong on half of the traps, like
        "research.py" = research). The keywords are the second opinion: when a quick answer of the model names the same job, that is it (~4 s); when
        they differ, the model thinks about it (~20 s). True = planned; None = no pieces came out, the rules go on."""
        rule = jobs.classify(message)
        deep = deepweb.rows(message, rule) if self.ask and "web_search" in self.tools else []
        if deep:                                      # the user asks for depth: the app's own long research, no guessing
            return self._piece_plan(message, chain.check(deep, piece_cards.all_cards(getattr(self, "base", None)))[0], [], "the words of the request, which ask for depth") or None
        parts = [j for j, _ in jobs.recipe(message)]
        if rule == "app" or not self.ask or str(self.opt("plan.route")) == "rules":
            return None
        tests, base = "tests" in self._commands(), getattr(self, "base", None)
        rows, said = getattr(self, "_first_look", None) or compose.make(self.ask, message, base, tests, self._piece_usable)
        self._first_look = None
        same = lambda r: bool(r and (rule or parts)) and (compose.lone_job(r, message) == rule if not parts else [x["use"][:-4] for x in r if x["use"].endswith("_job")] == parts)   # noqa: E731
        if same(rows) and not (base and compose.own_fits(message, base)):
            return None                               # (a tool of the user's own that may fit: worth thinking about)
        if self.ask_deep:
            rows, said = compose.make(self.ask_deep, message, base, tests, self._piece_usable)
            if same(rows):
                return None
        if not rows:
            return None
        lone = compose.lone_job(rows, message)
        if lone:
            if lone != rule:
                self.extra += f"The app sorted this request as a {lone} job (picked by the model).\n"
            return self._flow_plan(message, lone)
        return self._piece_plan(message, rows, said, "pieces the model picked") or None

    def _wants_work(self, message: str) -> bool:
        """No keyword says that this is work, but it may be ("Is SQLite or DuckDB better for 50 GB?"): a quick look by the model."""
        if not self.driver or not self.ask or str(self.opt("plan.route")) == "rules" or not compose.worth_asking(message):
            return False
        base = getattr(self, "base", None)
        self._first_look = compose.make(self.ask, message, base, False, self._piece_usable)
        if not self._first_look[0] and self.ask_deep and compose.may_be_dated(message):
            # 12-21 which_db: "Is SQLite or DuckDB better for 50 GB?" got no pieces at first look and was answered from memory
            self._first_look = compose.make(self.ask_deep, message, base, False, self._piece_usable)
            if not self._first_look[0] and "web_search" in self.tools:
                self._first_look = chain.check([{"use": "advise_job" if compose.CHOICE.search(message) else "research_job", "what": message}], piece_cards.all_cards(base))
        return bool(self._first_look[0])

    def _piece_usable(self, card: dict) -> bool:
        """Only pieces whose tools are switched on."""
        do = card["do"]
        if "tool" in do:
            return any(w["tool"] in self.tools or w["tool"] not in piece_known() for w in do["tool"])
        if do.get("step") == "web" or do.get("app") == "deep_research" or do.get("job") in ("research", "advise"):
            return "web_search" in self.tools
        return True

    def _piece_plan(self, message: str, rows: list[dict], said: list[str], how: str) -> bool:
        every = piece_cards.all_cards(getattr(self, "base", None))
        rows = deepweb.deepen(rows, message, every) if "web_search" in self.tools else rows
        steps = chain.steps([self._fill_known(r, every, message) for r in rows], every)
        if not steps:
            return False
        st = dict(self._dstate(), flow="pieces", app={}, rules={}, rounds=0, found=[], pieces={}, jobs={})
        self._add_steps(st, steps, {})
        st["web"] = any(s["kind"] == "web" for s in steps)
        self._dsave(st)
        self.extra += (f"The app made this plan from {how}: " + " -> ".join(dict.fromkeys(s["piece"] for s in steps)) + "."
                       + (f" It added {', '.join(said)}." if said else "") + "\n")
        tasktree.advance(self.lt.goal_id)
        return True

    def _fill_known(self, row: dict, cards: dict, message: str) -> dict:
        """A tool needs one file (or folder), and the request names exactly one that is there: filled in by the app, no question to the model."""
        blanks = [b for b in row.get("blanks") or []]
        for slot in list(blanks):
            kind = ((cards.get(row["use"]) or {}).get("in") or {}).get(slot, {}).get("type")
            if kind not in ("file", "folder") or len([b for b in blanks if cards[row["use"]]["in"][b]["type"] == kind]) != 1:
                continue
            for text in (row.get("what") or "", message):
                there = {}
                for name in re.findall(r"[A-Za-z]:[\\/][^\s\"',;]+|(?<![\w/\\])[\w./\\-]*\w", str(text)):
                    full = self._full_path(name.rstrip(".,:;!?)"), folder=kind == "folder") if len(name) > 3 and (kind == "folder" and re.search(r"[\\/]", name) or "." in name[1:]) else ""
                    if full:
                        there[str(Path(full)).lower()] = full
                if len(there) == 1:
                    row = dict(row, fill={**(row.get("fill") or {}), slot: next(iter(there.values()))}, blanks=[b for b in blanks if b != slot])
                    blanks = row["blanks"]
                    break
        return row

    def _add_steps(self, st: dict, steps: list[dict], outer: dict) -> list[int]:
        """The steps of a chain go into the plan (at the end). outer: {row outside a loop: task id}, for rows inside it."""
        ids = {}
        for n, step in enumerate(steps, 1):
            task_id = store.add(self.lt.goal_id, step["kind"], step["title"])
            ids[n], key = task_id, str(task_id)
            if step["app"]:
                st["app"][key] = step["app"]
            if step["rules"]:
                st["rules"][key] = step["rules"]
            if step.get("job"):
                st["jobs"][key] = step["job"]
            meta = {k: step[k] for k in ("piece", "out", "fill", "ways", "blanks", "fail", "block") if step.get(k)}
            meta["uses"] = {slot: ids[at] if at > 0 else outer[-at] for slot, at in step["uses"].items() if at in ids or -at in outer}
            if step.get("seen"):
                meta["seen"] = {**outer, **{max(outer, default=0) + at: ids[pos] for at, pos in step["seen"].items() if pos in ids}}
            if step.get("filled_by"):
                meta["filled_by"] = ids.get(step["filled_by"])
            st["pieces"][key] = meta
        return list(ids.values())

    # ---------- loops ----------
    def _worked(self, step: dict | None) -> bool:
        """Did this step end well? A run by the app: its result. A question: the user said yes. Else: not marked as unverified."""
        if not step or not step["done"]:
            return False
        if step["kind"] == "ask":
            reply = str(step["answer"] or "").split("The user answered:", 1)
            return len(reply) == 2 and appjob.said_yes(reply[1])
        runs = [c for c in store.calls(step["id"]) if c["tool"] == "project_command"]
        if runs:
            return bool(runs[-1]["ok"])
        return step["sure"] not in ("unverified", "dropped") and not str(step["answer"] or "").startswith(("FAILED", "STUCK"))

    def _put_before(self, st: dict, now: dict, rows: list[dict], label: str) -> None:
        """One round of a loop: its pieces go in right before the loop's own step, which is reached again when they are done."""
        meta = st["pieces"][str(now["id"])]
        steps = chain.steps(rows, piece_cards.all_cards(getattr(self, "base", None)))
        for step in steps:
            step["title"] = f"[{label}] {step['title']}"[:400]
            if step["rules"].get("fail") == "repair":
                step["rules"] = {}                    # inside a loop the loop is the repair
        order = [s["id"] for s in self.steps()]
        new = self._add_steps(st, steps, {int(k): v for k, v in (meta.get("seen") or {}).items()})
        at = order.index(now["id"])
        store.reorder(self.lt.goal_id, order[:at] + new + order[at:])
        meta["made"] = [*(meta.get("made") or []), *new]
        self._dsave(st)
        tasktree.advance(self.lt.goal_id)

    def _run_block(self, now: dict) -> None:
        """The driver stands at a loop's own step: another round, the detour, or on."""
        st = self._dstate()
        meta = st["pieces"][str(now["id"])]
        block = meta["block"]
        if "each" in block:
            items = meta.get("items")
            if items is None:
                step = next((s for s in self.steps() if s["id"] == (meta.get("uses") or {}).get("list")), None)
                items = lines_of(str((step or {}).get("answer") or ""))
                meta["items"], meta["at"] = items[:block["max"]], 0
                if len(items) > block["max"]:
                    meta["cut"] = len(items) - block["max"]
            at = meta["at"]
            if at < len(meta["items"]):
                meta["at"] = at + 1
                item = meta["items"][at]
                self._put_before(st, now, chain.with_item(block["each"], item), f"{at + 1} of {len(meta['items'])}")
                return
            bad = self._bad_steps(meta)
            note = f"Done for {len(meta['items'])} parts: " + "; ".join(meta["items"]) if meta["items"] else "The list was empty: nothing to do."
            if meta.get("cut"):
                note += f". {meta['cut']} more were left out (at most {block['max']})"
            if bad:
                note += ". NOT right yet: " + "; ".join(bad)
            self.close(now, note, "", "unverified" if bad or meta.get("cut") or not meta["items"] else "high", by_app=True)
            return
        order = self.steps()
        at = next(i for i, s in enumerate(order) if s["id"] == now["id"])
        before = order[at - 1] if at else None
        rounds = int(meta.get("rounds", 0))
        if (rounds or (before and block["until"] == "passed" and str(before["id"]) in st["app"])) and self._worked(before):
            self.close(now, f"Right after {rounds} more round(s)." if rounds else "Right the first time: no repeat needed.", "", "high", by_app=True)
            return
        if rounds < block["max"]:
            meta["rounds"] = rounds + 1
            self._put_before(st, now, block["loop"], f"round {rounds + 1} of {block['max']}")
        elif block.get("detour") and not meta.get("detoured"):
            meta["detoured"] = True
            self._put_before(st, now, [*block["detour"], *[_later(r, len(block["detour"])) for r in block["loop"]]], "one level down")
        else:
            self.close(now, f"FAILED: still not right after {rounds} rounds" + (" and the detour" if meta.get("detoured") else "") + ".", "", "unverified", by_app=True)
            store.add(self.lt.goal_id, "ask", "Tell the user what still does not work, what was tried in each round, and ask how to go on", after=now)
            tasktree.advance(self.lt.goal_id)

    def _bad_steps(self, meta: dict) -> list[str]:
        """The loops inside this one that gave up, by their words."""
        made = set(meta.get("made") or [])
        return [board._short(s["title"], 80) for s in self.steps() if s["id"] in made and str(s["answer"] or "").startswith("FAILED")
                and (self._dstate()["pieces"].get(str(s["id"])) or {}).get("block")]

    # ---------- what a step rests on ----------
    def _piece_lines(self, now: dict) -> list[str]:
        st = self._dstate()
        meta = (st.get("pieces") or {}).get(str(now["id"]))
        if not meta:
            return []
        if now["kind"] == "ask" and st.get("draft"):
            return ["THE DRAFT (show it to the user as it is, then ask):\n" + maker.shown(st["draft"])]
        if now["kind"] == "ask" and st.get("project"):
            return ["THE DRAFT (show it to the user as it is, then ask):\n" + roadmap.shown_draft(st["project"])]
        if now["kind"] == "ask" and st.get("knowhow"):
            return ["THE DRAFT (show it to the user as it is, then ask):\n" + "\n".join(f"- {n} {json.dumps(st['knowhow'][n]['example'], ensure_ascii=False)}" for n in knowhow.trials(st["knowhow"]))
                    + "\nNot tried, because they could change something: " + (", ".join(n for n in st["knowhow"] if n not in knowhow.trials(st["knowhow"])) or "none")]
        if meta.get("piece") == "describe_tool" and now["kind"] == "decide":
            more = ["DONE'S ANSWER MUST BE EXACTLY THESE LINES, each on a line of its own:\n" + maker.LINES]
        else:
            more = []
        numbers = {s["id"]: s["n"] for s in self.steps()}
        rests = sorted({i for i in meta.get("uses", {}).values() if i in numbers}, key=numbers.get)
        return ["HANDED OVER TO THIS STEP: " + "; ".join(f"step {numbers[i]}: {self._package(i)}" for i in rests) + ". The full results stand above.", *more] if rests else more

    def _package(self, task_id: int) -> str:
        """The same short form for whatever a piece gives: did it work, which files."""
        step = next(s for s in self.steps() if s["id"] == task_id)
        made = [task_id, *((self._dstate().get("pieces") or {}).get(str(task_id), {}).get("made") or [])]
        files = list(dict.fromkeys(str(c["what"]).strip() for i in made for c in store.calls(i) if c["ok"] and c["tool"] in ("write_file", "edit_file")))
        how = "worked" if self._worked(step) else "NOT finished: read what is missing" if step["sure"] == "unverified" else "nothing came out" if step["sure"] == "dropped" else "done"
        return how + (f", files {', '.join(files[-6:])}" if files else "")

    def _value(self, task_id: int, kind: str) -> str:
        """What an earlier step gave, as a value for a tool: a path for a file, else its words."""
        step = next((s for s in self.steps() if s["id"] == task_id), None)
        if not step:
            return ""
        answer = str(step["answer"] or "")
        if kind in ("file", "folder"):
            made = [task_id, *((self._dstate().get("pieces") or {}).get(str(task_id), {}).get("made") or [])]
            edits = [str(c["what"]).strip() for i in made for c in store.calls(i) if c["ok"] and c["tool"] in ("write_file", "edit_file")]
            for name in [*reversed(edits), *re.findall(r"[A-Za-z]:\\[^\s\"'`,;]+|[\w./\\-]+\.\w{1,5}\b", answer)]:
                full = self._full_path(name, folder=kind == "folder")
                if full:
                    return full
            return ""
        return answer[:4000]

    def _piece_values(self, meta: dict, card: dict) -> tuple[dict, list[str]]:
        values = dict(meta.get("fill") or {})
        for slot, task_id in (meta.get("uses") or {}).items():
            values.setdefault(slot, self._value(task_id, (card["in"].get(slot) or {}).get("type", "text")))
        if meta.get("filled_by"):
            step = next((s for s in self.steps() if s["id"] == meta["filled_by"]), None)
            values.update(values_of(str((step or {}).get("answer") or ""), [n for n in card["in"] if n != "what"]))
        return values, [s for s, spec in card["in"].items() if s != "what" and not spec.get("optional") and not str(values.get(s) or "").strip()]

    # ---------- new pieces: tried by the app, saved after the user's yes ----------
    def _maker_step(self, now: dict, name: str) -> tuple[bool, str]:
        if name == "find_out":
            from ..loops import app as loops
            return loops.step(self, now)
        if name == "deep_research":
            return deepweb.step(self, now)
        st, base = self._dstate(), getattr(self, "base", None)
        wish = store.message(self.lt.goal_id) or self.message
        if name == "try_tool":
            step = next((s for s in reversed(self.steps()) if s["done"] and "name:" in str(s["answer"] or "").lower() and "command:" in str(s["answer"] or "").lower()), None)
            said = maker.parse((step or {}).get("answer") or "")
            card, bad = maker.tool_card(said, base)
            scripts = [str(self._full_path(str(c["what"]).strip()) or "") for c in store.job_calls(self.lt.goal_id) if c["ok"] and c["tool"] in ("write_file", "edit_file") and str(c["what"]).strip().lower().endswith(".py")]
            folder = str(Path(scripts[-1]).parent) if scripts and scripts[-1] else self._proot()
            if not bad:
                card = maker.whole_paths(card, folder)
                said["examples"], bad = maker.samples(card, said["examples"], base, folder)
            if bad:
                return False, "The description is not complete:\n- " + "\n- ".join(bad) + "\nThe lines are:\n" + maker.LINES

            def call(tool: str, args: dict) -> str:
                args.setdefault("cwd", folder or ".")
                if self.gate_of_tools and self.gate_of_tools(tool, args):
                    raise ValueError("The user's permission settings do not let the app run this command by itself (Tools page, Permissions).")
                return self._run(tool, args)
            ok, out, tried = ways.run(card["name"] + "_try", card["do"]["tool"], said["examples"], call, None, folder)
            if ok:
                st["draft"] = card
                self._dsave(st)
            return ok, board._short(out, 2500) + "\ntried: " + "; ".join(tried)
        if name in ("draft_project", "save_project"):
            return self._project_step(name, st, wish)
        if name in ("propose_knowhow", "try_knowhow"):
            return self._knowhow_step(name, st, wish)
        if name == "draft_workflow":
            steps = [s for s in self.steps() if s["done"] and s["kind"] == "ask"]
            reply = str(steps[-1]["answer"]).split("The user answered:", 1)[-1].strip() if steps and st.get("draft") else ""
            named = compose.named(wish, base)
            old = st.get("draft") if reply else named if named and "chain" in named["do"] else None
            card, bad = maker.workflow(self.ask_deep or self.ask, wish, base, old, reply, self._piece_usable)
            if bad:
                return False, "The pieces do not fit together yet: " + "; ".join(bad)
            st["draft"], st["draft_new"] = card, not (old and piece_cards.own(base).get(card["name"]))
            self._dsave(st)
            return True, maker.shown(card)
        asked = next((s for s in reversed(self.steps()) if s["done"] and s["kind"] == "ask"), None)
        if not st.get("draft") or not self._worked(asked):
            return True, "NOTHING WAS SAVED: the user did not say yes. Tell the user plainly."
        card = st["draft"]
        if "tool" in card["do"]:
            card = maker.own_script(card, base, self._proot())
        try:
            saved = piece_cards.save(base, card, "agent")
        except ValueError as exc:
            return False, str(exc)
        return True, f"Saved as the piece {saved['name']} (version {saved['version']}). The user starts it with: Run {saved['name'].replace('_', ' ')}: ... It is on the Pieces page, to change or roll back."

    def _project_step(self, name: str, st: dict, wish: str) -> tuple[bool, str]:
        asked = [s for s in self.steps() if s["done"] and s["kind"] == "ask"]
        if name == "draft_project":
            reply = str(asked[-1]["answer"]).split("The user answered:", 1)[-1].strip() if asked and st.get("project") else ""
            said = roadmap.clean((self.ask_deep or self.ask)(roadmap.question(wish, st.get("project") if reply else None, reply), roadmap.SHAPE))
            if not said:
                return False, "The model gave no plan for the project."
            if said["folder"] and not self._full_path(said["folder"], folder=True):
                said["folder"] = str(Path(said["folder"])) if re.match(r"^[A-Za-z]:[\\/]|^/", said["folder"]) and str(said["folder"]).replace("\\", "/").lower() in wish.replace("\\", "/").lower() else ""
            st["project"] = said
            self._dsave(st)
            return True, roadmap.shown_draft(said)
        if not st.get("project") or not self._worked(asked[-1] if asked else None):
            return True, "NO PROJECT WAS MADE: the user did not say yes. Tell the user plainly."
        d = st["project"]
        if d["folder"] and not Path(d["folder"]).is_dir():
            try:
                Path(d["folder"]).mkdir(parents=True)
            except OSError as exc:
                return False, f"The folder {d['folder']} could not be made: {exc}"
        project_id = roadmap.save(d["name"], d["goal"], d["folder"], d["steps"])
        return True, f"Made. {roadmap.shown(projects.get(project_id))}\nThe user goes on with: \"next step\" (or \"next step of {d['name']}\"), and asks \"where are we in {d['name']}\" any time, in any chat."

    # ---------- a step of a project's roadmap as this chat's job ----------
    def _roadmap_message(self, message: str) -> str | None:
        """"next step" becomes that step's own request; "where are we" and "add step: ..." are answered from the roadmap. None = the app has told the
        model what to say, no job; the same message back = nothing about a roadmap."""
        what = roadmap.wants(message)
        if what not in ("next", "where", "add"):
            return message
        project_id = getattr(self.lt, "project_id", None)
        if what == "add":
            project, text = roadmap.add(message, project_id)
            if not project:
                return message
            self.extra = f"The app added the step \"{text}\". Tell the user in one line.\n{roadmap.shown(project)}"
            return None
        project = roadmap.find(roadmap.named(message), project_id)
        if not project:
            return message
        step = roadmap.following(project["id"])
        if what == "where" or not step:
            self.extra = (f"{roadmap.shown(project)}\nFrom the app's own records: tell the user from this where the project stands and what comes next"
                          + (" (\"next step\" starts it)." if step else ". All steps are done.") + " No tools needed.")
            return None
        self.lt.project_id = project["id"]
        self._roadmap = {"project": project["id"], "step": step["id"]}
        self.extra = (f"{roadmap.shown(project)}\nTHIS JOB IS STEP {step['n']} of that project. Do only this step; the later ones come in jobs of their own.\n")
        text = roadmap.job_text(project, step)
        for m in reversed(self.history):
            if m.get("role") == "user" and str(m.get("content") or "").strip() == message.strip():
                m["content"] = text + f"\n(step {step['n']} of the project {project['name']})"
                break
        return text

    def _roadmap_tick(self) -> list[str]:
        """At the end of a job that was a roadmap step: the app ticks it, or says why not. Lines for the facts."""
        link = json.loads(db.get_setting(f"roadmap:{self.lt.goal_id}") or "null")
        project = projects.get(link["project"]) if link else None
        step = next((s for s in roadmap.steps_of(link["project"]) if s["id"] == link["step"]), None) if project else None
        if not step:
            return []
        bad = [str(s["title"])[:80] for s in self.steps() if s["sure"] == "unverified"]
        tests = [c for c in store.job_calls(self.lt.goal_id) if c["tool"] == "project_command" and str(c["what"]).startswith("tests")]
        fails = bool(tests) and not tests[-1]["ok"]
        roadmap.mark(step["id"], roadmap.DOING if fails or bad else roadmap.DONE, self.lt.goal_id, "tests fail" if fails else "not verified: " + "; ".join(bad)[:200] if bad else "")
        after = roadmap.following(project["id"])
        return [f"Project {project['name']}: step {step['n']} " + ("is NOT done yet" if fails or bad else "done") + (f". Next: {after['n']}. {after['text'][:160]} (say \"next step\")" if after else ". That was the last step.")]

    def _knowhow_step(self, name: str, st: dict, wish: str) -> tuple[bool, str]:
        from .. import mcp
        base = getattr(self, "base", None)
        specs = [s["function"] for s in mcp.pack_specs(base)]
        packs = sorted({s["name"].split("__")[0] for s in specs})
        named = [p for p in packs if re.search(rf"(?<![a-z0-9]){re.escape(p.lower())}(?![a-z0-9])", re.sub(r"[_-]", " ", wish.lower())) or p.lower() in wish.lower()]
        mine = [s for s in specs if s["name"].split("__")[0] in (named or packs[:1] if len(packs) == 1 else named)]
        if not mine:
            return False, "Which server? These are switched on: " + (", ".join(packs) or "none. Switch one on first (Tools page, MCP)")
        names, ask = [s["name"] for s in mine], self.ask_deep or self.ask
        docs = next((str(s["answer"]) for s in self.steps() if s["kind"] == "web" and s["done"]), "")
        if name == "propose_knowhow":
            rows = knowhow.clean(ask(knowhow.question(mine, docs), knowhow.shape(names)), names)
            if not rows:
                return False, "The model gave no list."
            st["knowhow"] = rows
            self._dsave(st)
            return True, "\n".join(f"{n}: needs {', '.join(r['needs']) or 'nothing'}; makes {', '.join(r['makes']) or '-'}" + (f"; {r['note']}" if r["note"] else "") for n, r in rows.items())
        rows = st.get("knowhow") or {}
        asked = next((s for s in reversed(self.steps()) if s["done"] and s["kind"] == "ask"), None)
        if not self._worked(asked):
            knowhow.save(base, {n: dict(r, tried="not tried") for n, r in rows.items()})
            return True, "Nothing was tried (the user did not say yes). What the model thinks is saved, marked as not tried."
        allowed = {n: json.dumps(r["example"], sort_keys=True) for n, r in rows.items()}      # the user's yes was for these calls
        said, errors = knowhow.try_all(rows, lambda tool, args: self._run(tool, args))
        if errors:
            again = knowhow.clean(ask(knowhow.question(mine, docs, errors, rows), knowhow.shape(names)), names)
            better = {n: r for n, r in again.items() if n in rows}
            same = {n: r for n, r in better.items() if json.dumps(r["example"], sort_keys=True) == allowed.get(n)}
            if same and len(same) == len(better):     # only the order changed: tried again; new values would need a new yes
                said, errors = knowhow.try_all(better, lambda tool, args: self._run(tool, args))
            else:
                for n, r in better.items():
                    r["tried"] = said.get(n, "not tried")
            rows = better or rows
        knowhow.save(base, rows)
        good = [n for n, w in said.items() if w == "worked"]
        return True, f"Worked: {', '.join(good) or 'none'}." + (" Did not work: " + "; ".join(errors)[:1500] if errors else "") + " Saved: the app now puts the steps before and after each command into every plan by itself."

    # ---------- a piece that runs a tool ----------
    def _run_piece(self, now: dict) -> bool:
        """The app runs the piece in front. False = the model has to do it (a permission question must come up)."""
        st = self._dstate()
        meta = st["pieces"][str(now["id"])]
        card = piece_cards.all_cards(getattr(self, "base", None)).get(meta["piece"]) or {"in": {}}
        values, missing = self._piece_values(meta, card)
        change = meta.get("change") or {}
        if card.get("careful"):                       # the user's yes comes first, whoever put the pieces together
            order = self.steps()
            at = next(i for i, s in enumerate(order) if s["id"] == now["id"])
            last = order[at - 1] if at else None
            if last and last["kind"] == "ask" and "The user answered:" in str(last["answer"] or ""):
                if not self._worked(last):
                    self.close(now, "Not run: the user did not say yes.", "", "dropped", by_app=True)
                    return True
            else:
                words = "; ".join(f"{k}: {board._short(str(v), 300)}" for k, v in values.items())
                ask = store.add(self.lt.goal_id, "ask", f"Ask the user: may the app do this now? {card['about']} ({words})"[:390])
                store.reorder(self.lt.goal_id, [*(s["id"] for s in order[:at]), ask, *(s["id"] for s in order[at:])])
                tasktree.advance(self.lt.goal_id)
                return False

        def call(tool: str, args: dict) -> str:
            args.update(change)
            if self.gate_of_tools and self.gate_of_tools(tool, args):
                raise NeedsYes(tool, args)
            return self._run(tool, args)

        def work(_plan, _step):
            if missing:
                return False, "Not run: no value for " + ", ".join(missing)
            ok, out, tried = ways.run(meta["piece"], meta["ways"], values, call, getattr(self, "base", None), self._proot())
            return ok, out + "\ntried: " + "; ".join(tried)

        try:
            ok, out = self._pc(meta["piece"], {"cwd": self._proot(), "check": work, "shown": f"the piece {meta['piece']}"}, now)
        except NeedsYes as need:
            st["app"].pop(str(now["id"]), None)
            st.setdefault("hand", {})[str(now["id"])] = need.tool
            self._dsave(st)
            self.extra += f"This step needs the user's permission. Call {need.tool} with exactly {need.args_}; the app shows the question. Then call done with what it gave.\n"
            return False
        note = board._short(out, 3000)
        if ok:
            if change:
                ways.remember(getattr(self, "base", None), meta["piece"], 0, meta["ways"][0]["tool"], change, "worked out in a job")
            self.close(now, note, "", "high", by_app=True)
            return True
        self.close(now, "FAILED: " + note, "", "unverified", by_app=True)
        tries = int(meta.get("tries", 0)) + 1
        if meta.get("fail") == "next":
            return True
        if meta.get("fail") == "stop" or tries > FIX_ROUNDS:
            store.add(self.lt.goal_id, "ask", f"Tell the user that {meta['piece']} did not work, what was tried and what the error says, and ask how to go on", after=now)
            tasktree.advance(self.lt.goal_id)
            return True
        names = missing or sorted({k for w in meta["ways"] for k in (w.get("args") or {})})
        fix = store.add(self.lt.goal_id, "decide", f"{meta['piece']} failed; its result above says why. Work out what to change. In done's answer, one line each: name: value. "
                        f"Names you can set: {', '.join(names)}", after=now)
        again = store.add(self.lt.goal_id, "check", now["title"], after=now, offset=2)
        st = self._dstate()
        st["pieces"][str(fix)] = {"piece": meta["piece"], "out": "text", "uses": {"error": now["id"]}, "fixes": again}
        st["pieces"][str(again)] = dict(meta, tries=tries, filled_by=fix if missing else meta.get("filled_by"), fixed_by=fix)
        st["app"][str(again)] = "piece"
        self._dsave(st)
        tasktree.advance(self.lt.goal_id)
        return True

    def _piece_change(self, now: dict) -> None:
        """What the fix step said goes into the next run of the piece."""
        st = self._dstate()
        meta = st["pieces"][str(now["id"])]
        if not meta.get("fixed_by"):
            return
        step = next((s for s in self.steps() if s["id"] == meta["fixed_by"]), None)
        known = {k for w in meta["ways"] for k in (w.get("args") or {})}
        change = dict(meta.get("change") or {})
        change.update(values_of(str((step or {}).get("answer") or ""), sorted(known), alone=False))
        meta["change"] = change
        self._dsave(st)


def values_of(text: str, names: list[str], alone: bool = True) -> dict[str, str]:
    """"name: value" however it is written: 12-21 use_tool, the real model wrote "count_tool: path = C:/x.txt" and the app saw no path.
    alone: only one value is wanted, so an answer that is just the value counts too."""
    out = {}
    marks = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    if not marks:
        return out
    for m in re.finditer(rf"(?<![\w/\\.-])({marks})[\"'`*]*\s*(?::|=)\s*(.*?)\s*(?=(?:[;,|]|\s)\s*[-*\"'`]*(?:{marks})[\"'`*]*\s*(?::|=)|\n|$)", str(text or ""), re.S):
        value = m[2].strip().strip("`\"'* ").rstrip(";,|").strip("`\"' ")
        if value:
            out.setdefault(m[1], value)
    if not out and alone and len(names) == 1 and str(text or "").strip() and "\n" not in str(text).strip():
        out[names[0]] = str(text).strip().strip("`\"'* ")
    return out


def lines_of(text: str) -> list[str]:
    """The entries of a list the model wrote: "- x", "1. x", or plain lines when there are no marks."""
    rows = [re.sub(r"[*_`]{2,}", "", m).strip() for m in re.findall(r"^\s*(?:[-*\u2022]|\d+[.)])\s+(.+?)\s*$", text, re.M)]
    rows = rows or [x.strip() for x in text.splitlines() if x.strip()]
    return list(dict.fromkeys(r for r in rows if len(r) > 2))


def _later(row: dict, by: int) -> dict:
    """The row stands *by* places further down: numbers of rows before it in the same list move along."""
    return dict(row, **{"from": {k: v + by if v > 0 else v for k, v in (row.get("from") or {}).items()}})


def piece_known() -> set[str]:
    from .. import agent_tools
    try:
        return {s["function"]["name"] for s in agent_tools.specs({}, None)}
    except Exception:
        return {"run_command", "web_search", "web_fetch", "write_file", "edit_file", "read_file"}


__all__ = ["PieceWork", "NeedsYes", "Path"]
