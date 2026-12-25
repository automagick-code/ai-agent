"""What shells, Python, unittest, pytest and Node really print, for tests/test_desk_run.py: (name, right answer, command, output, knows the project)."""
from core.desk_sort import COMMAND, MISSING, NOT_ALLOWED, PROGRAM, UNSURE

PS1 = r"C:\Users\bob\AppData\Local\Temp\local-agent-commands\ab12cd34ef56\command.ps1"
LIB = r"C:\Users\bob\AppData\Local\Programs\Python\Python312\Lib"


def unknown(word, line=None):
    return (f"exit code 1 [powershell]\n{word} : The term '{word}' is not recognized as the name of a cmdlet, function, script file, or operable \nprogram. Check the spelling of the name, or if a path was included, verify that the path is correct and try again.\n"
            f"At {PS1}:5 char:1\n+ {line or word}\n+ ~~~~~~~\n    + CategoryInfo          : ObjectNotFound: ({word}:String) [], CommandNotFoundException\n    + FullyQualifiedErrorId : CommandNotFoundException\n ")


def parser(text, line, id_="UnexpectedToken", file=PS1):
    return f"exit code 1 [powershell]\nAt {file}:5 char:17\n+ {line}\n+                 ~~\n{text}\n    + CategoryInfo          : ParserError: (:) [], ParentContainsErrorRecordException\n    + FullyQualifiedErrorId : {id_}\n "


def failed(name, kind, body, ran=3):
    return f"exit code 1 [powershell]\n..{kind[0]}\n{'=' * 70}\n{kind}: {name}\n{'-' * 70}\n{body}\n\n{'-' * 70}\nRan {ran} tests in 0.004s\n\nFAILED ({'failures' if kind == 'FAIL' else 'errors'}=1)"


def loader(module, tail, own=""):
    return failed(f"{module} (unittest.loader._FailedTest.{module})", "ERROR", f"ImportError: Failed to import test module: {module}\nTraceback (most recent call last):\n  File \"{LIB}\\unittest\\loader.py\", line 396, in _find_test_path\n    module = self._get_module_from_name(name)\n{own}{tail}", 1)


TRACE = "exit code 1 [powershell]\nTraceback (most recent call last):\n"
SAMPLES = [
    # ---------- the command was wrong
    ("bash && for", COMMAND, "for f in *.py; do python $f; done", parser("Missing opening '(' after keyword 'for'.", "for f in *.py; do python $f; done", "MissingOpenParenthesisAfterKeyword"), 0),
    ("&& in PS5", COMMAND, "cd tests && python x.py", parser("The token '&&' is not a valid statement separator in this version.", "cd tests && python x.py", "InvalidEndOfLine"), 0),
    ("heredoc", COMMAND, "python - <<'EOF'\nprint(1)\nEOF", parser("Missing file specification after redirection operator.\nThe '<' operator is reserved for future use.", "python - <<'EOF'", "MissingFileSpecification"), 0),
    ("quotes open", COMMAND, "python main.py add \"Tom", parser("The string is missing the terminator: \".", "python main.py add \"Tom", "TerminatorExpectedAtEndOfString"), 0),
    ("quoted exe without &", COMMAND, "\"C:\\my tools\\a.exe\" --all", parser("Unexpected token '--all' in expression or statement.", "\"C:\\my tools\\a.exe\" --all"), 0),
    ("export", COMMAND, "export A=1; python main.py", unknown("export"), 0),
    ("grep", COMMAND, "grep -rn total office", unknown("grep"), 0),
    ("python3", COMMAND, "python3 main.py", unknown("python3"), 0),
    ("pytest by name", COMMAND, "pytest -q", unknown("pytest"), 0),
    ("a typo", COMMAND, "pyhton main.py", unknown("pyhton"), 0),
    ("the file alone", COMMAND, "main.py invoice 1", unknown("main.py"), 1),
    ("cmd not recognized", COMMAND, "ls -la && touch x", "exit code 1 [cmd]\n'ls' is not recognized as an internal or external command,\noperable program or batch file.", 0),
    ("ls -la in PS", COMMAND, "ls -la", f"exit code 1 [powershell]\nGet-ChildItem : A parameter cannot be found that matches parameter name 'la'.\nAt {PS1}:5 char:4\n+ ls -la\n+    ~~~\n    + CategoryInfo          : InvalidArgument: (:) [Get-ChildItem], ParameterBindingException\n    + FullyQualifiedErrorId : NamedParameterNotFound,Microsoft.PowerShell.Commands.GetChildItemCommand", 0),
    ("cat a wrong path", COMMAND, "cat docs/README.md", f"exit code 1 [powershell]\ncat : Cannot find path 'C:\\work\\docs\\README.md' because it does not exist.\nAt {PS1}:5 char:1\n+ cat docs/README.md\n+ ~~~~\n    + CategoryInfo          : ObjectNotFound: (C:\\work\\docs\\README.md:String) [Get-Content], ItemNotFoundException\n    + FullyQualifiedErrorId : PathNotFound,Microsoft.PowerShell.Commands.GetContentCommand", 0),
    ("cd nowhere, then a traceback", COMMAND, "cd app; python main.py", f"exit code 1 [powershell]\ncd : Cannot find path 'C:\\work\\app' because it does not exist.\nAt {PS1}:5 char:1\n+ cd app; python main.py\n+ ~~~~\n    + CategoryInfo          : ObjectNotFound: (C:\\work\\app:String) [Set-Location], ItemNotFoundException\n    + FullyQualifiedErrorId : PathNotFound,Microsoft.PowerShell.Commands.SetLocationCommand\n \nTraceback (most recent call last):\n  File \"C:\\work\\main.py\", line 3, in <module>\n    x = 1 / 0\nZeroDivisionError: division by zero", 0),
    ("can't open file", COMMAND, "python mian.py", "exit code 2 [powershell]\nC:\\ai\\python\\python.exe: can't open file 'C:\\\\work\\\\mian.py': [Errno 2] No such file or directory", 1),
    ("-m main.py", COMMAND, "python -m main.py", "exit code 1 [powershell]\nC:\\ai\\python\\python.exe: Error while finding module specification for 'main.py' (ModuleNotFoundError: __path__ attribute not found on 'main' while trying to find 'main.py'). Try using 'main' instead of 'main.py' as the module name.", 1),
    ("start directory", COMMAND, "python -m unittest discover -s test", TRACE + f"  File \"<frozen runpy>\", line 198, in _run_module_as_main\n  File \"{LIB}\\unittest\\__main__.py\", line 18, in <module>\n    main(module=None)\n  File \"{LIB}\\unittest\\loader.py\", line 306, in discover\n    raise ImportError('Start directory is not importable: %r' % start_dir)\nImportError: Start directory is not importable: 'test'", 1),
    ("no tests ran", COMMAND, "python -m unittest", "exit code 5 [powershell]\n\n----------------------------------------------------------------------\nRan 0 tests in 0.000s\n\nNO TESTS RAN", 1),
    ("pytest: no such file", COMMAND, "python -m pytest -q test_x.py", "exit code 4 [powershell]\nERROR: file or directory not found: test_x.py\n\nno tests ran in 0.00s", 1),
    ("a test named wrong", COMMAND, "python -m unittest tests.test_ship", failed("test_ship (unittest.loader._FailedTest.test_ship)", "ERROR", "AttributeError: module 'tests' has no attribute 'test_ship'", 1), 1),
    ("a test module from the wrong folder", COMMAND, "python -m unittest test_shipping", loader("test_shipping", "ModuleNotFoundError: No module named 'test_shipping'"), 1),
    ("a test file started alone", COMMAND, "python tests/test_shipping.py", TRACE + "  File \"{root}/tests/test_shipping.py\", line 2, in <module>\n    from office import shipping\nModuleNotFoundError: No module named 'office'", 1),
    ("a script in a sub-folder", COMMAND, "python scripts/report.py", TRACE + "  File \"{root}/scripts/report.py\", line 1, in <module>\n    from office import shipping\nModuleNotFoundError: No module named 'office'", 1),
    ("pytest by its name", COMMAND, "pytest -q tests", "exit code 2 [powershell]\n=================================== ERRORS ====================================\n___________________ ERROR collecting tests/test_shipping.py ____________________\nImportError while importing test module '{root}/tests/test_shipping.py'.\nTraceback:\ntests/test_shipping.py:2: in <module>\n    from office import shipping\nE   ModuleNotFoundError: No module named 'office'\n=========================== short test summary info ===========================\nERROR tests/test_shipping.py\n!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!\n1 error in 0.12s", 1),
    ("relative import", COMMAND, "python office/report.py", TRACE + "  File \"{root}/office/report.py\", line 1, in <module>\n    from . import shipping\nImportError: attempted relative import with no known parent package", 1),
    ("quotes lost in -c", COMMAND, "python -c \"print(\"hi there\")\"", "exit code 1 [powershell]\n  File \"<string>\", line 1\n    print(hi there)\n          ^^^^^^^^\nSyntaxError: invalid syntax. Perhaps you forgot a comma?", 1),
    ("a word lost its quotes in -c", COMMAND, "python -c \"print(\"hi\")\"", TRACE + "  File \"<string>\", line 1, in <module>\nNameError: name 'hi' is not defined", 1),
    ("argparse: needed", COMMAND, "python main.py invoice", "exit code 2 [powershell]\nusage: main.py invoice [-h] number\nmain.py invoice: error: the following arguments are required: number", 1),
    ("a tool's switch", COMMAND, "pip list --formt json", "exit code 2 [powershell]\n\nUsage:   \n  pip list [options]\n\nno such option: --formt", 1),
    ("started in the wrong folder", COMMAND, "cd scripts; python ../main.py low", TRACE + "  File \"{root}/main.py\", line 9, in <module>\n    data = json.load(open('data.json'))\nFileNotFoundError: [Errno 2] No such file or directory: 'data.json'", 1),
    ("a file of the command in another folder", COMMAND, "python main.py import orders.csv", TRACE + "  File \"{root}/main.py\", line 12, in <module>\n    rows = open(sys.argv[2]).read()\nFileNotFoundError: [Errno 2] No such file or directory: 'orders.csv'", 1),
    ("node: no such file", COMMAND, "node sever.js", "exit code 1 [powershell]\nnode:internal/modules/cjs/loader:1143\n  throw err;\n  ^\n\nError: Cannot find module 'C:\\work\\sever.js'\n    at Module._resolveFilename (node:internal/modules/cjs/loader:1140:15)\n    at node:internal/main/run_main_module:23:47 {\n  code: 'MODULE_NOT_FOUND',\n  requireStack: []\n}", 0),
    ("npm: missing script", COMMAND, "npm run tset", "exit code 1 [powershell]\nnpm ERR! Missing script: \"tset\"\nnpm ERR! \nnpm ERR! To see a list of scripts, run:\nnpm ERR!   npm run", 0),
    ("npm: wrong folder", COMMAND, "npm test", "exit code 1 [powershell]\nnpm ERR! code ENOENT\nnpm ERR! syscall open\nnpm ERR! path C:\\work\\package.json\nnpm ERR! enoent ENOENT: no such file or directory, open 'C:\\work\\package.json'", 0),
    ("sh: not found", COMMAND, "source venv/bin/activate", "exit code 127\n/bin/sh: 1: source: not found", 0),
    ("python on a file that is none", COMMAND, "python data.json", "exit code 1 [powershell]\n  File \"{root}/data.json\", line 1\n    {\"a\": 01}\n          ^\nSyntaxError: leading zeros in decimal integer literals are not permitted", 1),
    ("tests ok, then a wrong word", COMMAND, "python -m unittest discover -s tests; touch x", "exit code 1 [powershell]\n...\n----------------------------------------------------------------------\nRan 3 tests in 0.001s\n\nOK\n" + unknown("touch").split("\n", 1)[1], 1),
    # ---------- the program or its tests fail
    ("an assert fails", PROGRAM, "python -m unittest discover -s tests", failed("test_cost (test_shipping.T.test_cost)", "FAIL", "Traceback (most recent call last):\n  File \"{root}/tests/test_shipping.py\", line 6, in test_cost\n    self.assertEqual(shipping.cost(1), 3.9)\nAssertionError: 6.9 != 3.9"), 1),
    ("an assert that speaks of a cmdlet", PROGRAM, "python -m unittest discover -s tests", failed("test_msg (test_shell.T.test_msg)", "FAIL", "Traceback (most recent call last):\n  File \"C:\\work\\tests\\test_shell.py\", line 6, in test_msg\nAssertionError: \"The term 'grep' is not recognized as the name of a cmdlet\" != 'ok'"), 0),
    ("an assert that speaks of usage", PROGRAM, "python -m unittest", failed("test_help (test_cli.T.test_help)", "FAIL", "Traceback (most recent call last):\n  File \"C:\\work\\tests\\test_cli.py\", line 9, in test_help\nAssertionError: 'usage: main.py [-h]\\nmain.py: error: the following arguments are required: x' != ''"), 0),
    ("a test ends with an error", PROGRAM, "python -m unittest discover -s tests", failed("test_low (test_stock.T.test_low)", "ERROR", "Traceback (most recent call last):\n  File \"C:\\work\\tests\\test_stock.py\", line 8, in test_low\n    stock.low()\n  File \"C:\\work\\office\\stock.py\", line 4, in low\n    return data['stok']\nKeyError: 'stok'"), 0),
    ("the test can not import a name that is not written yet", PROGRAM, "python -m unittest discover -s tests", loader("test_shipping", "ImportError: cannot import name 'refund' from 'office.shipping' ({root}/office/shipping.py)", "  File \"{root}/tests/test_shipping.py\", line 2, in <module>\n    from office.shipping import refund\n"), 1),
    ("the test wants a module that is not written yet", PROGRAM, "python -m unittest discover -s tests", loader("test_refunds", "ModuleNotFoundError: No module named 'office.refunds'", "  File \"{root}/tests/test_refunds.py\", line 1, in <module>\n    from office import refunds\n"), 1),
    ("a SyntaxError in the program", PROGRAM, "python -m unittest discover -s tests", loader("test_shipping", "SyntaxError: expected ':'", "  File \"{root}/tests/test_shipping.py\", line 2, in <module>\n    from office import shipping\n  File \"{root}/office/shipping.py\", line 3\n    def cost(kg)\n                ^\n"), 1),
    ("a crash", PROGRAM, "python main.py birthdays", TRACE + "  File \"C:\\work\\main.py\", line 20, in <module>\n    staff.birthdays()\n  File \"C:\\work\\office\\staff.py\", line 7, in birthdays\n    return sorted(x['born'])\nTypeError: string indices must be integers, not 'str'", 0),
    ("a crash in PowerShell's frame", PROGRAM, "python main.py birthdays 2>&1", f"exit code 1 [powershell]\npython : Traceback (most recent call last):\nAt {PS1}:5 char:1\n+ python main.py birthdays 2>&1\n+ ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\n    + CategoryInfo          : NotSpecified: (Traceback (most recent call last)::String) [], RemoteException\n    + FullyQualifiedErrorId : NativeCommandError\n \n  File \"C:\\work\\main.py\", line 20, in <module>\n    staff.birthdays()\nKeyError: 'born'", 0),
    ("SyntaxError in the program", PROGRAM, "python main.py", "exit code 1 [powershell]\n  File \"C:\\work\\main.py\", line 3\n    if x\n        ^\nSyntaxError: expected ':'", 0),
    ("a file the program should make first", PROGRAM, "python main.py report", TRACE + "  File \"{root}/main.py\", line 9, in <module>\n    open('cache.json')\nFileNotFoundError: [Errno 2] No such file or directory: 'cache.json'", 1),
    ("the program calls grep", PROGRAM, "python main.py search x", "exit code 1 [powershell]\n'grep' is not recognized as an internal or external command,\noperable program or batch file.", 0),
    ("the program starts a script that is not there", PROGRAM, "python main.py all", "exit code 2 [powershell]\nC:\\ai\\python\\python.exe: can't open file 'C:\\\\work\\\\step2.py': [Errno 2] No such file or directory", 0),
    ("the program's own words", PROGRAM, "python main.py show 9", "exit code 1 [powershell]\nerror: there is no order 9", 0),
    ("own words that sound like a shell", PROGRAM, "python shell.py run foo", "exit code 1 [powershell]\nmyshell> unknown command foo", 0),
    ("it says nothing", PROGRAM, "python main.py", "exit code 1 [powershell]\n", 0),
    ("a mistake in the project's ps1", PROGRAM, ".\\build.ps1", parser("Missing closing '}' in statement block or type definition.", "function x {", "MissingEndCurlyBrace", "C:\\work\\build.ps1"), 0),
    ("the project's ps1 looks for a file", PROGRAM, ".\\build.ps1", "exit code 1 [powershell]\nGet-Content : Cannot find path 'C:\\work\\v.txt' because it does not exist.\nAt C:\\work\\build.ps1:3 char:6\n+ $v = Get-Content v.txt\n+      ~~~~~~~\n    + CategoryInfo          : ObjectNotFound: (C:\\work\\v.txt:String) [Get-Content], ItemNotFoundException\n    + FullyQualifiedErrorId : PathNotFound,Microsoft.PowerShell.Commands.GetContentCommand", 0),
    ("pytest: failed", PROGRAM, "python -m pytest -q", "exit code 1 [powershell]\nF.\n=================================== FAILURES ===================================\n___________________________________ test_a ____________________________________\n\n    def test_a():\n>       assert open('nope.txt')\nE       FileNotFoundError: [Errno 2] No such file or directory: 'nope.txt'\n\ntests/test_a.py:3: FileNotFoundError\n1 failed, 1 passed in 0.02s", 0),
    ("node: assertion", PROGRAM, "node --test", "exit code 1 [powershell]\nTAP version 13\nnot ok 1 - adds\n  error: 'Expected values to be strictly equal'\n# tests 1\n# pass 0\n# fail 1", 0),
    ("node: a crash", PROGRAM, "node app.js", "exit code 1 [powershell]\nC:\\work\\app.js:3\nx.y.z\n    ^\n\nTypeError: Cannot read properties of undefined (reading 'z')\n    at Object.<anonymous> (C:\\work\\app.js:3:5)", 0),
    ("node: its own module", PROGRAM, "node app.js", "exit code 1 [powershell]\nError: Cannot find module './lib/util'\nRequire stack:\n- C:\\work\\app.js\n    at Module._resolveFilename (node:internal/modules/cjs/loader:1140:15) {\n  requireStack: [ 'C:\\\\work\\\\app.js' ]\n}", 0),
    ("it never ends", PROGRAM, "python main.py", "Stopped after 60 seconds. Do not run programs that wait forever.\nMenu:\n1 add\n2 list\n", 0),
    ("waits for typing", PROGRAM, "python main.py", TRACE + "  File \"C:\\work\\main.py\", line 4, in <module>\n    x = input('name: ')\nEOFError: EOF when reading a line", 0),
    ("an own check in -c", PROGRAM, "python -c \"from office import shipping; assert shipping.cost(1) == 3.9\"", TRACE + "  File \"<string>\", line 1, in <module>\nAssertionError", 1),
    ("a crash under -c", PROGRAM, "python -c \"from office import shipping; shipping.cost('a')\"", TRACE + "  File \"<string>\", line 1, in <module>\n  File \"{root}/office/shipping.py\", line 2, in cost\n    return kg * rate\nNameError: name 'rate' is not defined", 1),
    ("tsc", PROGRAM, "npx tsc", "exit code 2 [powershell]\nsrc/app.ts(3,7): error TS2322: Type 'string' is not assignable to type 'number'.", 0),
    ("one test fails, one lacks a package", PROGRAM, "python -m unittest", failed("test_a (t.T.test_a)", "FAIL", "Traceback (most recent call last):\n  File \"C:\\work\\t.py\", line 6, in test_a\nAssertionError: 1 != 2") + "\n", 0),
    # ---------- missing here
    ("a package", MISSING, "python main.py", TRACE + "  File \"{root}/main.py\", line 1, in <module>\n    import requests\nModuleNotFoundError: No module named 'requests'", 1),
    ("a package, in a test", MISSING, "python -m unittest discover -s tests", loader("test_x", "ModuleNotFoundError: No module named 'numpy'", "  File \"{root}/tests/test_x.py\", line 1, in <module>\n    import numpy as np\n"), 1),
    ("pytest is not here", MISSING, "python -m pytest -q", "exit code 1 [powershell]\nC:\\ai\\python\\python.exe: No module named pytest", 1),
    ("ffmpeg", MISSING, "ffmpeg -i a.mp4 b.mp3", unknown("ffmpeg"), 0),
    ("git in cmd", MISSING, "git status && git log", "exit code 1 [cmd]\n'git' is not recognized as an internal or external command,\noperable program or batch file.", 0),
    ("node package", MISSING, "node app.js", "exit code 1 [powershell]\nError: Cannot find module 'express'\nRequire stack:\n- C:\\work\\app.js\n  code: 'MODULE_NOT_FOUND',\n  requireStack: [ 'C:\\\\work\\\\app.js' ]", 0),
    # ---------- not allowed
    ("the gate", NOT_ALLOWED, "pip install x", "NOT RUN: Installs packages. The user has switched this off on the Tools page.", 0),
    ("access denied", NOT_ALLOWED, "Get-Content C:\\secret.txt", f"exit code 1 [powershell]\nGet-Content : Access to the path 'C:\\secret.txt' is denied.\nAt {PS1}:5 char:1\n+ Get-Content C:\\secret.txt\n+ ~~~~~\n    + CategoryInfo          : PermissionDenied: (C:\\secret.txt:String) [Get-Content], UnauthorizedAccessException\n    + FullyQualifiedErrorId : GetContentReaderUnauthorizedAccessError,Microsoft.PowerShell.Commands.GetContentCommand", 0),
    # ---------- the app can not know
    ("a subcommand it does not have", UNSURE, "python main.py customers", "exit code 2 [powershell]\nusage: main.py [-h] {invoice,birthdays,low}\nmain.py: error: argument cmd: invalid choice: 'customers' (choose from 'invoice', 'birthdays', 'low')", 1),
    ("a module nobody knows, project unknown", UNSURE, "python main.py", TRACE + "  File \"C:\\work\\main.py\", line 1, in <module>\n    import helpers\nModuleNotFoundError: No module named 'helpers'", 0),
    ("words nobody knows", UNSURE, "frobnicate --all", "exit code 3 [powershell]\nqux", 0),
]
