<!--
page: The chat
opens: chat
files: static/js/chat.js, static/js/askbox.js, static/js/chat_names.js, static/js/live_open.js, static/js/pictures.js, static/js/notes.js, static/js/file_links.js, static/js/job_live.js, static/js/job_run.js, web/api_files.py, core/chat_name.py, core/steer.py, core/turns.py, core/context_budget.py, core/old_chats.py, core/approvals.py
-->
# The chat

Here you tell the agent what you want. It answers, and it does things: it reads and changes files, runs commands, searches the web. You see every step.

## The thinking
Before it answers, the model thinks. You can read along: the thinking stays open until you have scrolled past it. Under General, Appearance, "Thinking", you can have it closed, open only while it thinks, or always open. What you open or shut yourself stays that way.

## Keys

| Key | What it does |
|---|---|
| Enter | Sends |
| Shift + Enter | A new line |
| Ctrl + V | Puts in text, or a picture |
| Ctrl + E | Marks something as code |

- **Tool steps** stand as one line each. Click one to see what came back. Under General, Appearance, "Open tool steps" shows the newest one open.

## While it works
- **Thinking and steps** open by themselves while they run, and shut when the next one begins. What you open yourself stays open. Change it under General, Appearance, "Open by itself while it works".
- **You can go on writing.** What you send now reaches the model at its next step: "leave out the ones from 2019". It needs at least one tool switched on.
- **"Stop"** as the first word of a message stops the work, and so does the stop button.
- **Several chats:** there is one model, so one chat works and the others wait in line. While a chat waits for your answer, the next one has the model.
- **A chat goes on working** while you look at another one or at the settings. Closing Symphony's window ends the work, unless the icon by the clock is switched on (General).

## The answer
What you asked for stands in the chat itself. A file comes only when you ask for one, or when it is too long to read here. If the model answers only with "I made a file", Symphony shows the file in the chat.

- **Files and websites are links,** also in the steps. Click a file to open it. For one that can run, its folder opens.
- **Show here** under an answer puts the file into the chat.

## A timed job in the chat
A timed job runs in the chat that made it, and it is like any other answer: a line marks where it began, and you see its thinking and its steps.

- **What you write goes to the job** while it runs. It reads it at its next step. "Stop" as the first word, or the stop button, ends it.
- **Questions:** are you in that chat, and have you touched mouse or keys in the last three minutes, it asks you there. Otherwise it goes on without that step.
- **At the end** its steps fold into one line. What it found and its files stay in the chat, for every run. "OK, seen" only takes the mark "new" away.
- **Afterwards** you talk with the chat again. It knows the results, and can look up what a run did.

Each run begins with an empty memory: it does not know what stands above it. The steps are kept for 30 days, the results longer.

## When it asks you
Some steps need your yes. A box comes up in the chat, with what it wants to do:
- **Once, In this project, Always:** it runs. The last two count for exactly this thing from now on. Some questions have only **Allow**.
- **No:** it is not done. **Later:** the job goes on without it, and the question waits under "Waiting for you".
- **Say something with it:** write to the model. "Send only this" does not run the step, the model does it your way.
- **Ask it why:** it explains itself first. The question stays open.

If you do not answer in time (10 minutes, unless you change it), the job goes on without that step. What was left out stands under "Waiting for you", above the list of chats. What it may do without asking: see Permissions.

## Undo
After a reply that changed files there is a line that says what changed, with a button to put it back. A file that somebody changed afterwards is left alone. Deleted files are in the trash: General, Updates and start, Storage.

## The list of chats
The small line (–) beside a name hides a chat. It goes into "Hidden chats" below the list and comes back with a click; nothing is lost. When the list gets too long, the oldest go there by themselves.
In the chat of a timed job, and in chats of its project, a button over the message box runs the job at once.
A chat that is at work has a name that shines. A timed job leaves its results in the chat that made it: every run is there with what it found and its files, its steps folded. The green number beside the chat counts the results on which you have not pressed "OK, seen". At the job you can choose another chat, or one of its own under "Timed jobs". Jobs without a chat, and messages from your phone, stand above the list while they run, with an X that stops them.
- **Names** come by themselves, once it is clear what the chat is for. Double click on a name, or press F2, to give your own. Yours stays.
- **Search** looks through all chats, also through what was said in them.
- **Deleting** a chat with the x: if only this chat used a project, you are asked whether the project shall go too.

## What the model remembers
- **In one chat:** everything, until its memory (the "context") is full. The small numbers at the bottom left show how full it is. In a long job Symphony clears the chat for the model by itself and keeps the plan, the place in it, and your own words. You still see everything.
- **From other chats:** nothing by itself. When you speak of something from before, the model can search your old chats. A new chat in a project gets a list of that project's jobs.
- **Notes:** say "remember that ..." and it writes a note that counts in every later chat. Say "learn this" after a mistake, and it writes one that goes along only when a message is about such a job.
  - Notes for everything stand under Chat, Roles, "Notes". Notes of one project stand under Jobs, Projects, in that project, with its jobs and the commands it learned.
  - **Edit** changes the words, when a note goes along (always, only when it is about something, only for some roles), and for which project.
  - After a job in which several steps went wrong, your model may suggest a note. It waits at the top of the list until you press **Keep** or **No**. Switch: "Review a job that went badly", below the notes.

## Known limits
- The model can be wrong, and it can sound sure while it is. Check what matters.
- If you delete a chat with the x, the notes the program keeps about it (every tool step, and its thinking) stay on the disk until you delete them under Storage.
- A large picture, such as one of your whole screen, is made smaller for the model. It can look at each part in full size when something is too small to read. If it reads small text wrongly, say: "look at it in full size".
- A picture in the chat can be looked at by the model, but not yet used as a file.
