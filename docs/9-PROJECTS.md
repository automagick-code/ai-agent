# 9. The project around the planner. PARTLY BUILT
BUILT 12-25 21:20 (`core/project_jobs.py`, `web/api_projects.py`, `static/js/project_pick.js`): a list under the message box chooses the chat's project or makes one; an empty chat of a project shows its open and finished jobs with "Go on here"; "go on with project X" in a new chat brings the open job there with its plan and results (the old chat says so). A new chat is told the project's jobs. Relative paths start in the project's folder. PLAN.md there = a copy to read. A project can USE others (`core/project_also.py`): their files, workflows and results are at hand in all its chats, and what these use comes along. MERGE copies one into another, the old folder stays. KEEP FOR REAL takes a project of a test run, with the workflows and manuals for all, to the real place. WHAT IT KEEPS (`core/project_shelf.py`): the app looks into the folder (workflows, research, documents, programs) and tells every new chat what is there. TOOLS BY PROJECT (`core/project_tools.py`): on, ask or off only here. All of it: list under the message box, "About this project". Not built: dates on results, files at hand.
Today a project is a name and a folder with notes, a project sheet and what was learned about tools. It gets the plan of 8 and outlives every chat. (he) = his words of 12-25 10:15, (C) = Claude's proposal.

## The roadmap (built 12-26, first version)
His words: "basically a planner inside of a planner", "a rough sketch plan", "we could go back to those individual pieces later". How it differs from a plan stands in 8.
- START: say "let's build a roadmap", then list what you want, in one message or many. The model only collects and sorts; no work begins. "That's all" (or the button) ends it. A single thing at any time: "put dark mode on the roadmap". Without a project the model asks for its name first.
- YOUR WORDS: the model gives an item a short name and says where your passage begins. The app cuts the passage out of your message itself, so nothing is reworded.
- ASKED ONCE: a message in a project with five or more separate big wishes brings the box "Put these on a roadmap?", at most once in a chat. Deny = the work begins as always. The test is plain code and careful: one program with many demands, small repairs, "plan" or "now" never bring it, and it misses some.
- GO ON: "let's do the login one", or click the item and "Work on this". By a click it gets a chat of its own (an empty one is used), with an ordinary plan for that item only. Is it open in another chat: the click goes there; said in another chat, the job comes along. A chat has one job at a time.
- STATES: idea, being worked on (with the steps of its plan), done, dropped. When the work ends the app asks "Is it done?"; "yes, done" or a click closes it. The model may not close or begin an item unless your last message sounds like it; the app checks your words for that.
- AT THE RIGHT: a list over the plan, folded when empty. A click on an item shows your words, the notes, and: done, drop, earlier, later, rename, add to it.
- WHAT THE MODEL SEES: one line at the start of a new chat (how many, the open names, 25 at most). It reads an item whole with the tool roadmap. In a chat that is under way nothing sent before changes; new items come with the tool's answers.
- Merged projects: their roadmaps too. PLAN.md shows the roadmap at its top.
Files: `core/roadmap.py` (the list, `roadmap.json` beside the chats), `roadmap_words.py` (what he means), `roadmap_chat.py` (in the chat), `web/api_roadmap.py`, `static/js/roadmap.js`, `roadmap_card.js`, `static/roadmap.css`. The tool can be switched off on the Tools page, then the chat does nothing of this.
OPEN: tried with a made-up model only. Whether the real one sorts a long spoken list well, and copies the first words exactly, is not known. No dragging yet, only earlier and later.

## The folder
- (he) A folder for projects that the agent may use by default, or the app takes care of it.
- (he, 12-25 19:39) Real projects and their files stand OUTSIDE of the agent's folder: `C:\Users\Ghost\AI-Projects\<name>\`, full access without asking inside it. An existing folder elsewhere can be chosen instead. Test runs: `ai-agent/trials/work/<name>/`.
- In it: `plan.md` (the plan as readable text, written by the app), `notes/`, `research/`, `work/`. The plan itself is kept by the app; the file is a copy to read. Chats and thinking never stand there, they are in `AgentChats` (`core/home.py`).

## A folder for every chat (BUILT 12-26, `core/chat_folder.py`, `core/folder_safe.py`, `web/api_chat_folder.py`, `static/js/chat_delete.js`)
A switch under Settings, Plans; off at first. A new chat gets a project with its own folder, named like the chat, unless he names a project or the planner makes one. What he asked for lies in it, what the model makes for itself lies in `_helpers`. The model is told so; nothing forces it.
- Other chats do not see such a project in the list until it is saved ("About this project", Save this project) or its chat is gone.
- Chat deleted: the app shows what goes and asks. The folder goes to the app's trash (keep.days, 30), or he keeps it. A project that was begun in the chat without that: see below. Else a chat is deleted without a question, as before.
- It stays when: he saved it; it does not stand straight in AI-Projects or trials/work; there is a link or junction (itself, above it, or in it); he opened or locked something there; another chat, project, timer, waiting step or note uses it; the chat moved to another project; it changed after the question; something in it is in use.
- Files the app has no record of making: they stay, with everything beside them; only `_helpers` goes, when all in it is known. Such a list is `made.json`; what a program in the background wrote is not in it, so that stays too.
- "Clear out" in the same window puts only `_helpers` in the trash, for any project in the app's own place.
- Not covered: chats that fall off the end of the list (30) keep their folder; the texts of a deleted chat in AgentChats stay as before.

## Across chats
- A project is selected at the top of a chat. From then on what he asks belongs to it.
- He clicks a goal or a card: the chat gets the goal, the results so far, the open step and what that card needs, and goes on there.
- "I also want to add MCP tools" becomes a new goal at the end of the list. The app says so in one line; he can move it, or say "no, part of this one".
- "Where are we?" is answered from the plan, without a job.
- Results stand with their goal and carry their date. A result that names a file that is gone says so.
- He can move, add, skip and tick by hand.

## Files at hand
(he) The app could keep the project's files open, so the model only says "change this line".
(C) Opening and finding files costs the app next to nothing. What costs is the model reading them: about 1,200 tokens a second, and room in its window. And it has to see a line once to change it rightly. So the gain is in what the app hands over by itself:
1. When a step opens, the app adds the parts that step names (the function, the file's list of contents), so the model does not have to search.
2. The app holds the project's files and the map of who calls whom ready, and follows changes. Changing by name ("in function X ...") goes without a search.
3. Big files stay outside the chat; only the parts asked for come in.
To be measured with and without: searches, tokens read, time.

## What earlier tries taught
- Projects that the model guessed made stray projects and mixed-up memories. So: one is made when he says so.
- A store of thoughts the model filled itself was hardly used and once steered it wrong. So: results and notes only.
- Nothing is kept without a source; "tool X does not work" never without the failed call; old things carry their date.

## Decided 12-25
The folder for each project as above, with full access inside. Several projects active at once. It goes on by itself, with a switch at each step. Still to be tried: when the app offers to make a project.

## Hide or delete a project (0.11.0, his word 12-27 07:38)
`core/project_drop.py`, page Projects. Hide: nothing goes, "Show again" at the bottom. Delete everything: chats (for good), sheet, roadmap, its own notes and tool cards, and the folder into the app's trash, but the folder only when the app made it in its own place (`folder_safe.safe`). He sees before what goes; when it changed since, nothing is deleted.
- 12-29 00:55, `core/project_ask.py` (switch `plan.ask_project`, on): a chat is deleted, its project is used by no other chat, note of another project or timer, stands in the app's place for projects and was not saved: "Keep the project" or "Delete the project too" (`project_drop.delete`, the folder goes to the trash). Kept or saved once (saved_projects.json) = not asked again. "Save this project" is in the window of every project.
