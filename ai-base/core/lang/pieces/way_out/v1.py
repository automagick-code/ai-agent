"""WAY OUT: something is in the way of a job. The one place that deals with it, for every piece: a detour, and back to the same spot.
The app decides by itself when it knows the sign; else the model picks a kind (it is right about 3 times in 4, thinking did not help), so the app holds the limits: 3 detours deep, 6 in a job,
never the same one twice, "impossible" only after another way was tried, and never more rights than the job has.
args: need {kind, what, line}, goal (what the job wanted when it got stuck), tried"""
from __future__ import annotations

import re

from ... import pc, signs, tools
from ...ask import T, o, one
from ...engine import END, OUTCOMES, Loop, app, call, model

NAME, WHAT = "way_out", "Deals with what is in the way, then the job goes on where it was"
WHY = "App first (signs), then the model within limits; the next way on the list when one did not help"
DEEP, MOST = 3, 6
WAYS = {"know": ["look", "user"], "missing": ["get", "user"], "broken": ["repair", "user"], "choice": ["choose", "user"], "user": ["user"]}
PICK = {"know": "some knowledge is missing that can be looked up on the web, in the files or on this computer", "missing": "a program, a package or a file is missing",
        "broken": "something else that must work first is broken, stuck or in the way: repair that first, then go on", "choice": "there are several real ways to go on and one must be picked first",
        "user": "only the user can know it or do it: a wish, a password, a sign-in, a yes, something at his desk", "other": "what the user believes is not so: the cause is somewhere else, or there is nothing broken",
        "stop": "it was tried in more than one way and can not be done; nothing is left to look up, to get or to repair"}


def key(need: dict) -> str:
    return f"{need.get('kind')}: {' '.join(re.sub(r'[^a-z0-9 ]', ' ', str(need.get('what')).lower()).split())[:80]}"


def sort(s):
    need = dict(s.args.get("need") or {})
    sign = signs.read(f"{need.get('line') or ''}\n{need.get('what') or ''}") if need.get("kind") in (None, "", "know") else None
    if sign and sign["kind"] != "know":
        need.update(kind=sign["kind"], what=sign["what"])
    s.d["need"] = need
    if s.path.count("way_out") > DEEP:
        s.d["why"] = f"one thing needs another, {DEEP} deep: {need.get('what')}"
        return "too far", s.d["why"]
    if len(s.job.d["detours"]) >= MOST:
        s.d["why"] = f"{MOST} detours were made already; now this is in the way: {need.get('what')}"
        return "too far", s.d["why"]
    if need.get("kind") == "broken" and "port" in str(need.get("what")):         # who has it? the app can see that
        try:
            own = {str(p) for p in tools.own_programs()}
            rows = [r.split("| ", 1)[-1] for r in pc.ThisPC(s.job.box).open("ports", "")["parts"][0].splitlines()]
            seen = "\n".join(r for r in rows if not own & set(re.findall(r"\d+", r)) and not re.search(r"\b(?:svchost|System|lsass|wininit|services|spoolsv|llama-server)\b", r))
            need["line"] = f"{str(need.get('line') or '')[-400:]}\nOther programs that hold a port now (its number is under Id):\n{seen[:2500]}"
        except (ValueError, AttributeError, IndexError):
            pass
    if need.get("kind") not in WAYS:
        return "not clear", str(need.get("what") or "")
    if need["kind"] == "missing" and s.job.root and re.search(r"[\w-]+\.\w{1,5}\b", need["what"]) and not re.search(r"\bprogram|package|\.(?:exe|dll|msi|jar)\b", need["what"], re.I):
        return "not clear", need["what"]              # a file of the job itself does not come from outside
    s.d["ways"] = list(WAYS[need["kind"]])
    return "clear", key(need)


def bare_name(what: str) -> str:
    """The name in "the program ffmpeg", "the file x.dll": what can be got has a name."""
    return re.sub(r"^(?:the |a |an )?(?:python )?(?:program|package|module|library|tool|file|command)?\s*[\"'`]?", "", str(what).strip(), flags=re.I).strip("\"'` .")


def pick(s):
    need = s.d["need"]

    def ok(g) -> str:
        return "what is only its name when something is missing: \"the program ffmpeg\", \"the package requests\"" if g.get("kind") == "missing" and len(bare_name(g.get("what") or "").split()) > 3 else ""
    tried = [f"- {t.get('what')}" for t in s.args.get("tried") or [] if isinstance(t, dict)] or [f"- {str(t)[:200]}" for t in s.args.get("tried") or []]
    been = [d["key"] for d in s.job.d["detours"]]
    got = s.ask([f"The job: {s.job.d['wish']}", f"Now: {s.args.get('goal') or ''}", f"What happened: {need.get('what') or ''}\n{str(need.get('line') or '')[:1500]}", *(["Tried:", *tried[-6:]] if tried else []), *([f"Detours made already: {'; '.join(been)}"] if been else []), "",
                 "The job is stuck, and trying again did not bring it further. What is in the way?", *(f"- {k}: {v}" for k, v in PICK.items()), "- what: the exact thing in the way, in a few words that make sense alone; for missing only its name."], o(kind=one(*PICK), what=T), ok=ok)
    kind = got.get("kind") or "user"
    if kind == "missing" and (len(bare_name(got["what"]).split()) > 3 or s.job.root and re.search(r"[\w-]+\.\w{1,5}$", bare_name(got["what"])) and not re.search(r"\.(?:exe|dll|msi|jar)$|\bprogram\b|\bpackage\b", got["what"], re.I)):
        s.tray["notes"].append(f"{got['what'][:160]}: that does not come from outside. When the job needs it, the job makes it itself.")      # 12-23: it wanted to "get" a script it had just written
        s.d["need"] = {**need, "kind": kind, "what": got["what"]}
        return "its own", got["what"]
    if kind == "stop" and not been and len(tried) < 2:   # "impossible" only after another way was tried
        kind = "know"
    s.d["need"] = {**need, "kind": kind, "what": got.get("what") or need.get("what") or ""}
    if kind in ("other", "stop"):
        s.d["why"] = s.d["need"]["what"]
        return kind, s.d["why"]
    s.d["ways"] = list(WAYS[kind])
    if kind == "broken" or kind == "missing" and s.job.box and s.job.box.program(re.sub(r"^the (?:program|package) ", "", s.d["need"]["what"]).split()[0]):
        s.d["ways"] = ["look", "user"]                # only a guess: it is looked up, nothing is repaired or installed for it (12-23: it rewrote a healthy server for 6 minutes)
    return "clear", key(s.d["need"])


def next_way(s):
    need = s.d["need"]
    if not s.d.get("begun"):                          # that detour was made before, and here we are again: not a second time
        s.d["begun"] = True
        if key(need) in {d["key"] for d in s.job.d["detours"]}:
            s.d["ways"] = ["user"]
    if not s.d["ways"] or len(s.job.d["detours"]) >= MOST:
        s.d["why"] = s.d.get("why") or f"no way around this: {need['what']}"
        return "none left", s.d["why"]
    way = s.d["ways"].pop(0)
    if way != "user":
        s.job.d["detours"].append({"key": key(need), "way": way, "for": str(s.args.get("goal") or "")[:200]})
    return way, need["what"]


def asks(s):
    """What only he can do. The job waits here."""
    need = s.d["need"]
    times = s.job.d.setdefault("asked_for", {})
    n = times[key(need)] = times.get(key(need), 0) + (0 if s.d.get("counted") else 1)
    s.d["counted"] = True
    if n > 2:                                         # twice he said go on, and it is still there
        s.d["why"] = f"{need['what']}, still, after you said go on twice"
        return "leave it", s.d["why"]
    text = ("It is still there. " if n > 1 else "") + f"I am stuck with: {s.args.get('goal') or s.job.d['wish']}\nIn the way: {need['what']}" + (f"\n({s.d['why']})" if s.d.get("why") else "")
    text += "\n" + ("You can change this on the Tools page. Say \"go on\" when it is done, or \"leave it\"." if need.get("off") else "Say \"go on\" when it is done, tell me what I need to know, or \"leave it\".")
    if need["kind"] == "user" and need["what"].rstrip().endswith("?") and n == 1:      # a plain question, plainly put
        text = need["what"]
    said = s.ask_user(text, ["go on", "leave it"] if text != need["what"] else [], need["kind"])
    if signs.SIGN_IN.search(need["what"]) and re.search(r"password|passcode|\bpin\b", said, re.I):
        said = "(something with a password; it is not kept)"
    if re.match(r"^\W*(?:no|leave it|stop|skip|cancel|forget it)\b", said, re.I):
        s.d["why"] = f"{need['what']} (you said: leave it)"
        s.d["said_no"] = True
        return "leave it", said
    if not re.match(r"^\W*(?:go on|done|ok|yes|continue|ready|weiter)\W*$", said, re.I):
        s.tray["notes"].append(f"The user said about \"{need['what'][:120]}\": {said[:500]}")
        s.job.d["rules"].append(said[:500])
    elif need["what"].rstrip().endswith("?"):         # a question, and he only says "go on": it is left to us, and not asked again (12-23: four times "what is the rate per hour", then "not done")
        s.job.d["rules"].append(f"Asked \"{need['what'][:200]}\" he only said go on: decide it yourself. Take the most likely from his files (a similar case, the example), write it in as a real value, and tell him what was taken and that he can change it. Do not ask that again")
    return "go on", said


def came_back(s, out) -> None:
    s.d["back"] = {k: out.get(k) for k in ("is", "why", "what", "kind", "result", "so", "believed")}
    if out["is"] != "done":
        s.d["why"] = str(out.get("why") or out.get("what") or out["is"])[:300]
    if out.get("said_no"):
        s.d["said_no"], s.d["ways"] = True, []


def close(s):
    b = s.d.get("back") or {}
    last = s.d["trace"][-1] if s.d["trace"] else {}
    if last.get("out") in ("go on", "done", "partly", "its own") or b.get("is") == "done":
        s.end("done", result=f"{s.d['need']['what']}: dealt with", way=(s.job.d["detours"] or [{}])[-1].get("way", "user"))
    elif last.get("out") == "other" or b.get("is") == "other":
        s.end("other", why=b.get("so") or s.d.get("why") or "", believed=b.get("believed") or s.args.get("goal") or "", so=b.get("so") or s.d.get("why") or "")
    else:
        s.end("impossible", why=s.d.get("why") or s.d.get("cut") or "nothing helped", said_no=bool(s.d.get("said_no")))
    return "ok", s.out["is"]


def table() -> Loop:
    back = {"done": "close", "partly": "close", "need": "next_way", "other": "close", "impossible": "next_way"}
    return Loop(NAME, "Way out", WHAT, "sort", "close", 1, {
        "sort": app("Does the app know what is in the way?", sort, {"clear": "next_way", "not clear": "pick", "too far": "close"}, 1, "close"),
        "pick": model("What is in the way?", pick, {"clear": "next_way", "its own": "close", "other": "close", "stop": "close"}, 1, "next_way"),
        "next_way": app("The next way that was not tried", next_way, {"look": "look", "get": "get", "repair": "repair", "choose": "choose", "user": "user", "none left": "close"}, 3, "close"),
        "look": call("Looks it up", "look_into", lambda s: {"question": s.d["need"]["what"], "places": ["files", "web"] if s.job.root else ["web"]}, back, 1, "next_way", take=came_back),
        "get": call("Gets what is missing", "get_done", lambda s: {"thing": f"get {s.d['need']['what']}", "about": "this computer", "missing": s.d["need"]["what"]}, {**back, "partly": "next_way"}, 1, "next_way", take=came_back),
        "repair": call("Repairs what is in the way", "get_done", lambda s: {"thing": f"{s.d['need']['what']} (it is in the way of: {s.args.get('goal') or s.job.d['wish']})", "about": "this computer", "broken": s.d["need"]["what"], "line": s.d["need"].get("line") or "", "check": s.args.get("check"), "gone": key(s.d["need"])}, {**back, "partly": "next_way"}, 1, "next_way", take=came_back),
        "choose": call("Picks one of the ways", "choose", lambda s: {"thing": s.d["need"]["what"], "wish": s.job.d["wish"]}, back, 1, "next_way", take=came_back),
        "user": app("Asks you, and waits", asks, {"go on": "close", "leave it": "close"}, 1, "close", uses="A question to you"),
        "close": app("Back to the same spot", close, {"ok": END}, 1, END),
    })
