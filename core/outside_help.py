"""THE HELPER: when a step does not work after all the app's own mending, an outside model is asked for advice, he says yes to the exact text first, and the local model works with the answer. Back and forth, up to a limit for each step.
Asked at three places: a step is about to be given up (stack.py), the same call kept failing (agent_loop.py), the model calls ask_for_help. Not switched on for this chat = everything goes as it did without it."""
from __future__ import annotations

import json
import re

from . import approvals, contacts, leave_check, live, outside, outside_chain, outside_clean, outside_text, stack

from .policy import NotRun

GO_ON = "{0}No outside help came for this step. "


class Helper:
    def __init__(self, base, access, fit, projects) -> None:
        """fit: core/stack_chat.py of this reply. projects(): the numbers of the chat's project and of those it uses."""
        self.base, self.access, self.fit, self.projects = base, access, fit, projects
        self.waiting, self.answered, self.loose = None, False, {}      # waiting: what is to be asked before the next turn; loose: for work without a step

    # ---------- may it, and for which step ----------
    def node(self) -> dict:
        s = self.fit.s
        return s.here if s.here and not s.over else self.loose

    def flags(self) -> dict:
        return outside.flags(self.base, self.projects())

    def can(self, node: dict | None = None) -> bool:
        node = self.node() if node is None else node
        return bool(not node.get("outside_no") and not self.fit.s.held() and len(node.get("outside") or []) < outside.load(self.base)["rounds"] and outside.line(self.base, "helper") and self.flags()["on"])

    def want(self, why: str, node: dict | None = None, result: str = "", end=None) -> bool:
        """True = it is asked before the next turn. end: what he is told when no answer comes; without it the step is given up as usual."""
        node = self.node() if node is None else node
        if self.waiting or not self.can(node):
            return False
        self.waiting = {"node": node, "why": why, "result": result, "end": end}
        return True

    # ---------- asking ----------
    def _tried(self, node: dict, files: bool) -> str:
        """The app's own record of the step, without what stands in files."""
        rows = []
        for row in (node.get("log") or [])[-14:]:
            if not files:
                row = re.sub(r"(?s)^(call \d+: (?:changed|wrote) [^\n]*?): .*?(  -> FAILED)?$", r"\1\2", row)
                head, said, _ = row.partition("\n    it said:")
                row = head if said and outside_clean.READS.search(head) else row
            rows.append(row[:600])
        return "\n".join(rows)

    def text(self, node: dict, happened: str, given: dict | None = None) -> str:
        """Exactly what goes out."""
        s, given, files = self.fit.s, given or {}, self.flags()["files"]
        top = s.path(node)[0] if node.get("id") else {}
        his = next((str(m.get("content")) for m in reversed(self.fit.loop) if stack.by_him(m)), "")
        job = str(top.get("what") or self.fit.his(his))
        step = str(node.get("what") or given.get("step") or job)
        tried = "\n".join(x for x in (str(given.get("tried") or ""), self._tried(node, files)) if x)
        code = str(given.get("code") or "") if files else "left out, the user keeps his files to himself. Ask for a command that shows what you must know"
        text = outside_text.request(step, job, str(node.get("done_when") or given.get("done") or ""), happened, tried, code, node.get("outside") or [])
        return outside_clean.secrets(self.base, text if files else outside_clean.without_files(text, outside_clean.read(self.fit.loop)))

    def _breaks(self, text: str):
        """Generator. What in this text he does not want to be sent (core/leave_check.py); {} = nothing."""
        lines = leave_check.rules(self.access.opt)
        return (yield from live.call("Checking that nothing goes out that you do not want", leave_check.look, lines, text)) if lines else {}

    def _ask(self, node: dict, happened: str, given: dict | None = None):
        """Generator. What the local model gets to read, or "" when nobody answered or he said no."""
        rows = outside.line(self.base, "helper")
        text = outside_text.begin(rows, self.text(node, happened, given))
        found = yield from self._breaks(text)
        at_once = outside.load(self.base)["roles"]["helper"]["several"] and sum(r["service"]["kind"] != "way" for r in rows) > 1
        if found or not self.flags()["auto"]:
            yes = yield from approvals.wait({"summary": f"It is stuck. Ask {outside_chain.names(rows, at_once)} for advice? This text then LEAVES YOUR PC:", "detail": f"{leave_check.say(found)}\n\n{text}".strip(), "wait": self.access.opt("answers.wait"), "tall": True})
            if yes is not True:
                node["outside_no"] = True             # not asked again at this step
                return ""
            still = outside.line(self.base, "helper")
            rows = [r for r in rows if r in still] if self.flags()["on"] else []      # he may have switched something off in the meantime
        s = self.fit.s
        at = f"You are still at step {s.number(node)}: {stack.cut(node['what'], 400)}" if node.get("id") else ""
        by_way = next((r["contact"] for r in rows if r["service"]["kind"] == "way"), None)
        if by_way and rows[0]["service"]["kind"] == "way":
            return self._by_way(node, by_way, text, at)
        try:
            got = yield from live.call("Asking for outside help", outside_chain.several if at_once else outside_chain.ask, self.base, "helper", rows, text)
        except outside_chain.Nobody as exc:
            if by_way:
                return self._by_way(node, by_way, text, at)
            node["outside_no"] = True
            yield {"type": "tool", "name": "outside help", "detail": "nobody answered", "ok": False, "result": str(exc)[:1500]}
            return ""
        answer = outside_clean.back(got["text"])
        yield {"type": "tool", "name": "outside help", "detail": got["said"], "ok": True, "result": (f"Refused before: {'; '.join(got['before'])}\n\n" if got["before"] else "") + answer}
        past = node.setdefault("outside", [])
        if past:
            past[-1]["report"] = outside_clean.secrets(self.base, happened)[:1500]
        past.append({"answer": got["text"][:4000], "who": f"{got['service']}, {got['model']}"})
        return outside_text.helper(dict(got, text=answer), max(0, outside.load(self.base)["rounds"] - len(past)), at)

    def _by_way(self, node: dict, contact: dict, text: str, at: str) -> str:
        """A contact with instructions: the local model asks it itself."""
        node.setdefault("outside", []).append({"answer": "(asked by the local model)", "who": contact["name"]})
        return f"You were stuck. {contacts.way(self.access.chat_id, self.base, contact, text)}\n{at}"

    def contact(self, args: dict):
        """Generator, the tool ask_contact: he sees the text, says yes, and it is asked."""
        many = contacts.several(self.base, args.get("name"))
        c = many[0] if len(many) == 1 else {"name": " and ".join(x["name"] for x in many), "kind": "key"}
        question = str(args.get("question") or "").strip()
        if not question:
            raise ValueError("question: what is to be asked, understood alone.")
        rows = [outside.row(outside.load(self.base), {"service": x["id"]}) for x in many]
        text = outside_clean.secrets(self.base, outside_text.begin(rows if len({r.get('first') for r in rows}) == 1 else [], question))[:outside_text.LONG]
        found = yield from self._breaks(text)
        if found.get("line"):      # it wrote the text itself: once more without it, he need not be asked for that
            raise NotRun(f"This was not sent. The user does not want this sort of thing to leave his PC: \"{found['line']}\". It is about these words: {found['words']!r}. {found['reason']} Ask again without that; when it can not be asked without it, do without the outside model and tell him so.")
        if found or not self.flags()["auto"]:
            yes = yield from approvals.wait({"summary": f"Ask {c['name']}? This text then LEAVES YOUR PC:", "detail": f"{leave_check.say(found)}\n\n{text}".strip(), "wait": self.access.opt("answers.wait"), "tall": True})
            if yes is not True:
                raise NotRun("The user did not want this to be sent. Go on without it.")
        if c["kind"] == "way":
            return contacts.way(self.access.chat_id, self.base, c, text)
        try:
            got = yield from live.call(f"Asking {c['name']}", outside_chain.several if len(rows) > 1 else outside_chain.ask, self.base, "contact", rows, text)
        except outside_chain.Nobody as exc:
            raise ValueError(f"{c['name']} did not answer. {exc}") from None
        return f"{c['name']} answered. {outside_text.OUTSIDE.format(who=c['name'])}\n{outside_text.advice(outside_clean.back(got['text']))}"

    def due(self):
        """Generator, before the next turn: (what the model is told, what he is told and the reply ends)."""
        w, self.waiting = self.waiting, None
        said = yield from self._ask(w["node"], w["why"])
        if said:
            return outside_text.NOTE + said, ""
        if w["end"]:
            return "", w["end"]()
        w["node"]["outside_no"] = True
        return GO_ON.format(outside_text.NOTE) + self.fit.give_up(w["node"], w["why"], w["result"]), ""

    def hand(self, call: dict, args: dict, usual):
        """Generator, in place of the tool ask_for_help. usual(): the way without outside help, a text for him to copy."""
        self.answered, given = False, {k: str(args.get(k) or "") for k in ("step", "done", "happened", "tried", "code")}
        said = yield from self._ask(self.node(), given["happened"], given)
        if not said:
            return (yield from usual())
        self.answered = True
        self.fit.words()
        self.fit.note({"name": call["name"], "arguments": json.dumps({"text": "advice from outside"})}, said)
        return said
