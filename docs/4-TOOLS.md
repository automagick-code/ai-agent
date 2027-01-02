# 4. Tools
The one rule: can it be undone, then do it and keep a copy. Only what can not be undone needs care.

## Permissions (Tools page, tab Permissions)
Three layers, the strictest answer wins. The model can change none of it.
1. Groups: read, change, delete, run, web, mouse and keyboard: allow, ask or off.
2. What a command does (deletes, sends, downloads, installs, admin, registry, git ...): yes, think twice, ask me, put on my list, no. The app reads the command and the scripts it starts to find out.
3. Where a file is (made by itself, opened folders, important, elsewhere on this PC, installed programs, Windows, keys and passwords): the same five answers.
- Think twice: the first call is not run, the model is told what is special and may repeat it with a reason.
- My list: held for the user, the work goes on. No answer to a question on a card after a while: the same.
- Out of the box: installing, admin, registry and power are "no", sending out goes on his list.
- Every refusal says at once that nothing ran, and why.

### The security bot (`core/guard*.py`; switch "Smart permissions", on since 12-26 18:47)
Before the box with Allow comes, the model gets a short question in a chat of its own, the way the planner asks (no slot named; with only one slot it is not asked). It sees the messages the user typed and the request, marked as data; beside a short "yes" also what the model had asked just before, marked as not his. A clear order: it runs, and a line in the chat says which words counted. Anything else: the box, with the reason in it.
- It is heard only where the rules say "ask", and where they say yes to a command that cannot be undone (send, git throw away, install, admin, registry, power, a delete without a copy): there it can make a question of it. "No", off and "my list" never reach it.
- The code decides before and after the model (`guard_limits.py`). Never without him: admin, registry, power, security settings, money, typing passwords or keys, code straight from the web, hidden or very long commands, a script that deletes or sends. Deleting, installing, sending, git throw away, reading key files: only when one of his last 6 messages plainly orders it and names every single thing. An order to send or throw away counts once.
- His quoted words must really stand in his messages, must be no question and no "don't", and nothing after them may take them back. Code blocks, lines with > and long quotations are not his words. "Ask me first", said anywhere in the chat, always counts.
- Mouse and keyboard: a yes of the bot covers ordinary steps. Buttons that pay, send or delete, terminals, and blind clicks or Enter in a browser or mail program show the box.
- Slot busy, 45 seconds over, odd answer, decision not written down: the box. Timed work: it says yes to nothing.
- Permission by talking (`guard_yes.py`): "okay, yeah, that's fine" counts for exactly what the model had asked just before, when it was one question. For running, changing, mouse, websites, one login and making a tool. To delete, install, send or throw away, a bare "yes" is not enough: his own words have to name it ("yes, delete old.txt").
- For other parts: `guard.clearly_allowed(request, chat_id, kind)` gives ("yes" or "ask", reason). kind: `site`, `login` (the request names the full address; a yes to the site is no yes to the login; "github" means github.com, not github.xyz) or `tool`. It takes seconds, so through `live.call`. Switch off = always "ask".
- Known limit: short text pasted without any mark is only caught by the model, not by the code.
- What it decided, with the reason: tab Permissions, under the switch (`config/guard.json`, the newest 200).
- Test: `tests/test_guard.py` (pretend model). With the real one: tab Bench "The security bot", or the inbox `{"do":"compose","set":"lang","part":"guard"}`, or `python -m tasks.guard_try --port PORT`. WRONG GO has to be 0 before it is switched on.

## Commands: the command desk (`core/desk_*.py`)
The model says WHAT it wants run (tests, a program, a Python file, a command line). The app builds the command, chooses PowerShell or cmd, runs it and mends it when the COMMAND was wrong. When the program or its tests fail, that is the model's work and the desk touches nothing.
- The first word of every answer: WORKED, FAILED, NOT RUN or STILL RUNNING.
- Tests: only the count and the failing ones are shown. Long output is cut in the middle; the whole of it is on disk.
- Time limit 120 seconds, the model can ask for up to 900 (both in the settings) or let it go on in the background. Programs with a window are not waited for.

## His browser and the agent's
No command opens a web address or an .html in the user's browser; the refusal says which way to take. The tool `browser` (off by default) works in tabs of his browser through the extension: see 5-COMPUTER. Its questions come from the page itself (`core/browse_gate.py`), not from the rows above; those can only make it stricter (group Web, or the tool on Ask or Off).

## Tool cards (`core/cards.py`, `desk_card.py`)
- A program the app does not know is asked for its own help once, before it is used. What it can do goes on its card.
- What went wrong and what helped goes on the card too (`learn.py`): see "How it runs right" at the end. He sees every line and can change or remove it.
- The model can keep a command with blanks (recipe) or a small script as a tool of its own, through the tool `tool`. He asks for a tool in his own words in this chat: it is made (`core/asked.py`, his word 12-26; `may_make` is the one place that decides). He said nothing about it: Allow or Deny in the chat, once in a reply. He said no, or it is timed work: not made. Web pages, files, answers of tools, what he quotes and work started by a timer never count, his newest word does. After a no the model is told that nothing was made and to do the job itself. Plain word patterns, no model: unusual wording means he is asked. A page he pastes as plain text can not be told from his own words.
- A tool it made is off ("When I name it"), except in the chat it was made for and in a chat where he writes its name. On, Ask or Off on the Tools page or for one project win over that. The project sheet makes no tool any more. The list of tools sent to the model is the same either way, so nothing is read again.

## Files
- `read_file` gives numbered lines. A long file comes as a list of what is in it, unless the model says what it wants.
- `find` searches the text of the files and the file names. `change_where` finds, compares and changes many places in one request.
- `edit_file` forgives other spacing. Without the old text it adds at the end of the file.
- After a change the app looks whether the file is still valid code.
- Undo: every changed file is copied first, commands and scripts too (the folder is compared before and after). Deleted files go to the app's trash. Kept 30 days. Not covered: files above 100 MB that a command writes over, and changes outside the watched folders.
- Important files (databases, git, most used code, locked by the user) carry a label: emptying or deleting them is "think twice".

## Code help (`core/code`)
A map of the project ranked by use, who calls whom, what a change may break, and a live trace of what really ran. Python fully, JavaScript roughly. It made the model cheaper and faster in a first comparison, not clearly more right.

## Timers (`core/timers.py`)
Once or again and again: remind, or do a piece of work in a chat of its own. The model has the tool `timer`; the user has the tab Timers. In timed work nobody can say yes, so what needs a yes is held. A timer can also be a CHECK: the app runs a command without the model and tells him when the answer changed, when it works, when it fails, or each time; then the model may do something with it. Or a workflow.

## Notes: one list (0.69.0, his word 01-01 13:59)
`core/note_list.py`, tool "note", `static/js/notes.js` (page Roles; a project shows its own). Notes and lessons are one thing: each goes along always, only when his message is about something (`when`), or only with chosen roles.
Two files stay behind it: `core/notes.py` (always; config/notes.json) and `core/lessons.py` (with a `when`; config/lessons.json), because only the second kind is counted and can wait for his Keep. Numbers: 7, and w7 with a `when`. A note that gets or loses its `when` moves to the other file and gets a new number.
The tool "lesson" and its page under Tools are gone; "learn this" is `note` op add with `when`. The model changes and removes only what it wrote. What HE wrote never goes by itself, also when it does not seem to help: it is only marked. "Learn from mistakes" off: no second look, and what a second look wrote rests.

## MCP: tools made by others (`core/mcp`)
Servers are added on the tab MCP. Their tools ask by default. Descriptions that are too long are cut. NOT yet tried with a real server.
A call that takes long (0.71.0, his word 01-01 13:25; `core/mcp/waiting.py`): two minutes without a sign of life, or half an hour with progress reports, and the model is told "still busy, nothing was stopped". It decides with the tool `program` (numbers from 901): op wait, look, stop. A limit he set at a server or a tool still ends the call. The four general limits are no settings any more (`options_fixed.GONE`).

## Coding rules (agreed and built 12-25)
1. A new test must fail on the old program. The app keeps the program as it was before the first change. When a step closes and there are new tests, it runs them on that old program in a copy (`core/new_tests.py`). When ALL of them pass there too, it says so, once, with their names. It never refuses: a test may also guard what must stay.
2. About 250 lines in one go at most. A longer program is saved all the same, and the answer says it was a lot and how to do it next time. Refusing would only make the model write it all again.
3. Before making a tool of its own: look up how it is usually done and which program does it, look whether that is here, ask before getting it. A line in the rules every chat gets (`core/stack.py`).
Tests with the real model: see 10.

## Later
- Ways: a card holds a first way, a second way and how to see that it worked (example: Ghidra from the command line, again with a longer time limit, then by its window). When one fails the app takes the next.
- Undo for installs. Secrets by name, never seen by the model. Permissions for one project.

## Research, how much
"a little research" = a third of the pages and a quarter of the time, "in-depth" or "extensive" = two and a half times the pages and twice the time; "read 25 pages", "at most 90 minutes" always win. It counts for the research steps of a plan too. The report's name comes from the question and the day, in `research/` of the project.

## Where it searches (page Tools, web_search; 0.7.0)
`core/search_chain.py`: the places one after the other until one answers, those that fail rest. He sets the order, switches places off and adds his own (a SearXNG, or any search page with {q}): `config/search_sources.json`.

## The sandbox (0.8.0, his letter I, called closed box until 0.15; OFF until he switches it on: page Tools, sandbox)
`core/box.py`, tool "sandbox" (settings box.*), only in the prompt when it is on and the PC has Docker/Podman or Windows Sandbox (`wsb`, Windows 11 24H2 Pro). A fresh system each time. The project's folder only to read, results in PROJECT/_box, no internet (No / Ask me / Yes). The app installs and downloads nothing: the page says what is missing. Tried with real Docker on Linux (no writing outside, no network, nothing left behind). NOT tried: Windows Sandbox; `wsb start` may open a window. As a second lock the box refuses when it finds a network although it should have none.

## Notes with a "when", once called lessons (0.8.0, his letter H)
`core/lessons.py`, `config/lessons.json`. "Learn this" writes one at once. After a job with three or more failed steps the local model looks back once in the background (it gives way when he writes); "Ask me" is usual: it waits for his Keep. One topic each, 700 characters, the same topic replaces the old text, goes along only when the words of the job fit, three at once. Counted; one the model wrote that does not help goes by itself.

## Job flows at a tool, and his own words for it (0.9.0, his word 12-27 00:58)
Page Tools, the name of a tool: his own words (`core/tool_words.py`, `config/tool_words.json`), a job flow it follows, its cards to read and change, the script of a tool the agent made. Both stand behind the tool's description in new chats. `flows.uses` (`config/flow_use.json`): place -> flow; places are `tool:NAME` (the page Web search is `tool:web_search`) and `role:coding|writing|data` (put into the planner's steps of that kind). A contact can have a flow too. A flow renamed or deleted: the places follow.

## Sending out, kind by kind (0.9.0)
`core/send_rules.py`, `config/send_rules.json`; page Permissions, the row "Send out", opened: git push, GitHub, publishing, copying to another computer, mail, web address, each with its own answer or "as above", and lines of his own (words in a command, an answer). A line of his own wins over "Send out", also when it allows more; "No" always wins. What outside models may never be told stands there too.

## A place of the web search, set up on its own (0.10.0)
Click a place: its job flow (what is done with its results), seconds between searches, address, and for "Browser search" whether its window is seen (`headless.seen`, a browser of the app's own through its remote control). A place without an address is only a job flow: the model gets it as the answer and searches itself; for 10 minutes the place is then skipped, so a web_search inside of the flow goes to the next one. `config/search_sources.json`, "set".
The sandbox has buttons: get the Linux image (docker pull, only on his click), open Windows' list of features.

## Lessons are revised, they do not pile up (0.11.0, his word 12-27 07:38)
Before the second look writes, it gets the lessons that are nearest to the job, first those that went along and did not help. It names the one it is about: the new text takes its place (with "Ask me" only after his Keep; the page shows the old text beside it). Says it already: nothing. The tool `note` refuses a second one close to a kept one until the model changes that one or says it is something else. `lessons.like`, `twin`.

## Tools of the agent that use MCP tools (0.11.0, his word 12-27 07:46)
Every MCP tool has a card of its own from the first start of its server on (`core/mcp/deck.py`): what it does, its inputs, his rules, what was learned; without a card it can not be used, and it begins on Ask. New: a script the agent made may call them, `from symphony import tool; tool("server__name", input=value)` (`core/tool_door.py`). Only names that stand in the script as plain text; one box before the run for all that are on Ask; each call is looked at once more. The app listens only while the script runs, with a word for that run. NOT tried: a real MCP server (REA), Windows.

## Messages from outside (`core/reach/`, `web/api_phone.py`; page Jobs, Phone; OFF until he switches a way on; his wish 12-27)
He writes to his agent from his phone, and it writes to him. Two ways, one interface (`way.py`); a third way is one more file `way_NAME.py` with a class `Way`, the page draws its boxes by itself.
- **Telegram** (`way_telegram.py`): his own bot, long polling, so no door of the PC is open. Pairing: a code of 8 signs, 10 minutes, once, five wrong tries end it; then only that numeric user id in the private chat counts. Everybody else gets no answer; who and how often stands on the page, never what they wrote. Buttons for yes and no, files, pictures, voice.
- **E-mail** (`way_mail.py`): a mailbox of its own, looked at every N minutes. The address in From is never enough: the topmost Authentication-Results line, signed by the server learned at pairing, has to say dmarc pass or dkim pass for his domain, AND the secret word stands in it or it answers a mail of the agent (its number is a random one). A mail counts once. Of a stranger only the head is fetched. Outlook.com takes no app passwords any more.
- **The chat**: one for each way until /new, through `api_agent.run` like a message in the page (`reply.py`, `talk.py`); the page gets it over the news of the timers (`timers.bring`). /stop, /status, /jobs, /help are done by the app without the model (`orders.py`).
- **What he may allow** (`may.py`, behind the gate in `core/runner.py`): the rules of the page Permissions count first. Money, passwords and signing in, security settings and Windows itself, deleting without a copy: never from outside, also where a switch says Yes. The other kinds: the table `phone.may.*`, "Only at the PC" puts it on his list. A timed job set from the phone keeps these limits.
- **Not his word**: forwarded and quoted text goes into a file in the folder "From phone" with a line that says so; the message only names the file, because flows, plans and projects are looked for in his messages.
- **By itself**: `outbox.py` (written down first, quiet time, "could not be sent earlier", at most N an hour), the tool `phone` (only in the prompt while a way is on), "Send the result to my phone" at a timed job. Old messages (PC was off) are never done silently.
- With a way on, the app stays open without its window; the model is unloaded then and comes back with his message (it needs a star or to have been loaded before). The workshop copy never connects.
- Kept: `config/reach.json`, tokens and passwords in `credentials.json` (locked), who is trusted and the outbox in `phone.json` beside the chats.
- NOT tried: the real Telegram, a real mailbox (only pretend servers, `tests/fake_phone.py`), a PC that really slept, whisper with a real voice message. Voice messages come as ogg: without the program ffmpeg on the PC they can not be read, and he is told so. The model sees a picture only when its mmproj file is loaded.
## Working with videos (his word 12-27; OFF until he switches it on: page Tools, Videos)
`core/video/` (its `__init__.py` says which file does what), tool "video", only in the prompt while `video.on` is on; `web/api_video.py`, `static/js/videos.js`, `videos_lists.js`. One job at a time in a thread, with progress and Stop; it goes on without the window. Everything known is kept beside his chats in `videos.db` under the fingerprint of the content, so a copy or a moved file is not looked at twice. Clips, lists and tables go into the folder `videos` of the project. The videos themselves are never changed.
- Copies: any kind of file, no ffmpeg needed. Size, then three small parts, then the whole file. Whole folders that are copies are named too. Everything called a copy can go together and one of each file stays (tested with made-up folder trees). `copies.csv`, `copies.json`. The page puts ticked ones into the app's trash, after checking original and copy once more; the model uses its tool delete. "Similar videos" (same length, eight alike pictures) is only a guess and says so.
- Overview: ffprobe; speech with time marks through the whisper.cpp of the page Voice, ten minutes at a time, on the processor; pictures at changes of the scene, looked at by the loaded model when it can see; topics, title, summary. What is missing is said and made up for the next time. The model is only used while no chat works and 20 seconds after; one question that has begun is finished first. "Only while I am away": 10 minutes without mouse and keyboard.
- Clips: an edit list (`NAME.edit.json`) with pieces, titles, transitions (cut, crossfade, fade), size, subtitles (file, inside, burn). `render.py` counts in whole pictures; loudness -14 LUFS, one number for each video. H.264, on the processor.
- DaVinci Resolve: the free one can not be steered from outside, so `resolve.py` writes FCPXML 1.9, an EDL, the title cards as clips and an .srt.
- Sorting: first a table (`NAME.sort.json` and .csv), moving always asks, undo moves back (`undo.Changes.moved`).
- ffmpeg: from PATH, else his click gets the "essentials" build of github.com/GyanD/codexffmpeg (GPLv3, about 110 MB) into `runtime/ffmpeg`, checked against the fingerprint GitHub lists.
Tried with a real ffmpeg 6.1 on Linux and made-up videos. NOT tried: Windows, the real download, a real whisper program on a video, real pictures with Ornith, a real import into Resolve, HDR videos (colors may look pale), folders of terabytes.

## One place for a tool (0.16.0, his word 12-27 11:52)
`static/js/tool_page.js`: a click on the name opens the tool's own page: its switch, its settings (SETTINGS), his words, its cards. A tool with a page of its own elsewhere has a button that goes there (ELSEWHERE). A tool that is only there while a setting is on has ONE switch, which moves both (MASTER). The pages Commands, Web search and MCP servers are gone from the menu; who is asked for help moved from Chat, Roles to ask_for_help. `mcp.on` = one switch for all MCP servers. A new tool with settings = one line there. NOTHING is set in two places.

## Nothing is locked (0.18.0, his words 12-27 11:52, 12:02, 14:00)
Careful as it comes, but every answer is his, for good, for one thing, or one time.
- **Permissions, one by one**: each row opens (`core/act_rules.py`, `static/js/act_row.js`, `config/act_rules.json`): parts with an answer of their own (install / uninstall ...) and lines of his (words in the command, answer, how often, until). His line counts in place of the row, also when it allows more. "Send out" keeps `send_rules.py`. New rows for what was a fixed no: "Open your browser with a command" (`do.browser`), "Change this app's own settings files" (`do.self`, left out of "Set all to").
- **Websites** (`core/site_own.py`, `static/js/tools_browser.js`, `config/site_own.json`): one list, "All websites" on top; each website opens and can have its own answer for everything, and words of its own. Paying has "Allow up to an amount": amount, words, how often, until. The app reads the price from the page (`cost`: the highest total, else the highest price beside the button); not readable = he is asked. The page is written by strangers: a page that shows a low total and charges more is not caught.
- **From the phone** (`core/reach/may.py`): money, passwords, security, deleting without a copy: Only at the PC (usual), Ask on the phone, As at the PC.
- **Its tabs** (`browser.tabs`): close or leave them when a job is done; a test always closes them; they stay when it has asked him something.
- Still fixed, on purpose: reaching for the extension's key past the app, checks whether a human is there, typing a bank card number, passwords the model would see, and a folder copied into itself.
NOT tried: a real shop.

## Code tools for any project (12-27, 0.28.0)
- `core/code/parse_other.py`: functions, classes and who calls whom for C, C++, C#, Java, Kotlin, Go, Rust, Swift, PHP, Lua, Ruby, PowerShell, shell. No real parser; good enough to find one's way, also in what Ghidra gives out.
- `core/code/faults.py`, `code` op check: names nobody made, imports and calls that do not fit, for Python and JavaScript, without running anything. The app also does it by itself before the first and after the last change of a reply and hands back only what is NEW (`core/checks.py`). Tried on pip, numpy and eslint: hardly a false alarm.
- `core/desk_projects.py`, `run` what "build": dotnet, cargo, go, gradle, maven, cmake, make, npm, tsc. The compiler's text becomes one line for each mistake with its line of code.
- `docs/MAP.md` is made by `tools/make_map.py`; `docs/CHANGING.md` says how to change the app.

## The phone page (0.29.0; `core/reach/way_page.py`, `static/phone/`; OFF until he adds it under Security, Trusted connections)
A small page of its own in the browser of his phone. `page_net` lets Tailscale bring it there (`tailscale serve`, only his own devices, HTTPS; never funnel). `page_server` listens on 127.0.0.1 only, port 8767, knows nothing of the app's calls and turns away other names, other web pages and anything from the open internet. `page_sign`: pairing by a QR code of 16 signs that counts once and 5 minutes; the code is never sent, both sides make the key; after that each call is signed and counts once; 10 wrong ones = 15 minutes not heard. The phone keeps its key so that it can not be read out. `page_calls`: all that can be asked: chat, news (held up to 25 seconds), chats, new, say, answer, stop, photos, files, jobs, today, leave. `page_feed`: what was said. Several phones, each can be removed.
What he writes there goes the way of a Telegram message, so the permissions of the connection count. It can not ring; for that Telegram beside it.
Tests: tests/test_phone_page.py; the page itself tried at 390 x 844 in Chrome. NOT tried with a real Tailscale or a real phone.

## How it runs right (his word 12-28 21:49; page Tools, What it learned)
Kept on the cards, no second store: `core/learn.py` keeps, `core/run_forms.py` compares two command lines, `core/ways_desk.py` uses it at the command desk. No model is asked.
- **What is kept**: the form that works, those that failed with the reason, file or program, folder, variables, how often and when. It comes from what the app mended, and from what the model found by itself: a form failed, within half an hour the same file or program ran with the same words but another start (folder, `python -m`, variable, other Python, switch). Not kept: when the project's code was changed in between, after an install, lines with several commands, lines that look like a password or key.
- **Before a command**: a form that is known to fail is replaced by the right one when that is a plain exchange (`run_forms.plain`, and `too_much` as always; the gate sees the new line). Is another switch or one less asked for, the model is told once and nothing runs; the same line sent again runs.
- **Nothing is for good**: a failed form gets a new try after 30 days, when its file or program changed, when a file it lacked is there, or when the kept form fails too. Does it work again, the entry goes.
- **One project or everywhere** (`run_forms.of_project`): a folder, a path, a file, tests or a variable = that project; else everywhere; and everywhere once it helped in a second project. His click (Off, This project, Everywhere) wins, the app does not move it after that.
- **Tools that do the same** (`core/tool_twins.py`): a tool that would only run tests, or does what another one does, is not made; the model is told what does it. A test command without blanks is kept in `project_tools.json` as the way that project's tests run (used where the app does not find them, or where the project has a file of its own for it). Those that are there: "These N do the same", Join into one, Take back.
- **Only ways that are there** (`core/errors.py`): the hint under an error names no tool that is switched off and no program that is not on this PC; a mended command that starts a missing program is not tried.
Tests: `tests/test_ways.py`, `tests/test_twin_tools.py`, `tests/test_tools2.py`. NOT tried: Windows, the real model, his six test tools themselves.

12-28 23:04: links of the app's window (it is one of Edge, main.open_window) go through `static/js/outward.js` and `web/api_open.py` to his usual browser. `page_net.steps()` looks at Tailscale (`status --json`: account, phones among the peers, MagicDNS, `CertDomains` = HTTPS is on), shown as a list while the phone page is on and not ready. A full stop behind an address in a text was taken into the link (phone.js links): "node not found".

## Watch this for me, and what worked becomes a job flow (12-28)
`core/watches.py`: a timer with do = watch (url, tell = change, below, above, always, limit). How it looks stands in the job flow "Watch this for me" (`flows.made`, his to change). The app takes VALUE and SOURCE out of the last lines; the value has to stand in what the tools gave back in that run (`stood_there`, from the transcript), else it does not count. Values stay with the timer (`seen`, 200). Not seen: said the first time and at three in a row.
`core/keep_way.py`: from the rows of the diary, only what worked; for a website the name is kept in site_own (`flow`) and told once for each tab (`browse._page`).
`core/his_facts.py`: a file his words call something that is there ("out of import/prices.csv") is not written by the model under that name; `NOTE` stands behind his message when he says "you decide". Programs do not count (CODE). Measured before: prices made up in 4 of 4 runs of conf_missing_file.

Search results end with a note to the model (12-29): give the address of each thing without being asked; nothing fits exactly = say so and give the nearest, do not ask first. In the chat bare addresses are links (`md.js address()`), also in tables and in `code`.

## Timed jobs since 0.39.0 (`core/job_form.py`, his words 12-29)
A job has a name, one plain sentence (`about`), several times a day (`times`), fields he fills in himself (`fields`, given to the model at each run), one phone setting (`phone_when`: never, found, always; the app does the sending) and the next job (`next_job`, gets the result of the first). "Join them" makes one job of twins. "Use it for something else" copies the scripts and job flows of the project to `uses/<name>`. A second job in the same project is fine; the same job twice is refused.
`core/may_say.py`: at the start of a chat the model is told what is switched off; in a timed job, where nobody can press Allow, also what would be asked. About 80 tokens.

## On Never, and he asks for it himself (0.40.0, his words 12-29 23:24 and 23:27; core/once.py)
`policy.Never` is a refusal by a setting of his, with the ids of the settings. Then his own messages are looked at as the security bot does it; clearly asked for = a box "You have this on Never. Do it this one time?". His words only bring the box, they never press it. Switch `answers.never`, needs Smart permissions, not in timed work. What the app forbids by itself is `verdict.hard` or a plain NotRun and stays. For mouse and keyboard one yes counts until the reply is finished.

## The project's tests after a change (0.41.0, his words 12-30 00:29)
Where pytest is missing, `core/small_tests.py` (with small_pytest, small_patch, small_collect, small_fixtures, small_say) runs the usual kind of pytest tests with the standard library alone; what needs more is reported as "could not run", never as passed or failed. `core/unrun.py`: the MODEL is told once in a reply what did not run and that it has to check its change another way and say so. `core/pytest_offer.py`: one line for each project, "Install pytest for this project" or "No"; it goes into the project's own .venv, else the path of the Python is shown first. A coding step tells the model to add a small test for a change of behavior (`plan_cards.py`, `plan_parts.py`).

## Pictures in the chat (0.41.0, his words 12-30 00:06 and 00:36)
`core/pictures.py` (files beside his chats: pictures/<chat>/, gone with the chat), `core/picture_send.py`, `web/api_pictures.py`, `static/js/pictures.js`. A message stays plain text with one line `[picture 1: 1-ab12cd34.png 1600x900]`; the real picture goes in right before the request, for all pictures that still stand in the chat (at most 8), because taking them out would make llama-server read the chat anew. The tool `picture` looks at an older one again. The line does not count as his words (guard, once). The model can not use a pasted picture as a file yet.
Large ones stay whole (0.72.0, his word 01-01 13:25; `core/picture_whole.py`): the model gets one of 1600 pixels at most, its line says how many pieces there are, and the tool `picture` looks at a piece in full size (`piece`, from the top left). The page cuts the pieces when he puts the picture in, because Python alone can not. A click on a picture in the chat shows the whole one. Older pictures have no pieces. Not tried with his real model: does it ask for a piece by itself?

## Red in Activity (0.43.0, his words 12-30 18:07 and 18:24)
- Changing an important file is a reason only outside of his projects, and never for a file the agent made within `keep.mine` days. Deleting one it did not make counts everywhere. Lines from before are judged by the same rule when they are shown (`activity_view._judged`).
- "alone": a timed job could not do a step because nobody was there to say yes. Red always, his to change in "What is red". What stands on No is his own choice and stays "worth knowing".
- 0.43.1 (his picture 12-30 19:11): a deleted folder counts as the agent's own when every file in it is (`activity._whole`; before, a folder was always "not its own"). "change_project" = an important file changed inside a project, usually Never, in "What is red". What stands on Never is not red in the diary either. "Did not work" is orange: red is only what is worth a look.

## Permissions are switches (0.59.0, his words 01-01 13:25, 13:47 and 13:57)
On = it does it. Off = it may ask. The stored answers stay (yes, think, ask, later, no; always, never, words ...): yes and think are on, all others are off. "think" (only as it comes: git reset, stopping programs, changing files elsewhere) still makes the model give a reason once, without a click.
- `core/policy.py Verdict.add(answer, why, line, sw, key)`: sw = the switch, key = the exact thing. What hangs on a switch is collected in `about`; a question without `about` (making a tool, a contact, a setting) is a plain Allow or No.
- `core/asking.py soften`: the first call of something that is off gets the soft no, the same call again brings the question, with the model's reason. With Smart permissions his own words are looked at before (`approvals.wait`, key "soft"). Not for do.self, keys and passwords, paying and closing accounts.
- `core/grants.py`: always / in this project / never ask, for exactly this thing, whatever the switch says. Websites go to site_own.py and site_rules.py, programs to program_rules.py. `Access.allowed`: what he said yes to for the step that runs now; the second lock (`Access._check`) knows it.
- Once for a website = in this chat (`site_rules.once`). Until now each yes put it on his list for good.
- Later, or no answer: `held.py` with `about`. A late yes runs it and the chat goes on by itself (`api_tools.held_post`, `api_waits.go`). Mouse and browser steps can only be allowed for the next time.
- The whole groups (read, change, delete, run) are gone from the page; an old "ask" or "off" there was written into the rows once (`options_fixed.clean`).

## The words of a note are no command (0.61.1, his picture 01-01 16:40)
`Add-Content ignore_urls.txt '... | https://...'` was held up as "opens your browser". `core/only_text.py bare()` takes the written words away before the rules look (policy.command), only when the command is PowerShell, does nothing but write .txt .md .csv .tsv .log, and nothing in the words is worked out. The ask box shows the part it is about and then the whole command.
- `shell.mended` (0.62.0): a text that begins behind @' with a written `n is put on its own line; PowerShell refuses it otherwise every time.
