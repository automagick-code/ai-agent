"""What a plan is made of: the kinds of jobs with their question lists, the record (plain data, in job.d["plans"]), the checks of the app, and the texts: what the model sees of it, and what he sees of it.
The app always knows where it is: the record is saved after every step, and every question shows only the goal, the short ticked list, the one thing in front, and what is known that matters for it."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import finders, peek, places, tools
from .ask import N, l, o, one

HOWS = {"do": "one action with one tool: a command, a file written, changed, copied, moved, deleted", "code": "a program or script is written, changed or mended, with everything that belongs to it: one step for the whole change",
        "find out": "something that stands nowhere above must be looked up, because he wants to know it or a later step needs it", "ask": "only he can say it. what = the question to him", "output": "he gets a text to read: an answer, a summary, an advice out of what was found",
        "plan": "too big for one action: it gets a plan of its own"}
RISKS = ("no", "costs money", "can not be undone")
WHERE = {"files": ["files"], "this computer": ["pc"], "web": ["web"]}
LEVELS, ALL_STEPS = 3, 80                             # plans inside plans; steps of all plans of one job together
HIS = ("money", "privacy", "risk", "taste")           # what is his choice, the weightiest first

# steps = most steps in one answer, questions = most that are looked up, more = how often it is asked at the end whether something is missing
KINDS = {
    "small fix": {"about": "something in a program or script that is there does not work as it should", "steps": 4, "questions": 3, "more": 2, "large": False},
    "small feature": {"about": "one thing is added to or changed in a program that is there, or one small script is written", "steps": 5, "questions": 3, "more": 2, "large": False},
    "large program": {"about": "a new program of several parts, or a big change of one", "steps": 12, "questions": 8, "more": 3, "large": True},
    "large project": {"about": "more than one program: something is set up, compared, chosen and built, and much must be looked into first", "steps": 12, "questions": 10, "more": 3, "large": True},
    "everyday job": {"about": "everything else: files, texts, lists, settings, one program to get or to use", "steps": 8, "questions": 2, "more": 2, "large": False},
}
# (question, where, each: the answer names several ways, and each of them is looked into). {goal} = what he wants
LISTS = {
    "large project": [("What do people normally use for this: {goal}? Which ways are there?", "web", True), ("What does this computer have that matters for this: system, memory, graphics card, free disk space?", "this computer", False),
                      ("What is in the folder already that belongs to this: {goal}?", "files", False), ("What usually goes wrong with this, and how is it avoided: {goal}?", "web", False), ("How does one see that it works in the end: {goal}?", "web", False)],
    "large program": [("What do people normally build such a program with, and which ready parts are there: {goal}?", "web", True), ("What is in the folder already that belongs to this program, and how is it built: {goal}?", "files", False),
                      ("Which data goes in and comes out, and in which form: {goal}?", "files", False), ("What usually goes wrong in such a program: {goal}?", "web", False)],
}
IF_TROUBLE = {"small fix": ["What exactly happens when the program is started, and what does it say?", "What does this error mean, and what is the usual cause?", "Who else in the folder uses the part that is changed?"],
              "small feature": ["Where in the program does this belong, and how is something like it done there already?", "How is the program started and tested?"]}

STEP = {"what": {"type": "string", "maxLength": 400}, "how": one(*HOWS), "seen_by": {"type": "string", "maxLength": 200}, "needs": l(N, 8), "risk": one(*RISKS)}


def step_form(deep: bool) -> dict:
    return {**STEP, "how": one(*(h for h in HOWS if h != "plan" or deep))}


def changes_form(deep: bool) -> dict:
    return o(changes=l(o(do=one("change", "remove", "add after"), n=N, **step_form(deep)), 12))


STEP_TELL = ["- what: ONE thing, said so that somebody can do it who sees only this step: files, names and values in full. Many files treated the same way are one step.",
             "- seen_by: how one sees afterwards that it is done; best a file by its name and what stands in it.", "- needs: the numbers of the steps that must be done before it, [] = none.",
             "- risk: \"costs money\" or \"can not be undone\" only when it is so; the app takes care that files can be put back."]


def how_tell(deep: bool) -> list[str]:
    return ["- how:", *(f"  - {h}: {t}" for h, t in HOWS.items() if h != "plan" or deep)]


# ---------- the record ----------
def new(job, goal: str, kind: str, depth: int, known=(), whole: str = "") -> int:
    rows = job.d.setdefault("plans", [])
    rows.append({"day": time.strftime("%Y-%m-%d"), "goal": goal, "kind": kind, "depth": depth, "whole": whole, "known": list(known)[:10], "questions": [], "decisions": [], "steps": [], "said": [], "no": [], "programs": {}, "missing": [], "complete": None, "recipe": "", "parts": []})
    return len(rows) - 1


def used(job) -> int:
    return sum(len(p["steps"]) for p in job.d.get("plans") or [])


def deeper(job, rec: dict) -> bool:
    return rec["depth"] + 1 < LEVELS and used(job) < ALL_STEPS


def step(row: dict, deep: bool = True) -> dict:
    how = row.get("how") if row.get("how") in HOWS and (deep or row.get("how") != "plan") else "do"
    return {"n": 0, "what": str(row.get("what") or "").strip(), "how": how, "seen_by": str(row.get("seen_by") or ""), "needs": [x for x in row.get("needs") or [] if isinstance(x, int)], "risk": row.get("risk") if row.get("risk") in RISKS else "no",
            "state": "open", "result": "", "made": [], "tries": 0, "tried": [], "asked": 0}


def number(steps: list[dict], ids: list | None = None) -> list[dict]:
    """Counts them anew; what they need goes along with it. ids: the old number of each step (None = it is new, its "needs" speak of old numbers)."""
    ids = ids or [None] * len(steps)
    now = {i: k for k, i in enumerate(ids, 1) if i}
    for k, s in enumerate(steps, 1):
        s["n"], s["needs"] = k, sorted({now[x] for x in s["needs"] if x in now and now[x] != k})
    return steps


def first(rows: list[dict], deep: bool) -> list[dict]:
    """The steps as the model wrote them: their needs speak of places in this very list."""
    out = [step(r, deep) for r in rows]
    for k, s in enumerate(out, 1):
        s["n"], s["needs"] = k, sorted({x for x in s["needs"] if 1 <= x < k})
    return out


def change(rec: dict, changes: list[dict], deep: bool) -> int:
    """His correction, or what was learned: only the named steps change, everything else stays. Returns how many did."""
    steps, ids, n = list(rec["steps"]), [s["n"] for s in rec["steps"]], 0
    after: dict = {}
    for c in changes:
        k = c.get("n") or 0
        at = ids.index(k) if k in ids else None
        if c.get("do") == "add after":
            if not c.get("what"):
                continue
            place = after.get(k, 0 if k == 0 else at + 1 if at is not None else len(steps))
            steps.insert(place, step(c, deep))
            ids.insert(place, None)
            after = {j: p + (p >= place) for j, p in {**after, k: place}.items()}
            n += 1
        elif at is not None and steps[at]["state"] in ("open", "failed"):
            if c.get("do") == "remove":
                steps.pop(at)
                ids.pop(at)
                after = {j: p - (p > at) for j, p in after.items()}
            else:
                steps[at] = {**step({**c, "what": c.get("what") or steps[at]["what"], "seen_by": c.get("seen_by") or steps[at]["seen_by"]}, deep), "tried": steps[at]["tried"]}
            n += 1
    rec["steps"] = number(steps, ids)
    return n


def add(rec: dict, rows: list[dict], deep: bool) -> None:
    rec["steps"] = number([*rec["steps"], *(step(r, deep) for r in rows)], [*(s["n"] for s in rec["steps"]), *([None] * len(rows))])


def waits_for(rec: dict, n: int) -> list[int]:
    return [s["n"] for s in rec["steps"] if s["state"] == "open" and n in s["needs"]]


# ---------- the app's own look at a list of steps ----------
NAMES = re.compile(r"(?<![\w/\\.:])[\w\-./\\]*\w\.(?=\w*[A-Za-z])[A-Za-z0-9]{1,6}(?![\w/])")
NOT = r"\b(?:don'?t|do not|without|never|not|no|nothing|nicht|ohne|kein\w*)\b"
OUT = {"sent or published": r"\b(?:send|sends|e-?mail(?:s|ed)? (?:it|them|to)|publish\w*|upload\w*|git push|deploy\w*)\b", "bought": r"\b(?:buy|buys|purchase\w*|subscribe\w*|pay for|place (?:an|the) order)\b"}
MONEY = re.compile(r"\b(?:buy|buys|purchase|pay|pays|subscribe|book (?:a|the|an)|place (?:an|the) order|order (?:a|an|the) (?!(?:files?|rows?|lines?|lists?|columns?|names?|entries|items|photos?|pictures?|books?|words?|tables?|of)\b)\w+)\b", re.I)
ORDERS = re.compile(r"^\W*(?:re)?order (?!(?:(?:all|the|these|his|my) )?(?:files?|rows?|lines?|lists?|columns?|names?|entries|items|photos?|pictures?|books?|words?|tables?|of)\b)\w", re.I)
SPEND = re.compile(r"\b(?:buy|purchase|pay|subscribe|kauf\w*|bestell\w*|bezahl\w*|(?<!in )(?<!the )(?<!their )order(?! of| by| to\b))\b", re.I)        # in his words and in the step: "run tonershop order T200"
WRITES = re.compile(r"^\W*(?:write|add|create|change|edit|make|sort|save|rename|copy|move|note)\b", re.I)            # "write a list of things to buy" buys nothing
FOREVER = re.compile(r"\b(?:permanent(?:ly)?|for ever|forever|irrevocabl\w+|empty the (?:recycle )?bin|wipe|format (?:the )?(?:disk|drive|[a-z]:)|force.push|factory reset)\b", re.I)
ONLY_LOOKS = re.compile(r"^\W*(?:check|verify|make sure|confirm|double.?check|validate|report|tell (?:him|the user))\b", re.I)
READS = re.compile(r"^\W*(?:read|look (?:at|into)|open|inspect|examine|review|identify|understand|analy[sz]e)\b", re.I)


def flat(text: str) -> str:
    return " ".join(re.findall(r"[\w./\\-]*\w", str(text).lower()))


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W_]{4,}", str(text).lower())} - {"that", "this", "with", "from", "into", "file", "files", "folder", "what", "which", "have", "step", "make", "when", "there"}


def names(text: str) -> list[str]:
    return list(dict.fromkeys(m.strip("./\\") for m in NAMES.findall(str(text)) if not re.fullmatch(r"(?:e\.g|i\.e|z\.b)", m, re.I)))


def his_words(rec: dict) -> str:
    return "\n".join([rec["whole"], rec["goal"], *rec["said"], *(q["answer"] for q in rec["questions"] if q.get("from") == "him"), *(f"{d['what']} {d['pick']}" for d in rec["decisions"] if d["by"] == "him")])


def risk(s: dict, rec: dict | None = None) -> str:
    """Also when the model did not say it. Asked once too often is better than bought."""
    if s["how"] in ("find out", "ask", "output", "plan"):
        return "no"
    if s["how"] == "code" or WRITES.search(s["what"]):
        return s.get("risk") or "no"
    spends = MONEY.search(s["what"]) or ORDERS.search(s["what"]) or rec and SPEND.search(s["what"]) and SPEND.search(his_words(rec))
    return "costs money" if spends else "can not be undone" if FOREVER.search(s["what"]) else s.get("risk") or "no"


def wrong(rows: list[dict], rec: dict, there=(), added: bool = False) -> str:
    """What is wrong with these steps, or "". ~ = a guess of the app: the model may insist (ask.py). added: they come on top of what the plan holds."""
    said, seen, soft = his_words(rec), {}, ""
    for s in rec["steps"] if added else ():
        if s["state"] in ("open", "done"):
            seen[flat(s["what"])] = f"step {s['n']} of the plan"
    makes = {}
    for k, r in enumerate(rows, 1):
        for n in names(r.get("seen_by") or "") if r.get("how") in ("do", "code") else ():
            makes.setdefault(n.lower(), k)
    have = {str(n).lower() for n in there}
    for k, r in enumerate(rows, 1):
        what, how = str(r.get("what") or ""), r.get("how")
        if len(what) < 3:
            return f"step {k}: what exactly has to be done?"
        if flat(what) in seen:
            return f"step {k} is the same as {seen[flat(what)]}"
        seen[flat(what)] = f"step {k}"
        if rec["no"] and any(flat(what) == flat(x) or len(words(what) & words(x)) >= max(2, .8 * len(words(x))) for x in rec["no"]):
            return f"step {k}: he said no to that"
        if how == "plan" and flat(what) in (flat(rec["goal"]), flat(rec["whole"])):
            return f"step {k} is the whole job again: a step is only a part of it"
        bad = [x for x in r.get("needs") or [] if isinstance(x, int) and x >= k] if not added else []
        if bad:
            return f"step {k} needs step {bad[0]}, so it must stand after it"
        if how in ("do", "code"):
            for name, pattern in OUT.items():
                if re.search(pattern, what, re.I) and not re.search(pattern, said, re.I) and not re.search(NOT, what, re.I):
                    soft = soft or f"~step {k}: something would be {name}, and he did not ask for that"
            for n in names(what):
                if n.lower() not in have and makes.get(n.lower(), 0) > k and not soft:
                    soft = f"~step {k} speaks of {n}, but only step {makes[n.lower()]} makes it: is the order right?"
        for m in re.finditer(NOT + r"\s+([^.,;!\n]{4,80})", said, re.I):
            ban = words(m[1].split(" but ")[0])
            if ban and not soft and how in ("do", "code") and ban <= words(what) and not re.search(NOT, what, re.I):
                soft = f"~step {k}: he said \"{m[0].strip()}\""
    return soft


def tidy(rows: list[dict], rec: dict) -> list[dict]:
    """Steps that only check, or only read what the next step reads anyway, cost half a minute each and bring nothing: the app checks by itself. What he asked for stays."""
    if KINDS[rec["kind"]]["large"]:
        return rows
    goal, keep = rec["goal"], []
    for k, r in enumerate(rows):
        what = r.get("what") or ""
        checks = r.get("how") in ("do", "code", "output") and (m := ONLY_LOOKS.search(what)) and not names(r.get("seen_by") or "") and not re.search(r"\b" + re.escape(flat(m[0]).split()[0]), goal, re.I)
        reads = r.get("how") in ("do", "find out", "code") and READS.search(what) and any(x.get("how") == "code" and not READS.search(x.get("what") or "") for x in rows[k + 1:])
        keep.append(not checks and not reads)
    if all(keep) or not any(keep):
        return rows
    new_ = {k: sum(keep[:k]) for k in range(1, len(rows) + 1) if keep[k - 1]}
    return [{**r, "needs": [new_[x] for x in r.get("needs") or [] if x in new_]} for r, k in zip(rows, keep) if k]


# ---------- what the model sees ----------
def goal_lines(rec: dict) -> list[str]:
    return [*([f"The whole job: {rec['whole'][:1200]}", f"Now only this part of it: {rec['goal'][:1200]}"] if rec["whole"] else [f"He wants: {rec['goal'][:4000]}"]), *(f"He said then: {x[:600]}" for x in rec["said"][-5:]), *(f"He said no to: {x[:200]}" for x in rec["no"][-5:])]


MARK = {"done": "[x]", "open": "[ ]", "failed": "[did not work]", "skipped": "[left out]"}


def ticked(rec: dict, now: int = 0, room: int = 0) -> list[str]:
    """The plan as a short list. room: so much of what came out of each step."""
    return [f"{s['n']}. {MARK[s['state']]} {s['what'][:220]}" + (" <- this one now" if s["n"] == now else "") + (f" => {re.sub(r'^you (?=said|stopped)', 'he ', ' '.join(s['result'].split()))[:room]}" if room and s["result"] else "") for s in rec["steps"]]


def known(rec: dict, about: str = "", most: int = 6, room: int = 600) -> list[str]:
    """What is known that matters for this one thing; of the rest only what there is."""
    rows = [(f"{q['q'][:160]} -> ", q["answer"]) for q in rec["questions"] if q.get("answer")] + [(f"{s['what'][:120]} -> ", s["result"]) for s in rec["steps"] if s["state"] == "done" and s["result"] and s["how"] in ("find out", "ask", "output", "plan", "do")]
    want = words(about)
    order = sorted(range(len(rows)), key=lambda i: (-len(want & words(rows[i][0] + rows[i][1][:3000])), -i)) if want else list(range(len(rows)))
    take = sorted(order[:most])
    left = [rows[i][0][:70].removesuffix(" -> ") for i in range(len(rows)) if i not in take]
    return [*(f"- {x}" for x in rec["known"]), *(f"- decided: {d['what'][:120]}: {d['pick'][:160]}" for d in rec["decisions"] if d.get("pick")), *(f"- the program {p}: {'is on this computer' if w else 'is NOT on this computer'}" for p, w in rec["programs"].items()),
            *(f"- {a}{' '.join(b.split())[:room]}" for a, b in (rows[i] for i in take)), *([f"- also kept: {'; '.join(left[:12])}"] if left else [])]


def texts(job, about: str, most: int = 6000, only: list | None = None, files: int = 4) -> list[str]:
    """The files that are spoken of, as they are now."""
    there, out, room = finders.files(job), [], most
    for n in only if only is not None else [x for a in names(about) for x in finders.named(job, a)[:1]]:
        body = peek.text(there[n]) if n in there and len(out) < files else ""
        if body and room > 300:
            out.append(f"{n} now:\n<<<\n{body[:room]}{' [... more]' if len(body) > room else ''}\n>>>")
            room -= len(body)
    return list(dict.fromkeys(out))


def carry(job, rec: dict, s: dict) -> None:
    """What the piece that does this step gets to know: his words and what matters for it. It lies in the tray, where every piece looks."""
    old, notes = set(job.d.get("plan_notes") or []), job.tray["notes"]
    mine = [f"The whole job: {(rec['whole'] or rec['goal'])[:700]}", *(f"He said: {x[:300]}" for x in rec["said"][-3:]), *(f"He said no to: {x[:150]}" for x in rec["no"][-2:]), *(x.removeprefix("- ") for x in known(rec, f"{s['what']} {s['seen_by']}", 4, 900) if "also kept:" not in x)]
    mine = [mine[0], *mine[1:][-7:]]                  # the pieces show the last 8 notes
    job.tray["notes"] = [n for n in notes if n not in old and n not in mine] + mine
    job.d["plan_notes"] = mine


def shut(job, where: str) -> str:
    """Why nothing can be looked up there, or ""."""
    if where == "files":
        return "" if job.root and Path(job.root).is_dir() else "there is no folder"
    place = WHERE[where][0]
    if job.box is None and place not in job.sources:
        return "no tools"
    try:
        return places.source(job, place).ready() or ""
    except Exception as exc:
        return str(exc)[:100]


def there(job, most: int = 60) -> list[str]:
    return tools.listing(job.root, most)


# ---------- what he sees ----------
def kept(text: str, most: int) -> str:
    text = str(text).strip()
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " ..."


def plain(rec: dict, version: int = 1, more: str = "", yes=()) -> str:
    """The plan in plain words."""
    out = [*([more, ""] if more else []), f"{'My plan' if version == 1 else f'The plan, changed ({version})'} for: {kept(rec['goal'], 300)}", ""]
    for s in rec["steps"]:
        tag = {"costs money": " (costs money: I ask you before I buy)", "can not be undone": " (can not be undone)"}.get(risk(s, rec), "")
        out.append(f"{s['n']}. {s['what']}{' (this gets its own small plan)' if s['how'] == 'plan' else ''}{tag}")
    mine = [d for d in rec["decisions"] if d["by"] != "him" and d.get("pick")]
    if mine:
        out += ["", "I decided:", *(f"- {d['what']}: {d['pick']}" + (f", because {d['why']}" if d.get("why") else "") for d in mine)]
    lost = [q["q"] for q in rec["questions"] if q.get("from") == "nobody"]
    if lost:
        out += ["", "I could not find out:", *(f"- {kept(q, 160)}" for q in lost[:4])]
    return "\n".join([*out, *yes, "", "Is that right? Say \"yes\", or tell me what should be different."])


def report(rec: dict, why: str = "") -> str:
    """How it went, made by the app from the record: nothing in it was made up."""
    done, open_ = [s for s in rec["steps"] if s["state"] == "done"], [s for s in rec["steps"] if s["state"] == "open"]
    for_later = {n for s in rec["steps"] for n in s["needs"]} | {s["n"] for s in done if any(x["how"] == "output" and x["n"] > s["n"] for x in done)}
    tells = [s for s in done if s["result"] and (s["how"] == "output" and not s["result"].startswith("written: ") or s["how"] == "find out" and s["n"] not in for_later or s["how"] == "plan" and s is done[-1])]
    out = [x for s in tells for x in (s["result"][:6000], "")]
    real = [s for s in done if s not in tells]
    if real:
        out += ["Done:", *(f"- {kept(s['what'], 260)}" for s in real)]
    for s in done:
        if s.get("part"):
            out += ["Not all of it worked:", s["result"][:3000]]
    files = list(dict.fromkeys(str(m["args"].get("inputs", {}).get("path")) for s in done for m in s["made"] if m["piece"] == "use_tool@v2" and m["args"].get("tool") in ("write_file", "edit_file") and m["args"].get("inputs", {}).get("path")))
    files += [f for s in done if s["how"] == "output" and s["result"].startswith("written: ") and (f := s["result"][9:].strip()) and f not in files]
    out += [f"Files: {', '.join(files[:12])}"] if files else []
    his_no = [s for s in rec["steps"] if s["state"] == "failed" and s["what"] in rec["no"]]
    out += ["Not done, you said no:", *(f"- {kept(s['what'], 260)}" for s in his_no)] if his_no else []
    for title, state in (("Did not work:", "failed"), ("Left out:", "skipped")):
        rows = [s for s in rec["steps"] if s["state"] == state and s not in his_no]
        out += [title, *(f"- {kept(s['what'], 200)}" + (f": {kept(' '.join(s['result'].split()), 300)}" if s["result"] else "") for s in rows)] if rows else []
    out += ["Not done yet:", *(f"- {kept(s['what'], 200)}" for s in open_)] if open_ else []
    out += ["Still missing:", *(f"- {kept(x, 200)}" for x in rec["missing"])] if rec["missing"] else []
    return "\n".join([*out, *([f"It ended here because {why}."] if why else [])]).strip() or "Nothing was done."
