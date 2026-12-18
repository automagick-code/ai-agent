"""What the app did before each model call, for the chat window (switch "Show workings") and for reading later.

Before every call it compares with the call before: steps closed, added, dropped; which memories went into the prompt; which tool
answers left the prompt; how big the prompt is. The full prompt of every call is kept in config/prompts/<chat>/<call>.json."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .. import context_budget

KEEP = 100                                            # prompts kept per chat
_ID = re.compile(r"(?m)^- #(\d+)\b")
_SHORT = re.compile(r"Result of step (\d+) \([^\n]*\), shortened to save space")


def _memories(sent: list) -> tuple[set[int], set[int]]:
    """(always-on ones in the instructions, ones in the note at the end)."""
    first = str(sent[0].get("content") or "") if sent and sent[0].get("role") == "system" else ""
    last = str(sent[-1].get("content") or "") if sent and sent[-1].get("role") == "user" else ""
    head = first.split("Things to remember:", 1)[1] if "Things to remember:" in first else ""
    note = last.split("Saved memories that may help", 1)[1] if "Saved memories that may help" in last else ""
    return {int(x) for x in _ID.findall(head)}, {int(x) for x in _ID.findall(note)}


def _raw(sent: list, raws: dict[int, str]) -> set[int]:
    """The calls whose full answer is in the prompt."""
    there = {str(m.get("content") or "") for m in sent if m.get("role") == "tool"}
    return {n for n, text in raws.items() if text in there}


def _span(numbers) -> str:
    numbers, out = sorted(numbers), []
    for n in numbers:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


class Watch:
    def __init__(self, base: Path, chat: str) -> None:
        self.folder = Path(base) / "config" / "prompts" / (re.sub(r"[^\w-]", "_", chat or "no-chat"))
        self.before: dict | None = None
        self.pending: dict | None = None
        self.calls = 0

    def see(self, sent: list, specs: list, steps: list[dict], raws: dict[int, str], note: str) -> None:
        """Called with each prompt, just before it goes to the model."""
        self.calls += 1
        tokens = context_budget.estimate(sent, specs)
        always, noted = _memories(sent)
        shown = _raw(sent, raws)
        short = {int(x) for m in sent if m.get("role") == "user" for x in _SHORT.findall(str(m.get("content") or ""))}
        now = {"tokens": tokens, "always": always, "noted": noted, "shown": shown, "raws": set(raws), "short": short,
               "steps": {s["id"]: (s["n"], s["kind"], s["done"], s["sure"], s["title"]) for s in steps}}
        self._save(sent, specs, tokens)
        said = self._changes(self.before, now)
        self.before = now
        if said:
            self.pending = {"type": "tool", "name": "workings", "ok": True, "detail": " · ".join(said[:4])[:200],
                            "result": "\n".join(said) + f"\n\nPrompt about {tokens:,} tokens; full answers of calls in it: {_span(shown) or 'none'}."
                                      + f"\nSaved as {self.folder.name}/{self.calls:03d}.json\n\nNote sent at the end:\n{note[:3500]}"}

    def take(self) -> dict | None:
        out, self.pending = self.pending, None
        return out

    def _changes(self, old: dict | None, new: dict) -> list[str]:
        out = [f"prompt {new['tokens'] / 1000:.1f}k" + (f" ({(new['tokens'] - old['tokens']) / 1000:+.1f}k)" if old else "")]
        old = old or {"always": set(), "noted": set(), "shown": set(), "raws": set(), "steps": {}, "short": set()}
        if new["short"] - old["short"]:
            out.append(f"prompt was too full: results of steps {_span(new['short'] - old['short'])} shortened (look_again with step shows them whole)")
        for sid, (n, kind, done, sure, title) in new["steps"].items():
            was = old["steps"].get(sid)
            if was is None:
                out.append(f"step {n} {'added' if old['steps'] else 'planned'}: {kind}: {title[:80]}")
            elif done and not was[2]:
                out.append(f"step {n} dropped" if sure == "dropped" else f"step {n} closed ({sure or 'no proof'})")
        gone = [old["steps"][s][0] for s in old["steps"] if s not in new["steps"]]
        out += [f"step {n} removed" for n in gone]
        if new["always"] != old["always"]:
            out.append("always-on memories: " + (" ".join(f"#{x}" for x in sorted(new["always"])) or "none"))
        plus, minus = new["noted"] - old["noted"], old["noted"] - new["noted"]
        if plus or minus:
            out.append("memories in the note: " + " ".join([f"+#{x}" for x in sorted(plus)] + [f"-#{x}" for x in sorted(minus)]))
        left = (old["shown"] - new["shown"]) & new["raws"]
        if left:
            out.append(f"answers of calls {_span(left)} left the prompt (their step's result stays)")
        return out

    def _save(self, sent: list, specs: list, tokens: int) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            names = sorted(self.folder.glob("*.json"))
            if not self.calls - 1 and names:          # a new reply: number on from the last file
                self.calls = int(names[-1].stem) + 1 if names[-1].stem.isdigit() else 1
            (self.folder / f"{self.calls:03d}.json").write_text(json.dumps(
                {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "tokens": tokens, "tools": [s["function"]["name"] for s in specs], "messages": sent},
                ensure_ascii=False, indent=1), encoding="utf-8")
            for old in sorted(self.folder.glob("*.json"))[:-KEEP]:
                try:
                    old.unlink()
                except OSError:
                    pass
        except OSError:
            pass
