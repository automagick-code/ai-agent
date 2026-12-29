"""A card for every tool: rules, examples, automatic fixes, what to run it with, how often it works, and every older version.

Built-in tools keep their code; the card is what the agent learned about them. Recipes (a saved command with blanks) and
scripts (a small Python program) are tools the agent made itself. All in memory.db: tool_cards, tool_card_versions, tool_calls."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import db

from . import alike, appdb, home

LISTS = ("rules", "examples", "fixes")
MOST_CALLS = 3000
GOOD, BAD = 5, 3              # a change of the model's own is kept after so many good uses, taken back after so many bad ones (when it fails more often than before)
RULES = 8                     # so many rules of a tool are sent along, the newest
_ready: set[str] = set()


def open_db(base: Path) -> None:
    path, file = str(base), home.kept(base) / "memory.db"
    if path in _ready and file.is_file() and file.stat().st_size:
        db.set_path(str(file))                        # made already: nothing is written, so nobody waits for a lock
        return
    appdb.open_db(base)
    with db.conn() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS tool_cards (id INTEGER PRIMARY KEY, name TEXT NOT NULL, project_id INTEGER, kind TEXT NOT NULL,
                card TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'kept', good INTEGER DEFAULT 0,
                bad INTEGER DEFAULT 0, rate REAL DEFAULT 0, created_at TEXT, updated_at TEXT);
            CREATE TABLE IF NOT EXISTS tool_card_versions (id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL, version INTEGER NOT NULL,
                card TEXT NOT NULL, what TEXT, why TEXT, who TEXT, status TEXT, created_at TEXT);
            CREATE TABLE IF NOT EXISTS tool_calls (id INTEGER PRIMARY KEY, tool TEXT NOT NULL, project_id INTEGER, chat TEXT, args TEXT,
                ok INTEGER NOT NULL, error TEXT, created_at TEXT);
            CREATE INDEX IF NOT EXISTS tool_calls_tool ON tool_calls(tool, id);""")
    _ready.add(path)


def _row(row) -> dict:
    out = dict(row)
    out["card"] = json.loads(out["card"])
    return out


def find(name: str, project_id=None, exact: bool = False) -> list[dict]:
    """The cards for this tool that count here: everywhere first, then this project's."""
    with db.conn() as c:
        rows = c.execute("SELECT * FROM tool_cards WHERE name=? AND status!='gone' ORDER BY project_id IS NOT NULL, id", (name,)).fetchall()
    return [_row(r) for r in rows if (r["project_id"] == project_id if exact else r["project_id"] in (None, project_id))]


def every(project_id="all") -> list[dict]:
    with db.conn() as c:
        rows = c.execute("SELECT * FROM tool_cards WHERE status!='gone' ORDER BY name, id").fetchall()
    return [_row(r) for r in rows if project_id == "all" or r["project_id"] in (None, project_id)]


def get(card_id: int) -> dict | None:
    with db.conn() as c:
        row = c.execute("SELECT * FROM tool_cards WHERE id=?", (card_id,)).fetchone()
    return _row(row) if row else None


def versions(card_id: int) -> list[dict]:
    with db.conn() as c:
        rows = c.execute("SELECT * FROM tool_card_versions WHERE card_id=? ORDER BY version DESC, id DESC", (card_id,)).fetchall()
    return [_row(r) for r in rows]


def rate(name: str, count: int = 30) -> tuple[int, float]:
    """(how many recent calls, the share that failed)."""
    with db.conn() as c:
        rows = c.execute("SELECT ok FROM tool_calls WHERE tool=? ORDER BY id DESC LIMIT ?", (name, count)).fetchall()
    return len(rows), (sum(1 for r in rows if not r["ok"]) / len(rows) if rows else 0.0)


def rates(count: int = 30) -> dict[str, tuple[int, float]]:
    """rate() of every tool at once, for the Tools page."""
    seen: dict[str, list] = {}
    with db.conn() as c:
        for r in c.execute("SELECT tool, ok FROM tool_calls ORDER BY id DESC"):
            if len(rows := seen.setdefault(r["tool"], [])) < count:
                rows.append(r["ok"])
    return {name: (len(rows), rows.count(0) / len(rows)) for name, rows in seen.items()}


def save(name: str, kind: str, card: dict, what: str, why: str, who: str = "agent", project_id=None, status: str = "trial") -> dict:
    """A new version. The old one stays, so it can always be put back."""
    old = next(iter(find(name, project_id, exact=True)), None)
    text, now = json.dumps(card, ensure_ascii=False), db.now()
    share = rate(name)[1]
    with db.conn() as c:
        if old:
            number, version = old["id"], max([old["version"], *(v["version"] for v in versions(old["id"]))]) + 1
            c.execute("UPDATE tool_cards SET card=?, version=?, status=?, good=0, bad=0, rate=?, updated_at=? WHERE id=?",
                      (text, version, status, share, now, number))
        else:
            version = 1
            number = c.execute("INSERT INTO tool_cards (name, project_id, kind, card, version, status, rate, created_at, updated_at) VALUES (?,?,?,?,1,?,?,?,?)",
                               (name, project_id, kind, text, status, share, now, now)).lastrowid
        c.execute("INSERT INTO tool_card_versions (card_id, version, card, what, why, who, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
                  (number, version, text, what, why, who, status, now))
    return get(number)


def quiet(card_id: int, card: dict) -> None:
    """Counts and dates on a card (when it last helped). No new version: nothing he would want to put back."""
    text = json.dumps(card, ensure_ascii=False)
    with db.conn() as c:
        c.execute("UPDATE tool_cards SET card=? WHERE id=?", (text, card_id))
        c.execute("UPDATE tool_card_versions SET card=? WHERE card_id=? AND version=(SELECT version FROM tool_cards WHERE id=?)", (text, card_id, card_id))


def move(card_id: int, project_id) -> None:
    """It counts in another project now, or everywhere (None)."""
    with db.conn() as c:
        row = c.execute("SELECT name FROM tool_cards WHERE id=?", (card_id,)).fetchone()
        if row and c.execute("SELECT 1 FROM tool_cards WHERE name=? AND project_id IS ? AND id!=? AND status!='gone'", (row["name"], project_id, card_id)).fetchone():
            raise ValueError(f"There is another tool called {row['name']} there.")
        c.execute("UPDATE tool_cards SET project_id=? WHERE id=?", (project_id, card_id))


def restore(card_id: int) -> dict:
    """A card that was put away counts again."""
    with db.conn() as c:
        row = c.execute("SELECT * FROM tool_cards WHERE id=?", (card_id,)).fetchone()
        if not row:
            raise ValueError("It is not there any more.")
        if row["status"] == "gone":
            if c.execute("SELECT 1 FROM tool_cards WHERE name=? AND project_id IS ? AND status!='gone'", (row["name"], row["project_id"])).fetchone():
                raise ValueError(f"There is a new tool called {row['name']} by now. Remove that one first.")
            c.execute("UPDATE tool_cards SET status='kept', updated_at=? WHERE id=?", (db.now(), card_id))
    return get(card_id)


def back(card_id: int, version: int | None = None, why: str = "", who: str = "user") -> str:
    """An older version counts again. Without a version: the one before. Nothing before it: the card goes."""
    card = get(card_id)
    if not card:
        raise ValueError("There is no such card.")
    rows = versions(card_id)
    target = next((v for v in rows if v["version"] == version), None) if version else next((v for v in rows if v["version"] < card["version"]), None)
    with db.conn() as c:
        c.execute("UPDATE tool_card_versions SET status='taken back', why=why || ? WHERE card_id=? AND version=?",
                  (f" [taken back by {who}{': ' + why if why else ''}]", card_id, card["version"]))
        if not target:
            c.execute("UPDATE tool_cards SET status='gone', updated_at=? WHERE id=?", (db.now(), card_id))
            return f"{card['name']}: the change is gone."
        c.execute("UPDATE tool_cards SET card=?, version=?, status='kept', good=0, bad=0, updated_at=? WHERE id=?",
                  (json.dumps(target["card"], ensure_ascii=False), target["version"], db.now(), card_id))
    return f"{card['name']} is back at version {target['version']}."


def remove(card_id: int) -> None:
    with db.conn() as c:
        c.execute("UPDATE tool_cards SET status='gone', updated_at=? WHERE id=?", (db.now(), card_id))


# ---------- what a card does ----------

def merged(name: str, project_id=None) -> dict:
    """Everywhere + this project, as one card."""
    out: dict = {"rules": [], "examples": [], "fixes": [], "with": {}, "limits": {}}
    for row in find(name, project_id):
        card = row["card"]
        for key in LISTS:
            out[key] += [dict(x, card=row["id"]) if isinstance(x, dict) else x for x in card.get(key) or []]
        out["with"] |= card.get("with") or {}
        out["limits"] |= card.get("limits") or {}
    return out


def describe(specs: list[dict], project_id) -> list[dict]:
    """The tool list with what the cards say. A changed card reaches the list with a new chat or a cut (see api_agent)."""
    out = []
    for spec in specs:
        card = merged(spec["function"]["name"], project_id)
        said = " Rules: " + " | ".join(card["rules"][-RULES:]) if card["rules"] else ""
        said += " Worked before: " + " | ".join(card["examples"][-3:]) if card["examples"] else ""
        if card["limits"]:
            said += " Limits: " + ", ".join(f"{k} at most {v} characters" for k, v in card["limits"].items())
        if said and said.strip() not in spec["function"]["description"]:
            spec = dict(spec, function=dict(spec["function"], description=spec["function"]["description"] + said))
        out.append(spec)
    return out


def pattern(text: str) -> re.Pattern:
    """"| head -{n}" -> a pattern. {n} = a number, {x} = anything (as little as possible)."""
    out, used = "", set()
    for part in re.split(r"(\{[a-z]\}|\s+)", text.strip()):
        if re.fullmatch(r"\{[a-z]\}", part):
            name = part[1]
            out += f"(?P={name})" if name in used else f"(?P<{name}>" + (r"\d+" if name == "n" else ".+?") + ")"
            used.add(name)
        else:
            out += r"\s+" if part.isspace() else re.escape(part)
    end = r"(?=[\s;&|)]|$)" if re.search(r"(?:\w|\})$", text.strip()) else ""
    return re.compile(out + end, re.I)


def fix(command: str, fixes: list[dict]) -> tuple[str, list[dict], dict]:
    """(the command as it will run, the fixes used, {"first": n} or {"last": n} = which lines of the answer to keep)."""
    used, keep = [], {}
    for one in fixes:
        try:
            found = pattern(str(one.get("find") or "\0")).search(command)
        except re.error:
            continue
        if not found:
            continue

        def fill(text: str, found=found) -> str:
            return re.sub(r"\{([a-z])\}", lambda m: (found.groupdict().get(m[1]) or ""), str(text or ""))

        new = " ".join((command[:found.start()] + fill(one.get("put")) + command[found.end():]).split(" ")).rstrip()
        for which in ("first", "last"):
            count = fill(one.get(f"keep_{which}"))
            if count.isdigit() and int(count):
                keep[which] = int(count)
        if new != command or keep:
            command = new
            used.append(one)
    return command, used, keep


def texts(name: str, args: dict) -> list[str]:
    """What an automatic fix works on: the command, or every text a tool of an MCP server gets."""
    return [v for v in args.values() if isinstance(v, str)] if "__" in name else [str(args.get("command") or "")]


def cut(text: str, keep: dict) -> str:
    lines = text.split("\n")
    if keep.get("first") and len(lines) > keep["first"]:
        return "\n".join(lines[:keep["first"]]) + f"\n[first {keep['first']} of {len(lines)} lines]"
    if keep.get("last") and len(lines) > keep["last"]:
        return f"[last {keep['last']} of {len(lines)} lines]\n" + "\n".join(lines[-keep["last"]:])
    return text


# ---------- how often it works ----------

def note_call(name: str, args: dict, ok: bool, error: str, project_id, chat: str) -> list[str]:
    """Writes the call down. Cards on trial are kept or taken back. Returns what the model should know about that."""
    said = []
    with db.conn() as c:
        c.execute("INSERT INTO tool_calls (tool, project_id, chat, args, ok, error, created_at) VALUES (?,?,?,?,?,?,?)",
                  (name, project_id, chat, json.dumps(args, ensure_ascii=False)[:4000], int(ok), "" if ok else error[:1500], db.now()))
        c.execute("DELETE FROM tool_calls WHERE id < (SELECT MAX(id) FROM tool_calls) - ?", (MOST_CALLS,))
        for row in c.execute("SELECT * FROM tool_cards WHERE name=? AND status='trial'", (name,)).fetchall():
            if row["project_id"] in (None, project_id):
                c.execute(f"UPDATE tool_cards SET {'good=good+1' if ok else 'bad=bad+1'} WHERE id=?", (row["id"],))
    for row in find(name, project_id):
        if row["status"] != "trial":
            continue
        share = row["bad"] / max(row["good"] + row["bad"], 1)
        if row["bad"] >= BAD and share > row["rate"] + 0.2:
            said.append(f"The last change to {name} made it fail more often ({row['bad']} of {row['good'] + row['bad']}), so the app took it back: "
                        + back(row["id"], why="failed more often than before", who="the app"))
        elif row["good"] >= GOOD:
            with db.conn() as c:
                c.execute("UPDATE tool_cards SET status='kept' WHERE id=?", (row["id"],))
                c.execute("UPDATE tool_card_versions SET status='kept' WHERE card_id=? AND version=?", (row["id"], row["version"]))
    return said


def worked(name: str, limit: int = 60) -> list[dict]:
    with db.conn() as c:
        rows = c.execute("SELECT args FROM tool_calls WHERE tool=? AND ok=1 ORDER BY id DESC LIMIT ?", (name, limit)).fetchall()
    out = []
    for r in rows:
        try:
            out.append(json.loads(r["args"]))
        except ValueError:
            continue
    return out


# ---------- changing a card ----------

def add(name: str, kind: str, value, why: str, project_id=None, who: str = "agent") -> str:
    """One rule, example, limit, setting or fix. Checked first; nothing is run here."""
    old = next(iter(find(name, project_id, exact=True)), None)
    card = json.loads(json.dumps(old["card"])) if old else {}
    if kind in ("rule", "example"):
        text = " ".join(str(value).split())[:400]
        if len(text) < 6:
            raise ValueError("Say the rule in a short sentence.")
        have = merged(name, project_id)[kind + "s"]
        if any(x == text or alike.covers(alike.parts(x), alike.parts(text)) for x in have):
            return f"The card of {name} already says that."
        card.setdefault(kind + "s", []).append(text)
        what = f"{kind}: {text}"
    elif kind == "fix":
        one = {k: str(value.get(k) or "") for k in ("find", "put", "keep_first", "keep_last")}
        if len(re.sub(r"\{[a-z]\}|\s", "", one["find"])) < 2:
            raise ValueError("find is too short: it would change commands it should leave alone.")
        if any(x.get("find") == one["find"] and x.get("put") == one["put"] for x in merged(name, project_id)["fixes"]):
            return "That automatic fix is there already."
        touched = [t for a in worked(name) for t in texts(name, a) if fix(t, [one])[1]]
        if touched:
            raise ValueError(f"Not added: it would also change a command that worked: {touched[0][:200]}")
        card.setdefault("fixes", []).append(one)
        what = f"automatic fix: {one['find']} -> {one['put'] or '(left out)'}" + "".join(f", keep the {w} {one['keep_' + w]} lines" for w in ("first", "last") if one["keep_" + w])
    elif kind == "setting":
        part, text = str(value.get("name") or "").strip(), str(value.get("value") or "").strip()
        if "__" in name and not (part == "seconds" and re.fullmatch(r"\d{1,5}(\.\d+)?", text)):
            raise ValueError("For a tool of an MCP server only seconds (its time limit, a number) can be set here. PATH, variables and the folder belong to its server: "
                             "the user sets them on the Tools page, MCP.")
        use = card.setdefault("with", {})
        if part in ("seconds", "cwd"):
            use[part] = text
        elif part.upper() == "PATH":
            use["path"] = list(dict.fromkeys([*(use.get("path") or []), text]))
        elif re.fullmatch(r"[A-Za-z_]\w*", part):
            use.setdefault("env", {})[part] = text
        else:
            raise ValueError("name is seconds, cwd, PATH or the name of an environment variable.")
        what = f"run with {part} = {text}"
    elif kind == "limit":
        card.setdefault("limits", {})[str(value.get("name"))] = int(value.get("value"))
        what = f"limit: {value.get('name')} at most {value.get('value')} characters"
    else:
        raise ValueError(f"{kind} cannot be added like this.")
    saved = save(name, old["kind"] if old else "built in", card, what, why, who, project_id)
    return f"{name}, version {saved['version']} (on trial): {what}."


def check_limits(name: str, args: dict, project_id) -> None:
    """Known before the call, so it is not sent in vain."""
    for part, most in merged(name, project_id)["limits"].items():
        if len(str(args.get(part) or "")) > int(most):
            raise ValueError(f"{part} has {len(str(args[part]))} characters; at most {most}. Shorten it and send it again.")


def edit(card_id: int, card: dict) -> dict:
    """The user changed the card on the Tools page."""
    old = get(card_id)
    if not old:
        raise ValueError("There is no such card.")
    if not isinstance(card, dict):
        raise ValueError("That is not a card.")
    return save(old["name"], old["kind"], card, "changed by hand", "", "user", old["project_id"], "kept")
