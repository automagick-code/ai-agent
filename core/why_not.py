"""WHY A STEP DID NOT WORK, in one sentence for HIM (his word 12-29 00:24: "It doesn't tell me anything. Just says did not work"). What the tools give back is written for the model ("op read", "tool computer"); here it becomes plain words, with one answer first: was it his permissions or not?"""
from __future__ import annotations

import re

KNOWN = (  # what stands in the answer -> what he reads
    (r"did not finish this in time", "the browser took too long"),
    (r"no page before this one|next page in history", "there was no page before it to go back to"),
    (r"page changed since|changed since you looked", "the page had changed in the meantime"),
    (r"not on the page any more", "that button was gone from the page"),
    (r"not to be seen on the page", "it is hidden on the page now"),
    (r"is grey|\bgrey\b.*(?:button|now)", "the button is gray, the page does not take it now"),
    (r"was not looked at first", "it has to look at a page before it presses something there; it did that next"),
    (r"no page is open in this chat", "no page was open"),
    (r"took the cursor out of the box", "the page took the cursor away while it typed"),
    (r"password can be seen on this page", "a password was visible, so no picture was taken"),
    (r"picture could not be looked at|gave no picture", "it got no picture of the page"),
    (r"no browser|not connected|browser is closed|extension", "your browser was not connected"),
    (r"tab was closed", "the tab had been closed"),
    (r"user stopped it|STOPPED", "you stopped it"),
    (r"warning list", "the website is on a warning list"),
    (r"HTTP (?:error )?40[13]|forbidden|access denied", "the website does not let programs in"),
    (r"HTTP (?:error )?404|not found", "it does not exist there"),
    (r"HTTP (?:error )?429|too many requests", "the website said: too many requests"),
    (r"HTTP (?:error )?5\d\d", "the website had a fault of its own"),
    (r"timed out|timeout|took too long", "it took too long"),
    (r"no file or folder|no such file", "that file is not there"),
    (r"first way|switched this way off|something else comes first", "what you set for this job, program or website puts another way first"),
)
HELD = re.compile(r"not allowed|did not allow|said no|never (?:touch|done)|the user has (?:set|put)|switched off|not on the list|denied|waits? for (?:his|the user)|for later", re.I)


def held(said: str, codes=()) -> bool:
    """Was it held back by him, his permissions or the security bot?"""
    return "refused" in codes or bool(HELD.search(str(said)))


def say(said: str, codes=()) -> str:
    """"" = nothing is known about it."""
    text = " ".join(str(said or "").split())
    if not text and "refused" not in codes:
        return ""
    found = next((plain for pattern, plain in KNOWN if re.search(pattern, text, re.I)), "")
    if not found:                                     # its own first sentence, without what is only meant for the model
        text = re.sub(r"\[[^\]]*\]?|\((?:op|tool) [^)]*\)|^(?:ERROR|NOT RUN|error):\s*", "", text, flags=re.I).strip()
        first = re.split(r"(?<=[.!?])\s", text)[0][:200].rstrip(". ")
        found = "" if not first or re.search(r"\bop \w+\b|\btool \w+\b", first) else first[0].lower() + first[1:] if not first[:2].isupper() else first
    if held(text, codes):
        return f"your permissions or settings held it back{': ' + found if found else ''}"
    return f"{found} (not your permissions)" if found else ""
