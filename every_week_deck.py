"""The pinned-post deck for the nights that are on every week: a cover, what is on most nights, one card a day, and how to get there.
Ten cards, the most a carousel takes through Instagram's API. It stays at the top of the profile for months, so a night with an end
date ("until" in data/regular_nights.json) is left to the page, and the flags are those of the day it posts.

    python every_week.py --deck FOLDER     writes FOLDER/en-01.png ... FOLDER/es-10.png (and .jpg) from the built pages
    event_deck.py draws it through build() for the row of kind "week" in data/big_events_plan.json
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOST = 6  # rows a day card holds at a size a phone can read (the nightly card holds five and the theatres)

CSS = """<style>.week{list-style:none;flex:1;display:flex;flex-direction:column;justify-content:center;padding:14px 0}
.week li{display:grid;grid-template-columns:150px 1fr;column-gap:28px;align-items:center;padding:17px 0;border-top:1px solid var(--line)}
.week li:first-child{border-top:0}
.week i{font:400 44px/1 var(--display);font-style:normal;color:var(--pink);text-align:right;white-space:nowrap}
.week h3{font:700 38px/1.16 var(--sans);color:var(--cream);text-wrap:balance}
.week .where{margin-top:6px;font:600 27px/1.25 var(--sans);color:var(--ink)}
.week .tip{margin-top:4px;font:500 27px/1.25 var(--sans);color:var(--pink-hi,#ff5c9a)}
.week.mid li{padding:19px 0}.week.mid h3{font-size:42px}.week.mid .where,.week.mid .tip{font-size:29px}
.week.sm li{padding:13px 0}.week.sm i{font-size:40px}.week.sm h3{font-size:35px}.week.sm .where{margin-top:4px}.week.sm .where,.week.sm .tip{font-size:24px}
.week.big li{padding:27px 0;grid-template-columns:170px 1fr}.week.big i{font-size:52px}.week.big h3{font-size:46px}.week.big .where,.week.big .tip{font-size:30px}
.deck .dow.long{font-size:150px}
.info li{grid-template-columns:1fr;row-gap:6px}.info h3{font-size:30px;color:var(--pink)}.info p{font:500 27px/1.36 var(--sans);color:var(--ink)}
.deck footer{margin-top:0;font:600 28px/1.2 var(--sans);color:var(--cream)}
.week .where,.week .tip{text-wrap:balance}.week .fact{white-space:nowrap}.week .dot.brk{display:block;height:0;visibility:hidden}
.plain .deck header{margin-top:102px;row-gap:19px}.deck header .eyebrow{font-size:27px;letter-spacing:.14em}.plain .deck .dow.acc{margin-top:20px}
.cover .which{margin-top:34px;font:400 214px/1.02 var(--display);text-transform:uppercase;color:var(--cream)}
.cover .which span{color:var(--pink)}.cover .which.es{font-size:188px;line-height:1.16}
.cover .eyebrow{font-size:26px;letter-spacing:.2em;margin-top:150px}
.cover .lede{margin-top:40px;font-size:41px;max-width:29ch}
.cover .by{margin-top:34px;font:600 25px/1.4 var(--sans);color:var(--cream)}.cover .by b{color:var(--pink);font-weight:700}
.cover .sky{height:240px}</style>"""


def build(lang, out, day=None):
    """Draw one language into out as <lang>-01.png and .jpg. Returns ([{file, lang, text, scale}], [layout problems]). Run in its own
    process: the card module reads its language from the environment."""
    day = day or dt.date.today()
    sys.path.insert(0, HERE)
    import build_cards as BC
    import es as ES
    import event_deck as ED
    import every_week as EW
    import topics as TP
    from playwright.sync_api import sync_playwright
    en = TP.read_home("en")
    home = en if lang == "en" else TP.read_home("es")
    T = ES.Translator()
    P = TP.Page(lang, home, en, (lambda s: s or "") if lang == "en" else (lambda s: T.get(s) or s or ""))
    most, own, _, n, need = P.weekly_rows()
    read = lambda name: json.load(open(os.path.join(HERE, "data", name), encoding="utf-8"))
    ends = {EW.name_key(r["title"], r["venue"]) for r in read("regular_nights.json")["nights"] if r.get("until")}
    ends = {e["id"] for e in read("week_events.json") if EW.name_key(e["title"], e["venue"]) in ends}
    esc, L = BC.esc, lambda a, b: a if lang == "en" else b
    tell = lambda facts: ED.DOT.join(f'<span class="fact">{esc(x)}</span>' if len(x) < 46 else esc(x) for x in facts)  # a line breaks between two facts
    url = L("pvgays.com/every-week", "pvgays.com/es/cada-semana")
    how = (L(f"at least {need} of the last {n} weeks", f"en al menos {need} de las últimas {n} semanas") if need < n
           else L(f"each of the last {n} weeks", f"en cada una de las últimas {n} semanas"))
    most, own = [e for e in most if e["id"] not in ends], {d: [e for e in v if e["id"] not in ends] for d, v in own.items()}
    big = L("Which night is for <span>what</span>", "Qué noche es para <span>qué</span>")
    lede = L("The regular nights in gay Puerto Vallarta, day by day: who goes, what it costs and when to show up.",
             "Las noches fijas del Vallarta gay, día por día: quién va, cuánto cuesta y a qué hora llegar.")
    seen = L(f"Each was on our calendar {how}. A venue can change a night, so check before you go.",
             f"Cada una estuvo en nuestro calendario {how}. Un lugar puede cambiar su noche: revisa antes de ir.")
    seen_on = dt.date.fromisoformat(read("regular_nights.json")["checked"])  # the day the venues' own words were last read
    month = L(f"{seen_on:%B} {seen_on.year}", f"{TP.MONTHS['es'][seen_on.month - 1]} de {seen_on.year}")
    cards = [f'<section class="card cover" id="c0">{BC.papel(0, day)}<div class="eyebrow">{L("Save this one", "Guarda este post")}</div>'
             f'<h1 class="which {lang}">{big}</h1><p class="lede">{lede}</p>'
             f'<p class="by"><b>PV Gays</b> · {L("checked", "revisado en")} {month}' + L("<br>Español en el siguiente post", "") + f'</p>{BC.SKY}</section>']
    hour = lambda e: {"Midnight": "12am", "Medianoche": "12am", "Noon": "12pm", "Mediodía": "12pm"}.get(e["time_label"], e["time_label"])

    def item(e, days=False):
        facts = [TP.clean(e["venue"])] + [x for x in (e["who"], e["cost"]) if x]
        when = EW.day_words(e["days"], lang, e["start_time"] >= "17:00" or e["start_time"] < "05:00") if days and len(e["days"]) < 7 else ""
        return (f'<li><i>{esc(hour(e))}</i><div><h3>{esc(TP.clean(e["title"]))}</h3><div class="where">{tell(([when] if when else []) + facts)}</div>'
                + (f'<div class="tip">{esc(e["arrive"])}</div>' if e["arrive"] else "") + "</div></li>")

    def cabaret():
        """The three theatres in one row: the hours most of this week's shows start at, and the price most of them carry."""
        from collections import Counter
        week = read("week_events.json")
        R = TP.RN.Runs()
        shows = [e for e in week if R.dates(e["title"], e["venue"], e["date"])]
        hours, prices = Counter(e["time_label"] for e in shows), Counter(e.get("price") for e in shows if e.get("price"))
        main = sorted((h for h, k in hours.items() if k >= len(shows) / 6), key=lambda h: int(h.split(":")[0].rstrip("apm")))
        price, k = prices.most_common(1)[0] if prices else ("", 0)
        if not main or any(not re.fullmatch(r"\d+pm", h) for h in main) or k * 2 < len(shows):
            return ""
        when = ", ".join(h[:-2] for h in main) + "pm"
        return (f'<li><i style="font-size:36px">{esc(when)}</i><div><h3>{L("Cabaret and tribute shows", "Cabaret y tributos")}</h3>'
                f'<div class="where">{tell(["The Palm", "Coco Cabaret", "Act2PV", L("most are", "casi todos") + " " + price])}</div></div></li>')

    SIZES = ["big", "mid", "", "sm"]
    tight = {}  # card number -> how many steps it had to give: first the type size, then a row at a time

    def card(i, eyebrow, name, rows, days=False):
        best, venues, step = [], set(), tight.get(i, 0)
        full = min(len(rows), MOST - days)
        start = 0 if full < 5 else 1 if full < 7 else 2
        hold = full - max(0, step - (len(SIZES) - 1 - start))
        for e in sorted(rows, key=lambda e: (e["venue"] in venues, -e["score"], TP.late(e["start_time"]))) if len(rows) > hold else rows:
            if len(best) < hold:
                venues.add(e["venue"])
                best.append(e)
        best.sort(key=lambda e: TP.late(e["start_time"]))
        extra = cabaret() if days else ""
        more, size = len(rows) - len(best), SIZES[min(start + step, len(SIZES) - 1)]
        foot = L(f"+{more} more at {url}", f"+{more} más en {url}") if more else url
        return (f'<section class="card day deck" id="c{i}">{BC.papel(i, day)}<header><div class="eyebrow">{eyebrow}</div><div class="dow{" acc" if re.search("[ÁÉÍÓÚáéíóú]", name) else ""}{" long" if len(name) > 9 else ""}">{name}</div></header>'
                f'<ul class="week {size}">{"".join(item(e, days) for e in best)}{extra}</ul><footer>{esc(foot)}</footer></section>')

    facts = json.load(open(os.path.join(HERE, "data", "getting_there.json"), encoding="utf-8"))["facts"]
    items = "".join(f'<li><h3>{esc(x[lang]["h"])}</h3><p>{esc(x[lang]["p"])}</p></li>' for x in facts)
    front = cards[:]

    def deck():
        cards = front[:]
        cards.append(card(1, L("Read it once", "Léelo una vez"), L("Most nights", "Casi diario"), most, days=True))
        for i in range(7):
            cards.append(card(i + 2, L("Every", "Cada"), TP.DAYS[lang][i], sorted(own[i], key=lambda e: TP.late(e["start_time"]))))
        cards.append(f'<section class="card day deck" id="c9">{BC.papel(9, day)}<header><div class="eyebrow">{L("Getting there and home", "Cómo llegar y volver")}</div>'
                     f'<div class="dow">{L("Rides", "Traslados")}</div></header><ul class="week info">{items}</ul><footer>{esc(url)}</footer></section>')
        return cards

    os.makedirs(out, exist_ok=True)
    frame = open(os.path.join(HERE, "cards_template.html"), encoding="utf-8").read().replace("</head>", CSS + "</head>")
    if 'data-season=""' in BC.papel(0, day):  # no flags at the top, so the words may start higher
        frame = frame.replace("<body", '<body class="plain"', 1)
    src = os.path.join(tempfile.mkdtemp(prefix="pvweek-"), "deck.html")
    OVER = """c => [...c.querySelectorAll('header,ul li,footer,.lede,.which,.by')].filter(e => { const r = e.getBoundingClientRect(), k = c.getBoundingClientRect(), f = c.querySelector('footer');
        return r.left < k.left + 40 || r.right > k.right - 40 || r.top < k.top + 100 || r.bottom > k.bottom - 20 || e.scrollWidth > e.clientWidth + 1
               || (f && e !== f && r.bottom > f.getBoundingClientRect().top + 1) }).map(e => e.textContent.slice(0, 40))"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1200, "height": 1400})
        for _ in range(9):  # a card that runs over gives up type size first, then its last row, until everything fits
            cards = deck()
            open(src, "w", encoding="utf-8").write(frame.replace("%%CARDS%%", "\n".join(cards)))
            pg.goto("file:///" + os.path.abspath(src).replace("\\", "/"), wait_until="networkidle")
            pg.evaluate("document.fonts.ready")
            for c in pg.query_selector_all(".card"):
                c.evaluate(ED.TIDY)
            bad = [(i, over) for i, c in enumerate(pg.query_selector_all(".card")) for over in [c.evaluate(OVER)] if over]
            again = [i for i, _ in bad if 1 <= i <= 8 and tight.get(i, 0) < 5]  # never down to an empty card
            if not again:
                break
            for i in again:
                tight[i] = tight.get(i, 0) + 1
        done = []
        for i, c in enumerate(pg.query_selector_all(".card")):
            name = os.path.join(out, f"{lang}-{i + 1:02d}")
            c.screenshot(path=name + ".png")
            c.screenshot(path=name + ".jpg", type="jpeg", quality=88)
            text = [x.strip() for x in c.evaluate("e => e.innerText").split("\n") if x.strip()]
            done.append({"file": f"{lang}-{i + 1:02d}.png", "lang": lang, "text": text, "scale": SIZES[min(tight.get(i, 0), 3)] or "normal"})
        b.close()
    shutil.rmtree(os.path.dirname(src), ignore_errors=True)
    print(f"deck {lang}: {len(cards)} cards, {len(most)} nightly and {sum(map(len, own.values()))} day nights, {len(bad)} cards with layout problems {bad[:3]}")
    return done, bad


def made_from():
    """A short print of what the slides say about the nights. It changes when a night, its hour, its price or who goes does. event_deck.py
    keeps it with the drawing, and tools/event_ready.py asks for a new drawing when it no longer fits. Writes nothing."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import every_week as EW
    import topics as TP
    en = TP.read_home("en")
    most, own, _, n, need = TP.Page("en", en, en, lambda s: s or "").weekly_rows(keep=False)
    said = [[d, e["title"], e["venue"], e["time_label"], e["days"], e["who"], e["cost"]] for d, v in [("most", most), *sorted(own.items())] for e in v]
    return hashlib.sha1(json.dumps([said, n, need, sorted(map(list, EW.facts("es").values()))], ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def draw(out, day=""):
    return max(subprocess.run([sys.executable, os.path.abspath(__file__), lang, os.path.abspath(out), str(day)],
                              env=dict(os.environ, PV_LANG="es" if lang == "es" else "", PYTHONIOENCODING="utf-8")).returncode for lang in ("en", "es"))


if __name__ == "__main__":
    sys.exit(1 if build(sys.argv[1], sys.argv[2], dt.date.fromisoformat(sys.argv[3]) if sys.argv[3:] and sys.argv[3] else None)[1] else 0)
