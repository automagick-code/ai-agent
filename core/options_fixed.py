"""SETTINGS THAT ARE NO SETTINGS ANY MORE (his word 01-01 08:28 and 09:18: "setting bloat", what has no real downside just works that way). They stand on no page, and what was saved for them no longer counts: everywhere the usual value.
The numbers and reasons: claude/SETTINGS-REVIEW.md. HIDDEN: still there and working, but set somewhere else. WAS: the long names of before, so that the search still finds them."""
from __future__ import annotations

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
WAS = {"input.way": "The fastest that works. Mouse and keyboard only. How it moves", "input.type": "All at once. Evenly", "browser.on": "Let the model work in your browser", "browser.place": "Where its page stands", "browser.pointer": "Show me what it presses", "browser.tabs": "Its tabs when a job is done", "browser.tabs_most": "Most tabs at once",
       "browser.tabs_idle": "A tab nobody uses, while the job goes on. Its tab when it asked you something", "browser.with": "What comes with every page. Look behind a page. How it sees a page", "browser.keep_way": "Keep what worked on a website",
       "browser.model": "Another model for looking", "browser.sites": "Go to a website", "browser.pay": "Pay, buy, order", "browser.post": "Send, post, fill in and send off", "browser.account": "Make an account", "browser.close": "Close an account",
       "browser.delete": "Delete, cancel, unsubscribe", "browser.confirm": "Confirm something", "browser.unknown": "Buttons the app can not read", "browser.private": "In a private window", "browser.forget": "Clean up when it leaves a website",
       "browser.cookies": "Cookies", "browser.rules": "Your own rules for websites", "forms.remember": "Remember what goes into forms", "forms.sites": "On which websites", "forms.list": "Use my browser's own list",
       "keep.free": "Always leave free on the disk", "learn.on": "Learn from failed commands. Lessons", "typist.paste": "Ctrl+V types instead of pasting. Type my clipboard with a key", "models.switch": "Switch to the best model for the job", "voice.put": "How dictated text gets there",
       "voice.tidy": "Clean-up of what you said. Clean-up in other programs", "voice.turn": "Send by itself after a pause of. Send right after dictating", "voice.second": "Second listening", "voice.file": "Your own model file", "phone.quiet_from": "Quiet from, quiet until"}


def apply(settings: dict) -> None:
    """Marks them in the list of core/options.py."""
    for id_ in FIXED | HIDDEN | GONE:
        settings[id_]["old"] = True
    for id_, words in WAS.items():
        settings[id_]["was"] = words


def clean(app) -> list[str]:
    """Once at the start: what he saved for settings that are gone goes too, and old answers become the new ones. Gives the names, for the log."""
    from . import manner
    now = dict(app.settings.load().get("agent") or {})
    out, new = sorted(k for k in now if k in GONE | REMOVED), {k: v for k, v in now.items() if k not in GONE | REMOVED}
    if new.get("models.switch") == "ask":
        new["models.switch"] = "auto"
        out.append("models.switch")
    if new.get("input.type") in manner.BEFORE:         # evenly, between two limits
        new["input.type"] = "person"
        out.append("input.type")
    if new.get("typist.paste") == "listed":           # "where I set it": those programs say it themselves now
        new["typist.paste"] = "off"
        out.append("typist.paste")
        for name in manner.letters(app.base):
            manner.change(app.base, f"program {name}", {"clip": "on"})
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
