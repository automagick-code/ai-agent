"""App page, part "llama.cpp": the builds that are here, look for a newer one, get it, use it, go back."""
from __future__ import annotations

import threading

from core import engine, flagcheck, launch, llama_builds, llama_folder, llama_keep, llama_same, updates

_state = {"running": False, "text": "", "error": "", "done": "", "stop": False}
_lock = threading.Lock()


def _problems(app, exe: str) -> list[str]:
    """Our saved settings against this build's own --help."""
    from pathlib import Path
    from web import api
    try:
        specs, _build = flagcheck.known([exe], str(Path(exe).parent), app.base / "config")
        return flagcheck.check_saved(specs, api.ALL_CATALOG, app.model_config._data())
    except Exception as exc:
        return [f"(the settings could not be checked: {exc})"]


def status(app, req):
    with _lock:
        now = {k: _state[k] for k in ("running", "text", "error", "done")}
    own, d = str(app.settings.load().get("server_path") or ""), updates.store(app).load()
    return {**now, "path": own if own and not any(b["exe"] == own for b in llama_builds.installed(app.base)) else "", "folder": str(llama_builds.home(app.base)), "chosen": llama_same.chosen(app.base), "follows": bool(llama_same.follows(app.base)), "builds": llama_keep.view(app), "keep": llama_keep.count(d), "hidden": d["hidden"], "fit": engine.by_itself(app), "sources": {k: v[1] for k, v in llama_builds.SOURCES.items()}}


def _mine(app) -> None:
    """The workshop only looks while it uses Symphony's (core/llama_same.py)."""
    if llama_same.follows(app.base):
        raise ValueError(llama_same.NO)


def folder(app, req):
    """{"path": "C:/..."}: where the versions lie. "" = the usual place."""
    with _lock:
        if _state["running"]:
            raise ValueError("Wait for the download, or stop it first.")
    return {"ok": True, "text": llama_folder.choose(app, req["body"].get("path"))}


def look(app, req):
    source = str(req["body"].get("source") or "official")
    if source not in llama_builds.SOURCES:
        raise ValueError("source is official or unsloth")
    new = llama_builds.newest(source)
    here = any(b["tag"] == new["tag"] and b["source"] == source for b in llama_builds.installed(app.base))
    return {**new, "here": here, "mb": sum(f["size"] for f in new["files"]) // 1_000_000, "checked": all(f["sha256"] for f in new["files"])}


def get(app, req):
    _mine(app)
    source = str(req["body"].get("source") or "")
    if source not in llama_builds.SOURCES:
        raise ValueError("source is official or unsloth")
    with _lock:
        if _state["running"]:
            raise ValueError("A download is running already.")
        _state.update(running=True, text="Looking for the newest build", error="", done="", stop=False)

    def work():
        try:
            build = llama_builds.install(app.base, llama_builds.newest(source), lambda t: _state.update(text=t), lambda: _state["stop"])
            updates.store(app).change(lambda d: {"ours": [*d["ours"], build["folder"]]})      # it goes by itself when newer ones have come (core/llama_keep.py)
            bad = _problems(app, build["exe"])
            card = engine.usable(app, build["exe"])     # 12-25: a build without NVIDIA's own files starts fine and leaves the card alone
            _state.update(done=f"{build['tag']} is here and starts" + (f", BUT {card}. " if card else " and uses the graphics card. ") + (f"{len(bad)} of your saved settings would not work with it: " + "; ".join(bad)[:600] if bad else "All your saved settings work with it.")
                          + " It is not in use yet: press \"Make it the usual one\", or choose it for one model.")
        except Exception as exc:
            _state.update(error=str(exc))
        finally:
            _state.update(running=False, text="")
    threading.Thread(target=work, daemon=True).start()
    return status(app, req)


def stop(app, req):
    _state["stop"] = True
    return status(app, req)


def use(app, req):
    """Only a build of the list; the model is loaded again by the user (the running one goes on with the old build until then)."""
    _mine(app)
    exe = str(req["body"].get("exe") or "")
    build = next((b for b in llama_builds.installed(app.base) if b["exe"] == exe), None)
    if not build:
        raise ValueError("That build is not here.")
    bad = [*([f"careful, {b}"] if (b := engine.usable(app, exe)) else []), *_problems(app, exe)]
    if bad and req["body"].get("sure") is not True:
        return {"ask": f"{len(bad)} of your saved settings do not work with {build['tag']}: " + "; ".join(bad)[:900]}
    app.settings.update(server_path=exe)
    return {"ok": True, "text": f"{build['tag']} is used from the next time a model is loaded. The old one stays here, so you can go back."}


def path(app, req):
    """A llama-server that lies somewhere else. Empty = the one that is found by itself."""
    from pathlib import Path
    exe = str(req["body"].get("path") or "").strip().strip('"')
    if exe and not Path(exe).is_file():
        raise ValueError(f"There is no file {exe}")
    app.settings.update(server_path=exe)
    return {"ok": True, "text": "Saved. It counts from the next time a model is loaded."}


def tidy(app, req):
    """How many stay, a version off the list or on it again, another version by itself or not; what "Remove old ones" would remove, and doing it (folders = what he was shown)."""
    from web import api_speed
    b, box = req["body"], updates.store(app)
    if "keep" in b:
        box.update(keep=llama_keep.count({"keep": b["keep"]}))
    if "fit" in b:
        box.update(fit=b["fit"] is True)
    if b.get("hide") or b.get("back"):
        llama_keep.hide(app, str(b.get("hide") or b["back"]), bool(b.get("hide")))
    said = {}
    if b.get("folders"):
        api_speed.refuse_while_busy(app)              # it measures every version that is here
        with _lock:
            if _state["running"]:
                raise ValueError("A download is running. Wait for it, or stop it first.")
        said = llama_keep.remove(app, [str(x) for x in b["folders"]])
    return {"old": llama_keep.old(app), **said}


def one(app, req):
    """Which version runs this model, and why. POST with exe: he chooses it for this model ("" = the app chooses)."""
    from web import api
    key = str(req["query"].get("quant") or req["body"].get("quant") or "")
    found = app.find_quant(key)
    if not found:
        raise ValueError("Pick a model first.")
    if "exe" in req["body"]:
        engine.keep(app, found[1]["key"], str(req["body"]["exe"] or ""))
    return engine.view(app, found[1]["key"], launch.plan(app, api.ALL_CATALOG, *found)["args"])


ROUTES = {("GET", "/api/engine"): one, ("POST", "/api/engine"): one, ("GET", "/api/llama"): status, ("POST", "/api/llama/look"): look, ("POST", "/api/llama/get"): get, ("POST", "/api/llama/stop"): stop, ("POST", "/api/llama/use"): use, ("POST", "/api/llama/path"): path, ("POST", "/api/llama/folder"): folder, ("POST", "/api/llama/tidy"): tidy}
