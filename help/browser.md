<!--
page: Browser
opens: Browser
files: static/js/tools_browser.js, static/js/browser_setup.js, static/js/site_parts.js, core/browse.py, core/tab_keeper.py, core/site_rules.py, core/site_own.py, core/page_sight.py, extension/worker.js
-->
# Browser

Lets your model work in the browser you use every day: open pages, read them, press buttons, fill in forms. Searching and reading the web work without this.

## Set it up once
1. Press "Copy" for your browser, and open that address in it.
2. Switch on "Developer mode" on that page.
3. Press "Load unpacked" and pick the folder that is named here.

Symphony notices by itself when the extension is there. The browser warns that it can read websites. It talks to nothing but Symphony on this PC.

## What it can do there
- It works in tabs of its own, in a green group called "Agent". Your own tabs are never closed.
- It uses your logins where you are signed in. It never sees a password.
- It can get three things of a page: the text, the data the website loads in the background (lists, prices), and a picture with a number on each button. **Page loading** decides which come with every page. A model that can not see gets a description in words in place of the picture.
- A check whether you are human is yours to press. Symphony does not get around it.

## Its tabs
**Close tabs when done** is on at first. It closes the model's own tabs, those a website opened by itself, and those left over from before your browser was started again. Click its name for two more:
- **Max tabs:** at most 4 at once.
- **Close unused tabs:** a tab nobody used for 30 minutes goes. This also counts while the model waits for your answer.

## What it may do on a website
First counts what you set for that website, then its kind, then "All websites".
- **All websites:** what it may do by itself: buy, send or post, create an account, delete or cancel, and so on. A yes for ebay.com also counts for signin.ebay.com.
- **Kinds of websites:** where you have a login, the biggest ones, less known ones. They count once the lists of websites are fetched, further down on the page.
- **Your list of websites:** each one you set or the model went to. "Never" keeps it away from there.

**Parts of a website** stand below it, such as search.ebay.com below ebay.com. A part follows its website in everything until you set something for it. One comes by itself only when the usual way failed there and another way worked.

## What stays in your browser
- **Cookie banners:** Necessary rejects what is optional. All accepts everything.
- **Clear site data:** what a website stored while the model was there goes again, 30 seconds after it left. New takes only what came in that visit, so your own logins stay. All takes everything of that website. It is off at first. Cookies of websites you visit yourself are up to your browser.

## Remember what works
When a job went well on a website, a line under the answer asks whether to keep the way. The model then goes by it the next time. It stands at the website as "How it is done here", where you can change or remove it.

## When something is odd
- **It says the browser is not connected:** is your browser open, and is the extension switched on there?
- **A tab stayed open:** it goes within half an hour. A tab you are looking at always stays.
- **It can not read a page:** open Jobs, Activity. The line of that website says why.
