"""IN PLAIN WORDS WHAT ONE STEP DID in his browser or with mouse and keyboard, for the log and the chat (his word 12-28 21:49: "I don't know what website it clicked on, I don't know what button it clicked on").
browse.py notes what it did while it does it; for the rest the call itself says it. Never what was typed into a password box."""
from __future__ import annotations

PLAIN = {"read": "read the page", "look": "looked at the page", "back": "went back one page", "close": "closed the tab", "details": "filled in your details", "password": "filled in a saved password", "new_password": "made and filled in a new password",
         "windows": "looked at which windows are open", "see": "looked at the window", "wait": "waited", "focus": "brought the window to the front", "scroll": "scrolled", "behind": "looked at the data behind the page", "parts": "looked at what the page is made of", "name": "noted what something on the page is", "teach": "let you show it what is what on the page", "here": "read the page you had in front of you"}
MOUSE = {"click": "clicked", "double": "double-clicked", "right": "right-clicked", "drag": "dragged"}


def note(access, text: str, deeds=(), pic: str = "", url: str = "") -> None:
    """url: the page it happened on, so he can open it himself (his word 12-28 21:59). deeds: what the button counts as (click_rules.KINDS); pic: a small picture of a button without a name."""
    access.did = [*getattr(access, "did", []), {"text": text, "deeds": list(deeds), "pic": pic, "url": url}]


def take(access) -> list[dict]:
    rows, access.did = getattr(access, "did", []), []
    return rows


def _called(access, on) -> str:
    """A number of the last look at a window is the name that stood there."""
    from . import hands
    rows, text = (hands._view.get(access.chat_id) or {}).get("controls") or [], str(on or "").strip()
    name = str(rows[int(text) - 1].get("name") or "") if text.isdigit() and 0 < int(text) <= len(rows) else text
    return f"\"{name[:80]}\"" if name and not name.isdigit() else "something without a name"


def words(access, name: str, args: dict) -> str:
    """The sentence when nothing was noted, "" = the log has its own way to say it."""
    op = str(args.get("op") or "").strip().lower()
    if name == "computer":
        window = f" in \"{str(args['window'])[:60]}\"" if args.get("window") else ""
        if op in MOUSE:
            return f"{MOUSE[op]} {_called(access, args.get('on'))}{window}"
        if op == "type":
            return f"typed \"{' '.join(str(args.get('text') or '').split())[:80]}\"{window}"
        if op == "key":
            return f"pressed the keys {args.get('keys') or ''}{window}"
        return f"{PLAIN.get(op, op)}{window}"
    if name == "browser":
        return f"opened {str(args.get('url') or '').split('://', 1)[-1].split('?')[0][:120]}" if op == "open" else f"tried to press number {args.get('number')}" if op == "click" else f"tried to write into number {args.get('number')}" if op == "fill" else PLAIN.get(op, op)
    return ""
