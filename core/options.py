"""Every switch and number of the tool system, in one list. The Tools page draws itself from it, and the code asks it.
Saved in settings.json under "agent", only what differs from the default here. The model cannot change any of it."""
from __future__ import annotations

from . import options_needs, stack_kinds, voice

ANSWERS = ("yes", "think", "ask", "later", "no")
SAY = {"yes": "Yes", "think": "Think twice", "ask": "Ask me", "later": "Put on my list", "no": "No"}
ORDER = {"yes": 0, "think": 1, "ask": 2, "later": 3, "no": 4}          # the strictest one wins

# ---------- what it may do, whatever tool it uses ----------
ACTS = [
    ("commands", "Run commands", "Any terminal command. The rows below are stricter versions of this one.", "yes"),
    ("scripts", "Run scripts", "A .py, .ps1 or .bat file, or code typed into a command.", "yes"),
    ("delete", "Commands that delete", "del, rm, Remove-Item, rmtree... Copies are kept.", "yes"),
    ("commit", "Git: save work", "commit, add, branch, merge.", "yes"),
    ("discard", "Git: throw work away", "reset --hard, clean, restore, force push, deleting a branch.", "think"),
    ("send", "Send out", "git push, upload, post, mail: something leaves this PC. Searching and downloading do not count.", "later"),
    ("download", "Download files", "curl, wget, git clone, Invoke-WebRequest.", "yes"),
    ("packages", "Add or remove code libraries", "With pip (Python), npm (JavaScript) or cargo (Rust).", "ask"),
    ("install", "Install or uninstall programs", "winget, msiexec, setup files.", "no"),
    ("admin", "Admin commands", "Services, users, scheduled tasks, drivers, run as administrator.", "no"),
    ("registry", "Change the Windows registry", "reg add or delete, regedit.", "no"),
    ("stop", "Stop programs it did not start", "taskkill, Stop-Process. Programs it started itself are always fine.", "think"),
    ("power", "Shut down, format, partition", "Cannot be undone.", "no"),
    ("live", "Open programs with a window", "Starting a program that shows a window.", "yes"),
    ("browser", "Open your browser with a command", "A command or script that opens a website or a page in the browser you use. The tool browser does not need this.", "no"),
    ("self", "Change this app's own settings files", "Its folder config, by a command. With Yes your model can change its own permissions and everything on these pages. Better: tell it in the chat, then you get a question with old and new.", "no"),
]

# ---------- files, by where they are ----------
PLACES = [
    ("mine", "Files it made itself", "Recently made by the agent. How long they count so: click the name.", ("yes", "yes", "yes")),
    ("project", "Your opened folders", "The folders in the list at the bottom of this page.", ("yes", "yes", "yes")),
    ("important", "Important files", "Databases, the most used code files, and what the project sheet marks.", ("yes", "yes", "think")),
    ("outside", "Elsewhere on this PC", "Anything that fits no other row.", ("yes", "think", "think")),
    ("userdata", "App settings and saved games", "AppData, ProgramData, Saved Games, My Games.", ("yes", "think", "think")),
    ("programs", "Installed programs", "Program Files, game folders, and where Windows says a program is installed.", ("yes", "think", "no")),
    ("windows", "Windows' own files", "C:\\Windows and the files that start the PC.", ("yes", "no", "no")),
    ("secrets", "Keys and passwords", ".env, .ssh, key files, saved browser logins.", ("no", "no", "no")),
]
WAYS = ("read", "change", "delete")


def _n(id_, label, help_, default, low, high, unit=""):
    return {"id": id_, "label": label, "help": help_, "type": "number", "default": default, "min": low, "max": high, "unit": unit}


def _b(id_, label, help_, default):
    return {"id": id_, "label": label, "help": help_, "type": "switch", "default": default}


def _c(id_, label, help_, default, *choices):
    return {"id": id_, "label": label, "help": help_, "type": "choice", "default": default, "choices": [list(c) for c in choices]}


def _t(id_, label, help_, default, lines=False, pick=()):
    """pick: buttons that choose a folder or a file."""
    return {"id": id_, "label": label, "help": help_, "type": "lines" if lines else "text", "default": default, "pick": list(pick)}


CHANGE = (("yes", "Yes"), ("later", "Put on my list"), ("no", "No"))
GROUPS = [
    ("web", "Web search", [
        _n("web.gap", "Pause between searches", "A search engine blocks who asks too fast. So the app waits at least this long before it asks the same one again. The free search services only need 3 seconds. One that still says 'too many requests' is left alone for 10 minutes, then longer.", 8, 2, 120, "seconds"),
        _b("web.browser", "Hidden browser for difficult pages", "Some searches and pages only answer a real browser. The app then uses one of its own (Brave, Edge or Chrome), separate from yours and without your logins. In the list above it stands as \"Browser search\"; whether you see its window is set there.", True),
        _c("web.data", "Quick reading: the data behind a page too", "When the model reads a page without your browser. Every page: the hidden browser opens it and listens to the data the website loads, as the developer tools would show it. Two to five seconds more for each page, and for that time a few hundred MB of memory. When needed: only for pages that are empty without it. No: the text alone. Needs the switch above. Your logins are never used here; for a page that needs them it takes your own browser.", "always",
           ("no", "No"), ("needed", "When needed"), ("always", "Every page")),
        _n("web.deep_pages", "Pages to read", "Only when you ask for research (\"do research on X\", \"an in-depth answer\"), or when a step of its plan says research. The model is told to read about this many different pages and no more. "
           "If it says it is finished after less than half of them, it is asked once whether that is enough. Each page takes about a minute.", 10, 2, 200, "pages"),
        _n("web.deep_minutes", "Time limit", "Also only for research. After this long the model is told to open no more pages and to write the answer from its notes.", 60, 5, 600, "minutes"),
        _t("web.research", "Instructions for research", "What the model is told for every research. {pages} and {minutes} are filled in from the two numbers above, {file} and {report} are the files it writes, in the folder research of the project. Empty = the usual text again.", stack_kinds.HOW, True),
        dict(_t("web.tavily", "Your Tavily key (optional)", "Free at tavily.com. With your own key the limits are yours instead of shared with everyone on your internet address. Tried first. "
                "Kept in config/settings.json on this PC; the model never sees it.", ""), secret=True),
        dict(_t("web.brave", "Your Brave Search key (optional)", "From api-dashboard.search.brave.com. Tried right after Tavily.", ""), secret=True),
    ]),
    ("browser", "Working in your browser", [
        _b("browser.on", "Let the model work in your browser", "It works in tabs of its own in the browser you use every day, with your logins and extensions, through a small extension of this app. Where it may go says the next row. "
           "What it asks before it pays, sends or makes an account you set below. The model never sees a password. Reading and searching the web work without this.", False),
        _c("browser.sites", "Go to a website", "For websites that are not on your list. Go there: it opens what the job needs and works there; paying, sending, signing in and so on still follow their own rows. Only read: it opens and reads, but before it presses a button, fills something in or downloads a file you are asked once; your yes puts the website on your list. "
           "Smart permissions: no box when you named the website in the chat. Ask: a box for each new one. Never: it stays away.", "yes", ("no", "Never"), ("ask", "Ask"), ("words", "Smart permissions"), ("read", "Only read"), ("yes", "Go there")),
        *(_c("browser." + id_, label, help_, usual, ("ask", "Ask"), ("words", "Smart permissions"), ("yes", "Allow"), ("never", "Never")) for id_, label, help_, usual in (
            ("pay", "Pay, buy, order", "Ask: a box each time. Smart permissions: when you clearly said so in the chat no box comes, else the box (needs the switch Smart permissions on the page Permissions). Allow: it just does it. Never: it is told no.", "ask"),
            ("post", "Send, post, fill in and send off", "A message, a comment, an order form, a file: something of yours leaves for other people. NOT this: a search, a filter (price up to 1,000), sorting, opening, next page. How the app knows: the words on the button (Send, Post, Submit, Reply, Share ...), or a button it does not know after something was typed into a box that is no search and no filter.", "words"), ("account", "Make an account", "Sign up, Register, Join. The password is made up and kept by the app (page Passwords), or you type your own.", "words"),
            ("close", "Close an account", "Delete, close or deactivate the account you have there.", "ask"), ("terms", "Accept terms", "\"I agree\", also when it stands beside the button (\"By continuing you accept ...\"). Cookies have a row of their own.", "words"), ("delete", "Delete, cancel, unsubscribe", "Something you have there goes: an entry, a file, an order, a subscription, a newsletter. A plain \"Cancel\", \"Close\" or \"Back\" that only leaves a window is always pressed.", "words"), ("confirm", "Confirm something", "Buttons that say Confirm, Allow, Approve or Connect, and a small window that asks \"Are you sure?\".", "words"), ("unknown", "Buttons the app can not read", "Only a picture on it, no words. The app first looks up what the page's own code calls the button: is it named there like \"delete\" or \"add to cart\", the row for that counts. This row is only for the rest. What it pressed stands in the log Activity, with a small picture of the button.", "yes"))),
        _b("browser.whole", "A yes counts for the whole website", "On: for ebay.com with all its parts, such as signin.ebay.com. Off: only for the exact part you were asked about. Where many people have websites under one name (github.io, myshopify.com) it is always only the one. What you type into the list below counts as you type it.", True),
        _c("browser.hands", "Mouse and keyboard in its browser tab", "When it works like a person or the usual way does not work, it uses the real mouse and keyboard in the tab of its job. All other rows count there too: paying, sending and so on. Your other tabs, the address bar and the menus are never touched. Does the mouse belong to you at that moment, it waits.", "yes", ("never", "Never"), ("ask", "Ask"), ("yes", "Allow")),
        _c("browser.clip", "Your clipboard into a website", "May the model put what is on your clipboard into a box of a website? Allow: like any other text. Ask: a box first. Never: not at all. What you paste yourself is your own business. How text gets in, letter by letter or at once, is set under \"Mouse and typing\" below.", "yes", ("never", "Never"), ("ask", "Ask"), ("yes", "Allow")),
        dict(_c("browser.small", "Websites that are not well known", "Counts once the app has fetched its lists of websites (further down on this page), and only while websites that are not on your list are opened without asking. A small shop is one, a page somebody made yesterday to cheat people too. "
           "Only read: it opens and reads them, also other pages of theirs, but before it presses a button, fills something in or downloads a file there you are asked once; your yes puts the website on your list. Ask: before it opens one. Go there: like any other website.", "read", ("no", "Never"), ("ask", "Ask"), ("read", "Only read"), ("yes", "Go there")), old=True),
        dict(_c("browser.top", "What counts as well known", "The place in the ranking of the most visited websites. The first 10,000: the big names. The first 100,000: also most shops and newspapers. The first million: also many small ones, and now and then a bad one. Your own list always counts.", "100k",
           ("10k", "First 10,000"), ("100k", "First 100,000"), ("1m", "First million")), old=True),
        _c("browser.place", "Where its page stands", "A window of its own: you can watch what it does and see the same page as the model; it does not take the front away from you. In the background: a tab in the green group \"Agent\". In front: its tab comes up in your window, and the browser comes to the front of your screen when the model opens its first page for a job.", "window",
           ("tab", "In the background"), ("window", "A window of its own"), ("front", "In front")),
        _c("browser.sight", "How it sees a page", "When it looks at a page instead of reading it. The picture itself: your model gets the real screenshot, with a number on every button, and can press what it sees. It needs a model that can see, and each picture takes about as much room as a page of text. A few sentences: one question about the picture beside the chat, only the answer comes back.", "picture",
           ("picture", "The picture itself"), ("words", "A few sentences about it")),
        _c("browser.model", "Another model for looking", "A model made for screens may find its way on a website better than your usual one. The first time a job looks at the picture of a page, the model chosen below is loaded and works to the end of that answer; then yours comes back. Each change takes a minute or two, so it is done once, never for each look. While the row \"What comes with every page\" holds the picture, that is at its first page.", "off", ("off", "Off"), ("ask", "Ask me"), ("auto", "By itself")),
        _b("browser.model_timed", "In timed jobs too", "Goes with the row above, when it stands on \"By itself\". The job takes a few minutes longer.", False),
        _c("browser.with", "What comes with every page", "When it opens a page in your browser, or a press leads to another one. The text always comes. The data: what the website loads in the background, heard while the page loads, so nothing is loaded twice. The picture: a screenshot with numbers, for a model that can see. All three: it knows a page best, but each page takes a second or two more and about 1,500 more words of its memory. What does not come by itself it can still ask for.", "both",
           ("text", "Only the text"), ("behind", "Text and data"), ("sight", "Text and picture"), ("both", "All three")),
        _b("browser.behind", "Look behind a page", "The data a website loads in the background: lists, prices, details that are not in the text. Taken from the browser you use, without a second one and without a port. Keys, passwords and cookies are left out. While a check for humans stands in place of a page, there is nothing to look at: you press it, then it goes on.", True),
        _b("browser.frames", "Read the frames inside a page", "Some pages show a part of another website in them: a form, a table, a list. Its words are read too, nothing is pressed there. Not read: advertising, and websites you never want it on.", True),
        _b("browser.pointer", "Show me what it presses", "On the page a small green pointer goes to the button or box, with a frame around it, for about a second. Only for your eyes: it changes nothing on the page and does not take your mouse.", True),
        _c("browser.tabs", "Its tabs when a job is done", "The tabs in the green group \"Agent\". A tab of your own is never closed. It stays open while it waits for your answer, but not in a timed job. Closed too: tabs a website opened by itself in that work, and what was left over from a job that was cut off.", "close", ("close", "Close them"), ("keep", "Leave them open")),
        _c("browser.keep_way", "Keep what worked on a website", "When a job went well on a website and no way to do it is kept there yet. Ask me: a line under the answer, one click keeps it. By itself: it is kept at once, also in timed jobs. No: only when you say so, or press it at a visit. What is kept stands at the website (\"How it is done here\") and under Jobs, Job flows, and stays until you remove it.", "ask",
           ("no", "No"), ("ask", "Ask me"), ("auto", "By itself")),
        _n("browser.tabs_most", "Most tabs at once", "The model never has more than this many tabs open, all chats and jobs together, also counting those a website opened by itself. One too many: the one that was not used for the longest time goes. A tab you are looking at stays. Not counted when its tabs are left open.", 4, 1, 30, "tabs"),
        _n("browser.tabs_idle", "A tab nobody uses, while the job goes on", "A job that hangs or waits would keep its tab open. Not used for this long, the tab goes; the job opens the page again when it needs it. 0: it stays until the job ends.", 30, 0, 1440, "minutes"),
        _n("browser.tabs_wait", "Its tab when it asked you something", "Its answer ended with a question, and you may still need the page. If you do not answer within this time, the tab goes too. 0: at once. A tab you are looking at stays.", 5, 0, 1440, "minutes"),
        _c("browser.private", "In a private window", "A private window knows no logins and no cookies, and what websites put there is gone when it closes; the app closes it when the job is done. When you say so: write \"in a private window\" or \"incognito\" in the chat. Your browser has to allow it once: its page with extensions, Symphony, Details, \"Allow in Private\" (or Incognito).", "said", ("no", "Never"), ("said", "When you say so"), ("yes", "Always")),
        _c("browser.forget", "Clean up when it leaves a website", "What a website put into your browser while the model was there goes once it is done there: its tab went to another website, or the job is over (its tab there is closed then). What it left: only what is new; were you there before, your own cookies and your login stay, and so does what else the website keeps, because nobody can tell that apart. Everything: all cookies and data of that website, so you are signed out there too. Is the website open in a tab of your own, nothing is touched. What advertisers put there under their own name stays. "
           "A private window does all of this by itself.", "no", ("no", "No"), ("new", "What it left there"), ("all", "Everything of that website")),
        _c("browser.mine", "Cookies of websites you close", "This one is about YOUR tabs. You close the last tab of a website: after the time in the next row its cookies, and what else it kept in the browser, go. A tab that is open is never touched. Only show me: nothing goes, you see on this page what would. "
           "Where you have a login they stay: that is set under \"Websites where you have a login\". Not sure whether you have one: they stay, and the website stands in a short list on this page. The settings of your browser are not touched; has the browser itself been told to delete cookies, it does that on its own.", "keep", ("keep", "Keep"), ("show", "Only show me"), ("clean", "Delete")),
        _b("browser.mine_tell", "Tell me when cookies are deleted", "Goes with the row above. A small message in this window that goes away by itself: which website, and how many cookies. It has a button to keep them there next time. Only while you can see this window; what went is always written down on this page.", True),
        _n("browser.forget_wait", "How long after that", "Does it come back to the website within this time, nothing goes yet.", 30, 0, 86400, "seconds"),
        _c("browser.cookies", "Cookies", "The box many websites show. Only necessary: it presses \"reject\" or \"only necessary\", or opens the settings there and switches off what is optional; where a page offers no choice, it accepts.", "reject",
           ("never", "Never"), ("reject", "Only necessary"), ("ask", "Ask"), ("yes", "Accept all")),
        _t("browser.rules", "Your own rules for websites", "One line each, in your own words: \"accept terms of use, but no newsletters\", \"never tick a box for marketing\". The model reads them with every page. They tell it what to do; the rows above are what the app holds it to.", "", True),
    ]),
    ("forms", "Filling in forms", [
        _c("forms.remember", "Remember what goes into forms", "Name, e-mail, address, user name: next time the model fills them in by itself. It only remembers; the row \"On which websites\" says where. Never passwords, cards or numbers of papers. \"Also what I type\": what you fill into forms yourself, on every website in this browser that is not on your list as never. "
           "Kept on this PC, locked by Windows; you see and remove it below.", "off", ("off", "Off"), ("model", "What the model fills in"), ("all", "Also what I type")),
        _c("forms.sites", "On which websites", "\"Ask for each\": the first time on a website it asks you, for filling in and for remembering; your answer is kept in the list below and you can change it. Nothing is filled in on a website the model may not work on anyway.", "ask", ("ask", "Ask for each"), ("all", "All I let it work on")),
        _b("forms.list", "Use my browser's own list", "Brave, Chrome and Edge keep a list for filling in forms. The app looks into it once a day and takes over names, e-mail and addresses, so that it knows them. It fills in nothing by itself: that only happens when the model fills in a form for you, and after your yes for that website.", False),
    ]),
    ("logins", "New passwords", [
        _b("logins.save", "Press Save in my browser", "After a new account your browser asks whether to keep the password. The app presses Save there, so that the browser fills it in for you too. If your browser hides that question from other programs, you press it yourself.", True),
        _b("logins.fill", "A key in the password box", "On websites you keep a password for here, a small key stands in the password box when you visit them yourself. One click fills in name and password. Works without anything saved in the browser.", True),
        _n("logins.length", "Length", "For accounts the model makes for you: small and large letters, numbers and one sign. When a website wants other rules, the model says so to the app.", 16, 8, 64, "characters"),
        _t("logins.signs", "Special signs", "Every password it makes has exactly one of these signs in it, because many websites demand one. \"!\" is taken nearly everywhere. Several here: one of them is picked. Empty = none.", "!"),
    ]),
    ("run", "Running commands", [
        _c("run.shell", "Command language", "Windows has two languages for commands. Auto looks at how the command is written and takes the one that fits. Leave it on Auto unless something goes wrong.", "auto",
           ("auto", "Auto"), ("powershell", "PowerShell"), ("cmd", "cmd")),
        _n("run.seconds", "Time limit per command", "A command that is still busy after this is stopped. For long work the model can ask for more time, or let it go on in the background.", 120, 5, 3600, "seconds"),
        _n("run.most", "Longest time limit it may ask for", "The longest time limit the model can set itself.", 900, 10, 86400, "seconds"),
        _n("run.window", "Wait for programs with a window", "Nobody closes a window while the model works. So after this long it stops waiting for such a program, leaves it open and goes on.", 8, 1, 600, "seconds"),
        _n("run.keep", "Stop background programs after", "What the model lets run in the background (a server, a long job) is stopped after this long.", 240, 1, 10080, "minutes"),
        _t("run.env", "Environment variables", "One per line: NAME=value (\"environment variables\"). Some programs read their settings from there. Empty is fine.", "", True),
        _t("run.path", "Extra program folders", "One folder per line. Programs in them are found by their name alone, as if they were installed (\"PATH\").", "", True, ("folder",)),
    ]),
    ("box", "Sandbox", [
        _b("box.on", "Use the sandbox", "Not everything goes in there: the model gets one more tool, \"sandbox\", and takes it for programs from the web and for trying things that could break something, or when you say \"run it in the sandbox\". A command runs in a fresh Linux (Docker) or a fresh Windows (Windows Sandbox) that is thrown away afterwards. It can read the project's folder and change nothing in it; what it makes lies in the folder _box. Everything else runs as before.", False),
        _c("box.net", "Internet in the sandbox", "Without internet nothing it reads can leave your PC. With it, a program in the sandbox could send away what is in the project's folder.", "ask", ("no", "No"), ("ask", "Ask me"), ("yes", "Yes")),
        _n("box.gb", "Memory of the sandbox", "At most this much. Windows Sandbox needs at least 4.", 4, 1, 64, "GB"),
        _t("box.image", "Linux image", "Only for Docker: the small Linux it starts, here one with Python in it (about 45 MB). The button below gets it.", "python:3.12-slim"),
    ]),
    ("video", "Working with videos", [
        _b("video.on", "Work with videos", "The model gets one more tool, \"video\": it finds files and folders that are there twice, listens to and looks at your videos and says what they are about, proposes how to sort them, and cuts clips. Your videos are never changed; clips and lists go into the folder videos of the project. Nothing is moved or deleted without your yes. Everything runs on this PC.", False),
        _n("video.every", "A picture at least every", "Only when the loaded model can see. It looks at the changes of the scene, spread over the whole video, one for each stretch of this length: at 60 that is about 60 pictures for an hour, some minutes of work. A smaller number finds more and takes longer. 0 = only what is said.", 60, 0, 3600, "seconds"),
    ]),
    ("input", "Using programs with a window", [
        _c("input.way", "How it works in programs", "What counts when you say nothing about it. In a message you can always say \"with the mouse and keyboard\", \"like a human\" or \"without the mouse\"; that counts for the chat. "
           "The fastest: buttons are pressed and boxes filled through Windows itself, the mouse only where that does not work. Like a human: slow enough to watch along, and for old programs that can not keep up.", "any",
           ("any", "The fastest that works"), ("hands", "Mouse and keyboard only"), ("human", "Mouse and keyboard, like a human")),
        _c("input.path", "How the mouse moves", "Like a person: a slight bend, slower at both ends, a short rest before the click. Straight: evenly. Jump: it is there at once, which some programs miss.", "person", ("jump", "Jump"), ("even", "Straight"), ("person", "Like a person")),
        _c("input.pace", "How fast it moves", "Across the whole screen: about four seconds, two, or one.", "normal", ("slow", "Slow"), ("normal", "Normal"), ("quick", "Quick")),
        _c("input.spot", "Where in a button it clicks", "Another spot each time: inside the button, more often near its middle, never at the edge. In a text box behind the text that stands there. Tabs, sliders and the like are always clicked in the middle.", "random", ("middle", "The middle"), ("random", "Another spot each time")),
        _c("input.type", "How it types", "All at once: the fastest, a box is filled in one go. Evenly, between two limits, or like a person: letter by letter, a person with uneven pauses, longer after a sentence. With \"like a human\" above it types like a person in any case.", "quick",
           ("quick", "All at once"), ("even", "Evenly"), ("range", "Between two limits"), ("person", "Like a person")),
        _n("input.speed", "How fast it types", "For Evenly and Like a person, on average. A quick typist reaches about 8.", 8, 1, 200, "letters a second"),
        _n("input.least", "Shortest pause between letters", "Only for Between two limits. 1000 is one second.", 40, 0, 60000, "milliseconds"),
        _n("input.most", "Longest pause between letters", "Only for Between two limits.", 200, 0, 60000, "milliseconds"),
        _c("input.enter", "New line in what it types", "Many chat boxes send the message at Enter; there Shift+Enter makes the new line.", "enter", ("space", "A blank"), ("shift", "Shift+Enter"), ("enter", "Enter")),
        _n("input.quiet", "Pause while you use the PC", "When you touch the mouse or the keyboard, the model stops using them and goes on this long after your last input. Holding Esc stops it for good.", 15, 2, 600, "seconds"),
    ]),
    ("plan", "Plans", [
        _c("plan.where", "Planner", "In which chats it works. It makes a plan when you say plan, step by step or workflow, or when a wish has several parts, and it repairs the plan on the way.", "always",
           ("test", "Test chats only"), ("always", "All chats")),
        _c("plan.begin", "New plans", "Wait for my go: its first step is red: you see the plan and say \"go on\". In the Plan panel green steps go by themselves, red ones wait; click the sign at the left of a step to switch it.", "go", ("wait", "Wait for my go"), ("go", "Start at once")),
        _c("plan.added", "Steps added along the way", "By the planner, when something failed or was found out. Installing, deleting, sending and paying follow their own rows on the page Permissions in any case.", "go",
           ("wait", "Wait for my go"), ("go", "Start at once")),
        _b("plan.parts", "Show the small steps", "The app puts them in for what always goes the same way: an install (is it here, install, read its help), many files (a way back, one first, then all, count), a program (make it, then run it). Off: the same advice stands inside of the step.", True),
        _b("plan.ask_project", "Ask about its project when I delete a chat", "A project was begun in the chat and no other chat uses it: when you delete the chat you choose, keep it or delete everything it made. Not asked when you saved the project or kept it once. Off: the project always stays.", True),
        _b("plan.chat_folder", "Own folder for a chat", "A chat in which something is made gets a project with a folder of its own in Projects, named like the chat. A chat where you only talk leaves no folder. What you asked for lies in it; the small scripts and tries the model makes for itself lie in its folder _helpers. "
           "When you delete the chat and something lies in the folder, the app asks: it goes to the app's trash (under General, Storage) or it stays. Under \"About this project\" you can save it, then it always stays, and clear out the helper files.", False),
        _c("plan.project", "New project for big jobs", "You can always say it yourself: \"new project called X\" or \"in project X\". When you do not, and the planner thinks the job is one you will come back to:", "ask",
           ("never", "Never"), ("ask", "Ask me"), ("make", "By itself")),
    ]),
    ("mcp", "MCP servers", [
        _b("mcp.on", "Use MCP servers", "Off: the model sees none of their tools. The servers and their settings stay as they are.", True),
        _n("mcp.seconds", "Time limit per call", "How long a tool of an MCP server (tools made by others, tab MCP) may be silent. A server and a single tool can have their own limit there. "
           "A tool that reports progress may go on, up to the longest call.", 120, 1, 86400, "seconds"),
        _n("mcp.most", "Longest call", "A call that reports progress may go on, but ends after this.", 1800, 10, 86400, "seconds"),
        _n("mcp.start", "Time limit for starting", "The first start can take long, because the server is often downloaded first.", 90, 5, 3600, "seconds"),
        _n("mcp.words", "Longest description of a tool", "Every such tool describes itself to the model, and long texts take room in every chat. Longer ones are cut; the whole text stays on the tool's card.", 400, 80, 4000, "characters"),
    ]),
    ("keep", "Undo, copies and trash", [
        _b("keep.trial", "Test run", "For trying things out: jobs work in the agent's folder (trials/work), and a copy of the chat, the thinking and the plan goes to trials/runs, to be looked at later. "
           "Off = live: the same planner and tools in your real chats. The files go to the folder Projects, the chat to Chats, both in the folder of the app.", False),
        _b("keep.change", "Undo for changed files", "A copy is kept before the model changes a file, so it can be put back as it was. Off: no copy is made, by its tools or around a command, and a change can not be undone.", True),
        _b("keep.gone", "Undo for deleted files", "What the model deletes is kept for a while and can be put back. Off: it is deleted FOR GOOD at once, also by a command, and nothing goes to the trash or the Recycle Bin.", True),
        _b("keep.watch", "Undo for commands", "The app looks at the folder before and after each command of the model, so what the command changed or deleted can be undone. The two switches for changed and for deleted files count here too. What you change yourself is not recorded.", True),
        _c("keep.delete", "Where deleted files go", "App's trash: under General, Storage, with a button to put things back. Recycle Bin: the one of Windows.", "trash",
           ("trash", "App's trash"), ("bin", "Recycle Bin")),
        _n("keep.days", "Keep copies and trash for", "After this the copies for undo and the deleted files are removed for good.", 30, 1, 3650, "days"),
        _n("keep.gb", "Most disk space for copies", "When the copies take more than this, the oldest go first. Those of the last day always stay.", 20, 1, 2000, "GB"),
        _n("keep.free", "Always leave free on the disk", "When the disk has less free space than this, the oldest copies go early. Those of the last day always stay.", 15, 0, 2000, "GB"),
        _n("keep.copy", "Largest file to copy", "A bigger file can still be put back after it was deleted, but not after a command wrote over it.", 100, 1, 10000, "MB"),
        _n("keep.files", "Largest folder to watch", "A folder with more files than this is not looked at before and after a command, because that would take too long. Then what a command did there cannot be undone.", 60000, 100, 1000000, "files"),
        _n("keep.mine", "Files it made count as its own for", "What the model made itself it may change freely (Permissions, Files it made itself). After this long such a file counts as one of yours.", 7, 0, 3650, "days"),
        _t("keep.skip", "Folders without undo", "One name per line. Folders that programs fill by themselves and can make again; what a command does in them cannot be undone.",
           ".git\nnode_modules\n__pycache__\n.venv\nvenv\n.trash\npython3152\nruntime\n.mypy_cache\n.pytest_cache", True),
        _t("keep.quiet", "Changes it is not told about", "One per line. Files that other programs write to all the time (downloads, logs). The model is not told when they change, only when one is deleted.",
           "*.log\n*.incomplete\n*.part\n*.crdownload\n*.tmp\n*.lock", True),
    ]),
    ("important", "Important files", [
        _b("important.db", "Databases", "Mark .db and .sqlite files.", True),
        _b("important.git", "Git history", "Mark the .git folder.", True),
        _n("important.code", "Most used code files", "Mark this many from the code map (0 = none).", 10, 0, 100, "files"),
        _b("important.sheet", "From the project sheet", "Mark the files the sheet calls important.", True),
        _n("important.empty", "Counts as deleting from", "Replacing a file so that more than this much of it is gone counts as deleting.", 60, 10, 100, "%"),
        _t("important.lock", "Locked files and folders", "Files or whole folders, one per line. With a folder everything in it is locked. The model can read it, never change or delete it.", "", True, ("folder", "file")),
    ]),
    ("answers", "When it asks you", [
        _n("answers.wait", "Ask timeout", "How long the model waits for your click or your answer when it asks you in the chat. After that it does the job without that step, and the step is written down below, \"Steps it left out\". Nothing waits there: it is for you to look at.", 600, 5, 86400, "seconds"),
        _b("answers.smart", "Smart permissions", "Before a box with Allow comes, the model gets a short question of its own: did you clearly say yes to exactly this? A clear order (\"delete temp.txt\") runs without the box. A wish, a question, \"not yet\" or anything unclear: you are asked. "
           "It also asks you when a switch here says Yes but the thing can not be undone and you did not order it. It never turns No, Off or Put on my list into a yes, never decides about money or security settings, and in timed work it says yes to nothing. New: not tried much yet.", False),
        _c("answers.never", "Something is on Never, and you ask for it yourself", "Ask me: when you clearly say in the chat that it should do exactly this, a box comes: \"You have this on Never. Do it this one time?\" The setting stays as it is. Your model can not bring this box up by itself. It needs Smart permissions. Not in timed jobs. A website you put on never by name stays closed.", "ask", ("no", "It stays blocked"), ("ask", "Ask me")),
    ]),
    ("send", "Do not send", [
        _t("send.rules", "Do not send this sort of thing", "One line each, in your own words: \"do not say what the project is about\", \"nothing about money or my family\". Before a text goes to an outside model, your own model reads it against these lines. Does it break one, it is reworded or you see it first, with the words in question.", "", True),
    ]),
    ("models", "Changing the model", [
        _c("models.switch", "Switch to the best model for the job", "At the start of a job the loaded model says what kind of work it is. Did another one do better there in the tests below, or did you choose one: it is loaded, which takes about a minute. In the middle of a job only with the switch below, never while another chat works, not in timed jobs. New: not tried much yet.", "off", ("off", "Off"), ("ask", "Ask me"), ("auto", "By itself")),
        _b("models.inside", "Also in the middle of a job", "Between two steps of a plan: the step that begins is programming and another model does that better, so it is loaded, does those steps, and afterwards the one from before comes back. Each change costs a minute or two, because the new one has to be loaded and read the job.", False),
        _n("models.steps", "Worth it from", "So many steps of that kind have to lie ahead. A model that you chose yourself for a kind of work is loaded for a single step too.", 2, 1, 10, "steps"),
        _b("models.idle", "Test models while I am away", "New models, and those with tests missing, get their quick speed test and the tests of the kinds of work by themselves. It begins when nobody touched mouse or keyboard and nobody used the model for a quarter of an hour, and loads one model after the other. Come back or is a timed job due: it stops, and the model you had is loaded again, which takes up to a minute. A timed job that lies in the future does not hold it up. While the workshop runs tests, this waits.", False),
    ]),
    ("idle", "When tests may run by themselves", [
        _c("idle.when", "When", "Counts for the tests while you are away, for the model race, and for the workshop's tests. In every case only while nobody uses the PC: a touch of the mouse or a key, dictating, or a job for the model (yours, a timed one, one from the phone) stops them within seconds. A test that was stopped goes on or begins anew later.", "away", ("night", "Only at night"), ("away", "Whenever I am away")),
        _n("idle.from", "Night begins at", "The hour, 0 to 23. Counts only with \"Only at night\".", 23, 0, 23, "o'clock"),
        _n("idle.to", "Night ends at", "The hour, 0 to 23. The same hour as above: all day.", 7, 0, 23, "o'clock"),
        _n("idle.rest", "Begin after", "So long nobody has to have touched mouse or keyboard, dictated, or used the model.", 15, 1, 240, "minutes"),
        _n("idle.busy", "Not while the PC is busy", "Does another program use more than this much of the processor or the graphics card, no test begins; it waits until the PC has been quiet for five minutes. While a test runs this can not be told apart from the test itself. 100: never mind.", 30, 5, 100, "percent"),
    ]),
    ("speed", "Settings of models, and the speed test", [
        _b("models.lean", "Memory-saving start", "For settings you did not choose yourself. Models with experts (MoE) are read from the disk as needed, the experts stay off the graphics card and come onto it when they are used, and Qwen4's big table stays on the disk. The speed test starts from there, and what takes more main memory has to be at least 15% faster; over 2 GB more is never kept. Off: llama.cpp's own defaults, and the speed test goes for speed alone.", True),
        _n("models.floor", "Fast enough from", "For a model that does not fit into the graphics card as a whole. Writes it at least this fast in the speed test, the overflow is fine; slower, and the test says so. For everyday work; a planner may be slower, see the next line.", 20, 1, 200, "tokens per second"),
        _n("models.floor_plan", "A planner may be as slow as", "Planning is little text, so a slow model is fine for it when its plans are clearly better. Slower than this, and it is not worth it.", 2, 1, 200, "tokens per second"),
    ]),
    ("race", "How the race works", [
        _c("race.how", "Model race", "Looks once a day for new models on Hugging Face that fit your card and memory, takes the most promising one, tests it while you are away with the same tests as yours, and removes it again when it is better at nothing. One at a time. \"Only suggest\": it makes the list, you press \"Try it\". \"By itself\": it downloads too, 5 to 25 GB for each model.", "off", ("off", "Off"), ("suggest", "Only suggest"), ("self", "By itself")),
        _t("race.wish", "What you are after", "In your own words, or names: \"good at coding\", \"Gemma\", \"long planning\". Your model puts the list in order by it. Empty = coding, planning and using tools.", ""),
        _c("race.newer", "Something newer than your models", "Looks once a day, with the other updates: has the maker put up the very file you have again, better made, and is there a newer version of the same family that fits this PC? Hugging Face is told the names of your models for that. \"Tell me\": you decide. \"Fetch and test\": it is fetched beside the old one, tested while you are away with the same tests, and used when it is as good or better. The old file stays until you delete it yourself.", "tell", ("off", "Off"), ("tell", "Tell me"), ("switch", "Fetch and test")),
        _b("race.slow", "Also slow ones, for planning only", "A model that does not fit into the card as a whole and has no experts writes only 2 to 8 words a second. It is then tested for planning alone, and kept only when it is worth it: see the next line, and \"A planner may be as slow as\".", True),
        _n("race.worth", "A slow one has to be better by", "So many points of 100 more right in the planning tests than your best one.", 10, 1, 60, "points"),
        _b("race.remove", "Remove what is better at nothing", "Better = more right in one kind of work, or as good and at least a tenth faster. Only what the race itself fetched is ever removed. Off: all of them stay.", True),
    ]),
    ("activity", "The log", [
        _b("activity.on", "Write down what the agent does", "One line for each thing it does on this PC, on this PC only. Off: nothing is written, and nothing is marked in the chat.", True),
        _b("activity.mark", "Mark it in the chat too", "What is worth a look is red among the steps of the reply, the moment it happens.", True),
        _c("activity.say", "The model sums it up too", "The diary is built by the app alone. With this the loaded model reads those lines and writes two to four sentences, which stand above them, marked \"in the model's words\". The app checks them: a website, a file, a number or an amount that is not in its own lines, and they are not shown; what is red and missing in them is added. "
           "The app's lines always stay. After each job: the model is busy with it for some seconds each time.", "off", ("off", "Off"), ("click", "When I click"), ("job", "After each job")),
        _n("activity.away", "You are away after", "So long without the mouse or a key in Symphony's window, or with another window in front. What it does then, it does on its own, and more of it counts as worth a look.", 5, 1, 240, "minutes"),
        _n("activity.old", "A file is old after", "When it deletes a file that was not touched for so long, the line says so.", 30, 1, 3650, "days"),
        _n("activity.days", "Keep the log for", "After that the lines go. The files themselves are kept as set under General, Storage.", 90, 1, 3650, "days"),
    ]),
    ("app", "Running", [
        _b("app.tray", "Icon by the clock", "The app goes on when you close its window: timed jobs, long work, talking to its page from the browser. A click on the icon opens the window again, a right click has Quit. Off: closing the window ends the app and unloads the model.", False),
        _b("app.names", "Name my chats", "The model gives a chat a short name once it is clear what it is for, in place of the first words you said, and looks again when the chat goes on. A project that was made for this chat gets the same name. Double click on a name to give your own; that one stays. Takes the model a second or two.", True),
        _b("app.fold", "Fold away what does not count now", "Some settings only count with a certain choice at another one, such as the hours of the night when tests may only run at night. They are then folded away behind three dots beside that other setting; a click shows them. What you set there is kept. Off: every setting always stands on the page.", True),
        _b("app.pictures", "Pictures in the chat", "Ctrl+V, dragging a file in, or the small button in the row of the message box. A picture is kept as long as the chat and is deleted with it. The model sees it when it can see pictures. Off: only text goes into the box, and the model has no tool to look at a picture again.", True),
        _n("app.picture_side", "Longest side of a picture", "A bigger picture is made smaller before it is kept. Bigger = small text is easier to read, but each one takes more of the context.", 1600, 600, 4000, "pixels"),
    ]),
    ("typist", "Type my clipboard", [
        _b("typist.on", "Type my clipboard with a key", "For windows where pasting does not work: press the keys, and what is on this PC's clipboard is typed letter by letter into the window in front. Esc, the same keys again, or changing the window stops it. It also types into password boxes, for it is you who presses.", False),
        _c("typist.where", "Works in", "Only listed programs: those above that have their own \"How it types\". Everywhere else the keys do nothing.", "all", ("listed", "Only listed programs"), ("all", "Every program")),
        _c("typist.paste", "Ctrl+V types instead of pasting", "Your own Ctrl+V: the text of the clipboard is typed letter by letter instead of pasted. Where I set it: only in programs and on websites whose \"How it types\" is not \"All at once\" (Computer use, Programs or Browser, click the name). Pictures and files are pasted as always. Esc stops it.", "off", ("off", "Never"), ("listed", "Where I set it"), ("all", "Everywhere")),
        _t("typist.keys", "The keys", "Ctrl, Alt, Shift or Win, and one letter, number or F1 to F12.", "ctrl+alt+v"),
        _c("typist.style", "How it types", "Between two limits: each letter waits a random time between the shortest and the longest pause. Like a person: uneven, longer rests after a sentence and between words; the speed below stays the average.", "even", ("even", "Even"), ("range", "Between two limits"), ("human", "Like a person")),
        _n("typist.least", "Shortest pause", "Only for Between two limits. 1000 is one second.", 40, 0, 60000, "milliseconds"),
        _n("typist.most", "Longest pause", "Only for Between two limits.", 200, 0, 60000, "milliseconds"),
        _c("typist.enter", "New line", "What is pressed where the text has a new line. Many chat boxes send the message at Enter; there Shift+Enter makes the new line.", "enter", ("space", "A blank"), ("shift", "Shift+Enter"), ("enter", "Enter")),
        _n("typist.wait", "Wait before it begins", "Time to click into the right box after you pressed the keys.", 0, 0, 30, "seconds"),
        _n("typist.speed", "Speed", "Slow programs and remote windows lose letters when it is too fast.", 30, 2, 200, "letters a second"),
    ]),
    ("backup", "Backup", [
        _b("backup.auto", "Back up by itself", "While the app runs, it makes a new backup of settings and chats in the folder above when the last one is old enough. Is the drive not there, it tries again every hour and says so here.", False),
        _n("backup.days", "Every", "The first one is made right after you switch it on.", 7, 1, 365, "days"),
        _n("backup.keep", "Keep the last", "Older ones that the app made by itself are deleted. Those you made with the button always stay.", 5, 1, 100, "backups"),
        _b("backup.projects", "Projects too", "Can be large: see the size above.", False),
    ]),
    ("phone", "How they behave", [
        _n("phone.minutes", "Look for messages every", "E-mail works with a mail server (IMAP for reading, SMTP for sending), not with a web page. While a question waits for your answer it looks every half minute.", 5, 1, 240, "minutes"),
        _n("phone.wait", "Waits for your yes", "When it asks you something on the phone. After that it goes on without it, and the question goes into the queue on the page Permissions, Unanswered questions.", 30, 1, 1440, "minutes"),
        _n("phone.progress", "Sign of life every", "During long work you began from the phone: one line, what it is doing. 0 = never. For one job alone, write it into its job flow.", 0, 0, 240, "minutes"),
        _n("phone.late", "Counts as old after", "Telegram and your mailbox keep what you write while the PC is off or asleep. What is older than this when the PC wakes is an old message.", 60, 5, 1440, "minutes"),
        _c("phone.old", "Old messages", "It always says so when a message is old. Only tell me: nothing is done, you write it again if it still counts.", "ask", ("say", "Only tell me"), ("ask", "Ask me first"), ("do", "Do them")),
        _t("phone.quiet_from", "Quiet from", "Like 22:00. In the quiet time nothing comes by itself: results of timed jobs and signs of life wait until it is over. Your own messages are answered at any time. Empty = no quiet time.", ""),
        _t("phone.quiet_to", "Quiet until", "Like 07:30.", ""),
        _n("phone.most", "Most messages by itself", "What a job may send you of its own accord. So a job that runs in circles does not ring all night.", 20, 1, 200, "an hour"),
        _n("phone.file_mb", "Largest file", "In both directions the way itself has a limit too: Telegram gives 20 MB to the PC and 50 MB to you, a mail about 18 MB.", 20, 1, 50, "MB"),
        _c("phone.files_out", "Send files to my phone", "They pass through Telegram or your mail provider. Files with keys and passwords are never sent. In timed jobs nobody is asked, so Ask me means no there.", "ask", ("no", "No"), ("ask", "Ask me"), ("yes", "Yes")),
        _b("phone.awake", "Keep the PC awake", "A PC that sleeps can not hear you. On: it does not fall asleep while a way is switched on; the screen may go dark. It costs power day and night.", False),
    ]),
    ("phone_may", "What may be allowed from there", [
        _b("phone.only_talk", "Only messages", "It answers, reads and looks things up, and does nothing else, also where the page Permissions says Allow.", False),
        *(_c(f"phone.may.{id_}", label, help_, usual, ("no", "Only at the PC"), ("ask", "Ask me there")) for id_, label, help_, usual in (
            ("app", "Questions of the app", "Load another model for this job? Make a project of it?", "ask"),
            ("files", "Change or delete files", "A copy is kept, so it can be undone.", "ask"),
            ("commands", "Run commands and scripts", "Where the page Permissions says Ask.", "ask"),
            ("sites", "Work on websites", "In your browser: a new website, forms, terms, cookies. Not signing in and not paying.", "no"),
            ("programs", "Mouse and keyboard", "You can not see the screen from outside.", "no"),
            ("send", "Send something out", "Git push, posts, uploads, mails to others, asking an outside model.", "no"),
            ("install", "Install or remove", "Programs and code libraries.", "no"))),
        *(_c(f"phone.may.{id_}", label, help_, "no", ("no", "Only at the PC"), ("ask", "Ask me there"), ("yes", "As at the PC")) for id_, label, help_ in (
            ("money", "Money", "Pay, buy, order, subscribe. Careful: whoever holds your phone or gets into your account could do it too. \"As at the PC\": what needs no question there needs none here, such as a website with a limit of yours."),
            ("secrets", "Passwords and keys", "Reading, typing or making them, and signing in somewhere."), ("security", "Security and Windows itself", "Settings of this app, permissions, firewall, registry, administrator, shutting down."),
            ("final", "Delete without a copy", "Also throwing away saved work in git."))),
    ]),
    ("notice", "Messages", [
        _b("notice.on", "Windows notifications", "A small Windows message when a reply took longer than a minute, or when it waits for Allow, and you are looking at something else.", True),
    ]),
    ("voice", "Speaking to the model", [
        _c("voice.tidy", "Clean-up of what you said", "Light: at once, by plain rules. Words said twice, words broken off, um, uh, a \"you know\" between commas, and the full stop the listener puts where you only stopped to think. "
           "By the model: light first, then the loaded model makes it readable just before it is sent; same words and same meaning. The app checks that every number, name, path, \"not\" and order is still there and nothing new came in, else the light one stays. "
           "What you really said is always kept: \"As I said it\" below the message box, or say \"as I said it\".", "light", ("off", "Off"), ("light", "Light"), ("model", "By the model")),
        _c("voice.tidy_there", "Clean-up in other programs", "When you dictate where your cursor is. By the model takes longer there: after each pause your words stand there first, and a few seconds later the model's take their place. With a pinned window or \"Paste\" they come only when the model is done.", "light", ("off", "Off"), ("light", "Light"), ("model", "By the model")),
        _b("voice.doubts", "Mark words it was not sure of", "A thin line under words the listener may have misheard. Click one: other choices, or type it. What you leave marked is told to the model in a short note, so that it asks you before it deletes, buys or sends something because of such a word. In other programs the line below the message box names them.", True),
        _b("voice.join", "Pauses in the middle of a sentence", "You may stop to think. When you go on, the pieces are listened to once more as one, and that better text takes the place of the quick one. Off: each piece stays as it was heard alone, which is less work for the processor.", True),
        _b("voice.write", "Spoken punctuation", "\"Comma\", \"period\", \"question mark\", \"quote ... end quote\", \"new line\" and \"new paragraph\" become signs.", True),
        _b("voice.signs", "Only the punctuation I say", "Commas and full stops that were not said by name are left out, because the listener puts one at every pause. Question marks stay. Off: the listener's own signs stay too.", True),
        _b("voice.live", "Words while you talk", "They appear about every second and are put right at the next pause. A pinned window gets them at once while it is the one in front; does it lie behind another one, they come at each pause, or it would jump to the front all the time. Not with \"Paste\". Off: they come at each pause only, which is less work for the processor.", True),
        _b("voice.orders", "Voice commands", "Said alone, between two pauses: \"send it\", \"scratch that\", \"backspace ten words\", \"delete the last sentence\", \"change lama to llama\", \"learn the word Ornith\" (also spelled), \"clear everything\", \"read it to me\", \"stop\", \"allow it\", \"go to sleep\". In the middle of a sentence they are ordinary words.", True),
        _t("voice.wake", "Wake words", "For talking without the mouse (the headphones beside the microphone): it only listens after these words. Two or three words that you do not say by chance work best.", "hey agent"),
        _t("voice.names", "Names it should know", "One per line, spelled as you want them: people, programs, projects. Or say: learn the word ...", "", True),
        _c("voice.put", "Dictate anywhere: how the text gets there", "Letters works nearly everywhere. Paste is for windows that take no letters, such as another PC through Moonlight with a shared clipboard; your clipboard then holds what you said last.", "letters", ("letters", "Type the letters"), ("paste", "Paste it")),
        _c("voice.line", "Dictate anywhere: \"new line\" is", "In a chat, Enter would send. Shift+Enter makes a new line nearly everywhere. \"Send it\" and \"press enter\" always press Enter.", "shift", ("shift", "Shift+Enter"), ("enter", "Enter")),
        _b("voice.short", "Short spoken answers", "While you talk without the mouse, the model says the answer in one to three sentences; lists, code and details stand on the screen below. Off: it answers as in writing, and the first sentences are read.", True),
        _b("voice.barge", "Interrupt it by talking", "It stops reading and listens. It tells your voice from its own by the words. Does it stop by itself, or miss you: switch this off, then only \"stop\" and the wake words count while it reads.", True),
        _n("voice.turn", "Send by itself after a pause of", "0 = never: only \"send it\" sends, however long you think. With a number, what stands in the box is sent when you have said nothing for so long.", 0, 0, 120, "seconds"),
        _n("voice.far", "Spoken progress every", "While it works for a long time and you talk without the mouse. 0 = never.", 2, 0, 60, "minutes"),
        _n("voice.awake", "Go to sleep after", "So long without a word from you, and with nothing in the box. Then it waits for the wake words. 0 = never.", 10, 0, 240, "minutes"),
        _b("voice.send", "Send right after dictating", "What you said is sent as soon as it is written down. Off: it stands in the box first, so you can correct it.", False),
        _t("voice.file", "Your own model file", "Put any model file for whisper.cpp (ggml-....bin) into runtime\\voice and write its name here. Empty = the one in use in the list above.", ""),
        _c("voice.second", "Second listening", "When you go on after a pause, the whole sentence is listened to once more. A bigger model can do that one: you see your words at once from the quick one, and the better ones a few seconds later. It needs its size in normal memory, beside the quick one. "
           "Only for models that are on this PC. \"Which one is best for my voice?\" shows whether it is worth it.", "same", ("same", "The same model"), *((k, voice.TITLES[k]) for k in ("medium", "best", "turbo8", "large"))),
        _c("voice.model", "Which one listens", "Works for those that were downloaded; the microphone in the chat does that the first time.", "small", *((k, k) for k in voice.MODELS)),
    ]),
    ("stay", "Keep the headphones awake", [
        _b("stay.on", "Keep them awake while I use the PC", "For headphones that go to sleep when nothing plays. While you use mouse or keyboard, a hiss too quiet to hear goes to the sound output that is chosen in Windows, also when Symphony's window is closed but it still runs. It takes a little of their battery.", False),
        _n("stay.minutes", "Stop after so long without mouse and keyboard", "Then they may go to sleep. It begins again with your next touch. 0 = it never stops. As long as it plays, Windows does not go to sleep by itself.", 15, 0, 240, "minutes"),
        _n("stay.level", "Loudness of the hiss", "1 is the quietest, each step is twice as loud. Do you hear it: lower. Do the headphones still go to sleep: higher.", 4, 1, 10),
    ]),
    ("mine", "Other voices", [
        _c("mine.who", "Whose words count", "The one who starts: the first voice after you switched the headphones on, or after the wake words, and it stays with that voice; others and the television are left out. Nothing has to be taught. Only my voice: always yours, once you have taught it below. "
           "A small line under the message box says what was left out, and a click takes it in all the same. All of this needs the small model above; without it everybody counts.", "start", ("all", "Everybody"), ("start", "The one who starts"), ("mine", "Only my voice")),
        _n("mine.again", "Free for a new voice after", "With \"The one who starts\": when that voice was silent for so long, somebody else can take over. The first voice gets it back as soon as it speaks again.", 3, 1, 120, "minutes"),
        _n("mine.strict", "How strict", "Is somebody else written down: to the right. Does it leave you out: to the left, or add a sample of how you sounded.", 5, 0, 10),
        _c("mine.short", "Very short words", "\"Yes\", \"stop\", \"send it\": in about a second there is too little to hear whose voice it is. Right after my voice: they count when you said something longer in the last 30 seconds. With the wake words before them they always count, and \"stop\" always stops the reading.", "after", ("wake", "Only with the wake words"), ("after", "Right after my voice"), ("all", "Always")),
        _b("mine.learn", "Learn more by itself", "When it is very sure that a long sentence was yours, it keeps a sample of it, eight at most. So it follows your voice through the year. You can remove them above under Learned by itself.", False),
    ]),
    ("learn", "Learning from mistakes", [
        _b("learn.on", "Learn from failed commands", "When a command failed and another form of it worked, the app writes both down and uses the right one the next time. It costs no time: the model is not asked. "
           "What hangs on the files of a project counts only there, everything else everywhere. See it, or say where it counts, on the page Tools, under What it learned. Off: nothing new is written down, what it knows is still used.", True),
        _b("learn.lessons", "Lessons", "Say \"learn this\" or \"remember that mistake\", and the model writes one short lesson: what went wrong, what works, and in which jobs it counts. It goes along only when your message is about such a job, at most three at once. Off: none is written and none goes along.", True),
        _c("learn.look_back", "Review a job that went badly", "When three or more steps of a job went wrong, your model looks at it once more afterwards and may write one lesson. It takes about half a minute and stops as soon as you write. Ask: it waits on this page until you press Keep.", "ask", ("off", "Off"), ("ask", "Ask me"), ("on", "Keep it at once")),
    ]),
]
SETTINGS = {s["id"]: s for _g, _t2, items in GROUPS for s in items}
TOOL_STATES = ("on", "ask", "off")
NAMED = "named"                                       # a tool the model made: off, except in a chat where he names it


def own_tool(name: str) -> bool:
    """Made by the model or by him, neither built in nor of an MCP server."""
    from .agent_tools import ACTION
    return "__" not in name and name not in ACTION


def default(id_: str):
    if id_ in SETTINGS:
        return SETTINGS[id_]["default"]
    part = id_.split(".")
    if part[0] == "do":
        return next((d for a, _l, _h, d in ACTS if a == part[1]), "yes")
    if part[0] == "file" and len(part) == 3:
        return next((d[WAYS.index(part[2])] for a, _l, _h, d in PLACES if a == part[1] and part[2] in WAYS), "yes")
    if part[0] == "tool" and "__" in id_:       # a tool of an MCP server (see core/mcp): somebody else's program, so it asks until the user says otherwise
        return "ask"
    if part[0] == "tool":
        return NAMED if own_tool(id_.split(".", 1)[1]) else "on"
    return None


def known(id_: str) -> bool:
    part = id_.split(".", 1)
    return (id_ in SETTINGS or (part[0] == "tool" and len(part) == 2 and 0 < len(part[1]) < 80)
            or id_ in {f"do.{a[0]}" for a in ACTS} or id_ in {f"file.{p[0]}.{w}" for p in PLACES for w in WAYS})


def clean(id_: str, value):
    """The value as it may be saved. ValueError says what is wrong."""
    if not known(id_):
        raise ValueError(f"There is no setting called {id_}.")
    rule = SETTINGS.get(id_)
    if rule is None:
        allowed = ((*TOOL_STATES, NAMED) if own_tool(id_[5:]) else TOOL_STATES) if id_.startswith("tool.") else ANSWERS
        if value not in allowed:
            raise ValueError(f"{id_}: choose one of {', '.join(allowed)}.")
        return value
    if rule["type"] == "switch":
        return value is True
    if rule["type"] == "number":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{rule['label']}: type a number.") from None
        if not rule["min"] <= number <= rule["max"]:
            raise ValueError(f"{rule['label']}: from {rule['min']} to {rule['max']}.")
        return int(number) if number == int(number) else number
    if rule["type"] == "choice":
        if value not in [c[0] for c in rule["choices"]]:
            raise ValueError(f"{rule['label']}: choose one of the list.")
        return value
    return str(value or "")[:20_000].replace("\r\n", "\n").strip()


class Options:
    """opt("run.seconds"), opt("do.install"), opt("file.windows.delete"), opt("tool.delete")."""

    def __init__(self, settings: dict) -> None:
        saved = settings.get("agent")
        self.saved = saved if isinstance(saved, dict) else {}
        if "tool.box" in self.saved and "tool.sandbox" not in self.saved:      # its name until 0.15.0
            self.saved = {**self.saved, "tool.sandbox": self.saved["tool.box"]}

    def __call__(self, id_: str):
        if id_ in self.saved:
            try:
                return clean(id_, self.saved[id_])
            except ValueError:              # an old or broken value: the default
                pass
        return default(id_)

    def lines(self, id_: str) -> list[str]:
        return [x.strip() for x in str(self(id_) or "").splitlines() if x.strip()]


def change(settings: dict, changes: dict) -> dict:
    """The new "agent" part of settings.json. None = back to the default."""
    saved = dict(settings.get("agent") or {})
    for id_, value in changes.items():
        if value is None:
            saved.pop(id_, None)
            continue
        value = clean(str(id_), value)
        if value == default(id_):
            saved.pop(id_, None)
        else:
            saved[id_] = value
    return saved


def page(settings: dict) -> dict:
    """Everything the Tools page needs to draw the switches."""
    opt = Options(settings)
    return {"answers": [[a, SAY[a]] for a in ANSWERS],
            "acts": [{"id": f"do.{a}", "label": label, "help": help_, "value": opt(f"do.{a}"), "default": d}
                     for a, label, help_, d in ACTS],
            "places": [{"label": label, "help": help_,
                        "cells": [{"id": f"file.{p}.{w}", "value": opt(f"file.{p}.{w}"), "default": d[i]} for i, w in enumerate(WAYS)]}
                       for p, label, help_, d in PLACES],
            "groups": [{"id": g, "title": title, "items": [dict(s, value=opt(s["id"]), **options_needs.of(s["id"])) for s in items if not s.get("old")]} for g, title, items in GROUPS]}
