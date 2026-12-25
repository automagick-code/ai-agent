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
PLANNED (agreed 12-25): the app chooses by itself, for each model, the version its settings need. Default the one in use; another one only when a setting needs it or a speed test showed it is faster; always shown, never silent; can be fixed by hand.

## Speed test (Settings page, part Speed)
Runs by itself, one try after the other: plain automatic first, then where the experts of the model go, reading block size, guessing ahead, threads, other llama.cpp versions. Each is measured the same way (reading, thinking, code, plain text, tool calls), each kept only when clearly better. A crash or too little memory is only a failed try. Can be stopped and goes on later. Quick: about 10 minutes, full: about 50.
Nothing is changed by itself: button "Use the fastest settings from the speed test", and a way back.

| Test | Result for Ornith 35B Q4_K_M on the RTX 3060 |
|---|---|
| 12-21 quick, 32,000 | 34% faster than plain automatic |
| 12-25 full, 100,000, q8_0 | 31% faster: reading in blocks of 2048, two tokens guessed ahead by the model's own helper layers. His settings before (guess repeated text) were 7% slower than plain automatic |
Switched on 12-25. Old settings: archive, `settings/`.
Guessing ahead pays only when enough guesses are right; how many differs by kind of text and is measured, there is no fixed number.

## How the server behaves (for whoever builds here)
- Reading again is what costs: about 600 tokens a second, 1,200 with the settings above. Switching between chats is cheap.
- This kind of model can only go back to certain points, so text that was sent must not change. One deep clearing is better than many small ones.
- Changing the list of tools in the middle of a chat makes it read everything again.
