"""ONLY MY VOICE, the reckoning (his wish, 12-27): whose voice is in a piece of sound, and which parts of it are his. Plain code; the rows of numbers come from core/ear.py.
A piece is cut at its small pauses into parts of about 1 to 3 seconds. Each part is held against ALL his samples (not one average: he sounds different when he whispers, shouts or stands far away); the three nearest count.
Then the parts are looked at together: a voice does not change with every word, so one part that is a bit off does not cut a hole into his sentence, but a sentence of the television behind his is cut away."""
from __future__ import annotations

import math
from array import array

RATE, FRAME = 16000, 480                              # 30 ms
SHORT = 1.3                                           # seconds of voice: with less nobody can be sure
PAUSE, PART, LEAST = 8, 2.5, 1.0                      # frames of silence between two parts; seconds of the longest and of the shortest part
SURE = .10                                            # so far over or under the limit a very short piece counts too
CHANGE = .30                                          # what a change of the voice costs: higher = fewer cuts inside of a piece
STEP = .025                                           # one step of "how strict", 0 to 10


def need(seconds: float, strict: float = 5) -> float:
    """How alike it must be. The less there is to hear, the less alike it looks, also for himself. Measured, see docs/2-APP.md."""
    return round(.33 + .07 * math.log(max(.6, min(6.0, seconds))) + (strict - 5) * STEP, 3)


def alike(row: list[float], samples: list[list[float]]) -> float:
    """1 = the very same sound, about .3 = somebody else."""
    best = sorted((math.sumprod(row, s) for s in samples if len(s) == len(row)), reverse=True)[:3] if row else []
    return round(sum(best) / len(best), 3) if best else 0.0


def speaking(sound: array) -> list[bool]:
    """For each 30 ms: does somebody speak? Loud against the pauses of this piece, so it holds for quiet voices and far away."""
    loud = []
    for i in range(0, len(sound) - FRAME + 1, FRAME):
        part = sound[i:i + FRAME]
        loud.append(math.sqrt(math.sumprod(part, part) / FRAME))
    if not loud:
        return []
    order = sorted(loud)
    limit = max(80.0, min(2.5 * order[len(order) // 10], .08 * order[int(len(order) * .95)]))
    return [x > limit for x in loud]


def parts(sound: array) -> list[dict]:
    """[{"from", "to": samples, "seconds": of voice}], in order, without the silence before, between and behind."""
    on, runs, begin, last = speaking(sound), [], None, 0
    for n, is_ in enumerate([*on, *[False] * (PAUSE + 1)]):
        if is_:
            begin, last = n if begin is None else begin, n
        elif begin is not None and n - last > PAUSE:
            runs.append((begin, last + 1))
            begin = None
    runs = [(a, b) for a, b in runs if sum(on[a:b]) >= 4]      # a click is no voice
    most, least = int(PART * RATE / FRAME), int(LEAST * RATE / FRAME)
    cut = []
    for a, b in runs:
        n = max(1, math.ceil((b - a) / most))
        cut += [(a + (b - a) * k // n, a + (b - a) * (k + 1) // n) for k in range(n)]
    while len(cut) > 1:                               # "well," belongs to what stands nearer
        k = min(range(len(cut)), key=lambda i: cut[i][1] - cut[i][0])
        if cut[k][1] - cut[k][0] >= least:
            break
        to = k - 1 if k and (k == len(cut) - 1 or cut[k][0] - cut[k - 1][1] <= cut[k + 1][0] - cut[k][1]) else k
        cut[to:to + 2] = [(cut[to][0], cut[to + 1][1])]
    return [{"from": a * FRAME, "to": min(len(sound), b * FRAME), "seconds": round(sum(on[a:b]) * FRAME / RATE, 2)} for a, b in cut]


def labels(over: list[float], seconds: list[float]) -> list[bool]:
    """Which parts are his. over: how far each is over its limit. Of all ways to divide them, the one that fits best; every change of the voice has its price."""
    his, other, way = 0.0, 0.0, []
    for o, s in zip(over, seconds):
        gain = o * min(3.0, max(.5, s))
        way.append((his >= other - CHANGE, other >= his - CHANGE))
        his, other = max(his, other - CHANGE) + gain, max(other, his - CHANGE) - gain
    out, now = [], his >= other
    for stay_his, stay_other in reversed(way):
        out.append(now)
        now = now if (stay_his if now else stay_other) else not now
    return out[::-1]


def sift(sound: array, voices, samples: list[list[float]], strict: float = 5) -> dict:
    """voices([sound, ...]) -> rows. Gives {"whose": "mine" | "mixed" | "other" | "unsure" | "none", "score", "need", "parts": [{from, to, seconds, score, mine}]}. unsure: too short to tell."""
    cut = parts(sound)
    if not cut:
        return {"whose": "none", "score": 0.0, "need": need(1, strict), "parts": []}
    for p, row in zip(cut, voices([sound[p["from"]:p["to"]] for p in cut])):
        p["score"] = alike(row, samples)
        p["need"] = need(p["seconds"], strict)
    for p, mine in zip(cut, labels([p["score"] - p["need"] for p in cut], [p["seconds"] for p in cut])):
        p["mine"] = mine
    long = sum(p["seconds"] for p in cut)
    score, limit = round(sum(p["score"] * p["seconds"] for p in cut) / max(.01, long), 3), round(sum(p["need"] * p["seconds"] for p in cut) / max(.01, long), 3)
    if len(cut) > 1 and not any(p["mine"] for p in cut):      # more sound makes it surer: once all of it together, before he is turned away
        whole = array("h")
        for p in cut:
            whole.extend(sound[p["from"]:p["to"]])
        again, limit = alike(voices([whole[:8 * RATE]])[0], samples), need(long, strict)
        score = again
        if again >= limit:
            for p in cut:
                p["mine"] = True
    whose = "mine" if all(p["mine"] for p in cut) else "mixed" if any(p["mine"] for p in cut) else "other"
    if long < SHORT and whose != "mixed":
        whose = "mine" if score >= limit + SURE else "other" if score < limit - SURE else "unsure"
    return {"whose": whose, "score": score, "need": limit, "parts": cut}


def spans(cut: list[dict], mine: bool, end: int) -> list[tuple[int, int]]:
    """From where to where his parts reach (or the others'), each up to the middle of the pause to its neighbour."""
    out: list[tuple[int, int]] = []
    for n, p in enumerate(cut):
        a = (cut[n - 1]["to"] + p["from"]) // 2 if n else 0
        b = (p["to"] + cut[n + 1]["from"]) // 2 if n + 1 < len(cut) else end
        if p["mine"] is mine:
            if out and out[-1][1] == a:
                out[-1] = (out[-1][0], b)
            else:
                out.append((a, b))
    return out
