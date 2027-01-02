"""SETTINGS THAT ARE NO SETTINGS ANY MORE (his word 01-01 08:28 and 09:18: "setting bloat", what has no real downside just works that way). They stand on no page, and what was saved for them no longer counts: everywhere the usual value.
The numbers and reasons: claude/SETTINGS-REVIEW.md. HIDDEN: still there and working, but set somewhere else. Old names are found nowhere (his word 01-02 00:33: everything has its new name, always)."""
from __future__ import annotations

import logging

PLACES_ = ("mine", "project", "important", "outside", "userdata", "programs", "windows", "secrets")
FIXED = {"browser.whole", "browser.hands", "browser.clip", "browser.sight", "browser.behind", "browser.frames", "browser.mine", "browser.mine_tell", "browser.forget_wait",
         "voice.write", "voice.orders", "voice.join", "voice.doubts", "mine.again", "mine.short", "mine.learn"}
# gone on 01-01 12:00 (his answers to the list of 29). The usual value in options.py is the fixed one; what was saved is taken out of the settings once, at the start (clean)
GONE = {"app.names", "app.fold", "app.pictures", "app.picture_side", "keep.copy", "keep.files", "keep.watch", "keep.quiet", "phone.most", "phone.file_mb", "phone.wait", "phone.late", "mcp.seconds", "mcp.most", "mcp.start", "mcp.words", "logins.length", "logins.signs", "logins.save", "logins.fill", "answers.never",
        "important.db", "important.git", "important.sheet", "important.code", "important.empty", "race.slow", "race.worth", "race.remove", "models.floor_plan", "models.inside", "models.steps", "idle.rest", "idle.busy", "activity.away", "activity.mark", "activity.old",
        "voice.line", "input.enter", "input.spot", "typist.on", "typist.keys", "typist.where", "typist.wait", "typist.speed", "typist.enter",
        "plan.where", "plan.begin", "plan.added", "plan.parts", "plan.ask_project", "plan.chat_folder", "run.shell", "run.seconds", "run.most", "run.window", "web.gap", "web.browser", "web.data", "learn.lessons"}
# taken out of options.py altogether (0.65.0): Natural and Instant took their place. What was saved for them goes at the start
REMOVED = {"tool.lesson", "input.path", "input.pace", "input.least", "input.most", "typist.style", "typist.least", "typist.most"}
HIDDEN = {"browser.small", "browser.top", "browser.tabs_wait", "voice.tidy_there", "voice.send", "phone.only_talk"}      # by kinds of websites, tabs_idle, tidy, turn, and the button "Only messages"
# 0.73.0: rows and headings that got a shorter name. His own order of a page (static/js/arrange.js) knows them by name, so it has to come along. A page: only there, because the name still stands on another one
RENAMED = {"": {"Pages to read": "Max pages", "Instructions for research": "Research text", "Your Tavily key (optional)": "Tavily key", "Your Brave Search key (optional)": "Brave key", "Open when closed": "Auto open", "Close tabs when done": "Auto close", "Close unused tabs": "Idle tabs", "Remember what works": "Site memory", "In timed jobs": "Job vision", "Send or post": "Post", "Delete or cancel": "Delete", "Clear site data": "Clear data", "Keep them fresh by itself": "Auto update", "Stop background programs after": "Background limit", "Extra program folders": "Program folders", "Use the sandbox": "Allow sandbox", "Internet in the sandbox": "Sandbox internet", "Memory of the sandbox": "Sandbox memory", "Work with videos": "Allow videos", "A picture at least every": "Picture every", "Use MCP servers": "Allow MCP", "The agent makes one": "New tool", "A script or command I have": "Own script", "From an MCP server": "MCP server", "Run the tests after changes": "Auto tests", "How it works in programs": "Input method", "How it types": "Typing style", "How fast it types": "Typing speed", "Pause while you use the PC": "Input pause", "Type my clipboard": "Clipboard typing", "All other programs": "Other programs", "Only the punctuation I say": "Spoken punctuation", "Words while you talk": "Live text", "Names it should know": "Custom words", "Short spoken answers": "Short answers", "Interrupt it by talking": "Voice interrupt", "Spoken progress every": "Spoken progress", "Go to sleep after": "Sleep timer", "Own model file": "Custom model", "Which one listens": "Speech model", "Keep them awake while I use the PC": "Keep awake", "Stop after so long without mouse and keyboard": "Awake timeout", "Loudness of the hiss": "Hiss volume", "Whose words count": "Voice filter", "Your words go": "Voice target", "Keep one window": "Pinned window", "Pause before it is written down": "Speech pause", "Read every answer aloud": "Read aloud", "Pitch (Windows voices)": "Pitch", "Listen before you get one": "Samples", "Voices of Windows": "Windows voices", "Read a few lines": "Voice test", "New project for big jobs": "Auto project", "Undo for changed files": "Undo changes", "Undo for deleted files": "Undo deletions", "Where deleted files go": "Deleted files", "Keep copies and trash for": "Keep copies", "Most disk space for copies": "Max space", "Files it made count as its own for": "Own files", "Folders without undo": "No undo", "Icon by the clock": "Tray icon", "Back up by itself": "Auto backup", "Keep the last": "Max backups", "Start with Windows": "Auto start", "In the Start menu": "Start menu", "Undo copies and the app's trash": "Undo copies", "Protect important files": "Protect files", "Locked files and folders": "Locked files", "Do not send this sort of thing": "Private topics", "Commands that delete": "Delete commands", "Git: save work": "Git save", "Git: throw work away": "Git discard", "Run downloaded files": "Run downloads", "Add or remove code libraries": "Code libraries", "Install or uninstall programs": "Install programs", "Change the Windows registry": "Windows registry", "Stop programs it did not start": "Stop programs", "Shut down, format, partition": "Shut down", "Open programs with a window": "Open programs", "Open your browser with a command": "Open browser", "Change this app's own settings files": "App settings", "Files it made itself": "Its files", "Your opened folders": "Open folders", "Elsewhere on this PC": "Other files", "App settings and saved games": "App data", "Windows' own files": "Windows files", "Keys and passwords": "Secret files", "Search and read the web": "Web access", "Switch models by role": "Auto switch", "Test models while I am away": "Idle tests", "Fast enough from": "Min speed", "Learn from mistakes": "Auto learn", "Review a job that went badly": "Job review", "Writing and lists": "Writing", "Night begins at": "Night begins", "Night ends at": "Night ends", "When tests may run by themselves": "Idle tests", "What you are after": "Race goal", "Something newer than your models": "Newer models", "Look for new ones": "New models", "One you name": "Your pick", "Settings of models, and the speed test": "Speed test", "How the race works": "Model race", "Write down what the agent does": "Activity log", "The model sums it up too": "Model summary", "Keep the log for": "Keep log", "Look for messages every": "Check every", "Sign of life every": "Progress every", "Send files to my phone": "Send files", "Keep the PC awake": "Stay awake", "Questions of the app": "App questions", "Work on websites": "Use websites", "Send something out": "Send out", "Install or remove": "Install", "Security and Windows itself": "Security", "Delete without a copy": "Final deletion", "Note who else writes": "Strangers", "Who it listens to": "Paired with", "Results of jobs come here": "Job results", "Open tool steps": "Tool steps", "Code button beside the message box": "Code button", "Side menu text size": "Menu size", "App text size": "App size", "Chat text size": "Chat size", "Code text size": "Code size", "All in one": "Built-in model", "Server for other programs": "Shared server", "Model from elsewhere": "External model"},
           "tools/browser": {"Visible clicks": "Show clicks", "Websites": "Form sites", "Browser's list": "Browser list"},
           "tools/programs": {"Dictated words": "Dictation method"},
           "tools/voice": {"Dictated words": "Dictation method", "How strict": "Strictness", "Which one": "Device"},
           "settings/": {"Every": "Backup interval", "Projects too": "Include projects", "Windows notifications": "Notifications"},
           "tools/rules": {"Mouse and keyboard": "Computer control"},
           "best/": {"Memory-saving start": "Save memory"},
           "tools/tests": {"When": "Test schedule"},
           "tools/manage": {"When tests may run by themselves": "Idle tests"},
           "tools/phone": {"Change or delete files": "Change files", "Run commands and scripts": "Run commands", "Mouse and keyboard": "Computer control", "Passwords and keys": "Passwords"},
           "look/": {"Smoother letters": "Smooth text"}}


def layout(now: dict) -> dict:
    """His order of the pages with the new names."""
    def page(key: str, p: dict) -> dict:
        names = {**RENAMED[""], **RENAMED.get(key, {})}
        new = lambda rows: list(dict.fromkeys(names.get(x, x) for x in rows)) if isinstance(rows, list) else []      # noqa: E731
        own = p.get("own") if isinstance(p.get("own"), list) else []      # headings of his own keep what he called them
        head = lambda x: x if x in own else names.get(x, x)      # noqa: E731
        key_ = lambda k: "#" + head(k[1:]) if k.startswith("#") else names.get(k, k)      # noqa: E731
        more = {part: {key_(k): key_(v) if part == "kids" else v for k, v in p[part].items()} for part in ("kids", "folds", "names") if isinstance(p.get(part), dict)}
        if isinstance(p.get("joined"), dict):
            more["joined"] = {head(k): head(v) for k, v in p["joined"].items()}
        return {**p, **more, "order": list(dict.fromkeys(head(x) for x in p.get("order") or [])), "rows": {head(k): new(v) for k, v in (p.get("rows") or {}).items()}}
    return {**now, "pages": {k: page(k, p) if isinstance(p, dict) else p for k, p in (now.get("pages") or {}).items()}}


def apply(settings: dict) -> None:
    """Marks them in the list of core/options.py."""
    for id_ in FIXED | HIDDEN | GONE:
        settings[id_]["old"] = True


def clean(app) -> list[str]:
    """Once at the start: what he saved for settings that are gone goes too, and old answers become the new ones. Gives the names, for the log."""
    from . import manner
    now = dict(app.settings.load().get("agent") or {})
    out, new = sorted(k for k in now if k in GONE | REMOVED), {k: v for k, v in now.items() if k not in GONE | REMOVED}
    if new.get("models.switch") == "ask":
        new["models.switch"] = "auto"
        out.append("models.switch")
    if new.get("input.type") in manner.BEFORE:         # evenly, between two limits
        new["input.type"] = "natural"
        out.append("input.type")
    if new.get("typist.paste") == "listed":           # "where I set it": those programs say it themselves now
        new["typist.paste"] = "off"
        out.append("typist.paste")
        for name in manner.letters(app.base):
            manner.change(app.base, f"program {name}", {"clip": "on"})
    was = app.settings.load().get("layout")
    if isinstance(was, dict) and (new_ := layout(was)) != was:
        app.settings.update(layout=new_)
        logging.info("his order of the pages: the rows have their shorter names now")
    modes = dict(app.settings.load().get("permissions") or {})
    rows = {"read": [f"file.{p}.read" for p in PLACES_], "change": [f"file.{p}.change" for p in PLACES_], "delete": [*(f"file.{p}.delete" for p in PLACES_), "do.delete"], "run": ["do.commands"]}
    for group in [g for g in rows if modes.get(g) in ("ask", "off")]:      # the whole groups are gone from the page (his word 01-01 13:25): each row has its switch
        new.update({id_: "no" for id_ in rows[group]})
        modes[group] = "allow"
        out.append(f"permissions.{group}")
    for group in [g for g in ("input", "web") if modes.get(g) == "off"]:      # off = the model may ask
        modes[group] = "ask"
        out.append(f"permissions.{group}")
    if out:
        app.settings.change(lambda _old: {"agent": new, **({"permissions": modes} if modes else {})})
    return out
