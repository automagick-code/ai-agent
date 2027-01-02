# 2. The app
A Windows app in Python (standard library only) with its own web page. It starts llama-server, talks to it, and runs the tools.

## Start and stop
- `Symphony.vbs` starts it (through `start.py`), `tools/start_and_show_errors.bat` shows errors. The page is http://127.0.0.1:8765, only for this PC, and every call needs the page's own key.
- Closing the window ends the app and the model, except while a timer is set.
- After changing code: restart the app (App page, or an inbox request, see 10).

## Two copies (12-26 20:06)
| | His: `C:\Users\Ghost\Symphony` | The workshop: `C:\Users\Ghost\ai-agent` (git) |
|---|---|---|
| Address | 8765 (extension, his browser) | 8766, purple line on top (`config/copy.json`) |
| Program | a downloaded version, never edited | the newest code, tests, docs |
| His things | `Chats`, `Projects`, `Models`, `config` | only of tests: `trials/Chats`, `trials/Projects` |
- ONE MODEL: the copy that has loaded it writes `%LOCALAPPDATA%\Symphony\model-*.json`, the other one uses it (`core/shared_model.py`). His comes first: the workshop lets go of its own, and tests stop while he writes. Is his copy closed, the workshop loads the model for the tests.
- ONE llama.cpp (0.64.0, his word 01-01 20:30): his copy writes its program, its folder of versions and its model settings into `llama-yours.json` beside those files; the workshop uses them and has no versions of its own (`core/llama_same.py`). It only reads: fetching, clearing away and saving model settings are refused there. A folder or a llama-server chosen in the workshop itself stands above it. The folder of the versions (`llama_dir` in settings.json, `core/llama_folder.py`) is chosen at Models, Model settings, "Versions of llama.cpp on this PC"; voices and ffmpeg stay in `runtime`.
- VERSIONS: change `version.json` (number and what is new), commit, push master. There is ONE branch since 0.48.0 (his word 12-31 20:17): what is pushed is what he and everybody else gets, so only what is tested and has a new number is pushed; unfinished work stays on the PC or in Claude's workspace. His copy looks every 6 hours or on a click, he presses "Get it", the next start puts it in place (`start.py`, `core/self_update.py`); does it not start, the old one comes back by itself. `.gitattributes` leaves tests, tasks and docs out of the download.
- The move of 12-26: `tools/make_symphony.py`, log in `logs/make_symphony.md`.
- NEVER read `Symphony\Chats` (before: AgentChats) and never ask for it.

## Folders
| Folder | What |
|---|---|
| `core` | The work: one file, one job. The first line of each file says what it does |
| `web` | The addresses the page calls (`api_*.py`) and the small server |
| `static` | The page (plain JavaScript, one file for each part) |
| `catalog` | Every llama-server setting the settings page offers |
| `tasks` | Tests with the real model |
| `tests` | Tests without a model |
| `config` | This PC's data: settings, chats, database, notes, timers. Not in git |
| `logs` | Logs and test results. Not in git |
| `version.json`, `start.py` | the number of this version; puts a new one in place |
| `runtime` | The llama.cpp versions, side by side |
| `python3152` | The app's own Python |
| `Models` | The models |
| `docs` | This spec |

## The main files
| Part | Files in `core` |
|---|---|
| Chat with tools | agent_loop, stack_chat, chat_desk, runner, transcript, thinking |
| The place | stack, stack_check, stack_check_words, stack_kinds, stack_view, own_words, record |
| Tools | agent_tools, textfile, change_where, find_text, toolbox, recipes, cards, learn |
| Commands | desk_run, desk_build, desk_sort, desk_fix, desk_card, desk_help, desk_say, shell, procs, watch |
| Permissions | options, policy, permissions, places, kinds, important, held, danger, guard, guard_limits, guard_steps, guard_words, guard_yes, guard_log |
| Undo | undo, trash, recycle, mine |
| Code help | code/ (map, who calls whom, live trace), checks, runtests |
| Windows programs | hands, desktop, uia, his_browser |
| Working in his browser | bridge, his_tab, browse_gate, browse, site_rules, click_rules, browser_yes, ext_lock, my_details, browser_list, logins, job_pages, and the folder `extension` |
| Web | agent_web, search_chain, search_sources, headless, webguard |
| Models | scanner, hf, hubview, model_config, catalog, launch, server, flagcheck, llama_builds, updates, updates_flags, updates_switch, modelpage, pagebook, speed/ |
| Speaking to the model | voice (whisper.cpp on the processor, all on this PC, no sound is kept; the microphone in the chat downloads it on his click into `runtime/voice`) |
| From his phone | `core/reach/` (see 4-TOOLS, Messages from outside), web/api_phone, static/js/phone.js |
| Rest | notes, timers, projects, project_jobs, sheet, mcp/, chatstore, app, appdb |

## The page
Left the chats and the model server's numbers (a click opens them large), in the middle the chat, right the project and the plan. The bars between can be dragged and fold to a thin strip. A step of the plan is a thin row, green when it will go, red when it will not; the mouse over it says why, a click opens its card, where all of it can be changed (8). In a small window the plan is one line over the chat. The running model stands at the right under the message box. In the model settings and the model hub nothing is cut off: long names take more lines, and in a small window the list stands above and the menu on top (`static/small_window.css`). Resting on a chat shows its whole name. A line on top says when something was updated or was not taken (`updates.js`, see 7). The button "Testing / Live" under the message box says where files and chats go.
Files in `static/js`: bars, plan_panel, plan_steps, plan_go (green or red, and why), plan_folds, plan_card, plan_add, plan_drag, plan_until, project_pick, project_more, api_page, chat, reply, voice, updates.

Search over the chat list (`chat_search.js`, `core/old_chats.py`): plain words, every chat ever. The list holds 30 chats; older ones are kept in `chats_old/`, one file each, and come back into the list with a click. The model has the same search as the tool `search_chats`, to find his exact words again after its window was cleared; a test run only finds its own chat.
Dictation (`core/voice.py`, `core/said_aloud.py`): signs said by name become signs ("comma", "period", "quote ... end quote", "new line"), ums go, by plain code, with a switch. Voice detection (Silero, under 1 MB, processor) is used when it was downloaded. Microphone and the names it should know.
The settings (12-26, his order): the menu and the tabs are ONE list, `NAV` in `static/js/nav.js`. Pages made of the server's settings are drawn by `tools.js` (`PAGES`) with `opts.js` (loading, saving, one row, the small i); a new setting in `core/options.py` appears on the page its group belongs to. Small pages: `settings.js` (General), `pages.js`, `storage.js`, `keys.js`, `perms.js`, `leaves.js`, `outside.js`. One look for all: the end of `look.css`.
Storage and deleting chats: `core/storage.py`. Start with Windows: `core/autostart.py` (a small file in his startup folder). What may not leave the PC in his own words: `core/leave_check.py`, read by the local model before a text goes to an outside model; with the real model 13 of 14, none missed (`tasks/leave_try.py`).
Look (`static/js/look.js`, page Appearance): his colors, fonts and sizes. A new one = one line in `LOOK` with the name of a CSS variable from the top of `style.css`. Search box over the menu: finds every switch and permission by name and by its explanation (`found()` in `opts.js`). `choices.js`: a question at the end of an answer gets buttons (the choices it lists, or Yes and No), by plain code.
Talking without the mouse (the headphones beside the microphone): `static/js/listen.js` cuts what the microphone hears at the pauses (Silero reckoned in the page, `vad.js`, file from `/api/voice/vad`; by loudness only when that file is missing), `talk.js` sends each piece to `/api/voice` with the text in the box, `core/said_orders.py` finds orders said alone between two pauses (send it, scratch that, backspace ten words, change x to y, learn the word x, read it to me, allow it, go to sleep) and the wake words; `aloud.js` reads answers with the voices of Windows. A pause never sends. New order: one line in `ORDERS`. Every setting: `core/options.py`, `voice.*`. Another listener: any `ggml-....bin` in `runtime/voice`, its name in the setting.
While a reply is worked on the PC does not fall asleep (`core/awake.py`). A Windows message comes when a reply took more than a minute or waits for Allow and he looks at something else (`web/api_notice.py`, switch in the settings).

## Data
`config/settings.json` (switches), `model_settings.json` (settings of each model), `chats.json` and `transcripts/` (chats), `thinking/` (what the model thought, for each chat), `stack/` (the steps of each chat), `memory.db` (projects, project sheets, tool cards; the name is older than what is in it), `notes.json`, `timers.json`, `updates.json` (versions: what was found, refused, and what to go back to), `speed.sqlite`, `undo/`, `trash/`, `prompts/` (what was sent).

## Rules for the code
- Files of about 175 lines or less, one job each. Plain Python and plain JavaScript, nothing to install.
- Files are written whole or not at all, so a crash never leaves half a file.
- Text once sent to the model does not change until the next clearing, else the server reads everything again (about 600 tokens a second).

## Talking back and forth (12-26, his plan G)
`core/talking.py`, `static/js/talk.js`, `aloud.js`. He talks as long as he likes, "send it" sends. The model is told (only in that reply) to say the answer in one to three spoken sentences and to put the rest below a line of ---; only the first part is read. He can talk into the answer: what the microphone hears is compared with the last sentences read, more than half the same words = its own voice. During long work it says how far the plan is. Page Voice: a switch or number for each; "its turn after a pause" is 0 = never.
NOT tried with a real voice and real loudspeakers yet: only he can.

## Icon by the clock, settings by talking (12-26, his plan I)
`core/tray.py` (Windows' own functions, no library; switch `app.tray`, off): with the icon there the app stays when the window is closed. `core/settings_tool.py`, tool `setting`: find and set; set always needs his click in a box, never the security bot; no keys.

## Voices of the app (12-26, his word 22:11)
`core/say.py` (what there is, getting it, one voice loaded), `core/speaker.py` (a process of its own that talks to sherpa-onnx 1.13.5 through its C library; the layout of its settings belongs to that version, so the version is fixed), `static/js/voices.js` (page), `aloud.js` (a voice is "own:kokoro:1" or a name of Windows; the next sentence is made while one is read; when it breaks, the voice of Windows takes over and says so). Kokoro: about half as long as it takes to say it, on 2 cores. Tried with real voices on Linux; NOT on Windows yet, his click on "Get it" is the first time.
All pages of the settings share `opts.js`: a page has to call `onDraw` when it is shown, else another page gets the word.

## The menu (0.7.0 without tabs on top; sorted anew in 0.9.0, his word 12-27 00:58)
`static/js/nav.js`: one list of groups at the left; the open group shows its pages below its name; every page has its name and one line on top. General (Updates and start, Appearance, Keys), Models (Model settings with the speed test and "what each model is good at" at the bottom, Model library, Engine and folders), Chat (Prompt = role text + notes, Roles = model and job flow for each kind of work + helper, architect, contacts, what was sent; Voice), Jobs (Job flows, Planning, Research, Timed jobs, Projects), Permissions (What it may do, Copies and trash, Waiting for you), Computer use (Browser with forms, Passwords, Programs), Tools (Tools, Lessons, Web search, Commands, MCP servers). His rule: the same thing never stands in two places.
- Questions stand in the app's own box (`static/js/dialog.js`), never in the browser's. A restart he wants shows a quiet panel (`restart.js`) and asks only when a chat is at work. "Install" fetches the new version, says how many MB, and restarts by itself. News about versions stand only on the page Updates.
- Job flows (`core/flows.py`, `web/api_jobs.py`): his long instructions with a name, the same files as the planner's workflows; "do the flow NAME", a timer or a contact's instructions can use one. His additions to each kind of step: `config/flow_adds.json`.
- Storage stands there at once from last time (`config/storage_sizes.json`) and is counted anew behind it once a day or when the window opens. Windows keeps no sizes of folders. Chats: filter by title, "Choose what looks like a test".
- Notes: "Which ones are out of date?" lets the model mark them keep / look / drop; it changes nothing. Projects: "Take off the list"; folder and chats stay.
- A color has its own small window (Done, Esc, click beside it). `core/store.py`: a settings file that is busy for a moment is tried again and never put aside as broken (that had taken his switch "Update by itself" away).

## One look (0.10.0, his word 12-27 07:18)
Every switch is a slider: right and green = on, left and grey = off (`opts.toggle`, and the CSS at the end of `look.css` for every checkbox on a page). Several steps are one bar, the least at the left, the most at the right (`opts.pills` sorts by RANK). "Back to the default" stands LEFT of the control, so all controls end at the same line. Boxes and lists are round. The updates are one card; Start with Windows, icon and notifications are one card. The engine and the folders stand at the bottom of Model settings, key files of the model server under General, Keys. The list of models can be dragged wider (`bars.bar`).

## The look of the pages (0.12.0, his word 12-27 08:41)
`static/pages.css`, loaded after look.css, is the one place for the look of the settings: everything begins at one left line (`--page-l`, `--page-w`), clear names, long explanations behind an "i" (`opts.info`; `opts.head(title, extra, help)`; a help of more than 64 letters goes there by itself; a page's own explanation is the fifth word of its line in nav.js), round boxes, green for what is chosen and no orange, steps from least to most. Lists to choose from are the browser's own with `appearance: base-select`, so the open list is round too (older browsers: the plain list). To check after a change: every page at 1920, 1280, 960 and 640 wide: no box with a radius under 12, no orange, one left line, nothing too wide.
One spot for each thing: llama.cpp (builds, another path) under General, Updates; the models folder in the Model library; the voice file in the list of listening models. Settings of llama-server this app does not use have `"hidden": true` in catalog/*.json (Docker repo, TTS voice, RPC, API prefix, media path, ffmpeg folder) and show only while they are set.
Updates: "Install all" (`{all: true}`): everything is fetched, one restart. A new version of the app is said once. `self_update.put` leaves files alone that are the same; logs/start.log says how long an update took.

## Backup and putting it back (his word, 12-27; page General, Updates and start, block Backup)
One .zip in a folder he picks. `core/backup_parts.py`: what belongs to it (settings, chats, undo copies, projects) and what never does (models, llama.cpp, logs, pairing with the browser, `OWN`: files that only count for this copy of the app). A new file in config that belongs to ONE copy of the app goes into `OWN`; a new file under `home.kept` goes into `CHATS`, else a copy without home.json takes it for a setting. `core/backup.py` makes it: databases through SQLite's own backup, read once from beginning to end before it gets its name, manifest.json inside. `core/tool_cards_copy.py`: tools the agent made are settings, but their cards stand in memory.db, so they travel as a small database of their own.
Putting it back has two halves. `core/restore_look.py` and `core/restore.py`, while the app runs: look inside, safety backup, unpack into `_restore/new` beside the real folders, check counts and checksums, turn old paths into new ones (`core/moved_paths.py`: only lines that begin with an old place; his chats and files are not touched). `core/restore_start.py`, called by main.py before anything is opened: only renaming, every move written down first, so an error, a power cut, or an app that does not come up afterwards all end with everything as before. What was there lies in `_restore/old-...` for 3 days. Old timers do not ring: their next time is reckoned anew, single ones are switched off, waits are emptied. Projects: only folders that are in the backup are replaced.
By itself (off): `web/api_backup.py` looks once a minute; `backup.*` in options.py. It only deletes files named "... auto backup DATE.zip" of its own copy.
Readable in the .zip: keys for web search, and what MCP servers were given. Locked by Windows (DPAPI): the keys under Keys, passwords, form data.
Tried: whole round trips, another place, errors in the middle, and a real start.py with restarts on Linux. NOT tried: Windows itself (locked files, paths over 260 characters, DPAPI after a move, the two boxes for choosing).

## What it did (his word, 12-27; page Jobs, What it did)
`core/day.py` puts one day together from what is there: chats, news of the timers, undo lists, his list, lessons, tool cards, failed tools. Nothing new is recorded, chats beginning with "try" stay out. A check that ran and had nothing to tell is not written down anywhere, so it is not shown. `core/day_say.py`: the loaded model sums it up on his click, kept in days.json (90 days). "Tell me every evening" (off) is an ordinary timer with `do: day`: chat Timers, Windows message, made up for when it was missed; without a model he gets the plain list. NOT tried with the real model.

## The menu since 0.17.0 (his words 12-27 12:44 and 13:10)
General (Updates and start with ffmpeg, Appearance) · Security (Connections, Trusted connections, Passwords) · Permissions · Models · Chat (Roles, Voice) · Jobs (Job flows, Planning, Research, Timed jobs, Projects) · Computer use · Tools (one page). RULE: a thing is set in ONE place; other pages only have a button that goes there.
- **Roles** (`static/js/roles.js`, `web/api_roles.py`, `core/role_cards.py`, `config/role_cards.json`): Main = the old page Prompt with notes and long chats (its elements in index.html are moved in and out, `mainHome`). Planning, Coding, Writing, Data, Talking: his words go along with that kind of work (`flows.for_kind`, `planner.Planner(told=)`, `web/api_agent.py`). Roles of his own: text, flow, contact; count always, by name, by words, or for a kind of work (`role_cards.under`, `for_step`). Tools cannot be limited for one role yet.
- **Helper**: always there, no switch (his word). What happens stands in `CASES` (step, tool, asks) and in lines of his own that count first (`helps`): ask outside, follow a job flow (once at a step), or what the app does without help. Nobody to ask, or nothing may leave the PC = what the app does without help. `tries` = how often a tool may fail.
- **Doors**: ask_for_help, ask_contact, roadmap, note, timer, setting, search_chats, phone, tool are how the model reaches the app; they are folded at the bottom of the page Tools (`DOORS` in tool_page.js).
- "What it did" is the job flow "Daily summary" (`flows.DAILY`, search_chats with day) and a timed job; `core/day_say.py` and `/api/day` only serve timers from before.
- Planning: `static/js/roadmaps.js`, the roadmaps of all projects, `/api/roadmaps`.
- Videos: all at the tool. `video.every` = one picture for each stretch of so many seconds, at a change of the scene (it was 8 for a whole video); with more than 12 pictures the chapters come from what is said AND seen. "Only while nobody is at the PC" is said in the job (`away`). NOT tried with a real long video.

## Arrange (0.19.0, his word 12-27 11:52; built anew in 0.77.0, his words 01-01 17:46)
General, Appearance, "Arrange". Pages draw themselves as always; right after, a MutationObserver puts them into his order (settings.json, "layout"). Things are known by the words the app uses for them, so what a new version brings simply stands at its usual place (renamed rows: `options_fixed.RENAMED`, all parts of the layout).
- `arrange_parts.js` reads the page: headings in any box, rows, and boxes with a name of their own (folded parts). `put()` moves and remembers, `settle()` mends after a part of a page has drawn itself anew (the old twin goes, what would be lost goes home), `home()` puts all back: before tools.js draws, and for Reset.
- `arrange_order.js` only reckons with lists (tested with node). Rows are kept as `["|", a, b, "|", c]`, "|" = a new box; a list without it is from before 0.77.
- `arrange.js` applies: own sections, order, joined, rows, inside (`kids`, one level), folded, names. Empty sections are hidden. `arrange_tools.js`: one handle and one small menu for each thing, drag and drop, the bar on top. `arrange_menu.js`: the left menu.
- "Save my order" writes my-order.json into Downloads. From that file his order becomes the way the app comes (his word 01-01 18:14); never read it out of his own copy.
Model settings and Model library are no lists of rows and stay. Tried on all pages in Chromium (kit `ui_arrange.py`: turned upside down, left, come back, Reset: nothing lost, nothing twice). A new page needs nothing for this, when it uses `head()` and `.perm-card` with `.perm-row`.

## Dictate anywhere (0.20.0, his wish 12-27 15:55)
He mostly has the mouse and his voice, no keyboard. The headphones (`static/js/talk.js`) have two places for his words: `agent` (the message box) and `cursor` (any program). Changed beside the headphones, on the page Voice, or by voice (`said_orders.PLACE`; "hey agent" goes back too).
- The page listens and sends `cursor: true` and `ago` (seconds since the sentence ended); `web/api_voice.py at_cursor` writes it down, `core/dictate.py put` types it. A watcher looks 40 times a second which window is in front and whether a button or key was pressed (not which).
- Rules: only into the window that was in front when he ended the sentence, else the text goes to the clipboard and a low tone sounds. Enter only when he says so. Corrections change only what was typed since his last click or key: old text and new text are compared, the rest is taken back with Backspace.
- `voice.put` paste is for Moonlight. Tests: `tests/test_dictate.py`. A real microphone and real programs: only he can try.

## The one page Permissions, roles, connections, looks, teaching (0.21.0, his notes of 12-27 15:42)

### Permissions, Storage, Waiting for you
- Permissions is ONE page (perms.js): Asking you, Unanswered questions (Ask timeout, Queue), Try it, Whole groups with the Undo switches, One by one, Files. A click on "Important files" or "Files it made itself" in the table opens what belongs to it. Old addresses tools/copies and tools/list lead there.
- Undo: `keep.change` and `keep.gone` are new, both on. With `keep.gone` off a deleted file is gone FOR GOOD (tool and command); the security bot and the phone rules then treat it as "delete without a copy". `keep.watch` (commands) counts together with the two. The copies are made in core/undo.py Changes and core/watch.py; the Runner hands them the settings (changes.opt).
- General, Storage: days, space, free space, largest file and folder, the trash with "Empty the trash" (POST /api/trash {empty: true}).
- "Waiting for you (n)" above the chat list: core/waiting.py, GET /api/waits/mine, static/js/waiting.js (looks every 3 seconds). Three kinds: ask (Allow and Deny now; core/turns.py notes the chat), held (his list), plan (stands at a red step). Steps that wait for a file, a time or another job are left out.
- Not in it: a plain question the model ends its reply with, lessons waiting for Keep, websites waiting for his word (Browser page). A red step of a chat that is no longer in the chat list is not shown.
- Not tried: on Windows, with a real model ("Go on" from the window only as far as "No model is loaded"), and an Allow card in a chat vanishing after an answer in the window.

### Roles and notes
- One list. Main = config/roles/Do it all.txt. Plain chat and Compressor are ordinary lines. One role can stand "in place of Main" (role_cards.json, instead). The files of his old roles become roles of his own once (role_texts.move, flag "moved"); the files stay. Builder was used by nothing: it goes when unchanged, else it is a role of his own.
- static/js/chat_settings.js, the section view-chat-settings and the route /api/roles are gone. New: core/role_texts.py, static/js/role_text.js, role_help.js, tool_when.js.
- Own texts of the app (role_cards.json, texts): coding, writing, data (the small steps a plan puts in), talking. Planning can only be added to: the app reads its form back.
- Helper: each case has ask (what is sent), then (what is done with the answer), also (a job flow beside the answer); "" = usual.
- Notes: field roles; empty = the start of every chat, as before. Chosen roles get it with their own words. Tool words: a text, or lines {text, when, of}.
- Planning can have a model (switcher.py runs before the plan is made); it also needs "Switch to the best model" on.
Not done / found: the Compressor text is used by nothing (nobody passes summarize to context_budget.fit), the page says so. The ready texts for data count for both kinds, run and look, once he changes them.
Not tried: with a real model, a real outside contact, or on Windows.

### Connections and trusted connections
- Models on the internet: a key is kept on paste, Enter or leaving the box. Every service can be renamed, moved, removed; the ready ones come back from "Add…" (core/outside_services.py, `fixed` in config/outside.json). A new address starts without a key and switched off. At another address than OpenRouter's own, ":free" no longer counts as free.
- Where the model runs: All in one, Server for other programs, Model from elsewhere (core/other_backend.py: `mode`, `kept`). "Keep as…" keeps the address, sealed key, model and context. Changing the address there now drops the key (before, the old key stayed and went to the new address). The address for other programs also answers in "All in one", as before; the page says so.
- Trusted connections: core/reach/own.py. Each has its own `phone.*` values in config/reach.json, ways[ID].own; what is not set there counts as it stands in settings.json. Further ones of a kind are ID-2, ID-3. A removed one stays as {"gone": true}: jobs set from there may do nothing that needs a yes, and the ID is not used again.
- Ready sets: Careful, Only messages (new option phone.only_talk, a true block on top of Permissions; /jobs starts nothing), Everything I may do at the PC (asks him first).
- A file goes to the connection whose rule was looked at. "Note who else writes" (config/reach.json `note`) is off.
- Settings search no longer lists the shared phone values: they stand with each connection.
NOT DONE: "Your own" (left out completely). The limit "Most messages by itself" uses each connection's number, but one count for all. Not tried: real Telegram, real mail, Windows' lock.

### Fonts and sizes
- Fonts and sizes on Appearance are lists where every line shows itself (`look_pick.js`): a font name in its own font, a size as a sample in the chosen font. "Usual (Inter)" names the font really seen and takes the setting back. A name or size can be typed at the top; arrows, letters, Enter, Esc.
- `fonts.js`: only fonts that are on the PC. A long list of known names is tried out by measuring; "Show all fonts on this PC" asks the browser (it asks him once, `queryLocalFonts`). Code font: only fonts with equally wide letters.
- New: `--fs-page` (page titles), `--fs-head` (headings), `--fs-side` (side menu; the class `own-side` is only there when he has set it).
- Chat font: when neither the chat font nor the app font is on the PC, Segoe UI now stands behind them (before: the browser's own, often Times).
- The color box now stands right beside its button when the app is enlarged.
Not tried: a real Windows PC, so not "Show all fonts on this PC" with the browser's question.

### Tools page, model names, ffmpeg
- 7-MODELS: files whose name says no size are entries of their own (core/file_labels.py, used by hf.py and scanner.py), named by the part in which they differ. Real shards stay together. Two different files of the same size (M-Q4_K_M, N-Q4_K_M) are two entries too. Saved keys stay `::unknown`; with several such files the oldest one has it, the next ones `unknown#1` ... The library compares by file name, not by label.
- 2-APP, Updates: ffmpeg is a part like the others (core/updates.py) when the app got it itself: id "ffmpeg", Auto-update on as for whisper.cpp, used at once (no restart, no "Go back"), never while a video job runs. On PATH or missing: a line without a switch.
- 2-APP, Tools: static/js/tool_texts.js holds the names and plain texts of the built-in tools for him ([short line, rest behind the i]). A new built-in tool = one line there, else the first sentence of its description is shown. What the model is told stands on the tool's page. The list keeps its place and what is unfolded (`place`, `fold` in tools.js).
- 9-PROJECTS: a hidden project can be deleted, with its folder (project_drop.look knows the hidden ones).
Not done or not tried
- Model settings names a file from what is on this PC and the name of the repository; when the repository has a common word more ("v2"), it says "v2-Quality" where the library says "Quality".
- If he had SEVERAL "unknown" files of one model with settings of their own, these were counted by size and are now counted by age: they could have changed places. One file: nothing changes.
- The ffmpeg update was tried with a pretend release only, not on Windows.

### Teach a job (show it once)
- Page Jobs, Job flows, "Teach a job"; by voice "watch me", "watch me do the weekly report", "I'll teach you something", and "done teaching". A red sign with Pause, Done, Throw away stands on every page meanwhile.
- core/teach.py start, pause, stop, notes (config/teach.json). teach_run.py the thread. teach_lesson.py clicks and letters to steps. teach_words.py the sentences. teach_eyes.py raw input (no hooks, so it can not slow the PC). teach_look.py UI Automation. teach_flow.py questions and flow by the loaded model. web/api_teach.py, static/js/teach.js.
- Nothing is watched without a lesson; Pause lets go of mouse and keyboard; after 10 minutes without input it pauses itself. Symphony's own window is left out (by its title).
- Passwords: a password box, or a box whose name sounds like a secret, is never kept. Not sure (no answer from Windows, consoles, programs that draw their own boxes, letters read too late): text dropped, he is asked at the end.
- While a lesson runs and his words go to the agent, words that are no order become a remark. With "where my cursor is" they are typed as usual.
- Not done: what is copied is not read ("Ctrl+V, paste what was copied"; into a known box the text itself is read). Touch and pen are not seen. The agent working at the same time would be written down too. Programs run as administrator can not be watched.
- ONLY HE CAN TRY (no Windows here): all of teach_eyes.py and teach_look.py: does "Teach a job" start without an error; are buttons named rightly in Notepad, Explorer, Brave; menus that close on the click; two screens and enlarged display; typing with Shift, Caps Lock and accents; a password box in Brave (must say "Fill the password"); wheel; through Sunshine and Moonlight. Also how good the real model's questions and steps are.

## llama.cpp versions, settings that do not fit, taking turns (0.22.0)
- core/llama_keep.py: which versions stay: of each kind (official, Unsloth) the newest and the one before ("How many to keep", config/updates.json `keep`), and always the usual one, one chosen for a model, one that runs (either copy), the one to go back to, one that waits. What the app fetches from now on (updates and "Get it") goes by itself; the pile from before only with "Remove old ones (N, X GB)", which lists them first. A version the app did not fetch is never deleted, only "Take off the list" (`hidden`), with "Put it back".
- core/saved_fit.py + static/js/saved_fit.js (last box of the speed test): each saved setting that does not work, by name and model, judged by the version THAT model runs with. Offers: that version for this model, get the newest, take the setting away (asks first).
- Switch "Choose a fitting llama.cpp by itself" (`fit` in updates.json): the app has done this since 12-25 (core/engine.py, choose), so it is ON as it comes. Off = the usual one is always taken. To ship it off: `"fit": False` in EMPTY of core/updates.py.
- Turns: his copy writes "tests" into model-yours.json when it wants the model for tests or runs them (idle tests, or a speed test or bench he started). The workshop then parks the test of "keep testing", inbox tests wait, and it stops saying "testing"; only then the idle tests begin. Afterwards the parked test goes on. BOTH copies need this version; with an older workshop his idle tests wait as before.
- Not tried: a real Windows PC, two real copies at the same time, a real download with "Get the newest".

## Find settings also reads the models it is built on (0.22.0)
For docs/2-APP.md (Models):
- "Find settings on the model's page" also reads the models it is built on (core/modelparents.py): base_model from the README, else Hugging Face's card data and tags (hf.bases), else a link in the description near words such as "based on". At most 4 up and 8 parents, no loops.
- A nearer page wins for each setting; the losing value stands in one short line. From a parent only sampling, context and template or thinking settings are carried over; memory, GPU layers and draft helper stay "Not offered" with the reason.
- A merge, or a parent known only from one single link in a short description, is marked "not certain". Private and missing pages are listed with their link.
- The "-Base" page of the same makers is not read: it is the model before it was trained to chat.
- The switch beside the button (on as it comes) counts for all three buttons that read a page. It is kept in the browser part of the app (localStorage page-parents).
Not done: generation_config.json (the app reads no such file today). modelpage.pages() and read() are now used only by tests.
Could not be tried: the real huggingface.co, a real browser reading the parents' pages, and his real model.

## Activity: the log of what the agent did (0.23.0, his wish 12-27 16:46 and 16:57)
- He wants to find out about a deleted or changed file at once, not years later, and to see what is UNEXPECTED: done while he was away, without a job that says so. Direct actions of his own are never written down.
- `core/activity.py` Log: one per Runner. `Runner.execute` and `change_files` open `log.step(name, args)`; `log.files(...)` gets what was made, changed, deleted; `log.about(path)` how old a file was. `approvals.wait` writes into the question who said yes ("you", "guard"). `Runner.label` writes down what was refused. Questions to models outside come from `outside_chain._keep`. activity.db beside his chats. A fault of the log never stops the work.
- `core/activity_rules.py`: reasons (codes) are kept with each line; the LEVEL is worked out when it is read, so a rule of his counts for old lines too. HARD reasons count always, the others only while he is away. PLANNED ones do not count when his words, a job flow or the timed job name the program or website. He pressed Allow: never red. Made and deleted again in one job: routine.
- He is there: the page says so every 15 seconds (`/api/activity/here`), only when the window is in front and he has moved something in the last `activity.away` minutes. A timed job or a message from outside is always "away".
- `core/activity_view.py`: the page, put back (`undo.switch` for the part of this step), files left lying about. `static/js/activity.js`, `act_line.js`: page Jobs, Activity; the box beside the chat; the red mark in a reply (`look`, `why` in the event "tool").
- Test chats ("try...") are not written down. Tests: `tests/test_activity.py`.
- Limits: what a program does by itself outside the watched folders is not seen ("may have done more"). Tools made by others (MCP) are one line each; what they do inside is not known.

## Other voices (0.24.0, his words 12-27 08:59 and 16:31)
He wants no lock to his voice: it should stay with the one who STARTED and not pick up the others. "Whose words count" (`mine.who`): everybody, the one who starts (usual), only my voice (taught). Without the small model everybody counts.
- `core/ear.py`, `ear_model.py`: 3D-Speaker CAM++ zh_en advanced (Apache 2.0, looked up 12-27; 28 MB, by his click) in a process of its own, on the processor. `voice_match.py`: cuts a piece at its pauses and says which parts are whose. `my_voice.py`: the taught samples. `voice_stay.py`: the conversation: the first voice, more samples with every sure sentence, less strict while there are few (LOOSE), free for another after `mine.again` minutes of silence; the first voice has it back as soon as it speaks.
- A conversation begins when the headphones are switched on (`talk`), with the wake words, and with each press of the microphone button. While it sleeps nothing is sifted, the wake words decide.
- Left out = not even written down. `static/js/left_out.js`: the line under the message box with "Listen", "Take it in", "It was me" (goes on with that voice).
- "Cleaning of the sound" is the browser's: echo, hiss, volume.
Measured 12-27 with 40 actors of CREMA-D (one room and microphone, moods acted, only ONE or two sentences known at the start; "television" = simulated from across the room), 5 = usual strictness:
| | 5 | 3 |
|---|---|---|
| his sentences left out by mistake | 3.2 % (1.5 % in part) | 0.8 % |
| other people in the same room let in | 9.7 % | 21.7 % |
| television let in | 4.2 % | 12.8 % |
| his sentence and the television in one piece: his wholly kept / television wholly gone | 85 % / 88 % | 93 % / 71 % |
Only my voice, with the six taught lines, 24 other actors, limits tuned on the same people: himself left out 0.7 % (3.5 % far away), others let in 17.7 % same room, 8.3 % television, 1.2 % real recordings of neighbors.
Time on two processors: 2 seconds of speech 31 ms, 10 seconds 138 ms; 86 MB of memory while it is used.
Not tried: Windows, his voice, a real television. Both speaking in the same moment can not be taken apart.

0.24.1, his first real try (17:43, dictating to Claude): "delete all that", "backspace the entire line" came out as text, "lineDelete" as one word. Now `said_orders.WIPE`: any word for deleting with "all that", "the line", "the box". Line and box are done by keys (`dictate.CHORDS`) and may take away what he wrote himself, because he names them. The same order said twice in one piece counts once. After a click in the same window a blank goes before the next words (90 seconds).
His second try (17:44): "period", "comma", "quote" with a pause before and behind came out as words: `said_aloud.alone` makes signs of a piece that holds nothing else. `said_orders.mixed`: taking back works in the same breath as text, when it is a sentence of its own.

0.24.2, his third try (18:08): `said_aloud._halves` for a sign as the first word of a piece and for half a pair. "It takes quite a while": each sentence started whisper-cli and loaded 488 MB. Now `core/voice_server.py`: whisper-server of the same download stays loaded (started when he switches the headphones on, gone after ten quiet minutes, else the old way), and short pieces are read as short ones (`audio_ctx`). Measured 12-27 with Small and 24 recordings of 1 to 4 sentences on two processors: 2.5 seconds of speech took 4.7 s before, 3.6 s with the model kept, 1.2 s with audio_ctx 512; wrong words 1 to 2 of 40, 0 of 87, 1 of 175 in all of them.

0.25.0 (his note 19:12: 10 to 15 seconds until his words came). Measured on his PC: writing down takes 0.65 to 0.9 s, so that was not it, nor the tests at the processor. The page did not notice the END of his talking: the browser turns the microphone up in silence, a fan or the television was as loud as speech, and a piece ended only at 26 seconds. Loudness limits did not mend it (simulated rooms). Now Silero decides in the page (about 1 ms for each 32 ms): the end is noticed after 0.5 to 1.5 s in every simulated room, worst 2.8 s, 96 to 100 % of his words kept. A long piece needs less silence (`PATIENCE`). Pieces that wait are joined into one request. Below the box: "Typed, 1.9 seconds after your last word", with the slow way named.
Kept window (`core/dictate_pin.py`, his wish 19:12): "stay here" / Pin; `there()` waits until his hands rest for half a second, brings the window to the front, sends all letters in one go (no clipboard), goes back. Clicks elsewhere do not touch `box`. "Unpin", "talk to the agent" or a closed window end it. Not tried on real Windows by us: the change of windows (`desktop.focus`), only he can.

0.26.0 (his notes 21:12 to 21:24):
- "Install all" (`web/api_updates.get_all`): Symphony first, holds `_one`; `_now["all"]` keeps the page waiting until the very end; the clock (`tick`) fetches nothing meanwhile. Before, Auto-update cleared the line in between and the page restarted too early.
- `core/page_rest.py`: a box for every setting of a model's page that this llama-server takes; not for what the app sets itself (`OWN`). `modelparents`: `same` = the original a quant was packed from.
- Listening comes back as he left it (`localStorage talkOn`, one page only: `navigator.locks`), the kept window by program and title (`dictate_pin.again`, setting `pinned`).
- With a pinned window that lies in front the words come while he talks too; behind another window they come at the pause. The pause goes down to 0.2 s.
- Words while he talks: `listen.js` part(), `web/voice_live.py`, `core/live_text.py`: what two answers in a row agree on, the last two words held back; at the pause `dictate.put` makes it right. Not with a kept window or "Paste". Option `voice.live`.
- One voice button: `static/js/audio_menu.js`; modes by voice: `said_orders.MODE`, `PIN_TO`.
- `core/word_everywhere.py`: change_where with `everywhere` and `but`; `which` takes file names. read_file want "9" = line 9.

0.27.0, a connection of his own kind (`core/reach/way_flow.py`): the model follows his reading flow and answers with a JSON list {from, time, text}; plain code decides what is new (`marks`), who counts (paired by the code, sender as shown) and whether the secret word is there. The sending flow gets the text between two lines and has to end with SENT. Answers go out when the model is free; questions with yes and no and files do not go this way. Runs through `api_timers._work`: what needs his yes is not done. Tests with a pretend model: `tests/test_phone_flow.py`. Real web mail: only he can try.

0.28.0 (night of 12-27):
- MODEL RACE: `core/race_pick.py` (what fits: MoE up to card - 2 GB + 40 % of main memory, dense only inside the card, real bits by size / number of parameters; list from unsloth, ggml-org, bartowski, lmstudio-community and the most talked about), `core/race.py` (list `config/model_race.json`, who won: better in one kind of work, or as good and a tenth faster; far behind after 6 tests = lost), `web/race_run.py` (one round; hangs in `web/idle_tests.py`, which does the testing), `static/js/race.js`. Only what the race fetched is ever removed. Not tried yet with a real download.
- `core/pointer.py`: path, speed and spot of the mouse; they follow from `input.way`.
- `core/selfcheck.py`: "Check Symphony"; also `{"do":"selfcheck"}` in the inbox -> `logs/selfcheck.json`. On his PC on 12-27: all right.
- Results of comparisons name the model now. The check of "school" no longer counts the backup folder.

## Another model in the middle of a job (0.29.0; OFF: `models.inside`)
`core/switcher.Inside`: before a step of a plan it asks whether the job of that step (its role) has a model that does it better; it changes only when at least `models.steps` steps in a row want it, and the model from before comes back at the end (`back()` in `web/api_agent._run`). `agent_loop.run(between=...)` calls it between two rounds. Tried with pretend models only.

## Questions with words, and the chat at its end (0.30.0, his word 12-28 00:15)
`static/js/askbox.js` is the one box for a question, in the chat and in "Waiting for you". `POST /api/agent/approve {id, ok, note, change}`: his words go to the model as a message of his (`steer.add`, his words alone before `__NOTE__`, so the security bot counts only them), and into the refusal (`agent_loop.refused`). change = not run, the model makes the changed call; that one goes past the rules anew. `POST /api/agent/why {id, ask}`: `approvals.why` asks the loaded model beside the chat with the last messages of that chat (`approvals._story`).
`static/js/follow.js`: when a card went away the browser moved the text, and that was taken for his scrolling up. Now only a move without a change of size counts as his, and the box is watched for changes of its height. Seen in Chrome at 700, 960 and 1920 before and after (`e2e/askc.py`).

## News of a version, and the memory of the model race (0.31.4, his words 12-28 18:46)
`version.json`: "news" holds the lines of THIS version only, "past" the ones before. Always by `python tools/news.py NUMBER "line" ...`. When a new version is out, he sees the lines of all versions he skipped.
`core/race.had`: families of models that were tested, failed or not wanted, kept in config/model_race.json "had", apart from the list (which keeps 60). The model it was packed from counts too (`made_of`), so another packing is not tested again. "Forget it" brings one back; naming it by hand always works.
`core/gguf_far.py`: reads the head of a file on Hugging Face: the table of words never goes on the card. Only for dense ones that are up to 5 GB too large by their file.

## Dictation that cleans up after itself (his words 12-28 20:08 and 21:49)
**A pause to think.** Fault: each piece between two pauses was written down ALONE, and alone the listener makes a finished sentence of everything ("a. possibility", "a benchmark. of"), and guesses a cut word without the words around it. Now (`core/voice_joins.py`, `web/voice_again.py`, switch `voice.join`):
1. The piece is still written down alone at once, with the words before the pause as a prompt; `core/tidy.py` (`stops`, `between`) takes a full stop away where the words show that the sentence went on.
2. As soon as no new piece waits, `POST /api/voice/again` listens to all pieces of the thought once more AS ONE (26 seconds at most, the sound stays in memory only) and that text takes the place. "Send it" waits for it. A second listening with far more or fewer words is not taken.
It ends (new thought) when he changes the text himself, says an order or "period", or is silent for 45 seconds.
Why so: joining only by rules leaves the wrongly heard words; the prompt alone helps little; only listening to it whole mends both, and it costs one short listening while he is silent. Measured 12-28 with Small, 18 short sentences of actors cut in the middle by a pause: pieces alone 17 of 102 words wrong and 8 sentences cut; with the prompt 14 and 8; listened to as one 0 and 0, in the same time as one piece.
**Second listening by a bigger model** (`voice.second`, off): Small gives the quick words, for example Large Turbo the better ones. It stands beside the quick one (`voice_server._two`) in normal memory. While it listens, a new piece waits.
**Clean-up** (`voice.tidy`, for other programs `voice.tidy_there`): off, light (`tidy.light`: words said twice, broken off, "you know" between commas), by the model. The model (`core/tidy_model.py`) is asked just before the message goes (`static/js/dictated.js`); in another program after each pause, there the light words stand first; with a kept window or "Paste" all is done before it is put there once. `core/tidy_check.py`: every word of the new text must stand in the old one in the same order, and no number, name, path, "not" or order may be missing, else the light text stays and he is told why. Not asked while the model works in a chat, or when there is code or a path with \ in it.
**As I said it**: `asis` goes along with every answer; a click below the box, or by voice "as I said it"; on a sent message it can be opened below it.
**Doubtful words** (`core/doubts.py`, `static/js/doubts.js`, switch `voice.doubts`): whisper-server's `verbose_json` holds `segments[].words[]` = {word (a piece of a word), probability}. `no_language_probabilities` must go along, else it takes nearly twice as long; a server that does not know it (`voice_server.rich`) gives only text, then nothing is marked. Under .5 a word that carries something is marked, "not", numbers and words such as delete, buy, send under .65, also when only the second listening heard them. Measured with hiss over the voice: 10 of 15 wrong words marked, and 12 of 151 right ones; in clear sound hardly any. So a mark is a hint, and no mark is no promise. The note for the model stands behind `__NOTE__`, so his own words stay his own words.
**Which one is best for my voice?** (`core/voice_race.py`, `web/api_voice_race.py`, `static/js/voice_race.js`, page Voice): no recordings of him existed (`my_voice.py` keeps rows of numbers), so he reads six lines. Seconds and wrong words for each listening model that is on the PC. Nothing is downloaded; the recordings stay only with his click (`runtime/voice/mine`).
NOT tried: Windows, his voice, a bigger model than Small, the real chat model for the clean-up (only pretend answers). The card is not used for listening: the program he has is the one for the processor, and the chat model fills the card.

## Updates, Symphony first (12-29)
`web/api_updates.tick` looks for Symphony before the parts, and "Install" for it works while a part is on its way (`_now["own"]`, apart from `_now["text"]`). The bar shows bytes against the size of the last download (`self_update` "size", "bytes"). A part that was updated without trouble says so in its own row for a week ("done"); no line with OK for it.

## "Waiting for you" and the pin (12-29)
The window was modal and locked the page behind it, the voice button too. It is a window beside the page now (`.beside`, `dialog.show()`). A window that was let go can be kept again by name (`dictate_pin.back`, "Again to Claude" in the menu of the voice button). NOT found: what took the pin away on his PC; opening the window did not, in a real Chromium.
What stands on a card: `core/held_words.py` (his picture of 20:01 showed raw `{'op': 'wait'}`). Which job, what he had asked for, what it wanted, why it did not do it alone, what a click does now. Steps with mouse, keyboard or browser ("moment") get no Allow later, one card for each job, and are left out after a day. "Show me the chat" goes to the place in the chat (`chat.js goTo(id, at)`): before, nothing was to be seen when that chat was open already.

## Voice commands help (0.39.0, his wish 12-29 21:12 and 21:13)
`core/said_help.py` is the one list of all spoken orders, by subject. It stands in three places: by voice ("voice commands help", "voice commands help delete"; a window beside the page, `static/js/voice_help.js`), in the menu of the voice button, and on the page Voice with a search. A new order in `said_orders.py` has to go on the list: `tests/test_said_help.py` says every example to the listening code and finds an order that is missing.
While he dictates into another program, Symphony comes to the front to show the list (`api_voice._front`).

## Results, and what is red (0.39.0, his words 12-29 21:03)
Page Jobs, Results: `core/job_results.py` keeps what each run of a job found (config/job_results.json), "New results (2)" stands above the chat list. A job ends its answer with RESULT, SHORT and ITEM lines (`job_form.order`), which are taken out of the text he reads.
Activity: every reason for red has a choice of its own (`activity_rules.CHOICES`): always, only when he did not ask for it, never. Timed jobs that were set up or taken away are not red as it comes.
The folder of a chat is made at the first file (`chat_folder.ready`), an empty one is swept away, and the question at deleting comes only when something is in it.
The voice menu drew itself anew about 11 times a second and swallowed clicks (mended in 0.38.2, `audio_menu.draw`): probably what made the pin seem to let go or not to take.

## A link he clicks comes to the front (0.39.0, his word 12-29 21:30)
`core/link_front.py`: opened by Symphony's program, which has no window, the browser stayed behind. The window whose title changed is brought up; went he elsewhere within these seconds, nothing happens. The model's own pages never come to the front. Not tried on his Windows by us.

## The box beside the chat (0.39.0, his word 12-29 21:32)
`core/activity_short.py`: files, websites, searches, programs, commands, one line each: how many, or the names when there are only one or two (the rest when he rests on it), and at most three kinds of red with a tick. It was the whole diary of the chat before and got longer with each step.

## The message box that shut itself (0.39.1, his picture in words 12-29 22:34)
`chat.js fitInput` measured the height of the text also while a settings page covered the chat: 0, and the box stayed at 8 pixels until the next letter. It measures nothing then, and CSS keeps one line at least.

## Names for chats (0.41.0, his wish 12-30 00:43 and 00:44)
`core/chat_name.py`: one short question to the loaded model; `static/js/chat_names.js` says when: 20 seconds into a long job, else after the answer, again after 4, 12 and 30 messages of his; two older chats that still have their first words as a name get one after each answer. A double click or F2 = his own name, it stays. The project made for the chat is named with it before the work begins (`chat_folder.begin name=`), and follows later (`follow`): its name always, its folder only while it is empty and nothing runs. Switch `app.names`.

## What pops up stays in the window (0.41.0, his word 12-30 00:47)
`static/js/on_screen.js`: `tip()` for every small i (drawn in the browser's top layer, so no card cuts it off; below the button or above it), `fit()` for menus. Use these for anything new that pops up. Looked at 270 of them at two window sizes: none outside.

## Why dictating and the settings stood still (0.43.0, his word 12-30 18:02)
Measured on his running copy: 4 ms, then 3.7 seconds of nothing, again and again. The page asks `/api/state` each second, and `core/fitreport.py` read the WHOLE llama-server log each time; the log grows until the model is loaded anew (60 MB after a day of tests), and searching it holds up every other thread. Now only the first 4 MB, worked out once and kept while they are the same; `ModelServer.tail_log` reads only the end. 60 MB: 2 to 4 ms. The log itself has no limit of size yet; it begins anew with each load.
Rule: nothing that the page asks again and again may read a file that grows from beginning to end.

## Who asks the model (0.43.0)
`core/asker.py`: each request of the app carries a header `X-Symphony-Asks: for whom|which part` (chat, timed job, test, from your phone; security bot, planner ...). `for whom` is a context variable that goes along into the threads of `core/live.py`; the part is found by the file that asked. `core/reqlog.py` keeps it, `core/apiproxy.py` does not send it on. Without it: "Another program". The API window shows it instead of the address, and "Show tests" hides the tests.
A new way to the model has to use `asker.headers()`.

## Windows and the size of the app (0.43.0)
vw and vh do not know the zoom of the app: `94vw` was 113% of the window. Always `calc(94vw / var(--zoom, 1.2))`. All dialogs looked at 1920, 960 and 700 wide: none outside.

## A version other people can install (0.44.0, his words 12-30 20:51 to 21:04)
- `Install Symphony.bat`, `Uninstall Symphony.bat`: a few lines for cmd, below the line `#PSSTART` the PowerShell 5.1 part. ASCII and CRLF only (`tests/test_for_others.py`). The installer gets `master` from GitHub, the embeddable Python 3.15.2 from python.org (fingerprint inside; it stands on two pages of python.org), pip and `catalog/python_extras.txt` (NOT needed by Symphony, only by scripts of the model). Run again = repair: only the program's files. `$His` there has to be the same as `self_update.KEEP`; a new folder of the program has to be named in the uninstaller.
- How it starts: Symphony.vbs -> python3152\pythonw.exe start.py (a waiting update is put in place, or taken back) -> main.py. The restart button goes through start.py too.
- `core/new_here.py`: the installer leaves config/new_here; the first start then puts chats and projects into Symphony's folder and begins with careful answers (CAREFUL). A copy without the mark, his, is never touched. A new row whose usual value is "go ahead" with something that leaves the PC belongs in CAREFUL.
- `core/report_problem.py`: a text for GitHub without paths, addresses, quoted words and names; he reads it first, nothing is sent.
- Tried: both scripts in a real PowerShell 7 on Linux with pretend downloads (15 checks); every page as a new user sees it. NOT tried: a real Windows. When Python changes: address, fingerprint, folder name (python3152 stands in many places).

## The help (0.45.0, his go 12-30 21:10)
`help/*.md`: one page each, with a comment on top: its name, which page of the settings opens it (`opens`), and the files it describes. `core/help_pages.py` reads them and makes "All settings" out of `core/options.py`; `static/js/help.js` is the window (search, ? beside the name of each page, ? at the bottom left). A page of the settings without help shows the settings and says so.
Keeping it true: `python -m tools.help_check` says which pages have to be read again because one of their files changed, and which are missing; `python -m tools.help_check NAME` ticks a page after somebody read the page AND its files (docs/HELP.md). Run it before each new version. Claude writes the pages, not the local model (his question 21:02). Order: what is used most first.

## Links to the front, again (0.45.0, his word 12-30 21:16)
Until then `link_front.after` gave up when any other window was in front for a blink, and nothing asked Windows for the right beforehand. Now `allow()` before the link is opened (Alt with a key that does nothing, AllowSetForegroundWindow), the usual browser is asked from Windows itself, and he is left alone only when he stays in a third program for a second. How it went stands in logs/app.log, "a link he clicked: ...". NOT tried on a real Windows.

## Thinking stays open while it is on the screen (0.58.0, his word 01-01 13:47; before 0.45.1)
`static/js/live_open.js`: page Appearance, "Thinking": closed, while it thinks (220 pixels high, shuts with the next part), until off screen (usual: full height, shuts when it lies a whole screen above), always. "Open tool steps" on its own, off as it comes. Both are kept in the browser. Nothing jumps: `steady()` takes the height of what shuts above off the scroll position; a click on a line that opens lets go of the end (`follow.js`).

## What is running, and timed jobs that got lost (0.49.0, his words 12-31 20:28 to 20:34)
His job of 8 PM never ran. Found by reading: `timers.due` wrote the next time down and took the job, and if the app was restarted while it waited or worked, nothing knew of it any more. Also, one fault in `ready()` dropped all jobs that were due with it. Now `core/timers_owed.py`: the job stays under "owed" in timers.json until it has ended, runs again after a restart (twice at most, then he is told), and `state()` says what it waits for (the model, a model test, the job before it). `timers.one` runs one job; a fault in it stops no other.
`turns.working()` and `turns.stop()`, `web/api_working.py` (GET /api/working, POST {stop}), `static/js/working.js`: shining chats, timed jobs above the list with an X, "Now:" at the job (`jobs_list.js`), names in the question before a restart, "idle" or "in flight" on the small bar.
A step that waits until he leaves the mouse alone leaves the line (`turns.PC`), so others have the model meanwhile. In a timed job the first mouse step in the job's own browser tab is sent back once with "use the tool browser" (`hands._spared`).

## The chat of a timed job (0.50.0, his words 12-31 21:03)
A run still works in a hidden chat `timer-ID-TIME` with an empty context. What he sees is the chat `job-ID` (`job_form.home`; choice at the job, "Where you see its results": own = usual, made, none). The page makes it when a run begins or he opens it (`chat.js jobChat`), with the last 20 results; it stands under "Timed jobs" while the job runs and until all is ticked off (`inList`). `core/job_runs.py` keeps the events of each run (30 days) and the files made or changed in the job's folder; `static/js/job_run.js` draws the card of a run and the live one; `core/sheet_look.py` shows csv, tsv and xlsx; `web/api_jobruns.py` opens only files that stand in a result. When he writes into that chat, the model gets the newest run whole and the older ones in a line (`history.js`).
Results are ticked off one by one (`job_results.waiting`, `seen`); opening the page Results ticks nothing off any more.
"Stop a run after" (`job_form.longest`, usual 180 minutes) ends a run that hangs.
Small bar: "N now" while the model writes (`reqlog._live`, pieces of the stream in the last 5 seconds), "idle" otherwise, and "avg t/s" over the last replies.

## Hidden chats, the run button, the version (0.51.0, his words 12-31 22:21 and 22:28)
`static/js/hidden_chats.js`, `old_chats.heads`: the chats in chats_old/, those he hid (`chat.js hideChat`) and those that left the full list. The chat of a timed job has no hide button, it goes by itself.
Over the message box: `job_run.js runBar`, GET /api/timers/of (its own job, one set up in this chat, one of the same project); `timers.run_now`: one that is switched off runs once and stays off.
The version stands beside the name (`__VERSION__`, web/server.py). Messages under Updates are a folded list of the last 7 days, nothing to click away.
Roles: "Seeing" (the model that looks; the choice stands only there, Computer use, Browser has a button to it). Plain chat and Compressor are only shown while one of them stands in place of Main. Talking moved to the page Voice (`roles.js talkingBox`).
CAREFUL: `node --check file.js` says nothing about faults in these files (they are modules); copy to .mjs first.

## Keep the headphones awake (0.52.0, his word 01-01 00:37 and 00:40)
Page Voice, off as it comes: `stay.on`, `stay.minutes` (15), `stay.level` (4 of 10; each step twice as loud, the hiss goes 2^(level-1) up and down of 32,767). `core/stay_awake.py` plays it with PlaySoundW (winmm) while `quiet.untouched()` is below the minutes; a piece of 65 seconds, begun anew each 60, so it follows the output chosen in Windows. `static/js/awake.js`: what it does right now, and "Let me hear it". The sound itself was never tried on a Windows PC by us.

## Results stand in the chat that made the job (0.53.0, his word 01-01 07:30)
Usual now (`job_form.shows`: made); any chat can be chosen at the job (`in_chat`), or a chat of its own, or none. `timers.homes`: is the chat gone or not known, it is the oldest chat of the same project. `chat.js moveRuns`: what stood in the job's own chat moves over, in its place by time, and that chat goes unless he wrote into it. A hidden chat comes back when a result arrives (`bring`). The number of results not ticked off stands at the chat (`job_run.js openIn`).

## Settings that do nothing now are folded away (0.54.0, his word 01-01 07:48 and 08:02)
`core/options_needs.py` NEEDS: setting, the one it hangs on, the answers that make it count (one is enough; a chain counts too). `opts.js rows(items)` draws a card: what does not count stands behind three dots at the row it hangs on, no line of text (his word: no junk text). Is that row on another page, the setting stays. Only what has NO effect is in the list: what can still count for one website or program of its own (well known, cookies of websites) is not. Switch `app.fold`. The search of the settings always finds all.

## Fewer settings (0.55.0, his words 01-01 08:28, 09:18, 10:04)
- `core/options_fixed.py`: FIXED (no setting any more: the usual value, whatever was saved), HIDDEN (works, but is set elsewhere), WAS (old names, for the search). The code behind them still asks `opt(...)`, so nothing else had to change; what belongs to `browser.mine` (site_mine.py, gone.js, extension/mine.js) is switched off by it and can be taken out one day.
- `core/options_needs.py` of(): `needs` (no effect = not on the page) and `below` (drop-down below its parent). `opts.js rows` draws both; the three dots of 0.54.0 are gone.
- Names: one or two words, no sentence; the explanation behind the i.
- Phone: "Only messages" is a set of its own (`own.view start`), its rows are hidden then. Quiet hours: two settings in one row.

## Dictating in the middle of a text (0.55.0, his word 01-01 09:18)
`core/caret.py around()`: the letters before and behind the cursor and whether something is marked, by UI Automation (text pattern), 0.35 s at most; None = the program does not tell. `dictate._put` asks it once, for the first words after a click: `lead` (blank, capital) is kept in `_s["lead"]` and fits every later version of the same words, so the better text after a pause does not lose the blank; `tail` puts a blank behind and the cursor back before it. Keys: `said_orders._key`, `dictate._keys` ("ctrl+shift+left x3"). In Symphony's own box the page presses them (`talk.js press`). Tests: `tests/test_caret.py` with a pretend box. NOT tried on a real Windows.


## The list of 29 (0.56.0, his answers of 01-01 11:49)
`core/options_fixed.py` GONE: no setting any more, the usual value in options.py is the fixed one; `clean(app)` takes saved ones out once at the start, turns "ask" of models.switch into On and "where I set it" of Ctrl+V into `clip: on` at those programs. About 130 settings are left.
- New: `important.on` (one switch; program files = all of the code map but tests), `keep.free` usual 50 GB, copies up to 500 MB, model files and disk images never copied (`watch.MODELS`), away after 10 minutes everywhere.
- Plans start at once; "show me the plan first" and the like in his message: `plan_text.hold`.
- New line: `manner.new_line`, Shift+Enter, Enter in Word, Excel and so on (`manner.OFFICE`). Ctrl+V: `typist.paste` off/on, at a program or website `clip`.
- Commands: at the time limit (from 60 s on) a command is no longer killed, the model is told and decides (`shell.LONG`).
- Pauses between searches learn for each place (`search_chain._slower`, config/web_pace.json).
- The race looks for slow models only when the role Planning is not on "whatever is loaded".
- Lessons: of one project only there (`project`, `lessons.adopt` for old ones), one that went along four times and did not help in half of them goes by itself. edit_file without old_text but with an empty or wrongly named one is refused: it had added the text at the end.

## What is known about a project stands with it (0.58.0, his word 01-01 13:47)
`core/know.py`, `static/js/project_know.js`, page Jobs, Projects. WHAT BELONGS TO ONE PROJECT STANDS ONLY THERE, as long as nothing else uses it (0.75.0, his word 01-02 00:33): notes (4-TOOLS), job flows (`flows.of_project`, `project_flows.js`), jobs, learned commands, test command, tools the agent made for it, what he allowed "In this project". The general pages (Roles, Job flows, Tools, Permissions) show only what counts everywhere, and say how many more stand in projects. A flow of a project that a tool, a role, a contact, a website, a connection or a timed job of another folder uses stands on Job flows too (`flows.elsewhere`). They go when the project is deleted (`project_drop`). Old notes that name a project or its files move to it once (`notes.sorted`). Timed jobs (`timers.project_of`: its folder, or the chat that made it; `tools_timers.projectTimers`) and the roadmap (`roadmaps.js`) too since 0.76.0 (his word 01-02 01:07); the page Timed jobs holds those of no project. When a project is gone, its timed jobs stand there again.
Gone as settings, always on: logins.save, logins.fill. The page Permissions stands in the group Security.

## The answer stands in the chat (0.60.0, his word 01-01 14:18)
`core/roles.py ANSWER` and the research steps (`stack_kinds.py`) say it to the model: what he asked for stands in the chat, a file only when he wants one or it is too long. When an answer is only "I made a file", the page shows the file itself (`file_links.answerInFile`). Files and addresses are links in answers, tool steps and results (`static/js/file_links.js`, `web/api_files.py`: opens with its program; what can run only shows its folder).

## A running job is a normal chat (0.61.0, his word 01-01 15:22)
Until now a run was a fold with its own little page, what he wrote became an answer of its own and waited until the job was over. Now `static/js/job_live.js`: the run stands open at the end of its chat (`live`, looks every 0.7 seconds at `/api/jobrun`), its parts are drawn by `reply.js`, the chat follows its end. It still works in a hidden chat of its own with an empty memory (`api_timers._work`).
- His words: `chat.js toJob` sends them to the chat of the run (`/api/chat/note`), `job_runs.event("said")` keeps them in their place. The send button stops the job when the box is empty.
- Questions: `/api/jobrun?here=1` says that he is there (window in front, mouse or keys in the last three minutes): `job_runs.there`. Then the question stays open and its time does not count as time of the run; otherwise no at once, as before. The security bot says yes to nothing there.
- The end: `job_run.js made`: a line, the steps folded, the result and the files always in sight. Was he reading further up, the steps stay open.
- FAULT found on the way: the model of the chat never saw a result that came after its last answer, because the saved history took its place. `transcript.since` puts it in. What a run did, step by step: `search_chats` with `run`.

## Phone times are fixed (0.69.1, his word 01-01 13:25)
`phone.wait` (30 minutes for his yes) and `phone.late` (60 minutes, then a message is old) are no settings any more: `options_fixed.GONE`.

## Short names, and an i at each setting (0.73.0, his word 01-01 23:42 and 23:43)
One or two words that sound like a setting, no description. What it does stands behind the i: `opts.row` puts it there at each row that can be set; only a row without a switch or box may show a short line, as it says how things stand. `tests/test_short_names.py` refuses longer names and settings without an explanation. Old names are kept nowhere (his word 01-02 00:33): who renames a row changes every text that names it, the help too. Only `options_fixed.RENAMED` knows them, by page, because his own order of a page knows rows by name (`options_fixed.layout` takes it along at the start). `ui_names.py` (kit) lists each page.
Inside sentences for the log the long words stay (`activity_rules.SAY`), only its page has short ones (`NAME`).

## Scrolling in the chat of a job (0.74.0, his word 01-01 23:47)
When a run ended while he read further up, its elements were thrown away and made anew from the server: the chat was empty for a moment and stood at its top. Now the same elements go from the running job into the card of its result (`job_live.talkOf`), and each new drawing of the chat keeps the line he reads where it is (`live_open.steady` around it, `chat.renderMessages`). Steps he unfolded stay so. Kit: `ui_jobscroll.py` (wheel, scroll bar, end of the run, "OK, seen", another chat and back).
