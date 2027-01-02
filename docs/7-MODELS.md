# 7. Models, settings, llama.cpp, speed
## Settings of a model
- `catalog/*.json` lists every setting the page offers. Values come from: this model, else all models, else llama.cpp's own default. The page shows where a value comes from.
- Anything else goes into the box for extra arguments. The box wins over the page.
- Before a start every flag is checked against the help text of the llama-server that is used (`flagcheck.py`), and after a new version all saved settings are checked again.

## Find settings on the model's page
Reads the model's Hugging Face page, the page of the model it was made from, and linked guides, the way they look when finished. Shows every set of settings found there with its line and address; nothing is ticked by itself. Context and memory settings are the author's, for his PC. Pictures with settings can be read by a model that can see, after a click.
Tried 12-25 on Ornith 35B and Qwen4 35B: right, after two mends (.6 is 0.6; a temperature of 22 was the weather).

## llama.cpp versions
Side by side in `runtime/`. The App page looks for new ones, downloads them (checked by their fingerprint) and switches by hand; what goes by itself stands under Updates below. Here: official b12774 (in use) and Unsloth b13683-mix-ca6b126 (since 12-25, starts, all saved settings work with it).
When a model's page uses a flag the version in use does not have, a note says which version has it.
Which version runs a model (`core/engine.py`, built 12-25): the one in use; another one that is here when a setting of this model needs it; or the one he chose for the model (Settings page, "llama.cpp version"). A speed test that finds another version faster switches it for that model only. What was chosen and why always stands on the Settings page and in the name of the loaded model.
A version that does not use the graphics card is never chosen by itself. 12-25: Unsloth's download came without three files of NVIDIA, started without a complaint and ran on the processor only. The app now asks each version whether it sees the card, takes missing files from the other version, and says so when that does not help.

## Updates (App page, part Updates; built 12-26, his design)
Tested with a pretend release service and pretend programs only. NOT yet tried with a real download or on Windows.
- Parts: llama.cpp official and from Unsloth (each only when it is in use) and whisper.cpp. Each has one switch, "Update by itself". As it comes: on for whisper.cpp and for the llama.cpp that runs the starred model or that a model has as its own version; off for one that is only here. Off = he is told, with a button "Get it". Python, the models and the app's own code are only shown.
- Once a day (not in the first 24 hours on a PC; "Check now" works at any time) the newest version is fetched beside the old one while everything goes on: official release page over https, same kind of file as now, fingerprint. Then it is asked for its version, its `--help` and whether it sees the graphics card. No model is loaded for this and none is unloaded.
- It is used from the next start of the app on, before the model is loaded. Then its flags are compared with the old one's and with the saved settings: a flag with another name is changed, one that is gone is taken out and named in the line on the page. Other names are only taken from what the programs say themselves (another spelling of the same flag, "use --x" in the help) and the list in `flagcheck.py`. A setting of the page whose flag has a new name moves into the box for extra arguments. What the old version refused too is left alone, and so are the settings of models with another llama.cpp.
- Not used: wrong fingerprint, does not start, lacks a flag the app itself needs, does not see the card, or renames a setting for all models that the other llama.cpp in use does not know. The reason stands on the page, and that version is not fetched again. No net, half a download, no room: again the next day.
- "Go back": the old version and the settings from before, except what he changed himself since. The app does it by itself when the first model after the update does not start.
- Stay: the version in use, the one before, and one that waits. Only versions the updater fetched itself are deleted. whisper.cpp stands in `runtime/voice/program-<version>`; `use.json` names the one in use.
- Good to know (12-26): llama.cpp brings out several versions a day (about 750 MB, Unsloth about 400). GitHub calls nearly all of them, and the ones of whisper.cpp that have files, "pre-release", so that is no reason to skip one.
Files: `core/updates.py` (what is here, what is new, fetching), `updates_flags.py` (settings), `updates_switch.py` (use, back, clear away), `web/api_updates.py`, `static/js/updates.js`. Kept in `config/updates.json`.

## Speed test (Settings page, part Speed)
Runs by itself, one try after the other: plain automatic first, then where the experts of the model go, reading block size, guessing ahead, threads, other llama.cpp versions. Each is measured the same way (reading, thinking, code, plain text, tool calls), each kept only when clearly better. A crash or too little memory is only a failed try. Can be stopped and goes on later. Quick: about 10 minutes, full: about 50.
Nothing is changed by itself: button "Use the fastest settings from the speed test", and a way back.

| Test | Result for Ornith 35B Q4_K_M on the RTX 3060 |
|---|---|
| 12-21 quick, 32,000 | 34% faster than plain automatic |
| 12-25 full, 100,000, q8_0 | 31% faster: reading in blocks of 2048, two tokens guessed ahead by the model's own helper layers. His settings before (guess repeated text) were 7% slower than plain automatic |
| 12-25 full, 100,000, again with both versions | 43% faster with the same settings and the model copied into main memory (`--load-mode none`). That one copy gave 3% the first time and 13% the second: not sure, and it takes 20 GB of the 32 GB. Not switched on |
Switched on 12-25: the settings of the first full test.
Guessing ahead pays only when enough guesses are right; how many differs by kind of text and is measured, there is no fixed number.

## Outside models as advisers (built 12-26, tried only with pretend services, never with a real key)
Bigger models on the internet answer in TEXT; the local model does the work. Page "Outside help" (`static/js/outside.js`, `web/api_outside.py`). Everything is off until he turns it on: a service, a role, and each project (chats without a project have a switch of their own). Nothing set = nothing changes anywhere.
| File in `core` | What |
|---|---|
| outside | the switches (`config/outside.json`), which row may be asked and what is still missing |
| outside_keys | the keys, locked by Windows (`secret_box`), in `config/credentials.json`; the page sees "set" and the last 4 characters |
| outside_send | one question to OpenRouter, Anthropic, Google Gemini or any OpenAI-compatible address |
| outside_chain | the next one when one refuses; a busy one rests; the list "What was sent" (`outside_sent.json`, beside the chats) |
| outside_clean | takes out keys, passwords, e-mail addresses, his user name and lines of files the model has read |
| outside_text | the question, and the answer as advice of a stranger |
| outside_help, outside_plan | the two roles: see 3 (helper) and 8 (architect) |
- A role has one model; the rows under it are asked only when it refuses. Only OpenRouter's `:free` models and addresses at home count as free; every other model has to be ticked "may cost money, I want it".
- He sees the exact text each time and says yes. "Send without asking" and "lines of files may go along" are switches of a project, off. A chat that uses other projects needs all of them on. On a timer nobody is there to say yes, so nothing is sent unless the project may send without asking.
- A key never follows a redirect, and http:// is only taken for this PC and the home network.
- LIMITS: the cleaning finds what looks like a secret, not every one. Commands and scripts that name the key file or open the lock are refused, but that catches honest mistakes, not a disguised script: it runs as the same Windows user.

## How the server behaves (for whoever builds here)
- Reading again is what costs: about 600 tokens a second, 1,200 with the settings above. Switching between chats is cheap.
- This kind of model can only go back to certain points, so text that was sent must not change. One deep clearing is better than many small ones.
- Changing the list of tools in the middle of a chat makes it read everything again.

## Contacts: whom the agent can ask, and how (12-26, his wish; page "Outside help")
A list he makes himself (`core/contacts.py`). Each contact takes anything: a model with a key, or plain instructions of his ("open this website, paste the text there, bring the whole answer back") that the local model carries out with its own tools.
- Used in three ways: as the helper, as the architect, or by name in a chat ("ask NAME ..."; tool `ask_contact`, only there when a contact is ready).
- "Said first": his text in front of every question to that contact. He changes it as he sees how the answers are.
- He sees the exact text before it goes out (a project can be set to "send without asking"). For a contact with instructions his yes also counts for pressing "send" on that contact's own website, once, and only while exactly that text is all that is filled in there.
- An architect with instructions can not be asked before the plan: the plan is made as always, and the first thing the local model does is ask it and mend the plan.
- Many AI websites forbid programs in their terms (Perplexity does); the page says so, a key is the way that is allowed. He decides for each contact.
Tested with pretend services and a pretend model only.

## Which model for what (12-26, his plan F; page Models, "Which for what")
`core/model_roles.py`. A role is a text file (name, about, tests, counts): `catalog/model_roles`, his own in `config/model_roles`. Every test that keep_testing runs leaves a line with the model that did it (`%LOCALAPPDATA%\Symphony\role_results.jsonl`, both copies read it), so the table fills without changing models.
Since 12-29 a role has a line `short:` and is judged by the short tests alone (next part); the long ones in `tests:` stay for finding faults in the app. For a role of his own without `short:` the old way counts. Score: only tests both models did, the last three runs of each; closer than 5 points is equal, then the faster one wins where speed counts; for the security bot one wrong yes in those runs and the model is out. Broken off tests do not count.
Before two models are compared for real: the settings of the maker first ("Find settings on the model's page"), then the full speed test, then the tests of the role ("Test this first"). CHANGING MODELS BY ITSELF IS NOT BUILT (his word 20:06: leave it off, test it on its own).

## Short tests: which model is better, and is that sure? (12-29; page Models, Model management, "What each model is good at")
Why: of 43 long tests run at least three times with one model 22 were always 100%, the others jumped between 59 and 100. One question, one answer, checked by plain code, 109 cases in seven kinds (planning, troubleshooting, coding, facts, rules, writing, tools). Everybody gets the same three seeds of each.
| File in `core/short` | What |
|---|---|
| bank, gen, `plan_1` ... `tools_2` | the cases: a function that makes question, checker, a right answer and wrong ones out of a seed |
| sandbox | runs a model's code: own process, empty folder, 10 seconds, no net, no programs, no files outside. An audit hook, no wall against malice |
| ask, `web/short_run.py` | one question as the app asks (the model's own thinking, at most 1,500 tokens of it, 2,400 for hard ones), and the run: gives way, goes on where it stopped |
| store, table, calib, report | `%LOCALAPPDATA%\Symphony\short_results.jsonl`, what counts today, what says nothing, the words |
| score | Wilson's range beside a score; two models by an exact sign flip over cases on the same questions, 5% split over two looks (3 seeds, 8 seeds) |
- "Better" only when it is shown. Else "No real difference", then the faster one is taken, unless it is 5 points weaker. When it is close (4 points or more, not shown) both get five more seeds, then it stops.
- Troubleshooting: a made-up cause costs half a point, "can not be told" where it can be told 0. A guess pays only when it is right more than one time in three.
- Put aside by themselves: always right or always wrong with every model (two models, ten answers at least), or a coin toss for all. They stand on the page; a new model gets them once, and one other answer brings them back.
- The race: "better at something" shares the 5% among the kinds, and all short tests together count as one more kind. "Could go" needs more than "no difference shown": the other one may not look 5 points weaker either.
- What it can tell (`python -m tests.short_sim`, pretend models): 60 against 80% right is found 8 times of 10 in one kind, 60 against 70 only 1 of 4, but 7 times of 10 with all kinds together after three rounds. Equal ones are called different in 2 to 4 of 100.
- `{"do": "short", "kinds": ["trouble"], "seeds": 5, "again": 1}` in the bench inbox; every wrong answer with its question in `logs/short_tests.md`. A question that was changed throws its old answers away by itself; after mending only a checker: `{"do": "short", "judge": true}`.
NOT tried with a real model: how hard the cases are is a guess until the first runs.

## Several outside models at once (12-26)
`outside_chain.several`: contacts by name ("Ann and Bob", "all"), or the switch at the Helper. At most four, one box with the one text, the answers one below the other; one that fails does not take the others along.

## Changing the model by itself (0.8.0; OFF as it comes; page Models, Which for what)
`core/switcher.py`: Off / Ask me / By itself. Only at the start of a job: the loaded model names the kind of work, the table or his own choice (`config/model_choice.json`) names the model. Not in the middle, not while another chat works, not in tests or timed jobs, not when the other copy holds the card. When the new one does not start, the one before is loaded again. Tried with fakes only: the first real change is to be tried with him. Test of both judgements with the real model: `{"do":"compose","set":"lang","part":"learning"}`.

## Model library: a page of the app's own (0.12.0)
`static/js/hub_detail.js` + `readme.js`: name, facts, files (here / Download), and the description drawn by the app (Markdown and harmless HTML, nothing else). `hf.card`, `/api/hf/card`: kept in cache/hub_cards, shown at once, renewed after a day. The live page of Hugging Face is the second tab. A model whose name Hugging Face does not know says so instead of "page not found".

## Tests while he is away (0.12.0, switch models.idle, OFF)
`web/idle_tests.py`, only in his copy and only while the workshop is closed. Away = no mouse, keyboard or model for 15 minutes, no download, no timed job due (one in the future does not count). Each model: quick speed test, then the tests of the kinds of work it has not done. He comes back: broken off, his model is loaded again. A model that does not load is noted (config/idle_tests.json), a test without a result is tried twice. Tried with pretended servers; NOT on his PC.

## Connections: other programs (0.13.0, his word 12-27 09:09)
Page Models, Connections (`static/js/links.js`, `web/api_backend.py`). For others: the fixed address http://127.0.0.1:8137/v1 (`core/apiproxy.py`, was there already). From others: `core/other_backend.py`, a pass-through that stands where the own llama-server would stand, with key, model name, /health and /props; only addresses on this PC or in the home network; the workshop gets it through model-yours.json like any loaded model. Off as it comes. Tried against small servers of our own; NOT with the real Unsloth Studio, LM Studio or Ollama.

## Model management: one page (12-28, his words 20:08 and 21:49; page Models, Model management)
`static/js/manage.js`. From top to bottom: his models with what to keep, something newer, the race, settings and speed of one model (`speed.js`), what each is good at test by test (`best.js`). The places these had before (the page Model race, the lower part of Model settings) are gone; Model settings has a button that leads here. Searching and downloading stay in the Model library.
| File | What |
|---|---|
| `core/model_compare.py`, `web/api_manage.py` | The table. "Could go" only when ONE other model did the same tests, is as good or better at every kind of work, better at one at least, and writes at least 90% as fast. A model that sees pictures is only beaten by one that sees too. Tests or speed missing = "Not compared yet". The star always stays |
| `core/model_origin.py`, `web/model_away.py` | HARD RULE: the app itself only deletes what the race fetched (`by_app`). Unknown = his. A download of his in the Model library makes the whole model his. His click is `by_him`: one size alone, or the folder when it is the only one. `tests/test_manage.py` looks that nothing else deletes models |
| `core/race_marks.py`, `core/race_chance.py`, `web/race_order.py` | Who is next in the race: newer generation 8 points, out for less than a month 5, benchmark numbers up to 10 either way, what he is after 6. Only the same benchmark name with the same setting is compared, only out of a hundred, and in a table only the model's own column or row. Kept a week in `cache/model_marks.json`. No numbers = the page says so. It is only the order; his own tests decide |
| `core/model_news.py`, `web/model_watch.py`, `web/model_renew.py`, `web/api_model_news.py`, `static/js/model_news.js` | Something newer, see below |
| `core/page_guides.py` | Guides linked on a model's page: at most three, one step, text only, 600 KB, only huggingface.co, the makers' documentation and llama.cpp on GitHub. Each set says for which model, file and day it counts; what is not clearly about his model has no recommended box and stands under "Not recommended" |

Something newer (setting race.newer: Off, Tell me as it comes, Fetch and test). Once a day beside the other updates, only in his copy. (a) The fingerprint of each file against the one Hugging Face names; a file is hashed once, in the background, and only when size and version do not say it already. (b) The newest version of the same family that fits goes to the top of the race's list.
A new file on trial lies in `Symphony new files` in the models folder, has its own name in the list and gets his settings of the old one. As good (within 5 points) and at most a quarter slower in the same tests: it is moved beside the old file, takes over the name, the settings and the results. The old file stays on the disk until he presses "Delete the old file"; "Go back" uses it again. Worse: only the trial's folder is deleted, and that file is not offered again.
With "Fetch and test" a newer version that is as good or better than the starred model also gets the star.
"Try it" in the race now also works while the race stands on "Only suggest" or "Off".
NOT tried: the real Hugging Face (all pages in the tests are pretended, also the shape of the answers with fingerprints and dates), a real model on trial, Windows (moving a file of 20 GB, links in the folders of Hugging Face).

## The memory-saving start (12-29, his word)
`core/lean.py`, switch `models.lean` (on). For what nobody chose. MoE: `--load-mode mmap` BY NAME and `--moe-cache-fit` (Unsloth's program picks the sizes). Without mmap by name its MoE cache locks the experts into main memory: 27 GB in use instead of 9 with Qwen4 (his numbers; the words "-lm mmap does not pin them" stand in its llama-common.dll). Qwen4's table (`per_layer_token_embd`): `--lazy-mode on` and `=CPU`. Dense: nothing is added, llama.cpp's auto fit fills the card. What he placed by hand always counts. Does the cache not load: `config/lean.json` "bad", and it is loaded once more without (`web/api._without_cache`). NOT measured yet on his PC: the speed of `--moe-cache-fit` with mmap.
Speed test, rules 2 (`speed/session.RULES`): begins from there, `apply.use` leaves the reading settings alone (it had wiped them), nothing that takes over 2 GB more main memory is kept, no "whole model in memory" any more. Older results: state "old". `models.floor` (20 tokens per second): the verdict for models that spill over. Reckoned for his RTX 3060: 20 tokens per second leave room for about half a GB outside the card with a dense model of 10 GB; not measured.
Why experts all in main memory: his five tests of 12-21 to 12-25 with Ornith: placed by hand 4% at best, all in memory with a cache 25% more writing, 19% less reading.
Memory before speed (0.38.1): 0.7 to 2 GB more is kept only when at least 15% faster. Slow dense models: `race.slow` is on now, planning tests only; `race_run.judge` keeps one that is 10 points better (`race.worth`) and writes at least 2 tokens per second (`models.floor_plan`).

## What fills the main memory (12-29 21:31, his question)
`{"do": "memory"}` in the bench inbox writes logs/memory.json (`core/ram_use.py`): for the model's program what is its own and what Windows only keeps because it was read from the file (mmap). It only looks.

## The race: not reached is not lost (0.51.0, his word 12-31 22:21)
One hang-up of Hugging Face in the middle of a download counted as "failed" for good (`race.had`). Now a download goes on where it stopped (`hf._whole`, 40 rests without a new byte, 2 minutes at most each), `hf.lost` tells the line from the model, `race.later` puts it back into the line (1 hour, then longer, a day at most), `race.mend` brings back those given up before. The list is three lists: tested and lost, not for this PC, did not work. What is unfolded stays open (`opened`): the page is drawn anew every few seconds.
What is tested and compared: `race_run._doing` (the test that runs now, also of his own models), `race.table` and the `lines` of those that are done.

## The page Tests (0.57.0, his words of 01-01 08:02 and his go of 09:18)
`static/js/tests.js`, `tests_own.js`, `web/api_tests.py`; it replaces short.js and the fold in Model management. Now, next, all kinds of work with every question, the right answer and what each model said.
- His own tests and kinds: `core/short/own.py`, file short_own.json beside the answers (both copies read it). Ids `<kind>.own_...`; own kinds `own_...`. They are put into `bank.CASES` and `bank.KINDS`, so everything that runs, counts and shows works as for the others. Own kinds do not count in "Everything together" and belong to no role.
- Whole kinds can be off: `kinds_off` in short_cases.json.
- New kind "screen", Programs by sight: 17 questions (`screen_1.py`, `screen_2.py`), 32 pictures drawn by `tasks/draw_programs.py`. Draw only what changed (`python -m tasks.make_short_pics CHROME files,dialog`): a picture drawn anew is a new question.
- NOT BUILT: tests that the app designs itself in a loop with his model (keep what tells models apart, drop the rest).
- The speed test (`speed.js`): two numbers, one sentence, one button; all tables under "Details", the rarer buttons under "More choices".

## A model for one job, one flow, one kind of step (0.70.0, his word 01-01 13:25)
- `core/model_for.py`: chosen at the timed job (timers.json, `model`) or at the job flow (`config/model_choice.json`, `flow:NAME`; moves along when the flow gets another name). Job before flow before role. Loaded before the work, back afterwards; does another chat use the card then, it comes back after that. His choice counts also when "Switch models by role" is off. `web/api_agent.run`, `with_model`.
- By role (`core/switcher.py`): only when the work is longer than the change. At the start the model says whether the job is long (`look`); inside a plan the steps ahead times the time of a step are held against loading there and back (`worth`; measured times in `config/model_loading.json`). Also for a model he chose at the role.
- FOUND: every load took a new port, and a reply under way went on talking to the old one. So a change in the middle of a reply could not work. Now `api.load` takes `port` and keeps it (`launch.same_again`). A model with its own `--port` in its custom text still breaks that.
- Not tried with real models on his PC.
