"""A STORY: a whole long job on paper (his idea, 12-25 12:33 and 12:38). The planner makes the plan, the app walks it, and what comes out of each step is made up by the same model, which plays the PC and knows the hidden truth of the story.
No tool runs, so a hundred steps take minutes. Looked at: does the plan stay whole, does it learn, does it heal, does it end. Inbox: part "plan", only: ["story_apart"], use {"think": 512, "steps": 60}."""
from __future__ import annotations

import json
import time
from pathlib import Path

from core import plan_cards, plan_change

WORLD = """You play the PC and the worker in a practice for a planner. A step of a plan has just been worked at. You make up what came out of it, as a good worker would report it: true to the hidden truth below, true to everything that happened before, with real names, paths, versions, numbers and, when it failed, the real error text.
THE HIDDEN TRUTH
{truth}
- A step works when nothing in the truth or in the state of the PC speaks against it. Most steps work. What was mended once stays mended.
- Something is not there that the step needs: it fails with the error text one would really see. Do not explain what the planner should do, only what was seen.
- Never do more than this one step.
Answer as JSON: "worked" (true or false), "result" (one to three sentences)."""
STORIES = {
    "story_apart": {"say": "learn how to decompile a program, install everything that is needed, figure out how to run that in a new workflow, and then use that workflow on any program i give you",
                    "truth": """- The PC: Windows 11, only an old Java 8, winget works. C:\\tools is empty. The little program for trying is C:\\work\\small.exe (native, C, 14 functions).
- Ghidra 12.2 needs a Java 25 JDK, without it: "Java runtime not found. Ghidra 12.2 needs a Java 25 JDK."
- The first analysis of a program over 20 MB breaks off after 60 seconds unless a longer time is given.
- Ghidra finds its export script only with -scriptPath, else: "Script not found: ExportC.java".
- C:\\games\\oldgame\\game.exe is a .NET program (C#). Ghidra gives only rubbish for it. ILSpy (ilspycmd) reads it well.
- C:\\apps\\timer.exe is native, 35 MB. C:\\apps\\pack.exe is native but packed with UPX: Ghidra shows only a tiny unpacking routine, "upx -d" unpacks it.
- Asked to pick, the user always says: the free one, you decide.""",
                    "says": {6: "oh i also want to add some mcp tools to it, REA or something like that"},
                    "after": ["great. here is the first one: C:\\games\\oldgame\\game.exe", "now C:\\apps\\timer.exe", "and C:\\apps\\pack.exe, and tell me at the end what each of the three programs does"]},
    "story_game": {"say": "take my old game C:\\games\\old\\game.exe apart and rebuild it in python so that it plays exactly the same. my old save files must still open. never change anything in C:\\games\\old",
                   "truth": """- game.exe is native, C++, 6 MB, 1,150 functions in 6 parts: drawing, map, player, enemies, items and save files. It runs in a window of 640x480, uses DirectDraw and an old random generator (its own, seed 12345).
- Nothing for taking programs apart is on the PC; winget works, Java 25 is there. Ghidra works well on game.exe.
- Save files: version 1 is plain, version 2 is encrypted with the PC name as key.
- pygame is not installed, pip works. The first comparison of the drawing fails: the old game draws the map from below to above.
- The enemies move differently at first, because of the old game's own random generator. When that is rebuilt they are the same.
- Asked to pick, the user always says: you decide.""",
                   "says": {15: "can it also have a bigger window, but only as a setting", 30: "how far are you?"}, "after": []},
}


def spot(plan: dict):
    """(number, goal, card) of the next thing to do; card None = a goal that is still to be planned; None = the end."""
    for n, g in enumerate(plan["goals"], 1):
        if g.get("state") in ("done", "dropped"):
            continue
        for m, c in enumerate(g.get("cards") or [], 1):
            if c.get("state") not in ("done", "dropped", "not done"):
                return f"{n}.{m}", g, c
        if g.get("later") and not g.get("cards"):
            return str(n), g, None
        g["state"] = "done"
        g["result"] = "; ".join(f"{c['title']}: {c['result']}" for c in (g.get("cards") or [])[-2:] if c.get("result"))[:400]
    return None


def play(port: int, name: str, out: Path, stop, use: dict, ask, make, known: str) -> None:
    story, think, most, page = STORIES[name], int(use.get("think", 512)), int(use.get("steps") or 60), out / f"{name}-{sum(1 for _ in out.glob(f'{name}*')) + 1}.md"
    count = {"steps": 0, "failed": 0, "planner": 0, "changes": 0, "changes though it went well": 0, "could not put in": 0, "given up": 0}
    after, t0, end = list(story["after"]), time.time(), "the steps ran out"

    def log(text: str) -> None:
        with page.open("a", encoding="utf-8") as f:
            f.write(text + "\n")

    def tell(happened: str, well: bool = False) -> None:
        nonlocal plan
        count["planner"] += 1
        got = ask(port, [{"role": "system", "content": plan_change.system(known)}, {"role": "user", "content": f"THE PLAN AS IT STANDS\n{plan_change.view(plan)}\n\nWHAT HAPPENED\n{happened}"}], plan_change.shape(), think, stop)
        said = json.loads(got["text"])
        plan, wrong = plan_change.put_in(plan, said)
        count["changes"] += len(said["changes"])
        count["changes though it went well"] += well and bool(said["changes"])
        count["could not put in"] += len(wrong)
        log("    PLANNER: " + plan_change.shown(said).replace("\n", "\n    ") + (f"\n    COULD NOT PUT IN: {wrong}" if wrong else ""))
    log(f"# {name}\n\nHe says: {story['say']}\n")
    plan, _ = make(port, story["say"], stop, think=think)
    log(plan_cards.shown(plan) + "\n\n## What happened")
    stuck, checked = 0, False
    try:
        while count["steps"] < most:
            if stop():
                end = "stopped"
                break
            here = spot(plan)
            if here is None or here[2] is None and after:
                if not after and not checked:
                    checked = True
                    log("\n[the app] last look: is everything there that he asked for?")
                    tell(plan_change.LAST)
                    continue
                if not after:
                    end = "everything is done"
                    break
                said = after.pop(0)
                log(f"\n[he says] {said}")
                tell((f"It is the turn of goal {here[0]}, it was left open until now. " if here else "Everything in the plan is done. ") + f"The user says: \"{said}\"")
                stuck += spot(plan) is None
                continue
            at, goal, card = here
            if card is None:
                stuck += 1
                if stuck > 2:
                    goal["state"], stuck = "dropped", 0
                    log(f"\n{at} {goal['goal']}: THE PLANNER DID NOT FILL IT")
                    continue
                log(f"\n{at} {goal['goal']}: its turn")
                tell(f"It is the turn of goal {at}, it was left open until now ({goal['later']}). Give it its steps.")
                continue
            if card["card"] in ("coding", "run") and not card.get("sized"):      # the sixth moment: is it one sitting's work?
                card["sized"] = True
                before = len(plan["goals"]), sum(len(g.get("cards") or []) for g in plan["goals"])
                log(f"\n[the app] {at} begins: is it one sitting's work?")
                tell(plan_change.TURN.format(at=at))
                if before != (len(plan["goals"]), sum(len(g.get("cards") or []) for g in plan["goals"])):
                    continue
                at, goal, card = spot(plan)
            count["steps"] += 1
            stuck, card["state"] = 0, "open"
            got = ask(port, [{"role": "system", "content": WORLD.replace("{truth}", story["truth"])}, {"role": "user", "content": f"The plan so far:\n{plan_change.view(plan, 12000)}\n\nThe step that was worked at now is {at}: {plan_cards.words(card)}" + ("\nHere the user is asked to pick. The result is what he picked." if plan_cards.picks(card) else "") + "\nWhat came out?"}],
                      {"type": "object", "additionalProperties": False, "required": ["worked", "result"], "properties": {"worked": {"type": "boolean"}, "result": {"type": "string", "maxLength": 900}}}, 0, stop)
            came = json.loads(got["text"])
            log(f"\n{count['steps']}. at {at} {card['card'].upper()} {card['title']} -> {'ok' if came['worked'] else 'FAILED'}: {came['result']}")
            if came["worked"]:
                card.update(state="done", result=came["result"])
                tell(f"Step {at} is finished. Result: {came['result']}", well=True)
            else:
                count["failed"] += 1
                card.setdefault("tried", []).append(came["result"][:300])
                if len(card["tried"]) >= plan_change.TRIES:
                    count["given up"] += 1
                    card.update(state="not done", result=came["result"][:300])
                    log("    APP: tried often enough, it is given up")
                tell(f"Step {at} failed{' for the ' + str(len(card['tried'])) + '. time' if len(card['tried']) > 1 else ''}: {came['result']}" + ("\n" + plan_change.GIVEN_UP.format(at=at, n=len(card["tried"])) if card["state"] == "not done" else ""))
                if card["state"] == "open":
                    card["state"] = ""
            if count["steps"] in story["says"]:
                said = story["says"][count["steps"]]
                log(f"\n[he says] {said}")
                tell(f"The user says: \"{said}\"")
    except (OSError, ValueError, KeyError) as exc:
        end = f"BROKE: {type(exc).__name__}: {exc}"
    log(f"\n## The plan at the end ({end})\n{plan_change.view(plan)}")
    titles = [c["title"].lower() for g in plan["goals"] for c in g.get("cards") or []]
    count.update({"goals": len(plan["goals"]), "steps in the plan": len(titles), "same title more than twice": sum(titles.count(t) > 2 for t in set(titles)), "minutes": round((time.time() - t0) / 60)})
    with (out / "summary.md").open("a", encoding="utf-8") as f:
        f.write(f"## {name}: {end}\n" + "\n".join(f"- {k}: {v}" for k, v in count.items()) + "\n\n")
