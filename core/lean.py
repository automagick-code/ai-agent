"""THE MEMORY-SAVING START (his word, 12-29): what a model gets for the settings nobody chose. Models with experts: read from the disk by name (--load-mode mmap; without it Unsloth's MoE cache locks all experts into main memory: 27 GB in use instead of 9 on his PC), and the experts come onto the card as they are needed (--moe-cache-fit). Qwen4's big table stays on the disk. Dense models: llama.cpp's own auto fit, as much on the card as goes.
Switch: models.lean. What he set himself always counts, and a flag is only sent to a llama-server that knows it."""
from __future__ import annotations

import threading
from pathlib import Path

from . import flagcheck
from .command import split_custom
from .options import Options
from .store import JsonStore

TABLE = "per_layer_token_embd"                        # Qwen4's table ("engram", the n-gram part)
DISK = {"--load-mode": "load_mode", "--lazy-mode": "lazy_mode", "--override-tensor": "override_tensor"}
READS = {"--load-mode", "--lazy-mode", "--mlock", "--no-mmap", "--mmap", "--direct-io"}
PLACE = {"--fit", "--fit-target", "--gpu-layers", "--n-cpu-moe", "--cpu-moe", "--n-cpu-ffn", "--moe-cache-mib", "--moe-cache-cpu-share", "--moe-cache-fit", "--tensor-split", "--split-mode", "--main-gpu"}
CACHE = "--moe-cache-fit"
_lock, _tables = threading.Lock(), {}


def on(app) -> bool:
    return Options(app.settings.load())("models.lean") is True


def stays(flag: str, value) -> bool:
    """How the file is read, and the table beside the card: no question of speed, so the speed test leaves it alone."""
    return flag in ("--load-mode", "--lazy-mode") or flag == "--override-tensor" and TABLE in str(value) and "exps" not in str(value)


def has_table(path) -> bool:
    """Looks through the head of the file only. Unsure counts as no."""
    try:
        st = Path(path).stat()
        key = (str(path), st.st_size, st.st_mtime_ns)
        with _lock:
            if key not in _tables:
                with open(path, "rb") as f:
                    _tables[key] = TABLE.encode() in f.read(48 * 1024 * 1024)
            return _tables[key]
    except OSError:
        return False


def _bad(app) -> JsonStore:
    return JsonStore(Path(app.base) / "config" / "lean.json", {"bad": []})


def give_up(app, key: str) -> None:
    """The model did not load with the cache: from now on it gets auto fit alone."""
    _bad(app).change(lambda d: {"bad": sorted({*d["bad"], key})})


def again(app, key: str = "") -> None:
    _bad(app).change(lambda d: {"bad": [k for k in d["bad"] if key and k != key]})


def flags(app, model: dict, quant: dict, specs: dict, args: list[str]) -> dict:
    """{flag: value} to add to args, which hold what he chose. {} = nothing."""
    moe, table = bool((model.get("info") or {}).get("moe")), has_table(quant["path"])
    if not specs or not on(app) or not (moe or table):
        return {}
    chosen = {n: v for f, v in flagcheck.pairs(specs, args) for n in {f, flagcheck._norm(f), *((specs.get(flagcheck._norm(f)) or {}).get("names") or [])}}      # -ot and --override-tensor are the same
    names = set(chosen)
    out: dict = {}
    if not names & {"--mlock", "--no-mmap"}:
        out["--load-mode"] = "mmap"
    if table and str(chosen.get("--load-mode", "mmap")) in ("auto", "mmap", "mmap+mlock"):
        out["--lazy-mode"] = "on"
    if table:
        out["--override-tensor"] = f"{TABLE}=CPU"
    hand = (names & PLACE) - {"--fit-target"} - ({"--fit"} if str(chosen.get("--fit", "on")) == "on" else set())
    if moe and not hand and "exps" not in str(chosen.get("--override-tensor", "")) and quant["key"] not in _bad(app).load()["bad"]:
        out[CACHE] = None
    return {f: v for f, v in out.items() if f not in names and not flagcheck.check(specs, f, v)}


def typed(app, key: str, entries: list[dict]) -> list[str]:
    """What he chose for this model and for all of them, as arguments."""
    from .command import build_args
    text = " ".join(app.model_config.get_value("custom", k) or "" for k in ("_all", key)).strip()
    return build_args(entries, app.model_config.layers(key), custom=text)[0]


def specs_of(app, key: str) -> dict:
    """What the llama-server that runs this model knows. {} = it could not be asked, so nothing is added."""
    from . import engine
    try:
        if app.server.launcher != getattr(app, "_default_launcher", None):
            return getattr(app, "lean_specs", {})     # a test's own server
        own = app.model_config.get_value(engine.SCOPE, key)
        exe = own if own and Path(own).is_file() else app.server_path()
        return flagcheck.known([str(exe)], str(Path(exe).parent), Path(app.base) / "config")[0]
    except Exception:                                 # never in the way of loading a model
        return {}


def flat(config: dict) -> list[str]:
    return [x for f, v in config.items() for x in ([f] if v is None else [f, str(v)])]


def for_launch(app, entries: list[dict], model: dict, quant: dict, args: list[str]) -> list[str]:
    if not on(app) or not ((model.get("info") or {}).get("moe") or has_table(quant["path"])):
        return []
    return flat(flags(app, model, quant, specs_of(app, quant["key"]), args))


def shown(app, entries: list[dict], key: str) -> dict:
    """{setting id: value} for the page: what stands there because nobody chose."""
    found = app.find_quant(key)
    try:
        got = flags(app, *found, specs_of(app, key), typed(app, key, entries)) if found and on(app) else {}
    except ValueError:                                # the box with his own arguments can not be read
        return {}
    ids = {e["flag"]: e["id"] for e in entries}
    return {ids[f]: True if v is None else v for f, v in got.items() if f in ids}
