"""The kinds of work a plan is made of (docs/8-WORKING-PLANS.md). FIRST TRY, only used by tasks/plan_try.py: which cards there are, and what stands in them, comes out of the tests.
The model picks cards and fills the blanks. The small steps inside are put in by the app; the model is not asked for them."""
from __future__ import annotations

# name: when it is taken, the blanks {name: what goes in}, the steps the app puts in, and where it waits for him by itself
CARDS = {
    "look": {"when": "something here has to be understood first: why a file, a program or this PC behaves as it does, what a program does", "blanks": {"what": "what is looked at: the file, program or place", "question": "what must be known at the end"},
             "steps": ["look at the real thing: open it, start it, read its log", "say what the cause or the answer is and show the line or number that proves it"]},
    "research": {"when": "something has to be found out on the WEB before one can go on, or the user wants to know something in depth",
                 "blanks": {"question": "what must be known at the end", "for": "what it is needed for"},
                 "steps": ["look what this project and this PC know about it already", "search with several different words and read about {pages} pages, makers' own pages first", "write one report: the answer first, what is not certain, all addresses"]},
    "choose": {"when": "there is more than one way or program and it matters which, or he wants to see the options", "blanks": {"what": "what is chosen", "counts": "what makes one better, in the user's words", "who": "he or you"},
               "steps": ["compare two to four real options by what counts", "recommend one, and say why not the others"], "pick": True},
    "get_ready": {"when": "a program, library, tool or account has to be there: found on this PC or installed", "blanks": {"what": "what must be there", "for": "for which later step"},
                  "steps": ["look whether it is on this PC already", "not there: say what would be installed and from where", "install it (the app asks him for his yes), start it once, read its own help"]},
    "coding": {"when": "a program, script, web page or tool is made, changed or repaired", "blanks": {"what": "what it does or what is wrong", "where": "folder or file, if known", "right_when": "what one can see when it works"},
               "steps": ["look what is there already, and whether a finished program does it", "something is broken: see it fail first", "write or change it in small parts", "it behaves differently now: add a small test for that, with unittest unless the project uses pytest already; none for a tiny script of one use", "run it and the project's tests; a new test fails on the old program", "say in the README how it is used"]},
    "write": {"when": "a text, document, table or message is the result", "blanks": {"what": "what it is", "for": "who reads it", "from": "what it is made from"}, "steps": ["collect what goes in", "write it", "read it against what was asked"]},
    "run": {"when": "something that exists already is done with files, programs or the PC: convert, sort, rename, take apart, set up", "blanks": {"what": "what is done", "on": "which files or things", "with": "which program, if known"},
            "steps": ["note how it is now, so that it can be put back", "try it on ONE and look at the result", "then on all the others", "check the count and a few results"]},
    "workflow": {"when": "a way of working is to be found once and used again and again", "blanks": {"for": "which kind of job", "example": "a small real case to try it on"},
                 "steps": ["do the small case by hand, step by step, and note each step that worked", "write the steps down in workflows/NAME.md: what it is for, what it needs, the exact commands with blanks, what to do when it fails", "run that plan once on another small case", "mend what did not fit"]},
    "use": {"when": "a workflow that is there already is used on one more thing", "blanks": {"workflow": "its name", "on": "the thing it is used on"},
            "steps": ["go through the workflow in its order, one step after the other", "a step does not fit this thing: mend it, and note what was different", "at the end: what came out, and what the workflow should learn from it"]},
    "other": {"when": "none of the others fits: said in your own words", "blanks": {"what": "what is done, understood alone"}, "steps": ["look what is there already", "do it, small things first", "look at the result yourself"]},
    "timer": {"when": "something is done later or again and again. This app has the clock (the tool timer): it reminds him, runs a plain command by itself, or has the worker do a job then. Make no program just for that; one that is needed anyway does the thing ONCE each time it is started, without a clock of its own", "blanks": {"what": "what is done each time", "when": "when or how often", "tell": "when the user is told"}, "steps": ["do it once now and show the result", "set the timer"]},
}

ROLE = """You are the planner. You make the plan for a job; somebody else does the work, one step at a time, and sees only the step it is at. You do no work yourself and use no tools.

First write down, one by one, everything the user ASKED for ("asked": "what" in his words, and what it "gives": an answer, a text, something made or changed, or something done), and what he said must hold all the time, like "do not touch that file" ("rules": only things he said himself, mostly there are none; never the lines of this text). Then the plan.

A plan is a short list of GOALS. A goal is something the user would call a result. Each goal has one or more CARDS, in the order they are done. The cards there are:
{cards}

How to do it well
- Take the user at his word: every thing he asks for has its place, nothing he did not ask for is added. His own order counts.
- Every goal says in "covers" the numbers of the things asked that it is for. Every thing asked is covered. A text he wants to have is a card of its own (write), the finding out before it does not replace it.
- The plan goes to the END of what he asked for, also when the middle is not known yet: the last goals are there too, with "later".
- As few goals and cards as will do. One small thing is one goal with one card. A question that is answered in one go is no plan: goals empty, note "no plan needed". Do not answer it yourself, that is done right after you, with a look at the web.
- Before a card that needs a program, or a way of working nobody here knows yet, there is a card that finds it out or gets it ready. Do not plan to build what exists already.
- What can not be known yet is not planned in detail: make it a goal with "later" (what it waits for) and no cards. It gets its own plan when its turn comes, with what was found out by then.
- Decide each thing once. Two ways are about as good: take the shorter one and go on.
- Opening files and looking around is no card; every card begins with that by itself.
- Asking for his yes before something is installed, bought, sent or deleted is done by the app. It is no card and no question.
- Card choose: "who" is "he" when he wants to pick or it is a matter of taste, "you" when he said to just take the best.
- "done_when": something one can SEE: a file, a program that starts, a number, his yes. Never "it is understood".
- You ask him nothing now. What a card can find out, a card finds out. What only he can say (a matter of taste, which game, which town) is a card choose with "who": "he", at the place where it is needed. Everything else is taken the usual way and said in "note".
- A plan exists already: change only what he asks for, everything else stays word for word.
- Think short: go through his words once, give each its card, write the plan down. Do not go back over it. It is a first plan, he can change it.

THE ANSWER is JSON, in this order: "project" (its name, a few words), "asked" (a list of {"what", "gives"}; gives is one of: "an answer" = he wants to know something, "a text" = he wants something to read, "something made or changed" = a program, a file, a workflow, "something done" = installed, converted, set up, kept going),
"rules" (mostly []), "goals" (a list; each has "goal", "covers" and either "cards" or "later"; each card has "card", "title", "blanks", "done_when"), "note" (one or two sentences for him).
"""

EXAMPLES = """
Two examples
User: my photos in D:\\cam are a mess, sort them into folders by month, and do that every sunday from now on
Plan: goal "photos sorted by month" with card run (what: move each photo into a folder for its month, on: D:\\cam, done_when: every photo stands in a month folder and the count is the same); goal "stays sorted" with card timer (what: the same for new photos, when: every sunday, tell: only when something went wrong, done_when: the timer stands in the list).
User: i want to make music videos out of my songs automatically but no idea how
Plan: goal "know how it can be done" with cards research (question: which programs can make a video from a song without a person clicking) and choose (what: the way to do it, counts: automatic, free if possible, who: he); goal "it works for one song" with cards get_ready (what: the chosen program) and workflow (for: song to video, example: one short song, done_when: one finished video he can play); goal "all songs" with later: "until one song works".
"""


def told() -> str:
    return "\n".join(f"- {n}: {c['when']}. Blanks: {', '.join(f'{k} ({v})' for k, v in c['blanks'].items())}." for n, c in CARDS.items())


def system(examples: bool = True, known: str = "") -> str:
    return ROLE.replace("{cards}", told()) + (f"\nKnown already: {known}\n" if known else "") + (EXAMPLES if examples else "")


# what he gets at the end -> the cards of which at least one must be there for it
GIVES = {"an answer": set(CARDS), "a text": {"write", "workflow", "coding"}, "something made or changed": {"coding", "write", "run", "workflow", "timer", "get_ready", "use"}, "something done": {"run", "use", "coding", "timer", "get_ready", "workflow", "write", "choose"}}


def asked(plan: dict) -> list[tuple[str, str]]:
    return [(a.get("what", ""), a.get("gives", "an answer")) if isinstance(a, dict) else (str(a), "an answer") for a in plan.get("asked") or []]


def card_shapes() -> list[dict]:
    """One for each card, with its own blanks."""
    text, line = {"type": "string"}, {"type": "string", "minLength": 3}

    def thing(**has) -> dict:
        return {"type": "object", "additionalProperties": False, "required": list(has), "properties": has}
    return [thing(card={"const": n}, title=line, blanks=thing(**{b: {"type": "string", "enum": ["he", "you"]} if b == "who" else text for b in c["blanks"]}), done_when=line) for n, c in CARDS.items()]


def shape() -> dict:
    """What an answer may look like. Written so that a goal has cards or says what it waits for, never both and never nothing (12-25: plans that broke off after the first goal, empty titles)."""
    text, line = {"type": "string"}, {"type": "string", "minLength": 3}
    gives = {"type": "object", "additionalProperties": False, "required": ["what", "gives"], "properties": {"what": line, "gives": {"type": "string", "enum": list(GIVES)}}}
    texts = {"type": "array", "items": line, "maxItems": 12}

    def thing(**has) -> dict:
        return {"type": "object", "additionalProperties": False, "required": list(has), "properties": has}
    covers = {"type": "array", "items": {"type": "integer"}, "maxItems": 12}
    goals = [thing(goal=line, covers=covers, cards={"type": "array", "items": {"anyOf": card_shapes()}, "minItems": 1, "maxItems": 8}), thing(goal=line, covers=covers, later=line)]
    return thing(project=line, asked={**texts, "items": gives}, rules=texts, goals={"type": "array", "items": {"anyOf": goals}, "maxItems": 10}, note=text)


def wrong(plan: dict) -> str:
    """What is missing in a plan, in words for the model; "" = nothing. Only what can be counted."""
    goals, out = plan.get("goals") or [], []
    if not goals:
        return ""
    for n, (what, gives) in enumerate(asked(plan), 1):
        mine = [g for g in goals if n in (g.get("covers") or [])]
        if not mine:
            out.append(f'{n}. "{what}" has no goal')
        elif not any(g.get("later") for g in mine) and not {c["card"] for g in mine for c in g.get("cards") or []} & GIVES.get(gives, set(CARDS)):
            out.append(f'{n}. "{what}" has only cards that find out or choose, none that brings {gives} (cards for that: {", ".join(sorted(GIVES[gives]))}; or a goal with "later")')
    return "Something is missing in your plan: " + "; ".join(out) + ". Give the whole plan again, up to the end of what he asked for." if out else ""


def picks(card: dict) -> bool:
    return bool(CARDS[card["card"]].get("pick")) and (card.get("blanks") or {}).get("who") != "you"


def words(card: dict) -> str:
    """A card as the text of a step: understood alone, by one who does not see the plan."""
    more = card.get("blanks") or {}
    if str(more.get("what") or "").startswith(card["title"].rstrip(".")):      # the same words twice
        card = {**card, "title": str(more["what"]).rstrip("."), "blanks": {k: v for k, v in more.items() if k != "what"}}
    blanks = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in (card.get("blanks") or {}).items() if v and k != "who")
    know = "".join(f" Known already: {k}" for k in card.get("know") or [])
    return f"{'Research: ' if card['card'] == 'research' else ''}{card['title']}. {blanks + '. ' if blanks else ''}Complete when: {card['done_when']}{know}"


def start(s) -> str:
    rules = "".join(f"\n- {x}" for x in s.path()[0].get("rules") or ())
    return "[The app] A plan is made for this. You get its steps one at a time." + (f" This holds in every step:{rules}" if rules else "") + f"\n{s.brief()}"


def how(node: dict, usual) -> str:
    """What the app says about a step of a plan; every other step gets the usual (core/stack_kinds.py)."""
    card = node.get("card")
    if node.get("short"):
        return node["short"]                          # its small steps came in this job already (core/plan_parts.py)
    if node.get("planned") or node.get("parted") or card == "goal":
        return ""                                     # his whole wish may say "research": that is a card now, not the way for every step
    if card == "later":
        return f"This part was left open until now ({node.get('waits_for')}). Look at what came out before it. It takes several things: add_steps, in their order, up to the point where the user has what he asked for. It takes one thing: just do it."
    if card not in CARDS or card == "research":
        return usual(node)
    steps = CARDS[card]["steps"] + (["write him the options and your recommendation, ask him which one, and call nothing: he answers"] if node.get("pick") else [])
    return "How this kind of step is done here:\n" + "\n".join(f"{n}. {x}" for n, x in enumerate(steps, 1))


def shown(plan: dict, steps: bool = False) -> str:
    """The plan as he would read it."""
    out = [f"PROJECT {plan.get('project')}"] + [f"ASKED {n}: {a} ({g})" for n, (a, g) in enumerate(asked(plan), 1)] + [f"RULE: {r}" for r in plan.get("rules") or []]
    for n, g in enumerate(plan.get("goals") or [], 1):
        out.append(f"{n}. {g['goal']}" + (f"   (planned when its turn comes, waits for: {g['later']})" if g.get("later") else ""))
        for m, c in enumerate(g.get("cards") or [], 1):
            blanks = "; ".join(f"{k}: {v}" for k, v in (c.get("blanks") or {}).items() if v)
            out.append(f"   {n}.{m} [{'HE PICKS' if picks(c) else 'go'}] {c['card'].upper()}: {c['title']}  ({blanks})  DONE WHEN {c['done_when']}")
            if steps:
                out += [f"        - {s}" for s in CARDS[c["card"]]["steps"]]
    return "\n".join(out + ([f"NOTE: {plan['note']}"] if plan.get("note") else []))
