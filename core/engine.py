"""Which llama.cpp runs THIS model? The one in use for all, unless the model's settings need another one that is here, or he chose one for the model.
A version is only taken when it sees the graphics card as well as the one in use does, and what was chosen is always said (12-25: Unsloth's build came without NVIDIA's own files and ran on the processor, without a word)."""
from __future__ import annotations

import mmap
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import flagcheck, llama_builds, llama_same

SCOPE = "engine"                                      # in config/model_settings.json: model -> the program he chose for it
_seen: dict = {}


def name(build: dict) -> str:
    return f"{'Unsloth' if build['source'] == 'unsloth' else 'official' if build['source'] == 'official' else 'own'} {build['tag']}"


def sees_card(exe) -> bool:
    """Asked once per program: does it name a graphics card?"""
    try:
        key = flagcheck.build_id(exe)
    except OSError:
        return False
    if key not in _seen:
        try:
            done = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, cwd=str(Path(exe).parent),
                                  stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _seen[key] = bool(re.search(r"^\s*(?:CUDA|Vulkan|ROCm|HIP|SYCL)\d+\s*:", done.stdout + done.stderr, re.M))
        except (OSError, subprocess.TimeoutExpired):
            return False
    return _seen[key]


def lacks(folder: Path) -> list[str]:
    """NVIDIA's own files that the part for the card asks for by name and that do not stand beside it."""
    part = folder / "ggml-cuda.dll"
    try:
        with part.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            asked = {x.decode() for x in re.findall(rb"cu(?:blas|dart|fft|blasLt)\w*64_\d+\.dll", m)}
    except (OSError, ValueError):
        return []
    asked |= {n.replace("cublas64", "cublasLt64") for n in asked if n.startswith("cublas64")}      # the first one loads the second
    return sorted(n for n in asked if not (folder / n).is_file())


def mend(base, exe) -> str:
    """Takes missing files from another version here. "" = nothing was missing or all is there now, else what is missing."""
    folder = Path(exe).parent
    for file in [] if llama_same.follows(base) else lacks(folder):
        source = next((p for b in llama_builds.installed(base) if (p := Path(b["exe"]).parent / file).is_file()), None)
        if source:
            try:
                os.link(source, folder / file)        # the same file twice, no room lost
            except OSError:
                shutil.copy2(source, folder / file)
            _seen.clear()
    left = lacks(folder)
    return f"these files of NVIDIA are missing beside it: {', '.join(left)}" if left else ""


def fit(app, exe, args: list[str]) -> list[str]:
    try:
        return flagcheck.check_args(flagcheck.known([str(exe)], str(Path(exe).parent), Path(app.base) / "config")[0], args)
    except Exception as exc:
        return [f"it does not start: {exc}"]


def usable(app, exe) -> str:
    """"" or why this version is not taken: a version that leaves the card alone would be many times slower."""
    missing = mend(app.base, exe)
    if sees_card(exe) or not sees_card(app.server_path()):
        return ""
    return "it does not use the graphics card" + (f" ({missing})" if missing else "")


def by_itself(app) -> bool:
    """His switch: another version that is here is taken when a setting of the model needs it. It has always done so (12-25), so it comes on."""
    from .updates import store
    return store(app).load().get("fit") is not False


def fitting(app, args: list[str], used: str) -> tuple[dict | None, list[str]]:
    """(the newest other version here that takes all of args and sees the card, why the others do not)."""
    refused = []
    for b in reversed([b for b in llama_builds.installed(app.base, used) if not b["used"]]):
        why = next(iter(fit(app, b["exe"], args)), "") or usable(app, b["exe"])
        if not why:
            return b, refused
        refused.append(f"{name(b)}: {why}")
    return None, refused


def choose(app, key: str, args: list[str]) -> tuple[str, str]:
    """(program, why it is not simply the one in use). "" = the one in use, and it fits."""
    used = app.server_path()
    others = [b for b in llama_builds.installed(app.base, used) if not b["used"]]
    own = app.model_config.get_value(SCOPE, key)
    if own and Path(own).is_file():
        if Path(own).resolve() == Path(used).resolve():
            return used, ""
        build = next((b for b in others if Path(b["exe"]).resolve() == Path(own).resolve()), None)
        bad = usable(app, own)
        return own, f"Runs with {name(build) if build else own}: chosen for this model." + (f" Careful: {bad}." if bad else "")
    gone = "The llama.cpp chosen for this model is not here any more. " if own else ""
    bad = fit(app, used, args) if others else []
    if not bad:
        return used, gone.strip()
    b, refused = fitting(app, args, used)
    if b and by_itself(app):
        return b["exe"], f"{gone}Runs with {name(b)}, because of a setting of this model: with the one in use, {bad[0]}."
    if b:
        return used, f"{gone}A setting of this model does not work with the llama.cpp in use: {bad[0]}. {name(b)} on this PC knows it: choose it for this model."
    return used, f"{gone}No llama.cpp here fits all settings of this model. The one in use: {bad[0]}. " + ". ".join(refused) + "."


def view(app, key: str, args: list[str]) -> dict:
    used = app.server_path()
    exe, why = choose(app, key, args)
    rows = llama_builds.installed(app.base, used)
    now = next((b for b in rows if Path(b["exe"]).resolve() == Path(exe).resolve()), None)
    return {"builds": [{"exe": b["exe"], "name": name(b), "used": b["used"]} for b in rows], "own": app.model_config.get_value(SCOPE, key) or "", "now": name(now) if now else exe, "why": why}


def keep(app, key: str, exe: str) -> None:
    if not exe:
        app.model_config.clear_value(SCOPE, key)
    elif any(b["exe"] == exe for b in llama_builds.installed(app.base, app.server_path())):
        app.model_config.set_value(SCOPE, key, exe)
    else:
        raise ValueError("That version of llama.cpp is not here.")
