"""The pinned-post deck for the nights that are on every week: a cover, one card a day, and how to get there (9 cards).

    python every_week.py --deck FOLDER     writes FOLDER/en/*.png and FOLDER/es/*.png from the built pages
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOST = 7  # rows a day card holds at a size a phone can read

CSS = """<style>.week{list-style:none;flex:1;display:flex;flex-direction:column;justify-content:center;padding:14px 0}
.week li{display:grid;grid-template-columns:150px 1fr;column-gap:28px;align-items:center;padding:17px 0;border-top:1px solid var(--line)}
.week li:first-child{border-top:0}
.week i{font:400 44px/1 var(--display);font-style:normal;color:var(--pink);text-align:right;white-space:nowrap}
.week h3{font:700 36px/1.16 var(--sans);color:var(--cream);text-wrap:balance}
.week .where{margin-top:7px;font:600 23px/1.2 var(--sans);color:var(--ink)}
.info li{grid-template-columns:1fr;row-gap:6px}.info h3{font-size:30px;color:var(--pink)}.info p{font:500 27px/1.36 var(--sans);color:var(--ink)}
.deck footer{margin-top:0;font:600 28px/1.2 var(--sans);color:var(--cream)}
.cover .lede{margin-top:60px}</style>"""


def build(lang, out):
    """Draw one language. Run in its own process: the card module reads its language from the environment."""
    sys.path.insert(0, HERE)
    import build_cards as BC
    import es as ES
    import topics as TP
    from playwright.sync_api import sync_playwright
    en = TP.read_home("en")
    home = en if lang == "en" else TP.read_home("es")
    T = ES.Translator()
    P = TP.Page(lang, home, en, (lambda s: s or "") if lang == "en" else (lambda s: T.get(s) or s or ""))
    rows, n, need = P.weekly_rows()
    esc, L = BC.esc, lambda a, b: a if lang == "en" else b
    url = L("pvgays.com/every-week", "pvgays.com/es/cada-semana")
    how = (L(f"at least {need} of the last {n} weeks", f"en al menos {need} de las últimas {n} semanas") if need < n
           else L(f"each of the last {n} weeks", f"en cada una de las últimas {n} semanas"))
    cards = [f'<section class="card cover" id="c0">{BC.papel(0)}<div class="eyebrow">{L("Save this for your trip", "Guárdalo para tu viaje")}</div>'
             f'<h1 class="wm">PV <span>Gays</span></h1><div class="dates">{L("Every week in Puerto Vallarta", "Cada semana en Puerto Vallarta")}</div>'
             f'<p class="lede">{L(f"The regular nights, day by day. Each was on our calendar {how}. A venue can change a night, so check before you go.", f"Las noches fijas, día por día. Cada una estuvo en nuestro calendario {how}. Un lugar puede cambiar su noche: revisa antes de ir.")}</p>{BC.SKY}</section>']
    for i in range(7):
        day = [e for e in rows if TP.date.fromisoformat(e["date"]).weekday() == i]
        best, venues = [], set()
        for e in sorted(day, key=lambda e: (-e["score"], e.get("projected", False), TP.late(e["start_time"]))):
            if e["venue"] not in venues and len(best) < MOST:
                venues.add(e["venue"])
                best.append(e)
        best.sort(key=lambda e: TP.late(e["start_time"]))
        clock = lambda e: TP.CLOCK_WORDS.get(e["time_label"], e["time_label"]) if lang == "es" else e["time_label"]
        items = "".join(f'<li><i>{esc({"Midnight": "12am", "Medianoche": "12am", "Noon": "12pm", "Mediodía": "12pm"}.get(clock(e), clock(e)))}</i><div><h3>{esc(TP.clean(e["title"]))}</h3>'
                        f'<div class="where">{esc(e["venue"])}</div></div></li>' for e in best)
        name = TP.DAYS[lang][i]
        more = len(day) - len(best)
        foot = L(f"+{more} more at {url}", f"+{more} más en {url}") if more else url
        cards.append(f'<section class="card day deck" id="c{i + 1}">{BC.papel(i + 1)}<header><div class="eyebrow">{L("Every week", "Cada semana")}</div>'
                     f'<div class="dow{" acc" if name in ("Miércoles", "Sábado") else ""}">{name}</div></header><ul class="week">{items}</ul><footer>{esc(foot)}</footer></section>')
    facts = json.load(open(os.path.join(HERE, "data", "getting_there.json"), encoding="utf-8"))["facts"]
    items = "".join(f'<li><h3>{esc(x[lang]["h"])}</h3><p>{esc(x[lang]["p"])}</p></li>' for x in facts)
    cards.append(f'<section class="card day deck" id="c8">{BC.papel(8)}<header><div class="eyebrow">{L("Getting there and home", "Cómo llegar y volver")}</div>'
                 f'<div class="dow">{L("Rides", "Traslados")}</div></header><ul class="week info">{items}</ul><footer>{esc(url)}</footer></section>')
    d = os.path.join(out, lang)
    os.makedirs(d, exist_ok=True)
    page = open(os.path.join(HERE, "cards_template.html"), encoding="utf-8").read().replace("</head>", CSS + "</head>").replace("%%CARDS%%", "\n".join(cards))
    src = os.path.join(d, "deck.html")
    open(src, "w", encoding="utf-8").write(page)
    bad = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1200, "height": 1400})
        pg.goto("file:///" + os.path.abspath(src).replace("\\", "/"), wait_until="networkidle")
        pg.evaluate("document.fonts.ready")
        for i, c in enumerate(pg.query_selector_all(".card")):
            over = c.evaluate("""c => [...c.querySelectorAll('header,ul li,footer,.lede,.wm')].filter(e => { const r = e.getBoundingClientRect(), k = c.getBoundingClientRect();
                return r.left < k.left + 40 || r.right > k.right - 40 || r.top < k.top + 100 || r.bottom > k.bottom - 20 || e.scrollWidth > e.clientWidth + 1 }).map(e => e.textContent.slice(0, 40))""")
            if over:
                bad.append((i, over))
            c.screenshot(path=os.path.join(d, f"{i + 1:02d}.png"))
        b.close()
    print(f"deck {lang}: {len(cards)} cards, {len(rows)} nights, {len(bad)} cards with layout problems {bad[:3]}")
    return 1 if bad else 0


def draw(out):
    return max(subprocess.run([sys.executable, os.path.abspath(__file__), lang, os.path.abspath(out)],
                              env=dict(os.environ, PV_LANG="es" if lang == "es" else "", PYTHONIOENCODING="utf-8")).returncode for lang in ("en", "es"))


if __name__ == "__main__":
    sys.exit(build(sys.argv[1], sys.argv[2]))
