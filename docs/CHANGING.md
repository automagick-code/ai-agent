# How to change this app
Short on purpose. For anybody who works on it, the local model too. Which file does what: `MAP.md` (search in it, do not read it whole).

## Where
Work only in the workshop `ai-agent`, never in the user's own copy `Symphony`. The workshop runs at address 8766.

## The way of one change
1. Find the part: search `docs/MAP.md`, then `code` op find or op outline. Read `docs/LESSONS.md` about it.
2. Is it a new thing or only a new entry? Many things are lists and small files, no code: roles for the model tests `catalog/model_roles/*.txt`, settings of llama-server `catalog/*.json`, settings of the app `core/options.py`, spoken orders `core/said_orders.py`.
3. Write a test first that shows what is wrong or missing: `tests/test_*.py`, each for one part, with pretend programs. No test may open a window, use the mouse or need the internet.
4. Change it. Files stay below about 175 lines; the first line of a file says what it is for (that line goes into the map).
5. `code` op check: names that are not there, calls that do not fit. Then `run` what tests with the file of this part, then all tests.
6. Look at the page with your own eyes when something on it changed.
7. Number and news in `version.json`, one or two lines in the docs about that part, `python -m tools.make_map`.
8. `python -m tools.help_check`: pages of the help whose files changed are read again beside the code, put right, and ticked.

## A new setting
One line in a group of `core/options.py`: `_b` switch, `_c` choice, `_n` number, `_t` text. It shows up by itself on the page its group belongs to (`static/js/tools.js`, PAGES). Read it with `access.opt("group.name")` or `options.Options(settings)("group.name")`. Risky things are OFF as they come, and everything can be changed by the user: nothing is locked.

## A new page
One line in `static/js/nav.js` (NAV), one line in `static/js/tools.js`, a file `static/js/NAME.js` that gives back elements, a file `web/api_NAME.py` with ROUTES, and that in `web/api.py`.

## A new tool for the model
Its description in `core/agent_tools.py`, the work in a file of its own in `core/`, what it may do in `core/kinds.py`. Short descriptions: every word is read in every chat.

## Words
Plain short English for somebody who does not write code. No jokes, no em dashes, American "color".
