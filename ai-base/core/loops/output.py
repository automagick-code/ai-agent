"""PRODUCE OUTPUT, the other loop: facts go in (from the web, from files, from any step), what the user asked for comes out. It never looks anything up.
The model writes, every sentence names the facts it rests on, the app checks that, puts the sources under it and delivers it."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from ..deepweb import pages
from .engine import END, Loop, State, Step
from .find import _N, _T, _l, _o

SYSTEM = "You write for the user, from checked facts only. Answer only in the asked form."
KINDS = {"answer": "a short answer", "list": "a list", "comparison": "a comparison with a recommendation", "write-up": "a long write-up", "notes": "notes for the next step"}
OF = {"a short answer": "answer", "a list": "list", "a comparison with a recommendation": "comparison", "a long write-up": "write-up", "notes for the next step": "notes"}
FORM = {"answer": ("points: 1 to 5. The first one is the direct answer itself; then only what the user needs to understand or use it.", 5),
        "list": ("points: one per thing on the list, best or most important first, each with what the user needs to know about it.", 25),
        "write-up": ("points: 2 to 10 plain sentences or short paragraphs in a sensible order, each with one idea.", 12)}
POINTS = _o(points=_l(_o(text=_T, facts=_l(_N, 6, 1)), 25, 1))
OPTIONS = _o(options=_l(_o(name=_T, good=_T, bad=_T, facts=_l(_N, 8, 1)), 7, 1), best=_T, why=_T, against=_T, facts=_l(_N, 6, 1))


class Out(State):
    def __init__(self, d: dict, link=lambda at: at, write=None, spare: Path | None = None, **more) -> None:
        """d: wish, kind, rules, file (""= the chat), facts, open, status, questions. write(path, text): the app's own way to write a file. spare: a folder for when that fails."""
        for key, empty in (("parts", []), ("p", 0), ("wrong", ""), ("rules", []), ("file", ""), ("open", []), ("text", ""), ("saved", "")):
            d.setdefault(key, empty)
        super().__init__(d, minutes=10, **more)
        self.link, self.write, self.spare = link, write, spare

    def item(self) -> str:
        return str(self.d["p"])

    @property
    def part(self) -> dict:
        return self.d["parts"][self.d["p"]]

    def facts(self) -> list[dict]:
        ids = self.part["facts"]
        return [f for f in self.d["facts"] if f["id"] in ids]


def take(s: Out):
    d = s.d
    if not d["facts"]:
        return "nothing", "no facts were handed over"
    if d["kind"] == "notes":
        return "notes", f"{len(d['facts'])} facts go on as they are"
    asked = [q for q in d.get("questions") or [] if any(f["question"] == q["id"] for f in d["facts"])]
    if d["kind"] == "write-up" and len(asked) > 1:
        d["parts"] = [{"title": q["text"], "facts": [f["id"] for f in d["facts"] if f["question"] == q["id"]][:40], "points": []} for q in asked][:6]
    else:
        d["parts"] = [{"title": "", "facts": [f["id"] for f in d["facts"]][:60], "points": []}]
    return "ok", f"{len(d['facts'])} facts, {KINDS[d['kind']]}" + (f" in {len(d['parts'])} parts" if len(d["parts"]) > 1 else "")


def write(s: Out):
    d, part, facts = s.d, s.part, s.facts()
    s.say("Writing" + (f" part {d['p'] + 1} of {len(d['parts'])}" if len(d["parts"]) > 1 else ""))
    rows = ["The user asked:", "<<<", d["wish"][:3000], ">>>", *(f"Rule of the user: {r}" for r in d["rules"]), "", *([f"Write only the part about: {part['title']}", ""] if part["title"] else []), "You may use only these facts:",
            *(f"{f['id']}. {f['text']}" + (f" ({f['date']})" if f.get("date") else "") + (f" [{f['at']}, line {f['line']}: {f['quote'][:160]}]" if f.get("line") else "") for f in facts), "", *([f"Not found, so say nothing about it as if you knew: {'; '.join(d['open'][:5])}", ""] if d["open"] else [])]
    end = ["- facts: the numbers of the facts it rests on.", "- Write for the user who asked: his words, plain, nothing about how this was made, no numbers of facts in the text. Keep the user's rules.", "- Look at every condition in what he asked (size, price, place, date). What does not meet it is left out; when nothing meets it, the first sentence says exactly that.", "- Facts that disagree: say so. Nothing from your own memory.",
           *([f"- Your last text could not be used: {d['wrong']}"] if d["wrong"] else [])]
    if d["kind"] == "comparison":
        got = s.ask("\n".join([*rows, "Compare the options for this user.", "- options: each with name, good (what speaks for it), bad (what speaks against it, or \"nothing found\").", "- best: the name of the one you recommend. why: the reason that counts for this user. against: what speaks against it, and when another one is better.", *end]), OPTIONS, SYSTEM, True)
        say = lambda x, none="nothing found": str(x or none).strip().rstrip(".") or none   # noqa: E731
        part["points"] = [{"text": f"**{o['name']}**: {say(o.get('good'))}. Against it: {say(o.get('bad'))}.", "facts": o.get("facts") or [], "name": o["name"]} for o in got.get("options") or [] if o.get("name")]
        part["best"] = {"text": f"I would take **{got['best']}**: {say(got.get('why'), 'it fits best')}. Against it: {say(got.get('against'))}.", "facts": got.get("facts") or [], "name": got["best"]} if got.get("best") else None
        return ("written", f"{len(part['points'])} options") if part["points"] else ("no text", "no options came")
    form, _most = FORM[d["kind"]]
    got = s.ask("\n".join([*rows, f"Write {KINDS[d['kind']]}.", f"- {form}", *end]), POINTS, SYSTEM, True)
    part["points"] = [{"text": " ".join(str(p.get("text") or "").split()), "facts": p.get("facts") or []} for p in got.get("points") or [] if isinstance(p, dict) and str(p.get("text") or "").strip()]
    return ("written", f"{len(part['points'])} points") if part["points"] else ("no text", "nothing usable came")


def check_(s: Out):
    """Does every sentence rest on facts that are there, with figures that stand in them?"""
    part, have = s.part, {f["id"]: f for f in s.facts()}
    good, bad = [], []
    for p in [*part["points"], *([part["best"]] if part.get("best") else [])]:
        ids = [n for n in dict.fromkeys(p["facts"]) if n in have]
        gone = pages.numbers_missing(p["text"], s.d["wish"], *(f"{have[n]['text']} {have[n]['quote']} {have[n].get('title', '')} {have[n].get('date', '')} {have[n].get('line', '')}" for n in ids)) if ids else []
        if not ids:
            bad.append(f"\"{p['text'][:80]}\" rests on no fact")
        elif gone:
            bad.append(f"\"{p['text'][:80]}\" has a figure that is in none of its facts: {', '.join(gone[:3])}")
        else:
            good.append({**p, "facts": ids})
    lost_best = s.d["kind"] == "comparison" and not (part.get("best") and any(g["text"] == part["best"]["text"] for g in good) and any(g.get("name", "").lower() == part["best"]["name"].lower() for g in good[:-1]))
    if bad and len(good) < max(1, 2 * len(bad)) or lost_best or not good:
        s.d["wrong"] = "; ".join(bad[:3]) or "the recommended one must be one of the options, with its facts"
        return "not right", s.d["wrong"]
    part["points"], s.d["wrong"] = good, ""
    return "right", f"{len(good)} hold" + (f", {len(bad)} left out" if bad else "")


def own_words(s: Out):
    """The model could not do it: then the facts themselves, as they are."""
    s.part["points"] = [{"text": f["text"].rstrip(". ") + ".", "facts": [f["id"]]} for f in s.facts()[:12]]
    s.part.pop("best", None)
    s.d["wrong"] = ""
    return "ok", "the facts as they were found"


def next_part(s: Out):
    if s.d["p"] + 1 < len(s.d["parts"]):
        s.d["p"] += 1
        return "more", f"part {s.d['p'] + 1}: {s.part['title']}"
    return "done", ""


def put_together(s: Out):
    d, order, by = s.d, [], {f["id"]: f for f in s.d["facts"]}

    def cite(ids) -> str:
        out = []
        for n in ids:
            at = s.link(by[n]["at"]) + (f":{by[n]['line']}" if by[n].get("line") else "")
            if at not in order:
                order.append(at)
            out.append(order.index(at) + 1)
        return "".join(f"[{n}]" for n in list(dict.fromkeys(out))[:3])

    paper, lines = bool(d["file"]), []
    for part in d["parts"]:
        if part["title"]:
            lines += [f"## {part['title']}", ""]
        points = part["points"]
        if d["kind"] == "comparison" and part.get("best"):
            points = [points[-1], *points[:-1]]
        for i, p in enumerate(points):
            plain = paper and d["kind"] == "write-up" or d["kind"] in ("answer", "comparison") and i == 0
            mark = cite(p["facts"])
            lines += [f"{'' if plain else '- '}{p['text']}{'' if paper and not by[p['facts'][0]].get('site') else ' ' + mark}", *([""] if plain else [])]
        lines.append("")
    if d["open"] and not paper:
        lines += ["**Not found:** " + "; ".join(d["open"][:6]), ""]
    if order and not (paper and not any(f.get("site") for f in d["facts"])):
        lines += ["**Sources:**", *(f"{i}. {at}" + (f" ({f['title']})" if (f := next((f for f in d["facts"] if s.link(f["at"]) == at), {})).get("site") and f["title"] else "") for i, at in enumerate(order, 1))]
    d["text"] = "\n".join(lines).strip() + "\n"
    if paper and not d["text"].startswith("# "):
        name = Path(d["file"]).stem.replace("_", " ").replace("-", " ")
        d["text"] = f"# {name[:1].upper() + name[1:].lower()}\n\n{d['text']}"
    return ("file", d["file"]) if paper else ("chat", f"{len(d['text'])} characters")


def notes(s: Out):
    d = s.d
    d["text"] = "\n".join([*(f"- {f['text']} ({s.link(f['at'])}{':' + str(f['line']) if f.get('line') else ''})" for f in d["facts"][:60]), *([f"Still open: {'; '.join(d['open'][:6])}"] if d["open"] else [])])
    return "ok", ""


def say_nothing(s: Out):
    d = s.d
    looked = [at for at, p in (d.get("pages") or {}).items() if p.get("ok")]
    tried = [w for q in d.get("questions") or [] for w in q.get("tried") or []]
    d["text"] = ("I could not find this out. " + (f"Why: {'; '.join(d['open'][:4])}. " if d["open"] else "") + (f"I searched for: {'; '.join(tried[:6])}. " if tried else "")
                 + (f"I read {len(looked)} place{'s' if len(looked) != 1 else ''}: {', '.join(looked[:6])}. " if looked else "")).strip() + "\nTell me where else to look, or say it in other words."
    return "ok", ""


def save(s: Out):
    d = s.d
    if s.write is None:
        return "failed", "there is no way to write files here"
    try:
        d["saved"] = str(s.write(d["file"], d["text"]))
    except Exception as exc:
        d["failed"] = str(exc)[:300]
        return "failed", d["failed"]
    return "written", d["saved"]


def there(s: Out):
    try:
        text = Path(s.d["saved"]).read_text(encoding="utf-8")
    except OSError as exc:
        s.d["failed"] = str(exc)
        return "not there", str(exc)
    return ("there", f"{len(text)} characters") if text.strip() == s.d["text"].strip() else ("not there", "the file holds something else")


def other_place(s: Out):
    if s.spare is None:
        return "no", "no other place"
    try:
        s.spare.mkdir(parents=True, exist_ok=True)
        path = s.spare / Path(s.d["file"]).name
        path.write_text(s.d["text"], encoding="utf-8")
    except OSError as exc:
        return "no", str(exc)
    s.d["saved"], s.d["moved"] = str(path), True
    return "written", str(path)


def deliver(s: Out):
    d = s.d
    if d["file"] and d["facts"] and d["kind"] != "notes":
        first = next((p["text"] for part in d["parts"] for p in part["points"][:1]), "")
        if d["saved"]:
            head = f"I wrote it to {d['saved']}." + (f" It could not go to {d['file']}: {d.get('failed')}." if d.get("moved") else "")
            d["chat"] = f"{head}\n\nIn short: {first}" + (f"\n\n**Not found:** {'; '.join(d['open'][:6])}" if d["open"] else "")
        else:
            d["chat"] = f"The file {d['file']} could not be written: {d.get('failed')}. Here is the text:\n\n{d['text']}"
    else:
        d["chat"] = d["text"]
    d["chat"] = d["chat"] or say_nothing(s) and d["text"]
    return "done", f"{d.get('saved') or 'in the chat'}"


LOOP = Loop("output", "Produce the output", "Takes the facts and makes what you asked for: an answer, a list, a comparison with a recommendation, a write-up or a file. Looks nothing up.", "take", "deliver", 6, {
    "take": Step("app", "Takes the facts and sees what has to come out of them", take, {"ok": "write", "nothing": "say_nothing", "notes": "notes"}, 1, "say_nothing", says={"ok": "there are facts", "nothing": "no facts at all", "notes": "only for the next step"}),
    "write": Step("model", "Writes it, and names for every sentence the facts it rests on", write, {"written": "check", "no text": "write"}, 3, "own_words", True, {"written": "there is a text", "no text": "nothing usable: again"}),
    "check": Step("app", "Does every sentence rest on real facts, and do its figures stand there?", check_, {"right": "next_part", "not right": "write"}, 3, "own_words", True, {"right": "it holds", "not right": "it does not: write again, and say what was wrong"}),
    "own_words": Step("app", "Uses the facts themselves, word for word, as the text", own_words, {"ok": "next_part"}, 1, "next_part", True, {"ok": "that always holds"}),
    "next_part": Step("app", "Is there another part to write?", next_part, {"more": "write", "done": "put_together"}, 7, "put_together", says={"more": "the next part", "done": "all parts are there"}),
    "put_together": Step("app", "Puts the parts, the sources and what was not found together", put_together, {"chat": "deliver", "file": "save"}, 1, "deliver", says={"chat": "for the chat", "file": "for a file"}),
    "save": Step("app", "Writes the file", save, {"written": "there", "failed": "other_place"}, 2, "other_place", says={"written": "written", "failed": "it did not work"}),
    "there": Step("app", "Opens the file again: is it there, and is it the right text?", there, {"there": "deliver", "not there": "save"}, 2, "other_place", says={"there": "yes", "not there": "no: once more"}),
    "other_place": Step("app", "Writes it to the app's own folder, so it is not lost", other_place, {"written": "deliver", "no": "deliver"}, 1, "deliver", says={"written": "written there", "no": "not even that: the text goes into the chat"}),
    "notes": Step("app", "Hands the facts on as notes", notes, {"ok": "deliver"}, 1, "deliver"),
    "say_nothing": Step("app", "Says that nothing was found, where it looked and why", say_nothing, {"ok": "deliver"}, 1, "deliver"),
    "deliver": Step("app", "Gives it to you", deliver, {"done": END}, 1, END),
})

_USES = {'take': 'Plain code', 'write': 'One question to the model: it gets the facts, never a tool', 'check': 'Plain code: compares every sentence and figure with the facts', 'own_words': 'Plain code', 'next_part': 'Plain code', 'put_together': 'Plain code', 'save': 'Tool: write file. The app calls it, with your permission settings', 'there': 'The app reads the file back', 'other_place': 'The app writes to config/loops/kept', 'notes': 'Plain code', 'say_nothing': 'Plain code', 'deliver': 'Straight into the chat; the model does not retell it'}
LOOP = replace(LOOP, steps={n: replace(s, uses=_USES[n]) for n, s in LOOP.steps.items()})
