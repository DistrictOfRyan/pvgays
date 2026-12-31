"""The menu: the same words in the same order on every page, with the page you are on lit up (2026-12-30).

The owner, on his phone: "the navigation at the top when I click on women's events it goes away and it just says spot and
when I click on it I'm not sure what spot means." There were four menus: the home page's (links down its own page), the
women's page's (its own sections, cut off after SPOT), the guides' (two links, hidden on a phone) and the topic pages'
(hidden on a phone too). Now build_site.py, lesbian.py, guides.py, topics.py and submit.py all ask this file, a phone shows
every word on two rows with nothing to scroll or cut, and links down a page sit in that page, under "On this page".

    links(lang, here)      the <nav>, `here` one of the keys below
    jump(lang, [(id, word)])   "On this page: ..." for a page with sections
    CSS                    goes after the page's own style

    python site_nav.py --check     every built page has it, whole, with its own page lit (exit 1 if not)
"""
import glob
import html as _h
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "docs")

# key, English path, Spanish path, English word, Spanish word
ITEMS = [
    ("week", "", "es/", "This week", "Semana"),
    ("tonight", "tonight/", "es/esta-noche/", "Tonight", "Hoy"),
    ("women", "lesbian/", "es/lesbianas/", "Women", "Mujeres"),
    ("bars", "gay-bars/", "es/bares-gay/", "Bars", "Bares"),
    ("drag", "drag-shows/", "es/shows-drag/", "Drag shows", "Shows drag"),
    ("weekly", "every-week/", "es/cada-semana/", "Every week", "Cada semana"),
    ("beach", "gay-beach/", "es/playa-gay/", "Beach", "Playa"),
    ("hotels", "gay-hotels/", "es/hoteles-gay/", "Hotels", "Hoteles"),
    ("dates", "gay-events-2027/", "es/eventos-gay-2027/", "2027 dates", "Fechas 2027"),
    ("guides", "guides/", "es/guias/", "Guides", "Guías"),
    ("submit", "submit/", "es/enviar/", "Add an event", "Manda tu evento"),
]
LABEL = {"en": "Menu", "es": "Menú"}
HERE_WORD = {"en": "On this page", "es": "En esta página"}
# the home page's own sections; "See the week" and "Browse the directory" are buttons just above them
HOME = {"en": [("everyday", "Happy hours"), ("new", "Just opened"), ("deep", "Hidden gems"), ("ahead", "Big dates ahead"), ("history", "History")],
        "es": [("everyday", "Happy hours"), ("new", "Lo nuevo"), ("deep", "Joyas escondidas"), ("ahead", "Fechas grandes"), ("history", "Historia")]}
TOPIC = {"tonight": "tonight", "bars": "bars", "drag": "drag", "beach": "beach", "dates": "dates", "hotels": "hotels", "weekly": "weekly"}


def links(lang, here=""):
    """Addresses start at the site's root, so the menu is the same text on every page of a language."""
    out = []
    for key, en, es, w_en, w_es in ITEMS:
        cur = ' aria-current="page"' if key == here else ""
        out.append(f'<a data-k="{key}" href="/{en if lang == "en" else es}"{cur}>{w_en if lang == "en" else w_es}</a>')
    return f'<nav class="topnav" aria-label="{LABEL[lang]}">' + "".join(out) + "</nav>"


def jump(lang, sections):
    """The links down a long page, in the page and named as what they are."""
    return (f'<nav class="jump" aria-label="{HERE_WORD[lang]}"><b>{HERE_WORD[lang]}</b>'
            + "".join(f'<a href="#{i}">{_h.escape(w)}</a>' for i, w in sections) + "</nav>")


CSS = """
.topbar .wrap{display:flex;flex-wrap:nowrap;align-items:center;gap:26px;height:auto;min-height:62px;padding-top:0;padding-bottom:0}
.topbar .topnav{display:flex;flex:1;flex-wrap:nowrap;justify-content:flex-start;align-items:center;gap:0 17px;margin:0;padding:0;overflow:visible;order:0;-webkit-mask-image:none;mask-image:none}
.topbar .topnav a{font:600 14px/1 var(--sans);letter-spacing:0;text-transform:none;text-decoration:none;color:var(--ink,#d9d2c7);white-space:nowrap;padding:9px 0;border:0;border-radius:999px;background:none}
.topbar .topnav a:hover{color:var(--cream);text-decoration:underline;text-underline-offset:5px;text-decoration-thickness:2px;text-decoration-color:var(--here,var(--pink))}
.topbar .topnav a[aria-current="page"]{background:var(--here,var(--pink));color:#17060c;padding:8px 12px;text-decoration:none}
.topbar .lang{margin-left:auto;flex:none}
.jump{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:28px}
.jump b{font:600 13px/1.4 var(--sans);color:var(--muted);margin-right:4px}
.jump a{font:600 14px/1 var(--sans);color:var(--cream);text-decoration:none;border:1px solid var(--line-2);border-radius:999px;padding:11px 14px;background:var(--surface);white-space:nowrap}
.jump a:hover{border-color:var(--here,var(--pink))}
@media (max-width:1140px){.topbar .wrap{flex-wrap:wrap;gap:0;padding-top:11px;padding-bottom:7px}.topbar .topnav{order:3;flex:0 0 100%;flex-wrap:wrap;gap:0 16px;margin-top:5px}
.topbar .topnav a{font-size:clamp(12.6px,3.5vw,14.5px)}.topbar .topnav a[aria-current="page"]{padding:7px 10px}html{scroll-padding-top:124px}}
@media (max-width:900px){.topbar .topnav a[data-k="submit"]{display:none}}
@media (max-width:385px){.topbar .topnav{gap:0 10px}.topbar .topnav a[aria-current="page"]{padding:7px 8px}}
@media (max-width:1140px) and (max-height:620px){.topbar{position:static}html{scroll-padding-top:14px}}
"""


def pages():
    """Every built page a visitor can open, with the language and the key its menu should light ('' for none)."""
    own = {}
    for key, en, es, _, _ in ITEMS:
        own[en] = ("en", key)
        own[es] = ("es", key)
    for p in sorted(glob.glob(os.path.join(DOCS, "**", "index.html"), recursive=True)):
        rel = os.path.relpath(os.path.dirname(p), DOCS).replace("\\", "/")
        rel = "" if rel == "." else rel + "/"
        if rel in own:
            yield p, rel, *own[rel]
        elif rel.startswith("guides/"):
            yield p, rel, "en", "guides"
        elif rel.startswith("es/guias/"):
            yield p, rel, "es", "guides"


def check():
    bad, n = [], 0
    for p, rel, lang, key in pages():
        t = open(p, encoding="utf-8").read()
        n += 1
        if links(lang, key) not in t:
            bad.append(f"/{rel}: the menu is missing or not the shared one")
        if len(re.findall(r'<nav class="topnav"', t)) != 1:
            bad.append(f"/{rel}: {len(re.findall(r'<nav class=.topnav.', t))} menus")
        if CSS.strip().splitlines()[0] not in t:
            bad.append(f"/{rel}: the menu's own style is missing")
        for i in re.findall(r'<nav class="jump".*?</nav>', t, re.S):
            for a in re.findall(r'href="#([^"]+)"', i):
                if f'id="{a}"' not in t:
                    bad.append(f"/{rel}: On this page links to #{a}, which is not there")
    for key, en, es, _, _ in ITEMS:
        for path in (en, es):
            if not os.path.exists(os.path.join(DOCS, *path.strip("/").split("/"), "index.html") if path else os.path.join(DOCS, "index.html")):
                bad.append(f"the menu links to /{path}, which is not built")
    if n < 2 * len(ITEMS):
        bad.append(f"only {n} pages found")
    for b in bad:
        print("FAIL", b)
    print(f"menu: {n} pages, " + ("the same on every one" if not bad else f"{len(bad)} problems"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(check())
