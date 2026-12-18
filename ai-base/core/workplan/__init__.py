"""The app runs the plan and the working memory; the model finds things out and does them.

Every job has steps, every step has a kind, every tool call has a goal. What a step found is kept with proof the app copied itself
from the tool's answer. Once a step is done its raw output leaves the prompt; the result stays.

kinds.py    the kinds of steps: which tools fit, what counts as done
store.py    steps and calls in memory.db
proof.py    copies the lines that prove an answer
planner.py  splits a message into steps (one forced question)
claims.py   "the web is down", said without trying
view.py     builds the prompt from the history
board.py    the note at the end: where are we, what now
manager.py  ties it together for one reply
keep.py     what is worth keeping for later jobs"""
