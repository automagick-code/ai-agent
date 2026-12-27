"""WHOLE FOLDERS THAT ARE THERE TWICE, worked out from the groups of identical files (copies.py)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import walk


def _under(path: str, folders: set) -> bool:
    return bool(folders) and (path in folders or any(str(p) in folders for p in Path(path).parents))


def find(tops: list, all_: list, groups: list, missed: list, rank) -> tuple[list, list]:
    """(folders with exactly the same files in them, folders in which every file is an extra copy). Only the highest ones are named.
    Everything called a copy, here and in groups, can go TOGETHER and one of each file stays: no file is the original in one list and a copy in the other."""
    full = {p: g["full"] for g in groups for p in (g["keep"], *g["copies"])}
    roots, bad, tree = {str(t) for t in walk.tops(tops)}, {m.split(": ")[0] for m in missed}, {}
    for path, size in all_:
        tree.setdefault(str(Path(path).parent), [set(), []])[1].append((path, size))
    for folder in list(tree):
        while folder not in roots:
            above = str(Path(folder).parent)
            subs = tree.setdefault(above, [set(), []])[0]
            if folder in subs or above == folder:
                break
            subs.add(folder)
            folder = above
    signs, sizes, deep = {}, {}, sorted(tree, key=lambda f: -len(Path(f).parts))
    broken = {str(p) for b in bad for p in (Path(b), *Path(b).parents)}
    for folder in deep:
        subs, files = tree[folder]
        rows = [(Path(p).name, full.get(p) or ("empty" if not s else None)) for p, s in files] + [(Path(s).name + "/", signs[s]) for s in subs]
        sizes[folder] = (sum(s for _p, s in files) + sum(sizes[s][0] for s in subs), len(files) + sum(sizes[s][1] for s in subs))
        signs[folder] = None if folder in broken or any(v is None for _n, v in rows) else hashlib.sha256(json.dumps(sorted(rows)).encode()).hexdigest()
    same: dict = {}
    for folder, sign in signs.items():
        if sign and sizes[folder][0]:
            same.setdefault(sign, []).append(folder)
    out, gone = [], set()
    for rows in sorted((r for r in same.values() if len(r) > 1), key=lambda r: (-sizes[r[0]][0], min(len(Path(f).parts) for f in r))):      # the biggest first: what is decided above counts below
        rows.sort(key=lambda f: (_under(f, gone), rank(f)))
        copies = [f for f in rows[1:] if not _under(f, gone)]
        if copies and not _under(rows[0], gone):
            out.append({"keep": rows[0], "copies": copies, "size": sizes[rows[0]][0], "files": sizes[rows[0]][1]})
            gone.update(copies)
    for g in groups:
        g_all = sorted((g["keep"], *g["copies"]), key=lambda p: _under(p, gone))      # sorted keeps the order of rank among equals
        g["keep"], g["copies"] = g_all[0], g_all[1:]
    extra, yes = {p for g in groups for p in g["copies"] if not g["linked"]}, {}
    for folder in deep:
        subs, files = tree[folder]
        yes[folder] = folder not in broken and all(p in extra or not s for p, s in files) and all(yes[s] for s in subs)
    only = [{"folder": f, "size": sizes[f][0], "files": sizes[f][1]} for f in tree if yes[f] and sizes[f][0] and f not in roots and not yes.get(str(Path(f).parent)) and not _under(f, gone)]
    return out, sorted(only, key=lambda o: -o["size"])
