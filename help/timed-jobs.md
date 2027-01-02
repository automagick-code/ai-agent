<!--
page: Timed jobs
opens: Timed jobs
files: static/js/tools_timers.js, static/js/jobs_list.js, static/js/job_run.js, static/js/model_pick.js, core/model_for.py, core/timers.py, core/job_form.py, core/timers_owed.py, core/offers.py, core/offers_run.py, core/pages_seen.py
-->
# Timed jobs

Work that Symphony does later, or again and again, without you. The PC has to be on and Symphony has to run.

## Make one
The easy way is the chat: "every day at 8 look for used RTX cards under 400 dollars and tell me what is good". Your model makes the job. Does it belong to a project, it stands in that project (Jobs, Projects, open it, "Timed jobs"), else on this page.

Or fill in "New job" yourself. First choose what happens:

| Choice | What it is for |
|---|---|
| The model does it | Any work: look something up, write a list, tidy a folder |
| Watch something for me | One value, such as a price. It remembers the values and tells you when it changes, or is below or above your number |
| Only a command, without the model | Runs a command and tells you when its answer changes, or when it begins to fail or to work |
| Only remind me | A message at that time |

Then choose when: once, on certain weekdays, or again and again. Several times in one day are written with a comma: 07:00, 13:00.

## Where you see the results
In the chat that made the job. Each run is one card: what it found, the files it made, and its steps folded below. Press "OK, seen" when you are done with it. The green number beside the chat counts those you have not ticked. "Time" at the bottom of the card shows how long the model worked and how long each website took.

A job that comes back by its timer, or follows a job flow, stays with the pages it knows. It only looks for more pages when its text says "do research".

To change that, open the job and go to **"Results go to"**: another chat, a chat of its own, or no chat. All results of all jobs also stand under Jobs, Results.

Every run begins with an empty memory. What an earlier run talked about does not get in its way.

## Change a job
Click the job to open it.
- **Do it now** runs it at once. The button over the message box in its chat does the same.
- **What it works with:** fields such as "Highest price". Change them and they count from the next run. "Explain it" lets the model write a plain sentence about the job and suggest fields.
- **Use it for something else** makes a copy with other fields. It is switched off until you have filled them in.
- **To my phone:** never, only when it found something, or every time. A phone has to be connected (Security, Trusted connections).
- **Max minutes:** a run is stopped after this, 180 minutes at first. A run that hangs would hold up the other jobs.
- **Model:** a model for this job alone. It is loaded before the job begins, and afterwards the one from before comes back. Each change takes a minute or two. Does another chat work at that moment, the job takes the loaded model and says so.
- **Next job:** it starts by itself and gets what this one found.
- **The text for the model:** what it is really told. You can change it.

## While nobody is there
A timed job can not wait for your click. What needs your yes is left out, and it stands red under Jobs, Activity. If a job needs something of that kind each time, allow it on the page Permissions.

## When something is odd
- **It did not run:** was the PC asleep or Symphony closed? A job that was missed or cut off by a restart is done afterwards.
- **It runs later than its time:** one job runs at a time, and your own chat goes first.
- **The same job stands there twice:** press "Join them". It becomes one job with several times.

## What a job remembers
For a job that looks at shops, auctions or deal boards, the app remembers what it saw.

- **The first run** works as always. The app keeps each page with offers that your model opens: title, price, condition, link.
- **From the second run on** the app opens these pages itself, before the model begins. The model gets only what is new, or has another price.
- **The table:** all offers stand in a file "(name of the job) - offers.csv" in the job's folder. It opens in Excel.
- **A run that breaks off** still shows what the app saw until then. The next run gets those offers once more, so nothing is lost.
- **Every other page** is compared with the last run too. Nothing changed: the model is told so and does not read it again. Something changed: it gets only the new and the missing lines. The app still loads the page each time, or it could not know.
- **A page that does not load:** the model gets the saved copy with its date, and is told that prices in it do not count.
- **A page that has a robot check** is left out and named in the result.

Open the job: **Page memory** switches it on or off. Below it stand the pages it knows; the x takes one away. When you change what the job looks for, it learns its pages anew.
