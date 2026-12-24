"""From a finished plan to a workflow that can be run again: what really ran, as exact calls, with blanks for what differs each time (blanks.py), and how the app sees at a glance that a step did its work.
The model is asked at most one question: what the blanks are called and which of them are none."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from .. import danger
from . import blanks, tools
from .ask import T, l, o, one

PIECES = {"do": "use_tool@v2", "find out": "find_out@v5", "code": "code@v1", "plan": "plan@v1", "ask": "output@v1", "output": "output@v1"}
LOOKS = ("read_file", "list_folder", "find_files", "search_files", "read_clipboard", "query_database", "search_in_files", "read_files", "count_in", "compare_files", "calculate", "look_at_pc", "search_web", "open_pages", "web_search", "web_fetch")
TEXT = {"write_file": "content", "copy_to_clipboard": "text"}      # where a tool takes a text that somebody wrote
CODE = re.compile(r"\.(?:py|js|ts|ps1|bat|cmd|sh|json|ini|toml|ya?ml|html?|css|sql|c|cpp|h|java|cs|go|rs)$", re.I)
ADDS = re.compile(r">>|\bAdd-Content\b|\bOut-File\b[^\n]*-Append|\btee\s+-a\b|\bopen\([^)\n]*[\"'](?:a|at|ab|a\+)[\"']|mode\s*=\s*[\"']a", re.I)
SENDS = re.compile(r"\bgit\s+push\b|-X\s*POST\b|-Method\s+[\"']?Post|\bSend-MailMessage\b|\bsmtplib\b|\brequests\.(?:post|put)\b|method\s*=\s*[\"']POST|\b(?:sendmail|mailto|msmtp)\b", re.I)
DEEDS = re.compile(r"\b(?:send|e-?mail|post|publish|upload|buy|order|pay|transfer|submit|append)\b|\bbook (?:a|the|me)\b|\badd (?:a |one |the |another |this |new )*(?:line|row|entry|record)", re.I)
EMPTY = re.compile(r"\|\|\s*(?:true|exit 0|echo)|2>\s*(?:\$null|/dev/null|nul)\b|-ErrorAction\s+(?:SilentlyContinue|Ignore)|-EA\s+(?:0|SilentlyContinue)|\bexit\s+0\s*;?\s*$|catch\s*\{\s*\}", re.I)
SAYS = re.compile(r"^\s*(?:echo|Write-(?:Host|Output)|printf|true|exit(?: 0)?|rem|#|sleep|Start-Sleep|:)(?=\s|$)[^>|;&]*$", re.I)


# ---------- what a step is ----------
def tool_of(step: dict) -> str:
    return str(step["args"].get("tool") or "") if step["piece"].startswith("use_tool") else ""


def inputs_of(step: dict) -> dict:
    return step["args"].get("inputs") or {}


def looks_only(step: dict) -> bool:
    return step["piece"].startswith("find_out") and not step["args"].get("file") or tool_of(step) in LOOKS


def only_once(step: dict, root=None, box=None) -> bool:
    """Doing it twice would do harm: it sends, buys, adds a line. The scripts it starts are looked into as well."""
    if looks_only(step):
        return False
    if step["piece"].startswith("output"):
        return step["args"].get("to") == "helper"
    i, tool = inputs_of(step), tool_of(step)
    if tool == "edit_file":
        return bool(i.get("old_text")) and str(i.get("old_text")) in str(i.get("new_text") or "")
    if tool in ("write_file", "delete", "copy_to_clipboard"):
        return False
    card = box.card(tool) if box is not None and tool else None
    text = whole_text(step, root)
    return bool(card and card.get("once") or ADDS.search(text) or SENDS.search(text) or DEEDS.search(str(step.get("what") or "")))


def whole_text(step: dict, root=None) -> str:
    """The command and the scripts it starts."""
    text = str(inputs_of(step).get("command") or "")
    try:
        return text + "\n" + "\n".join(t for _n, t in danger.scripts(text, Path(root or ".")))
    except (OSError, ValueError):
        return text


def no_repair(old: dict, new: dict) -> str:
    """Why this is no repair but only hides that it failed; "" = it can be one."""
    a, b = (str(inputs_of(x).get("command") or "") for x in (old, new))
    if not b or not a:
        return ""
    if SAYS.match(b) and not SAYS.match(a):
        return "it only prints something and does not do the work"
    if EMPTY.search(b) and not EMPTY.search(a):
        return "it only hides the error"
    return ""


def words_in(value) -> set[str]:
    """What looks like a file or folder in a call."""
    return {w.strip(".,:/").lower() for t in blanks.texts(value) for w in re.findall(r"[^\s\"'`=;|&<>(),]+", t.replace("\\", "/")) if len(w) > 2 and (re.search(r"[./]\w", w) or "\u27e6" in w)}


def needs(steps: list[dict]) -> dict[str, list[str]]:
    """Which steps a step stands on: it uses what the other one brought, or speaks of the same file or folder, or calls the same program. When it can not be seen it counts as needed: something that is sent goes out only when all before it is right."""
    out: dict[str, list[str]] = {}
    for i, s in enumerate(steps):
        mine, on = blanks.used(s["args"]), []
        words, program = words_in(s["args"]), str(inputs_of(s).get("command") or "").split()[:2]
        for b in steps[:i]:
            theirs = words_in({k: v for k, v in b["args"].items()} | {"check": b.get("check") or {}})
            touch = any(x == y or x.startswith(y + "/") or y.startswith(x + "/") for x in words for y in theirs)
            result = any(re.match(rf"(?:from|result)_{re.sub(r'[^a-z0-9]+', '_', str(b['n']).lower())}(?:_|$)", m) or m in (b.get("gives") or []) for m in mine)
            same = bool(program) and program == str(inputs_of(b).get("command") or "").split()[:2]
            if result or any(m.startswith("text_") for m in mine) or not looks_only(b) and (s.get("once") or touch or same) or s["piece"].startswith(("code", "plan")):
                on.append(b["n"])
        out[s["n"]] = on
    return out


# ---------- how one sees that it worked ----------
def check_of(step: dict, gave: str, root, files) -> dict:
    """A look that costs nothing: a file that must be there, one that must be gone, words the answer must hold. Read from the call and from the words of the plan."""
    i, tool, said, out = inputs_of(step), tool_of(step), str(step.get("seen_by") or ""), {}
    if tool in ("write_file", "edit_file"):
        out["file"] = str(i.get("path") or "")
    elif tool == "delete":
        out["gone"] = str(i.get("path") or "")
    else:
        text = said.replace("\\", "/")
        named = blanks.in_calls(files, [{"x": text}])
        if tool == "run_command" and not named:
            m = re.search(r"(?:(?<!\d)>{1,2}|--?o(?:ut(?:put|file)?)?[ =]|--to[ =]|--(?:dest|target)[ =]|-(?:OutFile|Destination|FilePath) )\s*[\"']?([^\s\"'|;&]+)", str(i.get("command") or ""))
            named = [n for n in ([m[1].replace("\\", "/")] if m else []) if n in files or root and (Path(root) / n).is_file()]
        if not named:
            named = [str(v) for k, v in i.items() if re.fullmatch(r"(?i)out|output|to|dest|destination|target|outfile", k) and isinstance(v, str) and root and (Path(root) / v).is_file()]
        if named:
            out["file"] = named[0]
    if out.get("file") and root and (Path(root) / out["file"]).is_file() and not (Path(root) / out["file"]).stat().st_size:
        out["empty"] = True                           # it was empty the first time too
    word = next((m for m in re.findall(r"[\"']([^\"']{2,80})[\"']", said) if m in gave), "")
    if word:
        out["has"] = word
    return out


# ---------- the plan becomes steps ----------
def whole_plan(plans) -> dict:
    """All records of a job as one: a step that became a plan of its own is replaced by what that plan did."""
    if isinstance(plans, dict):
        return plans
    rows = [p for p in plans or [] if isinstance(p, dict)]
    tops = [i for i, p in enumerate(rows) if not p.get("depth")]
    if not tops:
        raise ValueError("there is no plan that could be kept")

    def steps(i: int, seen: tuple) -> list[dict]:
        out = []
        for x in rows[i].get("steps") or []:
            k = x.get("plan")
            if isinstance(k, int) and i < k < len(rows) and k not in seen and x.get("state") == "done":
                out += [{**y, "n": f"{x.get('n')}.{y.get('n')}"} for y in steps(k, (*seen, k))]
            else:
                out.append(x)
        return out
    return {**rows[tops[-1]], "steps": steps(tops[-1], (tops[-1],))}


def ran(plan: dict) -> list[dict]:
    """What really worked, in its order. A call that was mended on the way counts in the form that worked."""
    out: list[dict] = []
    for step in plan.get("steps") or []:
        if not isinstance(step, dict) or step.get("state") not in ("done", None):
            continue
        good = [m for m in step.get("made") or [] if isinstance(m, dict) and (m.get("out") or {}).get("is") == "done"]
        if not good and step.get("how") in ("find out", "ask", "output"):
            good = [{"piece": PIECES[step["how"]], "args": {"question": step["what"]} if step["how"] == "find out" else {"text": str(step.get("result") or step["what"]), "to": "chat"}, "out": {"is": "done", "text": step.get("result")}}]
        for k, m in enumerate(good):
            got, args = m["out"], dict(m.get("args") or {})
            piece = str(m.get("piece") or PIECES.get(step.get("how"), "use_tool@v2"))
            if piece.startswith("use_tool"):
                args = {"tool": got.get("tool") or args.get("tool") or "", "inputs": dict(got.get("inputs") or args.get("inputs") or {})}
                if not args["tool"]:                  # nobody wrote down which tool it was: it stays a request in words
                    args["inputs"] = {}
            row = {"n": f"{step.get('n', len(out) + 1)}{'abcdefghijklmnopqrstuvwxyz'[k % 26] if len(good) > 1 else ''}", "what": str(step.get("what") or "")[:400], "piece": piece, "args": args,
                   "seen_by": str(step.get("seen_by") or "") if m is good[-1] else "", "gave": tools.bare(got.get("result") or "") if piece.startswith("use_tool") else str(got.get("text") or got.get("result") or "")}
            if out and (out[-1]["piece"], out[-1]["args"]) == (row["piece"], row["args"]):
                continue
            while any(r["n"] == row["n"] for r in out):
                row["n"] += "x"
            out.append(row)
    return out


def written_text(step: dict, before: list[dict]) -> tuple[str, str] | None:
    """(the input, the text) when this step holds a text somebody wrote from what the steps before it had brought: next time it must be written anew."""
    key = TEXT.get(tool_of(step)) if step["piece"].startswith("use_tool") else "text" if step["piece"].startswith("output") else None
    where = inputs_of(step) if step["piece"].startswith("use_tool") else step["args"]
    text = str(where.get(key) or "") if key else ""
    left, came = blanks.MARK.sub(" ", text), "\n".join(str(b.get("gave") or "") for b in before)
    own = set(re.findall(r"\d+", left)) & set(re.findall(r"\d+", came))      # a figure that came from there and is no blank: kept as it is, it would be wrong the next time
    if not text or CODE.search(str(where.get("path") or where.get("file") or "")) or len(left.split()) < 8 and not own:
        return None
    return (key, text) if any(b.get("gave") for b in before) else None


def build(plan: dict, message: str = "", root=None, files=None, now: date | None = None, box=None) -> dict:
    """{"steps", "blanks"} by the app alone. Raises ValueError when nothing in the plan ran."""
    files, message, now = files or {}, message or str(plan.get("goal") or ""), now or blanks.today()
    steps = blanks.together(ran(plan), files)
    if not steps:
        raise ValueError("nothing of this plan has run, so there is nothing to save")
    for s in steps:                                   # 1a .. 1f are one step now: it is step 1
        base = s["n"].rstrip("abcdefghijklmnopqrstuvwxyz")
        if s.get("each") and base and not [x for x in steps if x is not s and x["n"].rstrip("abcdefghijklmnopqrstuvwxyz") == base]:
            s["n"] = base
        s["check"] = {} if s.get("each") else check_of(s, s["gave"], root, files)
        s["uses"] = [] if s.get("each") else blanks.in_calls(files, [s["args"]])[:12]
        s["once"] = only_once(s, root, box)
    # the look and the call are read together, so a date in both becomes the same blank; what it brought stays as it was
    both = [{"n": s["n"], "args": {"call": s["args"], "check": s["check"], "what": s["what"]}, "gave": s["gave"]} for s in steps]
    both, found = blanks.find(both, message, files, now)
    for s, b in zip(steps, both):
        s["args"], s["check"] = b["args"]["call"], b["args"]["check"]
        s["what"] = b["args"]["what"]
        if s["piece"].startswith("use_tool"):
            s["args"]["tool"] = tool_of(s)
    for i, s in enumerate(steps):
        text = written_text(s, steps[:i])
        if text:
            name = f"text_{re.sub(r'[^a-z0-9]+', '_', s['n'].lower())}"
            (inputs_of(s) if s["piece"].startswith("use_tool") else s["args"])[text[0]] = f"\u27e6{name}\u27e7"
            found.append({"name": name, "kind": "text", "step": s["n"], "was": text[1], "how": "new"})
    return tidy({"steps": steps, "blanks": found})


def tidy(w: dict) -> dict:
    """Blanks nobody uses go, and so do steps that only looked at something nobody needs any more."""
    while True:
        there = {m for s in w["steps"] for m in blanks.used([s["args"], s.get("check") or {}])}
        w["blanks"] = [b for b in w["blanks"] if b["name"] in there]
        wanted = {b["step"] for b in w["blanks"] if b["kind"] == "step"}
        texts = [i for i, s in enumerate(w["steps"]) if any(m.startswith("text_") for m in blanks.used(s["args"]))]
        gone = [s for i, s in enumerate(w["steps"][:-1]) if looks_only(s) and not s["piece"].startswith("find_out") and s["n"] not in wanted and not any(i < t for t in texts)]
        if not gone:
            return w
        w["steps"] = [s for s in w["steps"] if s not in gone]


def drop(w: dict, name: str) -> None:
    """This is no blank: it is the same each time."""
    b = next(b for b in w["blanks"] if b["name"] == name)
    for s in w["steps"]:
        s["args"], s["check"], s["what"] = blanks.back(s["args"], b), blanks.back(s["check"], b), blanks.back(s["what"], b)
    w["blanks"] = [x for x in w["blanks"] if x is not b]


def call_it(w: dict, old: str, new: str) -> None:
    for s in w["steps"]:
        s["args"], s["check"], s["what"] = blanks.rename(s["args"], old, new), blanks.rename(s["check"], old, new), blanks.rename(s["what"], old, new)
    for b in w["blanks"]:
        b["name"] = new if b["name"] == old else b["name"]


def short_name(goal: str) -> str:
    dull = set("a an the my me i please can you could would to of and for with from it this that into in on out make do get want need all every each so".split())
    words = [w for w in re.findall(r"[\w\-]+", str(goal).lower()) if w not in dull and not w.isdigit()]
    return " ".join(words[:4]) or "workflow"


def name_them(s, w: dict, goal: str, name: str) -> tuple[str, str]:
    """The one question. Its answer only names things and takes blanks away; without one the app's own guess stands. -> (name, what it is for)"""
    for b in w["blanks"]:                             # 12-24: asked with the files among them, the model called open.txt "customer" and Miller "amount". A file is the same each time, unless he names another one
        if b["kind"] == "word" and re.fullmatch(r"[\w ./\\-]*\w\.\w{1,5}", b["was"].strip()):
            b.update(how="new", default=True, what="file " + b["was"].strip())
    rows = [b for b in w["blanks"] if b["kind"] != "step" and not b.get("default")]
    if s is not None and (rows or not name):
        lines = [f"{i}. \"{' '.join(b['was'].split())[:160]}\" ({ {'date': 'a date: ' + blanks.SAID.get(b.get('which'), ''), 'newest': 'the newest file like ' + str(b.get('pattern')), 'word': 'a word of his', 'text': 'a text written from what the steps before had found'}[b['kind']]}), used in: "
                 + "; ".join(x["what"][:100] for x in w["steps"] if b["name"] in blanks.used([x["args"], x["check"]])) for i, b in enumerate(rows, 1)]

        def ok(g) -> str:
            bad = [str(x.get("number")) for x in g.get("blanks") or [] if not 1 <= int(x.get("number") or 0) <= len(rows)]
            return f"there is no number {bad[0]}" if bad else ""
        got = s.ask([f"This job is done and is kept, so it can be done again later: {goal}", "Its steps:", *(f"- {x['what'][:200]}" for x in w["steps"]), *(["In these steps stands:", *lines] if rows else []), "",
                     "One question: what of that is another one the next time?", "- name: what this job is called, 2 to 4 words. - about: what it is for, one sentence.",
                     "- blanks: for each number: name = one or two words for what it is (shop, amount, day); how = \"always the same\" or \"new each time\". A folder, a program and the file it writes to are mostly the same; what he would say anew each time, today's date and the newest file are new."],
                    o(name=T, about=T, blanks=l(o(number={"type": "integer"}, name=T, how=one("always the same", "new each time")), 30)), ok=ok) or {}
        name = name or " ".join(re.sub(r"[^\w\- ]", " ", got.get("name") or "").split())[:50]
        about = got.get("about") or ""
        for x in got.get("blanks") or []:
            b = rows[x["number"] - 1]
            b["how"] = "same" if x.get("how") == "always the same" else "new"
            b["what"] = (x.get("name") or "")[:60]
    else:
        about = ""
    for b in rows:
        if b["how"] == "same":
            drop(w, b["name"])
        elif b["kind"] == "word" and b.get("what"):
            new = "_".join(re.findall(r"\w+", b["what"].lower()))[:30]
            if new and not re.match(r"(?:from|result|text)_", new) and new not in ("file", "name") and new not in blanks.SHIFTS and not any(x["name"] == new for x in w["blanks"]):
                call_it(w, b["name"], new)
    return name or short_name(goal), about or " ".join(str(goal).split())[:200]
