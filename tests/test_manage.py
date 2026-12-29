"""Page "Model management": what to keep (core/model_compare.py), who fetched a model (core/model_origin.py), and that the app never deletes a model of his."""
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import model_compare, model_origin, model_roles, race
from web import api_hub, api_manage, model_away, race_run

ROOT = Path(__file__).resolve().parent.parent
ROLES = [{"id": "coding", "name": "Coding", "tests": [("chat", "one"), ("chat", "two")], "counts": "right, then speed", "about": ""}, {"id": "words", "name": "Writing", "tests": [("chat", "three")], "counts": "right", "about": ""}]


def marks(**models):
    return [{"at": 5, "model": m, "label": m, "test": f"chat {t}", "right": r, "of": 10, "minutes": 2, "wrong_yes": 0} for m, row in models.items() for t, r in zip(("one", "two", "three"), row) if r is not None]


class Keep(unittest.TestCase):
    def table(self, rows, speeds, star="", sees=(), extra=()):
        keys = list(dict.fromkeys([*(r["model"] for r in rows), *extra]))
        with mock.patch.object(model_roles, "results", lambda: rows), mock.patch.object(model_roles, "roles", lambda b: ROLES):
            return {r["key"]: r for r in model_compare.table("", [{"key": k, "talks": k != "bge", "sees": k in sees} for k in keys], speeds, star, str)}

    def test_beaten_at_everything_with_the_numbers(self):
        got = self.table(marks(a=(9, 9, 9), b=(6, 6, 7)), {"a": 40, "b": 30})
        self.assertEqual((got["a"]["advice"], got["b"]["advice"]), ("keep", "go"))
        self.assertIn("a is better at everything: Coding 90% instead of 60%, Writing 90% instead of 70%", got["b"]["why"])
        self.assertEqual(got["a"]["best"], ["Coding", "Writing"])

    def test_better_at_one_thing_stays(self):
        got = self.table(marks(a=(9, 9, 5), b=(6, 6, 7)), {"a": 40, "b": 30})
        self.assertEqual([got[k]["advice"] for k in "ab"], ["keep", "keep"])
        self.assertIn("Writing", got["b"]["why"])

    def test_nothing_known_is_never_delete(self):
        got = self.table(marks(a=(9, 9, 9), b=(3, None, None)), {"a": 40, "b": 30}, extra=("c",))
        self.assertEqual((got["b"]["advice"], got["c"]["advice"]), ("open", "open"))
        self.assertEqual(self.table(marks(a=(9, 9, 9), b=(3, 3, 3)), {"a": 40})["b"]["advice"], "open")      # its speed is not known

    def test_star_pictures_and_much_slower(self):
        rows = marks(a=(9, 9, 9), b=(3, 3, 3))
        self.assertEqual(self.table(rows, {"a": 40, "b": 30}, star="b")["b"]["advice"], "keep")
        self.assertIn("But a is better at everything", self.table(rows, {"a": 40, "b": 30}, star="b")["b"]["why"])
        self.assertEqual(self.table(rows, {"a": 40, "b": 30}, sees=("b",))["b"]["advice"], "keep")
        self.assertEqual(self.table(rows, {"a": 10, "b": 30})["b"]["advice"], "keep")

    def test_one_of_them_always_stays(self):
        got = self.table(marks(a=(9, 9, 9), b=(8, 8, 8), c=(5, 5, 5)), dict.fromkeys("abc", 30))
        self.assertEqual([got[k]["advice"] for k in "abc"], ["keep", "go", "go"])
        self.assertTrue(all(got[k]["than"] == "a" for k in "bc"))


class Delete(unittest.TestCase):
    """THE HARD RULE: the app itself never deletes a model he downloaded."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base, self.root = Path(tmp.name), Path(tmp.name) / "models"
        self.app = NS(base=self.base, server=NS(status=lambda: {"state": "idle"}), models_dir=lambda: self.root, get_scan=self.scan, invalidate_scan=lambda: None)

    def put(self, repo, *names):
        folder = self.root / f"models--{repo.replace('/', '--')}" / "snapshots" / "abc"
        folder.mkdir(parents=True, exist_ok=True)
        for n in names:
            (folder / n).write_bytes(b"x" * 100)
        return folder

    def scan(self):
        from core import scanner
        return scanner.scan(self.root)

    def test_unknown_and_his_stay(self):
        f = self.put("m/Old-GGUF", "Old-Q4_K_M.gguf")
        self.assertIn("yours", model_away.by_app(self.app, "m/Old-GGUF::Q4_K_M"))
        self.assertTrue((f / "Old-Q4_K_M.gguf").is_file())

    def test_the_race_takes_its_own_away(self):
        f = self.put("m/New-GGUF", "New-Q4_K_M.gguf")
        model_origin.fetched(self.base, "m/New-GGUF::Q4_K_M")
        self.assertEqual(model_away.by_app(self.app, "m/New-GGUF::Q4_K_M"), "")
        self.assertFalse(f.exists())

    def test_he_added_another_size_or_downloaded_it_too(self):
        f = self.put("m/New-GGUF", "New-Q4_K_M.gguf", "New-Q8_0.gguf")
        model_origin.fetched(self.base, "m/New-GGUF::Q4_K_M")
        self.assertTrue(model_away.by_app(self.app, "m/New-GGUF::Q4_K_M"))
        model_origin.fetched(self.base, "m/New-GGUF::Q8_0")
        self.app.downloader = NS(start=lambda *a: None, status={})
        api_hub.hub_download(self.app, {"body": {"repo": "m/New-GGUF", "quant": "Q8_0"}})
        self.assertTrue(model_away.by_app(self.app, "m/New-GGUF::Q4_K_M"))
        self.assertEqual(len(list(f.iterdir())), 2)

    def test_from_the_time_before(self):
        race.put(self.base, "m/New-GGUF", state="kept", key="m/New-GGUF::Q4_K_M", before=["a::Q4"])
        self.assertTrue(model_origin.by_race(self.base, "m/New-GGUF::Q4_K_M"))
        self.assertFalse(model_origin.by_race(self.base, "m/Else-GGUF::Q4_K_M"))

    def test_nothing_else_deletes_models(self):
        calls = {p.relative_to(ROOT).as_posix() for d in ("core", "web") for p in (ROOT / d).rglob("*.py") if re.search(r"(?<!def )\bmodel_delete\(", p.read_text(encoding="utf-8"))}
        self.assertEqual(calls, {"web/model_away.py"})
        asks = {p.name for d in ("core", "web") for p in (ROOT / d).rglob("*.py") if "model_away.by_him" in p.read_text(encoding="utf-8")}
        self.assertEqual(asks, {"api_manage.py"})

    def test_his_click_one_size_alone(self):
        f = self.put("m/Two-GGUF", "Two-Q4_K_M.gguf", "Two-Q8_0.gguf", "mmproj-F16.gguf")
        old = f.parent / "older"
        old.mkdir()
        (old / "Two-Q8_0.gguf").write_bytes(b"y")
        got = model_away.by_him(self.app, "m/Two-GGUF::Q8_0", dry=True)
        self.assertIn("1 other size", got["what"])
        self.assertEqual(len(list(f.iterdir())), 3)
        model_away.by_him(self.app, "m/Two-GGUF::Q8_0")
        self.assertEqual(sorted(p.name for p in f.iterdir()), ["Two-Q4_K_M.gguf", "mmproj-F16.gguf"])
        self.assertFalse((old / "Two-Q8_0.gguf").exists())      # else the older one would stand in the list

    def test_the_page(self):
        self.put("m/Old-GGUF", "Old-Q4_K_M.gguf")
        self.app.settings = NS(load=lambda: {})
        with mock.patch.object(race_run, "speeds", lambda app: {}), mock.patch.object(model_roles, "results", lambda: []):
            row = api_manage.get(self.app, {})["rows"][0]
            self.assertEqual((row["advice"], row["race"], row["name"]), ("open", False, "Old"))
            got = api_manage.post(self.app, {"body": {"delete": row["key"]}})
        self.assertEqual(got["rows"], [])


if __name__ == "__main__":
    unittest.main()
