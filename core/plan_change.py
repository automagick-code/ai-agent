"""A plan that is under way: how the planner sees it, what it may change, and the app putting that in (docs/8-WORKING-PLANS.md). The planner never writes the whole plan again: a big one has hundreds of steps. It says what changes, by number.
A plan here: {"project", "asked", "rules", "goals": [{"goal", "covers", "later"?, "cards": [{"card", "title", "blanks", "done_when", "state"?, "result"?, "tried"?}], "state"?, "result"?}]}. state: "" (still to come), open, done, not done.
Numbers: 2 = the second goal, 2.3 = its third card."""
from __future__ import annotations

import copy

from . import alike, plan_cards as pc

KINDS = {"add_before": "new cards before this card", "add_after": "new cards after this card or, with the number of a goal, at the end of that goal", "instead": "new cards in the place of this card (another way, or cut into pieces)",
         "again": "this finished or failed card is done once more, because something was wrong or is known better now", "drop": "this card or goal is not needed any more", "new_goal": "a new goal after this goal", "fill": "the cards of a goal that was left open until now"}
ROLE = """You are the planner. A job is under way after a plan, somebody else does the steps. You get the plan as it stands and WHAT HAPPENED. You say what has to change in the plan, and only that. The app does everything else: it keeps the place, goes to the next step, gives a failed step its first tries.

What you may change, always with the number of the place:
{kinds}
The cards:
{cards}

How to do it well
- Everything goes as planned: "changes" stays empty. That is the usual answer. A result that fits the plan changes nothing.
- Something changes: only the steps that it touches. All other steps stay as they are. What is done stays done, unless what happened shows that it was wrong.
- Then look FURTHER ON, past the next step: which later steps or goals does the news say something about? What they must know goes to them as a note, or it is forgotten: whoever does that step sees only that step. A later step that does not fit any more is changed now.
- A step failed: find the cause in the real error text first. Something is missing: add_before what brings it. The way is wrong: instead, with another way that was not tried yet. The thing it stands on was wrong (a choice, a finding): again for that one, and what hangs on it. It is too big: instead, in pieces. Never the same thing once more with the same words.
- Nothing is left to try, or only the user can say it: a card choose with who "he", with what he can choose from.
- "You decide" leaves you the way: which tool, which order, which name. Never the facts. A price, date, number, name or file that is not there is not made up, also not as a sample in its place: the steps that need it are dropped or wait, the others go on, and what is missing stands in "means".
- He wants something new: it gets its place where it fits, and it goes into "wishes" word for word. He only asks something: answer it in "means" as well as you can; that is no wish and changes nothing.
- A program that is needed now and was never got ready needs a get_ready, also when it only stands inside of a workflow.
- A goal that was left open and has its turn now: fill, with what was found out by then, up to its end. Is it big, with many parts: one goal for each part. The cards of the first part come with fill, every other part is a new_goal at the same number, in the order in which they need each other, the comparison of the whole last. Never put a big work into one card.
- A way of working that was found is a workflow. It is used on a new thing with the card use, one card for one thing, never by writing its steps again. A thing needed something that the workflow does not have (another program, another way for another kind): the workflow learns it now, so that the next thing goes through at once. A fault in the workflow itself is mended in the workflow (one card workflow that says what is new in it, its steps are inside), so that the next time it is right.
- No card only for running the tests, for checking or for a last look: that stands in "done_when" of the card it belongs to. A test HE asked for in his own words keeps its card.
- The new cards of "instead" bring everything the old card was to bring, also what gets written down or kept at the end.
- Think at most ten short lines: what is new, what is the cause, which numbers it touches. Do not tell the plan again. Then write the answer.

THE ANSWER is JSON with these four, in this order:
"means": one plain sentence for the user: what the news is and what it does to the plan.
"wishes": what the user himself just said that he wants to have done, word for word. Else [].
"notes": [] or a list of {"at", "note"}: facts from this news that a LATER step or goal needs, with names, numbers and commands. Nothing that is only about the step that is done.
"changes": [] or a list of {"do", "at", "why", "cards"}. "at" is a number of the plan like "3.1", or "4" for a goal. "why" is one sentence. "again" and "drop" have no cards, "new_goal" also has "goal", its name in a few words, and "at" is the number of a goal that is there already: the new one comes after it. All numbers are those of the plan as you see it.
Example, after "Step 2.2 failed: the converter does not know .heic files, the free tool heif-convert does":
{"means": "The converter can not read .heic, so a second tool is needed before the pictures can be done.", "wishes": [], "notes": [{"at": "3.1", "note": "the .heic pictures are turned into .jpg first with heif-convert"}], "changes": [{"do": "add_before", "at": "2.2", "why": "the converter does not know .heic", "cards": [{"card": "get_ready", "title": "heif-convert", "blanks": {"what": "heif-convert, free", "for": "reading the .heic pictures"}, "done_when": "it turns one .heic into a .jpg"}]}]}
"""


# ways of asking, to be compared (tasks/plan_try.py): "" = as it is
MORE = {"": "", "rules": """- Poor decisions to look for in every piece of news, also when the step "worked": something is made or installed though it is there already; a program of its own was made for what a known program does; a program is used without its help having been read; one step holds the work of weeks; a fix was made but stands in no workflow. Such a thing is changed now.
""", "doubt": ""}


def system(known: str = "", way: str = "") -> str:
    return ROLE.replace("- Think at most ten", MORE[way] + "- Think at most ten").replace('"wishes": what the user', ('"doubt": the poorest decision you see in the plan or in this news, in one sentence: made or installed though it is there, an own program where a known one exists, help not read, a step far too big, a fix that stands in no workflow. None: "none". What you name here is changed below.\n"wishes": what the user' if way == "doubt" else '"wishes": what the user')).replace("{kinds}", "\n".join(f"- {k}: {v}" for k, v in KINDS.items())).replace("{cards}", pc.told()) + (f"\nKnown already: {known}\n" if known else "")


def shape(way: str = "") -> dict:
    line, cards = {"type": "string", "minLength": 3}, {"type": "array", "items": {"anyOf": pc.card_shapes()}, "minItems": 1, "maxItems": 40}      # a list of 12 things and room for 8: the rest was squeezed into the last card, or came one by one with a question after each (12-27)

    def thing(**has) -> dict:
        return {"type": "object", "additionalProperties": False, "required": list(has), "properties": has}
    at = {"type": "string", "pattern": "^[0-9]{1,3}(\\.[0-9]{1,3})?$"}
    ways = [thing(do={"type": "string", "enum": ["add_before", "add_after", "instead", "fill"]}, at=at, why=line, cards=cards), thing(do={"type": "string", "enum": ["again", "drop"]}, at=at, why=line),
            thing(do={"const": "new_goal"}, at=at, why=line, goal={"type": "string", "minLength": 3, "maxLength": 120}, cards=cards)]
    return thing(means=line, **({"doubt": line} if way == "doubt" else {}), wishes={"type": "array", "items": line, "maxItems": 6}, notes={"type": "array", "items": thing(at=at, note=line), "maxItems": 8}, changes={"type": "array", "items": {"anyOf": ways}, "maxItems": 10})


TRIES = 4                                             # so often one thing may fail, however its cards are called
GIVEN_UP = ("Step {at} was tried {n} times in all, each try is listed under it, and none worked. The app gives it up: no other way for it now. Say what becomes of the rest: drop only the steps that can not be done without it, everything else goes on. "
            "Can he decide something that would help (another program, leaving it out, doing one thing by hand)? Then a card choose for him in its place (instead), with what he can choose from.")
LAST = "Every step of the plan is done. Before he is told so: go through what he asked for, one by one, also what he said later. Is something of it not there in the results? Then add what is missing. Is all of it there: no changes, and in \"means\" what he has now."
TURN = ("Step {at} is about to begin, nothing of it is done yet. Look only at its size. One worker does it in one go, in at most an hour or two. Does it fit: no changes. A word or name that changes in the whole project is ONE call of a tool, however many files: it fits. Is it far more, with many parts or hundreds of functions or files: cut it now. "
        "instead at {at} with the first part, and a new_goal for each other part in the order in which they need each other, the comparison of the whole last.")
SIGN = {"done": "done", "not done": "NOT DONE", "open": "<== HERE", "dropped": "not needed"}


def view(plan: dict, room: int = 24000) -> str:
    """The plan for the planner: every goal in a line; the goal where the work is, and what is still to come, with their cards. What is done far back: only the result of the goal."""
    goals = plan.get("goals") or []
    here = next((n for n, g in enumerate(goals) if any(c.get("state") == "open" for c in g.get("cards") or [])), next((n for n, g in enumerate(goals) if g.get("state") != "done"), len(goals)))
    out = [f"PROJECT {plan.get('project')}", "HE ASKED FOR: " + "; ".join(f"{n}. {a}" for n, (a, _) in enumerate(pc.asked(plan), 1))] + [f"RULE: {r}" for r in plan.get("rules") or []]

    ways = [f'- "{c["title"]}" (step {n}.{m}): {c.get("result") or ""}' for n, g in enumerate(goals, 1) for m, c in enumerate(g.get("cards") or [], 1) if c["card"] == "workflow" and c.get("state") == "done"]
    if ways:
        out += ["WORKFLOWS THAT ARE THERE (for the card use):", *ways, "THE STEPS"]

    def card(n, m, c, short) -> str:
        blanks = "; ".join(f"{k}: {v}" for k, v in (c.get("blanks") or {}).items() if v)
        tail = f" [{SIGN[c['state']]}]" if c.get("state") else ""
        return (f"   {n}.{m} {c['card']}: {c['title']}" + ("" if short else f" ({blanks}) Complete when: {c.get('done_when', '')}") + tail + (f" RESULT: {c['result']}" if c.get("result") else "") +
                "".join(f"\n        {k}: {t}" for k in ("know", "tried") for t in c.get(k) or []))
    for n, g in enumerate(goals, 1):
        far = n - 1 < here - 1
        out.append(f"{n}. {g['goal']}" + (f" [{SIGN[g['state']]}]" if g.get("state") else "") + (f" [left open, waits for: {g['later']}]" if g.get("later") and not g.get("cards") else "") + (f" RESULT: {g['result']}" if g.get("result") else "") + "".join(f"\n   know: {k}" for k in g.get("know") or []))
        if not far or not g.get("result"):
            out += [card(n, m, c, c.get("state") == "done" or n - 1 > here + 1) for m, c in enumerate(g.get("cards") or [], 1)]
    text = "\n".join(out)
    return text if len(text) <= room else text[:room // 2] + "\n   ...\n" + text[-room // 2:]


def find(plan: dict, at: str):
    """(goal, card or None) for a number, ValueError with words for the model when it is not there."""
    goal, _, card = str(at).partition(".")
    goals = plan.get("goals") or []
    if not goal.isdigit() or not 0 < int(goal) <= len(goals):
        raise ValueError(f"there is no goal {goal}, the plan has 1 to {len(goals)}")
    g = goals[int(goal) - 1]
    if not card:
        return g, None
    cards = g.get("cards") or []
    if not 0 < int(card) <= len(cards):
        raise ValueError(f"there is no step {at}, goal {goal} has {len(cards)}")
    return g, cards[int(card) - 1]


def put_in(plan: dict, said: dict, cut: bool = False) -> tuple[dict, list[str]]:
    """(the new plan, what could not be put in, in words for the model). All numbers mean the plan BEFORE the changes. Done work is never thrown away. cut: these are the parts of a step that was too big: they are not asked for their size once more."""
    new, wrong, todo = copy.deepcopy(plan), [], []
    for c in said.get("changes") or []:
        try:
            if c["do"] == "new_goal":                 # it often gives the number the new one will have: then it goes to the end, nothing is lost (story of 12-25)
                c = {**c, "at": str(min(int(c["at"].split(".")[0]) or 1, len(new["goals"]))), "goal": c["goal"].splitlines()[0]}
            todo.append((c, *find(new, c["at"])))
        except ValueError as exc:
            wrong.append(f"{c['do']} at {c['at']}: {exc}")
    for x in said.get("notes") or []:                 # facts for later steps: whoever does them sees them there
        try:
            g, card = find(new, x["at"])
        except ValueError:                            # the number of a step that its own changes bring: the goal keeps it
            g, card = new["goals"][min(int(x["at"].split(".")[0]) or 1, len(new["goals"])) - 1], None
        (card if card is not None else g).setdefault("know", []).append(x["note"])
    made: list = []
    for c, g, card in todo:                           # a new card in the place of one that failed carries on its tries, or it goes round for ever (story of 12-25: 3.4 to 3.9, two ways in turn)
        if c["do"] == "instead" and card is not None and card.get("tried"):
            for x in c["cards"]:
                x["tried"] = list(card["tried"])
    replaced = {c["at"] for c, _, card in todo if c["do"] == "instead" and card is not None}
    ended = [alike.parts(x.get("title")) for g in plan.get("goals") or [] for x in g.get("cards") or [] if x.get("state") in ("not done", "dropped")]

    def worn(x: dict) -> bool:
        """Three times it was put in and given up or dropped: the same card once more brings nothing (test "bikes" 12-27: one question eight times, for a file that was not there)."""
        a = alike.parts(x.get("title"))
        return sum(1 for b in ended if a[1] == b[1] and alike.overlap(a[0], b[0]) >= .7) >= 3
    going = {id(card) for c, _, card in todo if c["do"] in ("instead", "drop") and card is not None}
    ahead = [alike.parts(x.get("title")) for g in new["goals"] if g.get("state") != "dropped" for x in g.get("cards") or [] if not x.get("state") and id(x) not in going and x["card"] != "use"]

    def twice(x: dict) -> bool:
        """The same card is still to come, or came with this very answer (test "school" 12-27: one step cut into four parts, and each part once more as a goal of its own; then every one of them was cut again, ten rounds, four minutes)."""
        a = alike.parts(x.get("title"))
        if x["card"] == "use" or len(a[0]) < 3:
            return False
        there = any(a[1] == b[1] and alike.overlap(a[0], b[0]) >= .9 for b in ahead)
        ahead.append(a)
        return there
    for c, g, card in todo:
        do, fresh = c["do"], [{**x, "know": [c["why"]], **({"sized": "cut"} if cut else {})} for x in c.get("cards") or [] if not worn(x) and not twice(x)]
        if do in ("new_goal", "fill") and not fresh or do == "instead" and c.get("cards") and not fresh and cut:
            continue
        if do == "again" and c["at"] in replaced:
            continue                                  # there are new cards in its place already
        if do == "fill" and card is not None:
            do = "instead"
        cards = g.setdefault("cards", [])
        if do == "new_goal":
            place = next(i for i, x in enumerate(new["goals"]) if x is g) + sum(1 for x in made if x is g)      # several after the same goal keep their order
            made.append(g)
            new["goals"].insert(place + 1, {"goal": c["goal"], "covers": [], "cards": fresh})
        elif do == "fill":
            if any(x.get("state") for x in cards):
                wrong.append(f"fill at {c['at']}: this goal has steps that were begun already, use add_after")
                continue
            g["cards"] = fresh
            g.pop("later", None)
        elif do == "add_after" and card is None:
            cards.extend(fresh)
            g.pop("later", None)
        elif do == "drop" and card is None:
            g["state"] = "done" if g.get("state") == "done" else "dropped"
        elif card is None and fresh:                  # before or instead of a goal: its cards that are still to come make room, nothing done is lost
            waits = [x for x in cards if x.get("state") not in ("done", "not done", "dropped")]
            if do == "instead" and len(fresh) * 2 < len(waits):      # one new card for a whole goal: "answer the egg question" stood in the place of ten steps of work (trips, 12-27). It comes first, the others stay
                wrong.append(f"instead at {c['at']}: that is a whole goal with {len(waits)} steps still to do; the new ones were put before them")
                place = next(i for i, x in enumerate(cards) if x is waits[0])
                cards[place + (waits[0].get("state") == "open"):place + (waits[0].get("state") == "open")] = fresh
                continue
            if do == "instead":
                for x in cards:
                    x.update({} if x.get("state") in ("done", "not done") else {"state": "dropped", "result": c["why"]})
            cards[0 if do == "add_before" else len(cards):0 if do == "add_before" else len(cards)] = fresh
            g.pop("later", None)
        elif card is None:
            wrong.append(f"{do} at {c['at']}: that is a goal, give the number of a step, like {c['at']}.1")
        else:
            place = next((i for i, x in enumerate(cards) if x is card), len(cards) - 1)
            if do == "add_before":
                cards[place:place] = fresh
            elif do == "add_after":
                cards[place + 1:place + 1] = fresh
            elif do == "instead":
                if card.get("state") == "not done" and not any(pc.picks(x) for x in fresh):
                    wrong.append(f"instead at {c['at']}: this was tried {len(card.get('tried') or [])} times and is given up. Only a card choose for him, or go on without it")
                    continue
                if card.get("state") == "done":
                    pass                              # what is done stays, the new ones come after it
                else:
                    card.update(state="dropped", result=c["why"])
                cards[place + 1:place + 1] = fresh
            elif do == "drop":
                if card.get("state") == "done":
                    continue                          # it is done, there is nothing to drop
                card.update(state="dropped", result=c["why"])
            elif do == "again":
                card.update(state="", tried=[*(card.get("tried") or []), f"{card.get('result') or 'done'} (once more, because {c['why']})"], result="")
    for g in new["goals"]:                            # something new in a goal that was done: it is open again
        if g.get("state") == "done" and any(not c.get("state") for c in g.get("cards") or []):
            g["state"] = ""
    new["asked"] = [*(new.get("asked") or []), *({"what": w, "gives": "an answer"} for w in said.get("wishes") or [])]
    return new, wrong


def shown(said: dict) -> str:
    out = [f"IT MEANS: {said.get('means')}"] + ([f"DOUBT: {said['doubt']}"] if said.get("doubt") else []) + [f"NEW WISH: {w}" for w in said.get("wishes") or []] + [f"NOTE for {x['at']}: {x['note']}" for x in said.get("notes") or []]
    for c in said.get("changes") or []:
        out.append(f"* {c['do']} at {c['at']}" + (f" \"{c['goal']}\"" if c.get("goal") else "") + f", because {c['why']}")
        out += [f"     {x['card'].upper()}: {pc.words(x)}" + ("  [HE PICKS]" if pc.picks(x) else "") for x in c.get("cards") or []]
    return "\n".join(out + ([] if said.get("changes") else ["(nothing changes)"]))
