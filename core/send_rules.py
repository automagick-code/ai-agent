"""SENDING OUT, KIND BY KIND (his word 12-27 00:58): under "Send out" (options.ACTS) every kind has an answer of its own, and he adds lines of his own: words that stand in a command, and what counts then.
A kind without an answer of its own follows "Send out". Kept in config/send_rules.json: {"kinds": {id: answer}, "own": [{id, name, words, answer}]}. The strictest answer that fits wins (policy.command)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .options import ANSWERS

KINDS = (
    ("push", "Git push", "Saved work goes to GitHub or another git server.", r"\bgit(?:\.exe)?\s+(?:-\S+\s+\S+\s+)*push\b"),
    ("github", "Write on GitHub", "Pull requests, issues, comments, releases, gists, with the program gh.", r"\bgh\s+(?:pr|issue|release|gist|repo)\s+(?:create|comment|edit|delete|merge|close|upload)"),
    ("publish", "Publish a package", "npm publish, twine upload.", r"\b(?:twine\s+upload|npm\s+publish)\b"),
    ("copy", "Copy to another computer or a cloud", "scp, sftp, ftp, rclone.", r"\b(?:scp|sftp|ftp|rclone)\s"),
    ("mail", "Send mail", "By a command or a script. Mail in your browser: page Browser.", r"\bSend-MailMessage\b|\bsmtplib\b"),
)
WEB = ("web", "Upload or post to a web address", "curl, Invoke-WebRequest or a script that sends data to a website. Forms and buttons in your browser: page Browser.")
MOST = 40


def _file(base) -> Path:
    return Path(base) / "config" / "send_rules.json"


def load(base) -> dict:
    try:
        d = json.loads(_file(base).read_text(encoding="utf-8"))
        own = [r for r in d.get("own", []) if isinstance(r, dict) and r.get("name") and r.get("words") and r.get("answer") in ANSWERS]
        return {"kinds": {k: v for k, v in d.get("kinds", {}).items() if v in ANSWERS}, "own": own}
    except (OSError, ValueError, AttributeError, TypeError):
        return {"kinds": {}, "own": []}


def _save(base, d: dict) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def view(base) -> dict:
    d = load(base)
    return {"kinds": [{"id": id_, "label": label, "help": help_, "answer": d["kinds"].get(id_, "")} for id_, label, help_ in (*((k[0], k[1], k[2]) for k in KINDS), WEB)], "own": d["own"]}


def change(base, b: dict) -> dict:
    """{kind, answer ("" = as Send out)}, {own: {id?, name, words, answer}} or {drop: id}."""
    d = load(base)
    if "kind" in b:
        if b["kind"] not in (*(k[0] for k in KINDS), WEB[0]) or b.get("answer") not in (*ANSWERS, "", None):
            raise ValueError("There is no such kind or answer.")
        d["kinds"] = {k: v for k, v in {**d["kinds"], b["kind"]: b.get("answer")}.items() if v}
    elif isinstance(b.get("own"), dict):
        o = b["own"]
        name, words = " ".join(str(o.get("name") or "").split())[:80], ", ".join(filter(None, (" ".join(w.split()) for w in str(o.get("words") or "").split(","))))[:400]
        if not name or not words or min(len(w) for w in words.split(", ")) < 3:
            raise ValueError("Give it a name, and words that stand in such a command, each of three letters or more, for example: dropbox.com, send_report.py")
        if o.get("answer") not in ANSWERS:
            raise ValueError("Choose an answer.")
        id_ = int(o.get("id") or 0) or max((r["id"] for r in d["own"]), default=0) + 1
        d["own"] = [r for r in d["own"] if r["id"] != id_] + [{"id": id_, "name": name, "words": words, "answer": o["answer"]}]
        if len(d["own"]) > MOST:
            raise ValueError(f"At most {MOST} lines of your own.")
        d["own"].sort(key=lambda r: r["id"])
    elif "drop" in b:
        d["own"] = [r for r in d["own"] if r["id"] != b["drop"]]
    else:
        raise ValueError("Nothing to do.")
    _save(base, d)
    return view(base)


def said(base, texts: list[str], sends: str, usual: str) -> list[tuple[str, str, str]]:
    """[(answer, what it is, the line)] for a command and the scripts it starts. sends: the line that made it "Send out", "" = nothing of the usual kinds. A line of his own can also be looser than Send out: then it stands for it."""
    d, out, text = load(base), [], "\n".join(texts)
    mine = [(r["answer"], r["name"], next((x.strip()[:200] for x in text.splitlines() if w.lower() in x.lower()), "")) for r in d["own"] for w in r["words"].split(", ") if w.lower() in text.lower()]
    if sends:
        flat = text + "\n" + sends                    # a script writes ["git", "push"], kinds.look has read it as git push
        hits = [(k[0], k[1]) for k in KINDS if re.search(k[3], flat, re.I)]
        if not hits or re.search(r"\bcurl\b|Invoke-(?:WebRequest|RestMethod)|\b(?:iwr|irm)\b|\b(?:requests|httpx)\.(?:post|put|patch|delete)\(|method\s*=", flat, re.I):
            hits.append(WEB[:2])
        if not mine:
            out = [(d["kinds"].get(id_, usual), f"Send out: {label}", sends) for id_, label in hits]
        else:                                         # his line names this very thing: it counts, and kinds that he set himself
            out = [(d["kinds"][id_], f"Send out: {label}", sends) for id_, label in hits if id_ in d["kinds"]]
    return out + [(a, f"Your line \"{n}\"", line) for a, n, line in mine]
