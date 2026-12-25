# Local Agent base (shell)

A small, working base: find models, load one into llama-server, chat with it. Python standard
library only. Nothing to install or compile; edit a file and reload the page.

## Run
- Double-click `run.bat`. If nothing appears, double-click `run_debug.bat` and read the message.
- It looks for `Models` and `runtime\llama.cpp\llama-server.exe` beside this folder, then inside it.
  Anything else: set it on the Settings page.
- Closing the window stops the model and exits the app.

## Test (no GUI, no model needed)
`python -m unittest discover -s tests -t . -v`

## Debug what the scanner sees
`python -m core.scanner "C:\path\to\Models"` prints every model, quant and paired mmproj file.

## Layout (each file does one job)
| File | Job |
|---|---|
| `core/scanner.py` | Finds models: quants grouped, mmproj paired, shards merged, hub layout |
| `core/gguf.py` | Reads a GGUF header (architecture, max context). Fails soft |
| `core/server.py` | Starts/stops llama-server. **All launch flags live in `FLAGS` + `build_command`** |
| `core/chat.py` | Streams a chat reply from the running server |
| `core/app.py` | Settings, remembered load values, scan cache |
| `web/api.py` | The API routes (one small function each) |
| `web/server.py` | HTTP, static files, security checks |
| `static/js/*.js` | One file per page: models, chat, settings |
| `tools/declutter.py` | Moves old clutter into `_archive` (preview first, undo available) |

## Security
Listens on 127.0.0.1 only, rejects other Host headers, and every API call needs a per-run token
that only the app's own page can read. Add tool/command features behind this, not around it.

## Where the next features plug in
- **Settings catalog:** replace `FLAGS`/`build_command` in `core/server.py` with a catalog-driven builder.
  The load dialog's "Extra launch arguments" box is a stopgap until then.
- **Notes:** `core/notes.py`, kept in `config/notes.json`; page `static/js/notes.js`, addresses in `web/api_notes.py`. The database is opened with `core/appdb.py`.
- **More pages:** add `static/js/<page>.js` exporting `init/onShow/onState`, register it in `app.js`.

## Not done yet
Model downloads, the full settings catalog, markdown rendering in chat, vision input in chat,
per-model profiles beyond "last used values".

## MCP servers
Tools page, tab MCP. Paste the block a project's page gives (`{"mcpServers": ...}`), its command line, or its web address, then press Start. Every tool becomes a card and starts at Ask.
Code: `core/mcp/` (wire, stdio, httpwire, client = the protocol; config = config/mcp.json; deck = the cards; servers = start, stop, crash; result, schema = what the model sees). Tests: `tests/test_mcp.py`.
