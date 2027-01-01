"""The pages of tasks/make_short_pics.py that show programs in place of websites (short tests "Programs, by sight", core/short/screen_1.py and screen_2.py): a folder window, a question box, a settings window, a table."""
from core.short.gen import LAST, NAMES, TOWNS

LOOKS = (("#f3f3f3", "#1b1b1b", "#0067c0", "#d6d6d6", "#ffffff"), ("#202020", "#f2f2f2", "#4cc2ff", "#3d3d3d", "#2b2b2b"), ("#ece9e2", "#22211e", "#9a4d16", "#cfc9bb", "#fbfaf6"))
DESK = ("linear-gradient(135deg,#274060,#1b998b)", "linear-gradient(160deg,#3a2f4d,#b0654a)", "linear-gradient(120deg,#1f3b2d,#8a9a5b)")


def desk(r, title: str, inside: str, box, over: str = "") -> str:
    """One window on a desktop. box: left, top, width, height."""
    bg, ink, main, line, paper = r.choice(LOOKS)
    x, y, w, h = box
    html = f"""<!doctype html><meta charset=utf-8><style>*{{box-sizing:border-box}}body{{margin:0;height:800px;overflow:hidden;position:relative;font:14px/1.35 "DejaVu Sans",Arial,sans-serif;background:{r.choice(DESK)};color:INK}}
    .win{{position:absolute;background:BG;border:1px solid LINE;border-radius:8px;box-shadow:0 12px 40px #0008;overflow:hidden}}.bar{{display:flex;align-items:center;height:34px;padding:0 0 0 12px;font-size:13px}}.bar i{{font-style:normal;width:44px;text-align:center}}
    .bar i:first-of-type{{margin-left:auto}}.btn{{display:inline-block;border:1px solid LINE;background:PAPER;border-radius:5px;padding:6px 16px}}.main{{background:MAIN;color:PAPER}}.grey{{opacity:.42}}.task{{position:absolute;left:0;right:0;bottom:0;height:44px;background:BG;border-top:1px solid LINE;display:flex;gap:18px;align-items:center;justify-content:center}}</style>
    <div class=win style='left:{x}px;top:{y}px;width:{w}px;height:{h}px'><div class=bar><span>{title}</span><i>–</i><i>□</i><i>×</i></div>{inside}</div>{over}<div class=task><b>⊞</b><span>Search</span><span>▤</span><span>◍</span><span>✉</span></div>"""
    for word, value in (("PAPER", paper), ("BG", bg), ("INK", ink), ("MAIN", main), ("LINE", line)):
        html = html.replace(word, value)
    return html


def files(r):
    ends = {"pdf": "PDF file", "xlsx": "Table", "jpg": "Picture", "txt": "Text", "zip": "Packed folder"}
    words = r.sample(["Invoice", "Garden", "Report", "Holiday", "Budget", "Recipe", "Contract", "Plan", "Letter", "Scan", "Notes", "Backup"], 11)
    days, sizes, rows = r.sample(range(1, 28), 11), r.sample(range(12, 980), 11), []
    for w, day, size in zip(words, days, sizes):
        e = r.choice(list(ends))
        rows.append({"name": f"{w} {r.randrange(2, 99)}.{e}", "day": day, "kb": size, "end": e})
    sel = r.choice(rows)["name"]
    line = "display:grid;grid-template-columns:2fr 1.2fr 1.1fr .7fr;gap:10px;padding:7px 12px;height:36px"
    body = "".join(f"<div data-k=\"file {f['name']}\" style='{line}{';background:MAIN;color:PAPER' if f['name'] == sel else ''}'><span>{f['name']}</span><span>March {f['day']}, {r.randrange(8, 19)}:{r.randrange(10, 59)}</span><span>{ends[f['end']]}</span><span style='text-align:right'>{f['kb']} KB</span></div>" for f in rows)
    tools = r.sample(["New folder", "Cut", "Copy", "Rename", "Share", "Delete"], 6)
    bar = "".join(f"<span class=btn data-k=\"tool {t}\">{t}</span>" for t in tools)
    left, top = r.randrange(40, 240), r.randrange(20, 110)
    inside = f"<div style='display:flex;gap:8px;padding:6px 12px 10px;border-bottom:1px solid LINE'>{bar}</div><div style='display:flex;background:PAPER;height:520px'><div style='width:170px;padding:12px;border-right:1px solid LINE;line-height:2.1'>Desktop<br>Downloads<br><b>Documents</b><br>Pictures<br>Music</div><div style='flex:1'><div class=grey style='{line};opacity:.7'><span>Name</span><span>Changed</span><span>Kind</span><span style='text-align:right'>Size</span></div>{body}</div></div>"
    return desk(r, "Documents", inside, (left, top, 980, 620)), {"files": rows, "chosen": sel, "tools": tools}


ASKS = {"save": ("Do you want to keep the changes to {f}?", "They are lost if you do not keep them.", ("Save", "Don't save", "Cancel")), "replace": ("There is already a file called {f} here.", "Do you want to put the new one in its place?", ("Replace", "Keep both", "Cancel")),
        "denied": ("You need the rights of an administrator to change {f}.", "Press Continue to give them.", ("Continue", "Skip", "Cancel")), "in_use": ("{f} can't be deleted, it is open in another program.", "Close the file there and try again.", ("Try again", "Skip", "Cancel"))}


def dialog(r):
    kind = dialog.kinds[dialog.at % 4]
    dialog.at += 1
    f = f"{r.choice(('Budget', 'Letter', 'Plan', 'Report'))} {r.randrange(2, 99)}.{r.choice(('txt', 'docx', 'xlsx'))}"
    ask, more, buttons = ASKS[kind]
    text = "".join(f"<p>{r.choice(NAMES)} {r.choice(LAST)} of {r.choice(TOWNS)} wrote that the {r.choice(('road', 'shop', 'garden', 'school'))} {r.choice(('was moved', 'opens early', 'is quiet', 'has grown'))}. {r.choice(('Nobody', 'Everybody', 'The mayor'))} was glad about it.</p>" for _ in range(9))
    order = r.sample(buttons, 3)
    main = r.choice(order)
    x, y = r.randrange(250, 560), r.randrange(180, 380)
    over = f"<div class=win style='left:{x}px;top:{y}px;width:470px'><div class=bar><span>Question</span><i></i><i></i><i>×</i></div><div style='padding:12px 20px 20px'><b style='font-size:16px'>{ask.format(f=f)}</b><p style='margin:8px 0 20px'>{more}</p><div style='display:flex;gap:10px;justify-content:flex-end'>" + "".join(f"<span class='btn{' main' if b == main else ''}' data-k=\"button {b}\">{b}</span>" for b in order) + "</div></div></div>"
    return desk(r, "Writer", f"<div style='padding:4px 12px;border-bottom:1px solid LINE'>File &nbsp; Edit &nbsp; View &nbsp; Help</div><div style='background:PAPER;height:600px;padding:20px 60px'>{text}</div>", (90, 30, 1080, 680), over), {"kind": kind, "file": f, "buttons": order, "main": main}


dialog.kinds, dialog.at = ["save", "replace", "denied", "in_use"], 0


def options(r):
    tabs = r.sample(["General", "View", "Sound", "Network", "Updates", "Advanced"], 5)
    names = r.sample(["Start with the PC", "Show small pictures", "Ask before closing", "Keep a log", "Use the graphics card", "Check the spelling", "Make a copy before saving", "Warn when the disk is full"], 7)
    boxes = [{"name": n, "on": r.random() < .5, "grey": r.random() < .3} for n in names]
    if not any(b["grey"] for b in boxes):
        boxes[r.randrange(7)]["grey"] = True
    ways = r.sample(["Never", "Once a day", "Once a week", "Once a month"], 4)
    at = r.choice(ways)
    left = "".join(f"<div class='{'grey' if b['grey'] else ''}' style='padding:9px 0'><span data-k=\"box {b['name']}\" style='display:inline-block;width:18px;height:18px;border:1.5px solid {'MAIN' if b['on'] else 'INK'};background:{'MAIN' if b['on'] else 'PAPER'};color:PAPER;border-radius:3px;text-align:center;line-height:16px;font-size:13px;vertical-align:middle'>{'✓' if b['on'] else ''}</span> &nbsp;{b['name']}</div>" for b in boxes)
    right = "".join(f"<div style='padding:8px 0'><span data-k=\"way {w}\" style='display:inline-block;width:18px;height:18px;border-radius:50%;border:{'6px solid MAIN' if w == at else '1.5px solid INK'};vertical-align:middle;background:PAPER'></span> &nbsp;{w}</div>" for w in ways)
    bar = "".join(f"<span data-k=\"tab {t}\" style='padding:8px 18px;{'background:PAPER;border:1px solid LINE;border-bottom:0;border-radius:6px 6px 0 0' if t == tabs[0] else 'opacity:.75'}'>{t}</span>" for t in tabs)
    inside = f"<div style='display:flex;padding:8px 16px 0'>{bar}</div><div style='background:PAPER;border:1px solid LINE;margin:0 16px;height:380px;padding:16px 24px;display:grid;grid-template-columns:1.2fr 1fr'><div>{left}</div><div><b>Look for new versions</b>{right}</div></div><div style='display:flex;gap:10px;justify-content:flex-end;padding:14px 16px'>" + "".join(f"<span class='btn' data-k=\"button {b}\">{b}</span>" for b in ("OK", "Cancel", "Apply")) + "</div>"
    return desk(r, "Options", inside, (r.randrange(60, 420), r.randrange(40, 180), 780, 510)), {"tabs": tabs, "boxes": boxes, "ways": ways, "way": at}


def sheet(r):
    cols, people = "ABCDEFGH", r.sample(NAMES, 14)
    cells = {f"{c}{n + 2}": r.randrange(100, 999) for c in cols[1:] for n in range(14)}
    here = f"{r.choice(cols[1:])}{r.randrange(3, 15)}"
    heads = ["Name", *r.sample(["May", "June", "July", "August", "March", "April", "October"], 7)]
    td = "border:1px solid LINE;height:30px;padding:4px 8px;text-align:right;width:118px"
    grid = "<tr><td style='border:0;width:36px'></td>" + "".join(f"<td style='{td};text-align:center;opacity:.7'>{c}</td>" for c in cols) + "</tr>" + "<tr><td>1</td>" + "".join(f"<td style='{td};text-align:left'><b>{x}</b></td>" for x in heads) + "</tr>"
    for n, who in enumerate(people):
        grid += f"<tr><td>{n + 2}</td><td style='{td};text-align:left'>{who}</td>" + "".join(f"<td data-k=\"cell {c}{n + 2}\" style='{td}{';outline:3px solid MAIN;outline-offset:-2px' if f'{c}{n + 2}' == here else ''}'>{cells[f'{c}{n + 2}']}</td>" for c in cols[1:]) + "</tr>"
    return desk(r, "Sales - Table", f"<div style='padding:4px 12px'>File &nbsp; Edit &nbsp; Insert &nbsp; Data &nbsp; Help</div><div style='background:PAPER;padding:8px'><table style='border-collapse:collapse;font-size:14px'>{grid}</table></div>", (110, 20, 1060, 660)), {"cells": cells, "here": here, "people": people, "heads": heads}


PAGES = {"files": files, "dialog": dialog, "options": options, "sheet": sheet}
