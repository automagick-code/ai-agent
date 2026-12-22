"""The words of the Pieces page for the short list (twelve.py): for the user, not for the model."""
from __future__ import annotations

from . import describe, twelve

# name -> title, what it does in a few words, when you use it, an example for its text field, the words it starts with, icon
WORDS = {
    "research_web": ("Research the web", "Many searches, facts checked", "When the answer is out on the internet: prices, news, how others do it.", "the best price for a 12 TB hard drive", "{what}", "find"),
    "look_in_files": ("Look in my files", "Finds or explains something in them", "When the answer is in your own files or code: where something is, how it works, why it goes wrong. Changes nothing.", "why the date on the invoice is wrong", "{what}", "files"),
    "work_out_numbers": ("Work out numbers", "Totals, averages, rankings from a table", "When you have a table (a CSV file) and want totals, averages or a ranking.", "the average price per shop in prices.csv", "{what}", "numbers"),
    "compare_and_pick": ("Compare and pick", "Recommends one option and says why", "When there are several options and you want one recommendation.", "which drive is best for a quiet room", "which one is best for {what}", "decide"),
    "ask_me": ("Ask me", "Stops and waits for your answer", "When you want to say yes, choose or add something before it goes on.", "Is this right? Yes, or what has to change.", "Is this right? Yes, or what has to change.", "ask"),
    "build_code": ("Build or change a program", "Writes it and tests until it works", "When you want something new in a program, or something in it changed or renamed.", "add a print button to the order page", "{what}", "make"),
    "fix_broken": ("Fix what is broken", "Finds the cause, repairs it, tests again", "When a program used to work or should work, and does not.", "the print button does nothing", "{what}", "fix"),
    "write_or_convert": ("Write or convert a file", "A document, a list, a message", "When you want a document, a list, a small script or a message; or a file turned into another kind (CSV to JSON).", "PRICES.md, a table of the prices that were found", "a document about {what}", "write"),
    "run_or_set_up": ("Run or install a program", "Starts it and keeps what it prints", "When a script or program should run, or something must be installed, removed or set up.", "run tools/report.py and keep what it prints", "{what}", "run"),
    "change_the_app": ("Change a setting of this app", "A switch, or a thing to remember", "When this app itself should work differently, or remember or forget something.", "remember that I like short answers", "{what}", "setting"),
    "do_for_each": ("Do the same for each part", "Every chapter, every page, one by one", "When a job is many times the same thing: every chapter, every page, every part of a program.", "write a page about each room of the house", "write a page about each part of {what}", "each"),
}
LOOPS = {"loop:passed": ("Repeat until it works", "Repeats its steps until tests pass", "When steps that change a program must run again and again until its tests pass.", "loop"),
         "loop:yes": ("Repeat until I say yes", "Repeats its steps until you like it", "When you want to look at something and have it done again until you like it.", "loop")}
GIVES = {"facts": "the facts, each with the page it came from", "text": "what it worked out, in words", "places": "the places in your files", "choice": "the pick, with the reasons", "reply": "your answer",
         "file": "the finished file", "changed": "the changed program files", "output": "what the program printed", "table": "the numbers", "passed": "the result of the check", "list": "a list of parts", "folder": "a folder"}
# "Uses ... step 1 ...": %s = the number
USES = {"facts": "the facts from step %s", "text": "what step %s worked out", "places": "the places step %s found", "choice": "the pick from step %s", "reply": "your answer in step %s", "file": "the file from step %s",
        "changed": "what step %s changed", "output": "what step %s printed", "table": "the numbers from step %s", "passed": "the check in step %s", "list": "the list from step %s", "folder": "the folder from step %s", "yes": "what you said yes to in step %s"}
# old and inner pieces -> the big one they are shown as. The others are shown as a plain sentence with their own name.
SHOWN_AS = {"search_web": "research_web", "research_job": "research_web", "deep_research": "research_web", "find_in_files": "look_in_files", "explain": "look_in_files", "answer_job": "look_in_files",
            "investigate_job": "look_in_files", "bug_hunt": "look_in_files", "analyze_job": "work_out_numbers", "choose": "compare_and_pick", "advise_job": "compare_and_pick", "research_and_decide": "compare_and_pick",
            "ask_user": "ask_me", "feature_job": "build_code", "change_job": "build_code", "build_and_test": "build_code", "fix_job": "fix_broken", "write_file": "write_or_convert", "create_job": "write_or_convert",
            "transform_job": "write_or_convert", "draft": "write_or_convert", "communicate_job": "write_or_convert", "run_script": "run_or_set_up", "operate_job": "run_or_set_up", "app_job": "change_the_app",
            "build_in_parts": "do_for_each"}


def title_of(name: str) -> str:
    return WORDS[name][0] if name in WORDS else describe.label(str(name).split("__")[-1])


assert set(WORDS) == set(twelve.CARDS)
