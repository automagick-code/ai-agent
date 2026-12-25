# 8. The planner: goals, cards, steps, healing. DESIGN, nothing built
His idea of 2026-12-25 10:15: project, road map, workflows, kinds of jobs and healing become ONE thing, the planner. "It's just a case of giving the model the guidance at the correct time." The project around it: 9. Marked (he) = his words, (C) = Claude's proposal, still to be agreed.

## Four levels, one tree
| Level | Example | Who makes it |
|---|---|---|
| Project | Reverse engineer programs | he |
| Goal (he: top level step) | "Get Ghidra working", later "add MCP tools" | he, or the model proposes |
| Card = a job of a known kind | Research, with its blanks filled in | he picks or says it, or the model picks |
| Steps | read three pages, write notes | the card brings the first ones, the model adds |
The place-keeper (3) already does the lower two. New: goals and cards on top, kept with the project and not with the chat.

## Cards (he: "a limited number of things you can do, that's gonna make your cards")
A card has: a name, a few blanks with defaults, its fixed steps, what it hands on, how one sees that it worked, what to do when it does not.
| Card (C) | Blanks | Its fixed steps begin with |
|---|---|---|
| Research | about, pages, what comes out, what it is for | what do we know already in this project? |
| Choose | options, what counts | are there two real options? Ends with: show him, wait |
| Get ready | what, for what | is it here already? Then: install after his yes, check that it starts, learn its commands |
| Work out the way | program, a small example | try on one small thing, write down what worked as a card of its own |
| Make or change | what, where, right when | does it exist already, here or as a program? |
| Fix | what is wrong, how to see it | see it fail first |
| Run on many | what, on which files | one first, look, then all |
| Keep watch | what, when, tell me when | uses the timers |
The first step of each card is the "do we need this at all" check, so nobody has to remember it (he: no tool when one exists, no double work).
Blanks can be filled in on a form or by talking; both make the same card. What he does not say gets the default, and the card shows it.

## Healing, three sizes
1. The command was wrong: the command desk mends it (exists, 4).
2. The step does not work: a fresh question with an empty chat: another way, look it up, smaller pieces, something first, ask him.
3. The plan is wrong: the steps that are left are rewritten; what is done stays.
What helped is kept: first for this project; for the card itself when it helped in a second project. He sees each change and can take it back.

## Locks (he: "maybe like lock steps")
(C) A lock stands on few steps only: his yes (install, money, choosing), or a real check (the program starts, the file is there). Everything else goes on with the model's word. An earlier design that locked every step made the model worse: 10 of 15 against 14 of 15 alone.

## What earlier tries taught
| What was seen | So |
|---|---|
| Picking from a short list goes well: 119 of 136 with 8 choices, 129 of 136 when choices that overlap were merged | few cards, clearly different |
| Keywords choose wrong about half the time on tricky messages | the model picks, words only help |
| The line "what the app does after this step" took one moment from 9 of 10 to 10 of 10 | keep it in every step |
| It planned anew after every step, the same research 9 times | plan once, change only when something shows it is wrong |
| It asked the same question 24 times | at most two questions, then work |
| The planner asked what one sees by opening the files | looking is no step and no question |
| Tests made up by the model were believed; a wrong check is worse than none | only real checks |
| A page with 30 pieces was chaotic for him | about 8 cards, plain sentences |

## Order of building (C)
1. On paper: the model picks cards and fills blanks for about 25 sentences like his. No page yet.
2. Goals and cards on the place-keeper, kept with a project; Research, Choose, Get ready, Work out the way.
3. The real test: a project "reverse engineering" with Ghidra on one small program, then "add MCP tools" as a new goal.
4. The page: goals to click, move, add; the card as a form.
5. Healing 2 and 3 with what is kept. 6. The other cards.
STOP RULE: the Ghidra practice, `school` and `till`, with and without cards. No better: out again.
