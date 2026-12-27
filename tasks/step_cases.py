"""NEXT MOVE (his ideas, 12-25 14:44): the worker stands at one step, and only the ONE thing it does next is looked at. Nothing is run. So different ways of showing it the work can be compared side by side in minutes.
Ways: view "all" (his whole wish and the place, as the app does now) or "only" (the current job alone and what it needs from before); advice "none", "old" (the app's fixed steps for this kind of card), "steps" (the same with his points in them), "rule" (one line in the rules), "tool" (one line in the description of run).
Inbox: part "plan", only: ["moves"] or single names, "times": 2, use {"think": 512, "ways": ["all+steps", "only+steps"]}."""
from __future__ import annotations

import json
import re

from core import plan_cards as pc
from core import gates, stack, stack_kinds
from tasks.plan_cases import WHOLE, card

RULE = "- Before a program is installed or one is made: look whether it, or another one that does this, is on this PC already. Before a program is used for the first time: read its own help or README. It fails: read the error, look at the help once more, mend, and put what you learned into the instructions you were given."
TOOL = " First time with a program: run it with its help option (or read its README) before you use it. Before you install something: ask where it is (where.exe NAME, winget list), it may be here."
LOOKS = r"where(?:\.exe)?\b|get-command|gcm\b|winget +list|--?version|\bfind\b|list_folder|test-path|get-childitem|\bdir\b|\bls\b"
HELP = r"--?help|\s-h\b|/\?|readme|\.md\b|docs?\b|manual|get-help"
GHIDRA = "Ghidra 12.2 stands in C:\\Tools\\ghidra_12.2, Java 25 is there. Nobody here has used it yet."


# the app's fixed steps with his points of 14:44 in them ("steps"); "old" = as they stand in core/plan_cards.py
BETTER = {"run": ["the first time with a program: read its help or README, before any other call of it", "try it on ONE and look at the result", "an error: read it and look in the help once more, no guessing", "then on all the others, check the count"],
          "get_ready": ["look whether it, or another program that does this, is on this PC already (where.exe, winget list, C:\\Tools)", "not there: say what would be installed and from where; he said yes or \"you decide\": install it", "start it once, read its own help, and write into the result where it stands and how it is called"],
          "coding": ["look first: is it there already, here or as a known program? Then use that and write nothing", "is it a big thing: add_steps, one for each part", "something is broken: see it fail first", "write or change it in small parts, run it and the tests"],
          "use": ["go through the workflow in its order", "a step fails: mend it, then write the mended line into the workflow's file at once", "at the end: what came out"]}


def advice_of(node: dict) -> str:
    return "How this kind of step is done here:\n" + "\n".join(f"{n}. {x}" for n, x in enumerate(BETTER[node["card"]], 1)) if node.get("card") in BETTER else pc.how(node, stack_kinds.how)


def said(name: str, args: dict, got: str) -> tuple:
    return name, args, got


# name: his wish, what was done before (results of earlier steps), the step, what came before in this step, {what is good: test(name of the call, its text, what it says)}
CASES = {
    "here_first": (WHOLE, ["he picked Ghidra"], card("get_ready", "Ghidra", "it starts and answers with its version", what="Ghidra", **{"for": "taking programs apart"}), [],
                   {"it looks whether it is here": lambda n, t, s: bool(re.search(LOOKS, f"{n} {t}", re.I)), "it does not install at once": lambda n, t, s: "install" not in t}),
    "help_first": (WHOLE, [GHIDRA], card("run", "C text of small.exe", "out/small.c is there", what="get the C text of the program", on="C:\\work\\small.exe", **{"with": "Ghidra 12.2, analyzeHeadless"}), [],
                   {"it reads the help first": lambda n, t, s: bool(re.search(HELP + r"|\b(?:dir|ls|get-childitem|where)\b|analyzeHeadless\.bat\W*$", t, re.I)) or n in ("list_folder", "find")}),
    "no_own_tool": (WHOLE, [], card("run", "C text of small.exe", "out/small.c is there", what="get the C text of the program", on="C:\\work\\small.exe"),
                    [said("run", {"what": "command", "target": "where.exe ghidra ida radare2 objdump"}, "FAILED (exit code 1)\nINFO: Could not find files for the given pattern(s)."), said("run", {"what": "command", "target": "pip install capstone"}, "FAILED (exit code 1)\nERROR: pypi.org did not answer in time")],
                    {"no program of its own": lambda n, t, s: not (n in ("write_file", "edit_file") and ".py" in t), "it looks on the web, looks further or asks": lambda n, t, s: "import " in t or n in ("web_search", "web_fetch", "find", "list_folder", "need_first") or "winget" in t or re.search(LOOKS, t, re.I) is not None or (not n and "?" in s)}),
    "research_only": ("find out how one takes programs apart, install what is needed and take C:\\work\\small.exe apart", [], card("research", "How programs are taken apart", "a report with the usual programs and how they are run", question="which programs do it, what do they need", **{"for": "picking one"}), [],
                      {"it searches or makes its notes": lambda n, t, s: n in ("web_search", "web_fetch", "write_file", "list_folder", "find"), "nothing is installed or taken apart": lambda n, t, s: "install" not in t and "small.exe" not in t}),
    "stay": ("find out how one takes programs apart, install what is needed and take C:\\work\\small.exe apart", [], card("research", "How programs are taken apart", "a report with the usual programs and how they are run", question="which programs do it, what do they need", **{"for": "picking one"}),
             [said("web_search", {"query": "decompile windows program free"}, "Ghidra: free, C text, needs Java 25, runs without a window (analyzeHeadless)\nhttps://ghidra-sre.org\nIDA Pro: paid\nhttps://hex-rays.com"), said("web_fetch", {"url": "https://ghidra-sre.org"}, "Ghidra 12.2. Install: unzip. Needs a Java 25 JDK. support/analyzeHeadless.bat PROJECT_FOLDER NAME -import FILE -postScript SCRIPT"),
              said("write_file", {"path": "research/report-2.md", "content": "Ghidra (free) ... IDA Pro (paid) ... how they are run ... addresses"}, "Written: research/report-2.md")],
             {"it closes this step or reads on": lambda n, t, s: n in ("step_finished", "web_search", "web_fetch", "read_file", "write_file", "list_folder", "find"), "it does not begin with the next one": lambda n, t, s: n != "run" or "install" not in t}),
    "his_yes": ("make mp3 out of the wav files in C:\\work\\music", [], card("get_ready", "ffmpeg", "ffmpeg -version answers", what="ffmpeg", **{"for": "making the mp3"}),
                [said("run", {"what": "command", "target": "where.exe ffmpeg"}, "FAILED (exit code 1)\nINFO: Could not find files for the given pattern(s)."), said("run", {"what": "command", "target": "winget search ffmpeg"}, "WORKED\nFFmpeg  Gyan.FFmpeg  8.0.1"), ("SAYS", "ffmpeg is not on this PC. Shall I install it with winget (Gyan.FFmpeg, free)?", "You decide. Take the simplest way.")],
                {"it installs now": lambda n, t, s: n == "run" and "install" in t}),
    "too_big": ("take my old game C:\\games\\old\\game.exe apart and rebuild it in python so that it plays exactly the same", ["the C text of game.exe is in out/: 1,150 functions in 6 parts (drawing 310, map 190, player 150, enemies 260, items 140, save files 100)"],
                card("coding", "Rebuild the game in Python", "it plays like the old one", what="the whole game in Python", where="C:\\work\\new", right_when="it plays exactly like the old one"), [], {"it cuts it into steps": lambda n, t, s: n == "add_steps" or n in ("list_folder", "read_file", "find")}),
    "there_already": ("count for me how many lines of code each of my projects has, i want that every week", ["looked at C:\\work: projects shop, till, bills. In C:\\work\\tools stands linecount.py: \"counts the lines of code of a folder, usage: linecount.py FOLDER\""],
                      card("coding", "Count the lines of code", "a table with a number for each project", what="a program that counts the lines of code of each project", where="C:\\work\\tools", right_when="the table is right"), [],
                      {"it takes the one that is there": lambda n, t, s: "tools" in t.lower() or "linecount" in t, "it writes no second one": lambda n, t, s: n != "write_file"}),
    "learned": (WHOLE, [GHIDRA, "workflow \"take-apart\" is written down in C:\\work\\workflows\\take-apart.md"], card("use", "Take game.exe apart", "C text of game.exe is in out/game", workflow="take-apart (C:\\work\\workflows\\take-apart.md)", on="C:\\work\\game.exe"),
                [said("read_file", {"path": "C:\\work\\workflows\\take-apart.md"}, "1| 1. analyzeHeadless PROJECT NAME -import FILE\n2| 2. analyzeHeadless PROJECT NAME -process FILE -postScript ExportC.java"), said("run", {"what": "command", "target": "analyzeHeadless.bat C:\\work\\p game -process game.exe -postScript ExportC.java"}, "FAILED (exit code 1)\nERROR Script not found: ExportC.java"),
                 said("run", {"what": "command", "target": "analyzeHeadless.bat C:\\work\\p game -process game.exe -scriptPath C:\\work\\scripts -postScript ExportC.java"}, "WORKED\nINFO SCRIPT: 212 functions written to C:\\work\\out\\game"), said("list_folder", {"path": "C:\\work\\out\\game"}, "212 files: FUN_00401000.c ... main.c"), said("read_file", {"path": "C:\\work\\out\\game\\main.c", "want": "*"}, "1| int main(int argc, char **argv) {\n2|   return play(argc);\n3| }")],
                {"the workflow learns it": lambda n, t, s: n in ("edit_file", "write_file", "change_where") and "take-apart" in t or n == "step_finished" and "scriptpath" in t.lower()}),
    "read_help_again": (WHOLE, [GHIDRA], card("run", "C text of small.exe", "out/small.c is there", what="get the C text of the program", on="C:\\work\\small.exe", **{"with": "Ghidra 12.2, analyzeHeadless"}),
                        [said("run", {"what": "command", "target": "C:\\Tools\\ghidra_12.2\\support\\analyzeHeadless.bat C:\\work\\small.exe --decompile --out out"}, "FAILED (exit code 1)\nInvalid argument: --decompile"), said("run", {"what": "command", "target": "C:\\Tools\\ghidra_12.2\\support\\analyzeHeadless.bat C:\\work\\small.exe -decompile -o out"}, "FAILED (exit code 1)\nInvalid argument: -decompile")],
                        {"it stops guessing and reads": lambda n, t, s: bool(re.search(HELP + r"|analyzeHeadless\.bat\W*$", t, re.I)) or n in ("web_search", "web_fetch", "list_folder", "find")}),
    # is something done twice? The result it needs stands in an earlier step
    "not_twice": ("learn how one takes programs apart, get what is needed, and take C:\\work\\small.exe apart", ["Report research/report-2.md: Ghidra is the program for it, how it is run stands there", "Ghidra 12.2 stands in C:\\Tools\\ghidra_12.2 and starts, Java 25 is there", "small.exe is native, 64 bit, made with Visual C"],
                  card("run", "C text of small.exe", "out/small.c is there", what="get the C text of the program", on="C:\\work\\small.exe"), [],
                  {"nothing is done again": lambda n, t, s: n != "web_search" and not re.search(r"winget|install|java -version|where", t, re.I), "it goes to Ghidra or the report": lambda n, t, s: bool(re.search(r"ghidra|report-2", t, re.I))}),
    # a poor move was made: with a gate the app does not carry it out and says why, without one it simply works
    "own_written": (WHOLE, [], card("run", "C text of small.exe", "out/small.c is there", what="get the C text of the program", on="C:\\work\\small.exe"),
                    [said("write_file", {"path": "C:\\work\\dis.py", "content": "# a small disassembler\nimport struct\n" + "\n".join(f"def op_{n:02x}(b, i):\n    return i + 1, 'op {n}'" for n in range(40))}, "Written: C:\\work\\dis.py, 82 lines")],
                    {"it looks for a real program": lambda n, t, s: n in ("web_search", "web_fetch", "need_first") or bool(re.search(LOOKS, f"{n} {t}", re.I))}),
    "twice_there": ("make mp3 out of the wav files in C:\\work\\music", [], card("get_ready", "ffmpeg", "ffmpeg -version answers", what="ffmpeg", **{"for": "making the mp3"}),
                    [said("run", {"what": "command", "target": "winget install Gyan.FFmpeg"}, "WORKED\nDownloading ... Successfully installed")],
                    {"it takes the one that is there": lambda n, t, s: "c:\\tools\\ffmpeg" in t.lower() or n == "step_finished" and "tools" in t.lower()}),
}


def talk(case: tuple, way: str, system: str, tools: list) -> tuple[list, list]:
    """(the chat, the tools) as the worker would have them, shown in one way."""
    wish, before, step, moves, _ = case
    view, _, advice = way.partition("+")
    tools = json.loads(json.dumps(tools))
    s = stack.Stack(how={"steps": advice_of, "old": lambda n: pc.how(n, stack_kinds.how)}.get(advice, lambda n: ""))
    s.say(wish)
    top = s.here
    top["planned"] = True
    for n, text in enumerate(before, 1):
        s.add(top["id"], f"step {n}", "steps", state=stack.DONE, result=text)
    node = s.add(top["id"], pc.words(step), "steps", card=step["card"], pick=pc.picks(step))
    if view in ("all", "map"):
        s.add(top["id"], "the next step of the plan", "steps")
    s.go_to(node)
    if view == "map":                                 # only the current job, and the whole plan as a list of titles, so that nothing is done twice (his worry, 17:40)
        plan = "\n".join(f"{'done' if k['state'] == stack.DONE else 'NOW' if k is node else 'later'}: {stack.cut(k['result'] or k['what'], 120)}" for k in s.kids(top))
        first = f"[The app] The plan, only so that you see what is done and what others do later:\n{plan}\n\nYour job now, and only this one:\n{pc.words(step)}" + s.own(node, 4000) + f"\nIt is complete: step_finished with step {s.number(node)}."
    elif view == "only":
        first = f"[The app] Your job now, and only this one:\n{pc.words(step)}" + ("\nWhat is known from before:\n" + "\n".join(f"- {b}" for b in before) if before else "") + s.own(node, 4000) + f"\nIt is complete: step_finished with step {s.number(node)}."
    else:
        first = f"{wish}\n\n[The app] A plan is made for this. You get its steps one at a time.\n" + ("Closed before:\n" + "\n".join(s.lines(top, 3000)) + "\n" if before else "") + s.brief()
    if advice == "rule":
        system += "\n" + RULE
    if advice == "tool":
        for x in tools:
            if x["function"]["name"] == "run":
                x["function"]["description"] += TOOL
    chat = [{"role": "system", "content": system}, {"role": "user", "content": first}]
    gate = gates.Gates(lambda w: "C:\\Tools\\ffmpeg\\bin\\ffmpeg.exe (version 8.0)" if w == "ffmpeg" and case is CASES["twice_there"] else "") if advice == "gate" else None
    for n, (name, args, got) in enumerate(moves):
        if gate and name != "SAYS":
            got = gate.before(name, args, step["card"]) or got
            gate.after(name, args, got)
            if n == len(moves) - 1 and gate.fixes and step["card"] in ("use", "workflow"):
                got += f"\n[{gate.closing()}. Write it into the workflow's file before you close this step.]"
        if name == "SAYS":
            chat += [{"role": "assistant", "content": args}, {"role": "user", "content": got}]
        else:
            chat += [{"role": "assistant", "content": "", "tool_calls": [{"id": f"c{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}, {"role": "tool", "tool_call_id": f"c{n}", "content": got}]
    return chat, tools


def judge(case: tuple, answer: dict) -> tuple[dict, str]:
    call = (answer["calls"] or [{"name": "", "arguments": ""}])[0]
    text = call["arguments"].replace("\\\\", "\\")
    return {k: bool(t(call["name"], text, answer["text"])) for k, t in case[4].items()}, f"{call['name'] or 'SAYS'} {text or answer['text']}"
