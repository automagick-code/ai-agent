"""The driver walks a chain of puzzle pieces (core/pieces) the way it walks a job: every piece becomes one or more steps; pieces that run a
tool are run by the app, way after way, and a failing one gets a small fix loop before the user is asked."""
from __future__ import annotations

import re
from pathlib import Path

from .. import tasktree
from ..pieces import cards as piece_cards
from ..pieces import chain, compose, maker, ways
from . import appjob, board, store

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

    def _piece_usable(self, card: dict) -> bool:
        """Only pieces whose tools are switched on."""
        do = card["do"]
        if "tool" in do:
            return any(w["tool"] in self.tools or w["tool"] not in piece_known() for w in do["tool"])
        if do.get("step") == "web" or do.get("job") in ("research", "advise"):
            return "web_search" in self.tools
        return True

    def _piece_plan(self, message: str, rows: list[dict], said: list[str], how: str) -> bool:
        steps = chain.steps(rows, piece_cards.all_cards(getattr(self, "base", None)))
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
                meta["seen"] = {**outer, **{at: ids[pos] for at, pos in step["seen"].items() if pos in ids}}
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
        numbers = {s["id"]: s["n"] for s in self.steps()}
        rests = sorted({i for i in meta.get("uses", {}).values() if i in numbers}, key=numbers.get)
        return ["HANDED OVER TO THIS STEP: " + "; ".join(f"step {numbers[i]}: {self._package(i)}" for i in rests) + ". The full results stand above."] if rests else []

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
            for name, value in re.findall(r"^\W*(\w+)\W*[:=]\s*(.+?)\s*$", str((step or {}).get("answer") or ""), re.M):
                if name in card["in"]:
                    values[name] = value.strip("`\"' ")
        return values, [s for s, spec in card["in"].items() if s != "what" and not spec.get("optional") and not str(values.get(s) or "").strip()]

    # ---------- new pieces: tried by the app, saved after the user's yes ----------
    def _maker_step(self, now: dict, name: str) -> tuple[bool, str]:
        st, base = self._dstate(), getattr(self, "base", None)
        wish = store.message(self.lt.goal_id) or self.message
        if name == "try_tool":
            step = next((s for s in reversed(self.steps()) if s["done"] and "name:" in str(s["answer"] or "").lower() and "command:" in str(s["answer"] or "").lower()), None)
            said = maker.parse((step or {}).get("answer") or "")
            card, bad = maker.tool_card(said, base)
            if bad:
                return False, "The description is not complete:\n- " + "\n- ".join(bad) + "\nThe lines are:\n" + maker.LINES

            def call(tool: str, args: dict) -> str:
                args.setdefault("cwd", self._proot() or ".")
                if self.gate_of_tools and self.gate_of_tools(tool, args):
                    raise ValueError("The user's permission settings do not let the app run this command by itself (Tools page, Permissions).")
                return self._run(tool, args)
            ok, out, tried = ways.run(card["name"] + "_try", card["do"]["tool"], said["examples"], call, None, self._proot())
            if ok:
                st["draft"] = card
                self._dsave(st)
            return ok, board._short(out, 2500) + "\ntried: " + "; ".join(tried)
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
        names = sorted({k for w in meta["ways"] for k in (w.get("args") or {})} | set(missing))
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
        for name, value in re.findall(r"^\W*(\w+)\W*[:=]\s*(.+?)\s*$", str((step or {}).get("answer") or ""), re.M):
            if name in known:
                change[name] = value.strip("`\"' ")
        meta["change"] = change
        self._dsave(st)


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
