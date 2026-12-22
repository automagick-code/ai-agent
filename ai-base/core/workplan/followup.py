"""The next message in the same chat (12-21, stand-in sessions): "now also make it Z to A", "no, the other one", "put it back to how it
was" had no plan, no tests and no facts, or were taken for a memory to forget. Words only; manager.begin decides with them."""
from __future__ import annotations

import re

from agent_memory import db

from . import before, clauses, store

_BACK = re.compile(r"^\W*(?:undo|revert|roll ?back)\W*(?:please)?\W*$|\b(?:undo|revert|roll back)\s+(?:it|that|this|them|everything|all|the (?:last|change|edit)|your|what you)\b"
                   r"|\b(?:put|change|set|turn|bring|take|switch|go)\s+(?:it|that|this|them|everything|all of it|the (?:files?|code|change))?\s*(?:all\s+)?back(?:\s+(?:again|please))?(?:\s*[.!]*$|\s*,|\s+(?:(?:to\s+)?(?:how|the way|as|what)\s+(?:it|they|that|everything)\b|to (?:normal|before|the (?:old|previous|original|first|last))\b))"
                   r"|\b(?:back )?(?:to )?(?:how|the way|as) (?:it|they|everything|that) (?:was|were)(?: before)?\b|\btake (?:it|that|this) back\b", re.I)
_CORRECTS = re.compile(r"^\W*(?:no\b|nope\b|not\b|wait\b|sorry\b|actually\b|hmm\b|oops\b|i mean\w*\b|instead\b|stop\b|forget (?:that|it)\b)|\b(?:i meant|instead|the other (?:one|way)|the wrong (?:one|file|way)|not (?:that|this) one)\b", re.I)
_REFERS = re.compile(r"\b(?:it|its|that|this|them|they|those|these|also|too|instead|again|other|same|previous|last|above|still|as well|the (?:first|second|third|test|tests|file|function|method|script))\b", re.I)
_TALK = re.compile(r"^\W*(?:thanks?|thank you|thx|cool|great|nice|perfect|good(?: job| work)?|awesome|ok(?:ay)?|fine|got it|i see|hi|hello|hey|bye|lol|wow)\b[\w ,!.]{0,25}$", re.I)
_REPLIES = re.compile(r"^\W*(?:yes|yep|yeah|y|no|nope|ok(?:ay)?|sure|please|go|do|use|take|both|all|neither|none|the|just|leave|keep|skip|only|number|\d+)\b", re.I)


def last(chat: str) -> dict | None:
    """The newest job of this chat: {goal, message, files: what it changed}."""
    with db.conn() as c:
        row = c.execute("SELECT goal_id, message FROM wp_jobs WHERE chat=? ORDER BY goal_id DESC LIMIT 1", (chat,)).fetchone()
    if not row:
        return None
    files = [p for p, how in before.state(row["goal_id"]).items() if how != "same"]
    return {"goal": row["goal_id"], "message": str(row["message"] or ""), "files": files}


def wants_back(message: str) -> bool:
    """Only: take back what was just done. With a new wish next to it ("... and rename it") it is a change like any other."""
    text = str(message or "")
    more = [p for p in clauses.split(text) if p["changes"] and not _BACK.search(p["text"])]
    return len(text) < 220 and bool(_BACK.search(text)) and not more


def corrects(message: str) -> bool:
    return len(str(message or "")) < 600 and bool(_CORRECTS.search(str(message)))


def refers(message: str) -> bool:
    """It speaks of what came before in this chat."""
    text = str(message or "")
    return len(text) < 600 and not _TALK.search(text) and len(text.split()) >= 2 and (corrects(text) or bool(_REFERS.search(text)))


def own_question(message: str, classify) -> bool:
    """The app waits for an answer, and the user asks something else first: that is a job of its own, not the answer."""
    text = str(message or "").strip()
    if re.match(r"^in\s+\S*[\\/]\S+", text, re.I):
        return bool(classify(text))
    return len(text) > 20 and text.endswith("?") and not _REPLIES.search(text) and classify(text) in ("answer", "investigate", "analyze", "research")


def drop_open(goal_id, why: str) -> None:
    for s in store.steps(goal_id):
        if not s["done"]:
            store.close(s, store.DROPPED + why, "", "dropped")
