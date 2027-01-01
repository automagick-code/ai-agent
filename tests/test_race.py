"""The model race (core/race.py, core/race_pick.py, web/race_run.py): what fits, who wins, and that only what the race fetched goes."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import hf, model_roles, race, race_marks, race_pick
from tests.test_idle_tests import Idle
from web import api_hub, api_race, race_run

GB = 1e9


def quants(**sizes):
    return [{"quant": k, "size": v * GB, "files": []} for k, v in sizes.items()]


class Pick(unittest.TestCase):
    """His PC: 12 GB on the card, 31 GB of main memory."""

    def pick(self, params, moe, slow=False, **sizes):
        q, why, crawls = race_pick.choose(quants(**sizes), params * GB, moe, 12, 31, slow)
        return (q or {}).get("quant"), crawls, why

    def test_experts_may_go_into_main_memory(self):
        self.assertEqual(self.pick(35, True, Q2=11, Q3_K_M=16, Q4_K_M=21, Q5=25, Q8=37)[0], "Q4_K_M")
        self.assertIn("too big", self.pick(120, True, Q3=52, Q4=65)[2])

    def test_a_dense_one_has_to_fit(self):
        self.assertEqual(self.pick(14, False, Q4=8.4, Q5=9.9, Q8=15)[0], "Q5")
        self.assertEqual(self.pick(4, False, Q4=2.5, Q6=3.3, Q8=4.3, F16=8)[0], "Q6")
        name, _slow, why = self.pick(30, False, Q2=11, Q4=18)
        self.assertIsNone(name)
        self.assertIn("crawl", why)
        self.assertEqual(self.pick(30, False, True, Q2=9, Q4=17, Q6=25)[:2], ("Q4", True))

    def test_the_real_size_counts_not_the_name(self):
        self.assertEqual(self.pick(27, False, TERNARY=5.5, Q4=16)[0], None)      # 1.6 bits: hardly the same model any more
        self.assertAlmostEqual(race_pick.bits({"quant": "UD-IQ4_XS", "size": 17.5 * GB}, 35 * GB), 4, 1)

    def test_the_list(self):
        def m(id_, made="2026-12-10", base="", talked=1, n=10):
            return {"id": id_, "createdAt": made + "T0", "tags": [f"base_model:quantized:{base}"] if base else [], "trendingScore": talked, "downloads": n}
        got = {"unsloth": [m("unsloth/New-9B-GGUF", base="maker/New-9B", talked=5), m("unsloth/Old-9B-GGUF", "2025-01-01"), m("unsloth/Mine-7B-GGUF"), m("unsloth/New-9B-Uncensored-GGUF")],
               "bartowski": [m("bartowski/maker_New-9B-GGUF", base="maker/New-9B", talked=9)], None: [m("nobody/Magic-9B-GGUF", talked=99), m("maker2/Big-GGUF", base="maker2/Big", talked=7)]}
        with mock.patch.object(race_pick, "_list", lambda **q: got.get(q.get("author"), [])):
            rows = race_pick.found("2026-10-01", {"mine-7b"})
            self.assertEqual([r["repo"] for r in rows], ["maker2/Big-GGUF", "unsloth/New-9B-GGUF"])
            self.assertEqual(race_pick.found("2026-10-01", {"mine-7b"}, "I want New-9B-uncensored")[0]["repo"].split("/")[0], "unsloth")


ROLE = {"id": "coding", "name": "Coding", "tests": [("chat", "one"), ("chat", "two")], "counts": "right, then speed", "about": ""}


class Judge(unittest.TestCase):
    def go(self, new, old, speeds=None):
        rows = [{"model": m, "label": m, "test": f"chat {t}", "right": r, "of": 10, "minutes": mins, "wrong_yes": 0} for m, marks in (("n", new), ("o", old)) for t, (r, mins) in zip(("one", "two"), marks)]
        with mock.patch.object(model_roles, "results", lambda: rows), mock.patch.object(model_roles, "roles", lambda b: [ROLE]):
            return race.compare("", "n", ["o"], speeds or {})

    def test_better_worse_and_faster(self):
        c = self.go([(10, 5), (9, 5)], [(7, 5), (8, 5)])
        self.assertTrue(c["keep"])
        self.assertIn("Better at Coding: 95 % right instead of 75 %", race.words(c, str))
        self.assertFalse(self.go([(5, 1), (5, 1)], [(9, 5), (9, 5)], {"n": 90, "o": 30})["keep"])      # quick and silly
        self.assertTrue(self.go([(9, 5), (9, 5)], [(9, 5), (9, 5)], {"n": 36, "o": 30})["keep"])       # as clever and a fifth faster
        self.assertFalse(self.go([(9, 5), (9, 5)], [(9, 5), (9, 5)], {"n": 31, "o": 30})["keep"])


class Round(Idle):
    """The whole way, with a pretend internet: list, fetch, test, judge, remove."""

    def setUp(self):
        super().setUp()
        self.speed["done"] = ["a::Q4", "b::Q8"]
        self.kept += [("a::Q4", "chat one"), ("a::Q4", "chat two")]
        self.models = self.app.get_scan()["models"]
        for m in self.models:
            m["id"] = m["name"].lower()
        self.gone, self.marks = [], {"a::Q4": 8}
        self.app.get_scan = lambda: {"models": self.models}
        self.app.invalidate_scan = lambda: None
        self.app.models_dir = lambda: self.base
        self.app.find_quant = lambda k: True
        self.down = NS(status={"state": "idle", "repo": ""}, start=self.fetch, cancel=lambda: None)
        self.app.downloader = self.down
        self.app.settings.update(agent={"race.how": "self", "idle.when": "away", "idle.busy": 100})
        results = lambda: [{"model": m, "label": m, "test": t, "right": self.marks.get(m, 0), "of": 10, "minutes": 1, "wrong_yes": 0} for m, t in self.kept]      # noqa: E731
        for p in (mock.patch.object(model_roles, "results", results), mock.patch.object(race_run, "room", lambda: (12, 31)), mock.patch.object(race_run, "FREE", 0),
                  mock.patch.object(race_pick, "found", lambda *a: [{"repo": "new/One-GGUF", "made": "2026-12-20", "downloads": 5}]),
                  mock.patch.object(hf, "repo_info", lambda r: {"repo": r, "facts": {"params": 8e9}, "quants": quants(Q4=.0000025)[:0] + [{"quant": "Q4", "size": 4.8e9, "files": []}]}),
                  mock.patch.object(race_run, "speeds", lambda app: {}), mock.patch.object(race_run, "settle", lambda *a: None), mock.patch.object(race_run.shutil, "disk_usage", lambda p: NS(free=1e12)),
                  mock.patch.object(api_hub, "model_delete", self.delete), mock.patch.object(race_marks, "of", lambda *a: {"marks": []})):
            p.start()
            self.addCleanup(p.stop)

    def fetch(self, folder, repo, quant):
        self.down.status = {"state": "running", "repo": repo, "done": 1, "total": 2}

    def delete(self, app, req):
        self.gone.append(req["body"]["model"])
        self.models[:] = [m for m in self.models if m["id"] != req["body"]["model"]]

    def round(self, right):
        self.marks["new/One-GGUF::Q4"] = right
        said = [self.go(2)]
        self.assertEqual(race.now(self.base)["state"], "getting", said)
        self.assertEqual(self.go(), "a download is running")
        self.down.status["state"] = "done"
        self.models.append({"name": "One", "id": "one", "quants": [{"key": "new/One-GGUF::Q4", "quant": "Q4"}]})
        for _ in range(60):
            said.append(self.go())
            self.bench["running"] = False
            if self.speed["on"]:
                self.speed.update(on=False, done=[*self.speed["done"], self.speed["key"]])
            if race.rows(self.base)[0]["state"] in ("kept", "gone", "failed"):
                break
        for _ in range(4):
            self.go()
        return race.rows(self.base)[0]

    def test_hugging_face_hangs_up_and_it_comes_again(self):
        """12-31 22:21: nearly all of the "lost" ones had only never been reached."""
        self.go(2)
        self.down.status.update(state="error", error="Hugging Face did not answer for a long time. (timed out)")
        self.go()
        r = race.rows(self.base)[0]
        self.assertEqual((r["state"], r["misses"]), ("found", 1))
        self.assertGreater(r["later"], time.time() + 3000)
        self.assertIsNone(race.following(self.base))
        self.assertNotIn("one", " ".join(race.had(self.base)).lower())
        race.put(self.base, r["repo"], later=0)
        self.assertEqual(race.following(self.base)["repo"], r["repo"])

    def test_those_given_up_before_come_back(self):
        race.put(self.base, "a/Old-GGUF", state="failed", quant="Q4", said="Hugging Face did not answer, 4 tries. Try again in a minute.")
        race.put(self.base, "a/Gone-GGUF", state="gone", quant="Q4", report="Worse at Coding.")
        race.put(self.base, "a/Bad-GGUF", state="failed", quant="Q4", report="It did not load on this PC: the connection was reset", came=5)
        race.put(self.base, "a/No-GGUF", state="skipped", no=True, why="Hugging Face did not answer")
        self.assertEqual((race.mend(self.base), race.mend(self.base)), (1, 0))
        self.assertEqual({r["repo"]: r["state"] for r in race.rows(self.base)}, {"a/Old-GGUF": "found", "a/Gone-GGUF": "gone", "a/Bad-GGUF": "failed", "a/No-GGUF": "skipped"})
        self.assertNotIn(race_pick.family("a/Old-GGUF"), race.had(self.base))
        self.assertIn(race_pick.family("a/Gone-GGUF"), race.had(self.base))

    def test_what_it_is_compared_in(self):
        self.round(3)
        v = race_run.view(self.app)
        self.assertTrue(any(x["how"] == "worse" and x["right"] < x["was"] for x in v["rows"][0]["lines"]), v["rows"][0]["lines"])
        row = next(x for x in race.table(self.base, "new/One-GGUF::Q4", ["a::Q4", "b::Q8"]) if x["done"])
        self.assertLess(row["right"], row["was"])
        self.assertEqual(v["doing"], {})

    def test_a_worse_one_goes_again(self):
        r = self.round(3)
        self.assertEqual((r["state"], self.gone), ("gone", ["one"]))
        self.assertIn("Worse at", r["report"])
        self.assertEqual(self.app.server.st["key"], "a::Q4")      # his own is loaded again
        self.assertEqual([m["id"] for m in self.models], ["a", "b"])

    def test_a_better_one_stays(self):
        r = self.round(10)
        self.assertEqual((r["state"], r["good"], self.gone), ("kept", True, []))
        self.assertIn("Better at R: 100 % right instead of 80 %", r["report"])

    def test_only_suggest_waits_for_his_click(self):
        self.app.settings.update(agent={"race.how": "suggest", "idle.when": "away", "idle.busy": 100})
        race_run.look(self.app)
        self.go(5)
        self.assertEqual(race.rows(self.base)[0]["state"], "found")
        self.app.settings.update(agent={"race.how": "suggest", "idle.when": "away", "idle.busy": 100, "models.idle": True})
        self.speed["done"].append("b::Q8")
        api_race.post(self.app, {"body": {"go": "new/One-GGUF"}})
        self.go()
        self.assertEqual(race.rows(self.base)[0]["state"], "getting")

    def test_his_own_is_never_removed(self):
        race.put(self.base, "new/One-GGUF", state="testing", key="a::Q4", before=["a::Q4", "b::Q8"])
        self.assertIn("yours before", race_run._away(self.app, race.now(self.base)))
        self.assertEqual(self.gone, [])


for name in [n for n in dir(Idle) if n.startswith("test_")]:      # they run in their own file
    setattr(Round, name, None)
del Idle


class FromTheFirstRealSearch(unittest.TestCase):
    """12-28: what the first look on his PC put on the list."""

    def test_names_and_old_packing(self):
        for name in ("x/medgemma-2-26B-A4B-it-GGUF", "x/LFM3-1.7B-DFlash2-GGUF", "x/TheDrummer_Amuse-30B-GGUF", "x/Qwen4-35B-A3B-OBLITERATED-GGUF"):
            self.assertTrue(race_pick.ODD.search(name), name)
        self.assertFalse(race_pick.ODD.search("Nemotron-Labs-Cascade-3-30B-A3B-GGUF"))
        self.assertTrue(race_pick.is_moe("x/Agent-Venus-35BA3B-GGUF") and race_pick.is_moe("x/Y-30B-A3B-GGUF"))
        rows = [{"quant": "Q4_1", "size": 20.1e9}, {"quant": "Q4_K_M", "size": 19.4e9}]
        self.assertEqual(race_pick.choose(rows, 31.6e9, True, 12, 31)[0]["quant"], "Q4_K_M")
        self.assertEqual(race_pick.choose(rows[:1], 31.6e9, True, 12, 31)[0]["quant"], "Q4_1")

    def test_one_bit_is_never_taken(self):
        rows = [{"quant": "IQ1_M", "size": 21.8e9}, {"quant": "UD-IQ1_S", "size": 20e9}]
        self.assertIsNone(race_pick.choose(rows, 56.4e9, True, 12, 31)[0])
        self.assertEqual(race_pick.choose([*rows, {"quant": "Q3_K_M", "size": 22e9}], 56.4e9, True, 12, 31)[0]["quant"], "Q3_K_M")

    def test_another_packing_that_fits(self):
        pages = {"u/Muse-30B-GGUF": [{"quant": "Q3_K_S", "size": 12.4e9}], "i/Muse-30B-RCO-GGUF": [{"quant": "IQ3_XXS", "size": 9.94e9}, {"quant": "IQ2_XS", "size": 8.2e9}]}
        info = lambda r: {"facts": {"params": 27.9e9}, "quants": pages[r]}   # noqa: E731
        f = {"repo": "u/Muse-30B-GGUF", "base": "meta/Muse-30B"}
        with mock.patch.object(race_pick.hf, "repo_info", info), mock.patch.object(race_pick, "has_experts", lambda b: False), mock.patch.object(race_pick, "_list", lambda **q: [{"id": "i/Muse-30B-RCO-GGUF", "tags": ["gguf"]}]):
            got = race_pick.look_all(f, 12, 31, False, True)
            self.assertEqual((got["repo"], got["quant"]), ("i/Muse-30B-RCO-GGUF", "IQ3_XXS"))
        pages["u/Muse-30B-GGUF"] = [{"quant": "Q4_K_M", "size": 17e9}]
        with mock.patch.object(race_pick.hf, "repo_info", info), mock.patch.object(race_pick, "has_experts", lambda b: True):
            got = race_pick.look_all(f, 12, 31, False, True)
            self.assertEqual((got["quant"], got["moe"]), ("Q4_K_M", True))

    def test_the_table_of_words_is_not_on_the_card(self):
        import io
        import struct
        from core import gguf_far
        text = lambda t: struct.pack("<Q", len(t)) + t.encode()      # noqa: E731
        head = b"GGUF" + struct.pack("<IQQ", 3, 2, 2) + text("general.architecture") + struct.pack("<I", 8) + text("muse") + text("tokenizer.ggml.tokens") + struct.pack("<IIQ", 9, 8, 2) + text("a") + text("b")
        for name, at in (("token_embd.weight", 0), ("blk.0.weight", 2700)):
            head += text(name) + struct.pack("<IQI", 1, 5, 0) + struct.pack("<Q", at)
        begins = (len(head) + 31) // 32 * 32
        self.assertEqual(gguf_far.aside(io.BytesIO(head), begins + 12700), 2700)
        info = {"facts": {"params": 27.9e9}, "quants": [{"quant": q, "size": s, "files": [{"name": q}]} for q, s in (("IQ2_XS", 10.99e9), ("IQ3_XXS", 12.63e9), ("IQ3_S", 13.44e9))]}
        with mock.patch.object(race_pick.hf, "repo_info", return_value=info), mock.patch.object(gguf_far, "of", return_value=2.69e9):
            got = race_pick.look("i/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF", 12, 31, False, True)
        self.assertEqual((got["quant"], got["slow"]), ("IQ3_XXS", False))

    def test_a_table_for_the_disk_does_not_count(self):
        from core import gguf_far
        file = lambda n, gb: {"name": f"Agent-Venus-35BA3B-IQ3_XXS-0000{n}-of-00002.gguf", "size": int(gb * 1e9)}      # noqa: E731
        info = lambda: {"facts": {"params": 56.4e9, "arch": "qwen4exp"}, "quants": [{"quant": "IQ3_XXS", "files": [file(1, 14.8), file(2, 11.5)], "size": int(26.3e9)}]}      # noqa: E731
        for table, want in ((11.5, "IQ3_XXS"), (0, "")):
            with mock.patch.object(race_pick.hf, "repo_info", return_value=info()), mock.patch.object(gguf_far, "_of", lambda repo, name, size, names: int(table * 1e9) if "00002-of" in name else 0):
                got = race_pick.look("a/Agent-Venus-35BA3B-GGUF", 12, 31.1, False)
            self.assertEqual(got["quant"], want, got["why"])
            self.assertIn("stays on the disk" if want else "too big", got["why"])

    def test_what_was_tested_is_never_fetched_again(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "config").mkdir()
            race.put(t, "i/Muse-30B-RCO-GGUF", made_of="meta/Muse-30B", state="gone", ended=1)
            race.put(t, "u/Nope-20B-GGUF", state="skipped", no=True)
            race.put(t, "u/Big-90B-GGUF", state="skipped")        # did not fit: with other hardware it may
            for n in range(race.MOST + 20):
                race.put(t, f"u/Other{n}-30B-GGUF", state="gone")
            self.assertNotIn("i/Muse-30B-RCO-GGUF", [r["repo"] for r in race.rows(t)])      # gone from the list, not from the memory
            had = race.had(t)
            self.assertLessEqual({"muse-30b", "nope-20b", "other0-30b"}, had)
            self.assertNotIn("big-90b", had)
            page = [{"id": "unsloth/Muse-30B-GGUF", "createdAt": "2026-12-20", "tags": ["gguf", "base_model:quantized:meta/Muse-30B"]}, {"id": "unsloth/New-30B-GGUF", "createdAt": "2026-12-20", "tags": ["gguf"]}]
            with mock.patch.object(race_pick, "_list", lambda **q: page):
                self.assertEqual([r["repo"] for r in race_pick.found("2026-10-01", had)], ["unsloth/New-30B-GGUF"])      # another packing of it is the same model
            race.put(t, "u/Late-30B-GGUF", state="gone")
            race.drop(t, "u/Late-30B-GGUF")
            self.assertNotIn("late-30b", race.had(t))

    def test_a_page_that_hangs_up_is_tried_again_and_never_lost(self):
        fresh = [{"repo": f"u/{n}-30B-GGUF", "made": "2026-12-20", "talked": 1, "downloads": 1, "base": "", "wished": False} for n in ("Good", "Late", "Dead")]
        tries = []

        def look(f, *a):
            tries.append(f["repo"])
            if "Dead" in f["repo"] or "Late" in f["repo"] and tries.count(f["repo"]) == 1:
                raise ValueError("Hugging Face did not answer")
            return {"repo": f["repo"], "quant": "Q4_K_M", "gb": 9, "why": "fits", "slow": False, "moe": False, "params": 3e10, "license": ""}
        with tempfile.TemporaryDirectory() as t, mock.patch.object(race_pick, "found", return_value=fresh), mock.patch.object(race_pick, "look_all", look), mock.patch.multiple(race_run, REST=0, BREATH=0, room=lambda: (12, 31), opt=lambda a, k: ""):
            (Path(t) / "config").mkdir()
            race.put(t, "u/Dead-30B-GGUF", quant="Q4_K_M")
            app = NS(base=Path(t), get_scan=lambda: {"models": []}, server=NS(status=lambda: {"state": "idle"}), settings=NS(load=lambda: {}))
            with mock.patch.object(race_marks, "of", lambda *a: {"marks": []}):
                race_run.look(app)
            self.assertIn("no benchmark numbers", race.rows(t)[-1]["chance"])
            self.assertEqual(sorted(r["repo"] for r in race.rows(t)), ["u/Dead-30B-GGUF", "u/Good-30B-GGUF", "u/Late-30B-GGUF"])
            self.assertIn("1 could not be looked at", race.store(t).load()["said"])

    def test_tiny_ones_only_when_he_names_them(self):
        info = {"facts": {"params": 1.7e9}, "quants": [{"quant": "Q6_K", "size": 1.4e9}]}
        with mock.patch.object(race_pick.hf, "repo_info", return_value=info):
            self.assertEqual(race_pick.look("x/Tiny-1.7B-GGUF", 12, 31, False, True)["quant"], "")
            self.assertEqual(race_pick.look("x/Tiny-1.7B-GGUF", 12, 31, False)["quant"], "Q6_K")


if __name__ == "__main__":
    unittest.main()
