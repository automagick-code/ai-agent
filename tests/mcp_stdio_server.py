"""python mcp_stdio_server.py [new | an old date] [garbage] [strict] [silent] [late] [child]"""
import json
import subprocess
import sys
import threading
import time

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # the portable Python on the PC (._pth) does not look next to the script
from mcp_logic import Logic

how = sys.argv[1:]
lock = threading.Lock()


def say(message, about=None):
    with lock:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


if "child" in how:                 # npx starts node: a program under the program
    print("child", subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], stdin=subprocess.DEVNULL).pid, file=sys.stderr, flush=True)
if "late" in how:
    time.sleep(1.5)
logic = Logic(how[0] if how else "new", say)
print("ready", file=sys.stderr, flush=True)
if "garbage" in how:
    print("Welcome to my server! {not json", flush=True)
for line in sys.stdin:
    message = json.loads(line)
    if "silent" in how or ("quiet" in how and message.get("method") == "server/discover"):
        continue
    if "strict" in how and not logic.greeted and message.get("method") != "initialize":
        print("Traceback: expected initialize", file=sys.stderr, flush=True)
        sys.exit(2)

    def work(message=message):
        answer = logic.answer(message)
        if "garbage" in how:
            with lock:
                print("debug: called", message.get("method"), flush=True)
        if answer:
            say(answer)
    threading.Thread(target=work, daemon=True).start()
