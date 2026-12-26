# 5. Using Windows programs
The user's own browser is his alone: mouse, keys and commands never go there (`core/his_browser.py`, his word of 12-26). It is known by its program (Chrome, Edge, Firefox, Brave, Opera, Vivaldi ...), not by its title. Commands and scripts that would open a web address or a local .html/.svg in it are refused, and the model is told which way to take. This holds also while the agent's browser is off.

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
A filled field is read back; when the text is not there, it is typed instead. Password boxes stay refused in every way. The one exception is the tool `browser` with a kept password (below); mouse and keyboard never type there.
The human way is for watching along and for old programs that can not keep up. It is not built to get past websites that check for bots.

## The agent's own browser (built 12-26, OFF until he switches it on: Tools > Browser)
A visible window of the Chrome, Edge or Brave of this PC, with an empty profile of its own in `config/agent-browser`. It says that a program steers it; nothing hides that. Reading and searching (6-RESEARCH) do not need it and are not limited by its list.

| File in `core` | Job |
|---|---|
| own_browser, devtools | starts it; random port on 127.0.0.1; every connection through `webguard` (no address of this PC or the home network) |
| own_page, own_page_js | one tab for each chat: read, press, fill. Runs beside the page's scripts, which can not reach it |
| browse_gate, browse | the tool `browser`: what he is asked, then exactly that one step |
| site_rules | the websites of this chat; exact name or a part of it, no look-alikes; a page that sends on to another website is stopped before it loads |
| click_rules | what a button does, from its words and what stands around it (seven languages; when it can not tell, he is asked) |
| pass_store, pass_import | the locked passwords; taking them over from a CSV file he exported himself |
| my_details | name, e-mail, phone, address for forms |
| own_hands | mouse and keyboard in this window (`computer`), with the same rules |
| job_pages | pages the job made itself, and servers it started |
| browser_yes | his yes in the chat, through the security bot (`guard.clearly_allowed`) |

Rules
1. A new website: a box in the chat, or no box when the security bot finds his clear yes in his own messages. It counts for that chat. The page Tools > Browser shows what was given and takes it back; after that he is asked in the box again.
2. Paying, sending, posting, an account, terms, deleting, confirming: always the box, whatever the settings and the bot say. A yes is for one press of one button as it stood there. No answer = not done; nothing goes on "My list".
3. A kept password: the app types it, only on its own website (exact name, https, checked in the page in the moment of typing), only into a password box, never in a frame, only with a tick. The tick comes from the page or from his yes in the chat. The model knows only the name. Page texts, errors, titles and boxes are searched for the password (also as it stands in an address or in code) and it is blotted out. A picture of the window is refused while a password can be seen.
   The usual way: he signs up or signs in himself in the agent's browser (Tools > Browser, or "open your browser at ..." in the chat; `core/by_hand.py`). The profile stays signed in. When he sends off a password there, a bar on the app's page asks "Keep this login for the agent?"; yes = locked, with the tick. Until then it is only in memory, ten minutes at most. While he works there the model can do nothing in that browser; "I am done", or closing the tab, ends it. Logins in a second window (sign in with ...) or in a frame are not noticed: the small form "Add a login" is for those. The file with the passwords of his own browser is an extra.
4. A new account: the app makes the password, keeps it, and types it; his yes in the box is the tick.
5. A check for humans: never solved, never got around. The job stops, the window comes to the front and he does it himself.
6. Cards and identity numbers are not kept and not filled in. No files are sent, nothing is downloaded.
7. Pages the job made (.html, .svg inside its folders) and http://localhost of a server it started open without asking and all their buttons may be tried. They come from a small server of the app that knows only that folder; there is no file:. With the browser off `web_fetch` reads such a page with its path.

What this does not do: the lock is the one of Windows for this user, so a program running as him could open it. The app refuses commands and scripts that name the store or the browser's port, but that catches mistakes, not every trick.

Tried 12-26: with a real Chromium on Linux against made-up websites (`tests/test_browser_real.py`), without a window and with a stand-in for the lock. NOT yet tried on Windows: the lock itself, the window, Edge and Brave, mouse and keyboard in it, a real website, the real model.

## Results
Practice window without a model: 13 of 13 in each of the three ways (12-25). Real model filling in a form: 4 of 5 (it took "the red square" for the red X).

Real programs, with the mouse (12-26): Calculator 1234 x 56 right at the first try, 2 minutes. Paint: a rectangle and a line drawn and saved as a picture, 10 minutes; it drew ahead of its steps and began again once. A program with unsaved work is no longer stopped at the first word.

## Later
- Teaching: he does a task once, the app keeps which buttons and what was typed (never places on the screen, never passwords), the model makes a working plan with blanks out of it.
- A button "type my clipboard into the window I click next".
- The agent's browser: recorded ways of working (macros). A copy of his own browser was left out on purpose.
- He can not read a password the app made; he uses "forgot password" on the website. Showing it to him once would be possible. OPEN.
