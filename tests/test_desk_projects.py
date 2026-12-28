"""Projects of other languages (core/desk_projects.py) and reading their code (core/code/parse_other.py)."""
import tempfile
import unittest
from pathlib import Path

from core import desk_build, desk_projects, desk_say
from core.code import index, parse_other

CS = """// Keeps the players.
namespace Game
{
    public class Player : Actor
    {
        public string Name { get; set; } = "a { b";      // { no brace
        /// <summary>Takes damage.</summary>
        public void Hit(int amount, bool hard = false)
        {
            if (hard) { amount *= 2; }
            hp = Clamp(hp - amount);
        }
        static int Clamp(int v) => v < 0 ? 0 : v;
    }
}
"""
C = """#include <stdio.h>

undefined4 FUN_00401000(int param_1,undefined4 *param_2)

{
  if ((param_1 == 0) && (param_2 != (undefined4 *)0x0)) {
    puts("a } b");
  }
  return FUN_00402000(param_1);
}
static int
FUN_00402000 (int a)
{
  return a;
}
"""
LUA = """local M = {}
function M.open(door)
  for i = 1, 3 do print(i) end
  return M.close(door)
end
function M:close() end
M.on = function(x) M.open(x) end
return M
"""


def defs(text, kind):
    return {d["q"]: (d["line"], d["end"], d["params"]) for d in parse_other.parse(text, kind)["defs"]}


class Projects(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def put(self, name, text=""):
        f = self.root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def test_reading(self):
        self.assertEqual(defs(CS, ".cs"), {"Game": (2, 15, []), "Game.Player": (4, 14, []), "Game.Player.Name": (6, 6, []), "Game.Player.Hit": (8, 12, ["amount", "hard"]), "Game.Player.Clamp": (13, 13, ["v"])})
        self.assertEqual(defs(C, ".c"), {"FUN_00401000": (3, 10, ["param_1", "param_2"]), "FUN_00402000": (11, 15, ["a"])})
        self.assertEqual(defs(LUA, ".lua"), {"M.open": (2, 5, ["door"]), "M.close": (6, 6, []), "M.on": (7, 7, ["x"])})
        self.assertEqual(defs("type S struct { n int }\nfunc (s *S) Run(addr string) error {\n\treturn nil\n}\n", ".go"), {"S": (1, 1, []), "S.Run": (2, 4, ["addr"])})
        self.assertEqual([d["doc"] for d in parse_other.parse(CS, ".cs")["defs"] if d["name"] == "Hit"], ["Takes damage."])
        for text in ("}}}{{{((", "class {", "function", "a(b(c{", "\"", "/*"):
            for kind in parse_other.BRACES | parse_other.ENDS:
                parse_other.parse(text, kind)         # broken code breaks nothing

    def test_who_calls_whom(self):
        self.put("a.c", C)
        self.put("p.cs", CS)
        self.put("m.lua", LUA)
        g = index.load(self.root / "base", self.root)
        links = {(x["from"], x["to"]) for rows in g.out.values() for x in rows}
        self.assertTrue({("a.c::FUN_00401000", "a.c::FUN_00402000"), ("p.cs::Game.Player.Hit", "p.cs::Game.Player.Clamp"), ("m.lua::M.open", "m.lua::M.close")} <= links, links)

    def test_how_it_is_built_and_tested(self):
        self.put("src/App/App.csproj")
        self.assertEqual(desk_build.build("build", "", [], self.root).words[:3], ["dotnet", "build", "src/App/App.csproj"])
        self.assertEqual(desk_build.build("tests", "", [], self.root).words[:2], ["dotnet", "test"])
        self.put("Makefile", "all: x\n\ntest: all\n\t./t\n")
        self.put("package.json", '{"scripts": {"build": "tsc"}}')
        self.assertEqual(desk_build.build("build", "", [], self.root).words, ["npm", "run", "build", "--silent"])
        empty = self.root / "e"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "Python needs no build"):
            desk_build.build("build", "", [], empty)
        (empty / "Makefile").write_text("test:\n\t./t\n")
        self.assertEqual(desk_build.build("tests", "", [], empty).words, ["make", "test"])

    def test_the_mistakes_of_a_compiler(self):
        self.put("Program.cs", "class A {\n  int x = \"a\";\n}\n")
        text = ("Program.cs(2,11): error CS0029: Cannot implicitly convert type 'string' to 'int' [/x/App.csproj]\n" * 2
                + "Program.cs(1,7): warning CS8981: The type name only contains lower-cased ascii [/x/App.csproj]\n    1 Warning(s)\n    1 Error(s)\n")
        self.assertEqual(desk_projects.mistakes(text, self.root), "1 error, 1 warnings (left out)\nProgram.cs:2: CS0029 Cannot implicitly convert type 'string' to 'int'\n    int x = \"a\";")
        for text, said in (("src/main.rs:1\nerror[E0308]: mismatched types\n  --> src/main.rs:4:9\n   |\n", "src/main.rs:4: E0308 mismatched types"), ("a.c: In function 'main':\na.c:3:5: error: expected ';' before 'return'\n", "a.c:3: expected ';'"),
                           ("Main.java:7: error: cannot find symbol\n", "Main.java:7: cannot find symbol"), ("# app\n./main.go:5:2: undefined: foo\n", "main.go:5: undefined: foo"), ("src/a.ts(3,5): error TS2322: Type 'string' is not assignable\n", "src/a.ts:3: TS2322 Type")):
            self.assertIn(said, desk_projects.mistakes(text))
        self.assertEqual(desk_projects.mistakes("All good\nserver: listening on 8080\n12:30: started"), "")
        self.assertIn("log.txt:3", desk_say.part("log.txt:3: error: this is only a log\nand more", False))      # no compiler: all of it is shown


if __name__ == "__main__":
    unittest.main()
