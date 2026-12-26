# 9. The project around the planner. PARTLY BUILT
BUILT 12-25 21:20 (`core/project_jobs.py`, `web/api_projects.py`, `static/js/project_pick.js`): a list under the message box chooses the chat's project or makes one; an empty chat of a project shows its open and finished jobs with "Go on here"; "go on with project X" in a new chat brings the open job there with its plan and results (the old chat says so). A new chat is told the project's jobs. Relative paths start in the project's folder. PLAN.md there = a copy to read. A project can USE others (`core/project_also.py`): their files, workflows and results are at hand in all its chats, and what these use comes along. MERGE copies one into another, the old folder stays. KEEP FOR REAL takes a project of a test run, with the workflows and manuals for all, to the real place. WHAT IT KEEPS (`core/project_shelf.py`): the app looks into the folder (workflows, research, documents, programs) and tells every new chat what is there. TOOLS BY PROJECT (`core/project_tools.py`): on, ask or off only here. All of it: list under the message box, "About this project". Not built: a click on a goal to work on it, "I also want ..." as a new goal over chats, dates on results, files at hand.
Today a project is a name and a folder with notes, a project sheet and what was learned about tools. It gets the plan of 8 and outlives every chat. (he) = his words of 12-25 10:15, (C) = Claude's proposal.

## The folder
- (he) A folder for projects that the agent may use by default, or the app takes care of it.
- (he, 12-25 19:39) Real projects and their files stand OUTSIDE of the agent's folder: `C:\Users\Ghost\AI-Projects\<name>\`, full access without asking inside it. An existing folder elsewhere can be chosen instead. Test runs: `ai-agent/trials/work/<name>/`.
- In it: `plan.md` (the plan as readable text, written by the app), `notes/`, `research/`, `work/`. The plan itself is kept by the app; the file is a copy to read. Chats and thinking never stand there, they are in `AgentChats` (`core/home.py`).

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
