"""The roadmap on the page (static/js/roadmap.js, roadmap_card.js): folded when empty, the states, what a click sends. Runs the page's own files in Node with a small stand-in for the browser."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

STATIC = Path(__file__).parent.parent / "static"
NODE = shutil.which("node")
BROWSER = """
class El { constructor(tag) { this.tag = tag; this.nodeType = 1; this.kids = []; this.at = {}; this.on = {}; this.className = ""; this.dataset = {}; this.value = "";
    this.classList = { toggle: (c, on) => { const all = this.className.split(" ").filter((x) => x && x !== c); this.className = [...all, ...(on ? [c] : [])].join(" "); } }; }
  setAttribute(k, v) { this.at[k] = v; } addEventListener(k, f) { this.on[k] = f; } append(...x) { this.kids.push(...x); } replaceChildren(...x) { this.kids = x; } contains() { return false; } focus() {} remove() { this.gone = true; } showModal() { this.shown = true; }
  get text() { return this.kids.map((k) => k.nodeType === 1 ? k.text : k.words ?? k).join(""); }
  all(f) { return this.kids.filter((k) => k.nodeType === 1).flatMap((k) => [...(f(k) ? [k] : []), ...k.all(f)]); }
  querySelector(s) { return this.all((k) => s[0] === "." ? k.className.split(" ").includes(s.slice(1)) : k.tag === s)[0] || null; }
  html() { return `<${this.tag} class="${this.className}">${this.kids.map((k) => k.nodeType === 1 ? k.html() : k.words ?? k).join("")}</${this.tag}>`; } }
const store = {}, el = new El("div"), body = new El("body"), sent = [], begun = [], opened = [];
globalThis.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
globalThis.document = { querySelector: () => null, getElementById: () => el, createElement: (t) => new El(t), createTextNode: (words) => ({ nodeType: 3, words }), body, activeElement: null };
let answer = { roadmap: { on: false, items: [] } }, ok = true;
globalThis.fetch = async (path, opt) => { sent.push([path, JSON.parse(opt.body)]); return { ok, json: async () => ok ? answer : { error: "no" } }; };
const R = await import("./roadmap.js");
R.init({ open: (id) => { opened.push(id); return id === "c1"; }, begin: async (p, text) => { begun.push([p, text]); } });
const button = (where, text) => where.all((k) => k.tag === "button" && k.text.includes(text))[0], press = async (b) => { b.on.click(); await new Promise((r) => setTimeout(r, 5)); };
const rows = () => el.all((k) => k.className.startsWith("road-row")).map((k) => k.text);
"""


def item(id_, name, state="idea", **more):
    return {"id": id_, "name": name, "state": state, "words": [f"I want {name}"], "notes": [], "plan": None, "chat": "", "ended": False, **more}


ITEMS = [item(1, "Login", "working", plan={"chat": "c1", "done": 2, "total": 5, "open": True, "next": "the form"}), item(2, "Calendar"), item(3, "Backups", "done"), item(4, "Chat", "working", ended=True, plan={"chat": "c3", "done": 4, "total": 4, "open": False, "next": ""})]


@unittest.skipUnless(NODE, "Node is not on this PC")
class Page(unittest.TestCase):
    def js(self, code, items=()):
        with tempfile.TemporaryDirectory() as tmp:
            for f in (STATIC / "js").glob("*.js"):
                shutil.copy(f, tmp)
            Path(tmp, "package.json").write_text('{"type": "module"}')
            Path(tmp, "try.js").write_text(f"{BROWSER}const items = {json.dumps(list(items))};\nR.show('c9', 7, {{ on: false, items }});\nconst out = await (async () => {{ {code} }})();\nconsole.log(JSON.stringify(out ?? null));", encoding="utf-8")
            got = subprocess.run([NODE, "try.js"], cwd=tmp, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_empty_it_is_folded_and_without_a_project_it_is_not_there(self):
        text, lists, hidden = self.js("const a = [el.text, el.all((k) => k.className === 'road-list').length]; R.show('c8', null, null); return [...a, el.className];")
        self.assertEqual((text, lists, hidden), ("Roadmapempty▸", 0, "hidden"))

    def test_the_list_with_its_states(self):
        rows, head = self.js("return [rows(), el.text];", ITEMS)
        self.assertEqual(rows, ["●Login2/5", "○Calendaridea", "●Chatdone?"])
        self.assertIn("3 open", head)
        self.assertIn("1 done or dropped", head)

    def test_a_click_begins_an_item_or_goes_to_its_chat(self):
        got = self.js("""for (const [n, b] of [["Calendar", "Work on this"], ["Login", "Go to its chat"], ["Chat", "It is done"]]) { await press(button(el, n)); await press(button(body.kids.at(-1), b)); }
            return [begun, opened, sent];""", ITEMS)
        self.assertEqual(got, [[[7, 'Let\'s do "Calendar" from the roadmap']], ["c1"], [["/api/roadmap", {"chat": "c9", "item": 4, "do": "state", "state": "done"}]]])

    def test_what_he_typed_stays_when_saving_fails(self):
        value, text = self.js("""await press(button(el, "Add an idea")); const t = el.querySelector("textarea"); t.value = "a shop"; t.on.input(); ok = false; await press(button(el, "Add"));
            return [el.querySelector("textarea").value, el.text];""", ITEMS)
        self.assertEqual(value, "a shop")
        self.assertIn("no", text)


if __name__ == "__main__":
    unittest.main()
