"""The model race at work (core/race.py): looks for new models, fetches ONE, lets web/idle_tests.py test it while he is away, judges, keeps or removes it, and writes the report. Called by idle_tests at each look, only when nobody needs the model.
Switch: race.how, off as it comes. "suggest": it only makes the list, he presses "Try it"."""
from __future__ import annotations

import logging
import shutil
import threading
import time

from core import ask_model, hardware, hf, model_origin, model_roles, race, race_pick, switcher, timers
from core.options import Options

from . import model_renew

DAY, MONTHS, LOOKED = 86400, 150, 12                   # days back a model may be old; so many are looked at closely
FREE = 30                                             # GB that stay free on the disk
log = logging.getLogger("web")
REST, BREATH = 25, .5                                  # seconds: before the second try, and between two models
_busy = {"looking": False}


def opt(app, id_: str):
    return Options(app.settings.load())(id_)


def on(app) -> bool:
    """Is there a model to be tested, whatever the switch "Test models while I am away" says?"""
    return bool(race.now(app.base)) or opt(app, "race.how") == "self" or model_renew.wants(app) or any(r["state"] == "found" and r.get("go") and r.get("quant") for r in race.rows(app.base))      # "Try it" counts also while the race itself only suggests


def room() -> tuple[float, float]:
    got = hardware.read()
    return float((got.get("gpu") or {}).get("total") or 0), float((got.get("ram") or {}).get("total") or 16)


def his(app) -> list[str]:
    """His models: all on this PC but the one that is in the race."""
    mine = {r.get("key") for r in race.rows(app.base) if r["state"] in ("getting", "testing")} | {(model_renew.runner(app) or {}).get("key")}
    return [q["key"] for m in app.get_scan()["models"] for q in m["quants"] if q["key"] not in mine]


def speeds(app) -> dict[str, float]:
    from . import api_speed
    out: dict[str, float] = {}
    for s in reversed(api_speed.tuner(app).table.sessions()):
        if s["state"] == "done" and (best := (s["report"].get("best_result") or {}).get("write") or (s["report"].get("base_result") or {}).get("write")):
            out[s["quant"]] = best
    return out


def settle(app, key: str) -> None:
    """The one in the race runs its tests with the settings that won its own speed test: each model at its best. His own models keep theirs."""
    from . import api_speed
    if (race.now(app.base) or {}).get("key") != key:
        return
    tuner = api_speed.tuner(app)
    last = next((s for s in tuner.table.sessions(key) if s["state"] == "done"), None)
    if last:
        try:
            tuner.use(last["id"])
        except (ValueError, OSError, KeyError) as exc:
            log.info("race: the settings of the speed test were not taken: %s", exc)


# ---------- the list ----------
def _stays(r: dict) -> bool:
    """On the list whatever a new look finds: what he named or pressed, and what is or was tested."""
    return r["state"] not in ("found", "skipped") or bool(r.get("his") or r.get("go") or r.get("follows"))


def look(app) -> int:
    """New ones on the list; how many."""
    base, wish = app.base, str(opt(app, "race.wish") or "")
    card, ram = room()
    have = race.had(base) | {race_pick.family(r["repo"]) for r in race.rows(base) if _stays(r)} | {race_pick.family(m["name"]) for m in app.get_scan()["models"]} | {race_pick.family(m["id"].split("::")[0]) for m in app.get_scan()["models"]}
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - MONTHS * DAY))
    new = []
    fresh = race_pick.found(since, have, wish)[:LOOKED * 2]
    late = []
    for again, some in ((False, fresh), (True, late)):      # those that Hugging Face hung up on (his PC, 12-28: 4 of 20) get a second try after a rest
        if again and late:
            time.sleep(REST)
        for f in list(some):
            if len([n for n in new if n["quant"]]) >= LOOKED:
                break
            try:
                new.append({**f, **race_pick.look_all(f, card, ram, planner_wanted(app), not f.get("wished"))})
                if again:
                    late.remove(f)
            except ValueError as exc:
                log.info("race: %s: %s", f["repo"], exc)
                if not again:
                    late.append(f)
            time.sleep(BREATH)
    missed = {race_pick.family(x) for f in late for x in (f["repo"], f.get("base") or "") if x}
    race.store(base).change(lambda now: {"rows": [r for r in now["rows"] if _stays(r) or race.names(r) & missed]})      # the rest was looked at anew just now: pages and rules change. What could not be reached stands as it did
    new = list({n["repo"]: n for n in new}.values())
    good = [n for n in new if n["quant"]]
    from . import race_order
    order = race_order.order(app, good, _order(app, good, wish))
    for n in new:
        race.put(base, n["repo"], state="found" if n["quant"] else "skipped", **order.get(n["repo"], {"place": 99, "chance": ""}), **{k: n[k] for k in ("quant", "gb", "why", "slow", "moe", "made", "downloads", "license", "params")}, made_of=n.get("base") or "")
    said = f"{len(good)} new models fit this PC, {len(new) - len(good)} do not." if new else "Nothing new that fits."
    race.store(base).update(looked=time.time() - (DAY - 3600 if late else 0), said=said + (f" {len(late)} could not be looked at, Hugging Face hung up; they come again in an hour." if late else ""))
    return len(good)


def _order(app, rows: list[dict], wish: str) -> list[str]:
    """His own model puts them in order; without one the most talked about come first."""
    usual = [r["repo"] for r in rows]
    port = app.server.status().get("port") if app.server.status().get("state") == "ready" else 0
    if len(rows) < 2 or not port:
        return usual
    text = ("Which of these new language models are most worth a try, best first? What counts: " + (wish or "good at coding, planning long jobs and using tools") + ". A newer generation and a well known maker count more than many downloads. Judge only by what stands here.\n"
            + "\n".join(f"{n}. {r['repo']}: {r['params'] / 1e9:.0f} billion numbers{', experts' if r['moe'] else ''}, {r['made']}, {r['downloads']} downloads" for n, r in enumerate(rows, 1)))
    try:
        got = ask_model.asker(port)(text, {"type": "object", "required": ["order"], "additionalProperties": False, "properties": {"order": {"type": "array", "items": {"type": "integer"}, "maxItems": len(rows)}}})["order"]
    except (OSError, ValueError, KeyError):
        return usual
    first = [rows[n - 1]["repo"] for n in dict.fromkeys(got) if isinstance(n, int) and 1 <= n <= len(rows)]
    return [*first, *(r for r in usual if r not in first)]


def look_soon(app) -> None:
    """The button: on the side."""
    if _busy["looking"]:
        return
    _busy["looking"] = True

    def work() -> None:
        try:
            look(app)
        except Exception as exc:
            race.store(app.base).update(said=f"It could not look: {str(exc)[:200]}")
        finally:
            _busy["looking"] = False
    threading.Thread(target=work, daemon=True).start()


def add(app, repo: str) -> None:
    """One he names himself: comes first. Does it not fit, he is told why, and it stands there all the same."""
    repo = repo.strip().removeprefix("https://huggingface.co/").strip("/").split("?")[0]
    repo = "/".join(repo.split("/")[:2])
    card, ram = room()
    got = race_pick.look(repo, card, ram, True)       # he wants it: slow is his to decide
    got["later"] = 0
    try:
        got["made_of"] = hf.bases(repo)["base"][0]       # so that another packing of it is not tested again
    except (ValueError, OSError, IndexError):
        got["made_of"] = ""
    race.put(app.base, repo, his=True, state="found" if got["quant"] else "skipped", **{k: got[k] for k in ("quant", "gb", "why", "slow", "moe", "license", "params", "made_of")})


# ---------- one round ----------
def fetch(app, r: dict) -> str:
    if shutil.disk_usage(app.models_dir()).free / 1e9 < r["gb"] + FREE:
        race.store(app.base).update(said=f"Not enough room on the disk for {r['repo']} ({r['gb']} GB).")
        return ""
    race.put(app.base, r["repo"], state="getting", began=time.time(), before=[q["key"] for m in app.get_scan()["models"] for q in m["quants"]])
    try:
        app.downloader.start(app.models_dir(), r["repo"], r["quant"])
    except ValueError as exc:
        if hf.lost(str(exc)):
            race.later(app.base, r, str(exc))
        else:
            race.put(app.base, r["repo"], state="failed", said=str(exc)[:200])
        return ""
    return f"gets {r['repo']}"


def _arrived(app, r: dict) -> str:
    """Is it here? Then its key is known and the tests can begin."""
    st = app.downloader.status
    if st.get("repo") == r["repo"] and st["state"] == "running":
        return "a download is running"
    if st.get("repo") == r["repo"] and st["state"] in ("error", "cancelled"):
        if st["state"] == "error" and hf.lost(st.get("error") or ""):      # what is here already stays, the next try goes on from there
            race.later(app.base, r, st["error"])
        else:
            race.put(app.base, r["repo"], state="failed", said=st.get("error") or "The download was stopped.")
        return "it did not come"
    app.invalidate_scan()
    key = next((q["key"] for m in app.get_scan()["models"] for q in m["quants"] if q["key"] not in r.get("before", []) and q["key"].lower().startswith(r["repo"].lower() + "::")), "")
    if key:
        model_origin.fetched(app.base, key)
        race.put(app.base, r["repo"], state="testing", key=key, came=time.time())
        return "it is here"
    if st.get("repo") != r["repo"] and r.get("again", 0) < 3:      # the app was closed in between: goes on where it stopped
        race.put(app.base, r["repo"], again=r.get("again", 0) + 1)
        try:
            app.downloader.start(app.models_dir(), r["repo"], r["quant"])
            return "a download is running"
        except ValueError:
            pass
    race.put(app.base, r["repo"], state="failed", said="It was fetched, but it does not stand in the list of models.")
    return "it did not come"


def _away(app, r: dict) -> str:
    """Its files go. Only what the race fetched, and never a model that is loaded: the rule stands in core/model_origin.py."""
    from . import model_away
    return model_away.by_app(app, r.get("key") or "")


def _label(app, key: str) -> str:
    return next((f"{m['name']} {q['quant']}" for m in app.get_scan()["models"] for q in m["quants"] if q["key"] == key), key.split("/")[-1].replace("::", " "))


def planner_wanted(app) -> bool:
    """Slow models are only looked for when the role Planning takes a model of its own (his word 01-01 11:49). Whether models are switched by role does not matter here."""
    return switcher.choices(app.base).get("planning", "") != "stay"


def judge(app, r: dict, why: str = "") -> str:
    """All its tests are done, or it can not win any more."""
    c = race.compare(app.base, r["key"], his(app), speeds(app), "planning" if r.get("slow") else "")
    said = race.words(c, lambda k: _label(app, k))
    if why and not c["better"]:
        said, c["keep"] = f"{why[0].upper()}{why[1:]}. {said}".strip(), False
    if r.get("slow") and c["better"]:                 # slow is fine for a planner, but it has to be worth it (his word 12-29)
        speed, need, least = speeds(app).get(r["key"]) or 0, int(opt(app, "race.worth")), int(opt(app, "models.floor_plan"))
        ahead = max(x["right"] - x["was"] for x in c["better"])
        if speed and speed < least or ahead < need:
            said = "Not worth it as a planner: " + (f"{speed:.1f} tokens per second, under your {least}. " if speed and speed < least else f"only {ahead} points better, you want {need}. ") + said
            c["keep"] = False
    follows = r.get("follows") or ""
    if follows and not why and not c["worse"] and (c["same"] or c["better"]):      # the newer version of one he has: as good is enough
        c["keep"] = True
        if opt(app, "race.newer") == "switch" and app.settings.load().get("starred", "") == follows:
            app.settings.update(starred=r["key"])
            said = f"{said} It has the star now, in place of {_label(app, follows)}, which stays on this PC."
    if c["keep"] or opt(app, "race.remove") is not True:
        race.put(app.base, r["repo"], state="kept", ended=time.time(), good=c["keep"], report=said or "No test gave a result.", result=c)
        if c["keep"]:
            timers.tell(app.base, "", f"**A new model is worth keeping: {_label(app, r['key'])}**\n\n{said}\n\nWhich model is taken for what you choose under Chat, Roles.", "Model race")
        return "it stays"
    left = _away(app, r)
    if left.startswith("It could not"):
        race.put(app.base, r["repo"], said=left)      # the next look tries again: it is still loaded
        return left
    race.put(app.base, r["repo"], state="gone", ended=time.time(), good=False, report=f"{said} {left}".strip() or "No test gave a result.", result=c)
    return "it goes again"


def tests(app, all_: list[str]) -> list[str]:
    """Which tests the one in the race gets: quick ones first, so that a bad one is found out early; a slow model only those for planning."""
    r = race.now(app.base)
    if not r:
        return all_
    if r.get("slow"):
        mine = next((x["tests"] for x in model_roles.roles(app.base) if x["id"] == "planning"), [])
        all_ = [t for t in all_ if t in {" ".join(x) for x in mine}]
    return sorted(all_, key=lambda t: not t.startswith("chat "))


def step(app, missing) -> str:
    """One look; "" = go on with the tests that are missing. missing(app): what is not done yet."""
    from . import idle_tests
    race.mend(app.base)
    r = race.now(app.base)
    if not r and (said := model_renew.step(app, missing)) is not None:      # a new file of a model he has goes first
        return said
    if r and r["state"] == "getting":
        return _arrived(app, r)
    if r:
        bad = idle_tests._store(app).load()["bad"].get(r["key"])
        if bad:
            loose = idle_tests._now["home"] is not None and app.server.status().get("key") == r["key"]
            if loose:
                app.server.stop()
            left = _away(app, r)
            race.put(app.base, r["repo"], state="failed", ended=time.time(), report=f"It did not load on this PC: {bad} {left}".strip())
            return "it did not load"
        why = race.lost_already(app.base, r["key"], his(app))
        if not why and any(k in (r["key"], app.settings.load().get("starred", "")) and (part != "speed" or k == r["key"]) for k, part, _name in missing(app)):
            return ""
        if app.server.status().get("key") == r["key"] and app.server.status().get("state") != "idle":      # it must not be loaded when its files go
            app.server.stop()
            return "unloads it"
        return judge(app, r, why)
    if opt(app, "race.how") != "self":
        nxt = next((x for x in race.rows(app.base) if x["state"] == "found" and x.get("go") and x.get("quant") and x.get("later", 0) <= time.time()), None)
        return fetch(app, nxt) if nxt else ""
    d = race.store(app.base).load()
    if time.time() - d["looked"] > DAY:
        try:
            look(app)
        except ValueError as exc:
            race.store(app.base).update(looked=time.time() - DAY + 3600, said=str(exc)[:200])
    nxt = race.following(app.base)
    return fetch(app, nxt) if nxt else ""


def _doing(app) -> dict:
    """The test that runs right now while he is away, in words: {key, label, what}. {} = none."""
    from . import api_bench, idle_tests
    d = idle_tests._now["doing"]
    if not d:
        return {}
    say = str(api_bench._state.get("now") or "")
    what = "the speed test" if d["kind"] == "speed" else say if d["kind"] == "short" and say else f"the long test \"{d['name']}\""
    return {"key": d["key"], "label": _label(app, d["key"]), "what": what, "began": d["began"]}


def idle_tests_text() -> str:
    from . import idle_tests
    return str(idle_tests._now.get("text") or "")


def view(app) -> dict:
    race.mend(app.base)
    d = race.store(app.base).load()
    st = app.downloader.status if getattr(app, "downloader", None) else {}
    order = {"getting": 0, "testing": 0, "kept": 1, "found": 2, "failed": 3, "gone": 4, "skipped": 5}
    card, ram = room()
    left = 0
    if (r := race.now(app.base)) and r["state"] == "testing":
        from . import idle_tests
        left = sum(k == r["key"] for k, _p, _n in idle_tests.missing(app))
    marks = [{**x, "than": _label(app, x["than"]) if x["than"] else ""} for x in race.table(app.base, r["key"], his(app), "planning" if r.get("slow") else "")] if r and r["state"] == "testing" else []
    lines = lambda x: [{"role": y["role"], "right": y["right"], "was": y["was"], "than": _label(app, y["than"]), "how": how} for how in ("better", "same", "worse") for y in (x.get("result") or {}).get(how, [])]      # noqa: E731
    return {"doing": _doing(app), "marks": marks, "idle": idle_tests_text(), "rows": [{**{k: v for k, v in x.items() if k not in ("before", "result")}, "lines": lines(x)} for x in sorted(d["rows"], key=lambda x: (order.get(x["state"], 9), not x.get("his"), x.get("place", 99), -x.get("ended", 0)))],
            "looked": d["looked"], "said": d["said"], "looking": _busy["looking"], "left": left, "card": card, "ram": ram, "hung": st.get("error", "") if st.get("state") == "running" else "", "done": st.get("done", 0), "total": st.get("total", 0), "speeds": {_label(app, k): v for k, v in speeds(app).items()}}
