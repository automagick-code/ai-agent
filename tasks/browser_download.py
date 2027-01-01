"""Downloads, tried with a real browser and the real extension (extension/downloads.js). python -m tasks.browser_download PATH_OF_CHROMIUM. Started without playwright, because that takes all downloads for itself."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from core import agent_tools, bridge, browse, browse_gate, downloads, permissions
from core.app import App
from core.policy import NotRun
from tasks import browser_real as real
from tests.helpers import FAKE_PREFIX
from web.server import make_server

PAGE = """<title>Get it</title><h1>Files</h1><a href=/tool.zip>The tool</a> <a href=/data.csv download>The prices</a>
<button onclick="const a=document.createElement('a');a.href=window.URL.createObjectURL(new Blob(['made here']));a.download='made.txt';a.click()">Made by the page</button>"""
OWN = "<title>Mine</title><a id=a href=/tool.zip>x</a><script>setTimeout(() => a.click(), 45000)</script>"      # his own tab: it downloads by itself when the app has been quiet for a while
FILES = {"/tool.zip": b"PK" + b"x" * 5000, "/data.csv": b"a,b\n1,2\n"}


class Site(real.Site):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path not in FILES and path not in ("/get", "/own"):
            return super().do_GET()
        data = FILES.get(path) or (OWN if path == "/own" else PAGE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream" if path in FILES else "text/html")
        if path in FILES:
            self.send_header("Content-Disposition", f"attachment; filename={path[1:]}")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main() -> int:
    site, bad = real.ThreadingHTTPServer(("127.0.0.1", 0), Site), []
    threading.Thread(target=site.serve_forever, daemon=True).start()

    def check(what, ok, shown=""):
        print(("ok   " if ok else "BAD  ") + what, "" if ok else str(shown)[:900], flush=True)
        ok or bad.append(what)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = Path(tmp) / "ai-base"
        shutil.copytree(Path(__file__).resolve().parents[1] / "extension", base / "extension")
        app = App(base, launcher=lambda: (FAKE_PREFIX, None))
        app.settings.update(agent={"browser.on": True, "browser.download": "ask"})
        browse_gate.PLAIN = True
        srv = make_server(app)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        folder, profile = Path(tmp) / "his downloads", Path(tmp) / "profile"
        folder.mkdir()
        (profile / "Default").mkdir(parents=True)
        (profile / "Default" / "Preferences").write_text(json.dumps({"download": {"default_directory": str(folder), "prompt_for_download": False, "directory_upgrade": True}}))
        chrome = subprocess.Popen([sys.argv[1], "--headless=new", "--no-sandbox", "--no-first-run", "--disable-features=InsecureDownloadWarnings", "--unsafely-treat-insecure-origin-as-secure=http://good.test", f"--user-data-dir={profile}", f"--disable-extensions-except={base / 'extension'}", f"--load-extension={base / 'extension'}",
                                   f"--host-resolver-rules=MAP good.test:80 127.0.0.1:{site.server_address[1]}", "http://good.test/own"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        begun, end = time.time(), time.time() + 20
        try:
            while not bridge.there() and time.time() < end:
                time.sleep(.2)
            access = permissions.Access(app, "c1")

            def do(op, **a):
                box, args = {}, {"op": op, **a}

                def work():
                    try:
                        box["card"] = agent_tools.gate(access, "browser", args)
                        box["said"] = browse.run(access, args)
                    except (ValueError, NotRun) as exc:
                        box["said"] = f"{type(exc).__name__}: {exc}"
                work()
                return box.get("card") or {}, box["said"]
            number = lambda said, name: int(re.search(r"\[(\d+) [\w ]+ \"" + name, said)[1])      # noqa: E731
            _c, s = do("open", url="http://good.test/get")
            check("the page", "Files" in s, s)
            _c, got = do("click", number=number(s, "The tool"))
            check("the file waits, and it is told", "A DOWNLOAD WAITS: tool.zip" in got and "5 KB" in got, got)
            check("nothing lies there yet", not downloads.rows(base))
            card, said = do("download", text="It is the tool that was asked for.")
            check("he is asked, with where and why", "download tool.zip from good.test" in card.get("summary", "") and card.get("reason", "").startswith("It is the tool"), card)
            row = (downloads.rows(base) or [{}])[0]
            check("it lies in the project with its story", "WORKED" in said and Path(row.get("path", "x")).read_bytes() == FILES["/tool.zip"] if row.get("path") else False, said)
            check("where from", row.get("url") == "http://good.test/tool.zip" and row.get("page") == "http://good.test/get", row)
            _c, got = do("click", number=number(s, "Made by the page"))
            check("a file the page makes itself", "A DOWNLOAD WAITS: made.txt" in got, got)
            _c, said = do("download", text="The list the page made for us.")
            check("it comes too", "WORKED" in said and "It is data" in said, said)
            check("nothing is left in his own folder", not [f for f in folder.rglob("*") if f.is_file()], list(folder.rglob("*")))
            while time.time() < begun + 55 and not (folder / "tool.zip").is_file():
                time.sleep(.5)
            check("his own download is left alone", (folder / "tool.zip").is_file() and len(downloads.rows(base)) == 2, list(folder.rglob("*")))
        finally:
            chrome.kill()
    print("ALL RIGHT" if not bad else f"{len(bad)} wrong: {bad}")
    return len(bad)


if __name__ == "__main__":
    sys.exit(main())
