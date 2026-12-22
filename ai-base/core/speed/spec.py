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
    if quick:
        return own[:1] or [("guess repeated text (ngram-mod)", {"--spec-default": None})]
    out = [("guess repeated text (ngram-mod)", {"--spec-default": None})] + own
    if any(cfg.get("--spec-type") == "draft-mtp" for _n, cfg in own):
        out += [("MTP helper layers, 1 token ahead", flags("draft-mtp", mtp_inside, helpers, spec_draft_n_max=1)),
                ("MTP helper layers, 3 tokens ahead", flags("draft-mtp", mtp_inside, helpers, spec_draft_n_max=3)),
                ("MTP and repeated text together", flags("ngram-mod,draft-mtp", mtp_inside, helpers, spec_draft_n_max=2))]
    if not moe:                                     # the llama.cpp docs: dense models may use shorter drafts than 48-64
        out.append(("guess repeated text, shorter guesses", {"--spec-type": "ngram-mod", "--spec-ngram-mod-n-min": "16",
                                                             "--spec-ngram-mod-n-max": "32"}))
    return out
