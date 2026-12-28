"""Do his saved settings work with the llama.cpp that runs them? (his note 12-27 16:14: "one saved setting does not work", but not which one, nor what to do about it.)
Each model is asked about the version IT runs with: its own one, or the usual one. A setting that does not work names the setting, the model, and what helps: another version on this PC that takes all of the model's settings, a newer one, or taking the setting away, which only his click does."""
from __future__ import annotations

from pathlib import Path

from . import engine, flagcheck, launch, llama_builds
from .command import build_args, quoted, split_custom
from .updates import pins, same


def _specs(app, exe: str) -> dict:
    return flagcheck.known([exe], str(Path(exe).parent), Path(app.base) / "config")[0]


def _only(data: dict, key: str) -> dict:
    """data with nothing but what one model (or "" = all models) has saved."""
    if not key:
        return {"app": data.get("app") or {}, "custom": {"_all": (data.get("custom") or {}).get("_all") or ""}}
    return {b: {key: (data.get(b) or {})[key]} for b in ("quants", "custom") if key in (data.get(b) or {})}


def _args(app, entries: list[dict], key: str) -> list[str]:
    found = app.find_quant(key)
    return launch.plan(app, entries, *found)["args"] if found else []


def rows(app, entries: list[dict], specs: dict, usual: str) -> list[dict]:
    """[{bucket, key, id, label, why, model, version, use: {exe, name} | None, runs: "" or the version that is taken by itself}]"""
    data, own, out = app.model_config._data(), pins(app), []
    builds = llama_builds.installed(app.base, usual)
    called = lambda exe: next((engine.name(b) for b in builds if same(b["exe"], exe)), "the llama.cpp in use")   # noqa: E731
    alone = engine.by_itself(app)
    for key in ["", *dict.fromkeys(k for b in ("quants", "custom") for k in data.get(b) or {} if k != "_all")]:
        exe = own.get(key, "")
        exe = exe if exe and Path(exe).is_file() else ""
        bad = flagcheck.find_saved(_specs(app, exe) if exe else specs, entries, _only(data, key))
        if not bad:
            continue
        found = app.find_quant(key) if key else None
        better = None
        if len(builds) > 1 and (found or not key):
            args = _args(app, entries, key) if key else _shared(entries, data)
            better = engine.fitting(app, args, usual)[0] if args else None
            if exe and not engine.fit(app, usual, args):                  # his own choice is the one that does not know it
                better = next((b for b in builds if b["used"]), better)
        name = f"{found[0]['name']} \u00b7 {found[1]['quant']}" if found else "All models" if not key else f"{key} (not on this PC any more)"
        out += [{**{k: x[k] for k in ("bucket", "key", "id", "label")}, "why": x["why"].replace("this llama-server", called(exe or usual)), "model": name, "version": called(exe or usual),
                 "use": {"exe": better["exe"], "name": engine.name(better)} if better else None, "runs": engine.name(better) if better and alone and not exe else ""} for x in bad]
    return out


def _shared(entries: list[dict], data: dict) -> list[str]:
    try:
        return build_args(entries, [("app default", data.get("app") or {})], custom=(data.get("custom") or {}).get("_all") or "")[0]
    except ValueError:
        return []


def view(app, entries: list[dict]) -> dict:
    prefix, cwd = app.server.launcher()
    got = flagcheck.report(prefix, cwd, Path(app.base) / "config", entries, {})
    found = rows(app, entries, flagcheck.known(prefix, cwd, Path(app.base) / "config")[0], prefix[-1])
    open_ = [r for r in found if not r["runs"]]
    n = len(open_)
    text = (f"{n} saved setting{'' if n == 1 else 's'} the llama.cpp in use does not take. The model may refuse to load until that is solved." if n else
            "All your saved settings work" + (", some of them with another version that is taken by itself." if found else " with your llama.cpp."))
    return {**got, "text": text, "rows": found, "saved": [f"{r['model']}, {r['label']}: {r['why']}." for r in open_], "fit": engine.by_itself(app)}


def drop(app, entries: list[dict], bucket: str, key: str, id_) -> None:
    """Takes ONE setting away, because he clicked it."""
    data = app.model_config._data()
    if bucket == "custom":
        text = (data.get("custom") or {}).get(key) or ""
        if not isinstance(id_, list) or len(id_) != 2:
            raise ValueError("The extra arguments can not be read. Change them in the box by hand.")
        prefix, cwd = app.server.launcher()
        own = pins(app).get(key, "")
        specs = _specs(app, own) if own and Path(own).is_file() else flagcheck.known(prefix, cwd, Path(app.base) / "config")[0]
        parts, left, gone = flagcheck.pairs(specs, split_custom(text)), [], False
        for flag, value in parts:
            if not gone and [flag, value] == id_:
                gone = True
                continue
            two = (specs.get(flagcheck._norm(flag)) or {}).get("takes") == 2
            left += [flag, *([] if value is None else value.split(" ") if two else [value])]
        new = " ".join(map(quoted, left))
        if gone and new:
            data["custom"][key] = new
        elif gone:
            data["custom"].pop(key)
    else:
        place = data.get("app") or {} if bucket == "app" else (data.get("quants") or {}).get(key) or {} if bucket == "quants" else {}
        gone = id_ in place if isinstance(id_, str) else False
        if gone:
            place.pop(id_)
    if not gone:
        raise ValueError("That setting is not there any more.")
    app.model_config._save(data)
