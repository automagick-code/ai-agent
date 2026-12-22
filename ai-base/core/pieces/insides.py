"""What a piece really does, in a few plain lines for the Pieces page: "1 App: Runs the tests. 2 Model: Finds the cause." Made from the steps the
driver would walk (chain.steps); only the wording stands here. A step this list does not know shows its own title.
A line is {who: app | model | you | "", text, again: true = not a step of its own but what happens when it does not work, sub: [lines]}."""
from __future__ import annotations

import re

from ..workplan import flows
from . import chain
from .piece_words import GIVES, title_of

RUNS, SEARCH = "Runs the tests.", ["Searches the web, again with other words when that is needed.", "Opens the best pages and notes each fact with its web address."]
# how a step's title begins -> its line(s); ("app", text) = somebody else does this part than the step itself says
PLAIN: tuple[tuple[str, list], ...] = (
    ("Run the tests to see which fail", ["Runs the tests to see what fails. If nothing fails, it goes by the problem you described."]),
    ("Find the cause of each failing", ["Finds the cause in the code."]),
    ("Fix the code for each problem", ["Repairs it."]),
    ("Run the tests again", ["Runs the tests again."]),
    ("Look at the project:", ["Looks at your project: what is there already, and what has to change."]),
    ("Design it: which files", ["Plans what to write and how to test it."]),
    ("Design it:", ["Makes the plan."]),
    ("Build the feature", ["Writes the code."]),
    ("Write tests for the new feature", ["Writes tests that show whether it works."]),
    ("Write tests:", ["Writes tests that show whether it works."]),
    ("Write the test(s)", ["Writes the tests you asked for."]),
    ("Run all the tests", [RUNS]),
    ("Find every place the change", ["Finds every place the change touches."]),
    ("Make the change in every", ["Changes all of them."]),
    ("Run the tests to see the current", ["Runs the tests, if there are some, to see how things are now."]),
    ("Run the tests", ["Runs the tests, if there are some."]),
    ("The app runs the project's tests", [RUNS]),
    ("See the current state", ["Looks at how things are now."]),
    ("Decide the actions", ["Decides what to install, remove or set."]),
    ("Carry out the actions", ["Does it, one thing after the other."]),
    ("See the state again", ["Looks again: is it as you wanted?"]),
    ("Find the data file", ["Finds the data file and what each column holds."]),
    ("Compute each figure", ["Picks the figures that answer your question.", ("app", "Calculates them (the model never does the sums itself)."), "Says what they mean."]),
    ("Find the places in the files that answer", ["Searches your files for the places that answer it."]),
    ("Work out the answer", ["Reads them and writes the answer, with the file each part comes from."]),
    ("Find where the problem", ["Finds where in your files the problem comes from."]),
    ("Find what the user wants to know", ["Finds it in your files."]),
    ("Show why it happens", ["Explains how that leads to what you see."]),
    ("Read what the new file needs", ["Reads what it needs from your files."]),
    ("Check the new file", ["Checks that the file is there. A Python script is also checked for typing mistakes."]),
    ("Read the input", ["Reads the file you want in another form."]),
    ("List the questions this research", ["Breaks it up into 2 to 5 questions."]),
    ("For each question, search the web", ["Searches the web for each question, several times with different words.", "Opens the best pages and notes each fact with its web address."]),
    ("For each question, find the places", ["Finds the places in your files that answer each question."]),
    ("Answer each question", ["Answers each question from them."]),
    ("Check the doc", ["Checks that the file is there and that every source it names exists."]),
    ("List the candidates", ["Lists the options those pages name, with their good and bad sides."]),
    ("Check the facts", ["Compares what the pages say: what is sure, and what only one page claims."]),
    ("Is one option clearly best", ["Picks the best one. When it depends on your taste or budget, it asks you."]),
    ("Find what the decision rests on", ["Looks at how your project does it today."]),
    ("Compare the options against", ["Compares the options and recommends one."]),
    ("Find the facts the message", ["Finds the facts the message needs."]),
    ("Draft the message", ["Writes the message."]),
    ("Show the user the whole draft", ["You read it and say yes, or what to change. The app never sends it."]),
    ("Which setting or memory", ["Works out which setting you mean, or what to remember or forget."]),
    ("Show the user exactly what will", ["You see exactly what will change and say yes or no."]),
    ("The app makes the change", ["Makes the change and checks that it is there."]),
    ("Find in the files:", ["Searches your files for it."]),
    ("Work out:", ["Works it out from what is known so far."]),
    ("Search the web:", SEARCH),
    ("Decide:", ["Compares what is known and picks one. When it depends on you, it asks you."]),
    ("Change:", ["Makes the change in your files."]),
    ("Write the file:", ["Writes the file."]),
    ("Write the text:", ["Writes the text."]),
    ("Run it and keep", ["Runs it and keeps what it prints."]),
    ("List the parts", ["Writes the list of parts."]),
    ("Write what the user should read", ["Writes the result for you in plain words."]),
    ("Deep research:", [("model", "Breaks it up into many small questions."), "Searches the web and opens page after page.",
                        ("model", "Takes out the facts that count."), "Checks that each one really stands on its page.",
                        ("model", "Looks for what is still missing, and searches again."), ("model", "Writes a report with all its sources. This takes 20 to 60 minutes.")]),
)


def say(text: str) -> str:
    """Words of a step as the page shows them."""
    return " ".join(str(text or "").replace("{what}", "the subject").replace("{item}", "this part").split())


def blanks(command: str) -> str:
    """ffmpeg -i "{file}" -> ffmpeg -i "<file>" """
    return re.sub(r"\{(\w+)\}", lambda m: "<" + m[1].replace("_", " ") + ">", str(command or "")).replace("<what>", "<your words>")


def _known(title: str) -> list | None:
    if re.match(r"Write .{1,90} as the user asked", title):
        return ["Writes the file."]
    if re.match(r"Write .{1,90} from those answers", title):
        return ["Writes the file, with the source of each point."]
    return next((lines for start, lines in PLAIN if title.startswith(start)), None)


def _tool(step: dict, card: dict) -> list[dict]:
    way = (step["ways"] or [{}])[0]
    args = way.get("args") or {}
    runs = str(args.get("command") or (args.get("name") if way.get("tool") == "tool" else way.get("tool")) or "").replace("__", ": ")
    out = [{"who": "you", "text": "You are asked for your yes first."}] if card.get("careful") else []
    out.append({"who": "app", "text": f"Runs {blanks(runs)}"})
    more = len(step["ways"]) - 1
    if more or any(w.get("fixes") for w in step["ways"]):
        out.append({"who": "", "again": True, "text": "Does not work? " + (f"The app tries {more} other way{'s' if more > 1 else ''}. " if more else "It tries a known fix. ") + "Then the model looks for the mistake, and in the end it asks you."})
    elif step.get("fail") == "ask":
        out.append({"who": "", "again": True, "text": "Does not work? The model looks for the mistake and it runs again, up to 2 times. Then it asks you."})
    return out


def _block(step: dict, cards: dict, after_tests: bool) -> list[dict]:
    block = step["block"]
    held = chain.body(block)
    if "each" in block:
        return [{"who": "app", "text": f"Goes through the list, at most {block['max']} parts. For each part:", "sub": of_rows(held, cards)}]
    uses = [r.get("use") for r in held]
    more = " Then it hunts for the cause once more." if block.get("detour") else ""
    if after_tests and uses == ["change_files", "run_tests"]:
        return [_again(block["max"], more)]
    till = "you say yes" if block["until"] == "yes" else "the tests pass" if uses[-1:] == ["run_tests"] else "the check at the end is good"
    return [{"who": "app", "text": f"Repeats this until {till}, at most {block['max']} times:", "sub": of_rows(held, cards)}] + (
        [{"who": "", "again": True, "text": "Still not right after that? It does this once, then tries again:", "sub": of_rows(block["detour"], cards)}] if block.get("detour") else [])


def _again(rounds: int, more: str = "") -> dict:
    return {"who": "", "again": True, "text": f"Still wrong? The model repairs it and the app checks again, up to {rounds} times.{more} Then it asks you."}


def of_steps(steps: list[dict], cards: dict) -> list[dict]:
    out, tested = [], False
    for step in steps:
        if step.get("block"):
            out += _block(step, cards, tested)
            tested = False
            continue
        card, title = cards.get(step["piece"]) or {}, step["title"]
        tested = step["app"] == "tests"
        if step.get("ways"):
            out += _tool(step, card)
            continue
        if step.get("blanks"):
            need = [str(card["in"][b].get("about") or b).rstrip(".") for b in step["blanks"]]
            out.append({"who": "model", "text": "Reads your words and fills in: " + "; ".join(need) + "."})
            continue
        who = "you" if step["kind"] == "ask" else "app" if step["app"] else "model"
        if title.startswith("Ask the user: "):
            out.append({"who": "you", "text": f"You are asked: \"{say(title[14:])}\""})
            continue
        for line in _known(title) or [say(title.split(" -- for: ")[0]).rstrip(". ") + "."]:
            out.append({"who": line[0], "text": line[1]} if isinstance(line, tuple) else {"who": who, "text": line})
        if step["rules"].get("fail") == "repair":
            out.append(_again(flows.FIX_ROUNDS))
    return out


def of_rows(rows: list[dict], cards: dict, wired: list[dict] | None = None) -> list[dict]:
    """The lines for these real rows. wired: they as chain.check gave them within the whole workflow (what is filled from where)."""
    wired = wired or chain.check(rows, cards)[0]
    out, plain = [], []

    def flush():
        if plain:
            out.extend(of_steps(chain.steps([dict(r, **{"from": {}}) for r in plain], cards), cards))
            plain.clear()
    for row in wired:
        card = cards.get(row.get("use"))
        if card and "chain" in card["do"] and card.get("by") != "app":     # a workflow of the user's own: its steps, each in one line
            flush()
            from . import plan
            steps = plan.look(plan.fold(card["do"]["chain"], cards), cards)["steps"]
            out += [{"who": _whole(steps, str(i)), "text": plan.sentence(r, cards)} for i, r in enumerate(plan.fold(card["do"]["chain"], cards))]
        elif card or chain.body(row):
            plain.append(row)
    flush()
    return out


def _whole(steps: dict, at: str) -> str:
    """Who does a whole step: app, model, you, or both (app and model)."""
    found = set()

    def go(lines):
        for line in lines:
            found.add(line["who"])
            go(line.get("sub", []))
    for path, view in steps.items():
        if path == at or path.startswith(at + "."):
            go(view["lines"])
    found -= {""}
    return next(iter(found)) if len(found) == 1 else "both"


def gives(rows: list[dict], cards: dict) -> str:
    """What the steps after it can use."""
    last = next((r for r in reversed(rows) if chain.out_card(r, cards)), None)
    if last is not None and "each" in last:
        return "all the parts, done"
    return GIVES.get(chain.out_card(last or {}, cards).get("out"), "the result")


__all__ = ["PLAIN", "of_rows", "of_steps", "gives", "say", "title_of"]
