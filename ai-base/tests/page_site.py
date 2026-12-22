"""A stand-in for huggingface.co and the Unsloth docs, for the Model hub's live page and the page reader. MADE UP, not copies: they only have the
features real pages have (content made by a script, a settings table that is a picture, folded parts, tabs, long page, links, download, pop-up).

python -m tests.page_site <empty folder>   runs the whole app against it (needs a Chromium in LOCAL_AGENT_BROWSER, and openssl)."""
from __future__ import annotations

import socket
import ssl
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).parent / "pages" / "site"
REPO = "unsloth/Qwen3.5-35B-A3B-GGUF"
STYLE = """<meta charset=utf-8><style>body{margin:0;font:16px/1.55 'Source Sans Pro',Arial,sans-serif;background:#0b0f19;color:#d1d5db}header{display:flex;gap:24px;align-items:center;padding:14px 28px;border-bottom:1px solid #1f2937}
header b{font-size:19px;color:#fff}header input{flex:0 1 380px;background:#111827;border:1px solid #374151;border-radius:8px;color:#fff;padding:7px 12px;font:inherit}a{color:#93c5fd}main{display:grid;grid-template-columns:minmax(0,1fr) 270px;gap:40px;padding:28px;max-width:1240px}
.prose h1{font-size:30px;color:#fff}.prose h2{color:#fff;border-bottom:1px solid #1f2937;padding-bottom:6px;margin-top:34px}pre{background:#111827;padding:14px;border-radius:8px;overflow:auto;position:relative}code{font:14px Consolas,monospace;color:#e5e7eb}
table{border-collapse:collapse}td,th{border:1px solid #374151;padding:6px 14px;text-align:left}img{max-width:100%}aside{background:#111827;border-radius:10px;padding:16px;height:fit-content}pre button{position:absolute;right:8px;top:8px}</style>"""
TOP = f"""<header><b>\U0001f917 Hugging Face</b><input placeholder="Search models, datasets, users..." aria-label=Search><nav><a href=/models>Models</a> &nbsp; <a href=/login>Log In</a></nav></header>"""

CARD = f"""<!doctype html><title>{REPO} \u00b7 Hugging Face</title>{STYLE}{TOP}<main><section class=model-card-content><div class="prose hf-sanitized" id=card><p>Loading\u2026</p></div></section>
<aside><b>Model tree</b><p>Base model<br><a href=/Qwen/Qwen3.5-35B-A3B>Qwen/Qwen3.5-35B-A3B</a></p><p>Downloads last month<br><b>412,908</b></p></aside></main>
<script>setTimeout(() => {{ card.innerHTML = `<p><a href="https://unsloth.ai"><img src="/img/logo.png" alt="unsloth logo" width=160></a> <img src="https://img.shields.io/badge/x.png" alt=badge></p>
<h1>Qwen3.5-35B-A3B GGUF</h1><p>See <a href="https://docs.unsloth.ai/models/qwen3.5-how-to-run" target=_blank>our guide: how to run Qwen3.5</a> for everything about running it. Learn <a href="https://docs.unsloth.ai/get-started/install">how to install Unsloth</a>.</p>
<h2>Best practices</h2><table><thead><tr><th>Mode</th><th>temperature</th><th>top_p</th><th>top_k</th><th>presence_penalty</th></tr></thead><tbody>
<tr><td>Thinking, coding</td><td>0.6</td><td>0.95</td><td>20</td><td>0.0</td></tr><tr><td>Non-thinking</td><td>0.7</td><td>0.8</td><td>20</td><td>1.5</td></tr></tbody></table>
<h2>Speculative decoding (MTP)</h2><p>The MTP head is included in these files, so no separate draft model is needed. Recommended values for each card:</p>
<p><img loading=lazy src="/img/mtp_table.png" alt="MTP settings by GPU" width=760></p>
<pre><code>./llama-server -hf {REPO}:UD-Q4_K_XL \\\\
    --spec-type draft-mtp --draft-max 3 \\\\
    --cache-type-k q8_0 --cache-type-v q8_0</code><button id=cp>Copy</button></pre>
<details><summary>Long context</summary><p>For long documents use <code>--ctx-size 131072</code> together with <code>--n-cpu-moe 30</code>.</p></details>
<h2>Files for other programs</h2><p><a href="/{REPO}/resolve/main/model.gguf" download>Download model.gguf</a> \u00b7 <a href="http://127.0.0.1:8765/">a link to this computer</a></p>
${{"<h2>More about the model</h2><p>Qwen3.5 is a mixture of experts model. This part only makes the page long, as real ones are.</p>".repeat(12)}}`;
cp.onclick = () => navigator.clipboard.writeText("llama-server --spec-type draft-mtp"); }}, 400);</script>"""

GUIDE = f"""<!doctype html><title>Qwen3.5 - How to Run | Unsloth Documentation</title>{STYLE}<header><b>\U0001f9a5 Unsloth Docs</b></header><main><article><div class=prose><h1>Qwen3.5: How to Run</h1>
<h2>MTP in llama.cpp</h2><div role=tablist><button role=tab id=t1>12 GB cards</button><button role=tab id=t2>24 GB cards</button></div>
<div role=tabpanel aria-labelledby=t1><pre><code>llama-server --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-n-min 1 --n-cpu-moe 34</code></pre></div>
<div role=tabpanel aria-labelledby=t2 hidden><pre><code>llama-server --spec-type draft-mtp --spec-draft-n-max 4 --n-cpu-moe 0</code></pre></div>
<h2>Which setting does what</h2><table><tr><th>Setting</th><th>Value</th></tr><tr><td>Context length</td><td>262,144</td></tr><tr><td>Min_P</td><td>0.01</td></tr><tr><td>Temperature</td><td>0.6</td></tr></table></div></article></main>"""
BASE = f"""<!doctype html><title>Qwen/Qwen3.5-35B-A3B</title>{STYLE}{TOP}<main><section class=model-card-content><div class=prose><h1>Qwen3.5-35B-A3B</h1><h2>Best practices</h2>
<p>We suggest <code>temperature=1.0, top_p=0.95, top_k=20</code> for general thinking tasks. The model was trained by the makers for a long time and this sentence only fills the page a little more.</p></div></section></main>"""
FILES = f"""<!doctype html><title>{REPO} at main</title>{STYLE}{TOP}<main><section><h2>Files</h2><table><tr><td>Qwen3.5-35B-A3B-UD-Q4_K_XL.gguf</td><td>21.4 GB</td></tr><tr><td>mmproj-F16.gguf</td><td>0.9 GB</td></tr></table></section></main>"""
LOGIN = f"""<!doctype html><title>Log in</title>{STYLE}{TOP}<main><form><h2>Log in</h2><p><input name=user placeholder=Username> <input type=password name=pw placeholder=Password> <button>Log in</button></p></form></main>"""
PAGES = {f"/{REPO}": CARD, f"/{REPO}/tree/main": FILES, f"/{REPO}/discussions": FILES.replace("<h2>Files", "<h2>Discussions"), "/Qwen/Qwen3.5-35B-A3B": BASE,
         "/models/qwen3.5-how-to-run": GUIDE, "/login": LOGIN}
README = f"---\nbase_model:\n- Qwen/Qwen3.5-35B-A3B\nbase_model_relation: quantized\n---\n# Qwen3.5-35B-A3B GGUF\n"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        kind, body, extra = "text/html; charset=utf-8", PAGES.get(path, "").encode(), {}
        if path.startswith("/img/"):
            kind, body = "image/png", (HERE / Path(path).name).read_bytes()
        elif path.endswith(".gguf"):
            kind, body, extra = "application/octet-stream", b"GGUF" * 100, {"Content-Disposition": "attachment; filename=model.gguf"}
        self.send_response(200 if body else 404)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), **extra}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


def site(cert: Path | None = None):
    """(http port, https port or 0). cert: a pem file with key and certificate."""
    ports = []
    for secure in (False, True):
        if secure and not cert:
            ports.append(0)
            continue
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        srv.daemon_threads = True
        if secure:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert)
            srv.socket = context.wrap_socket(srv.socket, server_side=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        ports.append(srv.server_address[1])
    return tuple(ports)


def guard(folder: Path):
    """A guard for which huggingface.co and docs.unsloth.ai are the pages above; everything else is as strict as always."""
    from core import webguard
    cert = Path(folder) / "site.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(cert), "-out", str(cert) + ".crt", "-days", "30", "-subj", "/CN=test"], check=True, capture_output=True)
    cert.write_text(cert.read_text() + Path(str(cert) + ".crt").read_text())
    plain, secure = site(cert)

    def connect(host, port):
        if host in ("huggingface.co", "docs.unsloth.ai"):
            return socket.create_connection(("127.0.0.1", secure if port == 443 else plain))
        return webguard.Guard._connect(host, port)
    return webguard.Guard(connect)


def browser(folder: Path, exe: str):
    from core import hubbrowser

    class Trusting(hubbrowser.HubBrowser):
        def args(self, exe):
            return super().args(exe)[:-1] + ["--ignore-certificate-errors", "about:blank"]
    return Trusting(folder, exe, guard(folder))


if __name__ == "__main__":
    import os
    import time
    from core import hf
    from core.app import App
    from tests.helpers import make_gguf
    from web.server import make_server
    root = Path(sys.argv[1])
    one = lambda org, repo, name, **k: make_gguf(root / "Models" / "hub" / f"models--{org}--{repo}" / "snapshots" / "a" / name, **k)
    one("unsloth", "Qwen3.5-35B-A3B-GGUF", "Qwen3.5-35B-A3B-UD-Q4_K_XL.gguf", arch="qwen35moe", experts=64, ctx=262144)
    one("deepreinforce-ai", "Ornith-1.0-9B-GGUF", "Ornith-1.0-9B-Q4_K_M.gguf", arch="qwen35", ctx=131072)
    one("deepreinforce-ai", "Ornith-1.0-9B-GGUF", "mmproj-F16.gguf", arch="clip", gguf_type="mmproj")
    os.environ.setdefault("FAKE_HELP", str(Path(__file__).parents[1] / "catalog" / "llama-help.txt"))
    app = App(root / "base", launcher=lambda: ([sys.executable, str(Path(__file__).with_name("fake_vision.py"))], None))
    app.settings.update(models_dir=str(root / "Models"))
    app.hub_browser = browser(root / "base", os.environ["LOCAL_AGENT_BROWSER"])
    hf.readme = lambda repo: README if repo == REPO else "# Qwen\n"
    hf.repo_info = lambda repo: {"repo": repo, "sha": "a", "quants": [], "mmproj": None}
    srv = make_server(app, port=int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    print(f"http://127.0.0.1:{srv.server_address[1]}/", flush=True)
    try:
        srv.serve_forever()
    finally:
        app.hub_browser.stop()
        app.server.stop()
