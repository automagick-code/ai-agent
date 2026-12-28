"""Every name a function uses is there. On 12-27 three times a line that is rarely reached used a name nobody had made: main.py, "Get it" of a voice, closing the tabs at the end of a job. Python says so only when it gets there; this looks at all of them without running anything."""
import builtins
import dis
import importlib
import types
import unittest
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
SKIP = {"core.code.tracer"}                           # runs by itself, with arguments


def modules():
    import web.api  # noqa: F401  the pages hang together: this one first
    for f in sorted([*HOME.glob("core/**/*.py"), *HOME.glob("web/**/*.py")]):
        name = ".".join(f.relative_to(HOME).with_suffix("").parts).removesuffix(".__init__")
        if name not in SKIP:
            yield importlib.import_module(name), f


def codes(code):
    yield code
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            yield from codes(c)


class Names(unittest.TestCase):
    def test_every_name_is_there(self):
        wrong = []
        for mod, f in modules():
            there = vars(mod)
            for code in codes(compile(f.read_text(encoding="utf-8"), str(f), "exec")):
                before = None
                for op in dis.get_instructions(code):
                    if op.opname == "LOAD_GLOBAL" and op.argval not in there and not hasattr(builtins, op.argval):
                        wrong.append(f"{mod.__name__}:{code.co_firstlineno} {op.argval}")
                    if op.opname in ("LOAD_ATTR", "LOAD_METHOD") and before is not None and before.opname == "LOAD_GLOBAL" and isinstance(got := there.get(before.argval), types.ModuleType) and got.__name__.startswith(("core", "web")) and not hasattr(got, op.argval):
                        wrong.append(f"{mod.__name__}:{code.co_firstlineno} {before.argval}.{op.argval}")
                    before = op
        self.assertEqual(sorted(set(wrong)), [])

    def test_the_page_imports_what_is_there(self):
        import re
        out, there = [], {}
        files = list((HOME / "static" / "js").rglob("*.js"))
        for f in files:
            s = f.read_text(encoding="utf-8")
            names = set(re.findall(r"export (?:async )?(?:function\*?|const|let|class) ([\w$]+)", s))
            for part in re.findall(r"export \{([^}]+)\}", s):
                names |= {x.split(" as ")[-1].strip() for x in part.split(",")}
            for part in re.findall(r"export (?:const|let) (.+)", s):
                names |= set(re.findall(r", ([\w$]+) = ", part))
            there[f.resolve()] = names
        for f in files:
            for names, src in re.findall(r"import \{([^}]+)\} from \"([^\"]+)\"", f.read_text(encoding="utf-8")):
                have = there.get((f.parent / src).resolve())
                out += [f"{f.name}: {n} from {src}" for n in (x.split(" as ")[0].strip() for x in names.split(",")) if n and (have is None or n not in have)]
        self.assertEqual(out, [])

    def test_every_file_says_what_it_is_for(self):
        from tools import make_map
        silent = [line for line in make_map.make().splitlines() if line.startswith("- ") and line.endswith("`")]
        self.assertEqual(silent, [])


if __name__ == "__main__":
    unittest.main()
