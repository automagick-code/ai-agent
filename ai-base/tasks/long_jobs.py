"""The long jobs with hidden checks, each in a file of its own (tasks/long_*.py). They are played by tasks/trail_try.py in a small window; tasks/long_prove.py proves without a model that each can be done and that its checks tell right from wrong.
A job: files            the world, clearly more than 20,000 tokens to read (the office, the first one, is smaller)
       before           what was said in the chat before: [(he, the answer)]
       say              his message
       between          [(after so many calls, what he says then)]; what is left when the work is finished he says at the end ("late": False: then not)
       wishes           {name: check(w)}, w.root a copy of the folder, w.says all answers he got, w.start the files of the beginning. A name in brackets is no wish, but something that must stay right
       clean            files that are laid out anew before each check, because trying things out changes them
       good             {wish: edits}, a full solution in parts: after each part exactly its wishes are right
       comes_with       {wish: the part that brings it as well}; from_start: right in the untouched world; breaks: {part: what it breaks until the next part mends it}; good_says: what he is told in the end
       minutes, calls   how long it may take, if "use" says nothing else (60 and 250)"""
from __future__ import annotations

from tasks import long_bikes, long_club, long_data, long_forty, long_logs, long_office, long_school, long_score, long_shop, long_till, long_trips, long_words

JOBS = {"office": long_office.JOB, "shop": long_shop.JOB, "logs": long_logs.JOB, "score": long_score.JOB, "club": long_club.JOB, "data": long_data.JOB, "words": long_words.JOB,
        "school": long_school.JOB, "trips": long_trips.JOB, "till": long_till.JOB, "bikes": long_bikes.JOB,
        "forty": long_forty.JOB, "twelve": long_forty.SMALL}
