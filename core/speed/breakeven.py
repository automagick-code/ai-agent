"""Guessing tokens ahead (speculative decoding): from which pass rate on is it worth it? Measured, not assumed.

A reply of N tokens with A accepted guesses took N - A rounds: each round gives one sure token plus the guesses that passed.
Without guessing those rounds would cost one normal token's time each. What they took longer is the price of the guesses.
    price of one guess = (time taken - rounds * time of a normal token) / guesses made / time of a normal token
A passed guess saves one normal token, so guessing pays exactly when pass rate > price. The price is the break-even pass rate.
It is no fixed number: it depends on the type, on how many tokens are guessed at once, and on how much of the model runs on the
processor (checking several tokens at once is cheap on the card and dear in main memory)."""
from __future__ import annotations

KINDS = {"think": "thinking", "code": "code", "chat": "plain text", "tool": "tool calls"}


def one(part: dict, plain_speed: float) -> dict | None:
    """part = {"n", "ms", "drafted", "accepted"} of one kind of text -> {"rate", "needs", "faster"}; None when nothing was guessed."""
    if not part or not plain_speed or not part.get("ms") or not part.get("n"):
        return None
    normal = 1000 / plain_speed
    faster = part["n"] * normal / part["ms"] - 1
    if not part.get("drafted"):
        return {"rate": None, "needs": None, "faster": round(faster, 3), "share": 0.0}
    rounds = part["n"] - part["accepted"]
    needs = (part["ms"] - rounds * normal) / part["drafted"] / normal
    return {"rate": round(part["accepted"] / part["drafted"], 3), "needs": round(max(0.0, needs), 3), "faster": round(faster, 3),
            "share": round(part["accepted"] / part["n"], 3)}


def compare(plain: dict, spec: dict) -> dict:
    """{kind: one(...)} plus "all" for two measured results of the same settings, without and with guessing."""
    mine, speeds = spec.get("writing") or {}, plain.get("parts") or {}
    out = {}
    for kind in KINDS:
        got = one(mine.get(kind) or {}, (speeds.get("write_" + kind) or {}).get("speed") or 0)
        if got:
            out[kind] = got
    return out


def words(kinds: dict) -> str:
    """One plain line per type of guessing."""
    said = []
    for kind, g in kinds.items():
        if g["rate"] is None:
            said.append(f"{KINDS[kind]}: nothing was guessed")
            continue
        verdict = "helps" if g["faster"] >= 0.03 else "hurts" if g["faster"] <= -0.03 else "makes no difference"
        said.append(f"{KINDS[kind]}: {g['rate']:.0%} right, needs {g['needs']:.0%}, {verdict} ({g['faster']:+.0%})")
    return "; ".join(said)
