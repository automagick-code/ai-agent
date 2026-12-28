"""static/js/listen.js: when is a piece of his talking over? A noise that goes on (a fan, the television) must not hold it open (12-27 19:12: he waited 10 to 15 seconds)."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "static" / "js"
CODE = """
globalThis.document = { querySelector: () => null, getElementById: () => null, addEventListener() {} }; globalThis.window = globalThis; globalThis.addEventListener ??= () => {}; globalThis.localStorage = { getItem: () => null };
const { Pieces } = await import(%s);
const RATE = 16000, run = (parts, vad) => { const got = []; let t = 0; const p = new Pieces((s) => got.push([+(t - s.length / RATE).toFixed(1), +t.toFixed(1)]), () => {}, 1.1, vad);
  for (const [secs, loud, talk] of parts) { if (vad) vad.now = talk; for (let i = 0; i < secs * 10; i++) { t += .1; p.take(Float32Array.from({ length: 1600 }, (_, k) => loud * Math.SQRT2 * Math.sin(k))); } } return got; };
const vad = () => ({ now: 0, step() { return this.now; } });
console.log(JSON.stringify({ fan: run([[2, .03, 0], [4, .1, 1], [20, .06, 0]], vad()), far: run([[2, .001, 0], [4, .1, 1], [20, .01, 1]], vad()), again: run([[1, 0, 0], [4, .1, 1], [.8, .06, 0], [4, .1, 1], [3, .06, 0]], vad()), plain: run([[2, .001, 0], [4, .1, 1], [5, .001, 0]], null), cough: run([[1, 0, 0], [.1, .3, 1], [3, 0, 0]], vad()) }));
"""


@unittest.skipUnless(shutil.which("node"), "node is not here")
class Listen(unittest.TestCase):
    def test_the_end_is_noticed(self):
        run = subprocess.run(["node", "--input-type=module", "-e", CODE % json.dumps((JS / "listen.js").as_uri())], capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        got = json.loads(run.stdout)
        for kind in ("fan", "far", "plain"):
            self.assertEqual(len(got[kind]), 1, kind)
            self.assertLess(got[kind][0][1], 7.5, kind)
        self.assertEqual(len(got["again"]), 1)
        self.assertEqual(got["cough"], [])


if __name__ == "__main__":
    unittest.main()
