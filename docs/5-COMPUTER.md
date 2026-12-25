# 5. Using Windows programs
Built 12-25: the tool `computer`. Files: `core/hands.py` (what is allowed and how), `desktop.py` (windows, mouse, keys, pictures), `uia.py` (the names of buttons and boxes, asked from Windows directly).

## How it works now
1. It asks Windows what is in a window: names, kinds and places of buttons and boxes, as text, each with a number.
2. The model names one ("click 7", "type into Name"). The app finds it, moves the mouse there and does it.
3. Only when a program names nothing (games, drawings): one question about a picture of the window, beside the chat, so no picture fills the chat.
4. After each action the model sees what changed.
Typing can be slow and a little uneven, like a person (`slow`).

## Safety
- Group "Mouse and keyboard" on the Permissions tab: ask (default, one yes for a whole reply), allow, off.
- He moves the mouse or holds Esc: everything stops.
- Password boxes and the app's own window are never touched.
- It never acts in a window it was not told about, even when another one comes to the front.

## Three ways, chosen by what he says. PLANNED (agreed 12-25)
| He says | It uses |
|---|---|
| "do this on my computer" | the fastest that works: commands, then pressing buttons directly through Windows without the mouse, the mouse last |
| "... with the mouse and keyboard" | only mouse and keyboard, at computer speed |
| "... like a human" | mouse moving visibly, typing at a person's speed |
A default for this stands in the settings. The human way is for watching along and for old programs that can not keep up. It is not built to get past websites that check for bots.

## Results
Practice window without a model: 13 of 13. Real model filling in a form: 4 of 5 (it took "the red square" for the red X).

## Later
- Teaching: he does a task once, the app keeps which buttons and what was typed (never places on the screen, never passwords), the model makes a working plan with blanks out of it.
- A button "type my clipboard into the window I click next".
- The browser: his own running browser can only be used by screen and mouse. A separate browser profile without passwords and cards would be the safe way. His wish of 12-20 is his own browser. OPEN.
