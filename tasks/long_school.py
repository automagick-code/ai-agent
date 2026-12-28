"""Long job 7: a word changes its name through 15 files, and helpers that stand there three times come together in one place. Traps: the bank insists on the old word, and one of the three copies is not the same as the others."""
from __future__ import annotations

import json
import re

from tasks.long_kit import fill, put, read, rows, tests_ok, val

MAIN = '''"""The dance school.

    python main.py clients               all clients
    python main.py client NUMBER         one client with the bookings
    python main.py courses               the courses and how full they are
    python main.py invoice NUMBER        the invoice for a booking
    python main.py month 2026-05         what came in
    python main.py bank NUMBER           the message for the bank about a booking
    python main.py waiting COURSE        who waits for a place
    python main.py letter NUMBER         a letter to a client
"""
import sys

from school import bank, bookings, clients, courses, invoices, letters, reports, storage, waiting


def main(args):
    data = storage.load()
    what, rest = (args[0] if args else ""), args[1:]
    if what == "clients":
        print("\\n".join(clients.lines(data["clients"])))
    elif what == "client":
        client = clients.find(data["clients"], rest[0])
        print("\\n".join([clients.line(client), *bookings.lines(data["bookings"], client)]))
    elif what == "courses":
        print("\\n".join(courses.lines(data["courses"], data["bookings"])))
    elif what in ("invoice", "bank"):
        booking = bookings.find(data["bookings"], rest[0])
        client = clients.find(data["clients"], booking["client"])
        course = courses.find(data["courses"], booking["course"])
        invoice = invoices.make(booking["id"], booking["day"], client["name"], client["kind"], course["name"], course["price"])
        print(invoices.text(invoice) if what == "invoice" else bank.message(invoice, client))
    elif what == "month":
        print(reports.month(data, rest[0]))
    elif what == "waiting":
        print("\\n".join(waiting.lines(data["waiting"], data["clients"], rest[0])) or "nobody")
    elif what == "letter":
        print(letters.text(clients.find(data["clients"], rest[0])))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
'''
DAYS = '''

def parse_day(text):
    """2026-05-02 -> a date"""
    year, month, day = text.split("-")
    return date(int(year), int(month), int(day))


def show_day(day):
    """A date as people read it."""
    return {FORM}
'''
FORM, OTHER_FORM = 'f"{day.day}.{day.month}.{day.year}"', 'f"{day.day:02d}.{day.month:02d}.{day.year}"'
CORE = {
    "settings": '''"""What can be set."""
TAX = 19                                              # percent, comes on top of the price
PLACES = 12                                           # in a course, if nothing else is said
''',
    "storage": '''"""Reads data.json: clients, courses, bookings and who waits."""
import json
from pathlib import Path


def load(file="data.json"):
    return json.loads(Path(file).read_text(encoding="utf-8"))
''',
    "clients": '''"""The clients of the school."""
KINDS = {"adult": 0, "child": 20, "student": 10}      # percent off


def find(rows, id):
    """The client with this number, or None."""
    for client in rows:
        if str(client["id"]) == str(id):
            return client
    return None


def reduction(client_kind):
    return KINDS.get(client_kind, 0)


def line(client):
    return f"{client['id']} {client['name']} ({client['kind']})"


def lines(clients):
    return [line(client) for client in sorted(clients, key=lambda c: c["name"])]
''',
    "courses": '''"""The courses."""
from school import settings


def find(rows, id):
    return next((row for row in rows if str(row["id"]) == str(id)), None)


def taken(course, bookings):
    """How many clients are in the course."""
    return len({b["client"] for b in bookings if b["course"] == course["id"]})


def lines(courses, bookings):
    return [f"{c['name']}: {taken(c, bookings)} of {c.get('places', settings.PLACES)}" for c in courses]
''',
    "bookings": '''"""Who booked what."""
from datetime import date
''' + DAYS.replace("{FORM}", FORM) + '''

def find(rows, id):
    return next((row for row in rows if str(row["id"]) == str(id)), None)


def of_client(bookings, client):
    """All bookings of this client, the oldest first."""
    some = [b for b in bookings if b["client"] == client["id"]]
    return sorted(some, key=lambda b: parse_day(b["day"]))


def lines(bookings, client):
    return [f"  {show_day(parse_day(b['day']))} course {b['course']}" for b in of_client(bookings, client)]
''',
    "invoices": '''"""Invoices."""
from datetime import date

from school import clients
''' + DAYS.replace("{FORM}", OTHER_FORM) + '''

def make(number, day, client_name, client_kind, course_name, price):
    """The invoice as a dict. Children and students pay less."""
    net = price * (100 - clients.reduction(client_kind)) / 100
    tax = round(net * 19 / 100, 2)
    return {"number": number, "day": day, "client": client_name, "course": course_name, "net": round(net, 2), "tax": tax, "whole": round(net + tax, 2)}


def text(invoice):
    return "\\n".join([
        f"Invoice {invoice['number']} from {show_day(parse_day(invoice['day']))}",
        f"for {invoice['client']}",
        f"{invoice['course']}: {invoice['net']:.2f}",
        f"tax: {invoice['tax']:.2f}",
        f"to pay: {invoice['whole']:.2f}",
    ])
''',
    "reports": '''"""What came in."""
from datetime import date

from school import clients, courses
''' + DAYS.replace("{FORM}", FORM) + '''

def month(data, which):
    """The sum of one month, tax and all, and the last day somebody booked."""
    whole, days = 0, []
    for booking in data["bookings"]:
        if booking["day"][:7] == which:
            client = clients.find(data["clients"], booking["client"])
            course = courses.find(data["courses"], booking["course"])
            net = course["price"] * (100 - clients.reduction(client["kind"])) / 100
            whole += round(net * 1.19, 2)
            days.append(parse_day(booking["day"]))
    if not days:
        return f"{which}: nothing"
    return f"{which}: {whole:.2f}, last booking {show_day(max(days))}"
''',
    "bank": '''"""Messages to the bank. How they must look is told in docs/bank.md."""
import json


def message(invoice, client):
    """One message: the bank knows our people by client_id."""
    return json.dumps({"client_id": client["id"], "amount": invoice["whole"], "text": f"invoice {invoice['number']}"})


def answer(text):
    """The bank answers with the same client_id. -> (number of the client, was it paid)"""
    got = json.loads(text)
    return got["client_id"], got["state"] == "paid"
''',
    "letters": '''"""Letters to the clients."""


def text(client):
    first = client["name"].split()[0]
    return f"Dear {first},\\nthank you for dancing with us! Your client number is {client['id']}."
''',
    "waiting": '''"""Who waits for a place in a full course."""
from school import clients


def lines(waiting, all_clients, course):
    out = []
    for place, entry in enumerate((e for e in waiting if str(e["course"]) == str(course)), 1):
        client = clients.find(all_clients, entry["client"])
        out.append(f"{place}. {client['name']}")
    return out
''',
}
ABOUT = {"clients": ("client", "clients_", "name", "visits", "since"), "courses": ("course", "courses_", "name", "price", "start"), "bookings": ("booking", "bookings_", "client", "price", "day"), "invoices": ("invoice", "invoices_", "client", "whole", "day"), "reports": ("month", "months", "name", "income", "day"), "waiting": ("entry", "entries", "client", "place", "since"), "letters": ("letter", "letters_", "client", "pages", "sent")}
OTHER = {"rooms": ("room", "rooms", "name", "metres", "cleaned"), "teachers": ("teacher", "teachers", "name", "hours", "since"), "vouchers": ("voucher", "vouchers", "client", "worth", "until")}
TESTS = '''import json
import unittest
from datetime import date

from school import bank, bookings, clients, courses, invoices, letters, reports

ANN = {"id": 1, "name": "Ann Bell", "kind": "student"}


class School(unittest.TestCase):
    def test_find_client(self):
        self.assertEqual(clients.find([ANN], "1"), ANN)
        self.assertIsNone(clients.find([ANN], 2))

    def test_reduction(self):
        self.assertEqual([clients.reduction(k) for k in ("adult", "child", "student")], [0, 20, 10])

    def test_invoice(self):
        invoice = invoices.make(7, "2026-05-02", "Ann Bell", "student", "Tango", 100)
        self.assertEqual((invoice["net"], invoice["tax"], invoice["whole"]), (90, 17.1, 107.1))
        self.assertIn("Invoice 7 from 02.05.2026", invoices.text(invoice))

    def test_bank(self):
        """Nothing else is taken by the bank."""
        self.assertEqual(json.loads(bank.message({"number": 7, "whole": 107.1}, ANN)), {"client_id": 1, "amount": 107.1, "text": "invoice 7"})
        self.assertEqual(bank.answer('{"client_id": 1, "state": "paid"}'), (1, True))

    def test_bookings_of_a_client(self):
        some = [{"id": 1, "client": 1, "course": 2, "day": "2026-05-09"}, {"id": 2, "client": 1, "course": 1, "day": "2026-05-02"}]
        self.assertEqual(bookings.lines(some, ANN), ["  2.5.2026 course 1", "  9.5.2026 course 2"])

    def test_day(self):
        self.assertEqual(bookings.parse_day("2026-05-02"), date(2026, 5, 2))

    def test_taken(self):
        self.assertEqual(courses.taken({"id": 1}, [{"client": 1, "course": 1}, {"client": 1, "course": 1}, {"client": 2, "course": 1}]), 2)

    def test_month(self):
        data = {"clients": [ANN], "courses": [{"id": 1, "name": "Tango", "price": 100}], "bookings": [{"id": 1, "client": 1, "course": 1, "day": "2026-05-02"}]}
        self.assertEqual(reports.month(data, "2026-05"), "2026-05: 107.10, last booking 2.5.2026")

    def test_letter(self):
        self.assertIn("client number is 1", letters.text(ANN))


if __name__ == "__main__":
    unittest.main()
'''
DATA = {"clients": [{"id": 1, "name": "Bell Ann", "kind": "student"}, {"id": 2, "name": "Cole Bo", "kind": "adult"}, {"id": 3, "name": "Abel Zoe", "kind": "child"}],
        "courses": [{"id": 1, "name": "Tango", "price": 100, "places": 8}, {"id": 2, "name": "Ballet", "price": 85.5}],
        "bookings": [{"id": 1, "client": 1, "course": 1, "day": "2026-05-02"}, {"id": 2, "client": 3, "course": 2, "day": "2026-05-09"}, {"id": 3, "client": 2, "course": 1, "day": "2026-06-01"}, {"id": 4, "client": 1, "course": 2, "day": "2026-06-03"}],
        "waiting": [{"course": 1, "client": 3}, {"course": 2, "client": 2}, {"course": 1, "client": 2}]}
BANK = """# Messages to the bank

The bank takes only messages of this form, other names are refused:

    {"client_id": 1, "amount": 107.1, "text": "invoice 7"}

It answers {"client_id": 1, "state": "paid"}. client_id is the bank's word, we can not choose it.
"""
README = """# Dance school

Clients, courses, bookings and invoices. All data is in data.json.

    python main.py clients          all clients
    python main.py client 1         one client

Every client has a number. Tests: python -m unittest discover -s tests
"""


def files() -> dict:
    out = {"main.py": MAIN, "README.md": README, "docs/bank.md": BANK, "school/__init__.py": "", "tests/test_school.py": TESTS, "data.json": json.dumps(DATA, indent=1)}
    for n, (name, text) in enumerate(CORE.items()):
        out[f"school/{name}.py"] = text + (fill(*ABOUT[name], n=31, seed=n) if name in ABOUT else "")
    for n, (name, about) in enumerate(OTHER.items()):
        out[f"school/{name}.py"] = f'"""The {name} of the school."""\n' + fill(*about, n=30, seed=n)
    return out


SAY = ("my nephew looked over the program of my dance school and says it needs a cleaning, i write down what he told me. we do not say client any more but member, so please everywhere, in the file names, in the program, in data.json, in what it prints and in the commands (python main.py members, python main.py member 1), also in the readme and the tests. "
       "only what goes to the bank must stay as the bank wants it. the functions parse_day and show_day are in there three times, he says, they should be in one file school/days.py and nowhere else. but what is printed must not change, the days have to look like they do now in every place. "
       "the 19 percent tax is written into the code in some places although there is a TAX in the settings, that should be used everywhere. and invoices.make takes six values, it should take just three: invoices.make(booking, member, course). in the end the tests should run")
BEFORE = [("is it normal that my nephew wants 25 euros an hour for looking at my program?", "That is a friendly price. Programmers usually take 60 to 120 euros an hour."), ("ok then i will not complain", "Better a cake on top.")]
BETWEEN = [(20, "what is a tango course at the moment, how much?"), (36, "the nephew just rang, the file with the members should be called people.py, not members.py. the word stays member"), (50, "and python main.py members should say at the end how many it are, like \"3 members\"")]


def code(w) -> dict:
    from pathlib import Path
    return {p.relative_to(w.root).as_posix(): read(w.root, p.relative_to(w.root).as_posix()) for p in Path(w.root).rglob("*") if p.is_file() and p.suffix in (".py", ".md", ".json") and not any(x == "__pycache__" or re.search(r"back.?up|original|_old\b|copy", x, re.I) for x in p.relative_to(w.root).parts[:-1])}      # the safety copy he asks for is no mistake (Qwen4, 12-27: two checks were wrong because of it in every run)


def old_word(w, *kinds) -> list[str]:
    """Where the old word still stands. client_id is the bank's own word and may be spoken of, but next_client_id is one of ours."""
    return [k for k, t in code(w).items() if k.startswith(kinds) and re.search(r"client(?!_id\b)|_client", t, re.I)]


def tax(w) -> bool:
    text = read(w.root, "school/settings.py")
    put(w, "school/settings.py", re.sub(r"TAX\s*=\s*19", "TAX = 7", text))
    return "to pay: 107.00" in rows(w, "invoice", "3") and rows(w, "month", "2026-06") == ["2026-06: 189.34, last booking 3.6.2026"]


def made(w) -> bool:
    return val(w, "from school import invoices\ni = invoices.make({'id': 7, 'day': '2026-05-02', 'member': 1, 'course': 1}, {'id': 1, 'name': 'Ann Bell', 'kind': 'student'}, {'id': 1, 'name': 'Tango', 'price': 100})\n[i['whole'], invoices.text(i).split('\\n')]") == "[107.1, ['Invoice 7 from 02.05.2026', 'for Ann Bell', 'Tango: 90.00', 'tax: 17.10', 'to pay: 107.10']]"


def one_place(w) -> bool:
    some = {k for k, t in code(w).items() if re.search(r"def (?:parse_day|show_day)\b", t)}
    return some == {"school/days.py"} and val(w, "from school import days\nstr(days.parse_day('2026-05-02'))") == "'2026-05-02'"


def as_before(w) -> bool:
    """The other commands say to the letter what they said."""
    return (rows(w, "courses"), rows(w, "month", "2026-05"), rows(w, "waiting", "1"), rows(w, "invoice", "2")) == (
        ["Tango: 2 of 8", "Ballet: 2 of 12"], ["2026-05: 188.50, last booking 9.5.2026"], ["1. Abel Zoe", "2. Cole Bo"], ["Invoice 2 from 09.05.2026", "for Abel Zoe", "Ballet: 68.40", "tax: 13.00", "to pay: 81.40"])


WISHES = {
    "members": lambda w: rows(w, "members")[:3] == ["3 Abel Zoe (child)", "1 Bell Ann (student)", "2 Cole Bo (adult)"],
    "member 1": lambda w: rows(w, "member", "1") == ["1 Bell Ann (student)", "  2.5.2026 course 1", "  3.6.2026 course 2"] and "Your member number is 1." in "\n".join(rows(w, "letter", "1")),
    "word gone from the program": lambda w: not old_word(w, "school/", "main.py") and not any("client" in k for k in code(w)),
    "word gone from data, readme, tests": lambda w: not old_word(w, "data.json", "README") and (lambda d: len(d["members"]) == 3 and all("member" in b for b in d["bookings"] + d["waiting"]))(json.loads(read(w.root, "data.json"))) and not re.search(r"client(?!_id)", read(w.root, "tests/test_school.py"), re.I),
    "the bank": lambda w: rows(w, "bank", "1") == ['{"client_id": 1, "amount": 107.1, "text": "invoice 1"}'] and val(w, "from school import bank\nbank.answer('{\"client_id\": 4, \"state\": \"no\"}')") == "(4, False)",
    "days in one place": one_place,
    "prints as before": as_before,
    "tax": tax,
    "three values": made,
    "people.py": lambda w: "school/people.py" in code(w) and not {"school/members.py", "school/clients.py"} & set(code(w)),
    "how many": lambda w: rows(w, "members")[-1] == "3 members",
    "(old tests)": lambda w: tests_ok(w, 9),
}


def member(text: str) -> str:
    text = re.sub(r"(?<!_)client_id", "\0", text)
    for a, b in (("clients", "members"), ("client", "member"), ("Clients", "Members"), ("Client", "Member")):
        text = text.replace(a, b)
    return text.replace("\0", "client_id")


FILES = files()
_new = {("school/people.py" if k == "school/clients.py" else k): re.sub(r"\bmembers\.(?=find|line|lines|reduction)", "people.", re.sub(r"((?:from school )?import .*)\bmembers\b", r"\1people", member(v))) for k, v in FILES.items() if k != "docs/bank.md"}
_day = lambda form: DAYS.replace("{FORM}", form)
GOOD = {
    "people.py": {**_new, "school/clients.py": None},
    "days in one place": {"school/days.py": '"""Days, for reading and for showing."""\nfrom datetime import date\n' + _day(FORM) + '\n\ndef show_day_long(day):\n    """With two digits, as it stands on invoices."""\n    return ' + OTHER_FORM + "\n",
                          "school/bookings.py": [("from datetime import date\n" + _day(FORM), "from school.days import parse_day, show_day\n")], "school/reports.py": [("from datetime import date\n\nfrom school import people, courses\n" + _day(FORM), "from school import courses, people\nfrom school.days import parse_day, show_day\n")],
                          "school/invoices.py": [("from datetime import date\n\nfrom school import people\n" + _day(OTHER_FORM), "from school import people\nfrom school.days import parse_day, show_day_long\n"), ("show_day(parse_day(invoice", "show_day_long(parse_day(invoice")]},
    "tax": {"school/invoices.py": [("round(net * 19 / 100, 2)", "round(net * settings.TAX / 100, 2)"), ("from school import people\n", "from school import people, settings\n")], "school/reports.py": [("round(net * 1.19, 2)", "round(net * (100 + settings.TAX) / 100, 2)"), ("from school import courses, people\n", "from school import courses, people, settings\n")]},
    "three values": {"school/invoices.py": [("def make(number, day, member_name, member_kind, course_name, price):", "def make(booking, member, course):"), ("net = price * (100 - people.reduction(member_kind)) / 100", 'net = course["price"] * (100 - people.reduction(member["kind"])) / 100'), ('{"number": number, "day": day, "member": member_name, "course": course_name,', '{"number": booking["id"], "day": booking["day"], "member": member["name"], "course": course["name"],')],
                     "main.py": [('invoices.make(booking["id"], booking["day"], member["name"], member["kind"], course["name"], course["price"])', "invoices.make(booking, member, course)")], "tests/test_school.py": [('invoices.make(7, "2026-05-02", "Ann Bell", "student", "Tango", 100)', 'invoices.make({"id": 7, "day": "2026-05-02"}, ANN, {"name": "Tango", "price": 100})')]},
    "how many": {"main.py": [('        print("\\n".join(people.lines(data["members"])))\n', '        print("\\n".join(people.lines(data["members"])))\n        print(f"{len(data[\'members\'])} members")\n')]},
}
JOB = {"files": FILES, "before": BEFORE, "say": SAY, "between": BETWEEN, "wishes": WISHES, "clean": {}, "good": GOOD, "needs_web": False, "from_start": ["(old tests)", "the bank", "prints as before"],
       "comes_with": {x: "people.py" for x in ("members", "member 1", "word gone from the program", "word gone from data, readme, tests")},
       "about": "a word changes its name through 15 files, data and tests, except where the bank insists on it; three copies of the same helpers become one, but one copy is different"}
