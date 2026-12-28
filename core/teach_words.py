"""What he did, as plain sentences the model can follow (core/teach.py): In "Notepad": choose "Save as" in the menu. No numbers of places on the screen, never what went into a password box. Only words here, no Windows."""
from __future__ import annotations

import re

from . import program_rules

BROWSERS = {"brave": "Brave", "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "opera": "Opera", "vivaldi": "Vivaldi"}
CONSOLES = {"cmd", "powershell", "pwsh", "windowsterminal", "conhost", "openconsole", "putty", "mintty", "wt"}      # a password is asked there in the open text
BARS = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")
KEYS = {13: "Enter", 9: "Tab", 27: "Esc", 8: "Backspace", 46: "Delete", 45: "Insert", 36: "Home", 35: "End", 33: "Page Up", 34: "Page Down", 38: "Up", 40: "Down", 37: "Left", 39: "Right", 32: "Space", 93: "Menu", 44: "Print Screen",
        187: "+", 188: ",", 189: "-", 190: ".", **{111 + n: f"F{n}" for n in range(1, 25)}}
MEANS = {"Ctrl+S": "save", "Ctrl+C": "copy what is selected", "Ctrl+X": "cut what is selected", "Ctrl+V": "paste what was copied", "Ctrl+A": "select everything", "Ctrl+Z": "undo", "Ctrl+F": "find", "Ctrl+P": "print", "Ctrl+N": "new",
         "Ctrl+O": "open", "Ctrl+T": "new tab", "Ctrl+W": "close the tab", "Alt+F4": "close the window", "Win+E": "open Windows Explorer", "Win+R": "open Run", "Win+D": "show the desktop", "F5": "load again", "F2": "rename"}
KIND = {"Button": "the button", "SplitButton": "the button", "Hyperlink": "the link", "CheckBox": "the check box", "RadioButton": "the choice", "ComboBox": "the list", "Edit": "the text box", "Document": "the page", "Image": "the picture",
        "ListItem": "the entry", "TreeItem": "the entry", "DataItem": "the entry", "TabItem": "the tab", "MenuItem": "the menu entry", "Slider": "the slider", "HeaderItem": "the column", "Text": "the text"}
FIELDS = ("Edit", "ComboBox", "Spinner", "Document")
_SECRET = re.compile(r"pass ?(?:word|code|phrase)|\bpin\b|\bcvc\b|\bcvv\b|security code|secret|one.time|\b2fa\b|\botp\b|api key|token|kennwort|card number", re.I)


def program(where: dict) -> str:
    name = program_rules.name(where.get("program"))
    return BROWSERS.get(name) or program_rules.KNOWN.get(name, "").split(" (")[0] or name.capitalize()


def place(where: dict) -> str:
    """In "Save as" (Notepad)."""
    if where.get("kind") in BARS:
        return "In the taskbar"
    if where.get("kind") in ("Progman", "WorkerW"):
        return "On the desktop"
    title, prog = " ".join(str(where.get("title") or "").split())[:100], program(where)
    if program_rules.name(where.get("program")) in BROWSERS:
        return f"In {prog}, on the page \"{re.sub(r' [-\u2014] (?:Brave|Google Chrome|Microsoft.? Edge|Mozilla Firefox|Opera|Vivaldi).*$', '', title)}\""
    return f"In \"{title}\"" + (f" ({prog})" if prog and prog.lower() not in title.lower() else "") if title else f"In {prog}" if prog else "In the window in front"


def secret(control: dict | None, where: dict):
    """True: a password box. None: not sure, so nothing is kept and he is asked later. False: an ordinary text box."""
    if control and (control.get("secret") is True or _SECRET.search(f"{control.get('name')} {control.get('near')}")):
        return True
    if not control or control.get("secret") is None or control["type"] not in FIELDS or program_rules.name(where.get("program")) in CONSOLES:
        return None
    return False


def called(control: dict | None, spot: str = "") -> str:
    """the button "Save" """
    kind = KIND.get((control or {}).get("type"), "the place")
    if control and control["name"]:
        return f"{kind} \"{control['name']}\""
    if control and control.get("near"):
        return f"{kind} beside \"{control['near']}\""
    return f"{kind} {spot or 'in the window'} (it has no name)"


def click(control: dict | None, button: str = "left", double: bool = False, spot: str = "") -> str:
    it, kind, name = called(control, spot), (control or {}).get("type"), (control or {}).get("name")
    inside = f" in \"{control['in']}\"" if control and control.get("in") and control["in"] != name else ""
    if button == "right":
        return f"Right-click {it}{inside}."
    if double:
        return f"Double-click {it}{inside}."
    if kind == "MenuItem" and name:
        return f"Open the menu \"{name}\"." if control.get("opens") else f"Choose \"{name}\" in the menu."
    if kind == "CheckBox" and control.get("value") in ("on", "off"):      # as it was before the click
        return f"Switch {'off' if control['value'] == 'on' else 'on'} {it}{inside}."
    if kind in ("ListItem", "TreeItem", "DataItem", "RadioButton"):
        return f"Choose {it}{inside}."
    if kind in ("TabItem", "ComboBox"):
        return f"Open {it}{inside}."
    return f"Click into {it}." if kind == "Edit" else f"Click {it}{inside}."


def keys(e: dict) -> str:
    """Ctrl+Shift+S"""
    vk = e["vk"]
    name = KEYS.get(vk) or (chr(vk) if 48 <= vk <= 57 or 65 <= vk <= 90 else str(e.get("char") or "").strip())
    if not name:
        return ""
    return "+".join([w for w in ("Ctrl", "Alt", "Shift", "Win") if e.get(w.lower())] + [name])


def pressed(name: str, times: int = 1) -> str:
    return f"Press {name}" + (f" ({MEANS[name]})" if name in MEANS else "") + (f" {times} times" if times > 1 else "") + "."


def field(control: dict | None) -> str:
    if control and (control["name"] or control.get("near")):
        return f" into \"{control['name'] or control['near']}\""
    return " there"


def typed(control: dict | None, text: str, hidden) -> str:
    if hidden is True:
        return f"Fill the password or secret{field(control)}. It is not written down here: use the saved passwords, or ask."
    if hidden is None:
        return f"Type something{field(control)} (it was not kept, because it could be a password)."
    text = " ".join(text.split("\n")) if text.count("\n") == 1 and text.endswith("\n") else text
    return f"Type \"{text.strip()[:2000]}\"{field(control)}."


def _alike(a: str, b: str) -> int:
    """How many letters are the same from the start."""
    return next((n for n, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


def new_part(before: str, now: str, keys_: str) -> str:
    """What he added to a text box: the box as it was, as it is now, and what the keys gave."""
    if not before.strip() or not now.strip():
        return now.strip()
    a = _alike(before, now)
    b = _alike(before[a:][::-1], now[a:][::-1])
    added = now[a:len(now) - b]
    return now.strip() if len(added) < len(keys_.strip()) / 2 and len(now) < 200 else added.strip()      # he wrote over it: then all of it counts


def line(step: dict) -> str:
    """The sentence as he sees it. A remark of his is no action."""
    if step["kind"] == "said":
        return f"You said: {step['text']}"
    return f"{step['place']}: {step['text'][:1].lower()}{step['text'][1:]}" if step.get("place") else step["text"]
