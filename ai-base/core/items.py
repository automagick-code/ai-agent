"""The data item: what the model saves, updates and drops with its `memory` tool."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from agent_memory import db, memory, tasks

from . import alike, grounded, keeping, meaning, memo, projects, recall, today

KIND = {"note": "file_reference", "fact": "project_fact", "tool": "tool_fact", "lesson": "lesson",
        "preference": "preference", "rule": "constraint", "command": "command", "error": "error",
        "decision": "decision", "dependency": "dependency", "test": "test_result", "next": "next_step",
        "important": "important_file"}
NAME = {v: k for k, v in KIND.items()}
KEEPS = ("task", "parent", "goal", "project", "always")
SURE = {"high": 0.95, "medium": 0.7, "low": 0.4}


def _words(value) -> str:
    if isinstance(value, str):
        value = value.replace(",", " ").split()
    return " ".join(str(w).strip() for w in value or [] if str(w).strip())[:200]


def _place(keep: str, goal_id) -> tuple[str, dict]:
    """(scope, ids) for how long an item is kept. Without a task list, short ones go to the project."""
    active = tasks.get_active(goal_id) if goal_id else None
    if keep in ("task", "parent") and active:
        task_id = active["id"] if keep == "task" else active["parent_id"]
        if task_id:
            return "task", {"task_id": task_id, "goal_id": goal_id}
        return "goal", {"goal_id": goal_id}
    if keep in ("task", "parent", "goal") and goal_id:
        return "goal", {"goal_id": goal_id}
    return ("global" if keep == "always" else "project"), {}


def _number(value) -> int | None:
    text = str(value or "").lstrip("#")
    return int(text) if text.isdigit() and int(text) else None


def _live(value) -> dict | None:
    """The saved item with this number, if it is still in use."""
    number = _number(value)
    row = memory.memory_get(number) if number else None
    return row if row and row["status"] == "active" else None


def _details(number: int, args: dict) -> None:
    """How sure, the proof, how long it holds, and what it disagrees with."""
    sets: dict = {}
    sure = str(args.get("sure") or "").lower()
    if sure in SURE:
        sets["confidence"] = SURE[sure]
    if args.get("evidence"):
        sets["evidence"] = str(args["evidence"])[:300]
    if str(args.get("days") or "").isdigit() and int(args["days"]):
        until = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=min(int(args["days"]), 3650))
        sets["expires_at"] = until.strftime("%Y-%m-%dT%H:%M:%SZ")
    other = _live(args.get("clashes"))
    if other and other["id"] != number:
        sets["clashes"] = other["id"]
    if sets:
        with db.conn() as c:
            c.execute(f"UPDATE memories SET {', '.join(k + '=?' for k in sets)} WHERE id=?", [*sets.values(), number])


def _replace(number: int, args: dict, keep: str) -> str:
    """The new item takes over from an older one, except when it only holds for this task."""
    old = _live(args.get("replaces"))
    if not old or old["id"] == number:
        return ""
    if keep == "task" and old["scope"] != "task":
        return f" For this task only; #{old['id']} stays for later."
    with db.conn() as c:
        c.execute("UPDATE memories SET status='superseded', updated_at=? WHERE id=?", (db.now(), old["id"]))
        c.execute("UPDATE memories SET supersedes=? WHERE id=?", (old["id"], number))
    return f" It replaces #{old['id']}."


_WIDE = {"task": 0, "goal": 1, "project": 2, "global": 3}


def _ids_above(goal_id) -> list[int]:
    """The current task and the tasks above it."""
    ids, task = [], tasks.get_active(goal_id) if goal_id else None
    while task:
        ids.append(task["id"])
        task = tasks.get_task(task["parent_id"]) if task["parent_id"] else None
    return ids


def _close(text: str, project: int, goal_id, skip=()) -> tuple[dict | None, list[dict]]:
    """Compared with everything that can be seen from here, whatever its type and however long it is kept:
    (one that already says all of this, those about the same thing, closest first)."""
    bucket, above, new = memo.bucket(), _ids_above(goal_id), alike.parts(text)
    with db.conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM memories WHERE status='active' ORDER BY id DESC")]
    near = []
    rows = [r for r in rows if r["id"] not in skip and recall._seen(r, bucket, project, goal_id, above, False)]
    alike_in_meaning = meaning.closeness(text, rows, question=False)
    for r in rows:
        old = alike.parts(r["value"])
        if " ".join(r["value"].split()).lower() == " ".join(text.split()).lower() or alike.covers(old, new):
            return r, []
        deep = alike_in_meaning.get(r["id"], 0)
        near.append((max(alike.close(old, new), deep if deep >= meaning.NEAR else 0), r["id"], r))
    return None, [r for score, _i, r in sorted(near, key=lambda x: x[:2], reverse=True) if score][:3]


VERDICT = {"type": "object", "required": ["verdict", "id"], "properties": {
    "verdict": {"type": "string", "enum": ["same", "newer", "different", "disagree"]}, "id": {"type": "integer"}}}


def decider(ask):
    """For saves the app makes itself: the model settles what a close match means. No answer = keep both."""
    def decide(text: str, near: list[dict]) -> tuple[str, int]:
        try:
            said = ask("About to save this memory:\n" + text + "\n\nAlready saved:\n" + "\n".join(line(r) for r in near)
                       + "\n\nverdict: same = a saved one already says it (nothing new). newer = it replaces or completes a saved "
                       "one. disagree = they cannot both be true and you cannot tell which is. different = both are worth "
                       "keeping. id: the # of that saved one, or 0.", VERDICT)
            number = int(said.get("id") or 0)
            if said.get("verdict") in ("same", "newer", "disagree") and number in {r["id"] for r in near}:
                return said["verdict"], number
        except Exception:                 # a question that fails must not lose what was to be saved
            pass
        return "different", 0
    return decide


def keep_both(text: str, near: list[dict]) -> tuple[str, int]:
    """For what the user typed: only a true copy is left out."""
    return "different", 0


def _numbers(text: str) -> list[int]:
    """"32", "#32", "#32 and #40", "memory 32": the items asked for by number."""
    if re.fullmatch(r"\s*#?\d+\s*", text):
        return [int(text.strip().lstrip("#"))]
    found = re.findall(r"#(\d+)|\b(?:memory|memories|item|number|id)\s+(\d+)", text, re.IGNORECASE)
    return list(dict.fromkeys(int(a or b) for a, b in found))


def _whose(row: dict) -> str:
    project = projects.get(row["project_id"])
    return f"project {project['name']}" if project else "no project"


def _by_number(number: int) -> str:
    row = memory.memory_get(number)
    if not row:
        return f"There is no #{number}."
    if row["status"] == "active":
        where = "every project" if row["scope"] == "global" else f"{_whose(row)}, kept for: {row['scope']}"
        return f"{line(row)}\n   [{where}]"
    with db.conn() as c:
        after = c.execute("SELECT id FROM memories WHERE supersedes=?", (number,)).fetchone()
    return f"{line(row)}\n   [NOT in use: {row['status']}" + (f", replaced by #{after['id']}" if after else "") + "]"


def _search(project: int, goal_id, query: str, number=None) -> str:
    wanted = ([number] if number else []) + [n for n in _numbers(query) if n != number]
    if not query and not wanted:
        raise ValueError("Give the words to look for in text, or a number like #32.")
    out = [_by_number(n) for n in wanted[:10]]
    words = re.sub(r"#?\b\d+\b", " ", query) if wanted else query
    bucket, rows, others = memo.bucket(), [], []
    if recall.terms(words) and not (wanted and len(recall.terms(words)) < 2):
        rows = recall.search(bucket, words, project, goal_id, _ids_above(goal_id), wide=True, limit=15, chars=6000)
        others = recall.search(bucket, words, project, limit=5, chars=2500, others=True)
    sent([r["id"] for r in rows + others] + wanted)
    out += [line(r) for r in rows]
    if others:
        out += ["From other projects (may not apply here):"] + [f"{line(r)} [{_whose(r)}]" for r in others]
    return "\n".join(out) or "Nothing saved about that."


def apply(base: Path, args: dict, goal_id=None, decide=None) -> str:
    """One call of the memory tool, and the only way anything is saved. Text is never rejected for length.
    decide: settles a close match when there is nobody to ask again (see decider and keep_both)."""
    project = memo.open_db(base)
    mine = projects.of_goal(goal_id)     # what is saved during a job belongs to the job's project
    project = mine["id"] if mine else project
    action = str(args.get("op") or "add").lower()
    text = str(args.get("text") or "").strip()
    if action == "search":
        return _search(project, goal_id, text, _number(args.get("id")))
    old = None
    if action in ("update", "drop"):
        old = _live(args.get("id"))
        if not old:
            number = str(args.get("id") or "").lstrip("#")
            raise ValueError(f"There is no saved item #{number}. Use the number shown in front of the item.")
    if action == "drop":
        memory.memory_archive(old["id"])
        return f"Dropped #{old['id']}."
    kind_name = str(args.get("type") or (NAME.get(old["kind"]) if old else "note")).lower()
    kind = KIND.get(kind_name, "file_reference")
    tool = str(args.get("tool") or (old or {}).get("tool") or "").strip()
    text = text or (old["value"] if old else "")
    if not text:
        raise ValueError("Give the text to save.")
    remark, by_model = "", bool(mine) and not str(args.get("source") or "").lower().startswith("user")
    if by_model and args.get("keep") in ("project", "always"):
        keep, remark = keeping.level(kind, args["keep"], text, mine.get("root_path") or "", mine["name"])
        args = dict(args, keep=keep)
    if by_model and old and text != old["value"] and args.get("different") is not True:
        lost = keeping.poorer(old["value"], text)
        if lost:
            return (f"NOT changed: the new text would lose what #{old['id']} says now:\n{old['value'][:1500]}\nMissing: {', '.join(lost[:12])}.\n"
                    "If both are true, add the new one as a memory of its own (op add). If you only left it out, send the full text. If the old part is wrong, "
                    "send this again with different true.")
    wide = args.get("keep") in ("project", "always") or (not args.get("keep") and kind not in ("file_reference", "next_step", "test_result", "error"))
    if wide and str(args.get("source") or "") != "user" and args.get("different") is not True and not (old and text == old["value"]):
        bad = [x for x in grounded.invented(text, (mine or {}).get("root_path")) if not (old and x in old["value"])]
        if bad:
            return ("NOT saved: this names files that do not exist here: " + ", ".join(bad) + ". Never write a path or name you did not see. Look it up "
                    "(find_files) and send it again, or send it with different true if it is meant like that.")
    if kind == "tool_fact" and tool and not text.startswith(tool + ":"):
        text = f"{tool}: {text}"
    keywords = _words(args.get("keywords")) or (old or {}).get("keywords") or ""
    source = str(args.get("source") or (old or {}).get("source") or "model")[:200]
    if old:
        if text != old["value"]:
            with db.conn() as c:      # keep the old wording as a replaced copy; the number stays the same
                c.execute("INSERT INTO memories (kind, key, value, scope, project_id, goal_id, task_id, source, "
                          "keywords, tool, confidence, evidence, status, created_at, updated_at) SELECT kind, key, "
                          "value, scope, project_id, goal_id, task_id, source, keywords, tool, confidence, evidence, "
                          "'superseded', created_at, ? FROM memories WHERE id=?", (db.now(), old["id"]))
        with db.conn() as c:
            c.execute("UPDATE memories SET kind=?, key=?, value=?, source=?, keywords=?, tool=?, updated_at=? "
                      "WHERE id=?", (kind, text[:200], text, source, keywords, tool, db.now(), old["id"]))
            if args.get("keep") in KEEPS:
                scope, ids = _place(args["keep"], goal_id)
                c.execute("UPDATE memories SET scope=?, goal_id=?, task_id=?, project_id=? WHERE id=?",
                          (scope, ids.get("goal_id"), ids.get("task_id"), project if mine else old["project_id"], old["id"]))
        _details(old["id"], args)
        copy = _close(text, project, goal_id, (old["id"],))[0] if text != old["value"] else None
        return (f"Updated #{old['id']}." + _replace(old["id"], args, str(args.get("keep") or old["scope"])) + _lost(old["value"], text)
                + (f" #{copy['id']} already says the same: drop one of them." if copy else "") + remark + _early(text, source, old["id"]))
    default = ("task" if kind in ("file_reference", "next_step", "test_result", "error")
               else "always" if kind in ("preference", "constraint") else "project")
    keep = args.get("keep") if args.get("keep") in KEEPS else default
    if by_model and not args.get("keep"):
        keep, remark = keeping.level(kind, keep, text, mine.get("root_path") or "", mine["name"])
    scope, ids = _place(keep, goal_id)
    same, near = _close(text, project, goal_id)
    if same:
        return _again(same, args, scope, ids, project)
    settled = args.get("replaces") or args.get("clashes") or args.get("different") is True
    if near and not settled and scope != "task":
        if decide is None:
            return ("NOT saved yet. Already there about the same thing:\n" + "\n".join(line(r) for r in near)
                    + "\nIf one of these says it: you are done. If yours is newer or more complete: op update with its id and the "
                    "full text. If both are worth keeping: send this again with different true. If they disagree and you "
                    "cannot tell which is right: send it again with clashes.")
        verdict, number = decide(text, near)
        chosen = next((r for r in near if r["id"] == number), None)
        if verdict == "same" and chosen:
            return _again(chosen, args, scope, ids, project)
        if verdict == "newer" and chosen and not keeping.yours(chosen) and not keeping.poorer(chosen["value"], text):
            return apply(base, dict(args, op="update", id=number, keep=args.get("keep") if _WIDE[scope] > _WIDE.get(chosen["scope"], 2)
                                    else None), goal_id)
        if verdict == "disagree" and chosen:
            args = dict(args, clashes=number)
    sure = 0.95 if kind in ("preference", "constraint") else 0.8
    saved = memory.memory_write(kind, text[:200], text, scope=scope, project_id=project, confidence=sure, **ids)
    with db.conn() as c:
        c.execute("UPDATE memories SET keywords=?, tool=?, source=? WHERE id=?", (keywords, tool, source, saved["id"]))
    _details(saved["id"], args)
    return f"Saved as #{saved['id']}." + remark + _replace(saved["id"], args, keep) + _early(text, source, saved["id"])


def _again(same: dict, args: dict, scope: str, ids: dict, project: int) -> str:
    """Said twice: surer, not saved twice, no longer temporary unless said, and kept as long as the longer of the two."""
    wider = args.get("keep") in KEEPS and _WIDE[scope] > _WIDE.get(same["scope"], 2)
    with db.conn() as c:
        c.execute("UPDATE memories SET confidence=MIN(1.0, confidence+0.1), updated_at=?, expires_at="
                  "CASE WHEN ? THEN expires_at ELSE NULL END WHERE id=?", (db.now(), bool(args.get("days")), same["id"]))
        if wider:
            c.execute("UPDATE memories SET scope=?, goal_id=?, task_id=?, project_id=? WHERE id=?",
                      (scope, ids.get("goal_id"), ids.get("task_id"), project, same["id"]))
    return f"Already saved as #{same['id']}." + (f" Now kept for: {args['keep']}." if wider else "")


def _lost(old: str, new: str) -> str:
    """After an update: was something dropped that the model may not have meant to drop?"""
    before, after = alike.parts(old), alike.parts(new)
    gone = (before[0] | before[1]) - after[0] - after[1]
    if len(gone) < 4:
        return ""
    return (f"\nIt used to say: {old[:2000]}\nIf part of that is still true and is missing now, update it again with the "
            "full text.")


def _early(text: str, source: str, number: int) -> str:
    day = today.ahead(f"{text} {source}")
    return (f" Check the date: {day} has not come yet, today is {today.now():%Y-%m-%d}. If you meant today, update #{number} "
            "(the day of saving is kept by itself, so you can leave it out).") if day else ""


def copies(rows: list[dict]) -> dict:
    """number -> the item that already says all of it. Of two equal ones the one kept for longer stays, then the older."""
    ranked = sorted(rows, key=lambda r: (-_WIDE.get(r["scope"], 2), r["id"]))
    parts, out = {r["id"]: alike.parts(r["value"]) for r in rows}, {}
    for i, a in enumerate(ranked):
        for b in ranked[i + 1:]:
            if a["id"] in out or b["id"] in out or not (a["scope"] == "global" or a["project_id"] == b["project_id"]):
                continue
            if a["scope"] in ("goal", "task") and (a["goal_id"], a["task_id"]) != (b["goal_id"], b["task_id"]):
                continue
            if alike.covers(parts[a["id"]], parts[b["id"]]):
                out[b["id"]] = a["id"]
    return out


def line(row: dict) -> str:
    where = f" ({row['source']})" if row.get("source") and row["source"] not in ("agent", "model") else ""
    if where and str(row["value"]).rstrip().endswith(where.strip()):
        where = ""                      # the text already ends with its source: say it once
    unsure = " (unsure)" if float(row.get("confidence") or 1) < 0.6 else ""
    until = f" (until {row['expires_at'][:10]})" if row.get("expires_at") else ""
    return f"#{row['id']} [{NAME.get(row['kind'], row['kind'])}] {row['value']}{where}{unsure}{until}"


def conflicts(project_id) -> list[str]:
    """Pairs of saved items that disagree, for this project. Gone once either one is dropped."""
    bucket = memo.bucket()
    with db.conn() as c:
        pairs = c.execute("SELECT a.id new, b.id old FROM memories a JOIN memories b ON a.clashes=b.id "
                          "WHERE a.status='active' AND b.status='active'").fetchall()
    out = []
    for pair in pairs:
        new, old = memory.memory_get(pair["new"]), memory.memory_get(pair["old"])
        if memo.visible(new, bucket, project_id):
            out.append(f"{line(old)}\n  against {line(new)}")
    return out


def sent(ids) -> None:
    """Remember when each item last went to the model (shown on the Memory page)."""
    ids = list(ids)
    if ids:
        with db.conn() as c:
            c.execute(f"UPDATE memories SET last_accessed_at=? WHERE id IN ({','.join('?' * len(ids))})",
                      [db.now(), *ids])


def branch(goal_id) -> list[str]:
    """Items saved for this goal, or for the current task and the tasks above it."""
    ids, task = [], tasks.get_active(goal_id)
    while task:
        ids.append(task["id"])
        task = tasks.get_task(task["parent_id"]) if task["parent_id"] else None
    marks = ",".join("?" * len(ids)) or "NULL"
    with db.conn() as c:
        rows = c.execute("SELECT * FROM memories WHERE status='active' AND ((scope='goal' AND goal_id=?) OR "
                         f"(scope='task' AND task_id IN ({marks}))) ORDER BY id", [goal_id, *ids]).fetchall()
    sent(r["id"] for r in rows)
    return [line(dict(r)) for r in rows]
