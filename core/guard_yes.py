"""A SHORT YES (his wish, 12-26): the model says what it needs, he says "okay, yeah, that's fine", and it counts, for exactly that. Which message is such a yes, what it answers, and whether that names the thing.
The model's question is never his word. It only shows what his yes is about. For the security bot, core/guard.py."""
from __future__ import annotations

import re

from .guard_words import NOT, clean, sentences

TAIL = 1200                                           # of what the model wrote before his answer
KINDS = {"site": "work on a website (fill in forms, press buttons there)", "login": "use one saved login", "tool": "make a tool of its own",
         "web_pay": "this may cost money", "web_account": "this makes an account", "web_close": "this closes an account", "web_terms": "this accepts terms", "web_post": "this sends or posts something", "web_delete": "this deletes or cancels something", "web_confirm": "this confirms something", "web_download": "this downloads a file", "web_unknown": "this presses a button that can not be read"}      # what others may ask with guard.clearly_allowed
_YES = re.compile(r"^\W*(?:(?:ok(?:ay)?|yes|yeah|yep|yup|ya|sure|fine|alright|all right|good|great|perfect|please|go ahead|do it|do that|go for it|please do|sounds good|of course|absolutely|definitely|agreed|allowed|approved"
                  r"|(?:that'?s|that is|it'?s) (?:fine|ok(?:ay)?|good|alright)|you (?:can|may)|i allow (?:it|that))\b[\s,.!]*)+", re.I)
_REST = re.compile(r"^(?:(?:with me|for me|by me|that you do (?:that|it|this)|you do (?:that|it|this)|if you do (?:that|it)|you (?:can|may) do (?:that|it|this)|do (?:that|it|this)|then|now|thanks|thank you|and go|go|this time|this once|for this)\b[\s,.!]*)*$", re.I)
_HOST = re.compile(r"(?<![\w@.-])(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w-])", re.I)
_FILE = re.compile(r"\.(?:txt|pdf|zip|csv|json|py|js|ts|md|html?|css|exe|bat|ps1|log|docx?|xlsx?|png|jpe?g|toml|ya?ml)$", re.I)
PLAIN = {"com", "org", "net", "gov", "edu"}           # "github" alone means github.com, never github.xyz
SPEAKS = {"login": re.compile(r"\b(?:log(?:ged|ging)? ?in(?:to)?|log ?on|sign(?:ing)? ?in(?:to)?|password|account|credentials?)\b", re.I), "tool": re.compile(r"\b(?:tools?|recipes?)\b", re.I),
          "web_pay": re.compile(r"\b(?:pay|buy|order|purchase|book|reserve|subscribe|donate|bid|rent|renew|check ?out)\b", re.I), "web_close": re.compile(r"\b(?:close|delete|cancel|remove|deactivate|get rid of)\b", re.I), "web_account": re.compile(r"\b(?:accounts?|sign(?:ing)? ?(?:me )?up|register|join|profile|membership)\b", re.I),
          "web_delete": re.compile(r"\b(?:delete|remove|cancel|unsubscribe|erase|close|clear|empty|get rid of)\b", re.I), "web_post": re.compile(r"\b(?:send|post|publish|submit|reply|answer|comment|upload|share|message|write|apply|fill|contact|e-?mail|tweet|vote|follow|invite|list|put|register|sign|order|book|buy)\b", re.I),
          **dict.fromkeys(("web_terms", "web_confirm", "web_unknown"), re.compile(r"\b(?:pay|buy|order|purchase|book|reserve|subscribe|donate|bid|rent|renew|send|post|publish|submit|reply|answer|comment|upload|share|message|write|apply|fill|contact|e-?mail|tweet|vote|follow|invite|register|sign|join|create|make|open|close|delete|remove|cancel|unsubscribe|accept|agree|confirm|approve|allow|connect|change|switch|update|save|set)\b", re.I)),
          "web_download": re.compile(r"\b(?:download|get|fetch|save|grab)\b", re.I),
          "site": re.compile(r"\b(?:go to|open|use|visit|fill|enter|submit|register|sign|log ?in|post|book|click|type|do|work|search|download|check|get)\b", re.I)}
MAKES = re.compile(r"\b(?:make|create|build|write|save|add|keep|turn)\b", re.I)


class Said(str):
    """One message of his. asked: what the model had written just before it."""
    asked = ""


def said(text: str, asked: str = "") -> Said:
    out = Said(text)
    out.asked = str(asked or "").strip()[-TAIL:]
    return out


def is_yes(text: str) -> bool:
    """Nothing but a yes. "yes, but not the login" or "ok, tell me more" is something else."""
    text = str(text).replace("\u2019", "'").strip()
    found = _YES.match(text)
    return bool(found) and "?" not in text and not NOT.search(text) and bool(_REST.match(text[found.end():].strip()))


def one_question(asked: str) -> bool:
    """With two questions nobody knows which of them he meant."""
    return bool(asked) and sum(s.rstrip(" *_)\"'").endswith("?") for s in sentences(asked)) <= 1


def hosts(text: str) -> list[str]:
    found = [h.lower().removeprefix("www.") for h in _HOST.findall(text)]
    return list(dict.fromkeys(h for h in found if not _FILE.search(h)))


def things(kind: str, request: str) -> list[str]:
    """What has to be named: every address of the request; a tool has only its kind."""
    return ["(tool)"] if kind == "tool" else hosts(request)


def host_named(host: str, text: str, short: bool = True) -> bool:
    """The address itself, or one it belongs to; short: "github" is enough for github.com."""
    there = hosts(text)
    if any(host == h or host.endswith("." + h) for h in there):
        return True
    parts = host.split(".")
    if not short or parts[-1] not in PLAIN or any(h.split(".")[-2] == parts[-2] for h in there):
        return False                                  # he gave the address, and it is another one
    return bool(re.search(rf"(?<![\w.-]){re.escape(parts[-2])}(?![\w-]|\.\w)", text, re.I))


def order(kind: str, thing: str, sentence: str) -> bool:
    """His own sentence says it: "log in at example.com", "make a tool for that"."""
    said = re.sub(r"\bcancel\b", "end", sentence, flags=re.I) if kind in ("web_delete", "web_close") else re.sub(r"\bwrite\b", "send", sentence, flags=re.I) if kind == "web_post" else sentence      # there it is the order itself, elsewhere a no
    if not clean(said) or not SPEAKS[kind].search(sentence):
        return False
    if kind.startswith("web_"):                       # the website is on his list already: only another one in his words counts against it. Whether it is this very thing the model looks at
        return not hosts(sentence) or host_named(thing, sentence)
    return bool(MAKES.search(sentence)) if kind == "tool" else host_named(thing, sentence)


def covers(kind: str, thing: str, text: str) -> bool:
    """This message is a short yes, and what the model asked before it names the thing."""
    asked = getattr(text, "asked", "")
    if not is_yes(text) or not one_question(asked):
        return False
    if kind == "site":
        return host_named(thing, asked, short=False)
    if not SPEAKS[kind].search(asked):
        return False                                  # it asked for the site, not for the login
    if kind.startswith("web_"):
        return not hosts(asked) or host_named(thing, asked)
    return bool(MAKES.search(asked)) if kind == "tool" else host_named(thing, asked, short=False)

