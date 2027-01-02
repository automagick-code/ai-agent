"""The workshop uses the llama.cpp and the model settings of his own copy, and the folder of the versions can be chosen (his word, 01-01 20:30 to 20:42)."""
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import engine, llama_builds, llama_keep, llama_same, updates, updates_switch, voice
from core.app import App
from tests.test_updates import KEY, Base
from web import api_llama


class Same(Base):
    def setUp(self):
        super().setUp()
        self.place = tempfile.TemporaryDirectory()
        self.addCleanup(self.place.cleanup)
        for p in (mock.patch.dict(os.environ, {"LOCALAPPDATA": self.place.name}), mock.patch.dict(llama_same._now, {"on": True, "text": ""})):
            p.start()
            self.addCleanup(p.stop)
        self.shop_root = Path(self.place.name) / "shop"
        (self.shop_root / "config").mkdir(parents=True)
        (self.shop_root / "config" / "copy.json").write_text('{"workshop": true}')
        self.shop = App(self.shop_root)

    def folder(self, path, app=None):
        return api_llama.folder(app or self.app, {"body": {"path": str(path)}})["text"]

    def test_the_workshop_follows(self):
        self.assertEqual((llama_same.follows(self.shop_root), self.shop.server_path()), ({}, ""))
        self.app.model_config.set_value("custom", KEY, "--threads 4")
        llama_same.tell(self.app)
        self.assertEqual(Path(self.shop.server_path()).resolve(), Path(self.app.server_path()).resolve())
        self.assertEqual(self.shop.model_config.get_value("custom", KEY), "--threads 4")
        self.assertEqual(llama_builds.home(self.shop_root).resolve(), llama_builds.home(self.root).resolve())
        self.assertEqual(voice.home(self.shop_root), self.shop_root / "runtime" / "voice")      # its own things stay
        new = self.build("llama.cpp-official-b13500", "b13500", "official")                       # he changes something: it goes along
        self.app.settings.update(server_path=new)
        self.app.model_config.set_value("custom", KEY, "--threads 8")
        llama_same.tell(self.app)
        self.assertEqual((Path(self.shop.server_path()).resolve(), self.shop.model_config.get_value("custom", KEY)), (Path(new).resolve(), "--threads 8"))

    def test_the_workshop_never_changes_his(self):
        for tag in ("b12000", "b12100", "b12200"):
            exe = self.build(f"llama.cpp-official-{tag}", tag, "official")
            (Path(exe).parent / "build.json").write_text(json.dumps({"tag": tag, "source": "official", "page": "https://github.com/x", "date": "2026-12-01"}))
        half = self.root / "runtime" / ".new-b13900"                                                # he is downloading one
        half.mkdir()
        llama_same.tell(self.app)
        before, was = self.folders(), self.app.model_config._data()
        self.assertTrue(llama_keep.old(self.app))
        self.assertEqual(llama_keep.old(self.shop), [])
        updates_switch.at_start(self.shop, [])
        self.assertEqual([p["id"] for p in updates.parts(self.shop) if p["id"] in llama_builds.SOURCES], [])
        for call, body in ((api_llama.get, {"source": "official"}), (api_llama.use, {"exe": self.app.server_path()})):
            with self.assertRaises(ValueError):
                call(self.shop, {"body": body})
        with self.assertRaises(ValueError):
            self.shop.model_config.set_value("custom", KEY, "--threads 99")
        self.assertTrue(half.is_dir())
        self.assertEqual((self.folders(), self.app.model_config._data()), (before, was))

    def test_what_is_saved_already_is_no_change(self):
        self.app.model_config.set_value("custom", KEY, "--threads 4")
        llama_same.tell(self.app)
        self.shop.model_config.set_value("custom", KEY, "--threads 4")      # loading a model says its own text again

    def test_a_choice_in_the_workshop_counts(self):
        llama_same.tell(self.app)
        other = Path(self.place.name) / "other"
        other.mkdir()
        self.folder(other, self.shop)
        self.assertEqual((llama_same.follows(self.shop_root), llama_builds.home(self.shop_root)), ({}, other))
        self.assertIn("Symphony", self.folder("", self.shop))
        self.assertTrue(llama_same.follows(self.shop_root))
        self.folder(other, self.shop)
        self.folder(llama_builds.home(self.root), self.shop)                 # his folder itself: that is following, too
        self.assertTrue(llama_same.follows(self.shop_root))

    def test_his_program_is_gone(self):
        llama_same.tell(self.app)
        Path(self.app.server_path()).unlink()
        self.assertEqual(llama_same.follows(self.shop_root), {})

    def test_his_copy_never_follows(self):
        llama_same.tell(self.shop)
        self.assertFalse(llama_same._file().exists())
        llama_same.tell(self.app)
        self.assertEqual(llama_same.follows(self.root), {})

    def test_another_folder(self):
        engine.keep(self.app, KEY, self.app.server_path())
        was, other = Path(self.app.server_path()), Path(self.place.name) / "other"
        other.mkdir()
        self.assertIn("No version", self.folder(other))
        self.assertEqual(Path(self.app.server_path()), was)                  # nothing is lost
        import shutil
        shutil.copytree(was.parent, other / was.parent.name)
        self.folder(other / was.parent.name)                                  # he clicked the version itself
        now = other / was.parent.name / was.name
        self.assertEqual((llama_builds.home(self.root), Path(self.app.server_path())), (other, now))
        self.assertEqual(self.app.model_config.get_value(engine.SCOPE, KEY), str(now))
        self.assertTrue(was.is_file())
        self.assertEqual(api_llama.status(self.app, {})["folder"], str(other))
        self.folder("")
        self.assertEqual(llama_builds.home(self.root), self.root / "runtime")
        self.assertEqual(Path(self.app.server_path()), was)
        for bad in ("C:/not/there", "relative"):
            with self.assertRaises(ValueError):
                self.folder(bad)
