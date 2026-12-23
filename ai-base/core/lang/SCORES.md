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
| **v2** (active) | thinks only after a setback | about 5 s a move; every gate job was run with it |
No fair side by side of v1 and v2 on all 17 jobs was made yet.
