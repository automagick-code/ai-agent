"""Finds the fastest llama-server settings for one model, context size and chat-memory type on this PC, by measuring.

table.py    every trial, kept in config/speed.sqlite (so a run can be cancelled and resumed)
planner.py  which settings to try, in which order (no servers, no clocks: easy to test)
spec.py     the speculative types and whether each needs a draft file
measure.py  the fixed prompts and what a running server answers about its own speed
trial.py    one trial: start a server, measure, watch video memory, stop it
verdict.py  why a trial failed, how full the card is, the advice in plain words
apply.py    "Use this" and "Back to before"
session.py  runs it all in a thread: start, cancel, resume, status

A config is a dict {flag: value}; value None = a flag without a value."""
