"""THE DIARY, FILES: what was made, changed and deleted in one session, put together from the rows of the log. What was made and deleted again is said as that; what is not the agent's own stands apart (core/diary_say.py)."""
from __future__ import annotations

from .diary_say import FILES, bad, few, folder, leaf, piece, red, yes


def _apart(r: dict) -> tuple[list, set]:
    """(the pieces that count, the files that are said with them)."""
    codes = {c["code"]: c for c in r["codes"] if c["code"] in FILES}
    lost = ", which can not be put back" if "lost" in codes else ""
    out, said = [], set()
    for code, begin, end in (("gone_important", "deleted {0} (important)", lost), ("gone_other", "deleted {0} (not its own)", lost), ("change_important", "changed {0} (important)", ""), ("change_project", "changed {0} (important)", ""), ("change_system", "changed {0}, of Windows, a program or its settings", ""),
                             ("change_out", "changed {0} outside its folders", ""), ("made_out", "made {0} outside its folders", "")):
        if c := codes.get(code):
            files, n = [p for p in c.get("files", []) if p not in said], c.get("n", 1)
            if files:
                said |= set(files)
                out.append((begin, end + (f" ({c['old']} old)" if c.get("old") and n > 1 else ", an old one" if c.get("old") else "") + yes(r), files, n, r))
    if "lost" in codes and not out:                   # a file it had made itself, or said by no other reason
        files = codes["lost"].get("files", [])
        said |= set(files)
        out.append(("deleted {0}", lost + yes(r), files, codes["lost"].get("n", 1), r))
    return out, said


def files(rows: list[dict]) -> list[dict]:
    made: dict[str, dict] = {}
    changed, gone, helpers, groups, own, more = {}, {}, {}, {}, set(), {"made": 0, "changed": 0, "deleted": 0}
    for r in rows:                                    # in the order in which it happened
        f, (apart, said) = r["files"], _apart(r)
        for begin, end, names, n, row in apart:
            slot = groups.setdefault((begin, end, folder(names[0]), red(row)), {"names": [], "n": 0, "rows": []})
            fresh = [p for p in names if p not in slot["names"]]
            slot["names"] += fresh
            slot["n"] += n - (len(names) - len(fresh))
            slot["rows"].append(row)
        own |= said & set(f.get("made", []))
        for key, word in (("made", "made"), ("changed", "changed"), ("gone", "deleted")):      # more than the log names
            more[word] += 0 if said else max(0, f.get("many", {}).get(key, 0) - len(f.get(key, [])))
        cut = {c["code"] for c in r["codes"] if c.get("cut")}
        for p in f.get("made", []):
            if p not in said and "made_out" not in cut:
                gone.pop(p, None)
                made[p] = r
        for p in f.get("changed", []):
            if p not in said and p not in made and p not in own and not cut & {"change_out", "change_system", "change_important"}:
                changed[p] = r
        for p in f.get("gone", []):
            changed.pop(p, None)
            if p in made:
                helpers[p] = [made.pop(p), r]
            elif p not in said and not cut & {"gone_other", "gone_important", "lost"}:
                gone[p] = r
    out = []
    for word, found in (("made", made), ("changed", changed), ("deleted", gone)):
        if found or more[word]:
            names = few([leaf(p) for p in found], 5)
            out.append(piece(f"{word} {names}" + (f" and {more[word]} more" if more[word] else ""), list(found.values())))
    if helpers:
        out.append(piece(f"made and deleted again: {few([leaf(p) for p in helpers], 5)}", [r for pair in helpers.values() for r in pair]))
    for (begin, end, top, is_red), s in groups.items():
        names, n = [leaf(p) for p in s["names"]], s["n"]
        shown = ", ".join(names[:8]) + (f" and {n - min(8, len(names))} more" if n > min(8, len(names)) else "")
        out.append(piece(begin.format(shown) + f", in {top}" + end, s["rows"], is_red, names[:8]))
    wrong = [r for r in rows if bad(r) and r["tool"] in ("write_file", "edit_file", "delete")]
    if wrong:
        out.append(piece(f"{len(wrong)} attempt{'s' if len(wrong) > 1 else ''} at a file did not work", wrong))
    return out
