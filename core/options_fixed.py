"""SETTINGS THAT ARE NO SETTINGS ANY MORE (his word 01-01 08:28 and 09:18: "setting bloat", what has no real downside just works that way). They stand on no page, and what was saved for them no longer counts: everywhere the usual value.
The numbers and reasons: claude/SETTINGS-REVIEW.md. HIDDEN: still there and working, but set somewhere else. WAS: the long names of before, so that the search still finds them."""
from __future__ import annotations

FIXED = {"browser.whole", "browser.hands", "browser.clip", "browser.sight", "browser.behind", "browser.frames", "browser.mine", "browser.mine_tell", "browser.forget_wait",
         "voice.write", "voice.orders", "voice.join", "voice.doubts", "voice.put", "mine.again", "mine.short", "mine.learn"}
HIDDEN = {"browser.small", "browser.top", "browser.tabs_wait", "voice.tidy_there", "voice.send", "phone.only_talk"}      # by kinds of websites, tabs_idle, tidy, turn, and the button "Only messages"
WAS = {"browser.on": "Let the model work in your browser", "browser.place": "Where its page stands", "browser.pointer": "Show me what it presses", "browser.tabs": "Its tabs when a job is done", "browser.tabs_most": "Most tabs at once",
       "browser.tabs_idle": "A tab nobody uses, while the job goes on. Its tab when it asked you something", "browser.with": "What comes with every page. Look behind a page. How it sees a page", "browser.keep_way": "Keep what worked on a website",
       "browser.model": "Another model for looking", "browser.sites": "Go to a website", "browser.pay": "Pay, buy, order", "browser.post": "Send, post, fill in and send off", "browser.account": "Make an account", "browser.close": "Close an account",
       "browser.delete": "Delete, cancel, unsubscribe", "browser.confirm": "Confirm something", "browser.unknown": "Buttons the app can not read", "browser.private": "In a private window", "browser.forget": "Clean up when it leaves a website",
       "browser.cookies": "Cookies", "browser.rules": "Your own rules for websites", "forms.remember": "Remember what goes into forms", "forms.sites": "On which websites", "forms.list": "Use my browser's own list",
       "voice.tidy": "Clean-up of what you said. Clean-up in other programs", "voice.turn": "Send by itself after a pause of. Send right after dictating", "voice.second": "Second listening", "voice.file": "Your own model file", "phone.quiet_from": "Quiet from, quiet until"}


def apply(settings: dict) -> None:
    """Marks them in the list of core/options.py."""
    for id_ in FIXED | HIDDEN:
        settings[id_]["old"] = True
    for id_, words in WAS.items():
        settings[id_]["was"] = words
