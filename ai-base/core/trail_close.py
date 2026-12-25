"""CLOSING AN ITEM of a long job (core/trail_job.py): what came out, and is it really so?
core/trail.py can prove a changed program by a command. What was looked up, decided, written down or installed it can not prove. Here ONE side question with an empty context says what came out;
for every statement it must copy a line from what the tools really answered, and the app looks whether that line stands there. No line = the statement is kept, but marked."""
from __future__ import annotations

import json
import re

from .trail import NOTE, Trail, cut, flat

DONE, PART, NO, HIS = "done", "a part is missing", "can not be done", "only the user can say how it goes on"
UNSHOWN = "(not shown)"
RESULT = 600                                          # characters of a result: all later workers read it
WEB = ("web_search", "web_fetch")
SYSTEM = "You keep the record of a worker. You do not do the work and give no advice. You only read what was done and what came out. What you can not see, you do not claim. Answer in English."
CLOSE = {"type": "object", "required": ["facts", "learnt", "files", "missing", "state"], "properties": {
    "facts": {"type": "array", "maxItems": 6, "items": {"type": "object", "required": ["fact", "line", "call"], "properties": {"fact": {"type": "string", "maxLength": 220}, "line": {"type": "string", "maxLength": 260}, "call": {"type": "integer"}}}},
    "learnt": {"type": "string", "maxLength": 200}, "files": {"type": "array", "maxItems": 10, "items": {"type": "string", "maxLength": 160}},
    "missing": {"type": "string", "maxLength": 300}, "state": {"enum": [DONE, PART, NO, HIS]}}}
ON, DETOUR, OFF = "it answers the step", "a detour that the step needs", "it is about something else"
DRIFT = {"type": "object", "required": ["looks_at", "is", "why"], "properties": {"looks_at": {"type": "string", "maxLength": 160}, "is": {"enum": [ON, DETOUR, OFF]}, "why": {"type": "string", "maxLength": 240}}}
STOP = set("the and for that this with from what which when have has was were are not you your they them into will can its it's then than there here been one all any how why who does did done step file files user".split())


class Inner(Trail):
    """The trail of ONE item. quiet: nothing in it can be shown by "changed a file and ran a command", so core/trail.py is not asked about it."""
    quiet = False

    def words_of(self, call: dict) -> dict:
        try:
            a = json.loads(call["arguments"] or "{}")
        except ValueError:
            a = {}
        return a if isinstance(a, dict) else {}

    def note(self, call: dict, got: str, root: str = "") -> bool:
        wants, a = super().note(call, got, root), self.words_of(call)
        row = self.rows[-1]
        row["tool"], row["arg"] = call["name"], str(a.get("command") or a.get("path") or a.get("url") or a.get("query") or a.get("text") or a.get("call") or "")
        if call["name"] in WEB:                       # core/trail.py writes "looked at None" for these two
            row["text"] = f"call {self.calls}: {'searched the web for' if call['name'] == 'web_search' else 'read the page'} {row['arg']}{'  -> FAILED: ' + cut(got, 200) if row['bad'] else ''}"
        if a.get("want"):
            row["text"] += f" (looking for: {cut(a['want'], 120)})"
        return wants

    def look(self, why: str) -> None:
        if self.quiet:
            self.looked, self.news = self.calls, False
            return
        self.calm(super().look, why)

    def trouble(self, messages: list, turn_start: int) -> None:
        self.calm(super().trouble, messages, turn_start)

    def home(self, messages: list) -> list:
        return self.calm(super().home, messages) or messages

    def calm(self, do, *more):
        try:
            return do(*more)
        except (ValueError, KeyError, TypeError) as exc:      # no readable answer: the work goes on without it
            self.event(f"a side question had no answer: {type(exc).__name__}: {str(exc)[:120]}")
            return None

    def card(self) -> str:
        """The step stands in the first message already. Only what is new: side trips, what was learnt, a chat that gets full."""
        trips, learnt, item = self.trips(), [t["learnt"] for t in self.items if t["trip"] and t["learnt"]], self.items[0]
        if not (trips or learnt or self.clips):
            return ""
        lines = [f"{NOTE} What the user wants, and how it stands:", f"Your step: {cut(item['what'], 300)}"]
        if self.clips:
            lines.append("Old answers were put away because your chat was full. Read only what this step still needs.")
        if trips:
            lines.append("Side trip now: " + " > ".join(t["what"] for t in trips) + ". When it is mended, go back to your step.")
        if learnt:
            lines.append("Learnt here: " + " | ".join(learnt[-5:]))
        return "\n".join(lines)


# ---------- what was really seen ----------
def keys(text: str) -> set:
    return {w for w in re.findall(r"[\w.+#-]{3,}|\d+", str(text).lower()) if w not in STOP}


def numbers(text: str) -> list[str]:
    return [n.strip(".,") for n in re.findall(r"\d[\d.,]*", str(text))]


def own(trail) -> set:
    """What this worker wrote itself: read again it shows nothing about the world."""
    return {flat(r.get("arg", "")) for r in trail.rows if r.get("tool") in ("write_file", "edit_file") and not r["bad"]}


def usable(trail, kind: str) -> list[dict]:
    """The calls whose answers may show something."""
    mine = own(trail) if kind in ("research", "decide") else set()
    return [r for r in trail.rows if r.get("tool") and trail.kept.get(r["call"]) and not (r["tool"] == "read_file" and flat(r["arg"]) in mine)]


def record(trail, item, words: str, room: int = 36000) -> str:
    """What was done, one line each, and of the long answers the lines that have to do with the item and with the worker's words."""
    did = cut("\n".join(r["text"] for r in trail.rows), room // 3)
    want, sure, rows = keys(item["what"]) | keys(item.get("done_when", "")), keys(words), []
    for r in usable(trail, item.get("kind", "")):
        if r["bad"] and r["tool"] != "run_command":
            continue
        for n, piece in enumerate(re.split(r"\n+|(?<=[.!?])\s+", trail.kept[r["call"]])):
            piece = re.sub(r"^\s*\d+\|\s?", "", piece).strip()
            if len(flat(piece)) > 5:
                have = keys(piece[:400])
                rows.append((3 * len(have & sure) + len(have & want) + (r["tool"] == "run_command"), r["call"], n, piece[:400]))
    rows.sort(key=lambda x: (-x[0], x[1], x[2]))
    best, left, plain = [], room * 2 // 3, room // 5      # plain: lines without a common word, the first ones of the answers
    for x in rows:
        if left < len(x[3]) or x[0] < 1 and (plain := plain - len(x[3])) < 0:
            break
        best.append(x)
        left -= len(x[3]) + 1
    out, call = [], None
    for x in sorted(best, key=lambda x: (x[1], x[2])):
        if x[1] != call:
            call = x[1]
            out.append(f"--- answer of call {call}:")
        out.append(x[3])
    return f"What the worker did, oldest first:\n{did}" + ("\n\nFrom the answers it got (not all of their lines):\n" + "\n".join(out) if out else "")


def seen(trail, item, fact: str, line: str, call: int) -> int:
    """The number of the call whose answer really holds this line, 0 = none does. Numbers in the statement must stand in that answer too."""
    if len(flat(line)) < 4:
        return 0
    rows = usable(trail, item.get("kind", ""))
    for r in sorted(rows, key=lambda r: (r["call"] != call, -r["call"])):
        text = trail.kept[r["call"]]
        if flat(line) not in flat(text) or r["bad"] and r["tool"] != "run_command" or r["tool"] == "run_command" and flat(line) in flat(r["arg"]):
            continue                                  # what stands in the command itself is only what the worker typed
        known = {n for n in numbers(text) + numbers(item["what"])}
        if all(n in known or n in line for n in numbers(fact)):
            return r["call"]
    return 0


# ---------- the questions ----------
def put(ask, question: str, shape: dict) -> dict:
    for _ in range(2):
        try:
            got = ask(question, shape, SYSTEM)
            if isinstance(got, dict) and all(k in got for k in shape["required"]):
                return got
        except ValueError:
            pass
    return {}


def close_item(ask, trail, item, words: str, room: int = 36000) -> dict:
    """{state, result, facts: [{fact, line, call}] (call 0 = not shown), learnt, files, missing, shown}. trail: the inner one. words: the last thing the worker said."""
    kind = item.get("kind", "make")
    got = put(ask, f"The step:\n{item['what']}\nIt is done when: {item.get('done_when') or 'its result is there'}\n\n{record(trail, item, words, room)}\n\nThe last words of the worker:\n\"{cut(words, 6000)}\"\n\nWhat came out of this step?\n"
              "- facts: what later steps must know, most important first, at most 6, each a full short sentence with the exact names, versions, commands and numbers. Only what came out, not what was tried on the way.\n"
              "  line: ONE line, copied exactly from the answers above, that shows the fact. call: the number of that call. The worker's own words show nothing. Nothing above shows it: line \"\", call 0.\n"
              "- learnt: a trap or a trick that somebody must know who works on later steps, \"\" when there is none.\n- files: the files that were made or changed.\n"
              f"- missing: what is still missing, or why it can not be done, or the question for the user; \"\" when nothing.\n- state: \"{DONE}\" = what the step asks for is there; \"{PART}\"; \"{NO}\" = it was tried and there is a reason why it does not go this way; \"{HIS}\" = the worker stopped with a question that only the user can answer.", CLOSE)
    facts = []
    for f in got.get("facts") or []:
        text = " ".join(str(f.get("fact") or "").split())
        if len(flat(text)) > 3 and not any(flat(text) == flat(x["fact"]) for x in facts):
            line = str(f.get("line") or "").strip()
            n = f.get("call") if type(f.get("call")) is int else 0
            call = seen(trail, item, text, line, n)
            facts.append({"fact": text, "line": line if call else "", "call": call})
    if not facts and words.strip():
        facts = [{"fact": cut(" ".join(words.split()), 400), "line": "", "call": 0}]
    record_ = flat("\n".join(r["text"] for r in trail.rows) + "\n".join(trail.kept.values()))
    files = list(dict.fromkeys([m[1] for r in trail.rows if not r["bad"] for m in [re.match(r"call \d+: (?:changed|wrote) (.+?): ", r["text"])] if m] +
                               [str(f).strip() for f in got.get("files") or [] if len(flat(f)) > 3 and flat(f) in record_]))
    ran = {r["call"] for r in trail.rows if r["run"] and not r["bad"]}
    good = [f for f in facts if f["call"] and (kind not in ("install", "try out") or f["call"] in ran)]
    works = kind == "make" and trail.items[0]["state"] == "works"
    return {"state": got.get("state") or DONE, "facts": facts, "result": result(facts, files), "learnt": str(got.get("learnt") or "").strip(), "files": files[:10], "missing": str(got.get("missing") or "").strip(),
            "shown": works or bool(good) and 2 * len(good) >= len(facts)}


def result(facts: list[dict], files: list[str], most: int = RESULT) -> str:
    tail = f" Files: {', '.join(files[:5])}." if files else ""
    out, left = [], most - len(tail)
    for f in facts:
        text = f["fact"].rstrip(". ") + ("" if f["call"] else f" {UNSHOWN}") + "."
        if len(text) > left and out:
            break
        out.append(cut(text, max(80, left)))
        left -= len(out[-1]) + 1
    return (" ".join(out) + tail).strip()


def drift(ask, trail, item, his: str, words: str = "") -> dict:
    """Is it still about the step? {} = no answer, then it goes on."""
    did = "\n".join(cut(r["text"], 400) for r in trail.rows[-16:])
    return put(ask, f"The user's words:\n\"{cut(his, 2500)}\"\n\nThe step that is worked on:\n{item['what']}\nDone when: {item.get('done_when') or '-'}\n\nWhat the worker did last:\n{did}" +
               (f"\n\nIts answer now:\n\"{cut(words, 5000)}\"\n\nDoes this answer what the step asks?" if words else "\n\nIs the worker still on this step?") +
               " Mind what exactly is asked: this program, this computer, this version, and not another thing with a similar name.\n"
               f"- looks_at: what the worker looks into, in a few words.\n- is: \"{ON}\"; \"{DETOUR}\"; \"{OFF}\" = also when it is done well, it does not give what the step asks for.\n- why: a few words.", DRIFT)


# ---------- the whole result, for later workers ----------
def write_note(trail, item, got: dict, words: str, state: str = "") -> str:
    """The text of the notes file: everything that was found, with where it stands."""
    where = {r["call"]: f"{r['tool']} {cut(r['arg'], 200)}" for r in trail.rows if r.get("tool")}
    lines = [f"# {item['id']}. {item['short']}", "", item["what"], f"Done when: {item['done_when']}" if item.get("done_when") else "", f"State: {state or got['state']}" + (f" ({got['missing']})" if got["missing"] else ""), "", "## What came out"]
    for f in got["facts"]:
        lines.append(f"- {f['fact']}" + (f"\n  shown by {where.get(f['call'], f['call'])}: \"{f['line']}\"" if f["call"] else f" {UNSHOWN}"))
    if got["learnt"]:
        lines += ["", f"Learnt: {got['learnt']}"]
    if got["files"]:
        lines += ["", "Files: " + ", ".join(got["files"])]
    looked = [w for c, w in where.items() if w.startswith(("web_", "read_file", "run_command"))]
    return "\n".join(lines + ["", "## The worker's own words (not checked)", words.strip() or "(none)", "", "## What was looked at", *(f"- {x}" for x in dict.fromkeys(looked))]) + "\n"
