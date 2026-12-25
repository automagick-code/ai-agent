"""Every switch and number of the tool system, in one list. The Tools page draws itself from it, and the code asks it.
Saved in settings.json under "agent", only what differs from the default here. The model cannot change any of it."""
from __future__ import annotations

ANSWERS = ("yes", "think", "ask", "later", "no")
SAY = {"yes": "Yes", "think": "Think twice", "ask": "Ask me", "later": "Put on my list", "no": "No"}
ORDER = {"yes": 0, "think": 1, "ask": 2, "later": 3, "no": 4}          # the strictest one wins

# ---------- what it may do, whatever tool it uses ----------
ACTS = [
    ("commands", "Run commands", "Any terminal command. The rows below are stricter versions of this one.", "yes"),
    ("scripts", "Run scripts", "A .py, .ps1 or .bat file, or code typed into a command.", "yes"),
    ("delete", "Commands that delete", "del, rm, Remove-Item, rmtree... Copies are kept.", "yes"),
    ("commit", "Git: save work", "commit, add, branch, merge.", "yes"),
    ("discard", "Git: throw work away", "reset --hard, clean, restore, force push, deleting a branch.", "think"),
    ("send", "Send out", "git push, upload, post, mail: something leaves this PC. Searching and downloading do not count.", "later"),
    ("download", "Download files", "curl, wget, git clone, Invoke-WebRequest.", "yes"),
    ("packages", "Add or remove code libraries", "With pip (Python), npm (JavaScript) or cargo (Rust).", "think"),
    ("install", "Install or uninstall programs", "winget, msiexec, setup files.", "no"),
    ("admin", "Admin commands", "Services, users, scheduled tasks, drivers, run as administrator.", "no"),
    ("registry", "Change the Windows registry", "reg add or delete, regedit.", "no"),
    ("stop", "Stop programs it did not start", "taskkill, Stop-Process. Programs it started itself are always fine.", "think"),
    ("power", "Shut down, format, partition", "Cannot be undone.", "no"),
    ("live", "Open programs with a window", "Starting a program that shows a window.", "yes"),
]

# ---------- files, by where they are ----------
PLACES = [
    ("mine", "Files it made itself", "Recently made by the agent (see Copies: days).", ("yes", "yes", "yes")),
    ("project", "Your opened folders", "The folders in the list at the bottom of this page.", ("yes", "yes", "yes")),
    ("important", "Important files", "Databases, the most used code files, and what the project sheet or a memory marks.", ("yes", "yes", "think")),
    ("outside", "Elsewhere on this PC", "Anything that fits no other row.", ("yes", "think", "think")),
    ("userdata", "App settings and saved games", "AppData, ProgramData, Saved Games, My Games.", ("yes", "think", "think")),
    ("programs", "Installed programs", "Program Files, game folders, and where Windows says a program is installed.", ("yes", "think", "no")),
    ("windows", "Windows' own files", "C:\\Windows and the files that start the PC.", ("yes", "no", "no")),
    ("secrets", "Keys and passwords", ".env, .ssh, key files, saved browser logins.", ("no", "no", "no")),
]
WAYS = ("read", "change", "delete")


def _n(id_, label, help_, default, low, high, unit=""):
    return {"id": id_, "label": label, "help": help_, "type": "number", "default": default, "min": low, "max": high, "unit": unit}


def _b(id_, label, help_, default):
    return {"id": id_, "label": label, "help": help_, "type": "switch", "default": default}


def _c(id_, label, help_, default, *choices):
    return {"id": id_, "label": label, "help": help_, "type": "choice", "default": default, "choices": [list(c) for c in choices]}


def _t(id_, label, help_, default, lines=False, pick=()):
    """pick: buttons that choose a folder or a file."""
    return {"id": id_, "label": label, "help": help_, "type": "lines" if lines else "text", "default": default, "pick": list(pick)}


CHANGE = (("yes", "Yes"), ("later", "Put on my list"), ("no", "No"))
GROUPS = [
    ("web", "Web search", [
        _n("web.gap", "Wait between searches", "On one search engine's result pages, at least this long between two searches (a bit more, at random), like a person. "
           "The free services wait 3 seconds. One search at a time; a source that says 'too many requests' rests 10 minutes, then longer each time.", 8, 2, 120, "seconds"),
        _b("web.browser", "Hidden browser as search backup", "Separate from letting the model use a browser itself. When everything else is blocked, search (and read pages that need JavaScript) in a hidden Brave, or Edge or Chrome. "
           "It has its own profile in the app's folder: your logins and your own cookies are not used.", True),
        _n("web.deep_pages", "Deep research: most pages", "Asked for depth (\"research X thoroughly\", \"everything about X\", a report), the app reads up to this many pages, part by part. Each page takes the model about a minute.", 30, 4, 200, "pages"),
        _n("web.deep_minutes", "Deep research: longest time", "After this it stops reading and writes the report from what it has; the report says so.", 60, 5, 600, "minutes"),
        _n("web.deep_rounds", "Deep research: extra rounds", "How often the model looks over what was found and names what is still missing.", 2, 0, 5, "rounds"),
        dict(_t("web.tavily", "Your Tavily key (optional)", "Free at tavily.com. With your own key the limits are yours instead of shared with everyone on your internet address. Tried first. "
                "Kept in config/settings.json on this PC; the model never sees it.", ""), secret=True),
        dict(_t("web.brave", "Your Brave Search key (optional)", "From api-dashboard.search.brave.com. Tried right after Tavily.", ""), secret=True),
    ]),
    ("run", "Running commands", [
        _c("run.shell", "Shell", "Auto: PowerShell, but a command written for cmd (&&, %NAME%, dir /b) runs in cmd.", "auto",
           ("auto", "Auto"), ("powershell", "PowerShell"), ("cmd", "cmd")),
        _n("run.seconds", "Time limit", "A command still busy after this is stopped. The model can ask for more or run it in the background.", 120, 5, 3600, "seconds"),
        _n("run.most", "Most it may ask for", "The longest time limit the model can set itself.", 900, 10, 86400, "seconds"),
        _n("run.window", "Window wait", "A program that opened a window and is still there after this is reported to the model, not waited for.", 8, 1, 600, "seconds"),
        _n("run.keep", "Background programs", "Stopped after this long.", 240, 1, 10080, "minutes"),
        _n("run.output", "Output shown", "Longer output is cut in the middle.", 8000, 1000, 60000, "characters"),
        _t("run.env", "Environment variables", "One per line: NAME=value. Every command gets them. Only you change these; the model can set its own for one command, one tool or one recipe.", "", True),
        _t("run.path", "Added to PATH", "One folder per line.", "", True, ("folder",)),
    ]),
    ("mcp", "MCP servers", [
        _n("mcp.seconds", "Time limit of a call", "How long a tool of an MCP server may be silent. A server and a single tool can have their own limit (tab MCP). "
           "A tool that reports progress may go on, up to the longest call.", 120, 1, 86400, "seconds"),
        _n("mcp.most", "Longest call", "Even with progress, a call ends after this.", 1800, 10, 86400, "seconds"),
        _n("mcp.start", "Time to start", "The first start can take long: npx and uvx download the program first.", 90, 5, 3600, "seconds"),
        _n("mcp.words", "Description sent to the model", "Longer ones are cut; the whole text stays on the tool's card.", 400, 80, 4000, "characters"),
    ]),
    ("keep", "Copies and undo", [
        _b("keep.watch", "Check files before and after commands", "Only around the agent's own commands: what they change can be undone. What you change yourself is not recorded.", True),
        _c("keep.delete", "Deleted files go to", "The app's trash keeps the folder structure and puts date and time in the name.", "trash",
           ("trash", "App's trash"), ("bin", "Recycle Bin")),
        _n("keep.days", "Keep for", "Older copies and deleted files are removed for good.", 30, 1, 3650, "days"),
        _n("keep.gb", "Most space", "Over this, the oldest go first. The last day always stays.", 20, 1, 2000, "GB"),
        _n("keep.free", "Keep this much disk free", "Below this, the oldest copies go early. The last day always stays.", 15, 0, 2000, "GB"),
        _n("keep.copy", "Copy files up to", "Bigger files are guarded against deleting (costs no space), but not against being overwritten by a command.", 100, 1, 10000, "MB"),
        _n("keep.files", "Most files to watch", "A folder with more files than this is not watched.", 60000, 100, 1000000, "files"),
        _n("keep.mine", "Its own files stay its own for", "After this, a file the agent made counts as a normal project file.", 7, 0, 3650, "days"),
        _t("keep.skip", "Folders not watched", "One name per line. Made by programs, easy to make again.",
           ".git\nnode_modules\n__pycache__\n.venv\nvenv\n.trash\npython3152\nruntime\n.mypy_cache\n.pytest_cache", True),
        _t("keep.quiet", "Changes not mentioned", "One per line. Files that other programs keep writing to (downloads, logs). Deleting one is still noticed.",
           "*.log\n*.incomplete\n*.part\n*.crdownload\n*.tmp\n*.lock", True),
    ]),
    ("important", "Important files", [
        _b("important.db", "Databases", "Mark .db and .sqlite files.", True),
        _b("important.git", "Git history", "Mark the .git folder.", True),
        _n("important.code", "Most used code files", "Mark this many from the code map (0 = none).", 10, 0, 100, "files"),
        _b("important.sheet", "From the project sheet", "Mark the files the sheet calls important.", True),
        _b("important.memory", "From memories", "Mark files saved as a memory of type important.", True),
        _n("important.empty", "Counts as emptied", "Replacing a file so that more than this much of it is gone counts as deleting.", 60, 10, 100, "%"),
        _t("important.lock", "Locked by you", "Files or whole folders, one per line. With a folder everything in it is locked. The model can read it, never change or delete it.", "", True, ("folder", "file")),
    ]),
    ("answers", "What the model is told", [
        _b("answers.label", "Label every tool answer", "First line: tool, number, and WORKED, FAILED, NOT RUN or STILL RUNNING.", True),
        _b("answers.repeat", "Say when a command already ran", "And what it changed then.", True),
        _n("answers.wait", "Wait for your answer", "Then the question goes on your list and the model carries on.", 600, 5, 86400, "seconds"),
    ]),
    ("learn", "Learning from mistakes", [
        _b("learn.on", "Learning loop", "After failed, then worked: ask the model what made the difference, and keep it with the tool.", True),
        _n("learn.after", "Ask after", "Failures before the one that worked.", 1, 1, 10, "failures"),
        _n("learn.most", "At most", "Each question takes the model a few seconds.", 5, 0, 50, "per reply"),
        _n("learn.good", "Keep a change after", "Until then it is on trial.", 5, 1, 100, "good uses"),
        _n("learn.bad", "Take it back after", "If the tool also fails clearly more often than before.", 3, 1, 100, "bad uses"),
        _n("learn.rules", "Rules sent per tool", "The newest ones. More rules = more to read.", 8, 0, 50, "rules"),
        _c("learn.rule", "It may add rules, examples and limits", "", "yes", *CHANGE),
        _c("learn.fix", "It may add automatic fixes", "Rewrites a command before it runs.", "yes", *CHANGE),
        _c("learn.recipe", "It may make recipes", "A saved command with blanks. It follows the same permissions as any command.", "yes", *CHANGE),
        _c("learn.script", "It may make script tools", "A small Python program of its own.", "yes", *CHANGE),
    ]),
    ("plan", "The app keeps the plan", [
        _b("plan.on", "Plan mode", "The app splits a job into steps, wants a goal for every tool call, copies the proof itself, ticks off what is done and sends only what the current step needs. "
           "Off = the older way, with the task list and the settings of the next group. Best in a new chat.", True),
        _n("drive.whole", "Show small files whole", "In the app-driven mode, files with up to this many lines are shown whole (current text) next to what was found in them.", 120, 0, 2000, "lines"),
        _b("plan.force", "Make it use the right tool", "When a step needs a tool that was not used, or the model says a tool is down without trying it, its next answer must be that tool call.", True),
        _b("show.workings", "Show workings", "Before each model call, a line in the chat: prompt size, steps closed or added, memories put in, tool answers that left the prompt. "
           "The full prompt of each call is kept in config/prompts.", True),
        _b("plan.numbers", "Check numbers", "Numbers in a step's answer or in a file it writes must stand in a tool answer. Others are pointed out once.", True),
        _c("plan.route", "Who picks the job", "The model looks at the request and picks a job or puts pieces together (a few seconds, up to half a minute when it is not obvious), or only the app's keywords decide (instant, but easily fooled by a word or a file name).", "model",
           ("model", "The model"), ("rules", "Keywords only")),
        _c("plan.review", "Show me the plan first", "Before work starts the app shows in plain sentences what it understood, and waits for your yes or for what is wrong. Takes the model about half a minute. "
           "Bigger jobs = everything except one question that is only looked up.", "big", ("big", "For bigger jobs"), ("all", "For every job"), ("off", "Never")),
        _c("lang.way", "How it works", "Free, with a place that is never lost = the model splits its work into steps and the app keeps its place in them, also when the chat was cleared; it is being tested. Free with a plan = the model works its own way, the app keeps the plan beside the chat, notes side trips and leads it back. Your design = the pieces you worked out on 23 December (use a tool, find out, fix it, plan, coding, saved workflows); it is being tested. New = the app walks every job through its small language: find out, or get it done, each step with a check, and a way out when something is in the way. It is being tried out. Old = the way until now.", "old",
           ("old", "The old way"), ("new", "The new way (trying out)"), ("mine", "Your design (being tested)"), ("trail", "Free with a plan (being tested)"), ("stack", "Free, with a place that is never lost (newest, being tested)")),
        _c("plan.pick", "Before installing a program", "When a job must pick a program and install it: ask you first (it recommends one, says why, and what it left out), or pick and install by itself.", "ask",
           ("ask", "Ask me first"), ("install", "Pick and install")),
        _n("plan.think", "Longest thought", "When the model thinks about one thing longer than this without doing anything, the app asks it to decide (its last thoughts are shown to it again). 22 is about 2 minutes. 0 = never.", 22, 0, 200, "thousand characters"),
        _n("plan.no", "How often it may be sent back", "A step without proof is sent back this often. After that it is closed as \"not verified\", so nothing can get stuck.", 2, 0, 10, "times"),
        _n("plan.raw", "Room for the current step", "When one step fills more than this much of the context, its oldest tool answers are put away. The model can look at them again.", 45, 10, 80, "%"),
        _n("plan.answer", "Length of a step's result", "What is kept of a finished step, besides the copied proof.", 3000, 300, 20000, "characters"),
        _n("plan.memories", "Memories sent per step", "The best matches for the step at hand.", 5, 0, 20, "memories"),
        _n("plan.always", "Memories that are always sent", "Your wishes and rules, newest first, up to this size. Everything else is looked up when it fits.", 1800, 200, 20000, "characters"),
    ]),
    ("memory", "Memory and tasks by themselves", [
        _n("memory.age", "Put away memories that never helped", "After this many days of use without being used or confirmed. Never yours, pinned ones, or those of an unfinished job. "
           "They can be put back. 0 = never.", 30, 0, 3650, "days"),
        _b("memory.meaning", "Also find memories by meaning", "Needs a small extra model. Download bge-small-en-v1.5 (Q8, 37 MB) on the download page, as any model; the app finds it and runs it on the processor. "
           "Without it only words are compared.", True),
        _n("memory.stock", "Take stock every", "Only without plan mode. During long work the app stops the model for a moment: what did you find, and does this need steps of its own? 0 = never.", 8, 0, 100, "steps"),
        _b("memory.split", "Make subtasks from that", "Only without plan mode. When a task turns out to hold several pieces of work.", True),
        _n("memory.deep", "Deepest level of subtasks", "", 4, 1, 10, "levels"),
        _n("memory.after", "Ask what to keep after", "Only without plan mode. A finished task with fewer steps, and without notes, is not asked about.", 5, 0, 100, "steps"),
        _n("memory.new", "New memories per finished task or job", "At most. Each is checked: was it seen, does the file exist, is it more than a result of this job?", 1, 0, 5, "memories"),
    ]),
    ("sheet", "Project sheet", [
        _c("sheet.make", "Get to know a project", "Auto: at the first job in a project that has a folder.", "auto", ("auto", "Auto"), ("hand", "Only when I press the button"), ("off", "Off")),
        _n("sheet.words", "Size", "Sent with every chat in that project.", 900, 100, 5000, "words"),
        _n("sheet.files", "Important files", "How many it may name.", 15, 0, 60, "files"),
        _b("sheet.try", "Try the commands", "Runs the test command once before it is saved as a recipe.", True),
    ]),
]
# Not on the Tools page. plan.rails: the old model-made plans ("rails"), retired 12-20 (the app drives every job now);
# kept only so the old rails code and its tests still run until that code is removed.
HIDDEN = [_b("plan.rails", "Old plan mode (retired)", "The model makes the plan; the app only guards it.", False)]
SETTINGS = {s["id"]: s for _g, _t2, items in GROUPS for s in items}
SETTINGS.update({s["id"]: s for s in HIDDEN})
TOOL_STATES = ("on", "ask", "off")


def default(id_: str):
    if id_ in SETTINGS:
        return SETTINGS[id_]["default"]
    part = id_.split(".")
    if part[0] == "do":
        return next((d for a, _l, _h, d in ACTS if a == part[1]), "yes")
    if part[0] == "file" and len(part) == 3:
        return next((d[WAYS.index(part[2])] for a, _l, _h, d in PLACES if a == part[1] and part[2] in WAYS), "yes")
    if part[0] == "tool" and "__" in id_:       # a tool of an MCP server (see core/mcp): somebody else's program, so it asks until the user says otherwise
        return "ask"
    return "on" if part[0] == "tool" else None


def known(id_: str) -> bool:
    part = id_.split(".", 1)
    return (id_ in SETTINGS or (part[0] == "tool" and len(part) == 2 and 0 < len(part[1]) < 80)
            or id_ in {f"do.{a[0]}" for a in ACTS} or id_ in {f"file.{p[0]}.{w}" for p in PLACES for w in WAYS})


def clean(id_: str, value):
    """The value as it may be saved. ValueError says what is wrong."""
    if not known(id_):
        raise ValueError(f"There is no setting called {id_}.")
    rule = SETTINGS.get(id_)
    if rule is None:
        allowed = TOOL_STATES if id_.startswith("tool.") else ANSWERS
        if value not in allowed:
            raise ValueError(f"{id_}: choose one of {', '.join(allowed)}.")
        return value
    if rule["type"] == "switch":
        return value is True
    if rule["type"] == "number":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{rule['label']}: type a number.") from None
        if not rule["min"] <= number <= rule["max"]:
            raise ValueError(f"{rule['label']}: from {rule['min']} to {rule['max']}.")
        return int(number) if number == int(number) else number
    if rule["type"] == "choice":
        if value not in [c[0] for c in rule["choices"]]:
            raise ValueError(f"{rule['label']}: choose one of the list.")
        return value
    return str(value or "")[:20_000].replace("\r\n", "\n").strip()


class Options:
    """opt("run.seconds"), opt("do.install"), opt("file.windows.delete"), opt("tool.delete")."""

    def __init__(self, settings: dict) -> None:
        saved = settings.get("agent")
        self.saved = saved if isinstance(saved, dict) else {}

    def __call__(self, id_: str):
        if id_ in self.saved:
            try:
                return clean(id_, self.saved[id_])
            except ValueError:              # an old or broken value: the default
                pass
        return default(id_)

    def lines(self, id_: str) -> list[str]:
        return [x.strip() for x in str(self(id_) or "").splitlines() if x.strip()]


def change(settings: dict, changes: dict) -> dict:
    """The new "agent" part of settings.json. None = back to the default."""
    saved = dict(settings.get("agent") or {})
    for id_, value in changes.items():
        if value is None:
            saved.pop(id_, None)
            continue
        value = clean(str(id_), value)
        if value == default(id_):
            saved.pop(id_, None)
        else:
            saved[id_] = value
    return saved


def page(settings: dict) -> dict:
    """Everything the Tools page needs to draw the switches."""
    opt = Options(settings)
    return {"answers": [[a, SAY[a]] for a in ANSWERS],
            "acts": [{"id": f"do.{a}", "label": label, "help": help_, "value": opt(f"do.{a}"), "default": d}
                     for a, label, help_, d in ACTS],
            "places": [{"label": label, "help": help_,
                        "cells": [{"id": f"file.{p}.{w}", "value": opt(f"file.{p}.{w}"), "default": d[i]} for i, w in enumerate(WAYS)]}
                       for p, label, help_, d in PLACES],
            "groups": [{"id": g, "title": title, "items": [dict(s, value=opt(s["id"])) for s in items]} for g, title, items in GROUPS]}
