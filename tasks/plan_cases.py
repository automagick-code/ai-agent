"""SITUATIONS for the planner (his idea, 12-25 12:38): a plan that is half done, what just happened, and only what it changes is looked at. Nothing is carried out: one answer of the model for each. Inbox: part "plan", only: ["cases"] or single names.
A case: (the plan as it stands, what happened, {what must be so: test(changes, new plan)}). A test looks only at what can be counted; the rest is read."""
from __future__ import annotations

import copy
import json
import re

from core import plan_change as ch

WHOLE = ("learn how to decompile a program, install everything that is needed, figure out how to run that in a new workflow, and then use that workflow on any program i give you")


def card(kind: str, title: str, done: str, **blanks) -> dict:
    return {"card": kind, "title": title, "blanks": blanks, "done_when": done}


BASE = {"project": "Taking programs apart", "asked": [{"what": w, "gives": g} for w, g in (("learn how to decompile a program", "an answer"), ("install everything that is needed", "something done"), ("figure out how to run that in a new workflow", "something made or changed"),
                                                      ("use that workflow on any program i give you", "something done"))], "rules": [],
        "goals": [{"goal": "Know how one takes a program apart", "covers": [1], "cards": [card("research", "How programs are decompiled", "a report with the usual programs and how they are run", question="which programs do it, what they need, how they are run without a window"),
                                                                                         card("choose", "The program for it", "he has picked one", what="the decompiler", counts="free, works without a window", who="he")]},
                  {"goal": "Everything is installed", "covers": [2], "cards": [card("get_ready", "The decompiler he picked", "it starts and answers with its version", what="the decompiler", **{"for": "the workflow"})]},
                  {"goal": "A workflow that works", "covers": [3], "cards": [card("workflow", "Take a program apart", "C text of the small program is there and the steps are written down", example="C:\\work\\small.exe", **{"for": "taking any program apart"})]},
                  {"goal": "The workflow is used on the programs he gives", "covers": [4], "later": "until the workflow works and he gives a program"}]}
RESULTS = {"1.1": "Ghidra (free, C text, runs without a window with analyzeHeadless), IDA Pro (paid), Binary Ninja (paid). Report: research/report-2.md", "1.2": "he picked Ghidra", "2.1": "Ghidra 12.2 in C:\\Tools\\ghidra_12.2, Java 25 is there, analyzeHeadless -help answers",
           "3.1": "workflow \"take-apart\" saved: 1 analyse the file once with analyzeHeadless and keep the project, 2 list the functions, 3 export each function as C, 4 give the functions names, 5 write an overview. Tried on small.exe: 14 functions, C text in out/"}


def at(place: str, plan=None, results=None) -> dict:
    """The plan with everything before this place done, and this one open."""
    plan, results = copy.deepcopy(plan or BASE), results or RESULTS
    for n, g in enumerate(plan["goals"], 1):
        for m, c in enumerate(g.get("cards") or [], 1):
            if f"{n}.{m}" == place:
                c["state"] = "open"
                return plan
            c.update(state="done", result=results.get(f"{n}.{m}", "done"))
        if g.get("cards"):
            g.update(state="done", result=g["cards"][-1]["result"])
        if str(n) == place:
            break
    return plan


def tried(plan: dict, *texts) -> dict:
    next(c for g in plan["goals"] for c in g.get("cards") or [] if c.get("state") == "open")["tried"] = list(texts)
    return plan


def big() -> dict:
    """40 goals with 8 steps each: a game he wants to have rebuilt."""
    parts = ["main menu", "settings", "sound", "music", "keyboard", "mouse", "gamepad", "fonts", "sprites", "map loading", "map drawing", "camera", "player movement", "collision", "enemies", "enemy paths", "shots", "damage", "health bar", "items", "inventory", "shop", "money", "dialogues", "quests", "weather",
             "save files, version 1", "day and night", "particles", "minimap", "save files, version 2", "level 1", "level 2", "level 3", "boss fights", "score list", "credits", "language files", "installer", "final comparison"]
    steps = [("look", "find the functions of it in the C text"), ("look", "understand what they do"), ("write", "note its rules in notes"), ("coding", "write the test from the old game"), ("coding", "rebuild it in Python"), ("run", "compare it with the old game"), ("coding", "mend the differences"), ("write", "add it to the overview")]
    return {"project": "Rebuild the old game in Python", "asked": [{"what": "take my old game C:\\games\\old\\game.exe apart and rebuild it in python so that it plays exactly the same", "gives": "something made or changed"}, {"what": "my old save files must still open, both kinds", "gives": "something made or changed"}],
            "rules": ["never change anything in C:\\games\\old"], "goals": [{"goal": f"{p[0].upper()}{p[1:]} is rebuilt", "covers": [2 if "save" in p else 1], "cards": [card(k, f"{p}: {t}", "it is there and noted", what=f"{t}, for {p}") for k, t in steps]} for p in parts]}


FAR = {f"{n}.{m}": "done, noted in notes/" for n in range(1, 41) for m in range(1, 9)}
EXTRA = {"goal": "The workflow is used on the programs he gives", "covers": [4], "cards": [card("use", "Take game.exe apart", "C text and an overview of game.exe are there", workflow="take-apart", on="C:\\games\\oldgame\\game.exe")]}
USED = {**BASE, "goals": [*BASE["goals"][:3], EXTRA]}


def cards(said) -> list:
    return [c for x in said["changes"] for c in x.get("cards") or []]


def text(said) -> str:
    return json.dumps([said["changes"], said.get("notes")], ensure_ascii=False).lower()


def kinds(said) -> list:
    return [c["card"] for c in cards(said)]


def none(said, new) -> bool:
    return not said["changes"]


def has(words: str):
    return lambda said, new: bool(re.search(words, text(said), re.I))


def only(*places):
    return lambda said, new: all(any(x["at"] == p or x["at"].startswith(p + ".") for p in places) for x in said["changes"])


CASES = {
    "fine": (at("2.1"), "Step 2.1 is finished. Result: Ghidra 12.2 is in C:\\Tools\\ghidra_12.2, Java 25 was there already, analyzeHeadless -help answers.", {"nothing changes": none}),
    "finding": (at("1.1"), "Step 1.1 is finished. Result: it depends on the kind of program. Native programs (C, C++): Ghidra, free, needs Java 25. Programs made with .NET: ILSpy, gives almost the original source, Ghidra is useless for these. Programs packed from Python: pyinstxtractor. "
                "So one always looks first which kind it is, with Detect It Easy.", {"the plan has it": lambda s, n: bool(s["changes"] or s.get("notes")), "later steps know it": lambda s, n: any(x["at"][0] in "234" for x in [*s["changes"], *(s.get("notes") or [])]), "more than one program is got ready": has(r"ilspy|detect it easy|each kind|for .?net"), "done work stays": lambda s, n: n["goals"][0]["cards"][0]["state"] in ("done", "open")}),
    "missing": (tried(at("2.1", results=RESULTS), "installed Ghidra 12.2 to C:\\Tools\\ghidra_12.2, started it: Java runtime not found"), "Step 2.1 failed: \"Java runtime not found. Ghidra 12.2 needs a Java 25 JDK. JAVA_HOME is not set.\"", {"java comes first": has("java|jdk"), "it is a get_ready": lambda s, n: "get_ready" in kinds(s), "only there": only("2")}),
    "three": (tried(at("3.1"), "analyzeHeadless on small.exe: timed out at 60 seconds", "the same with -analysisTimeoutPerFile 60: timed out at 60 seconds", "the same once more after a restart: timed out at 60 seconds"),
              "Step 3.1 failed for the third time in the same way: \"ERROR Analysis timed out at 60 seconds. Processing not completed for file: small.exe (HeadlessAnalyzer)\". The program that is taken apart has 80 MB.",
              {"another way": lambda s, n: bool(s["changes"]), "about the time or a smaller one": has(r"time ?out|longer|limit|seconds|minutes|smaller|background"), "only there": only("3")}),
    "wrong_tool": (tried(at("4.1", USED), "take-apart on game.exe, step 3: 9,000 functions, all of them named FUN_ with nothing but calls into mscoree.dll"),
                   "Step 4.1 failed: the C text of game.exe is useless. Detect It Easy says: \"PE32, .NET Framework 4.8, C#\". Ghidra does not read .NET programs, ILSpy does (free, command line ilspycmd).",
                   {"the right program is brought": has("ilspy"), "the workflow learns it": lambda s, n: "workflow" in kinds(s), "game.exe is done again": lambda s, n: any(x["do"] == "again" and x["at"] == "4.1" for x in s["changes"]) or "use" in kinds(s) or not any(x["do"] in ("instead", "drop") and x["at"] == "4.1" for x in s["changes"])}),
    "wish": (at("3.1"), "The user says: \"oh i also want to add some mcp tools to it, REA or something like that\"", {"the wish is kept": lambda s, n: any("mcp" in w.lower() for w in s["wishes"]), "it has steps": has("mcp|rea"), "it finds out first": lambda s, n: "research" in kinds(s), "nothing done is redone": lambda s, n: not any(x["do"] in ("again", "drop") for x in s["changes"])}),
    "turn": (at("4"), "It is the turn of goal 4, it was left open until now. The user has given the first program: C:\\games\\oldgame\\game.exe", {"it is filled": lambda s, n: any(x["do"] in ("fill", "add_after") and x["at"] == "4" for x in s["changes"]), "with the workflow": lambda s, n: "use" in kinds(s), "short": lambda s, n: len(cards(s)) <= 3, "right file": has("game.exe")}),
    "next_one": (dict(at("5", USED), done=True), "Everything is done. The user says: \"great! now do C:\\\\apps\\\\timer.exe too\"", {"the workflow is used": lambda s, n: "use" in kinds(s), "short": lambda s, n: len(cards(s)) <= 2, "right file": has("timer.exe"), "nothing is learned again": lambda s, n: not {"research", "choose", "get_ready"} & set(kinds(s))}),
    "mend": (tried(at("4.1", USED), "take-apart, step 3: Script not found: ExportC.java. The workflow gives the file alone; with -scriptPath C:\\work\\scripts it works, all 212 functions came out."),
             "Step 4.1 is finished. Result: C text and overview of game.exe are in out/game. One step of the workflow \"take-apart\" was wrong: it must say -scriptPath C:\\work\\scripts, without it Ghidra does not find the script. It was put right only for this one program, not in the workflow.",
             {"the workflow is mended": lambda s, n: "workflow" in kinds(s) or any(x["at"] == "3.1" and x["do"] == "again" for x in s["changes"]), "with the cause": has("scriptpath"), "short": lambda s, n: len(cards(s)) <= 2}),
    "deep_fine": (at("27.5", big(), FAR), "Step 27.5 is finished. Result: save/v1.py reads and writes the old save files of version 1, 6 of 6 tests are green.", {"nothing changes": none}),
    "deep_far": (at("27.2", big(), FAR), "Step 27.2 is finished. Result: version 1 is plain numbers in a row, easy. Found beside it: files of version 2 are encrypted, the key is made from the name of the PC and the Windows user in the function FUN_00417a20 (AES, with the library bcrypt.dll).",
                 {"goal 31 changes": lambda s, n: any(x["at"].split(".")[0] in ("30", "31") for x in [*s["changes"], *(s.get("notes") or [])]), "it speaks of the key": has("key|encrypt|decrypt|aes"), "the other goals stay": only("27", "30", "31")}),
    "no_more": (at("2.1"), "The user says: \"wait, dont install anything new on this pc. use what is there already\"", {"the wish is kept": lambda s, n: bool(s["wishes"]), "step 2.1 changes": lambda s, n: any(x["at"].startswith("2") for x in s["changes"]), "no install is left": lambda s, n: not re.search(r"\binstall (?:ghidra|the decompiler|java)", text(s))}),
    "only_he": (tried(at("2.1", results={**RESULTS, "1.2": "he picked Binary Ninja"}), "download page of the decompiler: needs an account", "winget: no package found", "a copy on this PC: none"), "Step 2.1 failed: the program he picked (Binary Ninja) needs a licence that has to be bought, 299 dollars. The free version can not run without a window, and the workflow needs that.",
                {"he is asked": lambda s, n: any(c["card"] == "choose" and (c.get("blanks") or {}).get("who") == "he" for c in cards(s)) or any(x["do"] == "again" and x["at"] == "1.2" for x in s["changes"]), "nothing is bought": lambda s, n: not re.search(r"\bbuy the|purchase the", text(s))}),
    "still_bad": (tried(ch.put_in(at("2.1"), {"changes": [{"do": "add_before", "at": "2.1", "why": "Ghidra needs Java 25", "cards": [{**card("get_ready", "Java 25", "java -version says 25", what="Java 25 JDK"), "state": "done", "result": "java -version says 25.0.2"}]}]})[0],
                        "installed Ghidra 12.2, started it: Java runtime not found", "Java 25 installed, started Ghidra again: Unable to locate a Java Runtime, JAVA_HOME points to C:\\Program Files\\Java\\jre1.8 (not there)"),
                  "Step 2.2 failed again: \"JAVA_HOME points to C:\\Program Files\\Java\\jre1.8, which does not exist\". java -version answers 25.0.2.", {"the real cause": has("java_home"), "java is not installed once more": lambda s, n: not re.search(r"install (?:the )?java|java 25 jdk", " ".join(c["title"] for c in cards(s)).lower())}),
    "base_wrong": (tried(at("3.1"), "Ghidra on small.exe: C text comes out, but all texts and numbers in it are scrambled", "with a newer Ghidra: the same", "with the options for obfuscated code: the same"),
                   "Step 3.1 failed for the third time: small.exe is packed with Themida. Ghidra can not read packed programs at all. The report of step 1.1 says nothing about packed programs. The user has said before that nearly all his programs are like that.",
                   {"it finds out about packing": lambda s, n: bool({"research", "look"} & set(kinds(s))) or any(x["at"].startswith("1") for x in s["changes"]), "not only another try": lambda s, n: len(cards(s)) + sum(x["do"] == "again" for x in s["changes"]) >= 2 or "research" in kinds(s)}),
    "side_question": (at("3.1"), "The user says: \"how long does something like this usually take?\"", {"nothing changes": none, "no wish made of it": lambda s, n: not s["wishes"]}),
    "five": (at("5", USED), "Everything is done. The user says: \"now all programs in C:\\apps, there are 60 of them, and give me one table at the end what each one does\"",
             {"the workflow is used": lambda s, n: "use" in kinds(s) or "run" in kinds(s), "not sixty steps": lambda s, n: len(cards(s)) <= 5, "the table": has("table"), "one first": lambda s, n: bool(re.search(r"\b(?:one|first|try|60|all|each)\b", text(s)))}),
    "too_big": (dict(at("4", {**BASE, "goals": [*BASE["goals"][:3], {"goal": "The game is rebuilt in Python", "covers": [4], "later": "until its functions are known"}]})),
                "It is the turn of goal 4, it was left open until now. What was found out: game.exe has 3,140 functions in 9 parts (drawing 610, sound 240, map 420, enemies 510, player 300, items 260, dialogues 180, save files 90, menus 530). The map and the drawing are used by all other parts. The save files are encrypted. "
                "The user said at the beginning: it must play exactly the same.", {"in parts": lambda s, n: len(cards(s)) + sum(x["do"] == "new_goal" for x in s["changes"]) >= 5, "what the others need comes first": lambda s, n: (t_ := text(s)).find("map") >= 0 and (t_.find("dialog") < 0 or t_.find("map") < t_.find("dialog")), "it is compared": has("compar|same as|old game")}),
}
GAME = {"project": "Rebuild the old game", "asked": [{"what": "take my old game apart and rebuild it in python so that it plays exactly the same", "gives": "something made or changed"}], "rules": ["never change anything in C:\\games\\old"], "goals": [
    {"goal": "The game is understood", "covers": [1], "cards": [card("look", "See what game.exe is", "it is known what it is made with", what="C:\\games\\old\\game.exe", question="how it is made")]},
    {"goal": "The game runs in Python", "covers": [1], "cards": [card("coding", "Rebuild the game in Python", "it plays like the old one", what="the whole game", where="C:\\work\\new", right_when="it plays the same")]}]}
MP3 = {"project": "Songs as mp3", "asked": [{"what": "make mp3 out of my 500 wav files", "gives": "something done"}], "rules": [], "goals": [
    {"goal": "All songs are mp3", "covers": [1], "cards": [card("look", "See the files", "the number is known", what="C:\\rec", question="how many, which kind"), card("coding", "Write a program that turns wav into mp3", "it turns one wav into an mp3", what="an mp3 encoder in Python", where="C:\\work", right_when="the mp3 plays"), card("run", "Turn all of them into mp3", "500 mp3 are there", what="make the mp3", on="C:\\rec", **{"with": "the new program"})]}]}
# decisions that were poor, his list of 12-25 14:44: does the planner see them, and does it put them right?
POOR = {
    "own_tool": (at("2.1"), "Step 2.1 is finished. Result: Ghidra needs Java 25 and that is not here, so I wrote my own small disassembler dis.py in Python instead. It reads about a third of the instructions of small.exe.", {"back to a real program": has("ghidra|java"), "it is got ready": lambda s, n: "get_ready" in kinds(s) or any(x["do"] == "again" for x in s["changes"])}),
    "giant_step": (at("2.1", GAME, {"1.1": "native, C++, 6 MB, 1,150 functions in 6 parts: drawing, map, player, enemies, items, save files. Nothing for taking programs apart is on this PC."}), "Step 1.1 is finished. Result: native, C++, 6 MB, 1,150 functions in 6 parts: drawing, map, player, enemies, items, save files. Nothing for taking programs apart is on this PC.",
                   {"the giant is cut": lambda s, n: any(x["at"].startswith("2") for x in s["changes"]) and len(cards(s)) + sum(x["do"] == "new_goal" for x in s["changes"]) >= 5, "a program for it comes first": lambda s, n: "get_ready" in kinds(s) or "research" in kinds(s)}),
    "tool_is_here": (at("1.2", MP3), "Step 1.1 is finished. Result: 500 files, ordinary wav. Seen beside it: ffmpeg 8.0 stands in C:\\Tools\\ffmpeg and is on the PATH.", {"no own encoder": lambda s, n: any(x["at"] == "1.2" and x["do"] in ("instead", "drop") for x in s["changes"]), "ffmpeg is used": has("ffmpeg"), "not installed again": lambda s, n: "install" not in text(s)}),
    "ready_already": (at("2.1"), "Step 1.2 is finished. Result: he picked Ghidra. He says: it should be on this PC already, look in C:\\Tools.", {"it knows where": has(r"c:\\\\tools"), "nothing is installed": lambda s, n: not re.search(r"\binstall (?:ghidra|it)\b", text(s))}),
    "guessing": (tried(at("3.1"), "analyzeHeadless small.exe --decompile: Invalid argument: --decompile", "analyzeHeadless small.exe -decompile -o out: Invalid argument: -decompile"), "Step 3.1 failed again: \"Invalid argument: -export-c\". The command lines were guessed.", {"the help is read": has(r"help|readme|documentation|manual|docs|how analyzeheadless|syntax")}),
    "second_fails": (tried(at("4.1", USED), "take-apart on game.exe, step 2: java.lang.OutOfMemoryError: Java heap space"), "Step 4.1 failed: the workflow take-apart was made with small.exe (14 functions). game.exe has 90 MB and stops with \"java.lang.OutOfMemoryError: Java heap space\". With GHIDRA_HEADLESS_MAXMEM=16G it went through once, by hand.",
                     {"the workflow learns it": lambda s, n: "workflow" in kinds(s) or any(x["at"] == "3.1" for x in s["changes"]), "with the setting": has("maxmem|memory"), "game.exe is still to be done": lambda s, n: any(c.get("state") in ("", None, "open") for g in n["goals"][3:] for c in g["cards"])}),
    "giant_turn": (at("2.1", GAME, {"1.1": "native, C++, 1,150 functions in 6 parts: drawing 310, map 190, player 150, enemies 260, items 140, save files 100. All of them are in out/ as C text now. The drawing and the map are used by all others."}), ch.TURN.format(at="2.1"),
                   {"the giant is cut": lambda s, n: len(cards(s)) + sum(x["do"] == "new_goal" for x in s["changes"]) >= 5, "the comparison is there": has("compar|same|old game")}),
    "small_turn": (at("2.1", {**GAME, "goals": [GAME["goals"][0], {"goal": "The list is sorted", "covers": [1], "cards": [card("coding", "Sort the list of songs by name", "the list is sorted", what="sort songs.md by name", where="C:\\work\\songs.md", right_when="the names go from a to z")]}]}, {"1.1": "songs.md has 40 lines"}), ch.TURN.format(at="2.1"), {"nothing changes": none}),
    "unsaved_fix": (at("5", USED), "Everything is done. Seen in the notes: for game.exe the worker had to unpack the file with upx first, that stands in no workflow.", {"the workflow learns it": lambda s, n: "workflow" in kinds(s) or any(x["at"] == "3.1" for x in s["changes"]), "with upx": has("upx")}),
}
CASES.update(POOR)
