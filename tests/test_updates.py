"""Updates: fetched while everything goes on, used from the next start of the app, his settings fitted to it, and a way back. With a pretend release service and pretend programs."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import engine, flagcheck, gpu, llama_builds, updates, updates_flags, updates_switch, voice
from core.app import App
from tests import fake_release as fake
from tests.helpers import make_gguf
from web import api, api_updates

REPO, KEY = "ggml-org/llama.cpp", "org/Demo-35B-GGUF::Q4_K_M"
ZIP = "llama-{}-bin-win-cuda-12.4-x64.zip"
real_unpack = llama_builds._unpack


def unpack(zip_path, to):
    real_unpack(zip_path, to)
    for p in Path(to).rglob("*"):                     # a zip made here does not say that a file is a program
        p.chmod(0o755)


@unittest.skipIf(os.name == "nt", "the pretend programs are shell scripts")
class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.stuff = self.root / "stuff"
        self.stuff.mkdir()
        (self.stuff / "card.json").write_text(json.dumps({"idle": 700, "total": 12288, "used": 700}))
        make_gguf(self.root / "Models" / "hub" / "models--org--Demo-35B-GGUF" / "snapshots" / "abc" / "Demo-35B-Q4_K_M.gguf", arch="qwen35moe", experts=64, ctx=262144)
        self.old = self.build("llama.cpp", "b13000", "official")
        self.site = fake.Site()
        for target, name, to in ((llama_builds, "_get", self.site), (llama_builds, "_unpack", unpack), (llama_builds, "PAUSE", 0), (gpu, "total_mib", lambda: 12288)):
            p = mock.patch.object(target, name, to)
            p.start()
            self.addCleanup(p.stop)
        engine._seen.clear()
        self.app = App(self.root)
        own = mock.patch("web.api_updates.own_look")      # the app itself: tests/test_symphony.py
        own.start()
        self.addCleanup(own.stop)
        self.addCleanup(self.app.server.stop)
        self.app.settings.update(models_dir=str(self.root / "Models"), starred=KEY)
        self.set(first=1.0)                           # the updates are not new on this PC

    def build(self, folder, tag, source, **more):
        f = self.root / "runtime" / folder
        f.mkdir(parents=True)
        (f / "llama-server").write_text(fake.server(tag, self.stuff, **more))
        (f / "llama-server").chmod(0o755)
        (f / "build.json").write_text(json.dumps({"tag": tag, "source": source, "date": "2026-12-01"}))
        return str(f / "llama-server")

    def release(self, tag, **more):
        self.site.put(REPO, tag, {ZIP.format(tag): fake.zipped({"llama-server": fake.server(tag, self.stuff, **more)})})

    def set(self, **values):
        updates.store(self.app).update(**values)

    def d(self):
        return updates.store(self.app).load()

    def said(self):
        return [n["text"] for n in self.d()["news"]]

    def fetched(self):
        """What came down, without the questions to the release pages."""
        return [u for u in self.site.asked if "api.github" not in u]

    def day(self):
        """A day later the clock looks once."""
        self.set(looked=0, later={})
        api_updates.tick(self.app)

    def start(self):
        """The app starts again."""
        self.app.server.stop()
        api_updates.first(self.app)
        return self.until("ready", "error")

    def until(self, *states):
        end = time.time() + 30
        while self.app.server.status()["state"] not in states and time.time() < end:
            time.sleep(.05)
        return self.app.server.status()

    def folders(self):
        return sorted(p.name for p in (self.root / "runtime").iterdir())

    def kept(self):
        self.assertTrue(updates.same(self.app.server_path(), self.old))
        self.assertEqual(self.folders(), ["llama.cpp"])

    def row(self, id_="official"):
        return next(p for p in api_updates.status(self.app, {})["parts"] if p["id"] == id_)


class Good(Base):
    def test_fetched_beside_and_used_from_the_next_start(self):
        api.load(self.app, {"body": {"quant": KEY}})
        before = self.until("ready")
        self.release("b13100")
        self.day()
        self.assertEqual((self.app.server.status()["pid"], self.app.server.status()["state"]), (before["pid"], "ready"))      # his model runs on
        self.kept_old = Path(self.old).read_text()
        self.assertTrue(updates.same(self.app.server_path(), self.old))
        self.assertEqual((self.row()["ready"], self.said()), ("b13100", []))
        self.assertIn("b13100", self.start()["exe"])
        self.assertEqual(self.said(), ["llama.cpp (official) was updated from b13000 to b13100."])
        self.assertEqual(Path(self.old).read_text(), self.kept_old)
        api_updates.tick(self.app)
        self.assertIsNone(self.d()["watch"])          # it started, so it is trusted
        self.assertEqual((self.row()["now"], self.row()["back"]), ("b13100", "b13000"))
        self.assertIn("Back to b13000", api_updates.post(self.app, {"body": {"back": "official"}})["said"])
        self.assertEqual(self.app.settings.load()["server_path"], "")      # as it was before
        self.day()
        self.assertTrue(updates.same(self.start()["exe"], self.old))       # not taken again by itself

    def test_once_a_day_and_not_in_the_first_day(self):
        self.release("b13100")
        self.set(first=0)
        api_updates.tick(self.app), api_updates.tick(self.app)
        self.assertEqual(self.site.asked, [])
        api_updates.post(self.app, {"body": {"check": True}})      # his click works at once
        self.assertTrue(self.row()["open"])
        self.assertEqual(self.fetched(), [])
        self.set(first=time.time() - 90000)
        api_updates.tick(self.app)
        self.assertEqual(self.row()["ready"], "b13100")
        n = len(self.site.asked)
        api_updates.tick(self.app)
        self.assertEqual(len(self.site.asked), n)

    def test_only_the_newest_is_used_and_the_unused_ones_go(self):
        mine = self.build("llama.cpp-official-b12000", "b12000", "official")
        for tag in ("b13100", "b13200"):
            self.release(tag)
            self.day()
        api_updates.fetch(self.app, "official")
        self.assertEqual(self.folders(), ["llama.cpp", "llama.cpp-official-b12000", "llama.cpp-official-b13100", "llama.cpp-official-b13200"])      # the newest and the one before stay (12-27)
        self.start()
        self.release("b13300")
        self.day()
        self.start()
        self.assertEqual(self.folders(), ["llama.cpp", "llama.cpp-official-b12000", "llama.cpp-official-b13200", "llama.cpp-official-b13300"])
        self.release("b13400")
        self.day()
        self.start()
        self.assertEqual(self.folders(), ["llama.cpp", "llama.cpp-official-b12000", "llama.cpp-official-b13300", "llama.cpp-official-b13400"])
        self.assertTrue(Path(mine).is_file())         # it did not come from here

    def test_the_switch(self):
        self.release("b13100")
        api_updates.post(self.app, {"body": {"alone": {"id": "official", "on": False}}})
        self.day()
        self.assertEqual(self.fetched(), [])
        self.assertTrue(self.d()["news"][-1]["get"])
        api_updates.post(self.app, {"body": {"get": "official"}})
        end = time.time() + 20
        while not self.row()["ready"] and time.time() < end:
            time.sleep(.05)
        self.assertIn("b13100", self.start()["exe"])

    def test_the_one_his_model_uses_moves_and_the_other_is_only_told(self):
        own = self.build("llama.cpp-unsloth-b13000-mix-a", "b13000-mix-a", "unsloth")
        engine.keep(self.app, KEY, own)
        self.release("b13100")
        self.site.put("unslothai/llama.cpp", "b13000-mix-b", {"app-b13000-mix-b-windows-x64-cuda12-newer.zip": fake.zipped({"llama-server": fake.server("b13000-mix-b", self.stuff)})})
        self.day()
        self.assertEqual([("unsloth" in u) for u in self.fetched()], [True])
        self.assertIn("(official) b13100 is out", self.said()[-1])
        self.assertIn("mix-b", self.start()["exe"])
        self.assertTrue(updates.same(self.app.server_path(), self.old))      # the other models keep theirs
        updates_switch.go_back(self.app, "unsloth")
        self.assertEqual(updates.pins(self.app)[KEY], own)


class Settings(Base):
    def after(self, **more):
        self.release("b13100", **more)
        self.day()
        self.start()
        return self.app.model_config._data()

    def test_a_renamed_flag_is_changed_a_gone_one_taken_out_and_all_comes_back(self):
        mc = self.app.model_config
        mc.set_value("custom", KEY, "--flash-attn on --cache-ram 558 --chat-template-file 'C:\\my files\\t.jinja'")
        mc.set_value("app", "ctx_size", 32768)
        before = json.dumps(mc._data(), sort_keys=True)
        # another name for one (its short name stays, as llama.cpp does it), the other is gone
        now = self.after(names=("--flash-attn", "--flash-attention"), without="--cache-ram")
        self.assertEqual(now["custom"][KEY].split(" --chat")[0], "-fa on")
        self.assertIn("'C:\\my files\\t.jinja'" if "'" in now["custom"][KEY] else '"C:\\my files\\t.jinja"', now["custom"][KEY])
        self.assertEqual(now["app"]["ctx_size"], 32768)
        self.assertIn("Renamed in your settings: --flash-attn is now -fa. No longer there, so taken out of your settings: --cache-ram 558.", self.said()[-1])
        self.assertEqual(self.app.server.status()["state"], "ready")
        updates_switch.go_back(self.app, "official")
        self.assertEqual(json.dumps(mc._data(), sort_keys=True), before)

    def test_a_setting_of_the_page_moves_into_the_box(self):
        entry = next(e for e in api.ALL_CATALOG if e["flag"] == "--ctx-size")
        self.app.model_config._save({"app": {}, "quants": {KEY: {entry["id"]: 32768}}, "custom": {}})
        old = flagcheck.parse(fake.HELP.read_text(encoding="utf-8"))
        new = flagcheck.parse(fake.HELP.read_text(encoding="utf-8").replace("--ctx-size", "--context"))
        data, other, gone = updates_flags.change(old, new, api.ALL_CATALOG, self.app.model_config._data(), lambda key: True)
        self.assertEqual((data["quants"][KEY], data["custom"][KEY], other, gone), ({}, "-c 32768", ["--ctx-size is now -c"], []))

    def test_what_he_changed_since_stays_when_he_goes_back(self):
        mc = self.app.model_config
        mc.set_value("custom", KEY, "--cache-ram 558")
        self.after(without="--cache-ram")
        mc.set_value("app", "ctx_size", 16384)
        mc.set_value("custom", KEY, "--flash-attn off")
        updates_switch.go_back(self.app, "official")
        self.assertEqual((mc.get_value("app", "ctx_size"), mc.get_value("custom", KEY)), (16384, "--flash-attn off"))

    def test_a_flag_that_was_wrong_before_is_left_alone(self):
        self.app.model_config.set_value("custom", "other::Q4", "--no-such-flag 1")
        self.assertEqual(self.after()["custom"]["other::Q4"], "--no-such-flag 1")

    def test_a_model_with_the_other_version_keeps_its_settings(self):
        mc = self.app.model_config
        engine.keep(self.app, "other::Q4", self.build("llama.cpp-unsloth-b13000-mix-a", "b13000-mix-a", "unsloth"))
        mc.set_value("custom", "other::Q4", "--cache-ram 5")
        mc.set_value("custom", KEY, "--cache-ram 5")
        now = self.after(without="--cache-ram")
        self.assertEqual((now["custom"].get(KEY), now["custom"]["other::Q4"]), (None, "--cache-ram 5"))

    def test_a_name_for_all_models_that_the_other_version_does_not_know(self):
        old = flagcheck.parse(fake.HELP.read_text(encoding="utf-8"))
        new = {k: v for k, v in old.items() if k != "--flash-attn"}
        other = {k: v for k, v in old.items() if k != "-fa"}
        data = {"custom": {"_all": "--flash-attn on"}}
        self.assertEqual(updates_flags.change(old, new, [], data, lambda key: True)[0]["custom"]["_all"], "-fa on")
        with self.assertRaises(ValueError):
            updates_flags.change(old, new, [], data, lambda key: True, [other])

    def test_a_name_from_the_help_or_the_list(self):
        def spec(*names, removed="", takes=1):
            s = {"names": list(names), "takes": takes, "choices": [], "multi": False, "words": [], "numeric": False, "whole": False, "removed": removed}
            return {n: s for n in names}
        old = {**spec("--draft-one"), **spec("--mlock", takes=0), **spec("--lost")}
        new = {**spec("--draft-one", removed="use --draft-two instead"), **spec("--draft-two"), **spec("--load-mode")}
        self.assertEqual(updates_flags.adapt(old, new, ["--draft-one", "3", "--mlock", "--lost", "x"]),
                         (["--draft-two", "3", "--load-mode", "mlock"], ["--draft-one is now --draft-two", "--mlock is now --load-mode mlock"], ["--lost x"]))


class Bad(Base):
    def refused(self, *words, again=False):
        self.day()
        self.kept()
        for w in words:
            self.assertIn(w, self.said()[-1])
        n = len(self.fetched())
        self.day()
        self.assertEqual(len(self.fetched()) > n, again)      # the same one is not fetched again, unless it was not its fault

    def test_it_does_not_start(self):
        self.release("b13100", dead=True)
        self.refused("does not start", "You keep b13000")

    def test_it_lacks_what_the_app_needs(self):
        self.release("b13100", without="--mmproj")
        self.refused("the app itself needs --mmproj")

    def test_it_does_not_see_the_graphics_card(self):
        self.release("b13100")
        with mock.patch.object(engine, "sees_card", lambda exe: updates.same(exe, self.old)):
            self.refused("graphics card")

    def test_the_wrong_checksum(self):
        self.release("b13100")
        self.site.wrong = True
        self.refused("fingerprint")

    def test_half_a_download(self):
        self.release("b13100")
        self.site.half = True
        self.refused("only in part", "tomorrow", again=True)
        self.site.half = False
        self.day()
        self.assertEqual(self.row()["ready"], "b13100")

    def test_no_room(self):
        self.release("b13100")
        with mock.patch.object(llama_builds.shutil, "disk_usage", lambda p: mock.Mock(free=10)):
            self.refused("Not enough room")

    def test_no_net(self):
        self.site.down = True
        self.refused()
        self.assertEqual(self.said(), [])             # no line every day, only on the App page
        self.assertIn("could not be reached", self.row()["error"])

    def test_an_older_one_is_never_taken(self):
        self.release("b12999")
        self.refused()
        now = {"tag": "b9-mix-a", "at": "2026-12-25"}
        self.assertFalse(updates.newer({"tag": "b9-mix-b", "at": "2026-12-25T23:00:00Z"}, now))
        self.assertTrue(updates.newer({"tag": "b9-mix-b", "at": "2026-12-26T01:00:00Z"}, now))

    def test_his_model_does_not_start_with_it(self):
        self.app.model_config.set_value("custom", KEY, "--cache-ram 558")
        self.release("b13100", crash=True, without="--cache-ram")
        self.day()
        self.assertEqual(self.start()["state"], "error")
        api_updates.tick(self.app)
        self.assertTrue(updates.same(self.until("ready")["exe"], self.old))
        self.assertEqual(self.app.model_config.get_value("custom", KEY), "--cache-ram 558")
        self.assertIn("went back to b13000, with your old settings", self.said()[-1])
        self.day()
        self.assertEqual(self.row()["ready"], "")

    def test_a_fault_at_the_start_and_his_model_comes(self):
        self.release("b13100")
        self.day()
        with mock.patch.object(updates_switch, "_use", side_effect=RuntimeError("a fault")), self.assertLogs("web"):
            self.assertTrue(updates.same(self.start()["exe"], self.old))
        self.assertIn("a fault", self.said()[-1])
        self.kept()


class Microphone(Base):
    def setUp(self):
        super().setUp()
        top = voice.home(self.app.base) / "program"
        top.mkdir(parents=True)
        (top / "whisper-cli").write_text(fake.whisper())
        (top / "whisper-cli").chmod(0o755)
        (top / "from.json").write_text('{"tag": "b4938", "page": ""}')

    def new(self, **more):
        self.site.put("ggml-org/whisper.cpp", "b5907", {voice.PROGRAM: fake.zipped({"Release/whisper-cli": fake.whisper(**more)})})
        self.site.put("ggml-org/whisper.cpp", "v1.9.6", {})      # as at the real place: the newest one has no files

    def test_beside_the_old_one_and_back(self):
        self.new()
        self.day()
        self.assertEqual(voice.folder(self.app.base).name, "program")
        self.start()
        self.assertEqual(voice.folder(self.app.base).name, "program-b5907")
        self.assertTrue((voice.home(self.app.base) / "program" / "whisper-cli").is_file())
        updates_switch.go_back(self.app, "whisper")
        self.assertEqual(voice.folder(self.app.base).name, "program")

    def test_one_without_a_flag_the_app_needs(self):
        self.new(flags="-m -f -np -l -t")
        self.day()
        self.assertIn("the app needs -nt", self.said()[-1])
        self.assertFalse((voice.home(self.app.base) / "program-b5907").exists())

    def test_the_first_download_finds_the_release_that_has_the_file(self):
        self.new()
        self.assertEqual(voice.newest(self.site)["tag"], "b5907")


if __name__ == "__main__":
    unittest.main()
