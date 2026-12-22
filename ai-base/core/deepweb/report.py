"""The report of a deep research: written part by part from the claims only; the source list, contradictions and open points come from the app."""
from __future__ import annotations

from .. import live
from . import pages, think


def _points(run, question: str, claims: list[dict], keep: bool = True) -> list[tuple[str, list[int]]]:
    """[(text, claim ids)]. A point without a claim goes; one with a figure its claims do not have is replaced by the claims' own words.
    keep: claims the model used nowhere are added as they are, so nothing that was found gets lost."""
    ids, out, used = {c["id"]: c for c in claims}, [], set()
    for p in run.ask(question, think.POINTS).get("points") or []:
        mine = [n for n in dict.fromkeys(p.get("claims") or []) if n in ids] if isinstance(p, dict) else []
        text = " ".join(str(p.get("text") or "").split()) if mine else ""
        if not text:
            continue
        if pages.numbers_missing(text, *(ids[n]["text"] + " " + ids[n]["quote"] for n in mine)):
            text = " ".join(ids[n]["text"].rstrip(". ") + "." for n in mine)
        out.append((text, mine))
        used |= set(mine)
    if keep:
        for c in claims:
            if c["id"] not in used and not set(c["same"]) & used:
                out.append((c["text"].rstrip(". ") + ".", [c["id"]]))
                used.add(c["id"])
    return out


def build(run) -> None:
    """Fills table.d["report"] (the whole text), ["short"] (short answer), ["sources"]."""
    t, d = run.t, run.d
    order: list[str] = []                             # addresses in the order they are first named

    def cite(numbers: list[int]) -> str:
        rows = []
        for n in numbers:
            for c in [t.claim(n), *(t.claim(m) for m in t.claim(n)["same"])]:
                if c and c["url"] not in order:
                    order.append(c["url"])
                if c and order.index(c["url"]) + 1 not in rows:
                    rows.append(order.index(c["url"]) + 1)
        return "".join(f"[{r}]" for r in rows[:4])

    def told(text: str, numbers: list[int]) -> str:
        weak = all(t.claim(n)["kind"] == "community" and t.places(t.claim(n)) == 1 for n in numbers)
        return f"- {text} {cite(numbers)}" + (" (one source, not official)" if weak else "")

    parts, best = [], []
    for q in d["questions"]:
        claims = t.of(q["id"])
        if not claims:
            continue
        run._alive()
        live.say(f"Deep research: writing about \"{q['text'][:70]}\"")
        points = _points(run, think.write(q["text"], [t.line(c) for c in claims]), claims)
        parts.append((q["text"], points))
        best += [n for _, numbers in points[:4] for n in numbers[:2]]
    live.say("Deep research: writing the short answer")
    chosen = [t.claim(n) for n in dict.fromkeys(best)][:40]
    short = _points(run, think.summary(d["wish"], [t.line(c) for c in chosen]), chosen, keep=False) if chosen else []
    short = short or [(c["text"], [c["id"]]) for c in chosen[:6]]
    lines = [f"# {d['subject'][:1].upper() + d['subject'][1:]}", "", "## Short answer", "", *(told(*p) for p in short)]
    for title, points in parts:
        lines += ["", f"## {title}", "", *(told(*p) for p in points)]
    fights = t.fights()
    if fights:
        lines += ["", "## Where the sources disagree", ""]
        lines += [f"- \"{a['text']}\" {cite([a['id']])} against \"{b['text']}\" {cite([b['id']])}" + (f": {why}" if why else "") + _better(t, a, b) for a, b, why in fights]
    lines += ["", "## What I could not find out", "", *(missing(run) or ["- Nothing that was looked for stayed without an answer."])]
    lines += ["", "## Sources", ""]
    d["sources"] = []
    for i, url in enumerate(order, 1):
        p = d["pages"].get(url) or next((c for c in d["claims"] if c["url"] == url), {})
        d["sources"].append(url)
        lines.append(f"{i}. {p.get('title') or url}: {url} ({ {'official': 'official', 'primary': 'primary source'}.get(p.get('kind'), 'by others')}{', ' + p['date'] if p.get('date') else ''})")
    lines += ["", f"Read on {d['made']}: {t.count_read()} pages, {len(d['claims'])} claims whose quote stands on the page" + (f"; {d['dropped']} claims were thrown out because theirs did not" if d["dropped"] else "") + "."]
    d["short"] = [f"{text} {cite(numbers)}" for text, numbers in short]
    d["report"] = "\n".join(lines)


def _better(t, a: dict, b: dict) -> str:
    weight = lambda c: ({"official": 4, "primary": 3}.get(c["kind"], 0) + t.places(c), c["date"][:4] if c["date"][:2] == "20" else "")   # noqa: E731
    if weight(a) == weight(b):
        return ". Not settled."
    good = a if weight(a) > weight(b) else b
    return f". Better supported: \"{good['text'][:120]}\""


def missing(run) -> list[str]:
    t, d, out = run.t, run.d, []
    for q in d["questions"]:
        claims = t.of(q["id"])
        if not claims:
            out.append(f"- {q['text']}: " + ("no page that was read answers it." if q["done"] else f"not looked at, because {d['cut'] or 'the run ended'}."))
        elif all(c["kind"] == "community" for c in claims) and d["official"]:
            out.append(f"- {q['text']}: only pages by others, nothing official.")
        elif len(claims) == 1:
            out.append(f"- {q['text']}: only one fact was found.")
    if d["cut"]:
        out.append(f"- Reading stopped early: {d['cut']}.")
    dead = [f"{u} ({p['why']})" for u, p in d["pages"].items() if not p["ok"] and not p["why"].startswith("the same text")]
    if dead:
        out.append("- Pages that could not be read: " + "; ".join(dead[:8]) + ".")
    long = [p["title"] for p in d["pages"].values() if p["ok"] and p.get("left_out")]
    if long:
        out.append("- Read only in part, because they are very long: " + "; ".join(long[:8]) + ".")
    return out


def with_quotes(d: dict) -> str:
    """For the saved file: under the report, every claim with the words it rests on. A later job can check or build on it."""
    rows = [d["report"], "", "## Every claim with its quote", ""]
    for c in d["claims"]:
        rows.append(f"{c['id']}. {c['text']}\n   \"{c['quote']}\" ({c['url']})")
    return "\n".join(rows) + "\n"


def handover(d: dict, where: str, room: int = 2900) -> str:
    """The short form for the next step and for later jobs: answer, where everything is, addresses."""
    head = f"Full report with every quote: {where}\n"
    tail = "\nSources: " + " ".join(f"[{i}] {u}" for i, u in enumerate(d["sources"][:12], 1))
    keys = [f"- {s}" for s in d["short"]]
    have = " ".join(d["short"])
    keys += [f"- {c['text']}" for c in sorted(d["claims"], key=lambda c: (c["kind"] != "official", c["id"])) if c["text"] not in have]
    out = ""
    for k in keys:
        if len(head) + len(out) + len(k) + len(tail) + 1 > room:
            break
        out += k + "\n"
    return head + out.rstrip() + tail
