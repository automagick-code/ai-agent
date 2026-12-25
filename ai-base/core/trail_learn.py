"""LESSONS: what a side trip taught is there the next time. The first memory failed because the model had to decide what to save, when, and when to look; here the app does that.
But nothing is kept behind the user's back (his word, 12-24): what the app finds is a PROPOSAL (state "asked") until he says keep, change or drop. Proposals never interrupt: they are shown together when the job ends.
Until then one is used only inside the job it came from. What he dropped is not proposed again.
A lesson he kept is a row of the memory that exists already (agent_memory: memories, so the Memory page shows, changes and drops it); what the app knows about it lies beside it in the same memory.db:
trail_lessons (cause, proof, trust), trail_shown (which line went into which chat). Finished jobs are cards of core/workplan/results.py (Tools page, Results).
Nothing in here may stop the work: a broken store only means that nothing is remembered."""
from __future__ import annotations

import datetime
import functools
import re
import time
from pathlib import Path

from agent_memory import db, memory

from . import alike, memo, projects, trail as trails
from .trail_about import about, against, base_name, commands, files_in, followed, kin, tokens, worth
from .workplan import results

MOST, LONG, WORN, QUIET = 5, 300, 2, 60          # lines at once, characters of a lesson, failures until it is not shown any more, seconds of silence after a broken store
HEAD = "Known from earlier work in this project (kept by the app; what you see now counts more):"
SYSTEM = "You sort what a worker wrote down. You see only one note and judge only that."
ASK = {"type": "object", "required": ["needed"], "properties": {"needed": {"enum": ["yes", "no", "only in this file"]}}}
QUESTION = """A worker had a problem in a project, mended it, and wrote down:
"{text}"
The problem was: {what}
Why it happened: {why}

Would somebody who works on something ELSE in this project tomorrow need this?
yes = it is about how things are here (how something is started, what a file or a tool expects) and will be so again tomorrow.
no = it was one slip or one bug that is mended now, everybody knows it anyway, or it is only good advice.
only in this file = it helps only somebody who works on {file}."""
DEAD = re.compile(r"not recognized|no such file|cannot find|can't open file|ModuleNotFoundError|No module named|ImportError|command not found|unrecognized arguments|usage:|PermissionError|access is denied|Ran 0 tests|NO TESTS RAN|UnicodeDecodeError|UnicodeEncodeError", re.I)
NO_PROGRAM = re.compile(r"not recognized|command not found", re.I)
PAST = re.compile(r"\b(?:yesterday|last (?:time|job|week|night|session)|earlier|the other day|what (?:did|have) (?:we|you|i)\b|where (?:were|did) we|left off|remember when|days? ago|(?:did|made|built|changed) (?:before|already))\b", re.I)
_DULL = {"error", "exception", "file", "line", "the", "not", "found", "cannot", "can", "for", "with", "and", "module", "named", "most", "recent", "call", "last", "exit", "code", "such", "directory"}
_COLUMNS = ("memory_id INTEGER UNIQUE", "project_id INTEGER", "everywhere INTEGER DEFAULT 0", "text TEXT", "what TEXT", "why TEXT", "mended TEXT", "place TEXT DEFAULT ''", "proof TEXT", "fault TEXT", "chat TEXT", "state TEXT DEFAULT 'asked'",
            "over INTEGER DEFAULT 0", "good INTEGER DEFAULT 0", "bad INTEGER DEFAULT 0", "seen INTEGER DEFAULT 1", "first TEXT")


def fault_words(text) -> set[str]:
    return {w for w in re.findall(r"[a-z_][a-z0-9_]{2,}", str(text).lower()) if w not in _DULL}


def one_line(text, most: int = 300) -> str:
    return trails.cut(" ".join(str(text or "").split()), most)


def note(lines: list[str]) -> str:
    return f"\n\n{trails.NOTE} {HEAD}\n" + "\n".join(lines) + trails.END if lines else ""


def bare(text: str) -> str:
    """An answer without what was put behind it: the record of the trail must not take the words of a lesson for what a command said."""
    return str(text).split(f"\n\n{trails.NOTE} {HEAD}")[0]


def _safe(empty):
    """A broken store never stops the work: nothing comes back, and it is left alone for a while."""
    def wrap(f):
        @functools.wraps(f)
        def run(self, *args, **more):
            nothing = empty() if callable(empty) else empty
            if time.monotonic() < self.quiet:
                return nothing
            try:
                return f(self, *args, **more)
            except Exception as exc:                  # noqa: BLE001 - see above
                self.quiet = time.monotonic() + QUIET
                self.say(f"(lessons: {type(exc).__name__}: {str(exc)[:160]})")
                return nothing
        return run
    return wrap


class Lessons:
    """One for a chat. ask(question, shape, system) -> dict as in core/trail.py, only for doubtful lessons and only when a job ends. log(text): one line for everything that is proposed or not."""

    def __init__(self, base, chat: str = "", ask=None, log=lambda text: None, root: str = "", project_id=None) -> None:
        self.base, self.chat, self.ask, self.log, self.root, self.project_id = Path(base), str(chat), ask, log, str(root or ""), project_id
        self.quiet, self._news = 0.0, []

    def say(self, text: str) -> None:
        try:
            self.log(text)
        except Exception:                             # noqa: BLE001
            pass

    def open(self) -> None:
        memo.open_db(self.base)
        with db.conn() as c:
            c.execute(f"CREATE TABLE IF NOT EXISTS trail_lessons (id INTEGER PRIMARY KEY AUTOINCREMENT, {', '.join(_COLUMNS)})")
            c.execute("CREATE TABLE IF NOT EXISTS trail_shown (chat TEXT, what TEXT, line TEXT, outcome TEXT DEFAULT '', at TEXT, PRIMARY KEY (chat, what))")

    def rows(self, project_id=None) -> list[dict]:
        """All of a project and those he let count everywhere. stands: asked | kept | put away | replaced | dropped."""
        with db.conn() as c:
            got = [dict(r) for r in c.execute("SELECT l.*, m.value, m.status, m.source FROM trail_lessons l LEFT JOIN memories m ON m.id=l.memory_id WHERE l.project_id=? OR l.everywhere=1 AND l.memory_id IS NOT NULL ORDER BY l.id", (project_id,))]
        for r in got:
            r["text"] = r["value"] or r["text"]       # he may have changed it on the Memory page
            r["stands"] = ("kept" if r["status"] == "active" else "replaced" if r["status"] == "superseded" else "put away" if r["state"] == "worn" else "dropped") if r["memory_id"] else r["state"]
        return got

    # ---------- which project ----------
    @_safe(None)
    def project(self, message: str = "", make: bool = False):
        """The project of this chat: given, else the innermost one around the folder, else (make) a new one for the folder. Without a project nothing is proposed and nothing shown."""
        if self.project_id:
            return self.project_id
        memo.open_db(self.base)
        root, known = Path(self.root) if self.root else None, projects.listing()
        fit = [p for p in known if root and p["root_path"] and (root == Path(p["root_path"]) or Path(p["root_path"]) in root.parents)]
        self.project_id = max(fit, key=lambda p: len(p["root_path"]))["id"] if fit else projects.named_in(message) if message else None
        if not self.project_id and make and root and root.is_dir() and root.name:
            taken = {p["name"].lower() for p in known} | set(projects.NOT_REAL)      # the same name in another place is another project
            names = [root.name[:50], f"{root.parent.name or 'folder'} {root.name}"[:50], *(f"{root.name[:50]} {n}" for n in range(2, 99))]
            self.project_id = projects.find_or_make(next(n for n in names if n.lower() not in taken), str(root))
        return self.project_id

    # ---------- 1. finding what may be worth keeping ----------
    @_safe(list)
    def keep(self, trail, project_id=None, chat: str = "", end: bool = False) -> list[str]:
        """After a side trip was closed, and with end when the job is over (only then the doubtful ones are asked about). Makes proposals, keeps nothing by itself."""
        parents = {i.get("parent") for i in trail.items if i.get("learnt") and not i.get("trip")}
        said = []
        for item in trail.items:
            over = item["state"] == "closed" if item.get("trip") else item["state"] in ("works", "taken as done")
            if not item.get("learnt") or item.get("sorted") or not over:
                continue
            open_ = False
            for text in str(item["learnt"]).split(" | ") if item["id"] not in parents else ():      # a parent only sums up what its steps say
                project_id = project_id or self.project(make=True)
                if not project_id:
                    return said
                got = self.one(trail, item, " ".join(text.split()), project_id, chat or self.chat, end)
                open_ = open_ or got is None
                said += [got] if got else []
            if not open_:
                item["sorted"] = True
        return said

    def one(self, trail, item: dict, text: str, project_id, chat: str, end: bool):
        """The proposal as a line, "" = none, None = doubtful, asked when the job ends."""
        text = re.sub(r"^(?:remember|learnt|learned|lesson|note)\s*:\s*", "", text, flags=re.I)[:LONG]
        seen = "\n".join([r["text"] for r in trail.rows] + [str(x) for x in list(getattr(trail, "kept", {}).values())[-200:]])[-400_000:] if trail.rows else ""
        verdict, why = worth(text, item.get("what", ""), item.get("why", ""), item.get("fault", ""), seen, self.root)
        place = ""
        if verdict == "ask":
            if not end:
                return None
            names = sorted(files_in(text))
            verdict, why = self.doubt(text, item, names[0] if names else "this file")
            if verdict == "only in this file":
                verdict, place = ("yes", "file") if names else ("no", "")
        if verdict != "yes":
            self.say(f"not proposed ({why}): {text}")
            return ""
        return self.propose(text, project_id, chat, item, self.proof(trail, item, text), place)

    def doubt(self, text: str, item: dict, file: str) -> tuple[str, str]:
        try:
            got = self.ask(QUESTION.format(text=text, what=item.get("what") or "?", why=item.get("why") or "?", file=file), ASK, SYSTEM)["needed"] if self.ask else "no"
        except Exception as exc:                      # noqa: BLE001 - a question never stops the work
            return "no", f"doubtful, and no answer ({type(exc).__name__})"
        return got if got in ("yes", "no", "only in this file") else "no", f"asked: {got}"

    @staticmethod
    def proof(trail, item: dict, text: str) -> str:
        """The call that showed it: a command that worked since then, and when the lesson names a command, that very one. Only looked up in the record, nobody has to run anything for it."""
        good, first = [set(tokens(c)) for c in commands(text)[0]], item.get("first") or 0
        ran = [r for r in trail.rows if r["run"] and not r["bad"] and r["call"] >= first]
        if good:
            ran = [r for r in ran if any(g <= set(tokens(r["text"].split("ran:", 1)[-1].split("\n", 1)[0])) for g in good)]
        if ran and (item.get("trip") or good):
            return one_line(ran[-1]["text"])
        p = item.get("proof")
        return f"call {p['call']}: {p['line']}"[:300] if p and not good else ""

    # ---------- 2. doubles and contradictions ----------
    def propose(self, text: str, project_id, chat: str = "", item: dict | None = None, proof: str = "", place: str = "") -> str:
        self.open()
        item, now, fault = item or {}, db.now(), " ".join(sorted(fault_words((item or {}).get("fault", ""))))[:300]
        for old in self.rows(project_id):
            how = against(text, old["text"]) if old["stands"] != "replaced" else ""
            if how == "same" and old["stands"] in ("kept", "asked", "dropped"):
                with db.conn() as c:
                    c.execute("UPDATE trail_lessons SET seen=seen+1, fault=CASE WHEN COALESCE(fault, '')='' THEN ? ELSE fault END, over=CASE WHEN chat=? THEN 0 ELSE over END WHERE id=?", (fault, chat, old["id"]))
                self.say(f"not proposed ({'you dropped it before' if old['stands'] == 'dropped' else 'known already'}, lesson {old['id']}): {text}")
                return ""
            if how == "other" and old["stands"] in ("kept", "asked") and not proof:
                self.say(f"not proposed (lesson {old['id']} says something else, and nothing in the work shows the new one): {text}")
                return ""
            if how == "other" and old["stands"] == "asked":       # he has not answered yet: only the newer one is put to him
                self._set(old["id"], state="replaced")
        a = about(text)
        everywhere = bool(NO_PROGRAM.search(str(item.get("fault"))) and not a["files"] and "folder" not in a["values"])
        with db.conn() as c:
            number = c.execute("INSERT INTO trail_lessons (project_id, everywhere, text, what, why, mended, place, proof, fault, chat, first) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                               (project_id, int(everywhere), text, one_line(item.get("what")), one_line(item.get("why")), one_line(item.get("result")), place, proof, fault, chat, now)).lastrowid
        self.say(f"proposal {number}: {text}")
        return f"proposal {number}: {text}"

    @staticmethod
    def _set(number: int, **what) -> None:
        with db.conn() as c:
            c.execute(f"UPDATE trail_lessons SET {', '.join(f'{k}=?' for k in what)} WHERE id=?", [*what.values(), number])

    # ---------- his word ----------
    @_safe(list)
    def proposals(self, chat: str | None = None, project_id=None) -> list[dict]:
        """What waits for his answer: of a chat (None = this one), or with chat "" of the whole project."""
        chat = self.chat if chat is None else chat
        self.open()
        with db.conn() as c:
            got = [dict(r) for r in c.execute("SELECT * FROM trail_lessons WHERE state='asked' AND " + ("chat=?" if chat else "project_id=?") + " ORDER BY id", (chat or project_id or self.project(),))]
        names = {p["id"]: p["name"] for p in projects.listing()}
        out = []
        for r in got:
            old = [o["text"] for o in self.rows(r["project_id"]) if o["stands"] == "kept" and against(r["text"], o["text"]) == "other"]
            out.append({"id": r["id"], "went_wrong": r["what"] or "", "why": r["why"] or "", "mended_by": r["mended"] or "", "lesson": r["text"], "counts": "everywhere" if r["everywhere"] else "this project", "project": names.get(r["project_id"], ""),
                        "only_with_its_file": bool(r["place"]), "replaces": old, "shown_by": r["proof"] or "", "date": day(r["first"]), "answers": ["keep", "change", "drop"]})
        return out

    @staticmethod
    def proposals_text(rows: list[dict]) -> str:
        """The same to be read, for the end of a reply."""
        if not rows:
            return ""
        out = [f"What went wrong on the way, and what I would keep from it ({len(rows)}). Nothing is kept until you say so."]
        for r in rows:
            out.append(f"\n{r['id']}. Went wrong: {r['went_wrong'] or '-'}" + (f"\n   Why: {r['why']}" if r["why"] else "") + (f"\n   Mended by: {r['mended_by']}" if r["mended_by"] else "") + f"\n   Lesson: {r['lesson']}"
                       + f"\n   Counts for: {r['counts']}" + (", only with that file" if r["only_with_its_file"] else "") + "".join(f"\n   Would replace: {x}" for x in r["replaces"]) + "\n   Keep, change the words, or drop?")
        return "\n".join(out)

    @_safe("The memory could not be reached. Nothing was changed.")
    def answer(self, number: int, how: str, text: str = "", where: str = "") -> str:
        """how: keep | drop | change (with his words). where: "this project" | "everywhere", "" = as proposed."""
        self.open()
        with db.conn() as c:
            r = c.execute("SELECT * FROM trail_lessons WHERE id=?", (int(number),)).fetchone()
        text = " ".join(str(text).split())[:LONG]
        if not r or r["state"] != "asked":
            return "This one was answered already." if r else "There is no such proposal."
        if how == "drop":
            self._set(r["id"], state="dropped")
            return "Dropped. It will not be proposed again."
        if how not in ("keep", "change") or how == "change" and not text:
            return "Say keep, drop, or change with the new words."
        words, everywhere = text if how == "change" else r["text"], where == "everywhere" if where else bool(r["everywhere"])
        gone = [o for o in self.rows(r["project_id"]) if o["stands"] == "kept" and against(words, o["text"]) in ("same", "other") and (everywhere or not o["everywhere"])]
        a = about(words)
        kind = "command" if a["good"] or not a["files"] else "file_reference"       # not "lesson": core/lessons.py puts those into the prompt of every project
        new = memory.memory_write(kind, f"side trip {r['id']}", words, scope="global" if everywhere else "project", project_id=r["project_id"], confidence=0.8, source="user" if how == "change" else "a side trip, kept by the user", evidence=r["proof"] or "")["id"]
        with db.conn() as c:
            c.execute("UPDATE memories SET keywords=? WHERE id=?", (" ".join(sorted(a["files"] | {w for t in a["tools"] for w in t.split()}))[:200], new))
            for o in gone:
                c.execute("UPDATE memories SET status='superseded', updated_at=? WHERE id=?", (db.now(), o["memory_id"]))
                c.execute("UPDATE memories SET supersedes=? WHERE id=?", (o["memory_id"], new))
        self._set(r["id"], memory_id=new, text=words, state="trial", everywhere=int(everywhere), place=r["place"] if how == "keep" else "")
        return f"Kept: {words}" + "".join(f"\nIt replaces: {o['text']}" for o in gone)

    # ---------- 3. showing them to the worker ----------
    @_safe(list)
    def recall(self, message: str = "", project_id=None, files=(), command: str = "", failed: str = "", chat: str = "") -> list[str]:
        """At most five lines, picked by code. When a job starts: message (and files). When it is needed: files = what he opens, command = what he runs, failed = what it said when it failed."""
        project_id, chat = project_id or self.project(message), chat or self.chat
        if not project_id:
            return []
        self.open()
        named, kinds = {base_name(f) for f in files if f} | files_in(message) | files_in(command), kin(command) if command else set()
        if re.search(r"\b(?:tests?|unittest|pytest)\b", message, re.I):
            kinds.add("tests")
        want, broke, ranked = set(alike.parts(message)[0]), fault_words(trails.fault(failed) or failed[-400:]), []
        for r in self.rows(project_id):
            if not (r["stands"] == "kept" or r["stands"] == "asked" and r["chat"] == chat and chat and not r["over"]):
                continue
            a, score = about(r["text"]), 0.0
            if a["files"] & named:
                score += 3
            elif r["place"] == "file":
                continue
            if a["tools"] & kinds:
                score += 3
            if command and any(set(tokens(b)) <= set(tokens(command)) for b in a["bad"]):
                score += 3                            # it does what the lesson warns of
            known = set(str(r["fault"] or "").split())
            if broke and known and len(known & broke) >= max(1, min(len(known), len(broke)) * 0.6):
                score += 4
            common = want & set(alike.parts(r["text"])[0])
            score += len(common) if len(common) >= 2 else 0
            if score:
                tag = ", the user has not confirmed it yet" if r["stands"] == "asked" else "" if r["state"] == "kept" else ", on trial"
                ranked.append((score + min(r["good"], 3) * 0.3 - r["bad"] * 0.5, r["id"], (f"lesson {r['id']}", f"- {r['text']} [lesson {r['id']}{tag}]", r)))
        out = [x[2] for x in sorted(ranked, key=lambda x: x[:2], reverse=True)]
        if message:
            old = self.fitting(message, project_id, named)
            out = old + out if PAST.search(message) else out[:MOST - min(len(old), 2)] + old[:2]
        return self.show(out, chat)

    def show(self, lines: list[tuple], chat: str) -> list[str]:
        """Never the same line twice in one chat. For him: one line for each lesson he kept that is used."""
        with db.conn() as c:
            had = {r["what"]: r["line"] for r in c.execute("SELECT what, line FROM trail_shown WHERE chat=?", (chat,))} if chat else {}
            lines = [x for x in lines if not had.get(x[0])][:MOST]
            for what, line, r in lines:
                if chat:
                    c.execute("INSERT INTO trail_shown (chat, what, line, at) VALUES (?,?,?,?) ON CONFLICT(chat, what) DO UPDATE SET line=excluded.line", (chat, what, line, db.now()))
                if r and r["stands"] == "kept":
                    c.execute("UPDATE memories SET last_accessed_at=? WHERE id=?", (db.now(), r["memory_id"]))
                    if what not in had:
                        self._news.append(f"Used what we learnt on {day(r['first'])}: {r['text']}")
        return [line for _what, line, _r in lines]

    def news(self) -> list[str]:
        """Short lines for the user since the last time: which lessons were used, which one was put away."""
        out, self._news = self._news, []
        return out

    @_safe(None)
    def still(self, text: str, chat: str = "") -> None:
        """text = the chat as the worker sees it. A line that was put away with old turns may be shown again; what was judged about it stays."""
        self.open()
        flat = trails.flat(text)
        with db.conn() as c:
            for r in c.execute("SELECT what, line FROM trail_shown WHERE chat=? AND line!=''", (chat or self.chat,)).fetchall():
                if trails.flat(re.sub(r" \[(?:lesson|job) \d+[^\]]*\]$", "", r["line"])) not in flat:
                    c.execute("UPDATE trail_shown SET line='' WHERE chat=? AND what=?", (chat or self.chat, r["what"]))

    # ---------- 4. trust ----------
    @_safe("")
    def used(self, line, helped: bool, chat: str = "") -> str:
        """helped: its advice was followed and the command worked. Not: it was shown and the thing failed anyway. Counted once for a chat; a success after a failure takes the failure back."""
        number = line if isinstance(line, int) else int((re.search(r"\blesson (\d+)", str(line)) or [0, 0])[1])
        chat = chat or self.chat
        self.open()
        with db.conn() as c:
            r = c.execute("SELECT l.*, m.value, m.status FROM trail_lessons l JOIN memories m ON m.id=l.memory_id WHERE l.id=?", (number,)).fetchone()
            if not r or r["status"] != "active":
                return ""
            before = (c.execute("SELECT outcome FROM trail_shown WHERE chat=? AND what=?", (chat, f"lesson {number}")).fetchone() or {"outcome": ""})["outcome"] if chat else ""
            if before == "helped" or before == "failed" and not helped:
                return ""
            gone = not helped and r["bad"] + 1 >= WORN
            if helped:
                c.execute("UPDATE trail_lessons SET good=good+1, bad=0, state='kept' WHERE id=?", (number,))
            elif gone:                                # put away as the Memory page does it: he can put it back, then it starts anew
                c.execute("UPDATE trail_lessons SET state='worn', bad=0 WHERE id=?", (number,))
                c.execute("UPDATE memories SET status='archived', archived_at=? WHERE id=?", (db.now(), r["memory_id"]))
                self._news.append(f"Put away, it was followed and failed twice: {r['value']}")
            else:
                c.execute("UPDATE trail_lessons SET bad=bad+1 WHERE id=?", (number,))
            c.execute("UPDATE memories SET confidence=MAX(0.2, MIN(0.95, confidence+?)) WHERE id=?", (0.1 if helped else -0.2, r["memory_id"]))
            if chat:
                c.execute("INSERT INTO trail_shown (chat, what, line, outcome, at) VALUES (?,?,'',?,?) ON CONFLICT(chat, what) DO UPDATE SET outcome=excluded.outcome", (chat, f"lesson {number}", "helped" if helped else "failed", db.now()))
        said = f"lesson {number} " + ("helped" if helped else "did not help" + (", it is not shown any more" if gone else ""))
        self.say(said)
        return said

    @_safe(None)
    def judge(self, name: str, args: dict, ok: bool, got: str) -> None:
        """What a call says about the lessons that this chat was shown."""
        project_id = self.project()
        if not project_id or not self.chat:
            return
        self.open()
        with db.conn() as c:
            shown = {int(r["what"][7:]): r["outcome"] for r in c.execute("SELECT what, outcome FROM trail_shown WHERE chat=? AND what LIKE 'lesson %' AND outcome!='helped'", (self.chat,))}
        command, written = str(args.get("command") or ""), str(args.get("content") or args.get("new_text") or "").lower()
        for r in self.rows(project_id) if shown else ():
            if r["id"] not in shown or r["stands"] != "kept":
                continue
            a = about(r["text"])
            if name != "run_command":                 # what a file is like shows in what he writes: ";" or "utf-8-sig" in the new code
                signs = {s for k, v in a["values"].items() if k in ("separator", "decimal", "encoding", "date", "port") for s in v}
                if ok and signs and all((s if s != "tab" else "\\t") in written for s in signs):
                    with db.conn() as c:
                        c.execute("UPDATE trail_shown SET outcome='followed' WHERE chat=? AND what=? AND outcome=''", (self.chat, f"lesson {r['id']}"))
                continue
            how = followed(r["text"], command)
            if not (how or how is None and (a["tools"] & kin(command) or shown[r["id"]] == "followed")):
                continue
            known, now = set(str(r["fault"] or "").split()), fault_words(trails.fault(got))
            if ok:
                self.used(r["id"], True)
            elif DEAD.search(got) or known and len(known & now) >= len(known) * 0.6:      # tests that ran and found a fault speak for the lesson, not against it
                self.used(r["id"], False)

    def call(self, name: str, args: dict, inner) -> str:
        """Stands around a call of a tool: judges the lessons shown before, and puts a lesson behind the answer when the call failed, went against it, or opened a file it is about."""
        try:
            got, bad = str(inner(name, args)), None
        except Exception as exc:                      # noqa: BLE001 - it goes on its way below
            got, bad = str(exc), exc
        ok = bad is None and not re.search(r"\b(?:FAILED|NOT RUN|ERROR)\b|^error:", got.split("\n", 1)[0])
        more = "" if got.startswith("NOT RUN") else self.behind(name, args, ok, got)
        if bad is None:
            return got + more
        if more and type(bad) in (ValueError, RuntimeError):
            raise type(bad)(got + more) from bad
        raise bad

    @_safe("")
    def behind(self, name: str, args: dict, ok: bool, got: str) -> str:
        path, failed = str(args.get("path") or ""), "" if ok else got
        if name == "run_command":
            command = str(args.get("command") or "")
            self.judge(name, args, ok, got)
            return note(self.recall(command=command, failed=failed) if not ok or self.goes_against(command) else [])
        if path and name in ("read_file", "edit_file", "write_file", "query_database"):
            self.judge(name, args, ok, got)
            return note(self.recall(files=[path], failed=failed))
        return ""

    def goes_against(self, command: str) -> bool:
        project_id = self.project()
        self.open()
        return any(r["stands"] == "kept" and followed(r["text"], command) is False for r in self.rows(project_id)) if project_id else False

    @_safe("")
    def start(self, message: str, files=()) -> str:
        """Behind his message, when a job starts."""
        return note(self.recall(message, files=files))

    @_safe("")
    def end(self, trail) -> str:
        """The job is over: the card of the job, the doubtful lessons, and what he should see: lessons that were used, proposals of this job. From here on these wait for his word."""
        self.keep(trail, end=True)
        self.job(trail)
        self.open()
        with db.conn() as c:
            fresh = {r["id"] for r in c.execute("SELECT id FROM trail_lessons WHERE chat=? AND state='asked' AND over=0", (self.chat,))}
            c.execute("UPDATE trail_lessons SET over=1 WHERE chat=? AND state='asked'", (self.chat,))
        parts = ["\n".join(self.news()), self.proposals_text([r for r in self.proposals() if r["id"] in fresh])]
        return "".join(f"\n\n{x}" for x in parts if x)

    # ---------- 5. finished jobs ----------
    @_safe(0)
    def job(self, trail, project_id=None) -> int:
        """A card for what is finished since the last one. His words, what came out, the files."""
        top = [i for i in trail.items if not i.get("trip") and not i.get("parent") and not i.get("carded")]
        done = [i for i in top if i["state"] in ("works", "taken as done")]
        project_id = project_id or (self.project(make=True) if done else None)
        if not done or not project_id:
            return 0
        since = max((i.get("carded") or 0 for i in trail.items), default=0)
        said = [s for s in trail.said if any(trails.flat(i["what"]) in trails.flat(s) for i in done)] or [i["what"] for i in done]
        files = [m[1] for r in trail.rows if not r["bad"] and r["call"] > since for m in [re.match(r"call \d+: (?:changed|wrote|deleted) ([^:\n]+?)(?::|$|  ->)", r["text"])] if m]
        left = [i["short"] for i in top if i["state"] not in ("works", "taken as done", "dropped")]
        out = "; ".join(f"{i['short']}: " + (re.sub(r"^works, shown by call \d+: ", "works: ", i["result"]) or "done") for i in done) + (f"\nLeft open: {'; '.join(left)}" if left else "")
        self.open()
        number = results.save("built", " / ".join(said)[:1500], f"What came out: {out}", list(dict.fromkeys(files)), project_id)
        for i in done:
            i["carded"] = max(trail.calls, 1)
        return number

    @staticmethod
    def cards(project_id, limit: int = 60) -> list[dict]:
        results.open_db()
        with db.conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM wp_results WHERE project_id=? AND scope='' ORDER BY id DESC LIMIT ?", (project_id, limit))]

    @staticmethod
    def card_line(r: dict) -> str:
        files = ", ".join(str(r["sources"] or "").split("\n")[:6])
        return f"- {r['created_at']}: \"{one_line(r['question'], 140)}\" -> {one_line(r['answer'], 220)}" + (f" Files: {files}" if files else "") + f" [job {r['id']}]"

    @_safe(list)
    def jobs(self, project_id=None, limit: int = 20) -> list[str]:
        """What was finished in this project, newest first."""
        project_id = project_id or self.project()
        self.open()
        return [self.card_line(r) for r in self.cards(project_id, limit)] if project_id else []

    def fitting(self, message: str, project_id, named: set) -> list[tuple]:
        cards, want = self.cards(project_id), results.words(message)
        if PAST.search(message):
            yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
            found = [r for r in cards if re.search(r"\byesterday\b", message, re.I) and r["created_at"] == yesterday] or [r for r in cards if len(want & results.words(f"{r['question']} {r['sources']}")) >= 2] or cards
        else:
            scored = [(results._score(want, results.words(r["question"])) + (0.4 if named & files_in(r["sources"]) else 0), r["id"], r) for r in cards if not r["replaced_by"]]
            found = [r for score, _i, r in sorted(scored, key=lambda x: x[:2], reverse=True) if score >= results.MATCH_MIN]
        return [(f"job {r['id']}", self.card_line(r), None) for r in found[:MOST]]

    # ---------- 6. the list for the user ----------
    @_safe(list)
    def listing(self, project_id=None) -> list[dict]:
        """Every lesson of a project, newest first; also what waits for his word, was replaced, put away or dropped."""
        project_id = project_id or self.project()
        self.open()
        return [{"id": r["id"], "text": r["text"], "state": {"asked": "waits for your answer"}.get(r["stands"], r["stands"]), "counts": "everywhere" if r["everywhere"] else "this project", "went_wrong": r["what"] or "", "why": r["why"] or "", "mended_by": r["mended"] or "",
                 "proof": r["proof"] or "", "first": day(r["first"]), "helped": r["good"], "failed": r["bad"], "seen": r["seen"]} for r in reversed(self.rows(project_id))] if project_id else []

    def text(self, project_id=None) -> str:
        return "\n".join(f"{r['id']}. [{r['state']}] {r['text']}  (since {r['first']}, {r['counts']}, helped {r['helped']} times)" for r in self.listing(project_id)) or "No lessons yet."

    @_safe(False)
    def delete(self, number: int) -> bool:
        """Dropped by him: not shown and not proposed again."""
        self.open()
        r = self._row(number)
        if r:
            if r["memory_id"]:
                memory.memory_archive(r["memory_id"])
            self._set(r["id"], state="dropped")
        return bool(r)

    @_safe(False)
    def change(self, number: int, text: str) -> bool:
        """His words. A proposal is kept with them; one that was put away counts again."""
        self.open()
        r, text = self._row(number), " ".join(str(text).split())[:LONG]
        if not r or not text:
            return False
        if not r["memory_id"]:
            if r["state"] != "asked":
                self._set(r["id"], state="asked")
            return self.answer(number, "change", text).startswith("Kept")
        with db.conn() as c:
            c.execute("UPDATE memories SET value=?, source='user', status='active', updated_at=? WHERE id=?", (text, db.now(), r["memory_id"]))
            c.execute("UPDATE trail_lessons SET text=?, state='trial', bad=0, place='' WHERE id=?", (text, r["id"]))
            c.execute("DELETE FROM trail_shown WHERE what=?", (f"lesson {r['id']}",))
        return True

    @staticmethod
    def _row(number):
        with db.conn() as c:
            return c.execute("SELECT * FROM trail_lessons WHERE id=?", (int(number),)).fetchone()


def day(stamp) -> str:
    """The day as he knows it: the store writes the time of Greenwich."""
    try:
        return datetime.datetime.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC).astimezone().strftime("%Y-%m-%d")
    except ValueError:
        return str(stamp or "")[:10]
