"""core/code/faults.py: mistakes that show only when a line is reached. No false alarm is worth more than finding all."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import checks
from core.code import faults, tool


class Faults(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def put(self, **files):
        for name, text in files.items():
            f = self.root / name.replace("__in__", "__init__").replace("_S_", "/").replace("_D_", ".")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")

    def look(self):
        return [f"{f}:{n}: {w}" for f, n, w in faults.look(self.root)]

    def test_names_imports_and_calls(self):
        self.put(shop_S_store_D_py="LIMIT = 3\n\n\ndef load(path, *, deep=False):\n    return path\n\n\ndef save(path, text):\n    pass\n", shop_S___in___D_py="",
                 main_D_py="from shop import store\nfrom shop.store import load, gone\n\n\ndef go():\n    load('a', deep=True)\n    load()\n    store.save('a')\n    store.save('a', txt=1)\n    store.lod('a')\n    print(LIMT)\n")
        self.assertEqual(set(self.look()), {"main.py:2: shop/store.py has no 'gone'", "main.py:7: load (shop/store.py:4) needs path too", "main.py:8: save (shop/store.py:8) needs text too", "main.py:9: save (shop/store.py:8) has no argument 'txt'",
                                            "main.py:10: shop/store.py has no 'lod'", "main.py:11: the name 'LIMT' is not made anywhere"})

    def test_nothing_is_said_where_it_can_not_be_sure(self):
        self.put(logging_D_py="x = 1\n", a_D_py="import logging\nfrom b import *\n\n\ndef f():\n    logging.info(whatever)\n", b_D_py="def __getattr__(n):\n    return 1\n", c_D_py="import b\ntry:\n    from d import nothing\nexcept ImportError:\n    nothing = None\nb.anything()\n",
                 d_D_py="import e\n\n\ndef top(self):\n    return hasattr(e, 'maybe') and e.maybe\n\n\ndef g(e):\n    return e.other\n\n\nclass K:\n    def h(self) -> 'Later':\n        return [self for self in (1,)]\n", e_D_py="def one(*a, **k):\n    pass\n\n\none(1, 2, x=3)\n")
        self.assertEqual(self.look(), [])

    def test_a_web_page(self):
        self.put(js_S_a_D_js="import { one, two as zwei } from './b.js';\nimport Box from './b.js';\nimport { x } from './gone.js';\nimport { y } from 'react';\n", js_S_b_D_js="export const one = 1;\nexport { three as two2 };\n")
        self.assertEqual(self.look(), ["js/a.js:1: js/b.js does not export 'two'", "js/a.js:2: js/b.js has no default export", "js/a.js:3: there is no file './gone.js'"])

    def test_after_a_change_only_what_is_new(self):
        self.put(old_D_py="def f():\n    return nowhere\n", lib_D_py="def total(a):\n    return a\n", use_D_py="from lib import total\nprint(total(1))\n", pyproject_D_toml="")
        c = checks.Checker(self.root, SimpleNamespace(roots=[self.root], writable=lambda p: self.root / p))
        list(c.before("write_file", {"path": "lib.py"}))
        self.put(lib_D_py="def total_sum(a):\n    return a\n")
        c.after("write_file", {"path": "lib.py"})
        gen, said = c.finish(), ""
        while True:
            try:
                next(gen)
            except StopIteration as end:
                said = end.value
                break
        self.assertIn("use.py:1: lib.py has no 'total'", said)
        self.assertNotIn("nowhere", said)

    def test_the_tool(self):
        self.put(a_D_py="print(nope)\n", pyproject_D_toml="")
        access = SimpleNamespace(roots=[self.root], resolve=lambda p: self.root if str(p) == "." else (self.root / p).resolve())
        self.assertIn("a.py:1: the name 'nope'", tool.run(self.root, access, {"op": "check"}))


if __name__ == "__main__":
    unittest.main()
