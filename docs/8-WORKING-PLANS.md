# 8. The planner: goals, cards, steps, healing
State 12-25, 14:00: works on paper with the real model, tested with made-up situations and stories. NOT in the real chat yet.
His idea of 2026-12-25 10:15: project, road map, workflows, kinds of jobs and healing become ONE thing. "It's just a case of giving the model the guidance at the correct time." The project around it: 9.

## Four levels, one tree
| Level | Example | Who makes it |
|---|---|---|
| Project | Taking programs apart | he |
| Goal | "Everything is installed" | the planner, or he |
| Card = a job of a known kind | Research, with its blanks filled in | the planner, or he |
| Steps | read three pages, write notes | the worker, under the card (3) |

## Cards (`core/plan_cards.py`)
look (understand something here), research (the web), choose, get_ready, coding, write, run (do it with many things), workflow (find a way once), use (use a workflow on one more thing), timer. Each has blanks, "complete when", and fixed advice that the app adds when the step is open.
- choose has "who": he picks (the app waits for him, always) or the model does.
- His yes before installing, buying, sending or deleting is asked by the app. It is no card.
- The planner asks him nothing. What a card can find out, a card finds out; what only he can say is a card choose where it is needed.

## A new plan
The model first lists what he asked for and what kind of thing each gives (an answer, a text, something made, something done), then the goals, each with the numbers it covers. The app checks two things by counting: everything asked has a goal, and not only cards that find out. If not, the plan goes back once with the exact words of what is missing.
A part nobody can know yet is a goal with "later" and gets its steps when its turn comes.

## A plan that is under way (`core/plan_change.py`)
The planner sees the plan (what is done far back only as one line; what comes later only as titles) and WHAT HAPPENED. It answers with changes by number, never with the whole plan: add before, add after, instead, again, drop, new goal, fill. The app puts them in.
- What is done is never thrown away. A wrong number loses nothing: it goes to the nearest place.
- NOTES FOR LATER STEPS: facts a later step needs are pinned to that step. Without this it noticed "save files of version 2 are encrypted" at step 27 and forgot it before step 31.
- Workflows that exist are listed with their steps, so that they are used and not planned again.
- When every step is done the planner looks once more through everything he asked for, also what he said on the way.

## Healing, three sizes
1. The command was wrong: the command desk mends it (4).
2. The step does not work: the planner gets the real error text and what was tried: something first, another way, pieces, the choice it stands on once more, or ask him.
3. The plan or the workflow is wrong: the later steps change, or the workflow learns it for the next time.
The app gives a thing up after four tries, also when each try has another name (a story went in circles from 3.4 to 3.9 because each new card began at zero). Then only a choice for him is possible, or going on without it. His FIX IT idea: a "fix it" is a step of its own that looks for the cause; what helped is kept.

## The planner in the place-keeper (`core/plan_walk.py`)
Plan and steps are one tree, the app walks it. The planner is asked at five moments only: a card is finished; a card does not work after the worker's own tries; he says something; a goal that was left open has its turn; everything is done. Without an answer the work goes on as planned. Goals are closed by the app. Used in tests (use {"plan": true}), not in the real chat.

## How it is tested: on paper, no tool runs (his idea, 12-25 12:33 and 12:38)
| Test | What | Inbox |
|---|---|---|
| Requests | 22 requests as he writes them | part "plan", only names of `tasks/plan_try.py` |
| Situations | 18 half-done plans and one piece of news, about 13 s each | only ["cases"], `tasks/plan_cases.py` |
| Stories | a whole job: the same model plays the PC and knows a hidden truth the planner does not know | only ["story_apart"] or ["story_game"], `tasks/plan_story.py` |
| Pretend programs | real files, made-up programs that fail on purpose, the real place-keeper | part "stack", only ["fake_mp3", "fake_apart", "fake_labels"], use {"plan": true} |
All with use {"think": 512}.

## Measured 12-25
- Thinking limit: 512 is as good as 1024 and twice as fast; without a limit it goes round in circles for 80 s; without thinking the plans are poor.
- The form of the answer must stand in the prompt. Before that the thinking was right and the answer half empty: situations: first 10 of 13 right; with notes for later steps 31 of 35; after the rules for questions and big goals 9 of 12 of the hard ones (still now and then: a big part put into one card, a workflow split into several).
- First story: 30 steps, 10 of them failed, all healed, everything ended. It found by itself: Java 25 missing, the old Java still in front, where the new one is, a .NET program needs another tool, a packed one must be unpacked first. Weak: it planned the same steps for each program again instead of using its workflow, and the last common report was lost by a wrong number. Both mended after it.
- Second story after that: 19 steps, 2 failed, both healed, the workflow learned about big programs by itself, the last report was there.
- The planner in the real place-keeper on pretend programs: take a program apart 6 of 6 (7 minutes; it found Ghidra on the web, asked him, got Java, wrote HOWTO.md), three things of which one can not be done 4 of 4, mp3 4 of 6 (it noticed that the test's songs held no sound; the songs are real now).

## What earlier tries taught
- Picking from a short list goes well when the choices do not overlap; keywords alone choose wrong half the time.
- Plan once, change only when something shows it is wrong. It once planned anew after every step and did the same research 9 times.
- Tests made up by the model were believed; a wrong check is worse than none.
- Locking every step made the model worse (10 of 15 against 14 of 15 alone). Between the steps strict, inside a step free.
- A page with 30 pieces was chaotic for him: few cards, plain sentences.

## Decided by him 12-25 11:43
- After a step it goes on by itself; each step has a switch: green = go, red = wait.
- A card can be filled in on a form or by talking; both make the same card. A workflow can be put in a timer.
- What helped in healing is kept for this project first; for the card itself when it helped in a second project. He sees it and can take it back.
- Planning starts by his words ("plan", "research") or by hand in the page. Several projects can be active at once. Plans and workflows stand in the project's folder.
- The way: let it plan, READ WHAT IT THOUGHT, look at the steps, then let it follow them, then healing. The big Ghidra job comes after that.

## Next
1. Stories until they end well. 2. The planner in the place-keeper on the pretend programs (built, first runs 12-25). 3. The real chat, projects that last, the page. 4. Ghidra for real.
STOP RULE: the Ghidra practice, `school` and `till`, with and without a plan. No better: out again.
