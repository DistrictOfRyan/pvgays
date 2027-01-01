"""Long-form guides (articles) for PV Gays, in English and Spanish.

Each guide is one file in data/guides/<id>.json holding both languages and its sources. This writes
docs/guides/<slug>/index.html, docs/es/guias/<slug>/index.html, and an index page for each language.
Text can carry inline links as [label](https://...). Everything else is escaped.
A guide's "changes" list names the day a fact runs out (a sale ends, a price goes up) and the words to swap once it has.

    python guides.py            build every guide
    python guides.py --check    build, then fail on an em dash, a missing source, a dead internal link or a change that lost its words
"""
import glob
import html
import json
import os
import re

import share_cards as SC  # the picture a shared link shows
import site_nav as SN  # the one menu
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "docs")
GDIR = os.path.join(HERE, "data", "guides")
SITE = json.load(open(os.path.join(HERE, "site.json"), encoding="utf-8"))["url"]

from lesbian import GA4  # noqa: E402  (one measurement ID for the whole site)
import event_ld as EL  # noqa: E402
import week as WK  # noqa: E402

L = {
    "en": dict(lang="en", locale="en_US", base="guides/", root_rel=2, home="", other_home="es/",
               all="All guides", back="This week's guide", index_title="Puerto Vallarta queer guides",
               index_h1="Guides", index_em="for planning ahead",
               index_lede="Longer reads for the dates people plan a trip around. Each one is checked against the organizers' own pages.",
               published="Published", updated="Updated", sources="Sources", read="read",
               foot="Part of PV Gays, Puerto Vallarta's weekly queer guide.", faq="Questions people ask",
               months=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]),
    "es": dict(lang="es", locale="es_MX", base="es/guias/", root_rel=3, home="es/", other_home="",
               all="Todas las guías", back="La guía de esta semana", index_title="Guías queer de Puerto Vallarta",
               index_h1="Guías", index_em="para planear con tiempo",
               index_lede="Lecturas largas para las fechas alrededor de las que la gente arma su viaje. Cada una está revisada contra las páginas de los organizadores.",
               published="Publicado", updated="Actualizado", sources="Fuentes", read="consultado",
               foot="Parte de PV Gays, la guía queer semanal de Puerto Vallarta.", faq="Preguntas frecuentes",
               months=["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]),
}

CSS = """
:root{--night:#0b0a0f;--surface:#15131b;--surface-2:#1b1823;--line:#25212d;--line-2:#363140;--cream:#f6efe4;--ink:#d9d2c7;
--muted:#a29aa9;--pink:#FF2D6F;--display:"Anton","Arial Narrow",Impact,sans-serif;--serif:"Cormorant Garamond",Georgia,serif;
--sans:"Hanken Grotesk","Segoe UI",system-ui,sans-serif;--max:1120px;--read:720px;--gut:28px}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--night);color:var(--ink);font:400 17px/1.7 var(--sans);-webkit-font-smoothing:antialiased;overflow-x:hidden}
a{color:inherit}
a:focus-visible{outline:2px solid var(--pink);outline-offset:3px;border-radius:6px}
.wrap{max-width:var(--max);margin:0 auto;padding:0 var(--gut)}
.topbar{position:sticky;top:0;z-index:50;background:rgba(11,10,15,.88);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.topbar .wrap{display:flex;align-items:center;gap:24px;height:60px}
.brand{font:400 22px/1 var(--display);color:var(--cream);white-space:nowrap;text-decoration:none}.brand .g{color:var(--pink)}
.lang{display:flex;gap:2px;border:1px solid var(--line-2);border-radius:999px;padding:3px;flex:none}
.lang a{font:700 11px/1 var(--sans);letter-spacing:.14em;color:var(--muted);padding:6px 9px;border-radius:999px;text-decoration:none}
.lang a[aria-current="page"]{background:var(--pink);color:#fff}
.hero{position:relative;padding:56px 0 40px;isolation:isolate;border-bottom:1px solid var(--line)}
.hero::before{content:"";position:absolute;inset:-120px 0 0;z-index:-1;background:radial-gradient(55% 70% at 80% 0%,rgba(255,45,111,.16),transparent 70%)}
.eyebrow{font:600 12px/1 var(--sans);letter-spacing:.22em;text-transform:uppercase;color:var(--pink);margin-bottom:18px}
h1{font:400 clamp(48px,8.5vw,112px)/.9 var(--display);color:var(--cream);text-transform:uppercase;max-width:14ch}
h1 em{font-style:normal;color:var(--pink)}
.lede{font:italic 500 clamp(21px,2.4vw,26px)/1.4 var(--serif);color:var(--ink);max-width:44ch;margin-top:24px}
.meta{font:500 13px/1.5 var(--sans);color:var(--muted);margin-top:22px}
article{max-width:var(--read);margin:0 auto;padding:44px var(--gut) 72px}
article h2{font:400 clamp(28px,3.6vw,40px)/1.05 var(--display);color:var(--cream);text-transform:uppercase;margin:48px 0 14px}
article h3{font:700 18px/1.35 var(--sans);color:var(--cream);margin:28px 0 8px}
article p{margin:0 0 16px}
article p a,article li a,.tbl a{color:var(--cream);text-decoration:underline;text-decoration-color:var(--pink);text-underline-offset:3px}
article ul{margin:0 0 18px 0;padding-left:20px}article li{margin:0 0 8px}
.callout{background:var(--surface);border:1px solid var(--line);border-left:3px solid var(--pink);border-radius:12px;padding:18px 20px;margin:24px 0}
.callout p:last-child{margin:0}
.tbl{width:100%;border-collapse:collapse;margin:8px 0 24px;font-size:15px}
.tbl th{font:700 11px/1.3 var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);text-align:left;padding:10px 10px 10px 0;border-bottom:1px solid var(--line-2)}
.tbl td{padding:12px 10px 12px 0;border-bottom:1px solid var(--line);vertical-align:top}
.tbl td:first-child{color:var(--cream);font-weight:600;white-space:nowrap}
.faq details{border-top:1px solid var(--line);padding:14px 0}.faq details:last-child{border-bottom:1px solid var(--line)}
.faq summary{cursor:pointer;color:var(--cream);font-weight:600;list-style:none}.faq summary::-webkit-details-marker{display:none}
.faq summary::before{content:"+";color:var(--pink);display:inline-block;width:1.2em}.faq details[open] summary::before{content:"\\2212"}
.faq details p{margin:10px 0 0 1.2em}
.src{border-top:1px solid var(--line);margin-top:44px;padding-top:18px;font-size:14px;color:var(--muted)}
.src ol{padding-left:20px}.src li{margin:0 0 6px}.src a{color:var(--ink);word-break:break-word}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px;padding:40px 0 72px}
.card{display:block;background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:22px;text-decoration:none;transition:border-color .2s}
.card:hover{border-color:var(--pink)}.card b{display:block;font:400 26px/1.05 var(--display);color:var(--cream);text-transform:uppercase;margin-bottom:10px}
.card span{font:500 15px/1.5 var(--sans);color:var(--ink)}.card small{display:block;margin-top:12px;color:var(--muted);font-size:13px}
footer{border-top:1px solid var(--line);padding:28px 0 40px;font-size:14px;color:var(--muted)}footer a{color:var(--cream)}
@media (max-width:640px){:root{--gut:18px}.tbl td:first-child{white-space:normal}}
"""

LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*)\)")


def esc(s):
    return html.escape(str(s or ""), quote=True)


def inline(s):
    """Escape text, then turn [label](url) into links. External links open in a new tab."""
    out, i = [], 0
    for m in LINK.finditer(s or ""):
        out.append(esc(s[i:m.start()]))
        url = m.group(2)
        ext = url.startswith("http") and not url.startswith(SITE)
        out.append(f'<a href="{esc(url)}"' + (' target="_blank" rel="noopener"' if ext else "") + f">{esc(m.group(1))}</a>")
        i = m.end()
    out.append(esc((s or "")[i:]))
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", "".join(out))  # **bold** lead-ins


def nice_date(iso, lang):
    y, m, d = iso.split("-")
    mo = L[lang]["months"][int(m) - 1]
    return f"{mo} {int(d)}, {y}" if lang == "en" else f"{int(d)} {mo} {y}"


def quoted(s):
    """The words as they sit inside a JSON string."""
    return json.dumps(s, ensure_ascii=False)[1:-1]


def on_day(g, day):
    """The guide as it reads on that day: every change dated before it has had its words swapped, on the page and on the cards."""
    for c in g.get("changes", []):
        if str(day) > c["after"]:
            for lang in ("en", "es"):
                text = json.dumps(g[lang], ensure_ascii=False)
                for old, new in c.get(lang, []):
                    text = text.replace(quoted(old), quoted(new))
                g[lang] = json.loads(text)
    return g


def raw():
    return [json.load(open(p, encoding="utf-8")) for p in sorted(glob.glob(os.path.join(GDIR, "*.json")))]


def load():
    return [on_day(g, WK.today_pv()) for g in raw()]


def url_of(g, lang):
    return SITE + L[lang]["base"] + g[lang]["slug"] + "/"


def block_html(b):
    t = b["type"]
    if t == "p":
        return f"<p>{inline(b['text'])}</p>"
    if t == "h2":
        return f'<h2 id="{esc(b.get("id", ""))}">{inline(b["text"])}</h2>' if b.get("id") else f"<h2>{inline(b['text'])}</h2>"
    if t == "h3":
        return f"<h3>{inline(b['text'])}</h3>"
    if t == "callout":
        return '<div class="callout">' + "".join(f"<p>{inline(x)}</p>" for x in b["paras"]) + "</div>"
    if t == "ul":
        return "<ul>" + "".join(f"<li>{inline(x)}</li>" for x in b["items"]) + "</ul>"
    if t == "table":
        head = "".join(f"<th>{esc(c)}</th>" for c in b["cols"])
        rows = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in b["rows"])
        return f'<div style="overflow-x:auto"><table class="tbl"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
    if t == "faq":
        return ('<div class="faq">' + "".join(f"<details><summary>{inline(q['q'])}</summary><p>{inline(q['a'])}</p></details>"
                                            for q in b["items"]) + "</div>")
    raise ValueError(f"unknown block type {t}")


def head(lang, title, desc, url, alt_en, alt_es, jsonld, og_type="article"):
    root = "../" * L[lang]["root_rel"]
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">' + GA4 +
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'<title>{esc(title)} · PV Gays</title><meta name="description" content="{esc(desc)}">'
            f'<link rel="canonical" href="{url}"><link rel="alternate" hreflang="en" href="{alt_en}">'
            f'<link rel="alternate" hreflang="es" href="{alt_es}"><link rel="alternate" hreflang="x-default" href="{alt_en}">'
            f'<link rel="icon" href="{root}favicon.svg" type="image/svg+xml"><meta name="theme-color" content="#0b0a0f">'
            f'<meta property="og:type" content="{og_type}"><meta property="og:site_name" content="PV Gays">'
            f'<meta property="og:locale" content="{L[lang]["locale"]}"><meta property="og:title" content="{esc(title)}">'
            f'<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}">'
            f'<meta property="og:image" content="{SC.url(SITE, lang, title)}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">'
            + "".join(f'<script type="application/ld+json">{json.dumps(j, ensure_ascii=False)}</script>' for j in jsonld)
            + '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link href="https://fonts.googleapis.com/css2?family=Anton&family=Hanken+Grotesk:wght@400;500;600;700&family=Cormorant+Garamond:ital,wght@1,500&display=swap" rel="stylesheet">'
            f"<style>{CSS}</style><style>{SN.CSS}</style></head>")


def topbar(lang, here_en, here_es):
    root = "../" * L[lang]["root_rel"]
    cur = ' aria-current="page"'
    return (f'<header class="topbar"><div class="wrap"><a class="brand" href="{root}{L[lang]["home"]}">PV <span class="g">GAYS</span></a>'
            f'{SN.links(lang, "guides")}'
            f'<nav class="lang" aria-label="Language"><a href="{root}{here_en}" hreflang="en" lang="en"{cur if lang == "en" else ""}>EN</a>'
            f'<a href="{root}{here_es}" hreflang="es" lang="es"{cur if lang == "es" else ""}>ES</a></nav></div></header>')


def footer(lang):
    root = "../" * L[lang]["root_rel"]
    return (f'<footer><div class="wrap">{L[lang]["foot"]} <a href="{root}{L[lang]["home"]}">{L[lang]["back"]}</a> · '
            f'<a href="{root}{L[lang]["base"]}">{L[lang]["all"]}</a> · '
            f'<a href="{root}{"every-week/" if lang == "en" else "es/cada-semana/"}">{"Every week" if lang == "en" else "Cada semana"}</a> · '
            f'<a href="{root}{"submit/" if lang == "en" else "es/enviar/"}">{"Send us your events" if lang == "en" else "Mándanos tus eventos"}</a> · '
            f'<a href="{root}{"privacy/" if lang == "en" else "es/privacidad/"}">{"Privacy" if lang == "en" else "Privacidad"}</a></div></footer>')


def event_desc(blocks, url):
    """What the guide itself says about an event: the table cell, paragraph or list item that links to its listing.
    Search Console flagged the guides' events for a missing description (2026-12-12); this is the page's own text."""
    link = "(" + url + ")"
    plain = lambda t: re.sub(r"\*\*|__", "", LINK.sub(r"\1", t)).strip()
    cell = sentence = row = note = ""
    for b in blocks:
        if b["type"] == "table":
            for r in b.get("rows", []):
                hit = next((c for c in r if isinstance(c, str) and link in c), None)
                if hit and not (cell or row):
                    if len(plain(hit)) >= 40:  # "Rooftop party hosted by Countess Luann: DJ Mascfish and ..."
                        cell = plain(hit)
                    else:  # the cell is only the name: say what the rest of its row says
                        row = plain(hit) + ". " + ". ".join(f"{h}: {plain(c)}" for h, c in zip(b.get("cols", [])[1:], r[1:]) if c)
        elif b["type"] in ("p", "ul", "callout"):
            for t in {"p": [b.get("text", "")], "ul": b.get("items", []), "callout": b.get("paras", [])}[b["type"]]:
                # one paragraph can name several events: take only the sentence that links to this one
                s = next((s for s in re.split(r"(?<=[.!?])\s+(?=[\[A-Z¿¡])", t) if link in s), "")
                if s and b["type"] == "callout":  # a note about buying, not about the event: only when nothing else names it
                    note = note or plain(s)
                elif s:
                    sentence = sentence or plain(s)
                if s:
                    break
    t = cell or sentence or row or note
    if len(t) > 300:
        cut = t[:300].rsplit(". ", 1)[0]
        t = cut + "." if len(cut) > 80 else t[:297].rsplit(" ", 1)[0] + "..."
    return t


def listing(ev):
    """Offers, image and performer from the listing's own markup, when it has them. Eventbrite keeps naming its lowest tier after
    that one sells out, so an event can carry the price that is really on sale ("price" in the guide's events list)."""
    x = EL.extra_guide(ev)
    if ev.get("price") and x.get("offers"):
        x["offers"]["price"] = ev["price"]
    return x


def over_note(g, lang):
    """Hidden until the week is over, then the first thing under the title: people still arrive from Google after New Year's Eve, and what they
    need is tonight's list and the next week to plan for (2027-01-01). The visitor's own clock decides, Vallarta time, a night ends at 5 AM."""
    root, name = "../" * L[lang]["root_rel"], lambda x: f'{x[lang]["h1"]} {x[lang]["h1em"]}'
    after = sorted((x for x in load() if span(x)[0] > span(g)[1]), key=span)
    nxt = f'<a href="{root}{L[lang]["base"]}{after[0][lang]["slug"]}/">{esc(name(after[0]))}</a>' if after else ""
    tonight = f'<a href="{root}{"tonight/" if lang == "en" else "es/esta-noche/"}">{"what&#x27;s on tonight" if lang == "en" else "qué hay esta noche"}</a>'
    say = (f'<b>{esc(name(g))} is over.</b> See {tonight}' + (f', or plan ahead for {nxt}.' if nxt else ".") if lang == "en" else
           f'<b>{esc(name(g))} ya pasó.</b> Mira {tonight}' + (f' o prepárate para {nxt}.' if nxt else "."))
    return (f'<div class="wrap" id="over" data-end="{span(g)[1]}" hidden><div class="callout"><p>{say}</p></div></div>'
            "<script>(function(){var o=document.getElementById('over');if(new Date(Date.now()-5*36e5).toLocaleDateString('en-CA',{timeZone:'America/Mexico_City'})>o.dataset.end)o.hidden=false})()</script>")


def guide_page(g, lang):
    G = g[lang]
    url, alt_en, alt_es = url_of(g, lang), url_of(g, "en"), url_of(g, "es")
    art = {"@context": "https://schema.org", "@type": "Article", "headline": G["title"], "description": G["desc"],
           "inLanguage": lang, "datePublished": g["published"], "dateModified": g["updated"], "url": url,
           "mainEntityOfPage": url, "image": SC.url(SITE, lang, G["title"]),
           "author": {"@type": "Organization", "name": "PV Gays", "url": SITE},
           "publisher": {"@type": "Organization", "name": "PV Gays", "url": SITE, "logo": {"@type": "ImageObject", "url": SITE + "apple-touch-icon.png"}},
           "about": {"@type": "Place", "name": "Puerto Vallarta, Jalisco, Mexico"}}
    ld = [art]
    faq = [b for b in G["blocks"] if b["type"] == "faq"]
    if faq:
        ld.append({"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": lang,
                   "mainEntity": [{"@type": "Question", "name": LINK.sub(r"\1", q["q"]),
                                   "acceptedAnswer": {"@type": "Answer", "text": LINK.sub(r"\1", q["a"])}} for q in faq[0]["items"]]})
    for ev in g.get("events", []):
        ld.append({"@context": "https://schema.org", "@type": "Event", "name": ev["name"], "startDate": ev["start"],
                   **({"endDate": ev["end"]} if ev.get("end") else {}),
                   "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "eventStatus": "https://schema.org/EventScheduled",
                   "location": {"@type": "Place", "name": ev.get("venue") or "Puerto Vallarta",
                                "address": {"@type": "PostalAddress", "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX"}},
                   "url": ev["url"], "organizer": {"@type": "Organization", "name": ev.get("organizer") or ev["name"], "url": ev["url"]},
                   **({"description": d} if (d := event_desc(G["blocks"], ev["url"])) else {}),
                   **listing(ev)})
    meta = f'{L[lang]["published"]} {nice_date(g["published"], lang)}'
    if g["updated"] != g["published"]:
        meta += f' · {L[lang]["updated"]} {nice_date(g["updated"], lang)}'
    srcs = "".join(f'<li><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["label"])}</a> ({L[lang]["read"]} {nice_date(s["read"], lang)})</li>'
                   for s in g["sources"])
    body = (topbar(lang, L["en"]["base"] + g["en"]["slug"] + "/", L["es"]["base"] + g["es"]["slug"] + "/")
            + f'<section class="hero"><div class="wrap"><p class="eyebrow">{esc(G["eyebrow"])}</p>'
              f'<h1>{esc(G["h1"])} <em>{esc(G["h1em"])}</em></h1><p class="lede">{inline(G["lede"])}</p>'
              f'<p class="meta">{meta}</p></div></section>' + over_note(g, lang)
            + "<article>" + "".join(block_html(b) if b["type"] != "faq" else f'<h2>{L[lang]["faq"]}</h2>' + block_html(b) for b in G["blocks"])
            + f'<div class="src"><h3>{L[lang]["sources"]}</h3><ol>{srcs}</ol></div></article>' + footer(lang))
    return head(lang, G["title"], G["desc"], url, alt_en, alt_es, ld) + f"<body>{body}</body></html>"


def index_page(gs, lang):
    url = SITE + L[lang]["base"]
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": L[lang]["index_title"], "url": url, "inLanguage": lang,
           "hasPart": [{"@type": "Article", "headline": g[lang]["title"], "url": url_of(g, lang)} for g in gs]}]
    root = "../" * (L[lang]["root_rel"] - 1)
    cards = "".join(f'<a class="card" href="{g[lang]["slug"]}/"><b>{esc(g[lang]["title"])}</b><span>{esc(g[lang]["desc"])}</span>'
                    f'<small>{L[lang]["updated"]} {nice_date(g["updated"], lang)}</small></a>' for g in gs)
    hdr = topbar(lang, L["en"]["base"], L["es"]["base"]).replace("../" * L[lang]["root_rel"], root)
    body = (hdr + f'<section class="hero"><div class="wrap"><p class="eyebrow">PV Gays</p><h1>{L[lang]["index_h1"]} <em>{L[lang]["index_em"]}</em></h1>'
            f'<p class="lede">{esc(L[lang]["index_lede"])}</p></div></section><div class="wrap"><div class="cards">{cards}</div></div>'
            + footer(lang).replace("../" * L[lang]["root_rel"], root))
    return (head(lang, L[lang]["index_title"], L[lang]["index_lede"], url, SITE + L["en"]["base"], SITE + L["es"]["base"], ld, "website")
            .replace("../" * L[lang]["root_rel"], root) + f"<body>{body}</body></html>")


def strip(lang):
    """Homepage link row under Plan ahead, relative to that language's homepage."""
    gs = load()
    if not gs:
        return ""
    base = L[lang]["base"][len(L[lang]["home"]):]
    label = "Long reads" if lang == "en" else "Para leer con calma"
    links = "".join(f'<a href="{base}{g[lang]["slug"]}/">{esc(g[lang]["h1"])} {esc(g[lang]["h1em"])}</a>' for g in gs)
    return (f'<div class="guide-strip"><span>{label}</span>{links}'
            f'<a class="all" href="{base}">{L[lang]["all"]} \u2192</a></div>')


def span(g):
    """(first day, last day) of the week a guide is about. A party that goes on until 4 AM ends the night before, so New Year's Eve is no
    "big week ahead" on New Year's Day (2027-01-01)."""
    d, dt = g.get("dates") or {}, __import__("datetime")
    last = max(e.get("end") or e["start"] for e in g["events"])
    return (d.get("start") or min(e["start"] for e in g["events"])[:10],
            d.get("end") or (dt.date.fromisoformat(last[:10]) - dt.timedelta(days="00:00" <= last[11:16] < "06:00")).isoformat())


def big_weeks(lang, start):
    """The home page card under Today: every big week that has a guide, soonest first. The page drops one once it is over (app.js)."""
    li = ""
    for g in sorted(load(), key=span):
        a, z = span(g)
        if z < start:
            continue
        d, t = a.split("-"), g[lang]
        mon = L[lang]["months"][int(d[1]) - 1]
        li += (f'<li data-until="{z}"><span class="tm"><b>{int(d[2])}</b><small>{mon}</small></span><div><a class="tt" href="{L[lang]["base"][len(L[lang]["home"]):]}{t["slug"]}/">'
               f'{esc(t["h1"])} {esc(t["h1em"])}</a><span class="tv">{esc(t["teaser"])}</span></div><span class="go" aria-hidden="true">\u2192</span></li>')
    head = "Big weeks ahead" if lang == "en" else "Semanas grandes"
    return f'<div id="bigweeks"><div class="tn"><div class="tn-h"><b>{head}</b></div><ul class="el">{li}</ul></div></div>' if li else ""


def pages():
    """(en_url, es_url, priority) for the sitemap."""
    gs = load()
    out = [(SITE + L["en"]["base"], SITE + L["es"]["base"], "0.7")] if gs else []
    return out + [(url_of(g, "en"), url_of(g, "es"), "0.8") for g in gs]


def write(rel, text):
    p = os.path.join(DOCS, *rel.strip("/").split("/"), "index.html")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(text)
    return p


def build(log=print):
    gs = sorted(load(), key=lambda g: g["updated"], reverse=True)
    if not gs:
        return "guides: none"
    for lang in ("en", "es"):
        for g in gs:
            write(L[lang]["base"] + g[lang]["slug"], guide_page(g, lang))
        write(L[lang]["base"], index_page(gs, lang))
    return f"guides: {len(gs)} in en+es"


def check():
    problems = []
    for lang in ("en", "es"):  # the home page is where people arrive, so a coming week with a guide is linked from it
        home = open(os.path.join(DOCS, *(["es"] if lang == "es" else []), "index.html"), encoding="utf-8").read()
        card = (re.findall(r'<div id="bigweeks">.*?</ul>', home, re.S) or [""])[0]
        for g in load():
            if span(g)[0] > __import__("datetime").date.today().isoformat() and f'{g[lang]["slug"]}/"' not in card:
                problems.append(f"{g['id']} {lang}: not on the home page's Big weeks card")
    for g in load():
        if not g.get("sources"):
            problems.append(f"{g['id']}: no sources")
        for lang in ("en", "es"):
            txt = json.dumps([g[lang], [c.get(lang) for c in g.get("changes", [])]], ensure_ascii=False)
            if "—" in txt:
                problems.append(f"{g['id']} {lang}: em dash")
            for m in re.finditer(r"\b(TBD|TODO|XX|lorem)\b", txt):
                problems.append(f"{g['id']} {lang}: placeholder {m.group(0)}")
            p = os.path.join(DOCS, *(L[lang]["base"] + g[lang]["slug"]).strip("/").split("/"), "index.html")
            page = open(p, encoding="utf-8").read()
            for href in re.findall(r'href="(\.\./[^"#]*)"', page):
                tgt = os.path.normpath(os.path.join(os.path.dirname(p), href))
                if not (os.path.exists(tgt) or os.path.exists(os.path.join(tgt, "index.html"))):
                    problems.append(f"{g['id']} {lang}: dead internal link {href}")
    for n, g in enumerate(raw()):  # a sentence edited in the guide must not quietly switch off the swap that retires it
        for c in g.get("changes", []):
            then = on_day(raw()[n], c["after"])
            for lang in ("en", "es"):
                for old, _ in c.get(lang, []):
                    if quoted(old) not in json.dumps(then[lang], ensure_ascii=False):
                        problems.append(f"{g['id']} {lang}: the change after {c['after']} looks for words that aren't there: {old[:70]}")
    return problems


if __name__ == "__main__":
    print(build())
    if "--check" in sys.argv:
        pr = check()
        print("\n".join(pr) if pr else "guides check: ok")
        sys.exit(1 if pr else 0)
