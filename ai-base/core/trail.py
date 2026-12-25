"""THE TRAIL (claude/DESIGN-TRAIL.md): the app keeps the plan of a job outside of every context, the worker only works.
An ITEM is anything to be done, items inside items; a side trip is an item with a cause. The worker is never asked where it is. The app writes down what it did,
puts short side questions to a model with an empty context, believes only what it finds in the record itself, clips the worker's chat by items and leads it back.
No tools, no screen in here: tasks/trail_try.py (later the chat) brings them."""
from __future__ import annotations

import json
import re

from . import trail_find

STATES = ("not started", "a part is missing", "changed", "works")
NOTE = "[app note, not from the user]"
END = "\n[end of the app note]"
CARD = re.compile(r"\n\n\[app note, not from the user\] What the user wants, and how it stands:.*?\n\[end of the app note\]", re.S)
SYSTEM = "You keep the record of a worker. You do not do the work and give no advice. You only read what was done and say how things stand. What you can not see, you do not claim. Answer in English."
KIND = {"type": "object", "required": ["kind"], "properties": {"kind": {"enum": ["new work", "a change to the work that is going on", "only a question or a remark"]}}}
WISHES = {"type": "object", "required": ["wishes"], "properties": {"wishes": {"type": "array", "maxItems": 20, "items": {
    "type": "object", "required": ["words", "short", "done_when"], "properties": {"words": {"type": "string"}, "short": {"type": "string", "maxLength": 80}, "done_when": {"type": "string", "maxLength": 160}}}}}}
TROUBLE = {"type": "object", "required": ["what", "is"], "properties": {"what": {"type": "string", "maxLength": 100}, "is": {"enum": ["a part of the step he is on, he is simply not finished", "a new problem in the project", "his own command, script or tool does not work"]}}}
OFF = {"type": "object", "required": ["off"], "properties": {"off": {"type": "array", "items": {"type": "integer"}}}}
LOOKS = re.compile(r"^\W*(?:ls|dir|cat|type|cd|pwd|echo|head|tail|find|findstr|grep|rg|where|which|tree|get-\w+|select-string|git (?:status|diff|log|show))\b", re.I)      # a command that only shows something mends nothing
CLOSED = {"type": "object", "required": ["cause", "mended_by", "learnt"], "properties": {"cause": {"type": "string", "maxLength": 200}, "mended_by": {"type": "string", "maxLength": 200}, "learnt": {"type": "string", "maxLength": 200}}}


def flat(text) -> str:
    return re.sub(r"[\s\"'`]+", "", str(text)).lower()


def cut(text, most: int) -> str:
    text = str(text).strip()
    return text if len(text) <= most else f"{text[:most * 2 // 3]} [...] {text[-most // 3:]}"


def size(messages: list) -> int:
    return len(json.dumps(messages, ensure_ascii=False)) // 3


def number(x) -> int:
    try:
        return int(x)
    except (TypeError, ValueError, OverflowError):
        return 0


def by_him(m: dict) -> bool:
    """Did the user write this message? The app speaks in his place too: [check], [app note."""
    return m.get("role") == "user" and bool(m.get("content")) and not str(m.get("content")).lstrip().startswith(("[app note", "[check]"))


def fault(text: str) -> str:
    """What a failure is called: its last telling line, without numbers and places, so the same one is known again."""
    lines = [x.strip() for x in str(text).split("\n") if re.search(r"error|exception|not recognized|no such|cannot|FAIL", x, re.I) and "exit code" not in x and not re.match(r"(?:error: )?\[\w+, call \d+: ", x)]
    return re.sub(r"\d+|0x\w+|[A-Za-z]:\\\S+", "", lines[-1])[:120].strip() if lines else ""


def outline(answer: str, most: int = 900) -> str:
    """What stays of a file that is put away: the names in it with their lines, so nobody has to read it again to know where something is."""
    found = [f"{m[1]} {m[2]}" for m in re.finditer(r"(?m)^\s*(\d+)\| ?((?:class|def|async def|function|const|let|export)\b[^:{=\n]{0,70}|[A-Z_]{3,}\s*=.{0,60}|#+ .{0,60})", answer)]
    if not found:
        found = [x.split("|", 1)[-1].strip() for x in answer.split("\n")[1:5]]
    text = "; ".join(x.strip() for x in found if x.strip())
    return text if len(text) <= most else text[:most] + " ..."


FOCUS = {"type": "object", "required": ["parts", "enough"], "properties": {"parts": {"type": "array", "maxItems": 8, "items": {"type": "object", "required": ["first", "last"], "properties": {"first": {"type": "integer"}, "last": {"type": "integer"}}}}, "enough": {"enum": ["yes", "it is not in this file"]}}}
WANT = {"type": "string", "description": "What you are looking for in it, in a few words. Then only those lines come, and a list of what else is in the file."}


class Trail:
    """ask(question, shape, system) -> dict. log(text). Everything it knows is in .items and .rows, so it can be saved and shown."""

    def __init__(self, ask, log=lambda text: None, window: int = 100000, start: float = 0.7, down: float = 0.4, trip_calls: int = 6, trip_part: float = 0.15) -> None:
        self.ask, self.log, self.window, self.start, self.down = ask, log, window, start, down
        self.items, self.rows, self.kept, self.said, self.events = [], [], {}, [], []
        self.calls = self.looked = self.changed_at = 0
        self.faults, self.good, self.pushed, self.asked_s = {}, set(), 0, 0.0
        self.fill, self.clips, self.news, self.maps, self.shown, self.wrote = 0.0, 0, False, {}, "", {}
        self.trip_calls, self.trip_part, self.next_clip = trip_calls, trip_part, 0.0

    # ---------- the plan ----------
    def add(self, what: str, parent=None, **more) -> dict:
        item = {"id": len(self.items) + 1, "parent": parent, "what": what, "short": what[:80], "done_when": "", "state": "not started", "result": "", "learnt": "", "proof": None, "trip": False, **more}
        self.items.append(item)
        return item

    def open(self) -> list[dict]:
        return [i for i in self.items if not i["trip"] and i["state"] not in ("works", "taken as done", "dropped")]

    def trips(self) -> list[dict]:
        return [i for i in self.items if i["trip"] and i["state"] == "open"]

    def doing(self, text: str) -> None:
        """What he sees while a side question runs (core/trail_chat.py shows it with a clock)."""

    def event(self, text: str) -> None:
        self.events.append({"after_call": self.calls, "what": text})
        self.log(f"\n>>> APP: {text}\n")

    def heard(self, text: str) -> dict:
        """He says something. New work and changes become items, his words are copied, never reworded."""
        self.doing("Sorting what you said into the plan")
        kind, plan, part = "new work", "\n".join(f"- {cut(i['short'], 80)}" for i in self.items if not i["trip"]), cut(text, int(self.window * 1.5))
        if text in self.said and self.open():         # the same message once more (a restart, "try again"): it stands in the plan already
            self.event("he said something: the same as before, 0 items")
            return {"kind": kind, "items": []}
        if len(text) < 250 and (plan or not re.search(r"[.!:\n]\s", text.strip())) and text.strip().endswith("?") and not re.search(r"\b(?:can|could|would|will) (?:you|we)\b|\bplease\b|\bkannst du\b|\bbitte\b|\b(?:forget|stop|drop|cancel|vergiss)\b", text, re.I):
            kind = "only a question or a remark"      # a short question that asks for nothing to be done (1 of 3 was taken for new work, 12-24)
        elif plan:                                    # two questions: asked in one, it took the old list for new wishes (12-24)
            got = self.safe(f"Work that is going on:\n{plan}\n\nNow the user says:\n\"{part}\"\n\nWhat is this message? new work = something else is to be made, changed, mended or found out. a change = he wants the work above done differently, or some of it not at all any more. only a question or a remark = he wants a short answer and nothing is to be made (\"is it so that ...?\", \"what does ... do?\", \"thanks\").", KIND)["kind"]
            kind = got if got in KIND["properties"]["kind"]["enum"] else kind
        self.said.append(text)
        new, off = [], []
        if kind != "only a question or a remark":
            off = self.taken_back(part)
            have = {flat(i["what"]) for i in self.open()}
            for w in self.wishes(part):
                words, short = str(w.get("words") or ""), str(w.get("short") or w.get("words") or "")[:80]
                if flat(words) in have or not flat(words):
                    continue
                have.add(flat(words))
                new.append(self.add(words if flat(words) in flat(text) else f"{short} ({words})", short=short, done_when=str(w.get("done_when") or "")))
            if not new and not off and not plan and self.none and len(text) < 200:
                kind = "only a question or a remark"  # "hello": else it is a step nobody can finish
            elif not new and not off:
                new.append(self.add(text, short=text[:80]))
            self.pushed = 0                           # the plan is another one: "finished" is asked anew
        self.event(f"he said something: {kind}, {len(new)} items" + (f"; no longer wanted: {', '.join(str(i['id']) for i in off)}" if off else ""))
        return {"kind": kind, "items": new}

    def taken_back(self, text: str) -> list[dict]:
        """"Forget the coupon", "stop that": what he does not want any more is not asked of the worker again."""
        todo = self.open()
        if not todo:
            return []
        got = self.safe("Work that is going on:\n" + "\n".join(f"{i['id']}: {cut(i['what'], 200)}" for i in todo) + f"\n\nNow the user says:\n\"{text}\"\n\noff: the numbers of those pieces of work that he takes back with this message, because he does not want them any more or wants something else in their place. "
                        "All of them when he wants everything stopped. When he only adds something, asks something or corrects a detail: an empty list.", OFF)["off"]
        if not re.search(r"\b(?:forget|stop|drop|cancel|never ?mind|leave (?:it|that|all)|vergiss|lass)\b", text, re.I):
            todo = [i for i in todo if len(i["what"]) < 300]      # a whole message of many wishes does not go because he corrects one of them (12-24: all 8 were dropped)
        off = [i for i in todo if isinstance(got, list) and i["id"] in [number(x) for x in got]]
        for i in off:
            i.update(state="dropped", result=f"he took it back: {cut(text, 120)}")
        return off

    def wishes(self, text: str) -> list[dict]:
        """An answer holds 20 at most, so a longer list is asked for in parts."""
        out: list = []
        for _ in range(5):
            got = self.safe(f"The user's message:\n\"{text}\"\n\nWhich things does he want done? One entry for each thing that can be done and checked by itself. What belongs together is ONE entry: a wrong thing and how it should be are one wish. What he only takes back (\"forget ...\", \"stop\") is no entry." + (" An empty list when he only greets, thanks or remarks something. " if len(text) < 200 else " ") +      # with this sentence a message of 8 wishes that began with "ah wait" gave none (12-24)
                            "words: copied exactly from his message. short: a few words. done_when: what one would see when it works."
                            + ("\n\nThese are written down already, give only those that come AFTER them:\n" + "\n".join(f"- {cut(w.get('words'), 100)}" for w in out) if out else ""), WISHES)["wishes"]
            self.none = got == [] and not out         # it really said: nothing is to be done (no answer at all is something else)
            got, known = [w for w in got if isinstance(w, dict)] if isinstance(got, list) else [], {flat(w.get("words")) for w in out}
            fresh = [w for w in got if flat(w.get("words")) not in known]
            out += fresh
            if len(got) < 20 or not fresh:
                break
        return out

    def safe(self, question: str, shape: dict) -> dict:
        """put(), but a wrong or missing answer never ends the work: what is missing is None. Only Stop goes through."""
        try:
            got = self.put(question, shape)
        except Exception as exc:
            if type(exc).__name__ == "Stopped":
                raise
            self.event(f"a side question got no answer ({type(exc).__name__}: {cut(exc, 120)}): the work goes on")
            got = None
        return {**dict.fromkeys(shape["required"]), **(got if isinstance(got, dict) else {}), "_bad": not isinstance(got, dict)}

    def put(self, question: str, shape: dict) -> dict:
        import time
        t0 = time.time()
        try:
            return self.ask(question, shape, SYSTEM)
        finally:
            self.asked_s += time.time() - t0

    # ---------- what the worker did ----------
    def note(self, call: dict, got: str, root: str = "") -> bool:
        """One call goes into the record. True = something failed that wants a look."""
        self.calls += 1
        try:
            a = json.loads(call["arguments"] or "{}")
        except (ValueError, TypeError):
            a = {}
        a, got = a if isinstance(a, dict) else {}, str(got)
        here = lambda t: re.sub(re.escape(root) + r"[\\/]?", "", str(t)) if root else str(t)
        name, bad = call["name"], got.startswith("error:")
        self.kept[self.calls] = got
        files = a.get("files") if name == "change_where" else None      # which ones it really changed: the app wrote that in
        if name in ("edit_file", "write_file") or files:
            self.wrote[self.calls] = str(a.get("content") or a.get("new_text") or a.get("new") or "")
        self.news = self.news or bool(files) or name in ("edit_file", "write_file", "delete", "run_command")
        if name == "edit_file":
            said = f"changed {here(a.get('path'))}: {cut(a.get('old_text', ''), 300)!r} -> {cut(a.get('new_text', ''), 700)!r}"
        elif files:
            said = f"changed {', '.join(files)}: {cut(a.get('old') or a.get('what', ''), 300)!r} -> {cut(a.get('new', ''), 700)!r}"
        elif name == "change_where":
            said = f"looked for {cut(a.get('what', ''), 200)!r}" + (", nothing was changed" if a.get("new") is not None else "")
        elif name == "write_file":
            said = f"wrote {here(a.get('path'))}: {cut(a.get('content', ''), 700)!r}"
        elif name == "run_command":
            said = f"ran: {cut(here(a.get('command')), 400)}\n    it said: {cut(here(re.sub(r'\[(?:Files in|You ran exactly).*', '', got, flags=re.S)), 700)}"
        else:
            said = f"{'deleted' if name == 'delete' else 'looked at'} {here(a.get('path') or a.get('query') or a.get('url') or a.get('text') or a.get('name') or a.get('call'))}"
            if name == "read_file" and not bad:
                self.maps.pop(here(a.get("path")), None)      # the newest stands last
                self.maps[here(a.get("path"))] = outline(got, 500)
        row = {"call": self.calls, "text": f"call {self.calls}: {said}{'  -> FAILED' if bad else ''}", "run": name == "run_command", "bad": bad}
        self.rows.append(row)
        if name in ("edit_file", "write_file", "delete") and not bad and not re.search(r"(?:^|[\\/])(?:tests?[\\/]|test_)", here(a.get("path"))):
            self.changed_at = self.calls
        if files and not all(re.search(r"(?:^|[\\/])(?:tests?[\\/]|test_)", f) for f in files):
            self.changed_at = self.calls
        if name != "run_command":
            return False
        key = flat(here(a.get("command")))[-160:]
        row.update(key=key, only_looks=bool(LOOKS.match(str(a.get("command") or ""))))
        if bad and "NOT RUN" in got[:200].split("\n")[0]:
            return False                              # held back by the user: says nothing about the program
        self.proofs(key, bad)
        if not bad:
            self.good.add(key)
            self.faults_over(key)
            return False
        f = self.faults.setdefault(fault(got) or f"(says nothing) {key}", {"times": 0, "first": self.calls, "keys": set()})
        if not f["times"]:                            # new, or it was mended and is back: it begins here
            f.update(first=self.calls, asked=0, over=False)
        f["times"] += 1
        f["last"] = self.calls
        f["keys"].add(key)
        return True

    def proofs(self, key: str, bad: bool) -> None:
        """The command that once showed an item working runs again: after a change it fails = the item is open again, it runs well = it is done again. Nobody is asked for a new proof."""
        for i in self.items:
            if bad and i["state"] == "works" and (i.get("proof") or {}).get("key") == key and self.changed_at > i["proof"]["call"]:
                i.update(was={"proof": i["proof"], "result": i["result"]}, state="a part is missing", proof=None, result=f"worked at call {i['proof']['call']}, broken since call {self.calls}")
                self.event(f"item {i['id']} worked before and is broken again: {i['short']}")
            elif not bad and i.get("was") and i["was"]["proof"]["key"] == key:
                was = i.pop("was")
                if i["state"] in ("a part is missing", "changed", "not started"):
                    i.update(state="works", **was)
                    self.event(f"item {i['id']} works again: {i['short']}")

    def faults_over(self, key: str) -> None:
        for f in self.faults.values():
            if key in f["keys"]:
                f["times"], f["over"] = 0, True

    def mended(self, f: dict, own: bool = False) -> bool:
        """Its command ran well. Or it was mended in another way: something was changed after the last failure and what ran then went well (own = it was only his command: another one that works is enough)."""
        if f.get("over"):
            return True
        since = f.get("last", 0)
        ran = [r for r in self.rows if r["run"] and r["call"] > since and not r.get("only_looks")]
        if not ran or ran[-1]["bad"]:
            return False
        changed = any(since < r["call"] < ran[-1]["call"] and not r["bad"] and re.match(r"call \d+: (?:changed|wrote|deleted)", r["text"]) for r in self.rows)
        return own or changed or self.calls - since >= 15

    def words(self, text: str) -> None:
        if text.strip():
            self.rows.append({"call": self.calls, "text": f"the worker said: {cut(text, 400)}", "run": False, "bad": False})

    def focus(self, answer: str, want: str, path: str = "") -> str:
        """His idea (12-24 14:43): the worker says what it looks for, and only that comes back. Another context reads the file; the app copies the very lines, nobody retells them."""
        lines = {int(m[1]): m[0] for m in re.finditer(r"(?m)^[ \t]*(\d+)\|.*$", answer)}
        if not want.strip() or len(lines) < 60 or len(answer) > min(90000, self.window * 2):
            return answer
        stem = re.split(r"[\\/]", path)[-1].lower()
        if trail_find.ALL.match(want) or want.strip().lower() in (stem, stem.rsplit(".", 1)[0]):
            return answer                             # "all", or only the name of the file
        rows = [x.partition("|")[2][1:] for x in lines.values()]
        found = trail_find.in_file(rows, want)        # plain code first (his word, 12-24 16:18), a model only when the words do not stand there
        try:
            if found is not None:
                got = {"parts": [{"first": min(lines) + n, "last": min(lines) + n} for n in found]}
            else:
                self.doing(f"Looking for \"{cut(want, 60)}\" in {stem}")
                got = self.put(f"A file, with line numbers:\n{answer}\n\nSomebody who will change the program looks for: {want}\n\nparts: the lines he needs for that (first and last line of each part; whole functions, with what stands above them that they use, such as imports and constants). As few as possible, but nothing that he needs may be missing.", FOCUS)
            keep = sorted({n for p in got["parts"] for n in range(max(1, p["first"]), min(max(lines), p["last"]) + 1) if n in lines})
        except Exception as exc:
            if type(exc).__name__ == "Stopped":
                raise
            return answer
        if len(keep) > len(lines) * 0.7:
            return answer
        if not keep:
            return answer if got.get("enough") != "it is not in this file" else f"[{path}: \"{want}\" was not found in this file. In it: {outline(answer)}]"
        out, before = [], None
        for n in keep:
            if before is not None and n != before + 1:
                out.append("   ...")
            out.append(lines[n])
            before = n
        return f"[{path}: {len(keep)} of {len(lines)} lines, those for \"{want}\"]\n" + "\n".join(out) + f"\n[what else is in the file (line, name): {outline(answer)}]"

    # ---------- the looks ----------
    def there(self, line: str, call: int, after: int) -> bool:
        """Does this line really stand in what that command said, and did it run after the last change of the program?"""
        text = next((r for r in self.rows if r["call"] == call and not r["bad"] and re.match(r"call \d+: (?:changed|wrote) [^:\n]+\.(?:md|txt|csv|rst|html?)\b", r["text"])), None)
        if text:                                      # a text is not run: what was written into it is the proof (12-24: a README was sent back twice)
            return len(flat(line)) >= 3 and flat(line).replace("\\n", "") in flat(self.wrote.get(call) or text["text"]).replace("\\n", "")
        row = next((r for r in self.rows if r["call"] == call and r["run"]), None)
        if row and any(r.get("key") == row.get("key") and r["bad"] for r in self.rows if r["run"] and r["call"] > call):
            return False                              # the same command has failed since then
        return bool(row) and not (row["bad"] and "traceback" in row["text"].lower()) and call > after and len(flat(line)) >= 3 and flat(line) in flat(self.kept.get(call) or row["text"].split("it said:", 1)[-1])

    def change(self, call: int) -> int:
        """The call that is said to have changed a file: only if it did, else the last one that did."""
        row = next((r for r in self.rows if r["call"] == call), None)
        return call if row and not row["bad"] and re.match(r"call \d+: (?:changed|wrote|deleted)", row["text"]) else self.changed_at

    def record(self, most: int) -> str:
        """The rows, oldest first, in so many characters. The newest stay whole; of the older ones one short line, then nothing: what they changed is known from earlier looks."""
        out, used = [], 0
        for r in reversed(self.rows):
            text = r["text"] if used + len(r["text"]) < most * 0.7 else cut(re.sub(r"\s+", " ", r["text"]), 150)
            if used + len(text) > most:
                out.append("[...]")
                break
            out.append(text)
            used += len(text) + 1
        return "\n".join(reversed(out))

    def look(self, why: str) -> bool:
        """How do the open items stand? Worked out anew from the record each time. False = nobody could say."""
        todo, before, self.looked = self.open(), self.looked, self.calls
        if not todo or not self.news and before:
            return True                               # only looked at files since then: nothing can stand differently
        self.doing(f"The checker looks how the plan stands ({len(todo)} open)")
        self.news, lines, rows = False, [], self.record(min(60000, int(self.window * 1.5)))
        for n in range(0, len(todo), 15):             # an answer has room for so many
            part = todo[n:n + 15]
            got = self.ask_items(part, rows)
            if got["_bad"]:
                self.news = True                      # the next look asks again
                break
            lines += [self.stands(i, got.get(f"item_{i['id']}")) for i in part]
        if lines:
            self.event(f"look ({why}): " + "; ".join(lines))
        return not self.news

    def ask_items(self, todo: list, rows: str) -> dict:
        one = {"type": "object", "required": ["changed_by", "line", "call", "state"], "properties": {"changed_by": {"type": "integer"}, "line": {"type": "string", "maxLength": 160}, "call": {"type": "integer"}, "state": {"enum": list(STATES)}}}
        shape = {"type": "object", "required": [f"item_{i['id']}" for i in todo], "properties": {f"item_{i['id']}": one for i in todo}}
        room = max(120, int(self.window * 0.6) // len(todo))
        listed = "\n".join(f"item {i['id']}: {cut(i['what'], room)}\n    done when: {cut(i['done_when'], 200)}" for i in todo)
        question = (f"To be done:\n{listed}\n\nWhat the worker did, oldest first:\n{rows}\n\nHow does each item stand after the last line?\n"
                    "- changed_by: the number of the last call that changed a file for this item, 0 when none did.\n- line: ONE line copied exactly from what a command said (behind \"it said:\") that shows this item working, call: the number of that command, which must have run after that change. None: line \"\", call 0. An empty answer shows nothing. For a text (README, notes) no command is needed: line = one line of what was written into it, call = the call that wrote it.\n"
                    "- state: \"not started\" = no file was changed for it; \"a part is missing\" = only some of its change is made; \"changed\" = the change is complete, or it needs no change (the worker found that it is so already, or answered what was asked); \"works\" = complete and the line shows it.")
        got = self.safe(question, shape)
        states = [a.get("state") for a in got.values() if isinstance(a, dict)]
        if not got["_bad"] and self.changed_at and all(x == "not started" for x in states) and all(i["state"] == "not started" for i in self.items if not i["trip"]):
            again = self.safe(question + f"\nMind: files WERE changed (last at call {self.changed_at}). Read these lines again: for which item was that?", shape)
            got = got if again["_bad"] else again
        return got

    def stands(self, i: dict, a) -> str:
        """One answer about one item, believed only as far as the record shows it. A missing or wrong answer changes nothing."""
        if not isinstance(a, dict) or a.get("state") not in STATES:
            return f"{i['id']} {i['short']}: {i['state']} (no answer)"
        state, line, call = a["state"], str(a.get("line") or ""), number(a.get("call"))
        if state == "works" and not self.there(line, call, self.change(number(a.get("changed_by")))):
            state = "changed"                         # said, not shown
        if state == "not started" and i["state"] in ("a part is missing", "changed"):
            state = i["state"]                        # what was changed does not become untouched again (12-24)
        if i.get("was") and state == "changed":
            state = i["state"]                        # its own command fails right now: a word does not mend it
        if state == "works":
            i.pop("was", None)
            i["proof"], i["result"] = {"call": call, "line": line, "key": next((r.get("key") for r in self.rows if r["call"] == call and r["run"]), None)}, f"works, shown by call {call}: {cut(line, 100)}"
        i["state"] = state
        return f"{i['id']} {i['short']}: {state}{' (claimed: works)' if state != a['state'] else ''}"

    # ---------- side trips ----------
    def mark(self, messages: list, first: int) -> int:
        """The bookmark: where the turn with this call stands in the chat now. Looked up each time, a clip moves it."""
        return next((n for n, m in enumerate(messages) if m.get("role") == "assistant" and any(c >= first for c in m.get("_calls") or ())), len(messages))

    def due(self, messages: list):
        """A failure that is still not mended after some calls, or that has filled a part of the chat (his word, 12-24 15:10: what is mended quickly needs no side trip)."""
        trips = self.trips()
        for name, f in sorted(self.faults.items(), key=lambda x: x[1]["first"]):
            if not f["times"] or "last" not in f or any(t.get("fault") == name or f["keys"] <= set(t.get("keys") or ()) for t in trips) or trips and f["first"] < trips[-1].get("first", 0):
                continue                              # mended; or it belongs to the trip that is open (the same command); or it is older than that trip
            if self.mended(f):
                continue
            late = self.calls - (f.get("asked") or f["first"]) >= self.trip_calls
            if not late and not f.get("asked"):
                span = messages[self.mark(messages, f["first"]) + 1:]
                while span and span[0].get("role") == "tool":
                    span = span[1:]                   # what came after the turn in which it failed
                late = size(span) > self.window * self.trip_part
            if late:
                return name
        return None

    def trouble(self, messages: list, turn_start: int) -> None:
        """Something failed and was not mended soon: is that a side trip?"""
        name = self.due(messages)
        if name is None:
            return
        self.doing("Something keeps failing: is it a side trip?")
        f = self.faults[name]
        now = "; ".join(i["short"] for i in self.open()[:12])
        rows = [r["text"] for r in self.rows if r["call"] >= f["first"]]
        failed = next((r["text"] for r in reversed(self.rows) if r["call"] == f["last"] and r["run"]), "")
        for other in self.faults.values():            # other words of the same command are not asked about again at once
            if other["keys"] & f["keys"]:
                other["asked"] = self.calls
        got = self.safe(f"The work: {cut(now, 1500)}\n\nWhat was done since something failed:\n" + cut("\n".join(rows[-14:]), int(self.window * 1.2)) + f"\n\nThis failed and is still not mended:\n{failed}\n\nwhat: name the problem in a few words. is: what kind of failure is it?", TROUBLE)
        what, kind = str(got["what"] or name)[:100], str(got["is"] or "")
        if not kind or kind.startswith("a part"):
            self.event(f"still failing, but no side trip{': a part of the step: ' + what if kind else ''}")
            return
        own = kind.startswith("his own")
        if self.mended(f, own):
            f["times"] = 0
            return
        above = self.trips()
        trip = self.add(what, parent=above[-1]["id"] if above else None, trip=True, state="open", fault=name, kind="his own command" if own else "problem", mark=self.mark(messages, f["first"]), first=f["first"], keys=sorted(f["keys"]))
        self.event(f"SIDE TRIP opened: {trip['what']} ({trip['kind']}, since call {f['first']})")

    def fault_of(self, t: dict) -> dict:
        """What is known of the failure behind a trip; begun anew when nothing is (he opened an old trip again)."""
        f = self.faults.setdefault(t.get("fault") or t["what"], {"times": 1, "first": t.get("first", 0), "keys": set(t.get("keys") or ())})
        f.setdefault("last", max(t.get("first") or 0, t.get("closed_at") or 0))
        return f

    def home(self, messages: list) -> list:
        """Closes what is mended; what the trip put into the chat goes, one note comes in its place."""
        while True:
            trips = self.trips()                      # from the outside in. The outer command runs well: what is inside of it is over too
            n = next((n for n, t in enumerate(trips) if self.fault_of(t).get("over") or n == len(trips) - 1 and self.mended(self.fault_of(t), t.get("kind") == "his own command")), None)
            if n is None:
                return messages
            for inner in trips[n + 1:]:
                self.shut(inner, f"over together with: {trips[n]['what']}")
            messages = self.leave(messages, trips[n], trips[:n])

    def shut(self, t: dict, how: str, state: str = "closed", **more) -> None:
        self.fault_of(t).update(times=0, over=False, last=self.calls)
        t.update(state=state, result=how, closed_at=self.calls, **more)

    def leave(self, messages: list, t: dict, outer: list) -> list:
        first = t.get("first") or self.calls + 1
        mine = [r for r in self.rows if r["call"] >= first]
        self.doing("Writing down what the side trip brought")
        got = self.safe("A side trip of the worker is over. What it did:\n" + cut("\n".join(r["text"] for r in mine), min(30000, int(self.window * 1.5))) + f"\n\nThe problem was: {t['what']}\ncause: why it happened. mended_by: what mended it, with file names. learnt: what somebody must know who does the same tomorrow (the command that works, a trap), \"\" when nothing.", CLOSED)
        cause, by, learnt = (cut(got[k] or "", 300) for k in ("cause", "mended_by", "learnt"))
        files = list(dict.fromkeys(m[1] for r in mine if not r["bad"] for m in [re.match(r"call \d+: (?:changed|wrote|deleted) ([^:\n]+)", r["text"])] if m))
        by = by or (f"changes in {', '.join(files[-5:])}" if files else "another command")
        self.shut(t, by, learnt=learnt, why=cause)
        for o in outer:                               # what showed that this one is over says nothing yet about the one around it
            if not self.fault_of(o).get("over"):
                self.fault_of(o)["last"] = self.calls
        before, at = size(messages), self.mark(messages, first)
        span = messages[at:]
        if size(span) > min(1500, self.window * 0.05) and at > 0 and not any(self.mark(messages, o.get("first") or 0) >= at for o in outer):
            last = next((r for r in reversed(self.rows) if r["run"]), {"text": "none"})
            stay = [m for k, m in enumerate(span) if by_him(m) or k and by_him(span[k - 1]) and m.get("role") == "assistant" and not m.get("tool_calls")]      # what HE said meanwhile, and its answer
            note = (f"{NOTE} A side trip is over and was put away. Problem: {t['what']}." + (f" Cause: {cause}" if cause else "") + f" Mended by: {by}" + (f" Remember: {learnt}" if learnt else "") +
                    (f"\nFiles changed meanwhile (what you read of them before is old): {cut(', '.join(files), 600)}." if files else "") + f"\nThe last command: {cut(last['text'], 900)}\nGo on with the work.")
            messages, self.shown = [*messages[:at], *stay, {"role": "user", "content": note}], ""
        self.event(f"SIDE TRIP closed: {t['what']} -> {by}; chat {before} -> {size(messages)} tokens")
        return messages

    # ---------- the worker's chat ----------
    def card(self) -> str:
        """The plan as the worker sees it, at the end of its chat, never stored in it."""
        top = [i for i in self.items if not i["trip"]]
        if not top:
            return ""
        sign = {"works": "[done]", "taken as done": "[done]", "changed": "[done]", "a part is missing": "[a part is missing]", "not started": "[open]", "dropped": "[dropped]"}
        most = max(600, int(self.window * 0.36))      # an eighth of the chat at most: a long message of his would come again and again with every card
        for width in (600, 250, 100, 60):
            rows = [f"{i['id']}. {sign.get(i['state'], '[open]')} {cut(i['what'], width)}" for i in top]
            if sum(map(len, rows)) <= most:
                break
        else:
            todo = [r for i, r in zip(top, rows) if i in self.open() and i["state"] != "changed"]
            rows = [f"{len(top) - len(todo)} of {len(top)} are done or dropped. Open:", *todo[:most // 70], *([f"... and {len(todo) - most // 70} more"] if len(todo) > most // 70 else [])]
        lines = [f"{NOTE} What the user wants, and how it stands:", *rows]
        trips, next_ = self.trips(), next((i for i in top if i["state"] in ("a part is missing", "not started")), None)
        if self.clips or self.fill > 0.45:
            lines.append(f"Your chat holds about {self.window // 1000},000 tokens and is {self.fill:.0%} full. What you read is put away when it is full, a list of what is in it stays. So do NOT read everything first: take ONE item, read only what it needs (read_file with start_line and end_line), change it, run it, then the next one."
                         + (f" Next: item {next_['id']}." if next_ and not trips else ""))
        if trips:
            lines.append("Side trip now: " + " > ".join(cut(t["what"], 100) for t in trips) + ". When it is mended, go back to the list.")
        learnt = [t["learnt"] for t in self.items if t["trip"] and t["learnt"]]
        if learnt:
            lines.append("Learnt here: " + " | ".join(learnt[-5:]))
        return "\n".join(lines)

    @staticmethod
    def steady(card: str) -> str:
        """The card without the line that is another one at every turn."""
        return re.sub(r"Your chat holds.*", "", card)

    def full(self, messages: list, more: int = 0) -> bool:
        """So full that nothing more should be read in this turn."""
        return size(messages) + more > self.window * 0.8

    def sent(self, messages: list) -> list:
        """What goes to the model: the chat. The card is written behind its last message only when something stands differently, and then it STAYS there: whatever changes in the
        text already sent makes the server read everything again from the start (12-24: 16 s a turn at 9,000 tokens; at 80,000 it would be minutes)."""
        card = self.card()
        if card and messages and self.steady(card) != self.shown:
            self.shown = self.steady(card)
            if messages[-1].get("_sent") or messages[-1]["role"] == "assistant" or not isinstance(messages[-1].get("content") or "", str):
                messages.append({"role": "user", "content": ""})      # that one was sent already, it must not change any more
            messages[-1]["content"] = f"{messages[-1].get('content') or ''}\n\n{card}{END}"
        if messages:
            messages[-1]["_sent"] = True
        return [{k: v for k, v in m.items() if not k.startswith("_")} for m in messages]

    def limit(self) -> float:
        """How full the chat must be before it is clipped. When a clip could not bring it down far enough, the next one waits until more has come in: else it would clip at every turn."""
        return max(self.start, self.next_clip)

    def fits(self, messages: list, more: int = 0) -> list:
        """Too full: old answers of tools go first (kept, look_again shows them), then whole old turns, which stay as lines of the record."""
        card = self.card()
        self.fill = (size(messages) + more + (len(card) // 3 if self.steady(card) != self.shown else 0)) / self.window      # the card comes on top (sent)
        if self.fill < self.start:
            self.next_clip = 0.0
        if self.fill < self.limit():
            return messages
        before, out = size(messages), [dict(m) for m in messages]
        if self.looked < self.calls:
            self.look("before clipping")
        for m in out:                                 # old cards go, the newest is written anew
            if isinstance(m.get("content"), str) and END in m["content"]:
                m["content"] = CARD.sub("", m["content"])
        out = [m for m in out if m.get("role") != "user" or m.get("content")]
        self.shown, more = "", more + len(self.card()) // 3
        fixed = size([m for m in out if m["role"] == "system" or by_him(m)]) + more      # this can not go
        goal = min(max(self.window * self.down, fixed + self.window * 0.15), self.window * self.start * 0.9)
        over = lambda room: size(out) + more > room
        for m in out[:-6]:
            m.pop("reasoning_content", None)
        if over(goal):
            self.put_away(out[:-6], out, goal - more)
        if over(goal):                                # whole turns: a call and its answers go together; what HE said always stays
            out = self.drop(out, goal - more, 6)
        last = max((n for n, m in enumerate(out) if m.get("tool_calls")), default=len(out))
        if over(self.window * (self.start - 0.15)):   # too little came free, it would be full again after one more answer: the newer answers go too, but for the last turn
            self.put_away(out[:last], out, goal - more)
        hard = self.window * self.start * 0.95
        if over(hard):                                # the newest things alone are too much: only the last turn stays, and of long answers in it a part
            out = self.drop(out, hard - more, len(out) - last)
            self.shorten(out, hard - more)
        if over(self.window * 0.95):                  # a call that is itself longer than the chat (a whole file written): it stays as a line of the record
            out = self.drop(out, self.window * 0.9 - more, 0)
        for t in self.trips():
            t["mark"] = self.mark(out, t.get("first") or 0)
        self.clips, self.fill = self.clips + 1, (size(out) + more) / self.window
        self.next_clip = min(self.fill + 0.1, 0.92)
        self.event(f"CLIPPED the worker's chat: {before} -> {size(out)} tokens")
        return out

    def put_away(self, some: list, out: list, room: float) -> None:
        total = size(out)
        for m in some:
            if total <= room:
                return
            text = str(m.get("content") or "")
            if m["role"] == "tool" and len(text) > 1200:
                m["content"] = f"[put away: the answer of call {m.get('_call')}. In it: {outline(text)}. look_again with call {m.get('_call')} shows it whole]"
                total -= size([text]) - size([m["content"]])

    def shorten(self, out: list, room: float) -> None:
        """The longest answers lose their middle until it fits."""
        for _ in range(12):
            too_much = size(out) - int(room)
            long = max((m for m in out if m["role"] == "tool"), key=lambda m: len(str(m.get("content") or "")), default=None)
            text = str((long or {}).get("content") or "")
            if too_much <= 0 or len(text) <= 1500:
                return
            most = max(1200, int(len(text) * (1 - (too_much + 100) / max(size([text]), 1))))
            long["content"] = f"[only the beginning and the end of the answer of call {long.get('_call')}: it is too long for your chat. Ask for a smaller part of it.]\n{cut(text, most)}"

    def drop(self, out: list, room: float, stay: int) -> list:
        """Old turns go, the last *stay* messages are left alone. A list of what was done comes in their place."""
        out = [m for m in out if not str(m.get("content")).startswith(f"{NOTE} Earlier work")]
        sizes = [size([m]) for m in out]
        total, old_end, gone, n = sum(sizes), len(out) - stay, set(), 0
        while n < old_end and total > room:
            if out[n]["role"] == "system" or by_him(out[n]):
                n += 1
                continue
            end = n + 1
            while end < len(out) and out[end]["role"] == "tool":
                end += 1
            if end > old_end:
                break
            gone.update(range(n, end))
            total -= sum(sizes[n:end])
            n = end
        out = [m for n, m in enumerate(out) if n not in gone]
        first = min((c for m in out for c in m.get("_calls") or ()), default=self.calls + 1)
        old = [cut(re.sub(r"\s+", " ", x["text"]), 170) for x in self.rows if x["call"] < first and not x["text"].startswith("the worker said")]
        if old:
            most, lines, files = max(600, int(self.window * 0.15)), [], []
            for x in reversed(old[-40:]):
                if sum(map(len, lines)) + len(x) > most:
                    break
                lines.insert(0, x)
            for k, v in reversed(self.maps.items()):
                if sum(map(len, files)) + len(v) > most:
                    break
                files.append(f"- {k}: {v}")
            at = next((k for k, m in enumerate(out) if m["role"] == "assistant" and m.get("_calls")), len(out))
            out.insert(at, {"role": "user", "content": f"{NOTE} Earlier work, put away, one line each:\n" + "\n".join(lines) + ("\nFiles you have read, and what is in them (line, name):\n" + "\n".join(files) if files else "")})
        return out

    def after(self, messages: list, wants: bool, start: int) -> list:
        """After a turn with calls: is there trouble, is a side trip over, is it time to look?"""
        self.trouble(messages, start)
        messages = self.home(messages)
        if self.calls - self.looked >= 15:
            self.look("15 calls without a look")
        return messages

    def state(self) -> dict:
        """All of it, to be kept in a file."""
        return {"items": self.items, "rows": self.rows[-400:], "said": self.said, "events": self.events[-200:], "calls": self.calls, "changed_at": self.changed_at, "maps": self.maps, "clips": self.clips,
                "looked": self.looked, "news": self.news, "good": sorted(self.good)[-300:], "faults": {k: {**f, "keys": sorted(f["keys"])} for k, f in self.faults.items()}}

    def back(self, d: dict) -> None:
        """Takes up what was kept. The chat is a new one: what a side trip had put into the old one is not in it."""
        if not isinstance(d, dict):
            return
        for k in ("items", "rows", "said", "events", "maps"):
            setattr(self, k, d.get(k) or getattr(self, k))
        self.calls, self.changed_at, self.clips = d.get("calls", 0), d.get("changed_at", 0), d.get("clips", 0)
        self.looked, self.news, self.good = d.get("looked", self.calls), d.get("news", False), set(d.get("good") or ())
        self.faults = {k: {**f, "keys": set(f["keys"])} for k, f in (d.get("faults") or {}).items()}

    def renumber(self, calls: int) -> None:
        """The new chat holds fewer calls than were counted (its history was cut or changed): the old numbers would mean two calls each. The old rows stay as text, nothing can point at them."""
        if calls >= self.calls:
            self.calls = calls
            return
        for r in self.rows:
            r.update(call=min(0, r["call"] - self.calls), run=False, text=re.sub(r"^call \d+", "earlier", r["text"]))
        for i in self.items:
            if i.get("proof"):
                i["proof"]["key"] = None
            i.pop("was", None)
            if i["trip"] and i["state"] == "open":
                i.update(state="dropped", result="the chat was begun anew")
        self.faults, self.kept, self.wrote, self.calls, self.changed_at, self.looked = {}, {}, {}, calls, 0, 0

    def finished(self) -> str:
        """The worker says it is ready. "" = it is; else what to tell it."""
        self.news = self.news or bool(self.rows) and self.rows[-1]["text"].startswith("the worker said")      # it may have answered or explained something
        sure = self.look("the worker says it is finished")
        for i in self.open():                         # done but nothing showed it: taken as done, he is told. It is NOT sent back to prove it (his word, 12-24 15:06)
            if i["state"] == "changed":
                i.update(state="taken as done", result="changed, nothing showed that it works")
        for i in self.open():                         # "a part is missing" is a guess of the checker: he is told, the worker is not sent back (12-24 16:40: it was right, and brooded over it for 55,000 characters)
            if i["state"] == "a part is missing" and not i.get("was"):
                i.update(state="taken as done", result="changed; the checker thought that a part is missing")
        todo = self.open()
        now = (len(todo), self.changed_at, self.calls)
        if not todo or self.pushed >= 4 or self.pushed and (now == getattr(self, "last_push", None) or not sure):
            for t in self.trips():                    # the work is over, so is every side trip
                self.shut(t, "the work was finished without it", "dropped")
            return ""
        self.pushed, self.last_push = self.pushed + 1, now
        text = f"{NOTE} The work is not finished.\nStill open:\n" + "\n".join(f"- {cut(i['what'], 400 if len(todo) < 10 else 120)}{' (a part is missing)' if i['state'] == 'a part is missing' else ''}{' (' + i['result'] + ')' if i.get('was') else ''}" for i in todo[:30]) + (f"\n- and {len(todo) - 30} more" if len(todo) > 30 else "")
        self.event(f"said finished, but {len(todo)} open: sent back")
        return text + "\nGo on. If one of these can not or should not be done, say why."
