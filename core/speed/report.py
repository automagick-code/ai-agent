"""The result of a speed test as readable text (logs/speed/speed_<n>.md)."""
from __future__ import annotations

DOES = {"helps": "**helps**", "nothing": "no real difference", "hurts": "**hurts**"}
BREAK_EVEN = ("Guessing tokens ahead pays only when enough guesses are right. How many are needed was measured here for each type and each "
              "kind of text; it is not one fixed number:")


def _row(name: str, r: dict) -> str:
    return f"| {name} | {r.get('write', '-')} | {r.get('read', '-')} | {r.get('turn', '-')} s | {r.get('vram', '')} |"


def start(rep: dict) -> str:
    return "the memory-saving start" if rep.get("lean") else "plain default auto"


def headline(rep: dict) -> str:
    if not rep.get("works"):
        return f"No setting worked, not even {start(rep)}."
    if not rep.get("best"):
        return f"{start(rep)[0].upper()}{start(rep)[1:]} is already the best: nothing clearly beat it."
    if not rep["base_result"].get("ok"):
        return f"{start(rep)[0].upper()}{start(rep)[1:]} did not work here; the settings below do."
    return f"{rep['gain'] * 100:.0f}% faster than {start(rep)}."


def text(v: dict) -> str:
    rep = v["report"]
    out = [f"# Speed test {v['id']}: {v['quant']}", f"context {v['ctx'] or 'chosen by auto'}, chat memory {v['kv']}, {v['mode']} test, {v['state']}", ""]
    if v["mode"] == "quick":
        out += ["A quick test uses shorter prompts and tries only a few settings, so its numbers are rough.", ""]
    if rep:
        out += [f"**{headline(rep)}**", "", "| | writes tokens/s | reads tokens/s | typical step | video memory |", "|---|---|---|---|---|",
                _row(start(rep), rep["base_result"])] + ([_row("best", rep["best_result"])] if rep["best"] else []) + [""]
        if rep["best"]:
            out += ["Best settings: `" + " ".join(f if x is None else f"{f} {x}" for f, x in rep["best"].items() if f != "@engine") + "`", *([f"With this llama.cpp program: `{rep['best']['@engine']}`"] if rep["best"].get("@engine") else []), ""]
        if rep["kept"]:
            out += ["Kept, each compared with the best before it:"] + [
                f"- {k['label']}" + (f": +{k['gain'] * 100:.0f}%" if k["gain"] is not None else "") for k in rep["kept"]] + [""]
        if rep.get("effects"):
            out += ["What each change did, next to the best before it:", "", "| change | | typical step | writes | reads |", "|---|---|---|---|---|"] + [
                f"| {e['label']} | {DOES[e['does']]} | {e['turn']:+.0%} | {e['write']:+.0%} | {e['read']:+.0%} |" for e in rep["effects"]] + [""]
        if rep.get("guessing"):
            out += [BREAK_EVEN, ""] + [f"- {g['label']} ({g['turn']:+.0%} in all): {g['says']}" for g in rep["guessing"]] + [""]
        out += [f"- {x}" for x in rep["advice"] + rep["notes"]] + [""]
    out += ["All trials:"]
    for t in v["trials"]:
        got = t["why"] or (f"writes {t['write']}, reads {t['read']} tokens/s" + (f", {t['pass_rate']:.0%} of guesses right" if t["pass_rate"] is not None else "")
                           if t["write"] else "loads and answers")
        out.append(f"- [{t['kind']}, {t['state']}, {t['seconds'] or 0:.0f} s] {t['label']}: {got}")
    return "\n".join(out) + "\n"
