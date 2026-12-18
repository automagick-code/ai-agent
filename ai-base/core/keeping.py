"""What may be kept, and for how long. Plain code, so it does not depend on how well the model judges.

Learned from this app's own database (12-16) and from a study of memory that models rewrite themselves (arXiv 2605.12978: rewriting
in place did worst, keeping the originals and adding did best): a saved text is not overwritten by a poorer one, results of one job
are not facts for every job, what nobody saw is not saved, and what the user said is the user's."""
from __future__ import annotations

import re
from pathlib import Path

from . import alike

FACTS = ("project_fact", "decision", "dependency", "command", "test_result", "error", "next_step", "file_reference", "important_file")
_RESULT = re.compile(
    r"\b(?:all|every|\d+)\s+(?:of\s+\d+\s+)?(?:\w+\s+)?tests?\s+(?:pass|fail|are green|ran|were)|\btests?:?\s+(?:all\s+)?(?:pass(?:ed)?|fail(?:ed)?)\b"
    r"|\bran\s+\d+\s+tests?\b|\bmemor(?:y|ies)\s+#\d+[^.]{0,40}\b(?:updated|dropped|saved|created|changed)|\b(?:session|task|step|subtask)s?\s+#?\d+\s+(?:is\s+|are\s+)?(?:done|complete|finished)"
    r"|\b(?:was|were|has been|have been|is now)\s+(?:successfully\s+)?(?:created|deleted|restored|verified|completed|dropped|confirmed)\b|\bfiles? read (?:on )?20\d\d-"
    r"|^\s*(?:successfully|finished|completed|done:|verified)\b|\bsaved to (?:docs|memory)|\bno (?:code )?changes (?:were )?made", re.I)
_OWN = re.compile(r"\bop\s*=\s*\w+|\b(?:undo|delete|memory|program|recipe[- ]maker|finish_task|split_task|make_tasks|use_project|run_command|edit_file|write_file"
                  r"|read_file|search_files|find_files|query_database)\b`?\s+(?:tool|op\b|sends|records|restores|returns|requires|needs)|\btool make\b", re.I)


def yours(row: dict) -> bool:
    """Said by the user, or a wish or rule of the user's: never thrown away or replaced by the app's own questions."""
    return str(row.get("source") or "").lower().startswith("user") or row.get("kind") in ("preference", "constraint")


def result(text: str) -> bool:
    """Says how one job went, not how things are."""
    return bool(_RESULT.search(str(text)))


def own_tools(text: str) -> bool:
    """About how the app's own tools work: that stands in their descriptions and cards."""
    return bool(_OWN.search(str(text)))


def level(kind: str, keep: str, text: str, root: str = "", name: str = "") -> tuple[str, str]:
    """(how long it may be kept, a remark for the model). Only for what the model saves while it works in a project."""
    if keep not in ("project", "always"):
        return keep, ""
    if result(text):
        return "goal", " Kept for this job only: it says how this job went."
    if keep == "always":
        low = str(text).lower().replace("\\", "/")
        here = [x for x in (str(root).lower().replace("\\", "/"), Path(str(root).replace("\\", "/")).name.lower(), str(name).lower()) if len(x) > 3]
        if kind in FACTS or any(x in low for x in here):
            return "project", " Kept for this project, not for every project."
    return keep, ""


def unseen(text: str, seen: str) -> list[str]:
    """The exact things in text (paths, file names, code names, longer numbers) that stand nowhere in what was really seen."""
    have = str(seen).lower().replace("\\\\", "/").replace("\\", "/")
    out = []
    low = str(text).lower().replace("\\", "/")
    for x in sorted(alike.parts(text)[1], key=lambda x: (low.find(x), x)):          # in the order of the text
        if x == "not" or re.fullmatch(r"\d{1,2}|\d+(?:st|nd|rd|th|%|k|mb|gb|s)", x):
            continue
        parts = [p for p in x.split("/") if p]
        last = "/".join(parts[-2:]) if len(parts) > 2 else parts[-1] if parts else x       # of a long path its last folder must be right too
        if x not in have and (len(last) < 3 or last not in have):
            out.append(x)
    return out


def poorer(old: str, new: str) -> list[str]:
    """What the new text leaves out of the old one, when that is a lot. Then it should be a second memory, not a replacement."""
    before, after = alike.parts(old), alike.parts(new)
    gone = (before[0] | before[1]) - after[0] - after[1]
    return sorted(gone) if len(gone) >= 4 and len(gone) >= 0.25 * len(before[0] | before[1]) else []
