"""WHAT CAN BE SAID (his wish 12-29 21:12: "voice commands help, and then delete"): the list of all spoken orders, by subject. "Voice commands help" shows all, "voice commands help delete" only those.
tests/test_said_help.py says each example to core/said_orders.py: an order that does not work, or a new one that is missing here, is found there."""
from __future__ import annotations

import re

AGENT, CURSOR, BOTH = "agent", "cursor", ""          # where it works: only in Symphony's message box, only while dictating elsewhere, both
ASK = re.compile(r"(?:(?:show|give|list|open|read)(?: me)? )?(?:the |all |my )*(?:voice (?:commands?|orders?|help)|spoken (?:commands?|orders?))(?: (?:help|list))?(?: (?:(?:for|about|on|with|and then|then|and) )?(?:the )?(?P<of>[\w' ]{2,40}))?"
                 r"|(?:what can i say|help (?:me )?with (?:the )?voice(?: commands?)?)(?: (?:(?:for|about|on|with|to) )?(?:the )?(?P<of2>[\w' ]{2,40}))?", re.I)
CLOSE = re.compile(r"(?:close|hide) (?:the )?(?:voice |commands? )*(?:help|list)", re.I)
GROUPS = [
    ("Send and keys", "send enter submit press key tab", [
        (["send it"], "Sends the message; in another program it presses Enter.", BOTH), (["press space", "press delete", "press backspace three times"], "Presses that key.", BOTH), (["press enter", "press tab", "press arrow left", "press control c"], "These too, and escape, home, end, page up, F5 and so on.", CURSOR), (["space", "delete", "backspace"], "The same without \"press\", when you say nothing else right after a click.", CURSOR)]),
    ("Delete and take back", "delete erase remove clear undo scratch backspace back wrong", [
        (["scratch that"], "The last piece you said goes.", BOTH), (["delete the last sentence"], "The last sentence goes.", BOTH), (["backspace three words", "delete the last word"], "So many words go.", BOTH),
        (["delete all that"], "All you have said since your last click goes.", BOTH), (["delete the entire line"], "The line goes, also what you typed yourself.", BOTH), (["delete everything in the box"], "The whole box is emptied.", BOTH), (["delete the next word", "delete the last two words"], "Right after a click: the words beside the cursor go.", CURSOR), (["undo"], "Takes the last change back.", CURSOR)]),
    ("Move and mark", "move go select mark highlight cursor beginning end", [
        (["go to the end of the line", "go to the beginning"], "Moves the cursor.", CURSOR), (["select the last word", "select the next three words", "select everything"], "Marks it. Then talk, and your words take its place.", CURSOR)]),
    ("Correct", "correct change replace fix learn word name spell clean", [
        (["change llama to lama"], "Changes a word that stands there.", BOTH), (["learn the word Ornith"], "It writes this word right from now on.", BOTH), (["exactly as I said it"], "Undoes the clean-up: every word as you said it.", BOTH)]),
    ("Where your words go", "where cursor pin unpin window agent mode microphone go dictate anywhere", [
        (["change to cursor mode", "dictate anywhere"], "Into the text box you click, in any program.", BOTH), (["change to agent mode", "talk to the agent"], "Into Symphony's message box.", BOTH), (["stay here", "pin Claude"], "Always into one window, while you click elsewhere.", BOTH),
        (["unpin"], "Lets that window go.", BOTH), (["microphone mode"], "Click, speak, click, in place of listening all the time.", BOTH)]),
    ("Listening", "listen sleep wake stop awake", [
        (["hey agent"], "Wakes it up. Your own wake words stand on the page Voice.", BOTH), (["go to sleep"], "It stops listening until you wake it.", BOTH), (["stop"], "It stops reading aloud.", BOTH)]),
    ("Reading aloud", "read aloud speak slower faster louder softer answer voice", [
        (["read it to me"], "Reads the last answer.", AGENT), (["what did I say"], "Reads what stands in the message box.", AGENT), (["slower", "faster", "louder", "softer"], "How it speaks.", AGENT)]),
    ("Answer a question", "allow deny yes no permission question", [
        (["allow it"], "Presses Allow.", AGENT), (["deny it"], "Presses Deny.", AGENT)]),
    ("Teach a job", "teach show watch job lesson", [
        (["watch me do the weekly report"], "It watches and makes a job flow of it.", AGENT), (["done teaching"], "Ends that.", BOTH)]),
    ("Signs and lines", "signs punctuation period comma question mark quote line paragraph parentheses new", [
        (["period", "comma", "question mark", "exclamation point", "colon"], "The sign.", BOTH), (["new line", "new paragraph"], "A new line, without sending.", BOTH), (["quote \u2026 end quote"], "Puts it in quotation marks.", BOTH), (["open parentheses \u2026 close parentheses"], "Puts it in parentheses.", BOTH)]),
    ("This list", "help commands list", [
        (["voice commands help"], "Shows all of this.", BOTH), (["voice commands help delete"], "Only what has to do with deleting. Any word works.", BOTH), (["close the help"], "Closes it.", BOTH)]),
]


def asked(said: str) -> str | None:
    """The subject he named, "" = all of it, None = he did not ask for the list."""
    m = ASK.fullmatch(said)
    if not m:
        return None
    return re.sub(r"^(?:help|list|commands?)\b\s*|\s*\b(?:help|list|commands?|please)$", "", (m["of"] or m["of2"] or "").strip(), flags=re.I).strip()


def listing(of: str = "") -> dict:
    """{groups: [{name, rows: [{say, what, where}]}], of, none}: none = nothing fits that word, so all is shown."""
    words = [w[:-1] if len(w) > 4 and w.endswith("s") else w for w in re.findall(r"\w+", str(of).lower()) if w not in ("the", "a", "an", "to", "and", "it", "for")]
    rows = lambda g: [{"say": say, "what": what, "where": where} for say, what, where in g[2]]      # noqa: E731
    every, out, beside = [{"name": g[0], "rows": rows(g)} for g in GROUPS], [], []
    if words:
        for g in GROUPS:
            if any(w in g[1].split() or w in g[0].lower() for w in words):
                out.append({"name": g[0], "rows": rows(g)})
            elif hits := [r for r in rows(g) if any(re.search(rf"(?<!\w){re.escape(w)}", f"{' '.join(r['say'])} {r['what']}".lower()) for w in words)]:
                beside.append({"name": g[0], "rows": hits})
        out += beside                                 # first the subject itself, then single lines of others
    return {"groups": out or every, "of": of if out else "", "none": of if words and not out else ""}
