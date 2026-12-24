# Which versions were tried, and how they did
Real model (Ornith 35B Q4) on the PC. One piece changed at a time.

## Top (which pieces does the model choose from), 12-23
| choices | 136 everyday messages | 30 fresh ones |
|---|---|---|
| 8 pieces (draft 2) | 119 | 30 |
| 3 (find out, get it done, send) + when | 115 | 25 |
| 2 + when, first wording | 119 | 23 |
| **2 + when, "a complaint = he wants it repaired"** (core/lang/top.py) | **130** | **28** |

## Get it right
| version | what | result |
|---|---|---|
| v1 | thinks before every move | about 22 s a move |
| v2 | thinks only after a setback | about 5 s a move; the first gate runs |
| v3 | one answer brings a change and all that belongs to it | fewer questions; whole programs stood in the wrong field |
| **v4** (active) | v3 + a form of its own for each kind of move | with get_done v4: 24 of 25 and 22 of 22 fresh jobs |
| v5 | v4, the first look without a think | 24 of 25 fresh jobs, 106 s on average (v4 in the morning: 24 of 25, 118 s): no clear gain, v4 stays |

## Get it done
| version | what | result |
|---|---|---|
| v1 | list of parts, each with a check made up before the work, last look at the end | gate jobs right, but simple fresh jobs astray: "merge three lists" 360 s and wrong |
| v2, v3 | v1 with less thinking | not measured: v4 made them needless |
| **v4** (active) | work first, then ONE look: what is missing, what he must hear, and the check | same job 116 s and right; 25 fresh jobs 24 right, 118 s on average |

## Find out
| version | what | result |
|---|---|---|
| v1 | kind, up to 4 questions, each: words, search, pick, read, judge | "why did the backup stop" 278 s |
| v2 | a small folder is read whole and answered in one question, with the lines that prove it | 15 s |
| v3 | v2, also for big folders (the likely files, "look further" 3 times at most); a counted result is judged against the files | |
| **v4** (active) | v3 + the web and this PC in one go: searches, looks and pages side by side, one question answers from all of it with proven quotes | python, duckdb, wine, dog, bread: 35 to 50 s, all good (the long way took 41 s to 6.5 min, advice up to 20 min) |

## Look into
| version | what | result |
|---|---|---|
| v1 | the find loop of 12-22, one place after the other | 45 to 200 s a question |
| **v2** (active) | web and this PC in one go, files as in v1 | about 40 s |

## Sets of jobs, real model, active versions (12-23 afternoon)
gate 17 of 17 right (each at least once; the last round 34 to 229 s) / fresh 24 of 25 (morning) / fresh2 22 of 22 / fresh3 17 harder ones: 12 of 16 at first sight, the misses mended one by one / 23 questions: all with a usable answer / 7 talks in the real chat: all right

## What helped most (12-23)
1. No check before there is something to look at. 2. The model never writes Python into a command line: lines of a program, in a form of their own. 3. A failed program is mended, not written anew, and it shows what its first lines put into which name.
4. What was his (the file before the job) stays in sight, and a mended program starts from it. 5. When the look says yes and its check says no, the check is questioned first. 6. Nothing to read = no "read a file" to choose.
7. A slip in the form (a quote, a bracket) is put right without a new think: 3 s in place of 25. 8. The app finds a proof itself before it throws an answer away. 9. What the web, his files and this PC say comes in front of the model together, once. 10. A faulty check is mended alone and judges nobody afterwards.
