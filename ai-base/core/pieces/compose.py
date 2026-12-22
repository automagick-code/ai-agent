"""The model puts pieces in a row for a request; the app checks that they fit, mends what it can, and asks again with what is wrong."""
from __future__ import annotations

import re

from . import cards as store
from . import chain, knowhow, twelve

SYSTEM = "You plan work for a local agent by putting ready-made pieces in a row. Answer only in the asked form."
TRIES = 3


def listing(cards: dict) -> str:
    """One line per piece: what it does, what it needs, what it gives. Own pieces first: they were made for this user."""
    rows = []
    cards = {n: c for n, c in cards.items() if n not in ("describe_tool", "try_tool", "save_piece", "draft_workflow", "propose_knowhow", "try_knowhow", "draft_project", "save_project")}   # only inside the makers
    for name, card in sorted(cards.items(), key=lambda kv: (kv[1].get("by") == "app", kv[0].endswith("_job"))):
        needs = [f"{s['type']}{' (' + ' '.join(s['ext']) + ')' if s.get('ext') else ''}{'?' if s.get('optional') else ''}" for k, s in card["in"].items() if k != "what"]
        rows.append(f"- {name}: {card['about']}" + (f" Needs: {', '.join(needs)}." if needs else "") + f" Gives: {card['out']}{' (' + ' '.join(card['out_ext']) + ')' if card.get('out_ext') else ''}.")
    return "\n".join(rows)


SHOWN = 60                                            # more pieces than this: the ones whose words fit the request, and all built-in ones


def near(message: str, cards: dict) -> dict:
    if len(cards) <= SHOWN:
        return cards
    words = {w[:6] for w in re.findall(r"[a-z]{3,}", message.lower())}
    rank = sorted((c for c in cards.values() if c.get("by") != "app"), key=lambda c: -len(words & {w[:6] for w in re.findall(r"[a-z]{3,}", (c["name"] + " " + c["about"]).lower())}))
    keep = {n for n, c in cards.items() if c.get("by") == "app"}
    return {n: c for n, c in cards.items() if n in keep | {c["name"] for c in rank[:max(SHOWN - len(keep), 10)]}}


def question(message: str, cards: dict, wrong: list[str] = (), before: list[dict] = ()) -> str:
    rows = ["The request:", "<<<", str(message)[:6000], ">>>", "", "The pieces (? = not required):", listing(cards), "",
            "Put the pieces in the order they must happen. For each: use = the piece's name, what = what exactly it must do here, in one sentence, with the "
            "names, files and numbers from the request.",
            "- The first pieces in the list, before the app's own, were made for this user: when one of them does the work, use it.",
            "- As few pieces as possible. One whole job alone is right when it covers the request.",
            "- Everything the user asked for is covered by a piece. Add nothing they did not ask for.",
            "- A file the user wants written needs a piece that writes it (write_file); an answer alone writes nothing.",
            "- A piece gets what earlier pieces gave; what it needs must come from a piece before it.",
            "- Just talk, or a question you can answer without files or the web: give no pieces."]
    if wrong:
        rows += ["", "Your last answer was: " + ", ".join(str(r.get("use")) for r in before), "It does not fit together:", *(f"- {w}" for w in wrong), "Give the whole row again, put right."]
    return "\n".join(rows)


def shape(cards: dict) -> dict:
    return {"type": "object", "required": ["pieces"], "properties": {"pieces": {"type": "array", "maxItems": 12, "items": {
        "type": "object", "required": ["use", "what"], "properties": {"use": {"type": "string", "enum": sorted(set(cards) - {"describe_tool", "try_tool", "save_piece", "draft_workflow", "propose_knowhow", "try_knowhow", "draft_project", "save_project"})}, "what": {"type": "string"}}}}}}


_FILE = re.compile(r"(?<![\w-])[\w-]+\.(?:md|txt|csv|json|html?|docx?|xlsx?|pdf|py|js)\b", re.I)
_TODO = re.compile(r"\b(?:make|fix|write|change|convert|shrink|resize|find|check|turn|create|add|run|search|look|get|put|send|open|install|delete|rename|figure|need|want)\b", re.I)


def left_out(message: str, rows: list[dict]) -> list[str]:
    """What the request names and the row does not do, as far as code can see (the first try with the real model, 12-21)."""
    said, bad = " ".join(str(r.get("what") or "") for r in rows).lower(), []
    for name in dict.fromkeys(m.lower() for m in _FILE.findall(message)):
        if name not in said:
            bad.append(f"the request names {name}, and no piece says what happens with it")
    if rows and rows[-1].get("use") == "ask_user" and re.search(r"\bbefore\b|\bthen\b|\bfirst\b", message, re.I):
        bad.append("ask_user is the last piece: nothing happens after the user's answer. Put the piece that does the work after it (it only runs after a yes)")
    return bad


def make(ask, message: str, base=None, has_tests: bool = False, usable=None, extra: dict | None = None, short: bool = False) -> tuple[list[dict], list[str]]:
    """(wired rows, what the app added), or ([], []) when no chain came out. usable(card) = may it be used now (its tools are on)."""
    cards = {n: c for n, c in {**store.all_cards(base), **(extra or {})}.items() if usable is None or usable(c)}
    cards = near(message, cards)
    offered = twelve.shortlist(cards) if short else cards
    wrong, rows, best, doubt = [], [], ([], []), False
    said_rows: list[dict] = []                        # in the model's own words (the short list)
    for _ in range(TRIES):
        try:
            answer = ask(question(message, offered, wrong, said_rows), shape(offered), SYSTEM) or {}
        except Exception:
            return best
        rows = [r for r in answer.get("pieces") or [] if isinstance(r, dict)]
        said_rows, rows = rows, twelve.resolve(rows) if short else rows
        if not rows:
            if doubt or best[0] or not _TODO.search(message) or len(message.split()) < 5:
                return best
            doubt, wrong = True, ["you gave no pieces, but the request seems to ask for work. If a piece can do it (also a tool piece), give it; if it is only talk, give none again"]
            continue
        mended, said = chain.mend(rows, cards, has_tests)
        mended, steps = knowhow.with_steps(mended, knowhow.load(base), cards)
        said = said + steps
        wired, wrong = chain.check(mended, cards)
        if not wrong and len(mended) < len([r for r in rows if r.get("use") in cards or chain.body(r)]):
            wrong = ["a piece got lost"]
        unknown = [str(r.get("use")) for r in rows if r.get("use") not in cards and not chain.body(r)]
        wrong = [f"there is no piece called {u}" for u in unknown] + wrong
        if not wrong:
            wrong = left_out(message, rows)
            if not wrong:
                return wired, said
            best = (wired, said)                      # it fits together; asked again only for what seems left out
    return best


def named(message: str, base) -> dict | None:
    """An own workflow or tool piece the user names outright ("run convert_audio on x.wav", or one of its own words)."""
    text = " " + re.sub(r"[\s_-]+", " ", str(message or "").lower()) + " "
    for name, card in store.own(base).items():
        for word in [name, *(card.get("words") or [])]:
            word = re.sub(r"[\s_-]+", " ", str(word).lower()).strip()
            if len(word) > 3 and f" {word} " in re.sub(r"[.,!?:;\"']", " ", text):
                return card
    return None


def what_of(card: dict, message: str) -> str:
    """"Run price watch: 12 TB drives" -> "12 TB drives": the words that call the piece are not part of the job."""
    for word in [card["name"], *(card.get("words") or [])]:
        short = re.sub(r"^\W*(?:please\s+)?(?:run|start|use|do)?\s*(?:the\s+|my\s+)?" + re.sub(r"[_\s-]+", r"[\\s_-]+", re.escape(str(word)).replace("\\ ", " ").replace("\\-", "-")) + r"\b\W*(?:on|for|with|about)?\s*", "", str(message), count=1, flags=re.I)
        if short != message and len(short.strip()) > 2:
            return short.strip()
    return str(message)


_LEARN = re.compile(r"\b(?:get to know|learn (?:how )?to use|find out how to use)\b[^.\n]{0,40}?\b(?:tools?|commands?|server|mcp)\b", re.I)
_MAKER = re.compile(r"\b(?:make|create|build|add|save|design|set up|change|edit|modify)\b[^.\n]{0,60}\b(workflow|puzzle piece|tool (?:piece|for (?:you|yourself|the app|this app|your own use)))\b", re.I)


def maker(message: str) -> str:
    """The user asks the app itself for a new workflow or tool: that maker piece, or ""."""
    from .. import roadmap
    if roadmap.wants(message) == "start":
        return "start_project"
    if _LEARN.search(str(message or "")):
        return "learn_tools"
    hit = _MAKER.search(str(message or ""))
    if not hit or re.search(r"github|\.ya?ml\b", str(message), re.I):
        return ""
    return "make_workflow" if hit[1].lower() == "workflow" else "make_tool_from_script" if re.search(r"\bscript|python\b", message, re.I) else "make_tool"


def lone_job(rows: list[dict], message: str) -> str:
    """The row is really one whole job of jobs.py ("fix_job -> tell_user -> reset_project"): its name, so it runs with all its own care. A job
    writes the files the request names and resets by itself, and the answer at the end always tells the user."""
    from ..workplan import asks
    left = [r for r in rows if r.get("use") not in ("tell_user", "reset_project", "run_tests")]
    files = [f.replace("\\", "/").rsplit("/", 1)[-1].lower() for f in asks.files(message)]
    left = [r for i, r in enumerate(left) if not (i and r.get("use") == "write_file" and any(f in str(r.get("what")).lower() for f in files))]
    return left[0]["use"][:-4] if len(left) == 1 and str(left[0].get("use") or "").endswith("_job") else ""


def worth_asking(message: str) -> bool:
    """May this message be work (so the model is asked which pieces it needs)? Greetings and thanks are not."""
    return len(str(message).split()) >= 5 and bool("?" in message or _TODO.search(message))


def own_fits(message: str, base) -> bool:
    """A tool or workflow of the user (or an imported one) may be just the thing: at least two of its words stand in the request."""
    words = {w[:5] for w in re.findall(r"[a-z]{4,}", str(message).lower())}
    return any(len(words & {w[:5] for w in re.findall(r"[a-z]{4,}", (n + " " + c["about"]).lower())} - {"file", "files", "text", "this", "that", "with", "from"}) >= 2
               for n, c in store.all_cards(base).items() if c.get("by") != "app")


CHOICE = re.compile(r"\b(?:better|best|versus|vs\.?|or|which|instead of|compared? (?:to|with)|worth|should i|recommend)\b", re.I)
_WORLD = re.compile(r"\b(?:better|best|versus|vs\.?|latest|newest|current(?:ly)?|today|price|cost|worth|release|version|compare|compared|recommend|which (?:program|tool|app|library|model|database|one)|still|support(?:s|ed)?)\b", re.I)
_ME = re.compile(r"\b(?:you|your|yourself|we just|you just|that you|above)\b", re.I)


def may_be_dated(message: str) -> bool:
    """A question about products, versions, prices or "what is better": the web knows, memory may be old (user 12-20: search first). Not about this chat."""
    return "?" in str(message) and bool(_WORLD.search(message)) and not _ME.search(message)
