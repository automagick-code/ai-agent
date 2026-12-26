# 7. Models, settings, llama.cpp, speed
## Settings of a model
- `catalog/*.json` lists every setting the page offers. Values come from: this model, else all models, else llama.cpp's own default. The page shows where a value comes from.
- Anything else goes into the box for extra arguments. The box wins over the page.
- Before a start every flag is checked against the help text of the llama-server that is used (`flagcheck.py`), and after a new version all saved settings are checked again.

## Find settings on the model's page
Reads the model's Hugging Face page, the page of the model it was made from, and linked guides, the way they look when finished. Shows every set of settings found there with its line and address; nothing is ticked by itself. Context and memory settings are the author's, for his PC. Pictures with settings can be read by a model that can see, after a click.
Tried 12-25 on Ornith 35B and Qwen4 35B: right, after two mends (.6 is 0.6; a temperature of 22 was the weather).

## llama.cpp versions
Side by side in `runtime/`. The App page looks for new ones, downloads them (checked by their fingerprint) and switches. Here: official b12774 (in use) and Unsloth b13683-mix-ca6b126 (since 12-25, starts, all saved settings work with it).
When a model's page uses a flag the version in use does not have, a note says which version has it.
Which version runs a model (`core/engine.py`, built 12-25): the one in use; another one that is here when a setting of this model needs it; or the one he chose for the model (Settings page, "llama.cpp version"). A speed test that finds another version faster switches it for that model only. What was chosen and why always stands on the Settings page and in the name of the loaded model.
A version that does not use the graphics card is never chosen by itself. 12-25: Unsloth's download came without three files of NVIDIA, started without a complaint and ran on the processor only. The app now asks each version whether it sees the card, takes missing files from the other version, and says so when that does not help.

## Speed test (Settings page, part Speed)
Runs by itself, one try after the other: plain automatic first, then where the experts of the model go, reading block size, guessing ahead, threads, other llama.cpp versions. Each is measured the same way (reading, thinking, code, plain text, tool calls), each kept only when clearly better. A crash or too little memory is only a failed try. Can be stopped and goes on later. Quick: about 10 minutes, full: about 50.
Nothing is changed by itself: button "Use the fastest settings from the speed test", and a way back.

| Test | Result for Ornith 35B Q4_K_M on the RTX 3060 |
|---|---|
| 12-21 quick, 32,000 | 34% faster than plain automatic |
| 12-25 full, 100,000, q8_0 | 31% faster: reading in blocks of 2048, two tokens guessed ahead by the model's own helper layers. His settings before (guess repeated text) were 7% slower than plain automatic |
| 12-25 full, 100,000, again with both versions | 43% faster with the same settings and the model copied into main memory (`--load-mode none`). That one copy gave 3% the first time and 13% the second: not sure, and it takes 20 GB of the 32 GB. Not switched on |
Switched on 12-25: the settings of the first full test. Old settings: archive, `settings/`.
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
