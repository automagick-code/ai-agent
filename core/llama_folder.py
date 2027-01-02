"""The folder the versions of llama.cpp lie in, chosen by him (01-01 20:42): Models, Model settings, "Versions of llama.cpp on this PC". Nothing is moved or deleted; new versions are downloaded into it."""
from __future__ import annotations

from pathlib import Path

from . import engine, llama_builds, llama_same, which_copy
from .updates import number, pins, same, store


def choose(app, path: str) -> str:
    """"" = the app's own folder "runtime" (the workshop: Symphony's). Gives what to tell him."""
    path = str(path or "").strip().strip('"')
    if path:
        folder = Path(path)
        if not folder.is_absolute() or not folder.is_dir():
            raise ValueError(f"There is no folder {path}")
        if folder.name.startswith("llama.cpp") and llama_builds.exe_in(folder):      # he clicked one version: the folder around it is meant
            folder = folder.parent
        elif any((folder / n).is_file() for n in ("llama-server.exe", "llama-server")):
            raise ValueError("That is a single llama-server, not a folder of versions. Put its path into \"Another llama-server\" below.")
        path = "" if llama_same.his_folder(app.base, folder) else str(folder)      # Symphony's own folder: then the workshop follows, it does not clear away there
    was, own = app.server_path(), pins(app)
    app.settings.update(llama_dir=path)
    store(app).change(lambda d: {"ready": {k: v for k, v in d["ready"].items() if k not in llama_builds.SOURCES}})      # what waited lies in the folder before
    if not path and which_copy.workshop(app.base):
        app.settings.update(server_path="")
        if llama_same.follows(app.base):
            return "The workshop uses Symphony's llama.cpp again."
    rows = llama_builds.installed(app.base)
    if not rows:
        return "Saved. No version of llama.cpp is in this folder yet, so the one from before is used until you get one."
    for key, exe in own.items():                      # the same version in the new folder
        twin = next((b for b in rows if Path(b["folder"]).name in Path(exe).parts), None)
        if twin and not same(twin["exe"], exe):
            app.model_config.set_value(engine.SCOPE, key, twin["exe"])
    if any(same(b["exe"], was) for b in rows):
        return "Saved."
    twin = next((b for b in rows if Path(b["folder"]).name in Path(was).parts), None) if was else None
    use = twin or max(rows, key=lambda b: (number(b["tag"]), str(b["at"])))
    app.settings.update(server_path=use["exe"])
    return f"Saved. {use['tag']} in this folder is the usual one now, from the next time a model is loaded."
