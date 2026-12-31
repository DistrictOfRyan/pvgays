"""docs/404.html: what a visitor gets at an address that isn't there (2026-12-31).

Until then an old shared link showed GitHub's own error page, "If this is your site, make sure that the filename case matches the URL", with no
way back. An address that is gone is mostly a page from an older week, so this one says that in one line and shows the best nights still to come:
the home page's own specials, each leaving once it has begun, as there. One file for both languages; an address under /es/ gets the Spanish half.

    python lost_page.py            write it
    python lost_page.py --check    fail when a half, the menu or a link is missing
"""
import os
import re
import sys
from datetime import date, timedelta

import guides as G
import site_nav as SN
import topics as TP
import week as WK

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "docs", "404.html")
esc = G.esc
SHOWN = 5
T = {
    "en": dict(title="That page is gone", h1="That page is gone", em="the night isn't", lede="If you followed a link to an event, it's probably over. Here's what's still to come this week.",
               best="Still to come", all="See the whole week", tonight="What's on tonight", dates="Dates to plan a trip around", home="/", hop=("/tonight/", "/gay-events-2027/")),
    "es": dict(title="Esa página ya no está", h1="Esa página ya no está", em="la noche sí", lede="Si seguiste el enlace de un evento, seguramente ya pasó. Esto es lo que todavía viene esta semana.",
               best="Todavía viene", all="Ver toda la semana", tonight="Qué hay esta noche", dates="Fechas para planear el viaje", home="/es/", hop=("/es/esta-noche/", "/es/eventos-gay-2027/")),
}
CSS = TP.CSS + """
.go{display:flex;flex-wrap:wrap;gap:10px;margin:28px 0 0}.go a{font:600 15px/1 var(--sans);color:var(--cream);text-decoration:none;border:1px solid var(--line-2);border-radius:999px;padding:15px 20px;background:var(--surface)}
.go a:first-child{background:var(--pink);border-color:var(--pink);color:#17060c}
"""
# the home page's rule (app.js, specials()): when it is too late for one (week.stays()), it leaves and the next special takes its place
JS = """(function(){var es=/^\\/es(\\/|$)/.test(location.pathname),d=document;if(es){d.documentElement.lang='es';d.title=d.body.dataset.es}
[].forEach.call(d.querySelectorAll('[data-lang]'),function(x){x.hidden=(x.dataset.lang==='es')!==es});
var n=new Date(Date.now()-216e5).toISOString().slice(0,16);[].forEach.call(d.querySelectorAll('ul.rows'),function(u){var k=0;
[].forEach.call(u.children,function(x){x.hidden=x.dataset.out<n||k>=%d;if(!x.hidden)k++});if(!k)u.parentNode.hidden=true;
[].slice.call(u.children).sort(function(a,b){return a.dataset.at<b.dataset.at?-1:1}).forEach(function(x){u.appendChild(x)})})})();""" % SHOWN


def moment(e, minute):
    """A minute of its night, on the calendar: 1590 on Friday is Saturday 02:30."""
    d = date.fromisoformat(e["date"]) + timedelta(days=minute // 1440)
    return f"{d.isoformat()}T{minute % 1440 // 60:02d}:{minute % 60:02d}"


def rows(lang):
    h = TP.read_home(lang)
    week, c = {e["id"]: e for e in h["WEEK"]}, h["CONFIG"]
    short = {x["id"]: x.get("t") or "" for x in c.get("specials") or []} if lang == "en" else {}   # the five carry a title made for a small space
    ids = [x["id"] for x in c.get("specials") or []] + list(c.get("specials_next") or [])
    out = []
    for e in (week[i] for i in dict.fromkeys(ids) if i in week):   # the home page's order, best first
        clock = TP.CLOCK_WORDS.get(e.get("time_label"), e.get("time_label")) if lang == "es" else e.get("time_label")
        url = (e.get("sources") or [e.get("url") or ""])[0]
        name = re.sub(r"\s+(?:at|en) %s$" % re.escape(e["venue"]), "", short.get(e["id"]) or TP.clean(e["title"]))   # the next line names the venue
        a, z = WK.start_min(e.get("start_time")), WK.stays(e)
        a, z = (1439, 1484) if a is None else (a, z)
        day = moment(e, a)[:10] if a >= 1560 else e["date"]   # 4 AM closes Friday night, and it is Saturday
        out.append(f'<li class="ev" data-at="{moment(e, a)}" data-out="{moment(e, z)}"><span class="t">{esc(TP.day_label(day, lang).split(",")[0].split(" ")[0])}<br>{esc(clock or "")}</span>'
                   f'<div><b><a href="{esc(url)}" target="_blank" rel="noopener">{esc(name)}</a></b><span class="v">{esc(e["venue"])}</span></div></li>')
    return out


def half(lang):
    t = T[lang]
    li = rows(lang)
    other = "es" if lang == "en" else "en"
    return (f'<div data-lang="{lang}"{"" if lang == "en" else " hidden"}><header class="topbar"><div class="wrap"><a class="brand" href="{t["home"]}">PV <span class="g">GAYS</span></a>{SN.links(lang)}'
            f'<nav class="lang" aria-label="Language"><a href="/" hreflang="en" lang="en"{" aria-current=" + chr(34) + "page" + chr(34) if lang == "en" else ""}>EN</a>'
            f'<a href="/es/" hreflang="es" lang="es"{" aria-current=" + chr(34) + "page" + chr(34) if lang == "es" else ""}>ES</a></nav></div></header>'
            f'<section class="hero"><div class="wrap"><h1>{esc(t["h1"])}, <em>{esc(t["em"])}</em></h1><p class="lede">{esc(t["lede"])}</p></div></section>'
            f'<main><section><h2>{esc(t["best"])}</h2><ul class="rows">{"".join(li)}</ul></section>'
            f'<div class="go"><a href="{t["home"]}">{esc(t["all"])}</a><a href="{t["hop"][0]}">{esc(t["tonight"])}</a><a href="{t["hop"][1]}">{esc(t["dates"])}</a></div>'
            f'</main>{G.footer(lang).replace("../" * G.L[lang]["root_rel"], "/")}</div>'), len(li), other


def page():
    en, n, _ = half("en")
    es, _, _ = half("es")
    head = G.head("en", T["en"]["title"], T["en"]["lede"], TP.SITE, TP.SITE, TP.SITE, [], "website").replace("../" * G.L["en"]["root_rel"], "/").replace(f"<style>{G.CSS}</style>", f"<style>{CSS}</style>")
    head = re.sub(r'<link rel="(?:canonical|alternate)"[^>]*>', "", head)   # this page stands for no address of its own
    head = head.replace('<meta name="viewport"', '<meta name="robots" content="noindex"><meta name="viewport"', 1)
    head = re.sub(r'(<meta property="og:image" content=")[^"]*', lambda m: m.group(1) + TP.SITE + "og.png", head)
    return head + f'<body data-es="{esc(T["es"]["title"])} · PV Gays">{en}{es}<script>{JS}</script></body></html>', n


def build():
    h, n = page()
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(h)
    return "lost page: %d specials on it" % n


def check():
    bad = []
    try:
        with open(OUT, encoding="utf-8") as f:
            h = f.read()
    except OSError:
        print("lost page: not built")
        return 1
    for lang in ("en", "es"):
        t = T[lang]
        part = h.split(f'<div data-lang="{lang}"', 1)[-1].split('<div data-lang="es"', 1)[0] if lang == "en" else h.split('<div data-lang="es"', 1)[-1]
        if SN.links(lang) not in part or esc(t["h1"]) not in part:
            bad.append(lang + ": the menu or the headline is missing")
        if part.count('class="ev"') < 3:
            bad.append(lang + ": fewer than three nights on it")
    if 'rel="canonical"' in h or 'content="noindex"' not in h:
        bad.append("it must carry no address of its own and stay out of search")
    body = re.sub(r"(?s)<(script|style).*?</\1>", " ", h)
    if "\u2014" in body or "\u2013" in body:
        bad.append("a dash the house style leaves out")
    for u in sorted(set(re.findall(r'(?:href|src)="([^"#]+)"', h))):
        if u.startswith("http") or u.startswith("mailto:"):
            continue
        p = os.path.join(HERE, "docs", *u.strip("/").split("/")) if u != "/" else os.path.join(HERE, "docs")
        if not u.startswith("/"):
            bad.append(f"{u}: only addresses from the root work here, the page is shown at any depth")
        elif not (os.path.isfile(p) or os.path.isfile(os.path.join(p, "index.html"))):
            bad.append(f"{u}: leads nowhere")
    print("lost page: " + ("OK" if not bad else "; ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--check" not in sys.argv:
        print(build())
    sys.exit(check())
