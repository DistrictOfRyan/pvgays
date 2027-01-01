"""One page per question people type into Google, in English and Spanish (2026-12-24).

Search Console, Dec 11 to 22: the two Spanish guides earned 4 of the site's 5 clicks from 52 of its 524 showings, while the
two home pages earned 1 from 434. A page that answers one question beats the page that answers all of them, so each of these
answers one: tonight, gay bars, drag shows, the gay beach, 2027 dates, gay hotels.

Everything is read back out of the finished docs/index.html and docs/es/index.html (build_site.py has already cleaned,
merged, translated and blocklisted it), so these pages can never disagree with the home page. Only the two hotels the
directory knows by their bar alone come from data/topics_extra.json.

    python topics.py            write the fourteen pages
    python topics.py --check    write them, then fail on a thin page, an em dash, a dead internal link or a blocked venue
"""
import json
import os
import re
import sys
from collections import Counter, OrderedDict
from datetime import date, timedelta
from urllib.parse import quote_plus

import every_week as EW
import guides as G
import happy as HH
import lesbian as LZ
import runs as RN
import site_nav as SN  # the one menu

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "docs")
SITE = G.SITE
esc = G.esc

TOPICS = OrderedDict([
    ("tonight", dict(en="tonight/", es="es/esta-noche/")),
    ("bars", dict(en="gay-bars/", es="es/bares-gay/")),
    ("drag", dict(en="drag-shows/", es="es/shows-drag/")),
    ("beach", dict(en="gay-beach/", es="es/playa-gay/")),
    ("dates", dict(en="gay-events-2027/", es="es/eventos-gay-2027/")),
    ("hotels", dict(en="gay-hotels/", es="es/hoteles-gay/")),
    ("weekly", dict(en="every-week/", es="es/cada-semana/")),
])
DAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "es": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]}
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
          "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]}
W = {
    "en": dict(week="{a} to {b}", tonight="Tonight", pick="Our pick", happy="Happy hours and bar nights", shows="Shows", out="Out and about",
               men="Men only", men_most="Men only most hours", map="Map", site="Website", insta="Instagram", on="This week", src="Source",
               back="Come back for tomorrow", cal="Put our picks in your phone's calendar", ig="Follow @pvgayslife", wa="Send this page to the group chat",
               home="See the whole week", faq="Questions people ask", more="More of gay Puerto Vallarta", lesbian="Lesbian PV",
               built="Listings for {w}, {y}. Updated every Sunday.", nights="{n} on", special="Special this week"),
    "es": dict(week="del {a} al {b}", tonight="Esta noche", pick="Nuestra elección", happy="Happy hours y noches de bar", shows="Shows", out="Para salir",
               men="Solo hombres", men_most="Solo hombres casi todo el día", map="Mapa", site="Sitio web", insta="Instagram", on="Esta semana", src="Fuente",
               back="Vuelve mañana", cal="Pon nuestras elecciones en el calendario de tu cel", ig="Sigue a @pvgayslife", wa="Manda esta página al grupo",
               home="Ver toda la semana", faq="Preguntas frecuentes", more="Más del Puerto Vallarta gay", lesbian="Vallarta lésbico",
               built="Eventos {w} de {y}. Se actualiza cada domingo.", nights="{n} eventos", special="Lo especial de la semana"),
}
CSS = G.CSS + """
main{max-width:860px;margin:0 auto;padding:12px var(--gut) 56px}
main h2{font:400 clamp(30px,4.6vw,44px)/1.02 var(--display);color:var(--cream);text-transform:uppercase;margin:46px 0 6px}
main h2 .d{color:var(--muted)}main h3.g{font:700 13px/1.3 var(--sans);color:var(--muted);margin:22px 0 6px}
main p.k{max-width:62ch;margin:0 0 14px}main p.k a{color:var(--cream);text-decoration-color:var(--pink);text-underline-offset:3px}
.rows{list-style:none}.ev{display:grid;grid-template-columns:92px 1fr;gap:4px 16px;padding:14px 0;border-bottom:1px solid var(--line)}
.ev .t{font:600 14.5px/1.5 var(--sans);color:var(--pink)}.ev b{display:block;font:600 17px/1.35 var(--sans);color:var(--cream)}
.ev b a{text-decoration:none}.ev b a:hover{text-decoration:underline;text-decoration-color:var(--pink)}
.ev .v{display:block;font-size:14.5px;line-height:1.5;color:var(--muted)}.ev .v a{color:var(--muted);text-underline-offset:3px}.ev p{font-size:15.5px;line-height:1.5;margin-top:4px;max-width:60ch}.ev p.hk{font-weight:600;color:var(--cream);line-height:1.4}
.ev.pick{background:var(--surface);border:1px solid var(--line-2);border-radius:14px;padding:16px 18px;margin:10px 0}
.tag{display:inline-block;font:600 12px/1 var(--sans);color:var(--cream);background:var(--line-2);border-radius:999px;padding:6px 10px;margin:0 6px 6px 0}
.pick .tag{background:var(--pink);color:#fff}
.why{display:block;font:700 11px/1.3 var(--sans);letter-spacing:.14em;text-transform:uppercase;color:#ffc36b;margin-bottom:4px}.why.w0{color:var(--muted)}
.first .t span{display:block}.first .why span:not([hidden])~span{display:none}.on i{font-style:normal;color:#ffc36b}
.ev .f{display:block;font:500 15px/1.5 var(--sans);color:var(--ink)}
details.hh{margin:14px 0 0;border:1px solid var(--line);border-radius:14px;padding:4px 18px}details.hh summary{cursor:pointer;color:var(--cream);font-weight:600;padding:12px 0}
.places{display:grid;gap:0}.place{padding:18px 0;border-bottom:1px solid var(--line)}
.place h3{font:600 19px/1.3 var(--sans);color:var(--cream);margin:0 0 2px}.place .kd{font-size:14.5px;color:var(--muted)}
.place p{font-size:16px;line-height:1.55;margin-top:6px;max-width:62ch}.place .hrs{color:var(--ink);font-weight:500}
.place .lk{font-size:14.5px;margin-top:8px;display:flex;flex-wrap:wrap;gap:6px 18px}.place .lk a{color:var(--cream);text-decoration-color:var(--pink);text-underline-offset:3px;padding:6px 0}
.place .on{font-size:14.5px;color:var(--muted);margin-top:6px}.place .on b{color:var(--ink);font-weight:600}.place .on span{margin-right:12px;white-space:normal}
.again{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:22px;margin:48px 0 0}.again h2{margin:0 0 10px;font-size:28px}
.again a{display:block;color:var(--cream);padding:11px 0;border-top:1px solid var(--line);text-decoration-color:var(--pink);text-underline-offset:3px}
.faq{margin-top:10px}[hidden]{display:none!important}
.lang{margin-left:auto}
/* on a phone the answer starts on the first screen: a short header and one swipeable row of links */
@media (max-width:640px){.ev{grid-template-columns:74px 1fr;gap:4px 12px}.ev.pick{padding:14px}.hero{padding:26px 0 18px}.eyebrow{display:none}h1{font-size:clamp(36px,11.2vw,46px);line-height:.95;max-width:none}
.lede{font-size:19px;margin-top:12px}.meta{margin-top:12px}
main h2{margin-top:26px}main h2 .d{display:block;font-size:.62em;margin-top:6px}}
"""
# a night runs to 5am, the same rule app.js uses for the home page. Last two lines: a dated event leaves the 2027 page when it is over, and
# a month leaves with its last one (2026-12-31: on January 2 the page still opened with December)
JS = """(function(){var n=new Date(Date.now()-396e5).toISOString().slice(0,10),s=[].slice.call(document.querySelectorAll('[data-d]'));
if(s.some(function(x){return x.dataset.d===n}))s.forEach(function(x){if(x.dataset.d<n)x.hidden=true;if(x.dataset.d===n&&x.tagName==='SECTION'){var h=x.querySelector('h2');if(h)h.innerHTML='<span class="n"></span> <span class="d">'+h.innerHTML+'</span>',h.firstChild.textContent=document.body.dataset.tonight}});
var m=(Date.now()-216e5-Date.parse(n+'T00:00:00Z'))/6e4,all=function(q,f){[].forEach.call(document.querySelectorAll(q),f)},live='li:not([hidden])';
all('[data-till]',function(x){if(x.dataset.d===n&&+x.dataset.till<m)x.hidden=true});
all('section.first li',function(x){if(!x.querySelector('.t span:not([hidden])'))x.hidden=true});
all('details.hh',function(x){var k=x.querySelectorAll(live).length,y=x.querySelector('summary');if(y)y.textContent=y.textContent.replace(/\\(\\d+\\)/,'('+k+')');if(!k)x.hidden=true});
all('h3.g',function(x){var u=x.nextElementSibling;if(u&&u.tagName==='UL'&&!u.querySelector(live))x.hidden=true});
all('section.first,section[data-d]',function(x){if(x.querySelector('li')&&!x.querySelector(live))x.hidden=true});
[].forEach.call(document.querySelectorAll('.on'),function(p){var v=[].filter.call(p.querySelectorAll('span'),function(x){return !x.hidden}),h=function(y){return v.filter(function(x){return !!x.dataset.hot===y})},k=h(true).concat(h(false)).slice(0,3);v.forEach(function(x){if(k.indexOf(x)<0)x.hidden=true});if(!v.length)p.hidden=true});
[].forEach.call(document.querySelectorAll('ul.rows'),function(u){var a=[].slice.call(u.querySelectorAll('li[data-until]'));if(!a.length)return;a.forEach(function(x){if(x.dataset.until<n)x.hidden=true});
if(a.length===u.children.length&&a.every(function(x){return x.hidden})&&u.parentNode.tagName==='SECTION')u.parentNode.hidden=true})})();"""


def read_home(lang):
    h = open(os.path.join(DOCS, *(["es"] if lang == "es" else []), "index.html"), encoding="utf-8").read()
    out = {}
    for name in ("DATA", "WEEK", "CONFIG"):
        m = re.search(r"\bconst\s+%s\s*=\s*" % name, h)
        out[name] = json.JSONDecoder().raw_decode(h[m.end():])[0]
    return out


def clean(s):
    s = re.sub(r"(?<=[!?])\s*[\u2014\u2013]\s*", ": ", str(s or ""))
    return re.sub(r"\s*[\u2014\u2013]\s*(?=\D)", ", ", s).replace("\u2013", "-").strip()


def till(e, grace):
    """data-d and data-till for the page's script: the minute of its own night a row leaves today's list. A party goes when it ends, anything
    without a posted end `grace` minutes after it began (at 11:30 on a Sunday night the drag page still opened with the brunches, 2026-12-31)."""
    m = re.match(r"(\d\d):(\d\d)$", e.get("start_time") or "")
    if not m:
        return f' data-d="{e["date"]}"'
    s = int(m[1]) * 60 + int(m[2]) + (1440 if int(m[1]) < 6 else 0)
    return f' data-d="{e["date"]}" data-till="{e["till"] if e.get("till") is not None else s + grace}"'


def stay(e):
    """How long after its start a row without a posted end is still worth the walk: a show 45 minutes, as on the home page, a bar three hours,
    a game night or a class an hour and a half. At 8 PM the Tonight page still opened with a 6 PM concert (seen 2027-01-01)."""
    return 45 if e["category"] in ("drag", "cabaret", "music", "arts") else 180 if e["category"] in ("bar", "food") else 90


def hot(e):
    """A night the block on top names: it doesn't run every week, and there is still a seat to be had."""
    return e.get("tier") == 2 and bool(e.get("why")) and not re.search(r"(?i)sold out|agotad", e.get("price") or "")


def late(t):
    return "99" if not t else ("3" if t < "06:00" else "1") + t


def day_label(iso, lang, dow=True):
    d = date.fromisoformat(iso)
    if lang == "en":
        return (DAYS["en"][d.weekday()] + ", " if dow else "") + f'{MONTHS["en"][d.month - 1]} {d.day}'
    return (DAYS["es"][d.weekday()] + " " if dow else "") + f'{d.day} de {MONTHS["es"][d.month - 1]}'


def span_label(a, b, lang):
    A, B = date.fromisoformat(a), date.fromisoformat(b or a)
    ma, mb = MONTHS[lang][A.month - 1][:3], MONTHS[lang][B.month - 1][:3]
    if lang == "en":
        return f"{ma} {A.day}" if A == B else (f"{ma} {A.day} to {B.day}" if A.month == B.month else f"{ma} {A.day} to {mb} {B.day}")
    return f"{A.day} {ma}" if A == B else (f"{A.day} al {B.day} {ma}" if A.month == B.month else f"{A.day} {ma} al {B.day} {mb}")


def maps(name, addr):
    return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{name}, {re.sub(r' *[(].*?[)]', '', addr or '')}, Puerto Vallarta".replace(", ,", ","))


class Page:
    """Everything one language needs, plus the counts both the copy and the checks use."""

    def __init__(self, lang, home, en_home, tr):
        self.lang, self.L, self.tr = lang, W[lang], tr
        self.data, self.week, self.cfg = home["DATA"], home["WEEK"], home["CONFIG"]
        self.en = {r["id"]: r for r in en_home["DATA"]}
        self.byid = {r["id"]: r for r in self.data}
        self.start = self.cfg["week_start"]
        self.days = [(date.fromisoformat(self.start) + timedelta(i)).isoformat() for i in range(7)]
        self.end = self.days[-1]
        a, b = day_label(self.start, lang, False), day_label(self.end, lang, False)
        if self.start[5:7] == self.end[5:7]:  # "December 21 to 27", "del 21 al 27 de diciembre"
            a, b = (str(int(self.start[8:])), b) if lang == "es" else (a, str(int(self.end[8:])))
        self.weekword = self.L["week"].format(a=a, b=b)
        self.rows = sorted((e for e in self.week if e["score"] >= 4 and not e.get("service")), key=lambda e: (e["date"], late(e.get("start_time")), -e["score"]))
        self.men = [x["name"] for x in (LZ.load() or {}).get("men_only", [])]
        self.extra = json.load(open(os.path.join(HERE, "data", "topics_extra.json"), encoding="utf-8"))

    # ---- pieces
    def row(self, e, pick=None):
        pr = LZ.U[self.lang]
        url = (e.get("sources") or [e.get("url") or ""])[0]
        title = clean((pick or {}).get("title") or e["title"])
        line = clean((pick or {}).get("pitch") or e.get("line"))
        venue = f'<a href="{esc(maps(e["venue"], e.get("address")))}" target="_blank" rel="noopener">{esc(e["venue"])}</a>' if e.get("venue") else ""
        area = f' · {esc(clean(e["_area"]))}' if e.get("_area") else ""
        price = f' · {esc(clean(e["price"]))}' if e.get("price") and len(e["price"]) < 40 else ""
        price += f' · {esc(e["lg"])}' if e.get("lg") else ""   # "en inglés" or "in Spanish", where the page's readers may not speak it
        why = clean((pick or {}).get("hook"))   # the headline the slides and the stories have
        return (f'<li class="ev{" pick" if pick else ""}"{till(e, stay(e))}><span class="t">{esc(CLOCK_WORDS.get(e.get("time_label"), self.tr(e.get("time_label"))) if self.lang == "es" else self.tr(e.get("time_label")))}</span><div>'
                + (f'<span class="tag">{self.L["pick"]}</span>' if pick else "")
                + (f'<span class="why w{e.get("tier", 1)}">{esc(e["why"])}</span>' if e.get("why") else "")
                + f'<b><a href="{esc(url)}" target="_blank" rel="noopener">{esc(title)}</a>'
                + (f' <span class="tag" title="{esc(pr["proj_t"])}">{esc(pr["proj"])}</span>' if e.get("projected") else "")
                + f'</b><span class="v">{venue}{area}{price}</span>' + (f'<p class="hk">{esc(why)}</p>' if why else "") + (f"<p>{esc(line)}</p>" if line else "") + "</div></li>")

    def ul(self, rows):
        return f'<ul class="rows">{"".join(rows)}</ul>' if rows else ""

    def specials(self, rows):
        """(the block on top, how many shows it names): what doesn't run every week, once per show with all its dates. On the page of January 4,
        10 of 84 drag and cabaret nights were openings or one-offs and looked like the other 74 (2026-12-31)."""
        runs = OrderedDict()
        for e in rows:
            if hot(e):
                runs.setdefault((clean(e["title"]).lower(), self.norm(e["venue"])), []).append(e)
        out = []
        for es_ in runs.values():
            e, dow = es_[0], lambda x: DAYS[self.lang][date.fromisoformat(x["date"]).weekday()][:3]
            url = (e.get("sources") or [e.get("url") or ""])[0]
            price = f' · {esc(clean(e["price"]))}' if e.get("price") and len(e["price"]) < 40 else ""
            why = "".join(f'<span{till(x, 45)}>{esc(x["why"])}</span>' for x in es_)
            out.append('<li class="ev"><span class="t">' + "".join(f'<span{till(x, 45)}>{esc(dow(x))} {esc(self.clock(x))}</span>' for x in es_)
                       + f'</span><div><span class="why w2">{why}</span><b><a href="{esc(url)}" target="_blank" rel="noopener">{esc(clean(e["title"]))}</a></b>'
                       f'<span class="v">{esc(e["venue"])}{price}</span></div></li>')
        return (f'<section class="first" id="special"><h2>{self.L["special"]}</h2>{self.ul(out)}</section>' if out else ""), len(out)

    def daysec(self, d, inner, n):
        return f'<section data-d="{d}" id="d{d[8:]}"><h2>{esc(day_label(d, self.lang))}</h2>{inner}</section>' if n else ""

    def norm(self, s):
        return HH.norm(re.sub(r"\(.*?\)", "", s or ""))

    def on_here(self, r):
        # exact names only: "Cheeky Lounge" must not pick up the Cheeky Pool Club's parties
        cut = lambda s: re.sub(r"\b(hotel|resort|rooftop)\b", " ", self.norm(s)).split()
        k = cut(r["name"])
        if not k:
            return ""
        seen, out = set(), []
        for e in self.rows:
            t = clean(e["title"])
            if cut(e.get("venue")) != k or (e["category"] == "bar" and HH.IS_HH.search(t)) or (e["date"], t.lower()) in seen:
                continue
            seen.add((e["date"], t.lower()))
            out.append(f'<span{till(e, 180)}{" data-hot=1" if hot(e) else ""}>{esc(DAYS[self.lang][date.fromisoformat(e["date"]).weekday()][:3])} <b>{esc(t)}</b>'
                       + (f' <i>{esc(e["why"])}</i>' if hot(e) else "") + "</span>")
        return f'<p class="on">{self.L["on"]}: {" ".join(out)}</p>' if out else ""  # JS leaves the next three nights

    def place(self, r, on=True, name=None, kind=None):
        nm = name or r["name"]
        kind = kind or self.tr(self.en.get(r["id"], r).get("subcategory"))
        tag = ""
        if any(self.norm(m) == self.norm(r["name"]) for m in self.men):
            tag = f'<span class="tag">{self.L["men_most"] if re.search(r"except|excepto", r.get("when") or "") else self.L["men"]}</span>'
        links = [f'<a href="{esc(maps(nm, r["address"]))}" target="_blank" rel="noopener">{self.L["map"]}</a>'] if r.get("address") else []
        for k, lab in (("website", self.L["site"]), ("instagram", self.L["insta"])):
            if r.get(k):
                links.append(f'<a href="{esc(r[k])}" target="_blank" rel="noopener">{lab}</a>')
        if len(links) < 2 and r.get("sources"):
            links.append(f'<a href="{esc(r["sources"][0])}" target="_blank" rel="noopener">{self.L["src"]}</a>')
        dp = clean(r.get("day_pass"))
        dp = f'<p class="hrs">{"" if re.search(r"(?i)day pass|pase de", dp) else "Day pass: "}{esc(dp)}</p>' if dp else ""
        up = lambda s: s[:1].upper() + s[1:]
        if self.lang == "es":
            kind = re.sub(r"(?i)\bgay-oriented\b", "con enfoque gay", re.sub(r"(?i)\bgay-owned\b", "de dueños gay", kind or ""))
        return (f'<div class="place" id="{esc(r["id"])}"><h3>{esc(nm)}</h3><p class="kd">{tag}{esc(" · ".join(x for x in (clean(kind), clean(r.get("address"))) if x))}</p>'
                + (f'<p class="hrs">{esc(up(clean(r["when"])))}</p>' if r.get("when") else "") + dp
                + f'<p>{esc(clean(r["description"]))}</p>' + (self.on_here(r) if on else "") + f'<div class="lk">{"".join(links)}</div></div>')

    def places(self, rs, **k):
        return f'<div class="places">{"".join(self.place(r, **k) for r in rs)}</div>' if rs else ""

    def ld_events(self, rows, url):
        return [LZ.ld_event(e, url, SITE) for e in rows if not e.get("projected")]

    # ---- the six pages: each returns title, desc, h1, em, lede, body, faq, ld items
    def tonight(self):
        en = self.lang == "en"
        body = ""
        for d in self.days:
            rows = [e for e in self.rows if e["date"] == d]
            picks = {p["id"]: p for p in self.cfg["day_picks"].get(d, [])}
            top = [e for e in self.week if e["id"] in picks and e["date"] == d]
            rest = [e for e in rows if e["id"] not in picks]
            shows = [e for e in rest if e["category"] in ("drag", "cabaret", "music", "arts")]
            hh = [e for e in rest if e["category"] == "bar"]
            out = [e for e in rest if e not in shows and e not in hh]
            top.sort(key=lambda e: (-e.get("tier", 1), late(e.get("start_time"))))  # a special before a regular night
            shows.sort(key=lambda e: -e.get("tier", 1))
            inner = (self.ul([self.row(e, picks[e["id"]]) for e in top])
                     + (f'<h3 class="g">{self.L["shows"]}</h3>' + self.ul([self.row(e) for e in shows]) if shows else "")
                     + (f'<h3 class="g">{self.L["out"]}</h3>' + self.ul([self.row(e) for e in out]) if out else "")
                     + (f'<details class="hh"><summary>{self.L["happy"]} ({len(hh)})</summary>{self.ul([self.row(e) for e in hh])}</details>' if hh else ""))
            body += self.daysec(d, inner, len(top) + len(rest))
        n = len(self.rows)
        busiest = Counter(e["date"] for e in self.rows).most_common(1)[0]
        if en:
            return dict(title="Gay Puerto Vallarta tonight and this weekend",
                        desc=f"What's on tonight and this weekend in gay Puerto Vallarta: drag, cabaret, parties and happy hours, {self.weekword}, with times and places.",
                        h1="Tonight", em="in gay Puerto Vallarta", eyebrow="Tonight and this weekend",
                        lede=f"{n} gay and mostly queer events, {self.weekword}. The page opens on tonight and keeps going to Sunday.", body=body,
                        faq=[("What's the busiest night this week?", f"{day_label(busiest[0], 'en')}, with {busiest[1]} listings."),
                             ("How late does tonight run?", "Until 5am, Puerto Vallarta time. Shows that start after midnight are listed under the night they belong to."),
                             ("Is this every event?", "It's the gay and mostly queer ones. The home page also has the queer-friendly events and the free health and community services.")],
                        ld=self.ld_events([e for e in self.week if e["id"] in {p["id"] for ps in self.cfg["day_picks"].values() for p in ps}], SITE + TOPICS["tonight"]["en"]))
        return dict(title="Qué hacer esta noche en Puerto Vallarta gay",
                    desc=f"Qué hay esta noche y este fin de semana en el Puerto Vallarta gay: drag, cabaret, fiestas y happy hours {self.weekword}, con hora y lugar.",
                    h1="Esta noche", em="en Vallarta gay", eyebrow="Esta noche y este fin",
                    lede=f"{n} eventos gay y de mayoría queer {self.weekword}. La página abre en esta noche y sigue hasta el domingo.", body=body,
                    faq=[("¿Cuál es la noche con más eventos?", f"{day_label(busiest[0], 'es')}, con {busiest[1]} eventos."),
                         ("¿Hasta qué hora cuenta como esta noche?", "Hasta las 5 de la mañana, hora de Puerto Vallarta. Los shows que empiezan después de medianoche aparecen en la noche que les toca."),
                         ("¿Están todos los eventos?", "Aquí están los gay y los de mayoría queer. La página principal también tiene los eventos amigables y los servicios gratuitos de salud y comunidad.")],
                    ld=self.ld_events([e for e in self.week if e["id"] in {p["id"] for ps in self.cfg["day_picks"].values() for p in ps}], SITE + TOPICS["tonight"]["es"]))

    def bars(self):
        en = self.lang == "en"
        rs = [r for r in self.data if r["section"] == "Bars & clubs" and r["score"] >= 4 and r["status"] == "active" and r["kind"] == "venue"
              and "catrina" not in r["name"].lower()]
        fold = lambda s: G.html.unescape(HH._fold(s))
        num = lambda r: int((re.search(r"\b(\d{2,4})", r["address"]) or [0, 9999])[1])
        streets = Counter()
        for r in rs:
            m = re.match(r"\s*([^\d(,#]+)", r["address"])
            r["_st"] = re.sub(r"^(calle|c\.|av\.?|avenida)\s+", "", fold(m.group(1)).strip()) if m else ""
            streets[r["_st"]] += 1
        zr = lambda r: r["area"] == "Zona Romántica"
        body, used = "", set()
        name_of = lambda st: re.match(r"\s*([^\d(,#]+)", next(r["address"] for r in sorted(rs, key=lambda r: -len(r["address"].encode())) if r["_st"] == st)).group(1).strip()
        big = [(s, n) for s, n in streets.most_common() if n >= 3 and s]
        top_name, top_n = name_of(big[0][0]), big[0][1]
        for s, n in big:
            grp = sorted((r for r in rs if r["_st"] == s), key=num)
            used |= {r["id"] for r in grp}
            body += f"<section><h2>{esc(name_of(s))}</h2><p class=\"k\">" + (f"{n} bars, in street-number order." if en else f"{n} bares, en orden de número.") + f"</p>{self.places(grp)}</section>"
        rest = sorted((r for r in rs if r["id"] not in used and zr(r)), key=lambda r: (r["_st"], num(r)))
        far = sorted((r for r in rs if r["id"] not in used and not zr(r)), key=lambda r: r["area"])
        body += f'<section><h2>{"Elsewhere in the Zona Romántica" if en else "En otras calles de la Zona Romántica"}</h2>{self.places(rest)}</section>'
        if far:
            body += f'<section><h2>{"Outside the Zona Romántica" if en else "Fuera de la Zona Romántica"}</h2>{self.places(far)}</section>'
        men = [r["name"] for r in rs if any(self.norm(m) == self.norm(r["name"]) for m in self.men)]
        n = len(rs)
        ld = [{"@type": "BarOrPub", "name": r["name"], "address": {"@type": "PostalAddress", "streetAddress": r["address"], "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX"},
               **({"url": r["website"]} if r.get("website") else {}), **({"sameAs": r["instagram"]} if r.get("instagram") else {})} for r in rs if zr(r)]
        onst = ", ".join(r["name"] for r in sorted((r for r in rs if r["_st"] == big[0][0]), key=num))
        les = SITE + ("lesbian/" if en else "es/lesbianas/")
        if en:
            return dict(title=f"Gay bars in Puerto Vallarta: all {n}, street by street",
                        desc=f"{n} gay and mostly queer bars and clubs in Puerto Vallarta, grouped by street, with hours, maps and what's on at each one this week.",
                        h1="Gay bars", em="in Puerto Vallarta", eyebrow=f"{n} bars and clubs",
                        lede=f"{n} gay and mostly queer bars, grouped by street so you can walk them. {top_n} are on {top_name} alone.", body=body,
                        faq=[(f"Which gay bars are on {top_name}?", onst + "."), ("Are any of the gay bars men only?", f"Yes, by their own rules or listings: {', '.join(men)}. Check each one's hours, because some open to everyone for part of the day."),
                             ("Is there a lesbian bar?", f"We keep a [separate page for women]({les}) with the bars, groups and nights that are for them.")], ld=ld)
        return dict(title=f"Bares gay en Puerto Vallarta: los {n}, calle por calle",
                    desc=f"{n} bares y antros gay o de mayoría queer en Puerto Vallarta, por calle, con horarios, mapa y lo que hay en cada uno esta semana.",
                    h1="Bares gay", em="en Puerto Vallarta", eyebrow=f"{n} bares y antros",
                    lede=f"{n} bares y antros gay o de mayoría queer, ordenados por calle para recorrerlos a pie. Solo en {top_name} hay {top_n}.", body=body,
                    faq=[(f"¿Qué bares gay hay en {top_name}?", onst + "."), ("¿Hay bares gay solo para hombres?", f"Sí, según sus propias reglas o anuncios: {', '.join(men)}. Revisa el horario de cada uno, porque algunos abren para todo el público parte del día."),
                         ("¿Hay un bar para lesbianas?", f"Tenemos una [página aparte para mujeres]({les}) con los bares, grupos y noches para ellas.")], ld=ld)

    def drag(self):
        en = self.lang == "en"
        # every score here, so the counts match the home page's "45 drag shows, 38 cabaret and tribute nights"
        shows = sorted((e for e in self.week if not e.get("service")), key=lambda e: (e["date"], late(e.get("start_time"))))
        dr = [e for e in shows if e["category"] == "drag"]
        cab = [e for e in shows if e["category"] == "cabaret"]
        body, ns = self.specials([e for e in shows if e["category"] in ("drag", "cabaret")])
        for d in self.days:
            a, b = [e for e in dr if e["date"] == d], [e for e in cab if e["date"] == d]
            body += self.daysec(d, self.ul([self.row(e) for e in a]) + (f'<h3 class="g">{"Cabaret and tributes" if en else "Cabaret y tributos"}</h3>' + self.ul([self.row(e) for e in b]) if b else ""), len(a) + len(b))
        venues = Counter()
        for v in {(self.norm(e["venue"]), e["date"]) for e in dr}:
            venues[v[0]] += 1
        label = {self.norm(e["venue"]): e["venue"] for e in dr}
        every = sorted(label[v] for v, n in venues.items() if n == 7)
        many = [f"{label[v]} ({n})" for v, n in sorted(venues.items(), key=lambda x: (-x[1], label[x[0]]))[:5]]  # ties by name, so two builds agree
        listed = lambda names, word: names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"
        keys = set(venues) | {self.norm(e["venue"]) for e in cab}
        stages = [r for r in self.data if r["status"] == "active" and r["kind"] == "venue" and r["score"] >= 4 and self.norm(r["name"]) in keys and self.norm(r["name"])]
        stages.sort(key=lambda r: -venues.get(self.norm(r["name"]), 0))
        body += f'<section><h2>{"The stages" if en else "Los escenarios"}</h2>{self.places(stages, on=False)}</section>'
        per = Counter(e["date"] for e in dr)
        bd, bn = per.most_common(1)[0]
        url = SITE + TOPICS["drag"][self.lang]
        if en:
            return dict(title="Drag shows in Puerto Vallarta this week",
                        desc=f"Every drag show in Puerto Vallarta, {self.weekword}: {len(dr)} drag shows and {len(cab)} cabaret nights, with times, venues and links.",
                        h1="Drag shows", em="in Puerto Vallarta", eyebrow="This week, night by night",
                        lede=f"{len(dr)} drag shows and {len(cab)} cabaret and tribute nights, {self.weekword}. " + (f"Openings, last nights and one-offs come first: {ns} this week." if ns
                             else f"{day_label(bd, 'en')} has the most drag, with {bn}."), body=body,
                        faq=[("Where is there drag every night?", (f"This week, {listed(every, 'and')} {'has' if len(every) == 1 else 'have'} drag all seven nights." if every else "No single venue has drag all seven nights this week.") + f" Nights with drag this week: {', '.join(many)}."),
                             ("Do I need a ticket?", "For the theaters, usually yes, and each show links to its own page. Bar shows mostly run on drinks. Bring small bills for tips either way.")], ld=self.ld_events(dr, url))
        return dict(title="Shows drag en Puerto Vallarta esta semana",
                    desc=f"Todos los shows drag en Puerto Vallarta {self.weekword}: {len(dr)} shows drag y {len(cab)} noches de cabaret, con hora, lugar y enlace.",
                    h1="Shows drag", em="en Puerto Vallarta", eyebrow="Esta semana, noche por noche",
                    lede=f"{len(dr)} shows drag y {len(cab)} noches de cabaret y tributos {self.weekword}. " + (f"Primero van los estrenos, las últimas noches y lo de una sola vez: {ns} esta semana." if ns
                         else f"El día con más drag es el {day_label(bd, 'es').lower()}, con {bn}."), body=body,
                    faq=[("¿Dónde hay drag todas las noches?", (f"Esta semana, {listed(every, 'y')} {'tiene' if len(every) == 1 else 'tienen'} drag las siete noches." if every else "Ningún lugar tiene drag las siete noches esta semana.") + f" Noches con drag esta semana: {', '.join(many)}."),
                         ("¿Hay que comprar boleto?", "En los teatros casi siempre, y cada show enlaza a su propia página. En los bares normalmente basta con consumir. En los dos casos, lleva billetes chicos para la propina.")], ld=self.ld_events(dr, url))

    def beach(self):
        en = self.lang == "en"
        rs = [r for r in self.data if r["section"] == "Beaches & pool parties" and r["score"] >= 3 and r["status"] == "active" and r["kind"] in ("venue", "business")]
        strip = [r for r in rs if re.search(r"los muertos gay stretch", self.en[r["id"]]["name"], re.I)]
        clubs = [r for r in rs if r not in strip and re.search(r"beach", self.en[r["id"]]["subcategory"] + self.en[r["id"]]["name"], re.I) and "eden" not in r["name"].lower()]
        pools = [r for r in rs if r not in strip and r not in clubs]
        wk = [e for e in self.rows if e["category"] == "pool"]
        ahead = sorted((r for r in self.data if r["section"] == "Beaches & pool parties" and r.get("date_start") and (r.get("date_end") or r["date_start"]) > self.end), key=lambda r: r["date_start"])
        body = (notice("beach", self.lang) + f'<section><h2>{"Where it is" if en else "Dónde queda"}</h2>{self.places(strip, on=False)}</section>'
                f'<section><h2>{"Beach clubs on or near it" if en else "Clubes de playa ahí o cerca"}</h2>{self.places(clubs)}</section>'
                f'<section><h2>{"Gay pools" if en else "Albercas gay"}</h2>{self.places(pools)}</section>')
        if wk:
            body += f'<section><h2>{"Pool and beach parties this week" if en else "Fiestas de alberca y playa esta semana"}</h2></section>'
            for d in self.days:
                a = [e for e in wk if e["date"] == d]
                if a:
                    body += f'<section data-d="{d}"><h3 class="g">{esc(day_label(d, self.lang))}</h3>{self.ul([self.row(e) for e in a])}</section>'
        if ahead:
            body += f'<section><h2>{"Coming up" if en else "Lo que viene"}</h2>{self.ul([self.dated(r) for r in ahead])}</section>'
        passes = ", ".join(r["name"] for r in clubs + pools if r.get("day_pass"))
        ld = [{"@type": "TouristAttraction", "name": r["name"], "address": {"@type": "PostalAddress", "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX", **({"streetAddress": r["address"]} if r.get("address") else {})}} for r in strip + clubs]
        if en:
            return dict(title="The gay beach in Puerto Vallarta: where it is, and the clubs",
                        desc="Puerto Vallarta's gay beach is the south end of Playa Los Muertos, from Blue Chairs to Mantamar. Beach clubs, day passes and this week's pool parties.",
                        h1="The gay beach", em="in Puerto Vallarta", eyebrow="Playa Los Muertos",
                        lede="It's the south end of Playa Los Muertos, from Blue Chairs down to Mantamar. The sand is public and free; the chairs and pools are what you pay for.", body=body,
                        faq=[("Where is the gay beach in Puerto Vallarta?", "On Playa Los Muertos in the Zona Romántica, along the stretch from Blue Chairs south to the Green Chairs (Ritmos) and Mantamar."),
                             ("Is it free?", "Yes. It's a public beach. Beach clubs charge for chairs, pools or a minimum spend."), ("Which ones sell a day pass?", f"The ones with a pass we could confirm are {passes}.")], ld=ld)
        return dict(title="La playa gay de Puerto Vallarta: dónde queda y sus clubes",
                    desc="La playa gay de Puerto Vallarta es el lado sur de Playa Los Muertos, de Blue Chairs a Mantamar. Clubes de playa, day passes y pool parties de la semana.",
                    h1="La playa gay", em="de Puerto Vallarta", eyebrow="Playa Los Muertos",
                    lede="Es el lado sur de Playa Los Muertos, de Blue Chairs a Mantamar. La arena es pública y gratis; lo que se paga son los camastros y las albercas.", body=body,
                    faq=[("¿Cuál es la playa gay de Puerto Vallarta?", "Playa Los Muertos, en la Zona Romántica, en el tramo que va de Blue Chairs hacia el sur hasta las sillas verdes (Ritmos) y Mantamar."),
                         ("¿Es gratis?", "Sí. Es una playa pública. Los clubes de playa cobran camastro, alberca o consumo mínimo."), ("¿Cuáles venden day pass?", f"Los que tienen un pase que pudimos confirmar son {passes}.")], ld=ld)

    def dated(self, r):
        url = r.get("website") or (r.get("sources") or [""])[0]
        w = clean(r.get("when"))
        if r.get("price") and len(r["price"]) <= 60 and re.search(r"\d|^free$|^gratis$", r["price"], re.I):
            w = f'{w.rstrip(".")} \u00b7 {clean(r["price"])}' if w else clean(r["price"])
        return (f'<li class="ev" id="{esc(r["id"])}" data-until="{esc(r.get("date_end") or r["date_start"])}"><span class="t">{esc(span_label(r["date_start"], r.get("date_end"), self.lang))}</span><div><b><a href="{esc(url)}" target="_blank" rel="noopener">{esc(clean(r["name"]))}</a></b>'
                + (f'<span class="v">{esc(w)}</span>' if w else "") + f'<p>{esc(clean(r["description"]))}</p></div></li>')

    def city_dates(self):
        """The city's biggest dates of the year (data/city_dates_2027.json): not LGBTQ+ events, but the days that fill the town."""
        en, li = self.lang == "en", ""
        for r in json.load(open(os.path.join(HERE, "data", "city_dates_2027.json"), encoding="utf-8")):
            if r["end"] < self.start:
                continue
            t = r[self.lang]
            li += (f'<li class="ev" data-until="{esc(r["end"])}"><span class="t">{esc(t.get("label") or span_label(r["start"], r["end"], self.lang))}</span><div><b><a href="{esc(r["source"])}" target="_blank" '
                   f'rel="noopener">{esc(t["name"])}</a></b><p>{esc(t["text"])}</p></div></li>')
        if not li:
            return ""
        head, lede = (("The city's biggest dates", "These aren't LGBTQ+ events. They're the days the whole town is out, so they change how busy, loud or closed off your trip will be.") if en else
                      ("Las fechas más grandes de la ciudad", "No son eventos LGBTQ+. Son los días en que sale toda la ciudad, y cambian qué tan llena, ruidosa o cerrada la vas a encontrar."))
        return f'<section id="city"><h2>{head}</h2><p class="k">{lede}</p><ul class="rows">{li}</ul></section>'

    def dates(self):
        en = self.lang == "en"
        rs = sorted((r for r in self.data if r.get("date_start") and (r.get("date_end") or r["date_start"]) >= self.start and not r.get("just_past")
                     and r["status"] == "active" and r["score"] >= 4), key=lambda r: (r["date_start"], r.get("date_end") or ""))
        pride = self.byid.get("vallarta-pride-2027") or next(r for r in rs if self.en[r["id"]]["name"] == "Vallarta Pride 2027")
        bear = next(r for r in rs if self.en[r["id"]]["name"].startswith("BeefDip Bear Week"))
        firm = lambda r: not re.search(r"provisional|not confirmed|has not|unconfirmed|typically|tentative|^listed for", (self.en[r["id"]].get("when") or "") + self.en[r["id"]]["description"], re.I)
        guide = {g["en"]["slug"]: g for g in G.load()}
        bg, pg = (next((G.url_of(g, self.lang) for s, g in guide.items() if k in s), "") for k in ("bear", "pride"))
        more = (("The [Vallarta Pride 2027 guide]({0}) has what's confirmed so far and how last year's week went." if en else "La [guía de Vallarta Pride 2027]({0}) dice qué está confirmado y cómo fue la semana del año pasado.").format(pg) if pg else "")
        body = (f'<section><h2>Pride 2027</h2><div class="callout"><p>{esc(clean(pride["when"]))}</p><p>{esc(clean(pride["description"]))}</p>'
                + (f"<p>{G.inline(more)}</p>" if more else "") + "</div></section>")
        months = OrderedDict()
        for r in rs:
            months.setdefault(max(r["date_start"], self.start)[:7], []).append(r)
        for ym, g in months.items():
            y, m = ym.split("-")
            body += f'<section><h2>{MONTHS[self.lang][int(m) - 1]} {y}</h2>{self.ul([self.dated(r) for r in g])}</section>'
        body += self.city_dates()
        n27 = sum(1 for r in rs if (r.get("date_end") or r["date_start"]) >= "2027-01-01")
        ld = [{"@type": "Event", "name": clean(self.en[r["id"]]["name"] if en else r["name"]), "startDate": r["date_start"], "endDate": r.get("date_end") or r["date_start"],
               "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "description": clean(r["description"])[:300],
               "location": {"@type": "Place", "name": "Puerto Vallarta", "address": {"@type": "PostalAddress", "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX"}},
               "url": r.get("website") or (r.get("sources") or [SITE])[0]} for r in rs if firm(r)]
        bw = span_label(bear["date_start"], bear["date_end"], self.lang)
        if en:
            return dict(title="Gay events in Puerto Vallarta 2027: Pride, Bear Week, dates",
                        desc=f"{n27} gay events in Puerto Vallarta with 2027 dates: Vallarta Pride, Bear Week, New Year's, circuit weekends and cruises, month by month.",
                        h1="Gay events", em="2027", eyebrow="The year ahead",
                        lede=f"{n27} events with 2027 dates, month by month. When two sources disagree on a date, we say so.", body=body,
                        faq=[("When is Vallarta Pride 2027?", clean(pride["when"]) + (f" The [Pride guide]({pg}) has the plan so far." if pg else "")), ("When is Bear Week 2027?", f"{bw}, 2027, for BeefDip, the main event." + (f" The [Bear Week guide]({bg}) has the parties and passes." if bg else ""))], ld=ld)
        return dict(title="Eventos gay en Puerto Vallarta 2027: Pride, osos y fechas",
                    desc=f"{n27} eventos gay en Puerto Vallarta con fecha en 2027: Vallarta Pride, semana de osos, Año Nuevo, circuit y cruceros, mes por mes.",
                    h1="Eventos gay", em="2027", eyebrow="El año, mes por mes",
                    lede=f"{n27} eventos con fecha en 2027, mes por mes. Cuando dos fuentes no coinciden en la fecha, lo decimos.", body=body,
                    faq=[("¿Cuándo es Vallarta Pride 2027?", clean(pride["when"]) + (f" La [guía de Pride]({pg}) trae el plan hasta ahora." if pg else "")), ("¿Cuándo es la semana de osos 2027?", f"Del {bw} de 2027 es BeefDip, el evento principal." + (f" La [guía de la semana de osos]({bg}) trae las fiestas y los pases." if bg else ""))], ld=ld)

    def hotels(self):
        en = self.lang == "en"
        lodging = re.compile(r"hotel|guesthouse|bed and breakfast|villa|condo-rental|gay resort", re.I)
        act = [r for r in self.data if r["status"] == "active" and r["kind"] in ("venue", "business")]
        sub = lambda r: self.en[r["id"]]["subcategory"]
        ren = self.extra["rename"]
        core = [r for r in act if r["score"] >= 4 and lodging.search(sub(r)) and r["section"] in ("Stays & day passes", "Beaches & pool parties") and "day pass" not in sub(r)]
        core += [r for r in act if r["id"] in ren]
        extra = [dict(id=x["id"], name=x["name"], address=x["address"], website=x["website"], when="", description=x[self.lang], kind=x["kind_" + self.lang], sources=[]) for x in self.extra["stays"]]
        friendly = [r for r in act if r["score"] == 3 and r["section"] == "Stays & day passes" and lodging.search(sub(r)) and r["area"] in ("Zona Romántica", "Amapas & Conchas Chinas")]
        men = [r for r in core if re.search("men-only", sub(r), re.I)]
        women = [r for r in core if re.search("women|lesbian", sub(r), re.I)]
        near = [r for r in core if r not in men + women and r["area"] in ("Zona Romántica", "Amapas & Conchas Chinas")]
        away = [r for r in core if r not in men + women + near]
        P = lambda rs: "".join(self.place(r, on=False, name=ren.get(r["id"], {}).get("name"), kind=ren.get(r["id"], {}).get("kind_" + self.lang)) for r in rs)
        X = "".join(self.place(x, on=False, kind=x["kind"]) for x in extra)
        sec = lambda h, inner: f'<section><h2>{h}</h2><div class="places">{inner}</div></section>' if inner else ""
        body = (sec("In and around the Zona Romántica" if en else "En la Zona Romántica y alrededores", X + P(near))
                + sec("Men only" if en else "Solo hombres", P(men)) + sec("For women, or run by them" if en else "Para mujeres o de mujeres", P(women))
                + sec("Farther out" if en else "Más lejos", P(away)) + sec("Gay-friendly, same neighborhood" if en else "Amigables, en la misma zona", P(friendly)))
        n = len(core) + len(extra)
        allr = [r for r in extra + core]
        ld = [{"@type": "LodgingBusiness", "name": ren.get(r["id"], {}).get("name") or r["name"], "address": {"@type": "PostalAddress", "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX", **({"streetAddress": r["address"]} if r.get("address") else {})},
               **({"url": r["website"]} if r.get("website") else {})} for r in allr if r not in away]
        names = lambda rs: ", ".join(r["name"] for r in rs)
        if en:
            return dict(title=f"Gay hotels in Puerto Vallarta: {n} places to stay",
                        desc=f"{n} gay-owned, gay-oriented and LGBTQ+ places to stay in Puerto Vallarta, including men-only and lesbian-owned, with addresses and links.",
                        h1="Gay hotels", em="in Puerto Vallarta", eyebrow=f"{n} places to stay",
                        lede=f"{n} hotels, guesthouses and rentals that are gay-owned, gay-oriented or made for LGBTQ+ guests. Prices change daily, so each one links to its own page.", body=body,
                        faq=[("Is there a men-only hotel?", f"{names(men)}." if men else "Not that we could confirm."), ("Are there places run by or for women?", f"{names(women)}." if women else "Not that we could confirm."),
                             ("Which neighborhood should I stay in?", "The Zona Romántica. Most of the gay bars and the gay beach are there, so you can walk to both.")], ld=ld)
        return dict(title=f"Hoteles gay en Puerto Vallarta: {n} opciones",
                    desc=f"{n} hoteles, casas de huéspedes y rentas gay o LGBTQ+ en Puerto Vallarta, incluidos los de solo hombres y los de mujeres, con dirección y enlace.",
                    h1="Hoteles gay", em="en Puerto Vallarta", eyebrow=f"{n} opciones",
                    lede=f"{n} hoteles, casas de huéspedes y rentas de dueños gay, con enfoque gay o hechos para huéspedes LGBTQ+. Los precios cambian a diario, así que cada uno enlaza a su propia página.", body=body,
                    faq=[("¿Hay un hotel solo para hombres?", f"{names(men)}." if men else "Ninguno que pudiéramos confirmar."), ("¿Hay lugares para mujeres o de mujeres?", f"{names(women)}." if women else "Ninguno que pudiéramos confirmar."),
                         ("¿En qué zona conviene quedarse?", "En la Zona Romántica. Ahí están la mayoría de los bares gay y la playa gay, y llegas caminando.")], ld=ld)

    # ---- every week
    def blurb(self, venue):
        """The first sentence of the venue's own entry in the directory."""
        k = self.norm(venue)
        hit = next((r for r in self.data if self.norm(r["name"]) == k and r.get("description")), None) or next(
            (r for r in self.data if r.get("description") and len(k) >= 6 and self.norm(r["name"]).startswith(k + " ")), None)
        text = clean(hit["description"]) if hit else ""
        first = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", text)[0]
        return first if len(first) <= 170 else ""

    def weekly_rows(self, keep=True):
        """(almost every night, {weekday: its own nights}, theatre runs still on after this week, weeks looked at, weeks needed).
        keep=False leaves the history file as it is."""
        raw = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
        hist, home, R, says = (EW.record if keep else EW.with_week)(self.start, raw), {e["id"]: e for e in self.week}, RN.Runs(), EW.facts(self.lang)
        got, n, need = EW.nights(hist, self.start, raw)
        most, own = EW.split([e for e in got if e["id"] in home], hist, self.start, lambda e: bool(R.dates(e["title"], e["venue"], e["date"])))

        def full(e):
            h = home[e["id"]]
            who, cost, arrive, name, line = says.get(EW.name_key(e["title"], e["venue"]), ("",) * 5)
            price = clean(h["price"]) if h.get("price") and len(h["price"]) < 40 else ""
            return dict(h, title=name or h["title"], line=line or h.get("line"), days=e["days"], who=who, cost=cost or price, arrive=arrive,
                        facts=[x for x in (who, cost or price, arrive) if x], _area=h.get("neighborhood"))
        shows, byid = OrderedDict(), {r["id"]: r for r in raw}
        for e in self.rows:
            r = byid.get(e["id"])
            m = r and R.moment(r["title"], r["venue"], r["date"])
            if m and m["left"] >= 2:
                k = (e["venue"], m["first"], m["last"], m["n"])  # the run itself: sources spell one show two ways
                x = shows.setdefault(k, dict(e, nights=[], facts=[]))
                x["nights"].append((date.fromisoformat(e["date"]).weekday(), e["time_label"]))
                x["why"] = RN.tag(m, self.lang)
        return [full(e) for e in most], {d: [full(e) for e in v] for d, v in own.items()}, list(shows.values()), n, need

    def clock(self, e):
        return CLOCK_WORDS.get(e.get("time_label"), self.tr(e.get("time_label"))) if self.lang == "es" else self.tr(e.get("time_label"))

    def night(self, e, t=None, label="", where=None):
        """One regular night: when, what, where, then what the venue itself says about who goes, the cost and when to show up."""
        url = (e.get("sources") or [e.get("url") or ""])[0]
        spot = f'<a href="{esc(maps(e["venue"], e.get("address")))}" target="_blank" rel="noopener">{esc(e["venue"])}</a>'
        area = f' · {esc(clean(e["_area"]))}' if e.get("_area") else ""
        line = clean(e.get("line")) or ("" if e["facts"] else self.blurb(e["venue"]))
        return (f'<li class="ev"><span class="t">{esc(t or self.clock(e))}</span><div>' + (f'<span class="why">{esc(label)}</span>' if label else "")
                + f'<b><a href="{esc(url)}" target="_blank" rel="noopener">{esc(clean(e["title"]))}</a></b><span class="v">{where or ""}{spot}{area}</span>'
                + (f'<span class="f">{esc(" · ".join(e["facts"]))}</span>' if e["facts"] else "") + (f"<p>{esc(line)}</p>" if line else "") + "</div></li>")

    def show(self, e):
        """A theatre run: its weekdays on the left, then the hour (one for each day when they differ), the stage and the price."""
        short = [EW.DAYS[self.lang][d][:3].capitalize() for d, _ in e["nights"]]
        hours = [CLOCK_WORDS.get(t, t) if self.lang == "es" else t for _, t in e["nights"]]
        when = hours[0] if len(set(hours)) == 1 else ", ".join(f"{d} {h}" for d, h in zip(short, hours))
        price = clean(e["price"]) if e.get("price") and len(e["price"]) < 40 else ""
        if re.match(r"sold out|agotado", price, re.I):  # one night of a run, not the run
            price = "Sold out this week" if self.lang == "en" else "Agotado esta semana"
        return self.night(dict(e, facts=[price] if price else []), t=", ".join(dict.fromkeys(short)), label=e["why"], where=f"{esc(when)} · ")

    def getting_there(self):
        G_ = json.load(open(os.path.join(HERE, "data", "getting_there.json"), encoding="utf-8"))
        items = "".join(f'<li class="ev"><span class="t">{esc(x[self.lang]["h"])}</span><div><p>{esc(x[self.lang]["p"])}</p><span class="v">'
                        + " · ".join(f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(name)}</a>' for name, u in x["sources"])
                        + "</span></div></li>" for x in G_["facts"])
        when = day_label(G_["checked"], self.lang, False)
        head = "Getting there and home" if self.lang == "en" else "Cómo llegar y volver"
        note = f"Checked {when}. Ask before you ride: prices and rules change." if self.lang == "en" else f"Revisado el {when}. Pregunta antes de subirte: precios y reglas cambian."
        return f'<section id="getting-there"><h2>{head}</h2><p class="k">{note}</p><ul class="rows">{items}</ul></section>'

    def weekly(self):
        en = self.lang == "en"
        most, own, shows, n, need = self.weekly_rows()
        one = sum(map(len, own.values()))
        sec = lambda i, h, k, items: f'<section id="{i}"><h2>{esc(h)}</h2>' + (f'<p class="k">{esc(k)}</p>' if k else "") + self.ul(items) + "</section>" if items else ""
        body = sec("most-nights", "Almost every night" if en else "Casi todas las noches",
                   "On most nights of the week, so you only have to read them once." if en else "Las hay casi todas las noches, así que solo hay que leerlas una vez.",
                   [self.night(e, label=EW.day_words(e["days"], self.lang, e["start_time"] >= "17:00" or e["start_time"] < "05:00")) for e in most])
        for i in range(7):
            name = DAYS[self.lang][i]
            day = sorted(own[i], key=lambda e: late(e.get("start_time")))
            body += sec(DAYS["en"][i].lower(), f"{name}s" if en else (name if name.endswith("s") else name + "s"), "", [self.night(e) for e in day])
        body += sec("on-stage", "On stage for a while" if en else "En cartelera", "Theatre shows run for weeks, then end. Each of these plays at least twice more after the date shown this week."
                    if en else "Los shows de teatro duran semanas y luego terminan. A cada uno de estos le quedan al menos dos fechas más después de esta semana.",
                    [self.show(e) for e in sorted(shows, key=lambda e: (e["nights"][0][0], late(e["start_time"])))])
        body += self.getting_there()
        how = (f"at least {need} of the last {n} weeks" if need < n else f"each of the last {n} weeks")
        como = (f"en al menos {need} de las últimas {n} semanas" if need < n else f"en cada una de las últimas {n} semanas")
        ld = self.ld_events(most + [e for d in range(7) for e in own[d]], SITE + TOPICS["weekly"][self.lang])
        if en:
            return dict(title="Gay Puerto Vallarta every week: the regular nights",
                        desc="Which night is for what in gay Puerto Vallarta: the bar nights, drag shows and pool parties that run every week, by weekday, with time and price.",
                        h1="Every week", em="in gay Puerto Vallarta", eyebrow="The regular nights",
                        lede=f"New here? Which night is for what. First the {len(most)} things that are on almost every night, then the {one} that belong to a day.", body=body,
                        faq=[("How do you know these happen every week?", f"Each was listed at the same venue on the same weekday {how}, and is on this week. A venue can still change a night, so check its own page before you go."),
                             ("Where are the one-off shows and parties?", "On the home page. This page leaves them out on purpose."),
                             ("Which neighborhood are most of these in?", "Each row names its area. Start with the Zona Romántica if you want to walk between them.")], ld=ld)
        return dict(title="Vallarta gay cada semana: las noches fijas",
                    desc="Qué noche es para qué en Vallarta gay: noches de bar, shows drag y fiestas de alberca que se repiten cada semana, por día, con hora y precio.",
                    h1="Cada semana", em="en Vallarta gay", eyebrow="Las noches fijas",
                    lede=f"¿Primera vez aquí? Qué noche es para qué. Primero las {len(most)} cosas que hay casi todas las noches, y luego las {one} que son de un día.", body=body,
                    faq=[("¿Cómo saben que son cada semana?", f"Cada una apareció en el mismo lugar y el mismo día {como}, y la hay esta semana. Un lugar puede cambiar su noche, así que revisa su página antes de ir."),
                         ("¿Dónde están los shows y fiestas de una sola vez?", "En la página principal. Aquí los dejamos fuera a propósito."),
                         ("¿En qué zona están?", "Cada renglón dice su zona. Empieza por la Zona Romántica si quieres ir caminando de uno a otro.")], ld=ld)

    # ---- the frame
    def html(self, key, p):
        lang, L = self.lang, self.L
        T = TOPICS[key]
        url, alt_en, alt_es = SITE + T[lang], SITE + T["en"], SITE + T["es"]
        cur = ' aria-current="page"'
        home = "/" if lang == "en" else "/es/"
        ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": p["title"], "url": url, "inLanguage": lang, "description": p["desc"], "dateModified": self.cfg["today"],
               "isPartOf": {"@type": "WebSite", "name": "PV Gays", "url": SITE}, "about": {"@type": "Place", "name": "Puerto Vallarta, Jalisco, Mexico"},
               "mainEntity": {"@type": "ItemList", "numberOfItems": len(p["ld"]), "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": x} for i, x in enumerate(p["ld"])]}},
              {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": lang, "mainEntity": [
                  {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": G.LINK.sub(r"\1", a)}} for q, a in p["faq"]]}]
        ld = json.loads(json.dumps(ld).replace("\\u2014", ", ").replace("\\u2013", "-"))
        faq = "".join(f"<details><summary>{esc(q)}</summary><p>{G.inline(a)}</p></details>" for q, a in p["faq"])
        feed = SITE.replace("https://", "webcal://") + ("picks.ics" if lang == "en" else "es/picks.ics")
        again = (f'<div class="again"><h2>{L["back"]}</h2><a href="{feed}">{L["cal"]}</a><a href="https://wa.me/?text={quote_plus(p["title"] + " " + url)}" target="_blank" rel="noopener">{L["wa"]}</a>'
                 f'<a href="https://www.instagram.com/pvgayslife/" target="_blank" rel="noopener">{L["ig"]}</a><a href="{home}#week">{L["home"]}</a></div>')
        css_head = G.head(lang, p["title"], p["desc"], url, alt_en, alt_es, ld, "website")
        css_head = css_head.replace("../" * G.L[lang]["root_rel"], "/").replace(f"<style>{G.CSS}</style>", f"<style>{CSS}</style>")
        return (css_head + f'<body data-tonight="{L["tonight"]}"><header class="topbar"><div class="wrap"><a class="brand" href="{home}">PV <span class="g">GAYS</span></a>'
                f'{SN.links(lang, SN.TOPIC[key])}<nav class="lang" aria-label="Language"><a href="/{T["en"]}" hreflang="en" lang="en"{cur if lang == "en" else ""}>EN</a>'
                f'<a href="/{T["es"]}" hreflang="es" lang="es"{cur if lang == "es" else ""}>ES</a></nav></div></header>'
                f'<section class="hero"><div class="wrap"><p class="eyebrow">{esc(p["eyebrow"])}</p><h1>{esc(p["h1"])} <em>{esc(p["em"])}</em></h1><p class="lede">{esc(p["lede"])}</p>'
                f'<p class="meta">{esc(L["built"].format(w=self.weekword, y=self.end[:4]))}</p></div></section>'
                f'<main>{p["body"]}<section><h2>{L["faq"]}</h2><div class="faq">{faq}</div></section>{again}</main>{G.footer(lang).replace("../" * G.L[lang]["root_rel"], "/")}<script>{JS}{HIDE}</script></body></html>')


CLOCK_WORDS = {"Midnight": "12 noche", "Noon": "Mediodía"}   # as on the home page; "Medianoche" ran into the label beside it on a phone
HIDE = "document.querySelectorAll('[data-until]').forEach(function(e){if(new Date().toLocaleDateString('en-CA',{timeZone:'America/Mexico_City'})>e.dataset.until)e.remove()});"


def notice(page, lang):
    """A dated heads-up from data/notices.json (rough sea, a closure). It stops being built after its last day, and the page hides it that night."""
    import datetime as dt
    p = os.path.join(HERE, "data", "notices.json")
    today = dt.date.today().isoformat()
    ns = [n for n in (json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []) if n["page"] == page and n["from"] <= today <= n["until"]]
    return "".join(f'<div class="callout" role="note" data-until="{n["until"]}"><p><b>{esc(n[lang]["h"])}</b></p><p>{esc(n[lang]["p"])}</p><p><a href="{esc(n["url"])}" target="_blank" rel="noopener">{esc(n[lang]["a"])}</a></p></div>' for n in ns)


def pages():
    """(en_url, es_url, priority) for the sitemap."""
    return [(SITE + t["en"], SITE + t["es"], "0.9") for t in TOPICS.values()]


def summary():
    """(title, en_url, es_url, description) for llms.txt, read from the built pages."""
    out = []
    for t in TOPICS.values():
        p = os.path.join(DOCS, *t["en"].strip("/").split("/"), "index.html")
        if os.path.exists(p):
            h = open(p, encoding="utf-8").read()
            g = lambda rx: G.html.unescape(re.search(rx, h).group(1))
            out.append((g(r"<title>(.*?) · PV Gays</title>"), SITE + t["en"], SITE + t["es"], g(r'name="description" content="([^"]*)"')))
    return out


def build():
    import es as ES
    en, sp = read_home("en"), read_home("es")
    T = ES.Translator()
    for r in en["DATA"]:
        if r["section"] in ("Bars & clubs", "Beaches & pool parties", "Stays & day passes", "Shows, cabaret & live music") and r["score"] >= 3:
            T.want(r.get("subcategory"))
    T.run()
    rep = []
    for lang, home in (("en", en), ("es", sp)):
        P = Page(lang, home, en, (lambda s: s or "") if lang == "en" else (lambda s: T.get(s) or ""))
        for key, t in TOPICS.items():
            h = P.html(key, getattr(P, key)())
            G.write(t[lang], h)
            rep.append(f"/{t[lang]} {h.count('class=\"ev') + h.count('class=\"place\"')} rows {len(h.encode()) // 1024} KB")
    return "topic pages: " + "; ".join(rep)


def check():
    bad = []
    block = [m for v in json.load(open(os.path.join(HERE, "data", "blocklist.json"), encoding="utf-8"))["venues"] for m in v["match"]]
    for key, t in TOPICS.items():
        for lang in ("en", "es"):
            p = os.path.join(DOCS, *t[lang].strip("/").split("/"), "index.html")
            if not os.path.exists(p):
                bad.append(f"{t[lang]}: missing")
                continue
            h = open(p, encoding="utf-8").read()
            say = lambda m: bad.append(f"/{t[lang]}: {m}")
            rows = h.count('class="ev') + h.count('class="place"')
            if rows < 8:
                say(f"only {rows} rows")
            for ch, nm in (("\u2014", "em dash"), ("\u2013", "en dash"), ("None", "None"), ("nan", "nan")):
                body = re.sub(r"<(script|style).*?</\1>", " ", h, flags=re.S) if nm in ("None", "nan") else h
                m = re.search(rf"\b{ch}\b" if nm in ("None", "nan") else ch, body)  # whole words: "cocinan" is Spanish, not a missing value
                if m:
                    say(f"{nm}: ...{body[max(0, m.start() - 60):m.start() + 40]!r}")
            if f'<link rel="canonical" href="{SITE}{t[lang]}">' not in h:
                say("canonical")
            title, desc = re.search(r"<title>(.*?) · PV Gays</title>", h).group(1), re.search(r'name="description" content="([^"]*)"', h).group(1)
            if len(G.html.unescape(title)) > 62:
                say(f"title {len(title)} chars")
            if not 70 <= len(G.html.unescape(desc)) <= 165:
                say(f"description {len(G.html.unescape(desc))} chars")
            for w in block:
                if w in h.lower():
                    say(f"blocked venue {w}")
            if key == "drag":
                want = {(clean(e["title"]).lower(), e["date"]) for e in read_home(lang)["WEEK"] if e["category"] in ("drag", "cabaret") and not e.get("service") and hot(e)}
                box = h[h.find('id="special"'):].split("</section>")[0] if 'id="special"' in h else ""
                got = {(G.html.unescape(b).lower(), d) for li in re.findall(r"<li.*?</li>", box, re.S) for b in re.findall(r"<b><a[^>]*>(.*?)</a></b>", li) for d in re.findall(r'<span data-d="([\d-]+)"[^>]*>[^<]*', li.split("</span><div>")[0])}
                if got != want:
                    say(f"the block on top names {len(got)} nights, the week has {len(want)} specials: {sorted(got ^ want)[:3]}")
                if box and h.find('id="special"') > h.find('<section data-d='):
                    say("a day comes before what is special this week")
            if key == "bars" and re.search(r"<h3>[^<]*catrina", h, re.I):
                say("La Catrina Cantina is not a gay bar")
            for u in set(re.findall(r'href="(/[^"#]*)', h)):
                q = os.path.join(DOCS, *u.strip("/").split("/")) if u.strip("/") else DOCS
                if not os.path.exists(q if os.path.splitext(q)[1] else os.path.join(q, "index.html")):
                    say(f"dead link {u}")
            for j in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
                json.loads(j)
            home = open(os.path.join(DOCS, *(["es"] if lang == "es" else []), "index.html"), encoding="utf-8").read()
            if f'href="/{t[lang]}"' not in home:   # the menu's link (the second row that repeated it is gone, 2026-12-30)
                say("not linked from the home page")
    print("topics check:", f"OK, {2 * len(TOPICS)} pages" if not bad else f"{len(bad)} problems")
    for b in bad:
        print("  -", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(build())
    if "--check" in sys.argv:
        sys.exit(check())
