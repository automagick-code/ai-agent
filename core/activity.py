"""THE LOG OF WHAT THE AGENT DOES ON THIS PC (his wish, 12-27 16:46): one line for each tool call, written by the app at the moment it happens. The model has no part in it: it can not leave anything out.
core/runner.py opens a step around every call; files, commands, programs, websites, who began it, why it was allowed, whether he was there. What the user does himself is never written down.
activity.db beside his chats; core/activity_rules.py says what is worth a look, core/activity_view.py puts it together for the page (Jobs, Activity).
What a program does by itself after it was started is only seen in the folders the app watches: such a line says "may have done more"."""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from . import activity_rules, click_rules, did, errors, home, kinds, mine, outside_clean, places, site_rules

log = logging.getLogger(__name__)
_lock = threading.RLock()
_here = [0.0]                                         # when his page said last that he is sitting at it
BEAT = 45                                             # seconds a word of the page counts
ALONE = "Nobody was there to say yes to this step"      # what a timed job is told; the line is red then (his word 12-30 18:24)
TEST = "lang-try"                                     # the tests with the real model (tasks/playroom.py): no work of his, so they are not written down (his word 12-28 22:12)
SHOWN = 400                                           # files of one action that are named
READS = {"read_file", "list_folder", "search_files", "find_files", "query_database", "code", "read_clipboard", "undo", "program", "roadmap", "note", "lesson", "copy_to_clipboard", "picture"}
WEB = {"web_search", "web_fetch"}
ACTS = ("send", "install", "packages", "admin", "registry", "power", "self", "stop", "discard", "live")
TAGS = {"send": "sent", "install": "installed", "packages": "installed", "admin": "system", "registry": "system", "power": "system", "self": "system", "stop": "system", "download": "internet", "live": "programs", "browser": "internet"}
LOOKS = ("windows", "look", "see", "wait", "focus", "read", "back", "here", "close", "scroll", "behind", "parts", "name", "teach", "")      # steps in a program or on a page that change nothing


def _db(base) -> sqlite3.Connection:
    file = home.kept(base) / "activity.db"
    file.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(file, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""CREATE TABLE IF NOT EXISTS runs (run TEXT PRIMARY KEY, chat TEXT, who TEXT, title TEXT, began REAL, ended REAL);
        CREATE TABLE IF NOT EXISTS acts (id INTEGER PRIMARY KEY, run TEXT, chat TEXT, at REAL, tool TEXT, what TEXT, subject TEXT, tags TEXT, codes TEXT, files TEXT, base INTEGER, ok INTEGER, here INTEGER, planned INTEGER, allowed TEXT, more INTEGER, undo TEXT, said TEXT, seen INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS acts_at ON acts(at); CREATE INDEX IF NOT EXISTS acts_run ON acts(run);
        CREATE TABLE IF NOT EXISTS visits (site TEXT, at REAL, secs REAL); CREATE TABLE IF NOT EXISTS says (run TEXT PRIMARY KEY, last INTEGER, at REAL, text TEXT, why TEXT);""")      # for the diary: visits whose lines are cleaned up, and the model's words (core/diary_sites.py, diary_model.py)
    if not any(r["name"] == "began" for r in db.execute("PRAGMA table_info(acts)")):      # when a step began, and how long it waited for his yes before
        db.executescript("ALTER TABLE acts ADD COLUMN began REAL; ALTER TABLE acts ADD COLUMN waited REAL DEFAULT 0;")
    return db


@contextlib.contextmanager
def db(base):
    with _lock:
        con = _db(base)
        try:
            with con:
                yield con
        finally:
            con.close()


def clean(base, text: str) -> str:
    """Without keys and passwords; his own name in a path stays, because this never leaves the PC."""
    return outside_clean.back(outside_clean.secrets(base, text))


def beat() -> None:
    _here[0] = time.time()


def here() -> bool:
    return time.time() - _here[0] < BEAT


def who(chat: str) -> str:
    from . import reach, timers
    return "timer" if chat.startswith(timers.MARK) else "outside" if chat.startswith(reach.MARK) else "you"


class Log:
    """The steps of one reply. runner: base, access, changes, said."""

    def __init__(self, runner) -> None:
        self.r, self.run, self.now, self.flag, self.question = runner, "", None, None, None
        self.known: tuple | None = None
        self.words = ""                               # what the last step did, in plain words, for the chat

    def on(self) -> bool:
        return self.r.opt("activity.on") is not False and not str(self.r.access.chat_id).startswith(("try", TEST))

    # ---------- around one call ----------
    @contextlib.contextmanager
    def step(self, name: str, args: dict):
        if self.now is not None or not self.on():     # a call inside of a call: the outer line has it
            yield
            return
        question, self.question = self.question, None
        self.now = {"name": name, "args": args, "made": [], "changed": [], "gone": [], "lost": [], "was": {}, "more": False, "began": time.time(), "waited": (question or {}).get("waited") or 0}
        ok, said = True, ""
        self.words = ""
        did.take(self.r.access)
        try:
            self._before(name, args)
            yield
        except BaseException as exc:
            ok, said = errors.harmless(name, args, str(exc)), str(exc)
            raise
        finally:
            now, self.now = self.now, None
            try:
                self._write(now, ok, said, (question or {}).get("said", ""))
            except Exception as exc:                  # book-keeping must never stop the work
                log.warning("activity: %s", exc)

    def _before(self, name: str, args: dict) -> None:
        """What has to be known before the files are gone."""
        access, now = self.r.access, self.now
        if name == "timer" and args.get("id"):        # after "remove" nobody knows its name any more
            from . import job_form, timers
            now["job"] = next((job_form.name(e) for e in timers.rows(access.base) if str(e["id"]) == str(args["id"])), "")
        now["fresh"] = access.own_files()
        now["mine"], now["heart"] = set(mine.load(access.base)), dict(access.important())
        if name == "delete" and args.get("path"):
            with contextlib.suppress(Exception):
                self._whole(access.resolve_for(name, args["path"]), now)
        now["parts"] = (self.r.changes.id, len(self.r.changes.files))
        if name in ("delete", "write_file", "edit_file", "read_file") and args.get("path"):
            with contextlib.suppress(Exception):
                self.about(access.resolve_for(name, args["path"]))

    @staticmethod
    def _whole(top: Path, now: dict) -> None:
        """A folder in which every file is its own is its own too: only files are written down (his picture of 12-30 19:11: "deleted sample_research (not its own)")."""
        if top.is_dir() and not top.is_symlink():
            inside = [str(Path(d) / n) for d, _sub, names in os.walk(top) for n in names][:mine.MOST + 1]
            if all(p in now["mine"] for p in inside):
                now["mine"].add(str(top))
                now["fresh"] = now["fresh"] | {str(top)}

    def about(self, path) -> None:
        """Remembers how old a file is, before it is changed or deleted. Nothing is open while the log is off or in a test chat: the delete tool failed there every time, 205 of 208 (12-28 to 01-01)."""
        if self.now is None:
            return
        with contextlib.suppress(OSError):
            self.now["was"][str(path)] = Path(path).stat().st_mtime

    def files(self, made=(), changed=(), gone=(), lost=(), was=None, more: bool = False) -> None:
        if self.now is None:
            return
        for key, new in (("made", made), ("changed", changed), ("gone", gone), ("lost", lost)):
            self.now[key] += [str(p) for p in new if str(p) not in self.now[key]]
        self.now["was"].update(was or {})
        self.now["more"] = self.now["more"] or more

    # ---------- the line ----------
    def _kind(self, path: str, now: dict) -> str:
        p = Path(path)
        if any(x in now["heart"] for x in (p, *p.parents)):      # its own, for as many days as they count as its own (keep.mine), are not his
            return "mine" if path in now["fresh"] else "heart" if any(r in p.parents for r in self.r.access.roots) else "important"
        kind = places.kind(self.r.access, p)
        if path in now["mine"]:
            return "mine" if kind in ("outside", "project", "mine") else kind
        if kind == "mine" and not re.search(r"/appdata/local/temp/", places.plain(p), re.I):      # it has only just made it: where does it lie?
            return "project" if any(r in p.parents for r in self.r.access.roots) else "outside"
        return kind

    def _write(self, now: dict, ok: bool, said: str, allowed: str) -> None:
        name, args, access, changes = now["name"], now["args"], self.r.access, self.r.changes
        for f in changes.files[now["parts"][1] if changes.id == now["parts"][0] else 0:]:      # tools that change files in their own way (video, code)
            key = "made" if not f.get("before") else "gone" if not f.get("after") else "changed"
            if not any(f["path"] in now[k] for k in ("made", "changed", "gone")):
                now[key].append(f["path"])
        tags, codes, base, subject = set(), [], 0, ""
        why = lambda code, **more: codes.append({"code": code, **more})
        op = str(args.get("op") or "").strip().lower()
        acts = kinds.look(str(args.get("command") or ""), access.resolve(args.get("cwd") or "."))[0] if name == "run_command" else {}
        if name in READS:
            tags.add("read")
        if name == "run_command":
            tags.add("commands")
            now["more"] = now["more"] or args.get("background") is True or "live" in acts
        for act in acts:
            tags.update([TAGS[act]] if act in TAGS else [])
            if act in ACTS:
                why(act)
        if name in WEB:
            tags.add("internet")
        if name == "phone":
            tags.add("sent")
            base = 1
        if name in ("setting", "timer") and op not in ("list", "", "find", "look"):
            why(name)
            tags.add("system")
        steps = did.take(access)
        urls, led = [x["url"] for x in steps if x.get("url")], ""
        plain = "; ".join(x["text"] for x in steps) or (self._timer(op, args, now) if name == "timer" else "") or did.words(access, name, args)
        if name in ("computer", "browser"):
            subject, led = self._subject(name, args), ""
            with contextlib.suppress(ValueError):     # the button led to another website: it was pressed on the one before
                if urls and (was := site_rules.host(urls[-1])) != subject:
                    subject, led = was, subject
            tags.update(["programs"] if name == "computer" else ["internet"])
            if op not in LOOKS and op != "open":
                deeds = [click_rules.KINDS[d] for x in steps for d in x["deeds"] if d not in ("cookies", "unknown")]
                why("program" if name == "computer" else "site_deed" if deeds else "site", **({"of": ", ".join(dict.fromkeys(deeds))} if deeds else {}))
                base = 1
            if op in ("password", "new_password"):
                why("password")
            if subject and op not in ("windows", "") and self._first(name, subject):
                why("program_first" if name == "computer" else "site_first")
        self._judge(now, tags, why)
        if "mcp" in name or name in ("tool", "video", "sandbox"):
            base = 1
        base = 1 if base or now["made"] or now["changed"] or now["gone"] or tags & {"sent", "installed", "system"} else 0
        if allowed == "guard":
            why("guard")
        text = " ".join(str(m) for m in self.r.said()[-6:]).lower()
        by = who(access.chat_id)
        planned = bool(subject and re.search(rf"(?<!\w){re.escape(subject.lower().removeprefix('www.').split('.')[0])}", text)) or self._flow()
        undo = f"{changes.id}" if changes.files and (changes.id, len(changes.files)) != now["parts"] else ""
        what = clean(access.base, plain or self._what(name, args))[:1500]
        self.words = f"{subject}: {what}" if plain and subject and name == "browser" else what if plain else ""
        files = {k: now[k][:SHOWN] for k in ("made", "changed", "gone", "lost") if now[k]}
        files.update({"many": {k: len(now[k]) for k in files if len(now[k]) > SHOWN}} if any(len(now[k]) > SHOWN for k in files) else {})
        files.update({"pic": pics[-1]} if (pics := [x["pic"] for x in steps if x["pic"]]) else {}, **({"url": clean(access.base, urls[-1])[:600]} if urls else {}), **({"led": led} if led else {}))
        row = {"title": self._run(by), "subject": subject, "codes": codes, "files": files, "base": base, "here": by == "you" and here(), "planned": planned, "allowed": allowed}
        with db(access.base) as con:
            id_ = con.execute("INSERT INTO acts (run, chat, at, tool, what, subject, tags, codes, files, base, ok, here, planned, allowed, more, undo, said, began, waited) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (self.run, access.chat_id, time.time(), name, what, subject, json.dumps(sorted(tags | {k for k in ("made", "changed", "gone") if now[k]})), json.dumps(codes), json.dumps(files), base, ok, row["here"], planned, allowed,
                               now["more"], undo, clean(access.base, said)[:400], now["began"], now["waited"])).lastrowid      # said with ok: it did not do it, but that is no fault (nothing found, held back by his switches)
        now_level, left = activity_rules.level(row, activity_rules.rules(access.base), set(), activity_rules.chosen(access.base))
        if now_level == activity_rules.LOOK:
            self.flag = {"act": id_, "why": [*(self.flag or {}).get("why", []), *(activity_rules.SAY[r["code"]] for r in left)]}

    def _judge(self, now: dict, tags: set, why) -> None:
        """The reasons that lie in the files."""
        old = float(self.r.opt("activity.old") or 30) * 86400
        sort = {k: {} for k in ("made", "changed", "gone")}
        for key in sort:
            for p in now[key][:2000]:
                sort[key].setdefault(self._kind(p, now), []).append(p)
        named = lambda files: {"files": files[:20], "n": len(files), **({"cut": True} if len(files) > 20 else {})}
        if hit := [*sort["gone"].get("important", []), *sort["gone"].get("heart", [])]:      # "heart": an important one inside a project; changing it there is the work (his word 12-30 18:07), deleting it is not
            why("gone_important", **named(hit))
        if hit := [p for k, v in sort["gone"].items() if k not in ("mine", "important", "heart") for p in v]:
            aged = [p for p in hit if time.time() - now["was"].get(p, time.time()) > old]
            why("gone_other", **named(hit), **({"old": len(aged)} if aged else {}))
        if hit := [p for p in now["lost"] if p in now["gone"] and p not in now["mine"]]:
            why("lost", **named(hit))
        if now["name"] == "delete" and now["gone"] and not self.r.access.last_trash and now["gone"][0] not in now["mine"]:
            why("lost", **named(now["gone"]))
        for code, places_, key in (("change_important", ("important",), "changed"), ("change_project", ("heart",), "changed"), ("change_out", ("outside",), "changed"), ("change_system", activity_rules.BAD_PLACES, "changed"), ("made_out", ("outside", *activity_rules.BAD_PLACES), "made")):
            if hit := [p for k in places_ for p in sort[key].get(k, [])]:
                why(code, **named(hit))
        if now["name"] == "read_file" and any(places.secret(p) for p in [*now["was"], str(now["args"].get("path") or "")]):
            why("secret")

    def _subject(self, name: str, args: dict) -> str:
        with contextlib.suppress(Exception):
            if name == "browser":
                from . import browse, site_rules
                tab = browse._tabs.get(browse._key(self.r.access))
                url = str(args.get("url") or "") or (tab.url() if tab else "")
                return site_rules.host(url if "://" in url else "https://" + url) if url else ""
            from . import hands, program_rules
            if str(args.get("op") or "").lower() not in ("windows", ""):
                h = hands.Hands(hands._the_desk(), self.r.access.chat_id, access=self.r.access)
                return program_rules.name(h.program(h.window(args.get("window"))["id"]))
        return ""

    def _first(self, name: str, subject: str) -> bool:
        with db(self.r.access.base) as con:
            return not con.execute("SELECT 1 FROM acts WHERE tool=? AND subject=? LIMIT 1", (name, subject)).fetchone()

    @staticmethod
    def _timer(op: str, args: dict, now: dict) -> str:
        """"added the job "Hardware Deal Tracker", every day at 07:00 and 13:00"; it had said "add" and the first line of a long text (his picture, 12-29 21:03)."""
        from . import job_form, timers
        job = now.get("job") or ""
        if op == "add":
            try:
                e = timers.form(args)
                return f"added the job \u201c{job_form.name(e)}\u201d, {timers.says(e)}" + (f": {e['about']}" if e.get("about") else "")
            except (ValueError, KeyError):
                return "tried to add a job"
        return {"remove": f"deleted the job \u201c{job}\u201d", "change": f"changed the job \u201c{job}\u201d"}.get(op, "") if job else ""

    def _flow(self) -> bool:
        """His message, or the timed job, names a job flow: then what stands in it is known to him."""
        text = str((self.r.said() or [""])[-1])
        if self.known is None or self.known[0] != text:
            from . import flows
            with contextlib.suppress(Exception):
                self.known = (text, "Follow the workflow in the file" in text or bool(flows.named(self.r.access.base, text)))
        return bool(self.known and self.known[1])

    def _what(self, name: str, args: dict) -> str:
        if name == "run_command":
            return str(args.get("command") or "")
        show = [f"{str(args[k])[:200]}" for k in ("op", "name", "path", "url", "query", "what", "window", "on", "to", "keys", "text", "file", "pattern", "where") if args.get(k) not in (None, "")]
        return " · ".join(show) or json.dumps({k: v for k, v in args.items() if k not in ("content",)}, ensure_ascii=False, default=str)[:300]

    def _run(self, by: str) -> str:
        """The line of this reply; it is made with its first action."""
        said = [str(m) for m in self.r.said() if str(m).strip()]
        title = next((m for m in reversed(said) if len(m.split()) > 2), said[-1] if said else "")
        title = clean(self.r.access.base, " ".join(title.split("\n\n(This was started by")[0].split()))[:200] or "A job"
        if not self.run:
            self.run = secrets.token_hex(8)
            with db(self.r.access.base) as con:
                con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", (self.run, self.r.access.chat_id, by, title, time.time(), None))
                tidy(self.r.access.base, con, float(self.r.opt("activity.days") or 90))
        return title

    def refused(self, name: str, args: dict, why: str) -> None:
        """Something the rules, the security bot or he himself did not allow."""
        waited, self.question = (self.question or {}).get("waited") or 0, None
        if not self.on() or name in READS:
            return
        with contextlib.suppress(Exception):
            by = who(self.r.access.chat_id)
            self._run(by)
            with db(self.r.access.base) as con:
                con.execute("INSERT INTO acts (run, chat, at, tool, what, subject, tags, codes, files, base, ok, here, planned, allowed, more, undo, said, began, waited) VALUES (?,?,?,?,?,'',?,?,'{}',1,0,?,0,'',0,'',?,?,?)",
                            (self.run, self.r.access.chat_id, time.time(), name, clean(self.r.access.base, self._what(name, args))[:1500], '["refused"]', json.dumps([{"code": "refused"}, *([{"code": "alone"}] if by == "timer" and str(why).startswith(ALONE) else [])]), by == "you" and here(), clean(self.r.access.base, str(why))[:400], time.time(), waited))

    def mark(self) -> dict:
        """For the line in the chat: what of the last call is worth a look, once."""
        flag, self.flag = self.flag, None
        return {"look": flag["act"], "why": "; ".join(dict.fromkeys(flag["why"]))} if flag and self.r.opt("activity.mark") is not False else {}

    def end(self) -> None:
        if self.run:
            with contextlib.suppress(Exception), db(self.r.access.base) as con:
                con.execute("UPDATE runs SET ended=? WHERE run=?", (time.time(), self.run))


def asked_outside(base, row: dict) -> None:
    """A question went to a model on the internet or to a contact (core/outside_chain.py): it does not go through the Runner. Which chat it was is not known there."""
    try:
        with db(base) as con:
            run = secrets.token_hex(8)
            con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", (run, "", "you", "Asked a model or contact outside", time.time(), time.time()))
            con.execute("INSERT INTO acts (run, chat, at, tool, what, subject, tags, codes, files, base, ok, here, planned, allowed, more, undo, said) VALUES (?,'',?,'ask_contact',?,'','[\"internet\", \"sent\"]','[{\"code\": \"send\"}]','{}',1,?,?,0,'',0,'','')",
                        (run, time.time(), clean(base, " · ".join(str(row.get(k) or "") for k in ("role", "service", "model", "text")))[:1500], not str(row.get("said") or "").startswith("no answer"), here()))
    except (OSError, sqlite3.Error) as exc:
        log.warning("activity: %s", exc)


def tidy(base, con, days: float) -> None:
    old = time.time() - max(1.0, days) * 86400
    con.execute("DELETE FROM acts WHERE chat = ?", (TEST,))
    con.execute("DELETE FROM runs WHERE chat = ?", (TEST,))
    if not con.execute("SELECT 1 FROM acts WHERE at < ? LIMIT 1", (old,)).fetchone():
        return
    from . import diary_sites
    with contextlib.suppress(Exception):              # the numbers of his websites stay; whole sessions go, never a half one
        return diary_sites.clean_up(base, con, old)
    con.execute("DELETE FROM acts WHERE at < ?", (old,))
    con.execute("DELETE FROM runs WHERE began < ? AND run NOT IN (SELECT run FROM acts)", (old,))


__all__ = ["Log", "beat", "db", "here", "os", "tidy", "who"]
