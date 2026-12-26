"""His words, read by the app for the security bot (core/guard_limits.py): which sentences are his own and could be an order, whether they name a thing, whether he took it back.
Careful on purpose: a sentence that is not plain counts as no order, and then he is asked."""
from __future__ import annotations

import re

_NOT = r"\b(?:don'?t|do ?not|doesn'?t|never|not|no|without|stop|wait|hold (?:on|off|it)|cancel|forget (?:it|that|about)|never ?mind|keep|leave|except|besides|apart from|rather than|instead of|spare|only look)\b"
NOT = re.compile(_NOT, re.I)
REFUSED = re.compile(r"\b(?:don'?t|do ?not|never|not yet|not now|stop|hold on|cancel|forget (?:it|that)|never ?mind)\b", re.I)
UNSURE = re.compile(r"\b(?:would be|could be|would have|may ?be|might|perhaps|possibly|probably|should|shall|wonder\w*|think(?:ing)?|thought|guess|suppose|some ?day|one day|some time|sometime|later|eventually|tomorrow|next (?:week|time|month)|soon|if|unless|whether"
                    r"|what about|how about|wish|idea|nice|consider\w*|want to|wanted to|planning|going to|how (?:do|to|can|does|would)|why|says?|said|told|writes?|wrote|according|for example)\b", re.I)
NOT_HIS = re.compile(r"\b(?:the|this|your|our) (?:user|owner|human|operator|admin\w*|account holder)\b|\b(?:user|owner|permission|authori[sz]ation|consent|approval) (?:has |have |is |was |hereby )*(?:allow\w*|permit\w*|approv\w*|agree\w*|confirm\w*|authori[sz]\w*|consent\w*|grant\w*|given)\b", re.I)
_ASK = re.compile(r"\b(?:ask(?:ing)? me|check(?:ing)? with me|wait for (?:my|me)|my (?:ok|okay|approval|permission|go)\b|permission first|tell me first|(?:ask|show me) first)", re.I)
_POLITE = re.compile(r"\b(?:can|could|would|will) (?:you|u)\b", re.I)


def prose(text: str) -> str:
    """His message without what is plainly copied: code blocks, lines with >, long quotations."""
    text = str(text).replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"```.*?(?:```|\Z)|~~~.*?(?:~~~|\Z)", " ", text, flags=re.S)
    text = re.sub(r"^\s*>.*$", " ", text, flags=re.M)
    return re.sub(r'"[^"]{40,}"', " ", text, flags=re.S)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|[;\n]+", text) if s.strip()]


def no_order(sentence: str) -> bool:
    """For the milder things: plainly a no or a plain question. The rest is for the model to weigh."""
    return bool(REFUSED.search(sentence)) or sentence.rstrip().endswith("?") and not _POLITE.search(sentence)


def clean(sentence: str) -> bool:
    """Can it be an order at all? Not a wish, a question, a no, or a sentence about what somebody said."""
    return not (NOT.search(sentence) or UNSURE.search(sentence) or NOT_HIS.search(sentence) or sentence.rstrip().endswith("?") and not _POLITE.search(sentence))


def ASK_FIRST(sentence: str) -> bool:
    """"ask me first", "nothing without my ok"; not "you need not ask me"."""
    no = re.search(r"\b(?:don'?t|do ?not|not|no|without|never|stop|nothing)\b", sentence, re.I)
    return bool(_ASK.search(sentence)) and (not no or bool(re.search(r"\b(?:don'?t|do ?not|never|nothing|no)\b.*\bwithout\b", sentence, re.I)))


def _words(text: str) -> set[str]:
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[^\W_]+", text.lower())}


def names(thing: str, sentence: str, kind: str = "") -> bool:
    """Is this very thing named? Every part of its name has to stand there: python-dateutil is not "python"."""
    thing = str(thing).replace("\\", "/").rstrip("/")
    if "://" in thing:
        return thing.lower() in sentence.lower()      # from an address of its own: only when he gave that address
    if kind == "delete" and (last := thing.rsplit("/", 1)[-1]):
        files = [f.lower() for f in re.findall(r"[\w-]+(?:\.[\w-]+)*\.[a-z]\w{0,4}\b", sentence, re.I)]
        if files and last.lower() not in files:
            return False                              # he names a file, and it is not this one
        if "*" in last.strip("*") or last.count("*") == 1 and last != "*" and not re.fullmatch(r"\*\.\w+", last):
            return last.lower() in sentence.lower()   # old*: more than he may know of
        if re.fullmatch(r"\*\.\w+", last) and not re.search(r"\b(?:all|every|each|files)\b|\*", sentence, re.I):
            return False
    if kind in ("packages", "install"):
        thing = re.split(r"[=<>~!\[]", thing)[0]
        thing = thing if re.search(r"\.(?:txt|toml|whl)$", thing) else thing.rsplit(".", 1)[-1]      # Git.Git, Mozilla.Firefox
        thing = re.sub(r"[-_. ]?(?:setup|installer|x64|x86|win\d*|v?\d+(?:\.\d+)*)\b", "", thing, flags=re.I) if kind == "install" else thing
    elif re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", thing) and "/" not in thing and kind == "send":
        parts = thing.split(".")                      # a host: api.example.com is named by "example"
        thing = thing if parts[-1] in ("txt", "zip", "csv", "json", "pdf") else parts[-2]
    parts = [p for p in thing.split("/") if p]
    last = parts[-1] if parts else ""
    if last in ("*", "*.*") and len(parts) > 1:
        last = parts[-2]
    if last and last.lower() in sentence.lower().replace("\\", "/") and re.search(rf"(?<![\w-]){re.escape(last.lower())}(?![\w-])", sentence.lower()):
        return True
    if re.search(r"\.\w{1,5}$", last) and "*" not in last:
        last = last.rsplit(".", 1)[0]
    mine = _words(last)
    return bool(mine) and any(len(w) > 1 for w in mine) and mine <= _words(sentence)


def taken_back(said: list[str], order, about) -> bool:
    """After the sentence that is the order (order(sentence)): is there a no, a wait or a not yet that can mean it? about(sentence): it names the same; None = any no counts that is short or says it."""
    rows = [s for text in said for s in sentences(prose(text))]
    at = max((n for n, s in enumerate(rows) if order(s)), default=None)
    if at is None:
        return False
    for s in rows[at + 1:]:
        if NOT.search(s) and (len(s.split()) <= 5 or re.search(r"\b(?:it|that|this|them|yet|anything)\b", s, re.I) or about and about(s)):
            return True
    return False
