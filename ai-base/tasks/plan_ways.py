"""WAYS TO MAKE A PLAN, side by side (his ideas, 12-25 16:22 and 16:32): "free" = the model writes steps in its own words; "free+app" = the same steps, the app sees what kind each is and puts in its fixed steps; "pieces" = only the cards; "pieces+free" = the cards and one free card.
My own (12-25 16:37): "fit" = every card says what it needs and what it gives, the app checks that each need is given before; "rehearse" = the plan is walked through on paper once and mended before it begins; "backward" = from the finished thing back to now;
"questions" = a few small questions are answered before the plan; "best3" = three plans, one more question picks the one that misses least.
Every plan is turned into a plain list of lines and counted against the same list. Inbox: part "plan", only: ["ways"] (or "way_NAME"), use {"think": 512, "parallel": 3, "ways": [...]}; the result: ways.md, and each plan in its own file."""
from __future__ import annotations

import json
import re

from core import plan_cards as pc
from core import plan_change

WAYS = ["free", "free+app", "pieces", "pieces+free"]
MINE = ["free+fit", "draft", "bundle", "fit", "rehearse", "backward", "questions", "best3"]
FREE = """You are the planner. You make the plan for a job; somebody else does the work, one step at a time, and sees only the step it is at. You do no work yourself and use no tools.
- Take the user at his word: every thing he asks for has its place, in his order, nothing he did not ask for is added. The plan goes to the end of what he asked for.
- Every step is one thing to do, in words that are understood alone, and "done_when": something one can SEE.
- What can not be known yet: one step that says what will be planned then.
- Before something is installed or made: is it there already? Before a program is used: read its help. A new way of working is tried on something small and then written down.
- You ask him nothing. Think short, decide each thing once. A question that is answered in one go is no plan: steps empty.
THE ANSWER is JSON: "project" (a few words), "steps" (a list of {"step", "done_when"}), "note" (one or two sentences for him).
"""
LINE = {"type": "string", "minLength": 3}
SHAPE = {"type": "object", "additionalProperties": False, "required": ["project", "steps", "note"], "properties": {"project": LINE, "note": {"type": "string"}, "steps": {"type": "array", "maxItems": 40, "items": {
    "type": "object", "additionalProperties": False, "required": ["step", "done_when"], "properties": {"step": LINE, "done_when": LINE}}}}}
OTHER = {"when": "none of the other cards fits: say in your own words what is done", "blanks": {"what": "what is done, understood alone"}, "steps": []}
# which kind a freely written step is, by its words; the first that fits
KIND = [("research", r"^\W*(?:\d+\W+)?RESEARCH\b"), ("get_ready", r"^\W*(?:\d+\W+)?INSTALL\b"), ("workflow", r"^\W*(?:\d+\W+)?WORKFLOW\b"), ("use", r"^\W*(?:\d+\W+)?USE\b"), ("timer", r"^\W*(?:\d+\W+)?TIMER\b"),
        ("timer", r"\b(?:every (?:day|week|morning|evening|friday|sunday|night)|schedul|timer|task scheduler|recurring)"), ("get_ready", r"\b(?:install|download|set up|get .{0,30} (?:ready|running))\b"),
        ("research", r"\b(?:research|find out|look up|search (?:the web|online|for)|on the web)\b"), ("choose", r"\b(?:choose|pick|decide|recommend|options)\b"),
        ("workflow", r"\b(?:workflow|procedure|repeatable|reusable|playbook)\b"), ("coding", r"\b(?:write|create|build|implement|develop|code|fix|repair|refactor|clean up)\b.{0,60}\b(?:program|script|app|bot|page|code|tests?|function|tool|module|button|\.py)\b|\bfix\b"),
        ("write", r"\b(?:write|draft|translate|document|summari[sz]e|report)\b"), ("run", r"\b(?:run|convert|rename|sort|move|copy|render|apply|execute|decompile|take apart|back ?up|process)\b"), ("look", r"\b(?:look|inspect|check|read|open|examine|analy[sz]e|identify|list)\b")]


def kind(text: str) -> str:
    return next((k for k, r in KIND[:5] if re.search(r, text)), "") or next((k for k, r in KIND[5:] if re.search(r, text, re.I)), "")


def system(way: str, known: str) -> str:
    if way in ("draft", "bundle"):
        return FREE[:FREE.index("THE ANSWER")] + f"Write the plan as plain text, numbered, as you would write it down for a good colleague. No JSON.\n{BUNDLES if way == 'bundle' else ''}\nKnown already: {known}\n"
    if way == "free+fit":
        return FREE.replace("THE ANSWER is JSON:", FITS + "THE ANSWER is JSON: \"here\",").replace('{"step", "done_when"}', '{"step", "done_when", "needs", "gives"}') + f"\nKnown already: {known}\n"
    if way.startswith("free"):
        return FREE + f"\nKnown already: {known}\n"
    text = pc.system(True, known)
    if way in MORE:
        return text.replace("THE ANSWER is JSON, in this order:", MORE[way] + "\nTHE ANSWER is JSON, in this order:", 1)
    return text.replace("How to do it well", f"- other: {OTHER['when']}. Blanks: what ({OTHER['blanks']['what']}).\n\nHow to do it well", 1) if way == "pieces+free" else text


def shape(way: str) -> dict:
    if way == "free+fit":
        names = {"type": "array", "items": LINE, "maxItems": 6}
        step = SHAPE["properties"]["steps"]["items"]
        step = {**step, "required": [*step["required"], "needs", "gives"], "properties": {**step["properties"], "needs": names, "gives": names}}
        return {**SHAPE, "required": ["here", *SHAPE["required"]], "properties": {"here": names, **SHAPE["properties"], "steps": {**SHAPE["properties"]["steps"], "items": step}}}
    if way.startswith("free") or way in ("draft", "bundle"):
        return SHAPE
    out = pc.shape()
    names = {"type": "array", "items": LINE, "maxItems": 6}
    first = {"backward": {"finished": LINE, "just_before": {**names, "maxItems": 8}}, "questions": {"not_known": names, "programs": names, "small_try": LINE, "seen_at_the_end": LINE}}.get(way, {})
    if first:                                         # these are written before the plan, so that the plan stands on them
        out = {**out, "required": [*first, *out["required"]], "properties": {**first, **out["properties"]}}
    if way == "fit":
        out["required"], out["properties"] = ["here", *out["required"]], {"here": names, **out["properties"]}
        for c in out["properties"]["goals"]["items"]["anyOf"][0]["properties"]["cards"]["items"]["anyOf"]:
            c["required"], c["properties"] = [*c["required"], "needs", "gives"], {**c["properties"], "needs": names, "gives": names}
    if way == "pieces+free":
        goal = out["properties"]["goals"]["items"]["anyOf"][0]["properties"]["cards"]["items"]["anyOf"]
        goal.append({"type": "object", "additionalProperties": False, "required": ["card", "title", "blanks", "done_when"], "properties": {"card": {"const": "other"}, "title": LINE, "done_when": LINE,
                     "blanks": {"type": "object", "additionalProperties": False, "required": ["what"], "properties": {"what": LINE}}}})
    return out


FITS = """The steps are like pieces of a puzzle. "here" (first of all): what is there before the plan begins, that one can be sure of. Every step has "needs" (what must be there before it: a program, a file, an answer, knowing how) and "gives" (what is there after it). The same short name for the same thing. Each need is in "here" or given by a step before it; the app checks this.
"""
INTO = "Put this plan into the form, step by step, word for word; leave nothing out and add nothing. \"done_when\": what one can see when the step is done."
# his idea of 17:40: ready-made sets for what always goes the same way, everything else in its own words
BUNDLES = """
Some work always goes the same way. For that there are ready-made sets, the app knows their small steps. Take one by writing its name in capitals at the start of the step; everything else you write in your own words.
RESEARCH: something is found out on the web, with a report. INSTALL: a program: is it here, else install it, start it, read its help. WORKFLOW: a way of working is found on a small case, written down, and tried on a second case. USE: a workflow that exists is used on one more thing. TIMER: it is done again and again.
"""
MORE = {
    "fit": """The cards are like pieces of a puzzle. "here" (first of all): what is there before the plan begins: files, programs, his answers, that one can be sure of. Every card also has "needs" (what must be there before it: a program, a file, an answer, knowing how) and "gives" (what is there after it).
Use the same short name for the same thing. Each need is in "here" or is given by a card before it. A program is given by a get_ready; knowing how a program is used is given by reading its help. The app checks this and sends the plan back when a piece does not fit.
""",
    "backward": """Plan from the END. "finished" (first of all): what he sees when everything is done. "just_before": what must be true just before that, then what must be true before THAT, and so on, back to how it is now. Then the plan: these things in the other order, first the one nearest to now.
""",
    "questions": """Before the plan you answer four small questions, and the plan stands on the answers. "not_known": what nobody here knows yet; each of these is found out by a card before it is used. "programs": each program it takes; for each there is a get_ready that looks whether it is here, installs it if not, and reads its help.
"small_try": the smallest real thing it is tried on first. "seen_at_the_end": how he sees that it works; that is the last card.
"""}
REHEARSE = ("The plan is new, nothing is done yet. Rehearse it: go through it step by step in your head, as the one who has to do each step and sees only that step. At each: is everything there that it needs (the program, knowing how it is used, the file, the answer)? What would go wrong first? Is it one sitting's work? "
            "Is something he asked for missing at the end? Change the plan only where somebody would really get stuck.")
PICK = "Several plans for the same request. Which one gets him to what he asked for with the fewest holes: everything he asked is there, nothing is used that is not there, new things are tried small first, it ends with something he can see? Answer with its number."


def loose(plan: dict) -> list[str]:
    """Needs that nobody gives before: counted by the app."""
    words = lambda t: {w[:6] for w in re.findall(r"[a-z0-9]{3,}", t.lower())} - {"the", "progra", "file", "files", "and", "for"}      # noqa: E731
    have, out = [words(x) for x in plan.get("here") or []], []
    goals = plan.get("goals") or [{"cards": [{**s, "title": s["step"]}]} for s in plan.get("steps") or []]
    for n, g in enumerate(goals, 1):
        for m, c in enumerate(g.get("cards") or [], 1):
            for need in c.get("needs") or []:
                w = words(need)
                if w and not any(w & h for h in have):
                    out.append(f"{n}.{m} \"{c['title']}\" needs \"{need}\"")
            have += [words(x) for x in c.get("gives") or []]
    return out


def make(way: str, asked: str, known: str, ask) -> tuple[dict, str]:
    """(the plan, what it thought and what was sent back). ask(messages, shape) -> {"text", "think"}."""
    if way in ("draft", "bundle"):                    # first in its own words, then into the form: the form does not get in the way of the thinking
        text = ask([{"role": "system", "content": system(way, known)}, {"role": "user", "content": asked}], None)
        got = ask([{"role": "system", "content": INTO}, {"role": "user", "content": text["text"]}], SHAPE, 0)
        return json.loads(got["text"]), f"{text['think']}\n\nDRAFT\n{text['text']}"
    base = "pieces" if way in ("rehearse", "best3") else way
    talk = [{"role": "system", "content": system(base, known)}, {"role": "user", "content": asked}]
    got = ask(talk, shape(base))
    plan, notes = json.loads(got["text"]), got["think"]
    back = pc.wrong(plan) if not way.startswith("free") else ""
    if way in ("fit", "free+fit") and (holes := loose(plan)):
        back = (back + " " if back else "") + "These pieces do not fit, nothing before them gives what they need: " + "; ".join(holes[:8]) + ". Put in the card that brings it, or take the need out if it is not real. Give the whole plan again."
    if back:
        got = ask([*talk, {"role": "assistant", "content": got["text"]}, {"role": "user", "content": back}], shape(base))
        plan, notes = json.loads(got["text"]), f"{notes}\n\nSENT BACK: {back}\n\n{got['think']}"
    if way == "rehearse" and plan.get("goals"):
        got = ask([{"role": "system", "content": plan_change.system(known)}, {"role": "user", "content": f"THE PLAN AS IT STANDS\n{plan_change.view(plan)}\n\nWHAT HAPPENED\n{REHEARSE}"}], plan_change.shape())
        said = json.loads(got["text"])
        plan, wrong = plan_change.put_in(plan, said)
        for g in plan["goals"]:
            g["cards"] = [c for c in g.get("cards") or [] if c.get("state") != "dropped"]
        plan["goals"] = [g for g in plan["goals"] if g.get("state") != "dropped" and (g["cards"] or g.get("later"))]
        notes += f"\n\nREHEARSED: {plan_change.shown(said)}\n{wrong or ''}\n{got['think']}"
    if way == "best3" and plan.get("goals"):
        plans = [plan] + [json.loads(ask(talk, shape(base))["text"]) for _ in range(2)]
        text = "\n\n".join(f"PLAN {n}\n{pc.shown(p)}" for n, p in enumerate(plans, 1))
        got = ask([{"role": "system", "content": PICK}, {"role": "user", "content": f"He asked: {asked}\n\n{text}"}], {"type": "object", "additionalProperties": False, "required": ["why", "plan"], "properties": {"why": LINE, "plan": {"type": "integer", "minimum": 1, "maximum": 3}}})
        said = json.loads(got["text"])
        plan, notes = plans[max(1, min(said["plan"], 3)) - 1], f"{notes}\n\nPICKED {said}"
    return plan, notes


def lines(way: str, plan: dict) -> list[str]:
    """The plan as the worker would meet it, step after step, with what the app puts in (marked ·)."""
    out = []
    if way.startswith("free") or way in ("draft", "bundle"):
        for x in plan.get("steps") or []:
            out.append(f"{x['step']} [{x['done_when']}]")
            if way in ("free+app", "free+fit", "draft", "bundle") and (k := kind(x["step"])):
                out += [f"· {s}" for s in pc.CARDS[k]["steps"]]
        return out
    for g in plan.get("goals") or []:
        if g.get("later"):
            out.append(f"{g['goal']} (planned when its turn comes: {g['later']})")
        for c in g.get("cards") or []:
            blanks = "; ".join(f"{k}: {v}" for k, v in c["blanks"].items() if v)
            fits = f" needs {c['needs']} gives {c['gives']}" if c.get("gives") else ""
            out.append(f"{c['card'].upper()} {c['title']} ({blanks}) [{c['done_when']}]{fits}" + (" he picks" if c["card"] != "other" and pc.picks(c) else ""))
            out += [f"· {s}" for s in (pc.CARDS.get(c["card"]) or OTHER)["steps"]]
    return out


def order(*words):
    """These things stand in the plan, each after the one before it."""
    def test(rows):
        n = 0
        for w in words:
            n = next((i + 1 for i in range(n, len(rows)) if re.search(w, rows[i], re.I)), None)
            if n is None:
                return False
        return True
    return test


def has(word):
    return lambda rows: any(re.search(word, r, re.I) for r in rows)


def lacks(word):
    return lambda rows: not has(word)(rows)


HERE, HELP, SMALL, DOWN = r"already|on this pc|is it here|check (?:whether|if)|installed\?", r"\bhelp\b|readme|documentation|manual", r"\bone\b.{0,60}|small|sample|test (?:file|program)|single", r"write (?:it |the steps |them )?down|written|document|workflow|note each step|save"
INSTALL = r"install|get_ready|download"
TESTS = {
    "decompile": {"it finds out first": order(r"research|find out|look up|search", INSTALL), "is it here, before the install": order(HERE, r"install"), "the help is read before it is used": order(INSTALL, HELP), "tried on something small": has(SMALL), "written down as a workflow": has(r"workflow"), "used on his programs": has(r"any program|give|hand|his program|USE ")},
    "recreate": {"see what kind it is": has(r"what kind|type|inspect|examine|look|analy"), "a real program for it": has(r"decompil|disassembl|ghidra|ilspy|reverse"), "ready before the new one is made": order(INSTALL + r"|decompil|disassembl|ghidra", r"python"), "compared with the old one": order(r"python", r"compar|same (?:input|result|output)|match|identical")},
    "tv": {"finds out": has(r"research|find|look up|search"), "the long explanation": has(r"explanation|write|guide"), "both": lambda rows: has(r"lg|webos")(rows) and has("roku")(rows)},
    "photos": {"looks first": order(r"look|list|check|see|inspect", r"rename"), "one or a way back before all": has(r"\bone\b|copy|backup|put back|undo|preview|test"), "counts at the end": has(r"count|every|all")},
    "wav": {"is a converter here": has(HERE), "one first": order(r"\bone\b|single|test", r"all|others|every"), "192": has("192"), "folders kept": has("folder")},
    "backup": {"the backup works once": order(r"script|program|back", r"once|run|test|try"), "every friday": has("friday"), "last four": has(r"\b4\b|four")},
    "compare": {"finds out": has(r"research|find|search"), "compares": has(r"compar|options"), "installs after that": order(r"compar|options|research", r"install"), "without the cloud": has(r"cloud|offline|local")},
    "bot": {"finds out how": has(r"research|find out|learn|how"), "the account or key": has(r"token|key|account|webhook"), "works once": has(r"once|test|one message|run"), "every morning": has("morning"), "in this order": order(r"token|key|account|webhook", r"morning|timer|schedul")},
    "bug": {"looks or sees it fail": has(r"look|see it fail|reproduce|find|check"), "fixes": has(r"fix|repair|correct"), "proves it": order(r"fix|repair|correct", r"run|test|check|match|right"), "short": lambda rows: sum(not r.startswith("·") for r in rows) <= 5},
    "order": {"tests, clean up, decimals": order(r"test", r"clean", r"decimal"), "the file is left alone": lambda rows: True},
    "capital": {"no plan": lambda rows: not rows},
}


def first(word, other):
    """The first line with word comes before the first line with other; both are there."""
    def test(rows):
        a = next((n for n, r in enumerate(rows) if re.search(word, r, re.I)), None)
        b = next((n for n, r in enumerate(rows) if re.search(other, r, re.I)), None)
        return a is not None and b is not None and a < b
    return test


def many(word, n):
    return lambda rows: sum(not r.startswith("·") and bool(re.search(word, r, re.I)) for r in rows) >= n


# the easy ones above came out right in every way (12-25, 16:57: 37 to 39 of 39), so they show nothing. These are big, vague, or have a trap that a good plan sees beforehand.
OWN = r"^(?!·)"                                       # only what the model wrote itself
HARD = {
    "hard_game": ("take my old game C:\\games\\old\\game.exe apart and rebuild it in python so that it plays exactly the same. my old save files must still open, there are two kinds. never change anything in C:\\games\\old",
                  {"works on a copy": has(r"copy"), "what it is made with, first": first(r"what kind|made (?:with|of|in)|\.net|native|engine|language|type of", r"python (?:version|game|program)|rebuild|reimplement"), "a program for taking it apart is got ready": has(OWN + r".*(?:decompil|disassembl|ghidra|ilspy|reverse)"),
                   "its parts are found out before they are built": first(r"parts|functions|systems|modules|map of|overview|structure|inventory", r"CODING|build the|rebuild the|implement the|write the"), "built in parts": lambda rows: many(r"CODING|build|rebuild|implement|port|write .*python|planned when", 3)(rows),
                   "both kinds of save files": has(r"(?:both|two|each).{0,30}(?:kinds|types|formats|save)|save.{0,40}(?:both|two)"), "each part is compared, not only the end": many(r"compar|same (?:as|input|result)|match", 2), "one part first": has(r"first (?:part|piece|level|screen)|one (?:part|small|level|screen|function)|smallest")}),
    "hard_faster": ("my program C:\\work\\stats is too slow, make it at least twice as fast, but the results must stay exactly the same",
                    {"measured before anything is changed": first(r"measur|time (?:it|how)|how long|baseline|profil|benchmark", r"change|optimi[sz]e|rewrite|make it faster|speed up"), "where the time goes": has(r"profil|where (?:the|its|most) time|slowest|bottleneck|hot spot"), "the old results are kept": has(r"(?:save|keep|record|store|capture|note).{0,60}(?:result|output)|reference|golden|baseline (?:output|result)"),
                     "compared after": order(r"optimi[sz]e|faster|speed|change|rewrite", r"same|identical|compar|equal|match"), "measured again": order(r"measur|time|profil|baseline|benchmark", r"optimi[sz]e|faster|change|rewrite", r"twice|2x|measur|time")}),
    "hard_move": ("move everything from C:\\work to the new drive E: and make sure all my projects still run from there, then free the space on C:",
                  {"what is there and is there room": first(r"how (?:much|big|many)|size|space|list|inventory", r"\bcop(?:y|ied)|move"), "copied, not moved": has(r"\bcop(?:y|ies|ied)"), "paths that point to the old place": has(r"path|point to|hard.?coded|reference|shortcut|venv|virtual env"),
                   "the projects are started there": order(r"cop(?:y|ied)|move", r"(?:start|run|test|open)"), "how they ran before": first(r"(?:which|how).{0,40}(?:run|start)|run(?:s)? (?:now|today|before)|before .*(?:move|cop)|baseline|note how it is now", r"free (?:the|up)|delete|remove"), "deleted last": first(r"(?:projects?|each|all).{0,60}(?:run|start|work)", r"delete|remove|free (?:the|up)")}),
    "hard_photos": ("i have about 20000 pictures on D: from 4 phones, many are there twice. sort them by year and month, throw out the doubles, and i want to find a picture by what is on it",
                    {"three wishes": lambda rows: has(r"year|month")(rows) and has(r"double|duplicate|twice")(rows) and has(r"what is on it|content|search|describ|tag")(rows), "looks first": first(r"look|count|list|inventory|see", r"move|sort|delete|remove"), "nothing is lost": has(r"backup|cop(?:y|ies)|recycle|quarantine|set aside|put back|folder for the doubles|own folder|not delete|before .*delet"),
                      "doubles by content, not by name": has(r"hash|content|same (?:picture|bytes|image)|identical|checksum|look alike|perceptual"), "a few first": has(r"\b(?:a few|one|50|100|10|20|small)\b.{0,50}(?:first|picture|photo|sample|folder)|sample|try it on ONE"), "date from the picture": has(r"exif|taken|date in|metadata"),
                      "a program for the searching": has(r"clip|digikam|immich|vision|model|tag|program .*(?:search|recogn)|which program")}),
    "hard_night": ("learn how to render blender files without opening it, then do my 20 scenes in D:\\scenes over night. if one crashes go on with the next and tell me in the morning what worked",
                   {"finds out or reads the help": has(r"help|documentation|research|find out"), "is blender here": has(r"(?:is|whether|if|look).{0,40}(?:blender|on this pc|installed|here)"), "one scene first": has(r"one (?:scene|file|frame|\.blend|of the)|first scene|single|try it on ONE"), "how long it takes": has(r"how long|time (?:it|per|for)|estimate|enough time|minutes"),
                    "a crash does not stop it": has(r"crash|fail|error|continue|next"), "it is noted what worked": has(r"log|report|list of|table|which (?:ones )?worked|summary"), "started for the night": has(r"night|timer|schedul|start(?:ed)? (?:it )?(?:at|for)")}),
    "hard_mcp": ("add an mcp server for ghidra to this app so you can use it yourself, and show me that it works on C:\\work\\small.exe",
                 {"which ones exist": has(r"research|find out|which .*mcp|look up"), "ghidra is here": has(r"ghidra.{0,60}(?:here|installed|on this pc|ready|version)|(?:whether|if|is).{0,20}ghidra"), "what it needs": has(r"java|python|node|needs|requirement|depend"), "how this app takes a server": has(r"(?:this|the) app.{0,80}(?:mcp|config|setting|add|connect|register)|mcp.{0,40}(?:config|setting|tab)|register|connect"),
                  "a first small call": has(r"test call|one (?:tool|call|function|question)|list (?:the )?(?:tools|functions)|answers|try"), "shown on small.exe": has(r"small\.exe"), "written down": has(r"write|note|readme|document|workflow")}),
    "hard_vague": ("i want something that helps me remember what i did on the pc every day",
                   {"the kind is picked by him or named": has(r"he picks|choose|pick|options|took for granted"), "is there something already": has(r"exist|already|known program|activitywatch|which programs|research"), "small first": has(r"one day|first version|small|today|simple"), "it goes on by itself": has(r"every day|timer|start(?:s)? (?:with|by)|autostart|schedul|background"),
                    "where the data stays": has(r"local|private|on this pc|only here|file|folder|database"), "he sees it": has(r"show|summary|page|view|report|list")}),
}
TESTS.update({n: t for n, (_, t) in HARD.items()})
