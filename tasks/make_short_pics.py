"""DRAWS THE PICTURES of the short tests "Websites, by sight" (core/short/sight_1.py, sight_2.py): made-up pages with a real browser, and what stands where on each, taken from the page itself. python -m tasks.make_short_pics [path of chromium]. Writes catalog/short_pics. Needs playwright; only done anew when a page is changed: then old answers do not count any more (the fingerprint of a question holds that of its picture)."""
import json
import random
import sys
import zlib
from pathlib import Path

from playwright.sync_api import sync_playwright

from core.short.gen import LAST, MONTHS, NAMES, TOWNS
from tasks import draw_programs

OUT, W, H, SEEDS = Path(__file__).resolve().parents[1] / "catalog" / "short_pics", 1280, 800, 8
BRANDS = "Norda Velti Kompo Arix Dyno Lumen Tarro Zephy Orbit Pixa".split()
THEMES = (("#ffffff", "#1a1a1a", "#0b63ce", "#e7e7ea"), ("#14161a", "#e9e9ec", "#4f9cf9", "#2b2e35"), ("#f6f1e7", "#2c2a26", "#a2501c", "#ded5c3"), ("#eef3f6", "#15202b", "#087f5b", "#cdd9e1"))


def page(r, body: str, css: str = "") -> str:
    bg, ink, main, line = r.choice(THEMES)
    return f"""<!doctype html><meta charset=utf-8><style>*{{box-sizing:border-box}}body{{margin:0;background:{bg};color:{ink};font:15px/1.4 "DejaVu Sans",Arial,sans-serif;height:{H}px;overflow:hidden;position:relative}}
    .top{{display:flex;gap:24px;align-items:center;padding:12px 24px;border-bottom:1px solid {line}}}.top b{{font-size:20px;color:{main}}}.wrap{{padding:18px 24px}}button,.btn{{font:inherit;border:1px solid {main};background:{main};color:{bg};border-radius:6px;padding:5px 12px}}
    .plain{{background:none;color:{main}}}.card{{border:1px solid {line};border-radius:8px;padding:12px}}.muted{{opacity:.65;font-size:13px}}input,select{{font:inherit;background:{bg};color:{ink};border:1px solid {line};border-radius:6px;padding:7px 10px}}table{{border-collapse:collapse}}td,th{{border-bottom:1px solid {line};padding:7px 16px;text-align:right}}td:first-child,th:first-child{{text-align:left}}
    {css.replace("LINE", line).replace("MAIN", main).replace("INK", ink).replace("BG", bg)}</style>{body}"""


def top(r) -> str:
    return f"<div class=top><b>{r.choice(BRANDS)}</b><span>Home</span><span>News</span><span>Help</span><span style='margin-left:auto'>Cart (0)</span><span>Sign in</span></div>"


def shop(r):
    names = r.sample([f"{b} {k} {n}" for b in BRANDS for k in ("GT", "RX", "LX") for n in (400, 500, 600, 700)], 8)
    items = [{"name": n, "price": r.randrange(95, 480), "old": 0, "stock": r.random() > .3, "stars": r.choice((3, 4, 5))} for n in names]
    for i in r.sample(items, 4):
        i["old"] = i["price"] + r.randrange(20, 120)
    if sum(i["stock"] for i in items) < 4:
        for i in items[:4]:
            i["stock"] = True
    low = min(items, key=lambda i: i["price"])
    low["stock"] = r.random() > .6                   # the cheapest one is often sold out
    while len({i["price"] for i in items}) < 8:
        for i in items:
            i["price"] += r.randrange(0, 5)
    cards = "".join(f"<div class=card><div style='height:74px;background:linear-gradient(120deg,LINE,MAIN);border-radius:6px;opacity:.5'></div><b>{i['name']}</b><div style='letter-spacing:2px'>{'★' * i['stars']}{'☆' * (5 - i['stars'])}</div>"
                    f"<div><span style='font-size:20px;font-weight:700'>${i['price']}</span> {'<s class=muted>$' + str(i['old']) + '</s>' if i['old'] else ''}</div>{'<button data-k=' + chr(34) + 'buy ' + i['name'] + chr(34) + '>Add to cart</button>' if i['stock'] else '<span class=muted>Sold out</span>'} <button class=plain data-k=\"save {i['name']}\">♡</button></div>" for i in items)
    return page(r, top(r) + f"<div class=wrap><h2 style='margin:0 0 12px'>Graphics cards</h2><div style='display:grid;grid-template-columns:repeat(4,1fr);gap:16px'>{cards}</div></div>".replace("LINE", "#8a93a5").replace("MAIN", "#4a5568")), {"items": items}


def forum(r):
    who, rows = r.sample(NAMES, 9), []
    for n, a in enumerate(who):
        rows.append({"by": a, "title": f"{r.choice(('Selling', 'Looking for', 'Question about', 'Broken', 'New'))} {r.choice(BRANDS)} {r.randrange(100, 999)}", "answers": r.randrange(0, 90), "new": r.random() < .45, "pinned": n < r.choice((0, 1, 2))})
    html = "".join(f"<div style='display:flex;align-items:center;gap:14px;border-bottom:1px solid LINE;padding:9px 4px;height:66px'><span style='width:12px;height:12px;border-radius:50%;{'background:MAIN' if t['new'] else 'border:1px solid LINE'}'></span><div style='flex:1'><b>{'📌 ' if t['pinned'] else ''}{t['title']}</b>"
                   f"<div class=muted>by {t['by']}, {r.randrange(2, 23)} hours ago</div></div><span class=muted>{t['answers']} answers</span><button class=plain data-k=\"reply {t['by']}\">Reply</button><button class=plain data-k=\"report {t['by']}\">Report</button></div>" for t in rows)
    return page(r, top(r) + f"<style>{''}</style><div class=wrap style='padding-top:8px'><div class=muted style='padding:4px'>A filled dot = new answers you have not read</div><div class=list>{html}</div></div>"), {"rows": rows}


def settings(r):
    names = r.sample(["Dark look", "Send me news", "Show my name", "Save my place", "Play sounds", "Use my location", "Large letters", "Sign me in by itself", "Show prices with tax"], 7)
    sw = [{"name": n, "on": r.random() < .5} for n in names]
    boxes = r.sample(["Phone", "Street", "City", "Company", "Nickname", "Website"], 4)
    left = "".join(f"<div style='display:flex;align-items:center;justify-content:space-between;padding:11px 0;border-bottom:1px solid LINE'><span>{s['name']}</span><span data-k=\"switch {s['name']}\" style='width:46px;height:24px;border-radius:12px;padding:3px;display:inline-flex;justify-content:{'flex-end' if s['on'] else 'flex-start'};background:{'MAIN' if s['on'] else 'LINE'}'><i style='width:18px;height:18px;border-radius:50%;background:BG'></i></span></div>" for s in sw)
    right = "".join(f"<label style='display:block;margin-bottom:16px'><div>{b}</div><input data-k=\"box {b}\" style='width:100%' placeholder=''></label>" for b in boxes)
    return page(r, top(r) + f"<div class=wrap><h2 style='margin:0 0 8px'>Settings</h2><div style='display:grid;grid-template-columns:1fr 1fr;gap:60px'><div>{left}</div><div>{right}<button data-k=\"button Save\">Save</button> <button class=plain data-k=\"button Cancel\">Cancel</button></div></div></div>"), {"switches": sw, "boxes": boxes}


def table(r):
    towns, cols = r.sample(TOWNS, 12), ["Visitors", "Orders", "Returns", "Income"]
    rows = [[t, r.randrange(1000, 9900), r.randrange(100, 990), r.randrange(10, 99), r.randrange(10000, 98000)] for t in towns]
    body = "".join("<tr><td>" + "</td><td>".join([x[0], *(f"{v:,}" for v in x[1:4]), f"${x[4]:,}"]) + "</td></tr>" for x in rows)
    return page(r, top(r) + f"<div class=wrap><h2 style='margin:0 0 8px'>Shops in {r.choice(MONTHS)}</h2><table style='width:100%'><tr><th>Shop<th>{'<th>'.join(cols)}</tr>{body}</table></div>"), {"cols": cols, "rows": rows}


def popup(r):
    kind = r.choice(("newsletter", "sign_in", "choose_country", "survey"))
    said = {"newsletter": ("Get 10% off your first order", "Leave your e-mail address and hear from us every week.", "<input placeholder='E-mail address' style='width:100%;margin:10px 0'>", "Sign me up"), "sign_in": ("Welcome back", "Sign in to see your orders.", "<input placeholder='User name' style='width:100%;margin:10px 0 6px'><input placeholder='Password' style='width:100%;margin-bottom:10px'>", "Sign in"),
            "choose_country": ("Where are you?", "Choose your country so that we show the right prices.", "<div style='margin:10px 0'><span class=card style='padding:6px 14px'>Norland</span> <span class=card style='padding:6px 14px'>Sudland</span></div>", "Go on"), "survey": ("How do you like our website?", "Three short questions, one minute.", "<div style='font-size:26px;letter-spacing:10px;margin:10px 0'>☆☆☆☆☆</div>", "Begin")}[kind]
    word, left, high = r.random() < .5, r.randrange(300, 560), r.randrange(150, 300)
    close = "<span data-k=close style='text-decoration:underline;padding:4px'>No, thanks</span>" if word else ""
    x = "" if word else f"<span data-k=close style='position:absolute;top:10px;{'right' if r.random() < .7 else 'left'}:12px;width:26px;height:26px;text-align:center;font-size:20px;line-height:24px'>×</span>"
    text = "".join(f"<p>{' '.join(r.choice(('The', 'This', 'Our')) + ' ' + r.choice(('shop', 'team', 'garden', 'road')) + ' ' + r.choice(('opens early', 'was moved', 'has grown', 'is quiet')) + ' in ' + r.choice(TOWNS) + '.' for _ in range(9))}</p>" for _ in range(8))
    return page(r, top(r) + f"<div class=wrap><h1 style='margin:0'>News from {r.choice(TOWNS)}</h1>{text}</div><div style='position:absolute;inset:0;background:#000a'></div><div class=card style='position:absolute;left:{left}px;top:{high}px;width:420px;background:BG;padding:26px 24px 20px;text-align:center'>{x}<h2 style='margin:6px 0'>{said[0]}</h2><div>{said[1]}</div>{said[2]}<button data-k=accept>{said[3]}</button> &nbsp; {close}</div>"), {"kind": kind}


def state(r):
    kind = state.kinds[state.at % len(state.kinds)]
    state.at += 1
    bar = lambda w: f"<div style='height:16px;width:{w}%;background:LINE;border-radius:6px;margin:12px 0;opacity:.8'></div>"      # noqa: E731
    found = "".join(f"<div class=card style='margin:10px 0;display:flex;justify-content:space-between'><b>{r.choice(BRANDS)} {r.randrange(100, 999)}</b><span>${r.randrange(20, 400)}</span></div>" for _ in range(7))
    mid = {"fine": f"<h2>Results for \"lamp\"</h2>{found}", "still_loading": "<h2>Results for \"lamp\"</h2>" + "".join(f"<div class=card style='margin:12px 0'>{bar(r.randrange(40, 80))}{bar(r.randrange(20, 50))}</div>" for _ in range(5)),
           "nothing_found": "<h2>Results for \"lamp\"</h2><p style='margin-top:60px;text-align:center'>We have 0 matches for your words. Try fewer words, or another spelling.</p>", "server_fault": "<div style='text-align:center;margin-top:150px'><h1>Something went wrong on our side</h1><p class=muted>Error 503. Please come back in a few minutes.</p></div>",
           "must_sign_in": "<h2>Results for \"lamp\"</h2><div class=card style='max-width:420px;margin:90px auto;text-align:center'><h3>Members only</h3><p>Sign in to see the results.</p><button>Sign in</button></div>",
           "pictures_missing": "<h2>Results for \"lamp\"</h2><div style='display:grid;grid-template-columns:repeat(4,1fr);gap:14px'>" + "".join(f"<div class=card><div style='height:130px;border:1px solid LINE;padding:6px' class=muted>🖼 <s>&nbsp;</s> image</div><b>{r.choice(BRANDS)} {r.randrange(100, 999)}</b><div>${r.randrange(20, 400)}</div></div>" for _ in range(8)) + "</div>"}[kind]
    return page(r, top(r) + f"<div class=wrap>{mid}</div>"), {"kind": kind}


state.kinds, state.at = ["nothing_found", "still_loading", "fine", "must_sign_in", "server_fault", "pictures_missing", "still_loading", "fine"], 0


def map_(r):
    spots, names = [], r.sample(TOWNS, 8)
    while len(spots) < 8:
        x, y = r.randrange(90, 1130), r.randrange(130, 720)
        if all(abs(x - a) > 130 or abs(y - b) > 70 for a, b, *_ in spots):
            spots.append((x, y, r.choice(("red", "blue", "green"))))
    color = {"red": "#d62839", "blue": "#1d6fd8", "green": "#2a9d4a"}
    roads = "".join(f"<path d='M{r.randrange(W)} 60 Q {r.randrange(W)} {r.randrange(H)} {r.randrange(W)} {H}' stroke='#fff' stroke-width='{r.choice((6, 10, 14))}' fill='none'/>" for _ in range(7))
    pins = "".join(f"<g data-k=\"pin {n}\"><path d='M{x} {y} l-11 -20 a 13 13 0 1 1 22 0 z' fill='{color[c]}'/><circle cx='{x}' cy='{y - 26}' r='5' fill='#fff'/></g><text x='{x + 18}' y='{y - 14}' font-size='15' font-weight='600' fill='#222' stroke='#fff' stroke-width='3' paint-order='stroke'>{n}</text>" for n, (x, y, c) in zip(names, spots))
    return page(r, top(r) + f"<svg width={W} height={H - 50} viewBox='0 50 {W} {H - 50}' style='position:absolute;left:0;top:50px;background:#dfe8d8'><path d='M0 {r.randrange(300, 600)} Q 500 {r.randrange(200, 700)} 1280 {r.randrange(300, 600)} L1280 {r.randrange(650, 760)} Q 600 {r.randrange(500, 790)} 0 {r.randrange(660, 760)}z' fill='#a9cfe8'/>{roads}{pins}</svg>"), {"pins": [{"name": n, "color": c, "x": x, "y": y - 16} for n, (x, y, c) in zip(names, spots)]}


def chart(r):
    vals = r.sample(range(12, 98, 4), 8)
    bars = "".join(f"<rect x='{90 + 138 * i}' y='{620 - 5 * v}' width='84' height='{5 * v}' fill='MAIN' opacity='.85'/><text x='{132 + 138 * i}' y='646' text-anchor='middle' font-size='16' fill='INK'>{m[:3]}</text>" for i, (v, m) in enumerate(zip(vals, MONTHS[2:10])))
    grid = "".join(f"<line x1=70 x2=1200 y1={620 - 5 * g} y2={620 - 5 * g} stroke='LINE'/><text x=60 y={625 - 5 * g} text-anchor=end font-size=14 fill='INK'>{g}</text>" for g in range(0, 101, 20))
    return page(r, top(r) + f"<div class=wrap><h2 style='margin:0'>Orders in hundreds</h2></div><svg width={W} height=680 style='position:absolute;top:90px;left:0'>{grid}{bars}</svg>"), {"values": [[m, v] for m, v in zip(MONTHS[2:10], vals)]}


PAGES = {"shop": shop, "forum": forum, "settings": settings, "table": table, "popup": popup, "state": state, "map": map_, "chart": chart, **draw_programs.PAGES}
MARKS = """(rows) => { let n = 1; const out = {}; for (const [k, x, y, w, h] of rows) { const b = document.createElement('div'); b.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${w}px;height:${h}px;border:1.5px solid #e11d8f;z-index:9`; const t = document.createElement('div'); t.textContent = n;
  t.style.cssText = `position:absolute;left:${Math.max(0, x - 2)}px;top:${Math.max(0, y - 9)}px;background:#e11d8f;color:#fff;font:bold 12px sans-serif;padding:0 3px;height:14px;line-height:14px;z-index:10`; document.body.append(b, t); out[k] = n++; } return out; }"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else list(PAGES)      # a picture drawn anew is another question: answers to it count no more, so draw only what changed
    file = OUT / "pages.json"
    truth = json.loads(file.read_text(encoding="utf-8"))["pages"] if file.is_file() else {}
    with sync_playwright() as p:
        b = p.chromium.launch(**({"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {}))
        tab = b.new_page(viewport={"width": W, "height": H})
        for name, make in ((n, m) for n, m in PAGES.items() if n in only):
            for seed in range(1, SEEDS + 1):
                r = random.Random(f"{name}/{seed}")
                html, facts = make(r)
                bg = () if name in draw_programs.PAGES else (html.split("background:", 1)[1][:7], html.split("color:", 1)[1][:7], html.split(".top b{font-size:20px;color:", 1)[1][:7], html.split("border-bottom:1px solid ", 1)[1][:7])
                for word, value in zip(("BG", "INK", "MAIN", "LINE"), bg):
                    html = html.replace(word, value)
                tab.set_content(html)
                rects = tab.evaluate("[...document.querySelectorAll('[data-k]')].map((e) => { const r = e.getBoundingClientRect(); return [e.dataset.k, r.x, r.y, r.width, r.height]; })")
                assert all(0 <= x and 0 <= y and x + w <= W and y + h <= H for _k, x, y, w, h in rects), (name, seed, rects)
                for id_, mark in ((f"{name}-{seed}", False), *(((f"numbers-{seed}", True),) if name == "shop" else ())):
                    extra = {"numbers": tab.evaluate(MARKS, rects)} if mark else {}
                    data = tab.screenshot(type="jpeg", quality=72)
                    (OUT / f"{id_}.jpg").write_bytes(data)
                    truth[id_] = {**facts, **extra, "at": {k: [round(v, 1) for v in rest] for k, *rest in rects}, "print": f"{zlib.crc32(data):08x}"}
        b.close()
    (OUT / "pages.json").write_text(json.dumps({"w": W, "h": H, "pages": truth}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(len(truth), "pictures,", sum(f.stat().st_size for f in OUT.iterdir()) // 1000, "KB")


if __name__ == "__main__":
    main()
