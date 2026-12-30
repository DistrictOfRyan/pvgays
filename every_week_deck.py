"""The pinned-post deck for the nights that are on every week: a cover, what is on most nights, one card a day, and how to get there.
Ten cards, the most a carousel takes through Instagram's API.

    python every_week.py --deck FOLDER     writes FOLDER/en/*.png and FOLDER/es/*.png from the built pages
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOST = 7  # rows a day card holds at a size a phone can read (the nightly card holds six and the theatres)

CSS = """<style>.week{list-style:none;flex:1;display:flex;flex-direction:column;justify-content:center;padding:14px 0}
.week li{display:grid;grid-template-columns:150px 1fr;column-gap:28px;align-items:center;padding:17px 0;border-top:1px solid var(--line)}
.week li:first-child{border-top:0}
.week i{font:400 44px/1 var(--display);font-style:normal;color:var(--pink);text-align:right;white-space:nowrap}
.week h3{font:700 36px/1.16 var(--sans);color:var(--cream);text-wrap:balance}
.week .where{margin-top:7px;font:600 24px/1.25 var(--sans);color:var(--ink)}
.week .tip{margin-top:5px;font:500 24px/1.25 var(--sans);color:var(--pink-hi,#ff5c9a)}
.week.mid li{padding:19px 0}.week.mid h3{font-size:39px}.week.mid .where,.week.mid .tip{font-size:26px}
.week.sm li{padding:13px 0}.week.sm i{font-size:40px}.week.sm h3{font-size:33px}.week.sm .where{margin-top:4px}.week.sm .where,.week.sm .tip{font-size:22px}
.week.big li{padding:27px 0;grid-template-columns:170px 1fr}.week.big i{font-size:52px}.week.big h3{font-size:46px}.week.big .where,.week.big .tip{font-size:30px}
.deck .dow.long{font-size:150px}
.info li{grid-template-columns:1fr;row-gap:6px}.info h3{font-size:30px;color:var(--pink)}.info p{font:500 27px/1.36 var(--sans);color:var(--ink)}
.deck footer{margin-top:0;font:600 28px/1.2 var(--sans);color:var(--cream)}
.cover .lede{margin-top:60px}</style>"""


def build(lang, out):
    """Draw one language. Run in its own process: the card module reads its language from the environment."""
    sys.path.insert(0, HERE)
    import build_cards as BC
    import es as ES
    import every_week as EW
    import topics as TP
    from playwright.sync_api import sync_playwright
    en = TP.read_home("en")
    home = en if lang == "en" else TP.read_home("es")
    T = ES.Translator()
    P = TP.Page(lang, home, en, (lambda s: s or "") if lang == "en" else (lambda s: T.get(s) or s or ""))
    most, own, _, n, need = P.weekly_rows()
    esc, L = BC.esc, lambda a, b: a if lang == "en" else b
    url = L("pvgays.com/every-week", "pvgays.com/es/cada-semana")
    how = (L(f"at least {need} of the last {n} weeks", f"en al menos {need} de las últimas {n} semanas") if need < n
           else L(f"each of the last {n} weeks", f"en cada una de las últimas {n} semanas"))
    cards = [f'<section class="card cover" id="c0">{BC.papel(0)}<div class="eyebrow">{L("Save this for your trip", "Guárdalo para tu viaje")}</div>'
             f'<h1 class="wm">PV <span>Gays</span></h1><div class="dates">{L("Which night is for what", "Qué noche es para qué")}</div>'
             f'<p class="lede">{L(f"The regular nights in Puerto Vallarta, day by day. Each was on our calendar {how}. A venue can change a night, so check before you go.", f"Las noches fijas de Puerto Vallarta, día por día. Cada una estuvo en nuestro calendario {how}. Un lugar puede cambiar su noche: revisa antes de ir.")}</p>{BC.SKY}</section>']
    hour = lambda e: {"Midnight": "12am", "Medianoche": "12am", "Noon": "12pm", "Mediodía": "12pm"}.get(e["time_label"], e["time_label"])

    def item(e, days=False):
        facts = [TP.clean(e["venue"])] + [x for x in (e["who"], e["cost"]) if x]
        when = EW.day_words(e["days"], lang, e["start_time"] >= "17:00" or e["start_time"] < "05:00") if days and len(e["days"]) < 7 else ""
        return (f'<li><i>{esc(hour(e))}</i><div><h3>{esc(TP.clean(e["title"]))}</h3><div class="where">{esc(" · ".join(([when] if when else []) + facts))}</div>'
                + (f'<div class="tip">{esc(e["arrive"])}</div>' if e["arrive"] else "") + "</div></li>")

    def cabaret():
        """The three theatres in one row: the hours most of this week's shows start at, and the price most of them carry."""
        from collections import Counter
        week = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
        R = TP.RN.Runs()
        shows = [e for e in week if R.dates(e["title"], e["venue"], e["date"])]
        hours, prices = Counter(e["time_label"] for e in shows), Counter(e.get("price") for e in shows if e.get("price"))
        main = sorted((h for h, k in hours.items() if k >= len(shows) / 6), key=lambda h: int(h.split(":")[0].rstrip("apm")))
        price, k = prices.most_common(1)[0] if prices else ("", 0)
        if not main or any(not re.fullmatch(r"\d+pm", h) for h in main) or k * 2 < len(shows):
            return ""
        when = ", ".join(h[:-2] for h in main) + "pm"
        return (f'<li><i style="font-size:36px">{esc(when)}</i><div><h3>{L("Cabaret and tribute shows", "Cabaret y tributos")}</h3>'
                f'<div class="where">The Palm · Coco Cabaret · Act2PV · {L("most are", "casi todos")} {esc(price)}</div></div></li>')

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
        return (f'<section class="card day deck" id="c{i}">{BC.papel(i)}<header><div class="eyebrow">{eyebrow}</div><div class="dow{" acc" if re.search("[ÁÉÍÓÚáéíóú]", name) else ""}{" long" if len(name) > 9 else ""}">{name}</div></header>'
                f'<ul class="week {size}">{"".join(item(e, days) for e in best)}{extra}</ul><footer>{esc(foot)}</footer></section>')

    facts = json.load(open(os.path.join(HERE, "data", "getting_there.json"), encoding="utf-8"))["facts"]
    items = "".join(f'<li><h3>{esc(x[lang]["h"])}</h3><p>{esc(x[lang]["p"])}</p></li>' for x in facts)
    front = cards[:]

    def deck():
        cards = front[:]
        cards.append(card(1, L("Read it once", "Léelo una vez"), L("Most nights", "Casi diario"), most, days=True))
        for i in range(7):
            cards.append(card(i + 2, L("Every", "Cada"), TP.DAYS[lang][i], sorted(own[i], key=lambda e: TP.late(e["start_time"]))))
        cards.append(f'<section class="card day deck" id="c9">{BC.papel(9)}<header><div class="eyebrow">{L("Getting there and home", "Cómo llegar y volver")}</div>'
                     f'<div class="dow">{L("Rides", "Traslados")}</div></header><ul class="week info">{items}</ul><footer>{esc(url)}</footer></section>')
        return cards

    d = os.path.join(out, lang)
    os.makedirs(d, exist_ok=True)
    frame = open(os.path.join(HERE, "cards_template.html"), encoding="utf-8").read().replace("</head>", CSS + "</head>")
    src = os.path.join(d, "deck.html")
    OVER = """c => [...c.querySelectorAll('header,ul li,footer,.lede,.wm')].filter(e => { const r = e.getBoundingClientRect(), k = c.getBoundingClientRect(), f = c.querySelector('footer');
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
            bad = [(i, over) for i, c in enumerate(pg.query_selector_all(".card")) for over in [c.evaluate(OVER)] if over]
            again = [i for i, _ in bad if 1 <= i <= 8]
            if not again:
                break
            for i in again:
                tight[i] = tight.get(i, 0) + 1
        for i, c in enumerate(pg.query_selector_all(".card")):
            c.screenshot(path=os.path.join(d, f"{i + 1:02d}.png"))
        b.close()
    print(f"deck {lang}: {len(cards)} cards, {len(most)} nightly and {sum(map(len, own.values()))} day nights, {len(bad)} cards with layout problems {bad[:3]}")
    return 1 if bad else 0


def draw(out):
    return max(subprocess.run([sys.executable, os.path.abspath(__file__), lang, os.path.abspath(out)],
                              env=dict(os.environ, PV_LANG="es" if lang == "es" else "", PYTHONIOENCODING="utf-8")).returncode for lang in ("en", "es"))


if __name__ == "__main__":
    sys.exit(build(sys.argv[1], sys.argv[2]))
