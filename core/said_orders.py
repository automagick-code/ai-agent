"""What he says TO the box instead of into it: "send it", "scratch that", "backspace ten words", "change lama to llama", "learn the word Ornith", "go to sleep" (his wish, 12-26 16:54).
An order counts only when it is all he said between two pauses, or "send it" as the very last sentence. In the middle of a sentence it is a word like any other. Plain code, no model."""
from __future__ import annotations

import re

from core import caret, said_aloud, said_help

NUMBERS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())} | {"a": 1, "the last": 1, "last": 1, "thirty": 30, "forty": 40, "fifty": 50, "a couple of": 2, "a few": 3}
_N = r"(\d+|" + "|".join(sorted(map(re.escape, NUMBERS), key=len, reverse=True)) + ")"
_DEL = r"(?:back\s?space|delete|erase|remove|take (?:back|out)|go back)"
SEND = re.compile(r"(?:ok(?:ay)? |now |please )*(?:sen[dt] (?:it|that|this|now|message|the message|it now|it off)|send|over and out)|sent|sen|sun", re.I)      # his "Send." came as "Sun" (12-27 17:46)
LAST = re.compile(r"(?:^|(?<=[.?!,])\s*|\s)(?:ok(?:ay)?,? |now,? |please,? )*(send (?:it|that|this|now|the message|it now|it off))[.!]*\s*$", re.I)
ORDERS = [
    ("back", re.compile(rf"{_DEL} (?:the )?(?:last )?{_N} words?", re.I)), ("back1", re.compile(rf"{_DEL}(?: the| that)?(?: last)? word", re.I)),
    ("sentence", re.compile(rf"{_DEL} (?:the |that )?(?:last )?(?:sentence|line)", re.I)),
    ("scratch", re.compile(r"(?:scratch|strike|undo|delete|erase|forget) that|never ?mind that|take that back", re.I)),
    ("clear", re.compile(r"(?:clear|delete|erase) (?:everything|it all|all(?: of it)?|the (?:whole )?box|the text)|start (?:all )?over", re.I)),
    ("change", re.compile(r"(?:change|replace|correct) (?:the word )?(.+?) (?:to|with|into|by)(?: the word)? (.+)", re.I)),
    ("learn", re.compile(r"(?:learn|remember|add|save) (?:the |this |a )?(?:new )?(?:word|name) (.+)", re.I)),
    ("asis", re.compile(r"(?:(?:put|leave|write|show|type|keep) (?:it|that) )?(?:(?:exactly|just) )?(?:as|how|like|the way) i said (?:it|that)|undo the clean ?-?up", re.I)),
    ("sleep", re.compile(r"(?:go (?:back )?to sleep|stop listening|sleep now|that'?s all for now|good ?night)(?: now)?", re.I)),
    ("quiet", re.compile(r"(?:stop|stop (?:talking|reading|speaking)|be quiet|shut up|quiet|enough)", re.I)),
    ("read", re.compile(r"(?:read (?:it|that|this|the (?:last )?(?:answer|reply))(?: (?:to me|again|back|aloud|out loud))*|say that again)", re.I)),
    ("readbox", re.compile(r"(?:read (?:back )?what i said|what did i (?:just )?say|read (?:me )?(?:the|my) (?:box|text|message)(?: back)?)", re.I)),
    ("allow", re.compile(r"(?:allow|allow it|yes allow it)", re.I)), ("deny", re.compile(r"(?:deny|deny it|don'?t allow it|do not allow it)", re.I)),
    ("slower", re.compile(r"(?:speak|talk|read) (?:more slowly|slower)|slower(?: please)?", re.I)), ("faster", re.compile(r"(?:speak|talk|read) (?:faster|more quickly)|faster(?: please)?", re.I)),
    ("louder", re.compile(r"(?:speak |talk )?(?:louder|speak up)(?: please)?", re.I)), ("softer", re.compile(r"(?:speak |talk )?(?:softer|quieter)(?: please)?", re.I)),
]
# where his words go (core/dictate.py)
PLACE = [("pin", re.compile(r"(?:pin|lock|keep) (?:it |this |the |to |on |my )*(?:window|program|here)|pin (?:it|this)|(?:stay|keep (?:typing|writing|dictating)) (?:here|(?:in|on|with) (?:this|the) (?:window|program))", re.I)),
         ("unpin", re.compile(r"un ?pin(?: (?:it|this|(?:the |this )?window))?|(?:let go of|release|unlock|free) (?:the |this )?window|follow (?:me|my (?:cursor|mouse))", re.I)),
         ("cursor", re.compile(r"(?:start |switch to )?(?:dictate|dictation|type|write) (?:anywhere|everywhere)(?: mode)?|(?:dictate|type|write) (?:where|at) (?:my|the) (?:cursor|mouse)(?: is)?", re.I)),
         ("agent", re.compile(r"(?:talk|speak|switch|go|dictate|back) (?:back )?to (?:the |my )?(?:agent|symphony)|(?:stop|end) (?:dictating|dictation|dictate)(?: anywhere)?", re.I))]
# "change to cursor mode", "pin mode", "switch to the microphone" (his wish 12-27 21:24); alone or after the wake words
MODE = re.compile(r"(?:(?:can you |could you )?(?:change|switch|go|set|turn|put)(?: it| yourself| me| over| back)* (?:in)?to )?(?:the |my )?(cursor|dictation|dictate|agent|chat|pin|pinned|pinning|pinned window|microphone|mic|headphones?|hands[- ]?free)(?: (mode|please))*", re.I)
MODES = {"cursor": "cursor", "dictation": "cursor", "dictate": "cursor", "agent": "agent", "chat": "agent", "pin": "pin", "pinned": "pin", "pinning": "pin", "pinned window": "pin", "microphone": "mic", "mic": "mic"}
PIN_TO = re.compile(r"pin (?:it )?(?:to )?(?:the )?(\w+(?: \w+){0,2}?)(?: window)?", re.I)      # "pin Claude": he names the window
# a lesson (core/teach.py): "watch me", "I'll teach you something", "watch me do the weekly report"; "done teaching"
TEACH = re.compile(r"(?:(?:ok(?:ay)?|now|hey) )*(?:watch me|(?:i(?:'ll| will| want to| am going to|'m going to) |let me )?(?:teach|show) you (?:something(?: new)?|a (?:new )?(?:job|task)|how to (?P<how>.+))|start teaching)(?: do (?P<do>.+))?", re.I)
TAUGHT = re.compile(r"(?:(?:ok(?:ay)?|now|i'?m|i am|we'?re) )*(?:done|finished|stop|end) (?:teaching|showing(?: you)?|the lesson|watching(?: me)?)", re.I)
_KEYS = {"enter": "enter", "return": "enter", "tab": "tab", "escape": "escape", "esc": "escape", "space": "space", "spacebar": "space", "space bar": "space", "delete": "delete", "backspace": "backspace", "back space": "backspace",
         **{f"{a}{b}": b for a in ("", "arrow ", "cursor ") for b in ("left", "right", "up", "down")}, **{f"{b} arrow": b for b in ("left", "right", "up", "down")}, "home": "home", "end": "end", "page up": "page up", "page down": "page down", **{f"{f} {n}".replace("f ", "f"): f"f{n}" for f in "f" for n in range(1, 13)}}
_TIMES = rf"(?: (?:(?P<twice>twice)|(?P<times>{_N[1:-1]}) times?))?"
KEY = re.compile(rf"(?:press|hit|push|tap) (?:on )?(?:the )?(?P<held>(?:(?:control|ctrl|shift|alt) (?:and |plus )?)*)(?P<key>{'|'.join(sorted(map(re.escape, _KEYS), key=len, reverse=True))}|(?<=[a-z] )[a-z])(?: (?:key|button))?{_TIMES}", re.I)      # his word 01-01: "press space", "press delete three times"
BARE = {"space": "space", "spacebar": "space", "space bar": "space", "delete": "delete", "backspace": "backspace", "back space": "backspace"}      # without "press": only when it is all he says right after a click
MARKED = re.compile(r"(?:delete|erase|remove|scratch|clear) (?:that|this|it)", re.I)
AWAY = [(re.compile(rf"{_DEL} (?:the )?(?:last |previous )?{_N} words?", re.I), "ctrl+backspace"), (re.compile(rf"{_DEL} (?:the )?(?:last |previous )word", re.I), "ctrl+backspace"),
        (re.compile(rf"{_DEL} (?:the )?next (?:{_N} )?words?", re.I), "ctrl+delete"), (re.compile(rf"(?:select|mark|highlight) (?:the )?(?:last |previous )(?:{_N} )?words?", re.I), "ctrl+shift+left"), (re.compile(rf"(?:select|mark|highlight) (?:the )?next (?:{_N} )?words?", re.I), "ctrl+shift+right")]
GO = [(re.compile(r"(?:go|jump) to the (?:beginning|start)(?: of the line)?", re.I), "home"), (re.compile(r"(?:go|jump) to the end(?: of the line)?", re.I), "end"),
      (re.compile(r"(?:go|jump) to the (?:beginning|start|top) of the (?:text|box|message|page)", re.I), "ctrl+home"), (re.compile(r"(?:go|jump) to the (?:end|bottom) of the (?:text|box|message|page)", re.I), "ctrl+end"), (re.compile(r"(?:select|mark|highlight) (?:all|everything)", re.I), "ctrl+a")]
AT_CURSOR = ("back", "back1", "sentence", "scratch", "clear", "change", "learn", "asis", "sleep", "quiet")      # "allow it" or "slower" said to another program is text
# his own way of saying it (12-27 17:43, all of it came out as text): "delete all that", "backspace the entire line"
_GO = r"(?:back ?space|delete|erase|remove|clear|scratch|cancel|take (?:back|out|away)|get rid of|wipe)"
WIPE = [("box", re.compile(rf"{_GO} (?:everything|all(?: of)?(?: the)?(?: text)?|the (?:entire |whole )?(?:text|thing)) (?:in|from|out of) (?:the|this|that) (?:entire |whole )?(?:text ?)?(?:box|field|window)|{_GO} the (?:entire|whole) (?:text ?)?(?:box|field)|select (?:all|everything) and {_GO}(?: it)?", re.I)),
        ("line", re.compile(rf"{_GO}(?: and)? (?:out )?(?:the |that |this )?(?:entire |whole |full |last |current )*line", re.I)),
        ("clear", re.compile(rf"{_GO} (?:all (?:of )?(?:that|this|it)|that all|this all|it all|everything|all|the (?:whole|entire) thing|(?:everything|all|what) (?:that )?i(?: just| have)? (?:said|wrote|dictated))", re.I))]
AGAIN = re.compile(r"undo|undo it|control z|bring it back|put it back", re.I)
_SOFT = re.compile(r"^(?:(?:and|ok|okay|now|please|no|just|then|so) )+|(?: (?:please|now|again))+$", re.I)
PAGE = ("sleep", "quiet", "read", "readbox", "allow", "deny", "slower", "faster", "louder", "softer", "help", "nohelp")      # the page does these (static/js/talk.js)


def _bare(text: str) -> str:
    return " ".join(re.sub(r"[.,;:!?\u2026\"]+", " ", str(text)).split())


def _words_off(box: str, n: int) -> str:
    return re.sub(rf"(?:\s*\S+){{1,{max(1, min(n, 500))}}}\s*$", "", box)


def _find(box: str, wrong: str) -> re.Match | None:
    """The last place where it stands, as he would say it: signs and capitals do not count."""
    bits = [re.escape(w) for w in re.findall(r"[^\W_]+(?:'\w+)?", wrong)]
    hits = list(re.finditer(r"(?<!\w)" + r"[\W_]+".join(bits) + r"(?!\w)", box, re.I)) if bits else []
    return hits[-1] if hits else None


def _key(said: str, plain: str, box: str, cursor: bool) -> str:
    """The keys he names, "" = none. Without the word "press" only in another program and right after a click, when nothing of this stands there yet: in the middle of a sentence "space" and "delete" are words."""
    count = lambda w: f" x{n}" if (n := int(w) if w.isdigit() else NUMBERS[w.lower()]) > 1 else ""      # noqa: E731
    if m := KEY.fullmatch(said):
        held = "".join(f"{ {'control': 'ctrl'}.get(w, w) }+" for w in re.findall(r"control|ctrl|shift|alt", m["held"].lower()))
        name = _KEYS.get(m["key"].lower(), "") or m["key"].lower()
        if not cursor and (held or name not in ("space", "delete", "backspace", "left", "right", "home", "end")):      # in Symphony's own box the page does these few (static/js/talk.js)
            return ""
        return held + name + (" x2" if m["twice"] else count(m["times"]) if m["times"] else "") if len(name) > 1 or held else ""
    if not cursor:
        return ""
    for pattern, key in GO:
        if pattern.fullmatch(plain):
            return key
    if box.strip():
        return ""
    if plain.lower() in BARE:
        return BARE[plain.lower()]
    if MARKED.fullmatch(plain):
        return "delete" if (caret.around() or {"marked": True})["marked"] else ""
    for pattern, key in AWAY:
        if m := pattern.fullmatch(plain):
            return key + (count(m[1]) if m.re.groups and m[1] else "")
    return ""


def order(raw: str, box: str = "", last: str = "", cursor: bool = False) -> dict | None:
    """raw: all he said between two pauses. None = it is text. {"box", "do", "said"}: the box as it is now, what the page still does, what he is told.
    cursor: he dictates into another program; box is what was typed there."""
    said = _bare(raw)
    if not said or len(said) > 200:
        return None
    if SEND.fullmatch(said):
        return {"box": box, "do": "send", "said": ""}
    plain = _SOFT.sub("", said)
    plain = re.sub(r"^(.+?)(?: (?:and )?\1)+$", r"\1", plain, flags=re.I)      # said twice, because it did not work at once
    if (of := said_help.asked(said)) is not None:    # "voice commands help", "voice commands help delete"
        return {"box": box, "do": "help", "name": of, "said": ""}
    if said_help.CLOSE.fullmatch(said):
        return {"box": box, "do": "nohelp", "said": ""}
    for name, pattern in WIPE:
        if pattern.fullmatch(plain):
            if cursor and name != "clear":
                return {"box": "", "do": "key", "key": name, "said": "The line is gone" if name == "line" else "Empty again"}
            left = box.rstrip()
            return {"box": left[:left.rfind("\n") + 1].rstrip() if name == "line" else "", "do": "", "said": "The line is gone" if name == "line" else "Empty again"}
    if cursor and AGAIN.fullmatch(plain):
        return {"box": box, "do": "key", "key": "undo", "said": "Undone"}
    for name, pattern in PLACE:
        if pattern.fullmatch(said):
            return {"box": box, "do": name, "said": ""}
    if (m := MODE.fullmatch(said)) and (m[2] or m.start(1) > 4):      # the bare word "agent" or "the cursor" is text
        return {"box": box, "do": MODES.get(m[1].lower(), "agent"), "said": ""}
    if m := PIN_TO.fullmatch(said):
        return {"box": box, "do": "pin", "name": m[1], "said": ""}
    if TAUGHT.fullmatch(said):
        return {"box": box, "do": "taught", "said": ""}
    if not cursor and (m := TEACH.fullmatch(said)):
        return {"box": box, "do": "teach", "name": (m["how"] or m["do"] or "")[:60], "said": ""}
    if key := _key(said, plain, box, cursor):
        return {"box": box, "do": "key", "key": key, "said": "Pressed " + key.replace("ctrl", "Ctrl").replace(" x", ", times ")}
    for name, pattern in ORDERS:
        m = pattern.fullmatch(said)
        if not m or cursor and name not in AT_CURSOR:
            continue
        if name in PAGE or name == "asis":              # web/voice_again.py knows what he said
            return {"box": box, "do": name, "said": ""}
        if name in ("back", "back1"):
            n = 1 if name == "back1" else int(m[1]) if m[1].isdigit() else NUMBERS[m[1].lower()]
            return {"box": _words_off(box, n), "do": "", "said": f"{n} word{'s' if n > 1 else ''} taken back"}
        if name == "sentence":
            cut = re.sub(r"(?:(?<=[.?!])|(?<=\n)|^)[^.?!\n]*[.?!\s]*$", "", box.rstrip(), count=1)
            return {"box": cut.rstrip(), "do": "", "said": "The last sentence is gone"}
        if name == "scratch":
            gone = box.rstrip()
            return {"box": (gone[:-len(last.rstrip())] if last.strip() and gone.endswith(last.rstrip()) else _words_off(gone, 10**3) if not last.strip() else gone).rstrip(), "do": "", "said": "Taken back"}
        if name == "clear":
            return {"box": "", "do": "", "said": "Empty again"}
        if name == "learn":
            return {"box": box, "do": "", "learn": spelled(m[1]), "said": f"Learned: {spelled(m[1])}"}
        if name == "change":                          # only when that word stands there: "change the oil to 5W30" is a sentence
            hit = _find(box, m[1])
            if not hit:
                return None
            new = spelled(m[2])
            return {"box": box[:hit.start()] + new + box[hit.end():], "do": "", "said": f"{hit[0]} is now {new}"}
    return None


def join(box: str, text: str, only: bool = False) -> str:
    """What was said goes behind what stands there."""
    inside = re.search(r'(?:^|[\s(])["(]$', box)      # right behind an opening quote
    if text[:1] in (said_aloud.CLOSES, ")", " ") or inside:
        return (box if text == " " else box.rstrip()) + text.replace(said_aloud.CLOSES, '"')
    text = text.replace(said_aloud.CLOSES, '"')
    if only and box.strip() and not re.search(r"[.?!:\n]\s*$", box):
        text = re.sub(r"^[\w']+", lambda m: said_aloud.low(m[0]), text)      # the sentence goes on after a pause
    return text if not box.strip() else box.rstrip() + ("" if text[:1] in ",.;:?!\n" else "\n" if box.endswith("\n") else " ") + text


def mixed(raw: str, box: str, last: str, write, only: bool = True) -> dict | None:
    """Orders in the same breath as text, each a sentence of its own: "... on Monday. Scratch that. On Tuesday." write: makes writing of what is text. Only for taking back, so that a wrong guess costs one sentence. None = there is no order in it."""
    bits = [b for b in re.split(r"(?<=[.?!,])\s+", raw.strip()) if b]
    did = [bool((o := order(b, "a b", "b")) and not o["do"] and not o.get("learn") and o["said"] and not re.match(r"\W*(?:change|replace|correct)\b", b, re.I)) for b in bits]
    if len(bits) < 2 or not any(did):
        return None
    text = []
    for b, is_order in [*zip(bits, did), ("", True)]:
        if not is_order:
            text.append(b)
            continue
        if text and (new := write(" ".join(text))):
            box, last = join(box, new, only), new
        text = []
        if b:
            box, last = order(b, box, last)["box"], ""
    return {"box": box, "last": last.replace(said_aloud.CLOSES, '"')}


def spelled(text: str) -> str:
    """"O R N I T H" or "o-r-n-i-t-h" is one word."""
    bits = re.split(r"[\s.\-]+", text.strip())
    return "".join(bits).capitalize() if len(bits) > 2 and all(len(b) == 1 for b in bits) else text.strip()


def ends_with_send(raw: str) -> str | None:
    """"... and mow the lawn. Send it." -> the text without it, None = he did not say so. Only as a sentence of its own at the very end, or after a comma."""
    m = LAST.search(raw)
    if not m or not raw[:m.start()].strip():
        return None
    before = raw[:m.start()].rstrip()
    return before.rstrip(",") if raw[len(before):len(before) + 1].isspace() and before[-1:] in ".?!," else None


def woke(raw: str, wake: str) -> str | None:
    """What he said behind the wake words, "" = only them, None = they were not there. The listener writes "Hey, Agent." or "hey agents": both count."""
    bits = [re.escape(w) for w in re.findall(r"\w+", wake)]
    m = re.search(r"(?<!\w)" + r"[\W_]+".join(bits) + r"s?(?!\w)[\s,.!?:;]*", raw, re.I) if bits else None
    return raw[m.end():].strip() if m and len(re.findall(r"\w+", raw[:m.start()])) <= 1 else None
