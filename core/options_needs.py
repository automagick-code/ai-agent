"""WHICH SETTINGS COUNT ONLY WITH ANOTHER ONE (his wish 01-01: "night begins at" need not stand there while the tests may run at any hour). The pages fold them away behind three dots at the setting they hang on: static/js/opts.js, rows.
Only what has no effect at all with the present choice stands here. What can still count for one website or one program of its own does not."""
from __future__ import annotations

ON, ANY_RACE = (True,), ("suggest", "self")
# setting: the ones it hangs on, with the answers that make it count; one of them is enough. The dots stand at the first.
NEEDS = {
    "idle.from": [("idle.when", ("night",))], "idle.to": [("idle.when", ("night",))],
    "web.data": [("web.browser", ON)],
    "browser.model_timed": [("browser.model", ("auto",))],
    "browser.tabs_wait": [("browser.tabs", ("close",))], "browser.tabs_idle": [("browser.tabs", ("close",))],
    "models.inside": [("models.switch", ("ask", "auto"))], "models.steps": [("models.inside", ON)],
    "race.wish": [("race.how", ANY_RACE)], "race.slow": [("race.how", ANY_RACE)], "race.worth": [("race.slow", ON)],
    "activity.mark": [("activity.on", ON)], "activity.say": [("activity.on", ON)], "activity.old": [("activity.on", ON)],
    "app.picture_side": [("app.pictures", ON)],
    "typist.where": [("typist.on", ON)], "typist.keys": [("typist.on", ON)], "typist.wait": [("typist.on", ON)],
    "typist.style": [("typist.on", ON), ("typist.paste", ("listed", "all"))], "typist.enter": [("typist.on", ON), ("typist.paste", ("listed", "all"))],
    "typist.least": [("typist.style", ("range",))], "typist.most": [("typist.style", ("range",))], "typist.speed": [("typist.style", ("even", "human"))],
    "backup.days": [("backup.auto", ON)], "backup.keep": [("backup.auto", ON)], "backup.projects": [("backup.auto", ON)],
    "stay.minutes": [("stay.on", ON)], "stay.level": [("stay.on", ON)],
    "mine.again": [("mine.who", ("start",))], "mine.strict": [("mine.who", ("start", "mine"))], "mine.short": [("mine.who", ("start", "mine"))], "mine.learn": [("mine.who", ("start", "mine"))],
}


def of(id_: str) -> dict:
    """What the page gets with a setting: {"needs": [[setting, [answers]], ...]}, or nothing."""
    return {"needs": [[on, list(answers)] for on, answers in NEEDS[id_]]} if id_ in NEEDS else {}
