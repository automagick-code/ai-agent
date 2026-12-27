"""WHAT CONFUSED IT (his word, 12-27 10:34: the good information is in what it thinks, not in "11 of 12 right"). Plain code, no model: reads the <job>.md files of a run and writes confusion.md beside summary.md, and logs/confusion_top.md over the last 50 runs.
In it: the same call again and again, calls that were sent back and with which words of ours, planner questions that changed nothing, steps with many turns, the longest thoughts, and the places where it doubts, with what stood before them.
It finds places to READ, it judges nothing. By hand: python -m tasks.confusion logs/compose/<time>"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

LAST, SHOWN = 50, 12
THINK = re.compile(r"(?ms)^THINKS: (.*?)(?=^(?:SAYS: |CALL \d+: |## |DESK: |RAN |>>> APP|\[the user|\[to the worker\]|\[asked for)|\Z)")
CALL = re.compile(r"(?ms)^CALL (\d+): (\S+) ?([^\n]*)\n\n```\n(.*?)\n```$")
TURN = re.compile(r"(?m)^## Turn (\d+) at (\S+) \((\d+) tokens\)(?: \+(\d+) s)?")
PLANNER = re.compile(r"(?ms)^>>> APP: PLANNER: (.*?)(?=^>>> APP|^CALL \d+|^## |\Z)")
DOUBT = re.compile(r"\b(?:wait|hmm+|confus\w*|strange|odd|weird|unclear|contradict\w*|ambiguous|red herring|(?:i )?don'?t understand|doesn'?t make sense|stuck in a loop|looping|(?:the|this) (?:app|step|tool|instruction|plan|note) (?:says|keeps|wants|seems|asks|mentions)|maybe the (?:tool|app|step|user)|app note)\b", re.I)
BACK = re.compile(r"\s*(?:error:|ERROR:|NOT RUN|NOT WRITTEN|Refused|There is no )")
# our own words to it: how often they came, and how long and how doubtful the next thought was. A text that costs much and helps little is taken out or said in other words
OURS = {"step tag": r"\[You are at step", "place block": r"YOU ARE HERE:", "he has not answered": r"This is a note of the app", "you stopped": r"You stopped, but", "is something left?": r"Is something of what the user asked", "going in circles": r"commands and changes in this small job",
        "looked long enough": r"looks in this small job", "many calls in a step": r"that is a lot for one step", "nothing written yet": r"calls in a row at step", "gate: look first": r"NOT WRITTEN: this step", "gate: is here already": r"NOT RUN: \S+ is on this PC", "gate: small steps": r"put its small steps in first",
        "check: not complete": r"is not complete yet\. The app looked", "wrong step number": r"error: you are at step", "he picks here": r"error: the user picks here", "way changed": r"that way does not work", "names in a file": r"The names in it, with line numbers|these are the first \d+:", "parts of a file": r"\d+ of \d+ lines, those for",
        "old = new": r"old_text and new_text are the same", "old_text not there": r"old_text is not in the file", "one sign mended": r"One sign was wrong|A sign was wrong", "is broken now": r"IS BROKEN now", "done before": r"Done in this job before this step", "his own words": r"What was asked, word for word",
        "can not be mended": r"It can not be mended here|The app did not mend it", "unsure": r"What it is: unsure", "install steps": r"on this PC already, or something else", "one, then all": r"Do it with ONE", "count": r"Count: are as many", "look, then make": r"Look what is there already, then", "run it like he": r"Run it like he would",
        "back at the top": r"You are back at step", "new tests": r"new tests? (?:is|are|do|does|pass)", "thought broken off": r"in circles"}


def _short(text: str, most: int = 200) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most] + " ..."


def _kind(text: str) -> str:
    """A message of ours without names and numbers, so that the same one is counted as the same."""
    first = next((x for x in str(text).splitlines() if x.strip()), "")
    more = re.search(r"What it is: [^\n]*", str(text))
    return _short(re.sub(r"[A-Za-z]:[\\/]\S+|\"[^\"]*\"|\b[\d.]+\b", "_", more[0] if more else first), 110)


def read(text: str) -> dict:
    """One run, counted."""
    calls = [(m.start(), m[1], m[2], m[3].strip(), m[4]) for m in CALL.finditer(text)]
    seen, twice = Counter(), []
    last = None
    for _at, n, name, args, _got in calls:
        key = f"{name} {args}"
        seen[key] += 1
        if args and (key == last or seen[key] == 3):
            twice.append(f"call {n}: {_short(key, 160)}")
        last = key if len(args) > 1 else None         # the chat tests write only a part of the arguments down
    back = Counter()
    for _at, _n, name, _args, got in calls:
        if BACK.match(got):
            back[f"{name}: {_kind(got)}"] += 1
    asked = [m[1] for m in PLANNER.finditer(text)]
    idle = [a for a in asked if "(nothing changes)" in a]
    turns, spent = Counter(), Counter()
    for m in TURN.finditer(text):
        turns[m[2]] += 1
        spent[m[2]] += int(m[4] or 0)
    thoughts, ours, before = [], defaultdict(lambda: [0, 0, 0]), 0
    for m in THINK.finditer(text):
        said, block = m[1].strip(), text[before:m.start()]
        before = m.end()
        doubts = len(DOUBT.findall(said))
        came = [name for name, pattern in OURS.items() if re.search(pattern, block)]
        for name in came:
            ours[name][0] += 1
            ours[name][1] += len(said) // 4
            ours[name][2] += doubts
        thoughts.append({"line": text.count("\n", 0, m.start()) + 1, "tokens": len(said) // 4, "doubts": doubts, "said": said, "after": came})
    return {"calls": len(calls), "turns": sum(turns.values()), "twice": twice, "back": dict(back), "asked": len(asked), "idle": len(idle), "steps": turns.most_common(5), "seconds": dict(spent.most_common(5)),
            "ours": {k: v for k, v in ours.items()}, "thinking": sum(t["tokens"] for t in thoughts), "doubts": sum(t["doubts"] for t in thoughts), "thoughts": thoughts}


def _places(thoughts: list) -> list[str]:
    """The sentences with doubt and one before and after, the thickest places first."""
    out = []
    for t in sorted(thoughts, key=lambda t: -t["doubts"])[:SHOWN]:
        if not t["doubts"]:
            break
        parts = re.split(r"(?<=[.?!])\s+|\n+", t["said"])
        hit = max(range(len(parts)), key=lambda i: len(DOUBT.findall(" ".join(parts[i:i + 2]))))
        out.append(f"- line {t['line']}, {t['doubts']} doubts, {t['tokens']} tokens" + (f", after: {', '.join(t['after'])}" if t["after"] else "") + f"\n  > {_short(' '.join(parts[max(0, hit - 1):hit + 3]), 420)}")
    return out


def page(name: str, r: dict) -> str:
    out = [f"## {name}: {r['turns'] or '-'} turns, {r['calls']} calls, about {r['thinking']} tokens of thinking, {r['doubts']} words of doubt"]
    if r["back"]:
        out += ["Sent back or failed:", *(f"- {n}x {k}" for k, n in sorted(r["back"].items(), key=lambda x: -x[1])[:SHOWN])]
    if r["twice"]:
        out += [f"The same call again ({len(r['twice'])}):", *(f"- {x}" for x in r["twice"][:SHOWN])]
    if r["asked"]:
        out.append(f"Planner: {r['asked']} questions, {r['idle']} changed nothing.")
    if r["steps"] and r["steps"][0][1] > 5:
        out.append("Most turns: " + ", ".join(f"step {k}: {n}" + (f" ({r['seconds'][k]} s)" if r["seconds"].get(k) else "") for k, n in r["steps"]))
    long = sorted(r["thoughts"], key=lambda t: -t["tokens"])[:5]
    if long and long[0]["tokens"] > 300:
        out.append("Longest thoughts: " + "; ".join(f"line {t['line']} ({t['tokens']} tokens" + (f", after {t['after'][0]}" if t["after"] else "") + ")" for t in long if t["tokens"] > 300))
    if (places := _places(r["thoughts"])):
        out += ["Where it doubts (the line is that of the .md file):", *places]
    return "\n".join(out)


def write(folder, top: bool = True) -> dict:
    """After a run: confusion.md and .json in its folder, then the list over the last runs. Never in the way of a test: what can not be read is left out."""
    folder, runs = Path(folder), {}
    for file in sorted(folder.glob("*.md")):
        if file.name in ("summary.md", "confusion.md") or file.name.endswith("_now.md"):
            continue
        r = read(file.read_text(encoding="utf-8", errors="replace"))
        if r["calls"] or r["thoughts"]:
            runs[file.stem] = r
    if runs:
        (folder / "confusion.md").write_text("# Where it got confused\nPlaces to read, no verdict. Then look at what stood BEFORE them in the log: is it a text or a rule of ours?\n\n" + "\n\n".join(page(k, r) for k, r in runs.items()) + "\n", encoding="utf-8")
        small = {k: {x: v for x, v in r.items() if x != "thoughts"} for k, r in runs.items()}
        (folder / "confusion.json").write_text(json.dumps(small, ensure_ascii=False), encoding="utf-8")
        if top:
            over(folder.parent)
    return runs


def over(compose) -> Path | None:
    """logs/confusion_top.md: what came most often in the last 50 runs."""
    back, where, ours, doubt = Counter(), defaultdict(set), defaultdict(lambda: [0, 0, 0]), []
    asked = idle = twice = calls = 0
    files = sorted(Path(compose).glob("*/confusion.json"))[-LAST:]
    for file in files:
        try:
            runs = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for name, r in runs.items():
            asked, idle, twice, calls = asked + r["asked"], idle + r["idle"], twice + len(r["twice"]), calls + r["calls"]
            for k, n in r["back"].items():
                back[k] += n
                where[k].add(name)
            for k, v in r["ours"].items():
                ours[k] = [a + b for a, b in zip(ours[k], v)]
            if r["thinking"] > 200:
                doubt.append((round(1000 * r["doubts"] / r["thinking"], 1), r["doubts"], name, file.parent.name))
    if not files:
        return None
    rows = sorted(ours.items(), key=lambda x: -x[1][1])
    text = [f"# What confused it most, last {len(files)} runs\nBegin here, then read the places in the runs' confusion.md. {calls} calls; the same call again {twice} times; planner {asked} questions, {idle} changed nothing.",
            "\n## Our own words to it\nHow often they came, how long it thought right after, words of doubt for each 1,000 tokens there. Many and long and doubtful: say it otherwise or take it out.\n| What we said | Came | Tokens after it | Each | Doubt |\n|---|---|---|---|---|",
            *(f"| {k} | {n} | {t} | {t // max(1, n)} | {1000 * d / max(1, t):.1f} |" for k, (n, t, d) in rows),
            "\n## Sent back or failed\n| Times | What | In |\n|---|---|---|", *(f"| {n} | {k.replace('|', '/')} | {', '.join(sorted(where[k])[:5])} |" for k, n in back.most_common(25)),
            "\n## The most doubtful runs\n| Doubt | Words | Test | Folder |\n|---|---|---|---|", *(f"| {a} | {b} | {c} | {d} |" for a, b, c, d in sorted(doubt, reverse=True)[:15])]
    file = Path(compose).parent / "confusion_top.md"
    file.write_text("\n".join(text) + "\n", encoding="utf-8")
    return file


if __name__ == "__main__":
    for one in sys.argv[1:]:
        write(one)
        print(Path(one) / "confusion.md")
