"""Speculative decoding (guessing tokens ahead): which types need a draft file, and the flags for each.

From llama.cpp b12774, docs/speculative.md: the ngram-* types and --spec-default work without any file; draft-mtp uses the helper
layers inside the main model; the other draft-* types read a separate draft model."""
from __future__ import annotations

from pathlib import Path

NEEDS_FILE = {"draft-simple", "draft-eagle3", "draft-dflash", "draft-dflash2", "draft-dspark", "draft-lilicorr"}
FILE_KINDS = (("dflash-", "draft-dflash"), ("mtp-", "draft-mtp"))          # how downloaded helper files are named


def needs_file(spec_type: str, mtp_inside: bool) -> bool:
    types = {t.strip() for t in spec_type.split(",")}
    return bool(types & NEEDS_FILE) or ("draft-mtp" in types and not mtp_inside)


def helper_for(spec_type: str, helpers: list[str]) -> str:
    for start, kind in FILE_KINDS:
        if kind in spec_type:
            return next((p for p in helpers if Path(p.replace("\\", "/")).name.lower().startswith(start)), "")
    return ""


def flags(spec_type: str, mtp_inside: bool, helpers: list[str], **more) -> dict | None:
    """The config for this type, or None when it needs a draft file that is not here. A file is only named when the type needs it."""
    out: dict = {"--spec-type": spec_type}
    if needs_file(spec_type, mtp_inside):
        path = helper_for(spec_type, helpers)
        if not path:
            return None
        out["--spec-draft-model"] = path
    out.update({"--" + k.replace("_", "-"): str(v) for k, v in more.items()})
    return out


def choices(mtp_inside: bool, helpers: list[str], moe: bool, quick: bool) -> list[tuple[str, dict]]:
    """(what it is, config) in the order they are tried."""
    own = [("MTP helper layers, 2 tokens ahead", flags("draft-mtp", mtp_inside, helpers, spec_draft_n_max=2)),
           ("DFlash draft file", flags("draft-dflash", mtp_inside, helpers))]
    own = [(name, cfg) for name, cfg in own if cfg]
    mtp = any(cfg.get("--spec-type") == "draft-mtp" for _n, cfg in own)
    out = [("guess repeated text (ngram-mod)", {"--spec-default": None}),
           # his log 12-21 (280 guesses of 64): token 1 right 100%, 4: 69%, 8: 38%, 16: 16%, 32: 6%. So only the first few are worth checking
           ("guess repeated text, 8 tokens at most", {"--spec-type": "ngram-mod", "--spec-ngram-mod-n-min": "4", "--spec-ngram-mod-n-max": "8"})] + own
    if mtp:
        out.append(("MTP helper layers, 1 token ahead", flags("draft-mtp", mtp_inside, helpers, spec_draft_n_max=1)))
    if quick:
        return out if mtp else out[:1] + own
    out.append(("guess repeated text, 16 tokens at most", {"--spec-type": "ngram-mod", "--spec-ngram-mod-n-min": "8", "--spec-ngram-mod-n-max": "16"}))
    if mtp:
        out += [("MTP helper layers, 3 tokens ahead", flags("draft-mtp", mtp_inside, helpers, spec_draft_n_max=3)),
                ("MTP helper layers, up to 3 tokens, only when it is sure", flags("draft-mtp", mtp_inside, helpers, spec_draft_n_max=3, spec_draft_p_min=0.7)),
                ("MTP and repeated text together", flags("ngram-mod,draft-mtp", mtp_inside, helpers, spec_draft_n_max=2))]
    return out
