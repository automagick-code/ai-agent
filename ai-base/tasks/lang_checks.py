"""ONLY THE CHECKS of the coding loop, with the real model. The jobs of tasks/lang_code.py run through the real loop, but the change does not come from the model: it is the one known to be right. So what goes wrong here is the check.
Each job twice: "right" = the right change is put in, the check must let it through; "almost" = a change that is nearly right comes first, the check must NOT let it through.
Inbox: {"do": "compose", "set": "lang", "part": "checks", "only": [..]}. Quick: no change is thought about."""
from __future__ import annotations

import re
import time
from pathlib import Path

from tasks import lang_code

# nearly right, as a model does it: only one of the two files, the limit forgotten, one off
ALMOST = {
    "first_missing": {"basket.py": [("range(1, len(items))", "range(0, len(items) - 1)")]},
    "last_page": {"pages.py": [("len(items) // size", "len(items) // size + 1")]},
    "bank_format": {"spend.py": [("csv.DictReader(f)]", "csv.DictReader(f, delimiter=\";\")]"), ("float(row[\"amount\"])", "float(row[\"amount\"].replace(\".\", \"\").replace(\",\", \".\"))")]},
    "two_places": {"store.py": [("{amount:.0f}", "{amount:.1f}"), ("int(amount)", "float(amount)")]},
    "misleading": {"load.py": [("r[\"last\"][:7]", "r[\"last\"][:9]")]},
    "big_step": {"office/shipping.py": [("if kg < most:", "if kg - 5 < most:")]},
    "big_feature": {"office/coupons.py": [("\"FRIEND\": 15", "\"FRIEND\": 15, \"WELCOME\": 20")]},
    "pieces_price": {"bakery/order.py": [("    return round(PRICES[item] * count, 2)", "    return round(PRICES[item] * count * (0.95 if count > 10 else 1), 2)")]},
    "tip_page": {"tip.html": [("percent / 10;", "percent / 50;")]},
    "cart_js": {"cart.js": [("  return cart.length;", "  return cart.reduce((all, item) => all + item.price, 0);")]},
}


def form(job, change: dict, question: str) -> dict:
    """The change as the model would write it: whole lines, as they stand in the file."""
    rows = []
    for file, pairs in change.items():
        if isinstance(pairs, str):
            rows.append({"how": "new file", "path": file, "text": pairs})
            continue
        text = job[2][file]
        for old, new in pairs:
            a = text.index(old)
            start, end = text.rfind("\n", 0, a) + 1, text.find("\n", a + len(old.rstrip("\n")))
            end = len(text) if end < 0 else end
            lines, body = text[start:end], old if old in text[start:end] else old.rstrip("\n")
            hit = next((r for r in rows if r.get("file") == file and r["old"] == lines), None)
            if hit:                                   # two places in the same line
                hit["new"] = hit["new"].replace(body, new.rstrip("\n") if body != old else new)
            else:
                rows.append({"how": "replace lines", "file": file, "old": lines, "new": lines.replace(body, new.rstrip("\n") if body != old else new)})
    return {"cause": "this is what was not right", "do": "change", "changes": rows}


def knows(ask, job, almost: dict | None, seen: dict):
    """The real model, but the change is given."""
    def asker(question, shape, *more):
        if "One question: which change makes it right?" not in question and "One question: how does the program look?" not in question:
            seen["asked"] += 1
            return ask(question, shape, *more)
        seen["changes"] += 1
        if any(f.startswith("tests/") for f in job[4]) and seen["changes"] == 1:
            return {"cause": "the test holds the old rule", "do": "the test or check is wrong", "what": "the test still holds the old rule, the program does what the notes say"}
        if almost and not seen["almost"]:
            seen["almost"] = True
            return form(job, almost, question)
        return form(job, job[4], question)
    return asker


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> list[dict]:
    from tasks import lang_try
    rows = []
    for turn in range(1, times + 1):
        for name, job in lang_code.JOBS.items():
            for almost in (None, ALMOST.get(name)) if name in ALMOST else (None,):
                if not job[4] or only and name not in only or stop():
                    continue
                seen, t0 = {"asked": 0, "changes": 0, "almost": False}, time.time()
                place = out / f"{name}-{'almost' if almost else 'right'}{'' if turn == 1 else f'-{turn}'}"
                place.mkdir(parents=True, exist_ok=True)
                row = lang_code.play(app, knows(ask, job, almost, seen), place, (name,), stop, use, 1, True)[0]
                if almost and seen["changes"] == 1 and not row["wrong"].startswith(("BROKE", "stopped")):
                    row.update(ok=False, wrong="TOO WEAK: the nearly right change was let through")
                elif not row["ok"]:
                    row["wrong"] = f"THE RIGHT CHANGE WAS NOT TAKEN: {row['wrong']}" if "ended with" in row["wrong"] else row["wrong"]
                rows.append({**row, "name": place.name, "seconds": round(time.time() - t0), "asked": seen["asked"], "tries": seen["changes"]})
                lang_try.report(out, "Only the checks, real model (the right change is given)", rows)
                good = [r for r in rows if r["ok"]]
                head = (f"\n## Counted\n- right change taken: {sum(r['ok'] for r in rows if r['name'].count('-right'))} of {sum('-right' in r['name'] for r in rows)}, at the first try {sum(r['ok'] and r['tries'] <= 1 for r in rows if '-right' in r['name'])}\n"
                        f"- nearly right change refused, right one taken: {sum(r['ok'] for r in rows if '-almost' in r['name'])} of {sum('-almost' in r['name'] for r in rows)}; let through: {sum('TOO WEAK' in r['wrong'] for r in rows)}\n- seconds for a good one: {sum(r['seconds'] for r in good) / max(1, len(good)):.0f}\n")
                (out / "summary.md").write_text((out / "summary.md").read_text(encoding="utf-8") + head, encoding="utf-8")
    return rows
