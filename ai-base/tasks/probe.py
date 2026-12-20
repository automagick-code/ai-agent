"""Probe: send ONE saved prompt to the model many times and count what it does next. This measures whether the model
understands what the app expects at a given moment, and whether a change of wording or tools makes it better.

A probe set is tasks/probes/<name>.json:
    {"prompt": "<name>.prompt.json",          a saved prompt (config/prompts/<chat>/NNN.json + "specs": the tool definitions)
     "expect": ["done"],                       the tool(s) the app expects as the next call
     "variants": [{"name": "as is"},
                  {"name": "...", "system_cut": ["text to remove from the system prompt"],
                   "system_replace": [["old", "new"]], "note_add": "line added to the end of the last app note",
                   "note_replace": [["old", "new"]], "tools": ["names to offer"], "spec_add": {"done": {"param": {...}}}}]}
Each variant is sent `runs` times. Results: logs/probe/<date-time>_<name>/summary.md (counts per variant) and replies.md
(thinking, text and calls of every reply). Run it from the Tools page, tab Bench (Probe), with the model loaded and no bench running.
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
SETS = BASE / "tasks" / "probes"


def sets() -> list[str]:
    return sorted(p.stem for p in SETS.glob("*.json") if not p.name.endswith(".prompt.json"))


def load(name: str) -> tuple[dict, dict]:
    spec = json.loads((SETS / f"{name}.json").read_text(encoding="utf-8"))
    prompt = json.loads((SETS / spec["prompt"]).read_text(encoding="utf-8"))
    return spec, prompt


def build(prompt: dict, v: dict) -> dict:
    """The request body for one variant."""
    msgs = copy.deepcopy(prompt["messages"])
    if msgs and msgs[0].get("role") == "system":
        text = str(msgs[0]["content"])
        for cut in v.get("system_cut") or []:
            if cut not in text:
                raise ValueError(f"variant {v.get('name')}: system text not found: {cut[:60]}")
            text = text.replace(cut, "")
        for old, new in v.get("system_replace") or []:
            if old not in text:
                raise ValueError(f"variant {v.get('name')}: system text not found: {old[:60]}")
            text = text.replace(old, new)
        msgs[0]["content"] = text
    note_at = next((i for i in range(len(msgs) - 1, -1, -1) if str(msgs[i].get("content") or "").startswith("[app note]")), None)
    if note_at is not None:
        text = str(msgs[note_at]["content"])
        for old, new in v.get("note_replace") or []:
            if old not in text:
                raise ValueError(f"variant {v.get('name')}: note text not found: {old[:60]}")
            text = text.replace(old, new)
        if v.get("note_add"):
            text = text.rstrip() + "\n" + v["note_add"]
        msgs[note_at]["content"] = text
    specs = copy.deepcopy(prompt.get("specs") or [])
    if v.get("tools"):
        specs = [s for s in specs if s["function"]["name"] in v["tools"]]
    for name, change in (v.get("spec_add") or {}).items():
        for s in specs:
            if s["function"]["name"] == name:
                params = s["function"].setdefault("parameters", {"type": "object", "properties": {}})
                params.setdefault("properties", {}).update(change.get("param") or {})
                if change.get("description"):
                    s["function"]["description"] = change["description"]
    return {"messages": msgs, "stream": True, "tools": specs, "id_slot": 0}


def ask(port: int, body: dict) -> dict:
    """One reply: thinking, text, calls (the same reading code as a real chat)."""
    from core import agent_loop
    thought, text, calls, t0 = [], [], {}, time.time()
    for ev in agent_loop._turn(port, body, calls):
        if ev.get("type") == "reasoning":
            thought.append(ev.get("text", ""))
        elif ev.get("type") == "content":
            text.append(ev.get("text", ""))
    return {"thinking": "".join(thought), "text": "".join(text), "seconds": round(time.time() - t0, 1),
            "calls": [{"name": calls[i]["name"], "arguments": calls[i]["arguments"]} for i in sorted(calls)]}


def summary(spec: dict, results: dict, runs: int) -> str:
    want = set(spec.get("expect") or [])
    out = [f"# Probe {spec.get('title', '')}", "", f"Expected next call: {', '.join(sorted(want)) or '(none)'}. {runs} runs per variant.", "",
           "| variant | as expected | first calls | avg seconds |", "|---|---|---|---|"]
    for name, rows in results.items():
        firsts: dict[str, int] = {}
        for r in rows:
            first = r["calls"][0]["name"] if r["calls"] else "(no call: text)"
            firsts[first] = firsts.get(first, 0) + 1
        good = sum(1 for r in rows if r["calls"] and r["calls"][0]["name"] in want)
        secs = sum(r["seconds"] for r in rows) / len(rows) if rows else 0
        out.append(f"| {name} | {good}/{len(rows)} | " + ", ".join(f"{k} {v}" for k, v in sorted(firsts.items(), key=lambda kv: -kv[1]))
                   + f" | {secs:.0f} |")
    return "\n".join(out) + "\n"


def run(port: int, name: str, runs: int, out: Path, stop=lambda: False, tell=lambda s: None) -> str:
    spec, prompt = load(name)
    variants = spec.get("variants") or [{"name": "as is"}]
    bodies = {v["name"]: build(prompt, v) for v in variants}        # all built first: a broken variant stops before any model time
    out.mkdir(parents=True, exist_ok=True)
    results: dict[str, list] = {v["name"]: [] for v in variants}
    for i in range(runs):                                           # variants take turns, so a slow spell hits all of them alike
        for v in variants:
            if stop():
                break
            tell(f"{v['name']}: run {i + 1} of {runs}")
            try:
                r = ask(port, bodies[v["name"]])
            except Exception as exc:
                r = {"thinking": "", "text": f"[probe: the request failed: {exc}]", "seconds": 0, "calls": []}
            results[v["name"]].append(r)
            with (out / "replies.md").open("a", encoding="utf-8") as f:
                f.write(f"## {v['name']} / run {i + 1}  ({r['seconds']} s)\nTHINKING:\n{r['thinking'][:8000]}\n\nSAYS: {r['text'][:2000]}\n\n"
                        + "".join(f"CALL {c['name']}: {c['arguments'][:800]}\n" for c in r["calls"]) + "\n")
            text = summary(spec, results, runs)
            (out / "summary.md").write_text(text, encoding="utf-8")
    return summary(spec, results, runs)
