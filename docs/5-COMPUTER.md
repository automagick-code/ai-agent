# 5. Using Windows programs
His browser: no command opens it, and mouse and keyboard work there only in the tab of the job, through the extension (see below; `core/his_browser.py`). It is known by its program (Chrome, Edge, Firefox, Brave, Opera, Vivaldi ...), not by its title. Commands and scripts that would open a web address or a local .html/.svg in it are refused, and the model is told which way to take. This holds also while the agent's browser is off.

Built 12-25: the tool `computer`. Files: `core/hands.py` (what is allowed and how), `desktop.py` (windows, mouse, keys, pictures), `uia.py` (the names of buttons and boxes, asked from Windows directly).

## How it works now
1. It asks Windows what is in a window: names, kinds and places of buttons and boxes, as text, each with a number.
2. The model names one ("click 7", "type into Name"). The app finds it, moves the mouse there and does it.
3. Only when a program names nothing (games, drawings): one question about a picture of the window, beside the chat, so no picture fills the chat.
4. After each action the model sees what changed.
Typing can be slow and uneven, Natural (`slow`).

## Safety
- Group "Mouse and keyboard" on the Permissions tab: ask (default, one yes for a whole reply), allow, off.
- He moves the mouse or holds Esc: everything stops.
- Password boxes and the app's own window are never touched.
- It never acts in a window it was not told about, even when another one comes to the front.

- His list of programs (`core/program_rules.py`, page Other programs): allow, ask, never. Known by the file of the program, not by its window.

## Three ways (agreed and built 12-25)
| He says | Name | It does |
|---|---|---|
| nothing, or "without the mouse" | any | presses buttons, ticks boxes and fills empty fields through Windows itself, also in a window that lies behind; the mouse only where a program can not do that |
| "with the mouse and keyboard" | hands | only mouse and keyboard, straight and quick |
| "in natural mode", "type it naturally", with the computer, a window or typing in the same message | natural | Natural: the mouse goes in a bend at a speed he can follow, letter by letter with random pauses |
The app reads his words itself (`hands.heard`); they count for that chat until he says something else. Without words the setting `input.way` counts (Settings, "Using programs with a window").
Files, commands and web pages have their own faster tools; the model takes those unless he asks for the mouse.
A filled field is read back; when the text is not there, it is typed instead. Password boxes stay refused in every way. Signing in goes through the tool `browser` (below).
The natural way is for watching along and for old programs that can not keep up. It is not built to get past websites that check for bots.

## Working in his browser (12-26, his word 15:21; OFF until he switches it on: page Browser, programs)
"I want to do everything in my normal browser and have the agent get some of that carryover, but not all of it." So: no second browser. A small extension of the app (`extension`, loaded once by hand) lets the model work in tabs of his everyday Chrome, Edge or Brave, with his logins and extensions. Chrome does not let programs steer the normal profile from outside, so an extension is the way. (A separate browser with a locked password store was built the same day and taken out again, f3531b3.)

| File | Job |
|---|---|
| extension/worker.js | asks the app every 20 seconds or sooner for an order (127.0.0.1, key of its own), does it in the job's tab |
| extension/page.js | inside the page, in a world the page can not reach: read, number, press, fill. Password and card boxes: only "filled" or "empty" |
| core/bridge, web/api_ext | orders out, answers back |
| core/ext_lock, extension/lock.js | the lock of that line: `extension/pair.json` holds a code that is good once; out of it both sides make a secret that is never sent. Every question and every answer is signed; an order without the right sign is thrown away. Kept in `config/browser_line.json` (locked by Windows) and in the extension's own storage. Not stopped: a program with his rights that reads the browser's storage |
| core/his_tab | one tab for each chat |
| core/browse_gate, browse | the tool `browser`: what he is asked, then exactly that one step |
| core/site_rules | the websites: ONE list for all chats (may work there / and sign in / never) |
| core/click_rules | what a button does, from its words and what stands around it (seven languages; when it can not tell, he is asked) |
| core/browser_yes | his yes in the chat, through the security bot |
| core/his_hands | mouse and keyboard in that tab |
| core/my_details, browser_list, extension/fields.js, learn.js | what goes into forms: remembered from the model's filling in, from his own typing, or taken from the browser's list. ALL OFF as it comes (his word 20:06). Several values: he is asked, his choice counts for that website |
| core/logins | passwords for websites and programs, page Keys. `browser` op password / new_password, `computer` op password: the app types them, only into a password box of the website or program they belong to. The model never sees one |
| core/job_pages | pages the job made itself |

Rules
1. A new website: his words in the chat (security bot on) or the box. It goes on his list (his word 16:03: one list for the app, none for each job), after that he is not asked. "Never" wins over everything.
2. The job's tabs stand in a green group "Agent" and do not come to the front. Such a tab can only show websites on the list: any other address is stopped before it loads, also when a page sends on to it. `here` = the page he has in front of him; that tab is not fenced, its address is looked at before each step.
3. Signing in: his browser puts its kept login into the form, the model presses the button. Asked once for each website (his words, the box, or his list). The press is a real one (`chrome.debugger`, the browser shows a bar for that moment), because browsers hand a kept password to a page only after one.
4. Paying, sending or posting, an account, terms, deleting, confirming: for each HE sets what is enough (page Browser, programs): Ask, Smart permissions (the security bot reads what he wrote in the chat; unclear = the box), Allow or Never (names of 22:11). Cookies: a row of their own, usual = only the necessary ones (it is told to press "reject"; where a page offers no choice it accepts). `browser.rules`: his own lines, the model reads them with every page. Usual: his words, only paying asks. No kind is fixed to "always" (his word 12-26 18:47: words like always and never make new faults; everything needs a way to turn it off). A yes is for one press of one button as it stood there.
5. A page that has a robot check does not stop the job any more; the model may make accounts. It goes on with the rest; the one box "I am not a robot" he presses himself (it stands in a frame the extension does not read).
6. Cards and identity numbers are never typed. Passwords only by the app itself, from page Keys; on a website the same yes as for signing in, for a program a box each time (a switch at each one turns that off). A new account gets a made-up password (16 characters, one "!", both his to set), kept before it is typed. An extension can not press "Save" in the browser's own window: he does that once, then the browser fills it in for him. No files are sent. Private windows are not touched.
7. Mouse and keyboard (`core/his_hands.py`, his word 15:44) work in his browser too, but only while the extension is connected, only in the tab of the job, and with all the rules above: what is under the mouse and what has the keyboard is asked from the page before each press. Address bar, tabs and menus of the browser are not used; what needs his yes goes through the tool `browser`. No command opens his browser.
8. Pages the job made and http://localhost of a server it started open without asking, in a tab that does not come to the front.

Not possible: the small windows of other extensions, frames inside a page, PDF files, the browser's own pages.
Tried 12-26 with a real Chromium against made-up websites, 36 of 36 (`tasks/browser_real.py`). NOT yet tried: his own browser, a login his browser keeps, a real website, the real model.

## Results
Practice window without a model: 13 of 13 in each of the three ways (12-25). Real model filling in a form: 4 of 5 (it took "the red square" for the red X).

Real programs, with the mouse (12-26): Calculator 1234 x 56 right at the first try, 2 minutes. Paint: a rectangle and a line drawn and saved as a picture, 10 minutes; it drew ahead of its steps and began again once. A program with unsaved work is no longer stopped at the first word.

## Later
- Teaching: he does a task once, the app keeps which buttons and what was typed (never places on the screen, never passwords), the model makes a working plan with blanks out of it.
- A button "type my clipboard into the window I click next".
- Recorded ways of working for websites (macros).

## Passwords and forms, website by website (0.7.0, his word 12-26 22:53)
- Kept by itself: passwords the app makes up. What he types into websites himself is not taken; he puts it in on the page Passwords, where he can show, copy, change and remove each one.
- After an account was made, `core/save_bubble.py` presses Save in the browser's own small question (Windows, without the mouse; only then, only a small window of a browser that speaks of a password). Off: Passwords, "Press Save in my browser".
- `extension/fill.js`: a small key in the password box on websites with a kept login; fills in only after his own click, only https.
- Forms (`core/my_details.py`, `config/form_sites.json`): each website is asked for once, yes or never; "All I let it work on" ends the asking. Everything is off until he switches it on.

## What one website may get (0.9.0, his word 12-27 00:58)
Page Computer use, Browser, Forms, "What it gets": from where (filled in by the model, typed by him, the browser's list) and for each kind of field: what it remembers, leave empty, one exact value, something else. `my_details.limit / own`, `config/form_fields.json` (locked). The page Programs holds the one switch for mouse and keyboard and the list with exceptions.

## Type my clipboard (0.10.0; OFF as it comes; page Computer use, Programs)
`core/typist.py`: his keys (Ctrl+Alt+V) type this PC's clipboard letter by letter into the window in front. Esc, the same keys, or another window in front stops it. Never in the workshop, for Windows gives a key to one program only. Through Moonlight, Ctrl+Alt+Shift+V in Moonlight itself types the OTHER PC's clipboard. Not tried on his PC yet.

## Letter by letter (0.13.0, his word 12-27 09:09)
`computer` op type: `letters: true` (one letter after the other, speed input.speed), `clipboard: true` (the user's clipboard instead of text; the model does not see it). `manner.letters`: programs whose own "How it types" is letter by letter (before 0.29 a list of its own). His own key: `typist.where` = listed: only in those programs. So a job flow can say "type my clipboard into X, letter by letter".
How it types (0.65.0): Instant or Natural, `input.speed` is the average and each pause is random around it; what a new line is (Enter, Shift+Enter, a blank), for one job in words (op type: speed, style natural or instant, new_line). `typist.rest`, `typist.line`.

## Instant, Mouse and keyboard, Natural, for each place (0.29.0, new names and fewer settings 0.65.0)
`core/manner.py`, `config/manner.json`: way (any = Instant, hands = Mouse and keyboard, natural = Natural), type (quick = Instant, natural = Natural), speed, enter (and put: how dictated words get into a program). The group `input` counts everywhere; a program has its own; for pages: the website, then the browser ("All websites"), then everywhere. Path, pace and spot follow from the way: Natural = bend, normal, another spot; else straight, quick, the middle. Old answers (`manner.BEFORE`: even, range) are read as Natural; saved paces and pauses go at the start (`options_fixed.REMOVED`). What he says in the chat ("in natural mode") counts before all. `Manner(k)` answers one thing, `typing()` how letters are typed (None = at once).
`hands.Hands.window` takes the manner of the window anew. In the tool browser (`his_tab`) nothing changes with Instant; else the way there, the spot and the time the button is held go along with `click`, and letters go with the order `type` in pieces of at most 60, so he can stop it. The extension (1.4) types with real keys and looks before EACH letter whether the box still has the cursor; password and card boxes are refused as with fill. At most 4 minutes for one box, a longer text goes faster. His clipboard key follows the program in front too (`typist.usual`).
It is for programs and pages that lose letters or need a real mouse, and to watch along. A check that asks for a robot check stays his (`own.human`).
Tried in a real Chrome 12-27 (letters, new lines, a rich box, spots, stolen cursor). Not tried on his PC yet.

## One way after the other, and what worked is remembered (0.31.0, his words 12-28 00:24 and 00:31)
`core/ladder.py`, called in `runner.execute`: web_fetch or web_search failed: the answer names the next way (tool browser); steps in the browser failed: op look, then `computer` with mouse and keyboard. `web.ladder` = stop, browser or human. A command that asks a page on this PC (curl localhost) and fails: first look at the page as the user does. Each hint once in ten minutes.
`config/site_ways.json`: a way that worked after the one before it had failed (within an hour) is kept for the website, with the reason; `before()` then does not try web_fetch there. After 30 days a learned one is tried anew; what he set stays. "human" also sets the manner (`manner.of`). For programs nothing is learned: there the mouse takes over by itself each time a button can not be pressed directly.
`browser` op look (`browse._seen`): the extension (1.5) takes a picture of the tab (`shot`), the loaded model looks at it beside the chat. Not when a password can be read on the page. With Natural each opened page is looked at.
`browser.place`: tab (behind, group Agent), window (one window of the app's own, never taking the front), front. Tried in a real Chrome. Not tried on his PC.

## Everywhere without asking, and what it did there (0.32.0, his word 12-28 20:08)
`browser.sites` = yes (usual), words, ask: may `op open` go to websites that are not on the list? `site_rules.may_open`, `site_rules.fence` (the extension 1.6 then blocks only the "never" ones). A name with letters that only look like others is still asked, and so is his OWN tab (op here). All rows for paying, sending, signing in stay.
`core/site_visits.py`: config/site_visits.json, 300 websites, 40 steps each: opened, searched for, pressed, wrote into (only the name of the box). Shown when a website is opened in the list.
`extension/page.js looks()`: search boxes, filters, sorting lists do not make a page "dirty", so the next unknown button is not taken for sending; not in a form that also has a message, mail or password box.
`click_rules`: "account" (make) and "close" (close an account, usual: ask).

## A step in plain words, and buttons without words (12-28 21:49)
`core/did.py`: browse.py notes each step while it does it (`access.did`), activity.py takes it: the sentence is the line in Activity and the first line in the chat (`say` in the event `tool`). `site_deed` = the button counted as something (click_rules.KINDS), red when he was away; `site` and `site_first` are never red. Before, the website of a step was never known (tab.url is a function), so his words never counted as naming it.
`page.js code()`: what the page's code calls a button without words (id, class, drawing, picture name). `click_rules`: a heavy word in it counts for its own row, a harmless one (close, next, menu) is pressed, the rest is `browser.unknown`, usual yes; the send button of a form with something typed in it still counts as sending. `his_tab.small`: its picture, made by the extension 1.7 (`shot` with number). Not tried in his Brave.

## What it tries first, and what then (12-28 21:49, 0.68.0)
The page Ways is gone (0.68.0, his word 01-01 14:08). `core/ways.py` holds one fixed order: read (browser, tools, Natural), press (browser, Natural), program (command, window, Natural). Only a line "Ways for programs: window, command" in his message or job flow changes it, for that job (`access.ways_said`, set in runner.execute).
What worked after another way had failed comes first the next time, for a month: websites in site_ways.json (`ladder.found`), programs and typing in ways_learned.json (`ways.learn`). It stands at the single website ("What works here", "Text is typed here") or program ("What works here", `tools_programs.js`), where he can say it himself (`his`: it stays and nothing found out takes its place). `keep_way._programs` writes it into a job flow that is kept.
`ways.move`: once at the start, old orders of config/ways.json go to the website, the program or the search list; the file stays as ways_before.json, what found no place stands in app.log.
`core/ladder.py`: `which()` says what kind and way a call is; `before()` holds back what his words for the job leave out, and once in ten minutes another way than the one that is set or known for a program; `after()` names the next way that is there and has not failed here lately. Ways that are not there (browser off, mouse off) are never named.
Text put into a box all at once that does not stay is typed letter by letter, and that is remembered (`browse._in`).
Private window: `browser.private` (never, when he says so, always; also for one website), extension 1.8 `open` with priv; needs "Allow in Private" at the extension; always closed when the job is done.
`typist.paste`: his own Ctrl+V types; the key is taken with RegisterHotKey and handed on (`_paste`) where nothing is to be typed. NOT tried on Windows: Ctrl+V, private window, the order with real programs.

## Lists of good and bad websites (his word 12-28 22:02; nothing is fetched before his click)
Page Computer use, Browser, "Lists of good and bad websites". `core/site_feeds.py`: where the lists stand, fetching, reading them with care. `core/site_lists.py`: kept in `cache/site_lists` (8 bytes for each website, a look takes well under a millisecond), what he set in `config/site_lists.json`. `core/site_update.py`: fetches, by itself after his first click (warning lists each day, the ranking each month). A list that comes empty, broken, as a web page, or less than half as long never takes the place of a good one.

| List | What | Address | Size | Terms |
|---|---|---|---|---|
| Tranco | ranking, one million | tranco-list.eu/top-1m.csv.zip | 9.7 MB | free to download, no license named; one of its sources (Cloudflare Radar) is CC BY-NC |
| HaGeZi TIF medium | malware, phishing, scam; 258,000 | github hagezi/dns-blocklists | 4.6 MB | GPL-3.0 |
| URLhaus by malware-filter | malware | malware-filter.gitlab.io | 0.4 MB | CC0, MIT |
| Phishing Army extended | phishing; 147,000 | phishing.army | 3.2 MB | free for personal use |
| HaGeZi light | ads, trackers; 101,000 | github hagezi/dns-blocklists | 2.1 MB | GPL-3.0 |
| HaGeZi pop-up ads | 74,000 | github hagezi/dns-blocklists | 1.4 MB | GPL-3.0 |

`core/site_check.py` is the rule. His own list comes first, both ways. On a warning list or only ads: not opened, with the reason. `browser.top` (10k, 100k, 1m) = well known: as before. Not well known, `browser.small`: no, ask, read (usual), yes. "read" = open, read and follow plain links; the first press, fill or file asks once, and the yes puts the website on his list. Only while `browser.sites` is "Go there". Without the ranking (or a list of good websites of his own) nobody is "unknown".
The extension (1.8) asks the app (`/ext/site`) each time a tab of the app goes somewhere, also when a page sends on, and leaves for an empty page. The bad website may have got one request by then.
`web_fetch` (`agent_web.check_url`, also when a page sends on) and search results leave the bad ones out; little-known ones are only marked. Not checked: where a page sends on to inside the hidden browser (`headless.py`), and his own tab (op here) is refused but never moved.
Tried in a real Chromium with websites of the test (direct, sent on by the server, by a script, by a link) and with the three HaGeZi lists as they are. NOT tried: the real files of Tranco, URLhaus and Phishing Army (this place could not reach them), and his Brave.

## The diary (12-28 22:02: "a human readable log ... not able to be lied about")
Page Jobs, Activity, first view "Diary"; "All steps" is the log as before. The box beside the chat shows the diary of that chat.
- Built by the app each time from the rows of activity.db, never by a model: `core/diary.py` (sessions, time, filter, search), `core/diary_say.py` (websites, programs, commands), `core/diary_files.py`. A session = one reply, or replies of one chat with less than 30 minutes between them; a timed job is always one of its own.
- Like things are joined. What counts (`diary_say.RED`: paying, sending, deleting, an account, passwords, files outside its folders, settings ...) is a piece of its own and red. His "This is fine" takes the red away, not the words. It says what the app saw: a button was pressed and counts as "pay", never "paid". What failed or was held back is said as "tried".
- Time: a step counts until the next one begins. Not counted: more than ten minutes without a step, and waiting for his yes (acts.began, acts.waited; `approvals.wait` measures it). Lines from before that have no beginning, there the time is a little short.
- A button that led to another website is written down for the website it was pressed on, with "it led to".
- `core/diary_sites.py`: each visit to a website, and "This week" on the page Computer use, Browser. When the log is cleaned up, the table visits keeps website, day and seconds of each visit, no words. Whole sessions go, never half ones.
- `activity.say` = off (as it comes), click, job: the loaded model sums a session up (`core/diary_model.py`), from the app's lines only. `core/diary_check.py` looks at the text each time it is shown: websites, files, names, quotes, numbers, amounts must stand in the app's lines; "bought", "sent", "deleted" and the like only when the app says so; nothing turned round. Else it is not shown and the reason stands there. Red things it left out are added by the app.
- The check can not see a true word in a wrong place (the number of one website given to another), or the name of an unknown website written small and without its ending. So the app's lines always stay below.
- What the agent did inside a website after a button (was the order really taken?) and what a started program does by itself, the app does not know and does not say.
NOT tried: the real model's summaries (only pretend answers), his own browser, a log of many weeks from his PC.

## Follow it up (12-29)
- Diary: each part opens on a click (`static/js/diary.js behind()`): pages as links, whole paths with "Open the folder", folders looked into, commands, faults with the reason. Rows come from `/api/diary?steps=`.
- `core/why_not.py`: why a step did not work, for him, always with "(not your permissions)" or "your permissions or settings held it back". Steps that failed in the browser or on the internet stand in one part "Did not work" (`diary_say.failed`), and there is a filter for it.
- A tab behind other windows: `extension/worker.js attach()` switches on focus emulation, else a click waits forever for a frame that is never drawn. The mouse move is tried first; too slow = the page presses the button itself.
- `browser.pointer` (on): a green pointer and a frame show what is pressed, 1.5 s, only drawn (`page.js point()`), in a closed shadow root, the page does not see it.
- The list of websites is a window of its own ("Open the list").

## Cleaning up after a website (12-29 00:59)
`browser.forget` (no, as it comes; new; all) and `browser.forget_wait` (30 s), for all or for one website (`site_own` "forget", "wait"). `core/site_forget.py` says how, `extension/forget.js` does it: names of the cookies before the page loads, and when no tab of the app is on the website any more and the time is over, the new ones go (`chrome.cookies`, `browsingData` for the rest). Was he there before, only new cookies go. Has he the website open himself, nothing goes. At the end of a job the tab there is closed (`browse.cleans`). It is written into the list "What it did there". Cookies of advertisers under their own name stay. Names never leave the extension. Extension 2.1, new permissions cookies and browsingData.

## Tabs that stayed open (0.39.0, his word 12-29 21:03: six of them)
Four causes: "leave them open" was usual (now "close"); the extension forgot its tabs when it slept or loaded itself anew (now kept in chrome.storage.local, `ours`); a timed job whose answer ended with a question kept its tab; tabs the page opened itself were never counted. `browse.tidy` closes what is left from earlier jobs. His own tabs are never on the list. Tried in a real Chromium, not in his Brave. Tabs from before 2.2 are not known.
Careful: all files of the extension share one space for names. `line` stood in two of them and the whole extension did not start; `tests.test_extension` looks for that, it found the second one (0.60.0). Run it after every change in extension/.

## Kinds of websites (0.40.0, his words 12-29 23:18; core/site_groups.py)
The same rows as for all websites can be set apart for: where he has a login, the first 10,000, 100,000, a million, hardly known. What counts first: the one website (site_own), then "login", then how well known, then all. The row "Go to a website" (browser.sites, in a kind "go") took over `browser.small` and `browser.top`: these two are kept as `old` options and only count until he sets something for a kind (`_before`). Mouse, typing and how dictated words get in can be set for a kind too (core/manner.py, place "kind ...").
Rows new: `browser.hands` (mouse and keyboard in the tab of its job, usual Allow; before, the switch for programs asked each time), `browser.clip` (what is on his clipboard into a website; the text is compared).

## Cookies of websites he closes himself (0.40.0; core/site_mine.py, extension/mine.js, signed.js)
Row `browser.mine`: keep (usual), show, clean. The browser's own settings are not touched. A website belongs to a tab until the TAB is closed, so that shop, payment and back lose nothing. Closed with the whole browser: done at the next start.
A login is seen by a way to sign out on the page or a password that was sent; only the name of the website goes to the app. Names of cookies that look like a login, but nobody saw one: they stay, and he is asked once on the page. Tried in a real Chromium, not in his Brave. Can miss a login that shows no way to sign out and has cookies with odd names: then he is signed out there once, and can set it to "Yes, keep them" under the website.
When cookies went, a small message says so in Symphony's window for 12 seconds (`static/js/gone.js`, switch `browser.mine_tell`, 0.41.0), with "Keep them next time". It comes along with the call every 15 seconds that was there already; nothing pops up while the window is hidden.

## No window named (0.43.0, his card of 12-30 14:55)
"scroll" and "see" on the page of a job named no window; the app then took the general question for mouse and keyboard. Now `his_hands.window` takes the browser window with the tab of the job, so the row `browser.hands` counts. No window at all: the model is told to name one (`hands.lost`), he is not asked. `wait` never asks.
Timed jobs: a step with mouse or browser that would ask is refused at once (`runner.gate`, `activity.ALONE`): no card, one line in the job's result, and red in Activity. There is no setting for each job: mouse and keyboard are set for the whole app (his word 18:24).

## Without the extension everything is gray (0.44.0, his word 12-30 20:51)
`bridge.state`: there, closed (it was connected on this PC before: his browser is only closed, nothing is gray) or new. New: `static/js/browser_setup.js` puts the steps on top of the page Browser and the rest into a disabled fieldset, the tool browser shows "Set it up", `may_say` and `ways` tell the model. The page notices by itself when the extension has come. It works in Brave, Chrome and Edge, not only in Brave as he thought.

## Its tabs go, also after a question (0.45.0, his word 12-30 21:16)
At the end of a job the tab stayed when the answer ended with a question, and nobody closed it later; his model ends nearly every answer that way. `core/tab_keeper.py`: such a tab waits `browser.tabs_wait` minutes (5), and every 3 minutes what belongs to no chat goes, also after a new start of the app. A tab he is looking at stays.

## Seeing a page, what stands behind it, and learning mode (0.46.0, his words 12-31 18:42 to 19:11)
He asked for a debugging port or another browser. Neither: the extension already has the same line (`chrome.debugger`) in his own Brave with his logins; the port is refused on the everyday profile since Chrome 136, and Firefox gives extensions no such line.
- **Only a frame?** `core/page_shell.py`: signs that a page is filled in by scripts (empty main part, "needs JavaScript", "Loading", nearly all scripts). Before, only under 300 characters counted. Then the hidden browser; still only a frame: a note under the text, and the ladder names the next way. `settle` in worker.js waits while the page shows that it loads (`own.late`), 7 seconds more at most when it opens.
- **Frames**: `browser.frames`, `page_sight.frames`, `sight.js`: the words of frames, never advertising, robot checks or websites on Never. Nothing is pressed in them.
- **Behind** (`browser.behind`, op behind, `core/behind.py`, `extension/behind.js`): loads the page once more and keeps the JSON it fetches, and JSON in the page. Headers, cookies, what was sent: never. Keys are taken out by name and by form. Not in his own tabs, and not where a page robot checks: it is no way around that.
- **Sight** (`browser.sight`, op look, `core/page_sight.py`, `extension/sight.js`): the picture itself goes into the chat, as part of the tool's answer (`picture_send._pages`, role tool; the 4 newest stay, two go at a time). The numbers are drawn on the picture, not on the page, and are those of `own.read`. op click with x and y (thousandths): `own.pick` finds what is there and gives it a number BEFORE the gate, so every rule counts as usual. NOT tried with the real model: whether llama-server takes a picture in an answer of a tool. If it refuses, the app sends again without it and from then on takes the few sentences by itself, until it is started anew (`pages_refused`).
- **Learning mode** (`core/site_parts.py`, `extension/parts.js`, `teach.js`, `lesson.js`; op parts, name, teach): one thing pointed at gives a "way" (up to 5 steps of tag and class names that say something, none with a number); `fits` leaves outer steps out when another page differs. Parts inside parts are put together (price to its thread). His word is never changed by the model; what it names itself counts as a guess.
- `Tab.small` was a method and a switch at once: every press of a button without a name ended with an error since 12-28. The method is `little` now.
- **In front** (`browser.place`): only the tab came up, never the window. Now `link_front.soon` at the first page of a job. Only he can try it.
Real Chromium: `python -m tasks.browser_sight` (21 checks), `tasks.browser_real` as before (four old lines expect "ask first").

### Another model for looking (0.47.0, his words 12-31 19:28)
`core/sight_switch.py` around `switcher.Inside` (between two turns): the first op look of a reply sets `access.looked`; then the model of the kind "sight" is loaded (`switcher.best`: his choice in config/model_choice.json, else the best in the tests), once, and the one from before comes back at the end. `browser.model` off / ask / auto, `browser.model_timed`. Only models with an mmproj file. Is the loaded one blind and another comes, the model is told to look once more. The kind "sight" is never taken by the switch for other kinds of work. Tried with pretend servers, NOT with real models.

### All of it with every page (0.48.0, his word 12-31 20:07)
`browser.with`: text, behind, sight, both (usual). `behind.js`: `listenIn` begins before the address is called or the button is pressed, `heard` ends it; so op open and op click bring `heard: {rows, inside, deaf}` along, and nothing is loaded twice. `his_tab.Tab.heard` keeps it for the page (`tab.behind`), a press on the same page adds to it. `browse._page` puts a list above the text (`behind.short`, at most 1,300 characters), `browse._picture` the picture below it, once for each new page. op behind without a number loads anew only when nothing was heard. Line taken (F12 open): the page comes all the same, and the model is told once.
A robot check closes op behind only while it stands IN PLACE of the page (`browse._walled`); before, a captcha box in any form was enough.
Costs: about 1,200 tokens for a picture, 4 of them stay in the chat. With "Another model for looking" on, the change comes at the first page. The quick reader (web_fetch) has no picture; since 0.49.0 it has the data, see below. Extension 2.5.

## The quick reader listens too (0.49.0, his word 12-31 20:28)
`core/headless_data.py`: the hidden browser with `--remote-debugging-port=0` (a free port, only on this PC, a profile of its own, shut after each page), `devtools.Browser` listens to XHR and fetch answers; `behind.rows` cleans them of keys. `agent_web._listened`; web_fetch takes number, text and part (`look_behind`, the last 12 pages are kept). `web.data`: always (usual, pages with scripts only), needed, no; needs `web.browser`. Measured on test pages in a real Chromium: 1 to 4 seconds a page. It fails: the plain text stays. A page that sends on to an address in his network is refused (`webguard.look_up`). No logins in it: for those his own browser.

## Never an endless number of tabs (0.50.0, his word 12-31 21:11)
FOUND in a real Chromium: a tab that a page opened by a script often names no opener, so `worker.js` did not know it as the agent's and nothing ever closed it. Now also `webNavigation.onCreatedNavigationTarget` (`child`). `browser.tabs_most` (usual 4): `browse.room` before one more is opened, `tidy({most})` in every sweep; those opened by websites go first. `browser.tabs_idle` (usual 30 minutes): a tab nobody uses goes while the job still goes on (`tab_keeper.idle`), because the tab of a job that hangs stayed for ever. Checked by `tasks.browser_sight`, last part. Extension 2.6.

## Keeping what worked on a website (0.51.0, his word 12-31 22:21)
Before, his model wrote a workflow file when he said "save it", and the website knew nothing of it. Now: browser op keep (`keep_way.now`: the newest work of this chat on that website becomes the job flow AND is chosen for the website), and `browser.keep_way`: ask (usual: a line under the answer, `way_offer.js`), auto (also in timed jobs), no. `keep_way.after`: at least 3 steps that worked, the last one too, and none is kept there yet; a No is remembered (config/keep_ways.json).

## A website and its parts (0.53.0, his words 01-01 06:48 and 06:52)
Places: `ebay.com`, `search.ebay.com`, `ebay.com/sch` (`site_rules.place`, `main`, `chain`: those that count for a page, the widest first). `site_rules.host()` gives a `Name`: compared and kept it is the name alone, `.path` tells on which page; hand it on as it is, or the part is lost. `site_own.of`, `manner.of`, `ways.rows`: what is not set at a part comes from the website; the limits of paying go together with the answer for paying.
LEARNED (`ladder.found`): a part gets an entry of its own only when the usual way failed there and another one worked. The usual way = one that worked elsewhere on the website (config/site_fine.json) or is known for it. First page of a new website: it counts for the whole. Four parts that need his browser: the whole website does. What HE said of the website stands for its parts too. A single page (a long name, a number) is no part (`site_rules.area`).
Page: one row for each main website, "Parts of this website" below it (`web/api_browser.py _sites`, `_part`; `tools_browser.js below`).

## Its tabs after a new start of the browser (0.53.0, his word 01-01 06:55)
FOUND in a real Chromium: the browser brings its tabs back under new numbers, and the app's own were known to nobody any more, so nothing ever closed them. `extension/again.js`: the address of each own tab is written down; after a start (chrome.storage.session is empty then) a tab with that address is the app's again, but only in the green group "Agent" or in a window where nothing else stands; are there more of them than there were, none is taken. Check: `python -m tasks.browser_again CHROMIUM` (his own tabs have to stay). Also: a tab in front stays only while he is at the PC (`browse.AWAY`, one hour without mouse and keyboard). A page that asks "Leave?" was suspected and is NOT a cause. Extension 2.7.

## Downloads and signing in (0.60.0, his words 01-01 14:21 and 14:50)
- `extension/downloads.js` (2.8, needs the right "downloads"): a download that one of the app's own tabs starts within 15 seconds of its work is held before it gets a name, so nothing lies on the PC. Op `download` of the tool browser asks (`browser.download`, off as it comes), then it goes by way of his folder Downloads/Symphony into `Downloads` of the project. Nobody wanted it: gone after ten minutes. His own downloads are never touched.
- `core/downloads.py`, config/downloads.json: from where, page, when, why, what he had asked for, who signed it, Defender, what ran it. Also what commands fetched (curl, Invoke-WebRequest, git clone: `after_command`). Running one: act row `do.opened`, off as it comes; "Always" counts for the fingerprint of the file.
- `browser.login` is on as it comes, and counts only where a login stands in the form already or the app keeps one (`site_own.signs`); each website can have its own answer.
- Tried in a real Chromium: `python -m tasks.browser_download PATH_OF_CHROMIUM` (10 checks). NOT tried: his Brave, Defender and the signature on a real Windows. In such made-up pages `onclick` needs `window.URL`, plain `URL` is the address of the page there.
- CHANGED in 0.60.1 (his word 01-01 15:39): `browser.login` asks as it comes, `browser.download` is on. It gets the file and tells him: event "got" (`downloads.told`), a card in the chat (`reply.js gotCard`), a Windows message when he is not looking. Running stays off.
- 0.74.0 (his word 01-01 23:48, a job got a list and could do nothing with it): data is everything that does not run when it is read: also html, rss, sql, and files whose ending says nothing when they hold plain text (`downloads.safe`). Asked only when a command starts such a file or gives it the ending of a program (`runs_it`). Scripts, archives and programs ask as before.

## One tool reads a page (0.63.0, his words 01-01 13:25 and 14:08; the first part of "the page Ways goes")
`core/reading.py`: web_fetch goes through the ways by itself. Usual order now: his regular browser (a tab of its own, chat id + "-reads", behind, no picture), then the quick reader (`agent_web.fetch`). `ladder.worked / missed` keep what worked for the website or a part of it; the model hears in one line what was tried. His own order in Ways counts. Not connected, or the website needs his yes: the quick reader at once. A robot check (also one that stands only in the title) ends it: no other way is tried or named. Real Chromium: `python -m tasks.browser_reading CHROMIUM`, 7 of 7.
**Closed (0.66.0).** `core/wake.py`: the extension says which browser it is in (`bridge.poll`, config/browser_last.json); reading and op open start that one minimized without taking the front, and wait up to 30 seconds for the extension. Running or not is seen at Chrome's own `lockfile` in the folder of profiles. Never in the workshop, at most once in 15 minutes, off with `browser.wake`. A closed browser is not held against the website (`reading.Closed`). NOT tried on a real Windows.
**Searching (0.67.0).** `search_chain.HIS` ("Your browser") is a place in the list at the tool web_search: Brave Search in a tab of his browser (`search_sources.his_browser`, `reading.source`), after the free services and before the hidden browser. A robot check ends it there. An order set on the old page Ways moves over once (`ways.move`). "Ways for searching: browser" in a job flow puts it first.
**Programs (0.68.0).** See "What it tries first, and what then".

## The name natural (0.76.0, his word 01-02 01:09)
any = Instant, hands = Mouse and keyboard, natural = Natural; typing: quick, natural. `core/natural_names.py` changes what older versions saved, once at the start. A test refuses other names for it. What websites ask ("are you a robot") is called a robot check; only the patterns that read their own wording, and the field the extension sends, still have the old word.
