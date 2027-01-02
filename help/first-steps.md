<!--
page: First steps
opens:
files: Install Symphony.bat, start.py, core/new_here.py, core/paths.py, static/js/browser_setup.js
-->
# First steps

Symphony needs two things before it can answer: a program that runs models, and a model. Both are fetched inside Symphony.

## 1. Get llama.cpp
llama.cpp is the program that runs the model on your graphics card.
- Click the gear at the bottom left. Go to Models, Model settings, "Versions of llama.cpp on this PC", and get one.
- It lands in the folder that stands at the top of that list. "Choose…" takes another one.

## 2. Get a model
- Go to Models, Model library. Search, or pick from the list.
- One model comes in several sizes. The smaller the file, the less it knows, and the better it fits. A model that fits completely on your card is by far the fastest.
- Models of the kind "MoE" may be larger than your card: the part that does not fit stays in the PC's memory and is fetched when needed.

## 3. Write your first message
- Below the message box stands the model's name. Click it, choose your model, press play, and wait until the dot is green.
- Write what you want, in plain words: "Sort the photos in my Pictures folder by month."

## What you may set up next
- **Your browser:** Computer use, Browser. Needs a small extension, in Brave, Chrome or Edge.
- **Talking and dictating:** Chat, Voice.
- **What it may do by itself:** Permissions.

## Signs in the settings
- **i** explains the setting beside it.
- **?** opens the help for the page.
- **A small arrow before a name:** smaller settings belong to this one. Click the name to open them. What has no effect at the moment is not shown at all.
- **A round arrow** beside a setting means that you changed it. Click it to go back to what is usual.

## Where your things are
Everything is in Symphony's own folder:

| Folder | What is in it |
|---|---|
| Chats | Your chats, notes, timed jobs, and the copies for Undo |
| Projects | Files the agent makes for a job that has no folder of its own |
| Models | The models. By far the largest part |
| config | Your settings, keys and passwords. Keys and passwords are locked by Windows for your user |
| logs | What the program notes about itself. Can be deleted |

An installation that is older than version 0.44 may keep its chats in another place. General, Updates and start, Storage shows how much everything takes.

## Restart, update, repair, remove
- **Restart:** the round arrow at the bottom left.
- **Update:** General, Updates and start. A new version is put in place when Symphony starts. If it does not start, the old version comes back by itself.
- **Repair:** run "Install Symphony" again and name the same folder. Only the program is renewed.
- **Remove:** Windows' "Installed apps", or "Uninstall Symphony" in the folder. It asks whether chats, settings and models shall stay.

## If something does not work
- **"llama-server not found":** step 1 is missing.
- **The model does not load, or the PC gets very slow:** it is too big. Take a smaller size, or a smaller context in Model settings.
- **Something else:** General, Updates and start, "Check Symphony" looks through every part. "Report a problem" writes a text for GitHub, without anything private.
