"""Something newer than his models (core/model_news.py, web/model_watch.py, web/model_renew.py), with a pretend Hugging Face: the same file made again is found, tried beside the old one, used or thrown away; his old file stays until he deletes it."""
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import hf, model_news, model_roles, race, race_marks, race_pick, scanner, timers, turns
from core.store import JsonStore
from web import api, api_model_news, api_speed, idle_tests, model_renew, model_watch, race_run

KEY, REPO = "u/Muse4-30B-GGUF::Q4_K_M", "u/Muse4-30B-GGUF"
sha = lambda b: hashlib.sha256(b).hexdigest()      # noqa: E731
ROLE = {"id": "r", "name": "R", "tests": [("chat", str(n)) for n in range(8)], "counts": "right", "about": ""}


class Page:
    def __init__(self, data):
        self.data = io.BytesIO(data if isinstance(data, bytes) else json.dumps(data).encode())

    def read(self, *a):
        return self.data.read(*a)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class News(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base, self.root = Path(tmp.name), Path(tmp.name) / "models"
        self.old = self.root / "models--u--Muse4-30B-GGUF" / "snapshots" / "oldsha" / "Muse4-30B-Q4_K_M.gguf"
        self.old.parent.mkdir(parents=True)
        self.old.write_bytes(b"old!" * 50)
        os.utime(self.old, (1e9, 1e9))
        self.new, self.readme, self.lists, self.asked = b"new!" * 50, "Hello there\n\n**Dec 28 update:** please re-download, the chat template was fixed.\nNothing else here", [], []
        self.st = {"state": "idle", "key": ""}
        self.app = NS(base=self.base, models_dir=lambda: self.root, get_scan=lambda refresh=False: scanner.scan(self.root), invalidate_scan=lambda: None, settings=JsonStore(self.base / "config" / "settings.json", {"starred": KEY, "agent": {}}),
                      server=NS(status=lambda: dict(self.st), stop=lambda: self.st.update(state="idle", key="")), downloader=NS(status={"state": "idle"}, start=self.download, cancel=lambda: None, wait=lambda s: None))
        self.app.find_quant = lambda k: next(((m, q) for m in self.app.get_scan()["models"] for q in m["quants"] if q["key"] == k), None)
        self.told, self.marks = [], []
        for p in (mock.patch.object(hf, "_open", self.open), mock.patch.object(hf, "readme", lambda r: self.readme), mock.patch.object(model_roles, "_file", lambda: self.base / "results.jsonl"), mock.patch.object(model_roles, "roles", lambda b: [ROLE]),
                  mock.patch.object(race_run, "room", lambda: (12, 31)), mock.patch.object(race_run, "speeds", lambda a: {}), mock.patch.object(model_renew, "FREE", 0), mock.patch.object(model_watch, "BREATH", 0), mock.patch.object(turns, "line", lambda: []),
                  mock.patch.object(api, "api_copy_values", mock.Mock()), mock.patch.object(timers, "tell", lambda *a, **k: self.told.append(a[2])), mock.patch.object(model_watch.updates, "say", lambda a, t, **k: self.told.append(t)),
                  mock.patch.object(api_speed, "tuner", lambda a: NS(table=NS(sessions=lambda q="": []))), mock.patch.object(race_marks, "of", lambda *a: {"marks": []})):
            p.start()
            self.addCleanup(p.stop)

    def open(self, url, headers=None):
        self.asked.append(url)
        if "/tree/main" in url:
            return Page([{"path": self.old.name, "lastCommit": {"title": "Better imatrix", "date": "2026-12-28T10:00:00Z"}}])
        if "/api/models?" in url:
            return Page(self.lists)
        return Page({"sha": "newsha123456", "siblings": [{"rfilename": self.old.name, "size": len(self.new), "lfs": {"sha256": sha(self.new), "size": len(self.new)}}, {"rfilename": "README.md", "size": 5}]})

    def download(self, models, repo, quant, folder=None):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / self.old.name).write_bytes(self.new)
        self.app.downloader.status = {"state": "done", "repo": repo}

    def rows(self):
        return model_news.store(self.base).load()["rows"]

    def did(self, key, right):
        for t in range(8):
            model_roles.instead(f"{key}", [*[r for r in model_roles.results() if r["model"] == key], {"at": 1, "label": key, "test": f"chat {t}", "right": right, "of": 10, "minutes": 2, "wrong_yes": 0}])

    def post(self, **body):
        return api_model_news.post(self.app, {"body": body})

    def test_a_new_file_is_found_by_its_fingerprint(self):
        model_watch.look(self.app)
        r = self.rows()[KEY]
        self.assertEqual((r["state"], r["date"], r["title"], r["quant"]), ("found", "2026-12-28", "Better imatrix", "Q4_K_M"))
        self.assertIn("re-download", r["said"][0])
        self.assertEqual(len(self.told), 1)
        model_watch.look(self.app)
        self.assertEqual(len(self.told), 1)           # said once
        self.assertIsNone(model_renew.step(self.app, lambda a: []))      # "tell me": nothing is fetched
        self.post(no=KEY)
        model_watch.look(self.app)
        self.assertEqual(self.rows(), {})

    def test_the_same_file_is_nothing_new_and_hashed_once(self):
        self.new = self.old.read_bytes()
        model_watch.look(self.app)
        self.assertEqual(self.rows(), {})
        there = model_news.there(REPO)
        with mock.patch.object(model_news, "there", lambda r: there), mock.patch.object(model_news.hashlib, "sha256", side_effect=AssertionError("again")):
            model_watch.look(self.app)

    def test_no_answer_is_no_news(self):
        with mock.patch.object(model_news, "there", side_effect=ValueError("Hugging Face did not answer")):
            model_watch.look(self.app)
        self.assertEqual(self.rows(), {})
        self.assertIn("did not answer", model_news.store(self.base).load()["said"])

    def trial(self, old, new):
        model_watch.look(self.app)
        self.did(KEY, old)
        self.post(get=KEY)
        self.assertTrue(race_run.on(self.app))
        self.assertIn("gets the new file", model_renew.step(self.app, idle_tests.missing))
        self.assertEqual(model_renew.step(self.app, idle_tests.missing), "it is here")
        here = self.rows()[KEY]["trial"]
        self.assertTrue(here.startswith("local/"))
        self.assertEqual({k for k, _p, _n in idle_tests.missing(self.app)}, {here})
        self.assertEqual(model_renew.step(self.app, idle_tests.missing), "")      # go on with the tests
        self.did(here, new)
        self.st.update(state="ready", key=here)
        self.assertEqual(model_renew.step(self.app, idle_tests.missing), "unloads it")
        return model_renew.step(self.app, idle_tests.missing)

    def test_as_good_is_used_and_the_old_one_stays(self):
        with mock.patch.object(api_model_news.idle_tests.model_roles, "roles", lambda b: [ROLE]), mock.patch("web.api_bench.parts", lambda: {"chat": {"names": [str(n) for n in range(8)]}}):
            self.assertEqual(self.trial(8, 9), "it is used now")
        self.assertEqual(Path(self.app.find_quant(KEY)[1]["path"]).read_bytes(), self.new)
        self.assertTrue(self.old.is_file())
        self.assertEqual([m["id"] for m in self.app.get_scan()["models"]], [REPO])
        self.assertEqual({r["right"] for r in model_roles.results() if r["model"] == KEY}, {9})
        row = api_model_news.get(self.app, {})["rows"][0]
        self.assertEqual((row["state"], row["old"]), ("in", True))
        self.post(back=KEY)
        self.assertEqual(self.app.find_quant(KEY)[1]["path"], str(self.old))
        self.assertEqual({r["right"] for r in model_roles.results() if r["model"] == KEY}, {8})
        model_watch.look(self.app)
        self.assertEqual(self.rows()[KEY]["state"], "in")      # not offered again
        self.post(delete_old=KEY)                     # what is not used goes, his own stays
        self.assertTrue(self.old.is_file())
        self.assertEqual(len(list(self.root.rglob("*.gguf"))), 1)

    def test_worse_goes_and_his_file_was_never_touched(self):
        with mock.patch("web.api_bench.parts", lambda: {"chat": {"names": [str(n) for n in range(8)]}}):
            self.assertEqual(self.trial(9, 5), "it goes again")
        self.assertEqual([p for p in self.root.rglob("*.gguf")], [self.old])
        self.assertIn("50% right instead of 90%", self.rows()[KEY]["text"])
        self.assertIsNone(model_renew.step(self.app, idle_tests.missing))

    def test_only_the_folder_of_the_trial_is_ever_deleted(self):
        for folder in (str(self.old.parent), str(self.root), str(self.root / model_renew.FOLDER), ""):
            model_renew._clear(self.app, {"folder": folder})
        self.assertTrue(self.old.is_file())

    def test_a_newer_version_of_the_family(self):
        self.new = self.old.read_bytes()
        m = lambda id_, day: {"id": id_, "createdAt": f"2026-12-{day}", "tags": []}      # noqa: E731
        self.lists = [m("unsloth/Muse5-30B-GGUF", 20), m("unsloth/Muse5-300B-GGUF", 22), m("unsloth/Muse3-30B-GGUF", 27), m("unsloth/Muses9-30B-GGUF", 27), m("nobody/Muse6-30B-GGUF", 27)]
        look = lambda f, *a: {"repo": f["repo"], "quant": "" if "300B" in f["repo"] else "Q4", "gb": 9, "why": "fits", "slow": False, "moe": False, "params": 3e10, "license": ""}      # noqa: E731
        with mock.patch.object(race_pick, "look_all", look):
            model_watch.look(self.app)
            r = race.rows(self.base)
            self.assertEqual([(x["repo"], x["follows"], bool(x.get("go"))) for x in r], [("unsloth/Muse5-30B-GGUF", KEY, False)])
            self.app.settings.update(agent={"race.newer": "switch"})
            race.drop(self.base, "unsloth/Muse5-30B-GGUF")
            model_watch.look(self.app)
            self.assertTrue(race.rows(self.base)[0]["go"])

    def test_the_star_moves_only_when_he_set_it_so(self):
        same = {"better": [], "worse": [], "same": [{"role": "R"}], "left": [], "faster": 0, "keep": False}
        for how, star in (("tell", KEY), ("switch", "n::Q4")):
            self.app.settings.update(starred=KEY, agent={"race.newer": how})
            race.put(self.base, "n/New", state="testing", key="n::Q4", follows=KEY)
            with mock.patch.object(race, "compare", lambda *a: dict(same)):
                self.assertEqual(race_run.judge(self.app, race.now(self.base)), "it stays")
            self.assertEqual(self.app.settings.load()["starred"], star)

    def test_off_and_the_clock(self):
        with mock.patch.object(model_watch, "look_soon") as soon, mock.patch.object(model_watch.updates, "store", lambda a: NS(load=lambda: {"first": 1})):
            self.app.settings.update(agent={"race.newer": "off"})
            model_watch.tick(self.app)
            soon.assert_not_called()
            self.app.settings.update(agent={})
            model_watch.tick(self.app)
            soon.assert_called_once()


if __name__ == "__main__":
    unittest.main()
