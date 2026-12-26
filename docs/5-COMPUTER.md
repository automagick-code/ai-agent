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

## Three ways (agreed and built 12-25)
| He says | Name | It does |
|---|---|---|
| nothing, or "without the mouse" | any | presses buttons, ticks boxes and fills empty fields through Windows itself, also in a window that lies behind; the mouse only where a program can not do that |
| "with the mouse and keyboard" | hands | only mouse and keyboard, at computer speed |
| "like a human", with the computer, a window or typing in the same message | human | the mouse moves slowly enough to watch, typing at a person's speed |
The app reads his words itself (`hands.heard`); they count for that chat until he says something else. Without words the setting `input.way` counts (Settings, "Using programs with a window").
Files, commands and web pages have their own faster tools; the model takes those unless he asks for the mouse.
A filled field is read back; when the text is not there, it is typed instead. Password boxes stay refused in every way.
The human way is for watching along and for old programs that can not keep up. It is not built to get past websites that check for bots.

## Results
Practice window without a model: 13 of 13 in each of the three ways (12-25). Real model filling in a form: 4 of 5 (it took "the red square" for the red X).

Real programs, with the mouse (12-26): Calculator 1234 x 56 right at the first try, 2 minutes. Paint: a rectangle and a line drawn and saved as a picture, 10 minutes; it drew ahead of its steps and began again once. A program with unsaved work is no longer stopped at the first word.

## Later
- Teaching: he does a task once, the app keeps which buttons and what was typed (never places on the screen, never passwords), the model makes a working plan with blanks out of it.
- A button "type my clipboard into the window I click next".
- The browser: his own running browser can only be used by screen and mouse. A separate browser profile without passwords and cards would be the safe way. His wish of 12-20 is his own browser. OPEN.
