# Settings page: tasks for the local model

Give ONE task per fresh chat. Paste "Rules" and that one task. Make a GitHub Desktop save point after each.

## Rules (paste every time)
- Read only the files the task names. Never open catalog/llama-help.txt (use `python tools/help_for.py --flag`).
- Do not edit core/catalog.py, core/resolve.py or core/command.py unless a test proves a bug in them.
- No scripts that write or rewrite files. Edit by hand, small edits.
- Keep files under 175 lines. Add a test for new Python code.
- Test: `python -m unittest discover -s tests -t . -v`
- Same test fails 3 times: stop and write BLOCKED with the error.
- When done, write 5 lines or fewer in NOTES.md: what changed, which files.

## Task 1: Launch with the new command builder
Read: core/server.py, core/command.py, tests/test_server.py. Find callers of `start(` and `build_command(`.
Do: `build_command(prefix, model_path, port, args, mmproj=None)` = prefix + --model + (--mmproj) +
--host 127.0.0.1 and --port, each ONLY if args does not already have it, + args.
`start()` takes `args: list[str]` in place of ctx, gpu_layers, extra_args. Write the log line with `command.preview(cmd)`.
If args has --port, use that number for the health check and status.
Callers build args with `command.build_args(...)`. Until Task 2, pass the old ctx and gpu_layers as one layer:
`[("load dialog", {"ctx_size": ctx, "gpu_layers": gpu_layers})]`.
Done when: tests pass and a real model loads and answers on Windows.

## Task 2: Save settings per model (not per quant)
Read: core/app.py, core/store.py, web/api.py; in core/scanner.py only find the model's identifier.
Do: new file core/model_config.py using JsonStore on config/model_settings.json:
`{"app": {id: value}, "models": {model_id: {id: value}}, "custom": {model_id: "text"}}`.
Functions: layers(model_id), set_value(scope, id, value), clear_value(scope, id).
set_value must call `resolve.clean` first. A cleared value is deleted, never saved as "".
API routes: get catalog; get values for a model (value + source for each, from `resolve.resolve`);
set; clear; preview (returns `command.preview` text and warnings).
Done when: tests cover app value, model value overriding it, and clearing back.

## Task 3: Settings page, Context group only
Read: static/index.html, static/js/settings.js, static/js/api.js, static/js/app.js, static/style.css.
Do: new static/js/model_settings.js that draws rows FROM THE CATALOG. No setting names written in the JS.
Row: label, Override checkbox, control, "Using: <value> (from <source>)", help behind a "?" button.
Unchecked: control disabled, show default_text. Controls: switch/bool = checkbox, choice = dropdown,
int/float = text box (it may accept words like auto), text/path = text box.
Choose "All models" or one model at the top. Show the server's error message under the row.
Done when: I can set, see, and clear context size on screen, and it survives a restart.

## Task 4: Load bar
Do: at the top of that page: model picker, quant picker, Load/Stop button, read-only command preview,
custom arguments box (saved per model), warnings list. Preview and Load use the same server function.
Remove the old ctx/gpu-layers load dialog only after this works.
Done when: the preview text matches the first line of logs/llama-server.log.

## Task 5: The other groups
They should appear automatically. Check one group per chat and fix only what looks wrong.

## Later (do not start)
Modes (built-in chat vs our chat), API keys and sending them from chat, MCP and backend screens.

## Changing a setting yourself
Edit catalog/<group>.json (name, choices, default text, order). Help text is in catalog/help/<group>.json.
Move a setting: cut its line into another group file, and move its help text too. Then run the tests.
