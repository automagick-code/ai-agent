"""What he says about the roadmap, read by plain code: does he start one, put one thing on it, end it, choose an item, or does he name many big things at once. And his own words cut out of his message exactly.
Careful on purpose: a false alarm is worse than a miss, what is missed the model still understands (the tool roadmap)."""
from __future__ import annotations

import re
import zlib

from .own_words import lines_of, words

LEAD = r"^\W*(?:(?:ok(?:ay)?|now|please|yes|yeah|alright|all right|so|then|hey|good|great|cool)\W+)*"
MAP = r"road\s?map\b(?!\s+(?:page|file|document|doc|tab|feature|slide|chart|table|section|button|panel|view|app|tool|planner|list view|in|as)\b)(?!['\u2019]s)"
START = re.compile(r"\b(?:build|make|start|begin|create|do|open|set up|draw up|sketch(?: out)?|work on|fill|need|want)\s+(?:up\s+|out\s+)?(?:(?:a|an|the|our|my|this|another)\s+)?(?:(?:new|rough|little|quick|project)\s+)*" + MAP + r"|\broad\s?map mode\b", re.I)
ONTO = re.compile(r"^\W*(?:for the )?road\s?map\s*:|\b(?:put|add|write|save|note|move|stick|throw|keep|have|want|goes|belongs|one|something|that'?s|it'?s)\b[^?]{0,400}?\b(?:on|to|onto|in|into|for)\s+(?:the|our|my)\s+" + MAP, re.I | re.S)
ASKS = re.compile(LEAD + r"(?:how|what|why|when|where|which|who|is|are|does|did|do you|was|were|should)\b", re.I)
NOT = re.compile(r"\b(?:don'?t|do not|not|never|without|instead of|no longer|stop)\b[^.!?]{0,30}$|[\"\u201c][^\"\u201d]{0,30}$", re.I)
ENDS = re.compile(LEAD + r"(?:(?:that'?s|that is|this is|that was|that will be)\s+(?:it|all|everything|enough|the list)\b.{0,60}|(?:i'?m|i am|we'?re|we are)\s+(?:done|finished|through)\b.{0,50}|(?:nothing|no) (?:else|more)\b.{0,30})$"
                  r"|\b(?:close|end|leave|exit|stop|finish|done with|finished with)\s+(?:with\s+)?(?:(?:the|this|our)\s+)?(?:road\s?map|collecting)\b", re.I)
BACK = re.compile(LEAD + r"(?:go on|continue|carry on|resume|keep going)(?:\s+with\s+(?:the|this|your)\s+(?:work|job|plan))?\W*$", re.I)
BEGIN = re.compile(LEAD + r"(?:(?:let'?s|let us|can (?:we|you)|could (?:we|you)|we can|i want (?:you )?to|i'?d like (?:you )?to|you can|go ahead and)\s+)?(?:(?:now|please)\s+)?"
                   r"(?:do|start(?: (?:with|on))?|begin(?: (?:with|on))?|build|work on|tackle|take(?: on)?|pick(?: up)?|go (?:on|ahead) with|continue(?: with)?|implement|get started (?:on|with))\s+(.+?)\W*$", re.I)
MAY = re.compile(r"\b(?:let'?s|let us|start|begin|work on|tackle|go (?:ahead|on)|continue|next|first|now)\b|^\W*(?:yes|yeah|yep|ok(?:ay)?|sure|do|build|take)\b", re.I)
YES = re.compile(r"^\W*(?:yes|yep|yeah|sure|ok(?:ay)?|correct|right|done|it'?s done|it is done|close it|mark it(?: as)? done)\b(?!.*\b(?:but|not|n't|still|except|missing|wait|first|also)\b).{0,40}$", re.I | re.S)
SAYS = {"done": re.compile(r"\b(?:done|finished|complete|completed|close|closed|works|ready)\b", re.I), "dropped": re.compile(r"\b(?:drop|remove|forget|delete|scrap|throw|cancel|skip|don'?t (?:need|want)|do not (?:need|want)|no longer|take .{1,60} off)\b", re.I),
        "idea": re.compile(r"\b(?:back|later|reopen|again|not (?:yet|now|done|finished)|wait|stop|undo|isn'?t|idea)\b", re.I)}
SPEC = {"type": "function", "function": {"name": "roadmap", "description": "The project's roadmap: big things the user wants later, in his own words. Use it only when he speaks of it. op: list, read (item: his words and all notes), "
        "add (items, one for each separate big thing), note (item, text: something found out that matters for it), order (order: the numbers, first to last), state (item, state: done, dropped or idea; only after he said so), begin (item: he wants it worked on now, in this chat).",
        "parameters": {"type": "object", "required": ["op"], "properties": {"op": {"type": "string", "enum": ["list", "read", "add", "note", "order", "state", "begin"]}, "item": {"type": "integer"}, "text": {"type": "string"}, "state": {"type": "string", "enum": ["idea", "done", "dropped"]},
            "order": {"type": "array", "items": {"type": "integer"}}, "items": {"type": "array", "items": {"type": "object", "required": ["name", "starts"], "properties": {
                "name": {"type": "string", "description": "2 to 5 words"}, "starts": {"type": "string", "description": "The first 5 to 8 words of his passage about it, copied exactly. The app takes his words from there up to the next item."},
                "ends": {"type": "string", "description": "The last words of the passage, copied exactly; only when what follows belongs to nothing"}, "to": {"type": "integer", "description": "It adds to this item that is there already"}}}}}}}}


def _said(pattern, text: str) -> bool:
    return any(not NOT.search(text[max(0, m.start() - 45):m.start()]) for m in pattern.finditer(text))


def starts(text: str) -> bool:
    """"Hey, let's build a roadmap"."""
    return not ASKS.match(text) and _said(START, text)


def onto(text: str) -> bool:
    """"put this on the roadmap"."""
    return not ASKS.match(text) and _said(ONTO, text)


def ends(text: str) -> bool:
    return len(text) < 200 and bool(ENDS.search(" ".join(text.split())))


def which(text: str, rows: list) -> dict | None:
    """"let's do the login one": the one open item he means. Only when it is said clearly; else the model finds out (op begin)."""
    if hit := _which(text, rows):
        return hit
    first = re.split(r"(?<=[^\W\d_])[.!;:\n]\s*|\s+(?=(?:and )?just\b)", text.strip(), maxsplit=1)      # "let's do the labels one. just a text file with ..." (12-26, d2-road): how he wants it stands behind it
    return _which(first[0], rows) if len(first) > 1 else None


def _which(text: str, rows: list) -> dict | None:
    m = BEGIN.match(" ".join(text.split())) if len(text) <= 160 else None
    if not m or text.strip().endswith("?") and not re.search(r"\b(?:can|could)\b", text, re.I):
        return None
    rest = re.sub(r"\s+(?:next|now|first|today|then|please)$", "", m[1], flags=re.I)
    bare = re.sub(r"\s+(?:from|on|of|off)\s+(?:the|our|my)\s+road\s?map$", "", rest, flags=re.I)
    clear, bare = bare != rest, bare.strip(" \"'\u201c\u201d")
    short = re.sub(r"\s+(?:one|item|thing|idea|feature)$", "", bare, flags=re.I)
    called = {x.lower() for t in (bare, short) for x in (t, re.sub(r"^(?:the|our|my)\s+", "", t, flags=re.I))}
    if exact := next((i for i in rows if i["name"].lower() in called), None):
        return exact
    mine = words(short) - {"the", "that", "this", "our", "my", "with"}
    found = [i for i in rows if mine and mine <= words(i["name"])]
    return found[0] if len(found) == 1 and (clear or short != bare) else None


# ---------- many big wishes in one message ----------
WISH = re.compile(r"^\W*(?:(?:and|also|then|so|ok(?:ay)?|next|plus|another(?: thing)?(?: is)?|\d+[.)])\W+)*(?:let'?s|we(?:'d)? (?:also |really |probably )*(?:need|want|should|could|have to)|i(?:'d| would)? (?:also |really )*(?:want|like|need)|there should|add|implement|integrate|support)\b", re.I)
BIG = re.compile(r"\b(?:features?|functionality|support|system|integrat\w+|import\w*|export\w*|automatic\w*|mode|screen|page|browser|sync\w*|login|account\w*|password\w*|permissions?|search|notifications?|backups?|updat\w+|dashboard|calendar|contacts?|editor|plugins?|themes?|settings|offline|voice|chat|reports?|payments?|store|library|assistant|planner)\b", re.I)
NOW = re.compile(r"\bplan(?:s|ne?d?|ning)?\b|\bstep[- ]by[- ]step\b|\broad\s?map\b|\b(?:right now|today|in one go|all of (?:it|this|these|them) now|start now|traceback|exception|error message)\b|```", re.I)
FILES = re.compile(r"\b[\w-]+\.(?:py|js|ts|css|html?|json|md|txt|bat|ps1|cs|cpp|java|docx?|xlsx?|pdf|csv)\b", re.I)
MANY, LONG = 5, 450


def many(text: str) -> int:
    """How many separate large wishes; 0 = this is no case for a roadmap. One program with many demands ("it should ... it should ...") is one job, a list of small repairs too."""
    text = str(text)
    if not LONG <= len(text) <= 20000 or NOW.search(text) or len(FILES.findall(text)) > 1 or len(re.findall(r"\bit (?:should|must|needs? to|has to)\b", text, re.I)) > 3:
        return 0
    rows = [r for r in lines_of(text) if len(r.split()) >= 6]
    parts = rows if len(rows) >= MANY else [p for p in re.split(r"(?<=[.!?;])\s+|\n+", text) if WISH.match(p) and len(p.split()) >= 6]
    return len(parts) if len(parts) >= MANY and sum(bool(BIG.search(p)) for p in parts) >= max(4, len(parts) * 2 // 3) else 0


# ---------- his own words, exactly ----------
def _tokens(text: str) -> list:
    return [(m[0].lower(), m.start(), m.end()) for m in re.finditer(r"[^\W_]+", text)]


def find(text: str, bit: str, begin: int = 0) -> tuple[int, int] | None:
    """Where these words stand in the text: signs and capitals do not count. The model may add a word at the end: then the first ones do."""
    all_, want = [t for t in _tokens(text) if t[1] >= begin], [t[0] for t in _tokens(bit)]
    for n in dict.fromkeys((len(want), 5, 4, 3)):
        if not want or n > len(want) or n < min(3, len(want)):
            continue
        for k in range(len(all_) - n + 1):
            if [t[0] for t in all_[k:k + n]] == want[:n]:
                return all_[k][1], all_[k + n - 1][2]
    return None


def passages(texts: list[str], asked: list[dict]) -> list[dict | None]:
    """For each {"starts", "ends"} his words from there to the next one (or to the end of the message): {text, of, at, to}, None = he did not say that. The newest message first."""
    spots = []
    for a in asked:
        spots.append(next(((t, hit[0]) for t in reversed(texts) if (hit := find(t, str(a.get("starts") or "")))), None))
    out = []
    for a, spot in zip(asked, spots):
        if spot is None:
            out.append(None)
            continue
        text, at = spot
        end = min((s[1] for s in spots if s and s[0] is text and s[1] > at), default=len(text))
        last = find(text, str(a["ends"]), at) if a.get("ends") else None
        end = last[1] if last and last[1] < end else end
        out.append({"text": bare(text[at:end]), "of": zlib.crc32(text.encode("utf-8", "replace")), "at": at, "to": end})
    return out


def bare(text: str) -> str:
    """Without the number or dot of the next line of his list."""
    return re.sub(r"\n[ \t]*(?:\d{1,3}[.)]|[-*\u2022])\s*$", "", text).strip()


def shorter(word: dict, new: dict) -> None:
    """An item that ran to the end of his message, and now another one is taken out of its end: that part belongs to the new one only."""
    if word.get("of") == new["of"] and word["at"] < new["at"] < word["to"] <= new["to"]:
        word.update(text=bare(word["text"][:new["at"] - word["at"]]), to=new["at"])
