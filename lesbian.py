"""Lesbian PV: where queer women go in Puerto Vallarta (The owner, 2026-12-11).

"We should do a page on lesbian PV since there's a lot of men. Men's-only places, and it's hard for them to figure out
where to go." Most of the town's gay scene is built for men and some of it is men-only, so this page answers three
questions for a woman planning a night: what is on for women this week, which places are run by or for queer women, and
which doors will turn her away.

Inputs:
  data/women_pv.json   the checked list: spots, season dates, groups, men-only places, mixed bars that say women are
                       welcome. Every entry carries its source URL, a quote and the source's date.
  the week             passed in by build_site.py, one-liners already attached.
Outputs: docs/lesbian/index.html and docs/es/lesbianas/index.html, rebuilt with the weekly site.
"""
import html as _h
import json
import os
import re
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "women_pv.json")

# A women's event by its own name. "Ladies Night" at a sports bar is a drink promo, and "The Girls From Paco's Ranch"
# is a drag show, so neither counts on its name alone.
TITLE_RX = re.compile(r"\blesbian|\bsapphic|\bs[aá]fic|\blenchas?\b|\bwomen'?s\b|\bqueer women\b|\bgirls'? night\b|\bwlw\b"
                      r"|\blesbianas?\b|\bmujeres\b|\bher thursday\b", re.I)
WOMEN_RUN = ("lesbian_owned", "women_owned")
LESBIAN_FLAG = ("#FF9A56", "var(--cream)", "#D162A4")  # papel picado in the lesbian flag's sunset tones

U = {
    "en": dict(
        lang="en", locale="en_US", path="lesbian/", root="../", other="../es/lesbianas/",
        title="Lesbian Puerto Vallarta: bars, nights and stays for queer women",
        desc=("Where queer women go in Puerto Vallarta this week ({dates}): {n_week} women's events, {n_spots} places, nights "
              "and groups for women, and the {n_men} men-only spots that will turn you away."),
        eyebrow="Lesbian Puerto Vallarta", h1a="Where the", h1b="women go",
        lede=("Puerto Vallarta's gay scene was built for men, and a good part of it is men-only. This is the other map: "
              "the nights, bars, stays and groups made for queer women, what's on this week, and the doors that will "
              "turn you away."),
        stat_week="women's events this week", stat_run="places, nights and groups for women", stat_men="men-only places to skip",
        nav=[("week", "This week"), ("spots", "Spots"), ("season", "Season"), ("groups", "Groups"), ("menonly", "Men-only")],
        back="The full week", s_week="This week", s_week_k="Every women's night on this week's calendars, plus what's on at the lesbian-owned bar, {dates}.",
        s_week_none="No women's events on the calendars we read this week. The spots below run all season.",
        s_spots="Made for women", s_spots_k="Run by queer women, or built around a regular women's night.",
        s_season="Coming up", s_season_k="Women's weeks and weekends on the season calendar.",
        s_groups="Find your people", s_groups_k="Groups and organizers that put women's nights together.",
        s_welcome="Mixed rooms", s_welcome_k="Gay spots with a lesbian history or an everyone-welcome door.",
        s_men="Men-only", s_men_k=("Not a judgment, just a saved cab ride. Each one is listed as men-only, all night or part "
                                   "of it, by its own page or the guide quoted under it."),
        badge=dict(lesbian_owned="Lesbian-owned", women_owned="Women-owned", women_night="Women's night",
                   women_event="Women's event", women_group="Group", women_stay="Women's stay", welcomes_women="Welcomes women"),
        src="Source", checked="Checked {d}. Plans change, so check the source before you go.",
        proj="Past weeks' schedule, confirm", proj_t="Copied from an earlier week's listing; this week's is not out yet. Confirm with the venue",
        insight="Our directory lists {bars} bars and clubs. {n_les_w} {verb} lesbian-owned, and {n_men_bars} keep some or all of the night men-only.",
        verb1="is", verbn="are", foot="Part of PV Gays, Puerto Vallarta's weekly queer guide.", nav_other="ES",
        months=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]),
    "es": dict(
        lang="es", locale="es_MX", path="es/lesbianas/", root="../../", other="../../lesbian/",
        title="Puerto Vallarta lésbico: bares, noches y hospedaje para mujeres queer",
        desc=("A dónde van las mujeres queer en Puerto Vallarta esta semana ({dates}): {n_week} eventos para mujeres, "
              "{n_spots} lugares, noches y grupos para mujeres, y los {n_men} lugares solo para hombres que no te van a dejar entrar."),
        eyebrow="Puerto Vallarta lésbico", h1a="A dónde van", h1b="las mujeres",
        lede=("La escena gay de Puerto Vallarta se hizo para hombres, y buena parte es solo para hombres. Este es el otro "
              "mapa: las noches, bares, hospedajes y grupos hechos para mujeres queer, lo que hay esta semana y las "
              "puertas que no te van a abrir."),
        stat_week="eventos para mujeres esta semana", stat_run="lugares, noches y grupos para mujeres", stat_men="lugares solo para hombres",
        nav=[("week", "Esta semana"), ("spots", "Lugares"), ("season", "Temporada"), ("groups", "Grupos"), ("menonly", "Solo hombres")],
        back="La semana completa", s_week="Esta semana", s_week_k="Cada noche de mujeres en los calendarios de esta semana, más lo que hay en el bar de lesbianas, {dates}.",
        s_week_none="Esta semana no hay eventos para mujeres en los calendarios que leemos. Los lugares de abajo abren toda la temporada.",
        s_spots="Hechos para mujeres", s_spots_k="De mujeres queer, o con una noche fija para mujeres.",
        s_season="Lo que viene", s_season_k="Semanas y fines de semana para mujeres en el calendario de la temporada.",
        s_groups="Encuentra a tu gente", s_groups_k="Grupos y organizadoras que arman noches para mujeres.",
        s_welcome="Lugares mixtos", s_welcome_k="Lugares gay con historia lésbica o con la puerta abierta para todes.",
        s_men="Solo hombres", s_men_k=("No es un juicio, es un taxi que te ahorras. Cada uno aparece como solo para hombres, "
                                       "toda la noche o parte de ella, en su propia página o en la guía que citamos abajo."),
        badge=dict(lesbian_owned="De lesbianas", women_owned="De mujeres", women_night="Noche de mujeres",
                   women_event="Evento de mujeres", women_group="Grupo", women_stay="Hospedaje para mujeres",
                   welcomes_women="Bienvenidas"),
        src="Fuente", checked="Revisado el {d}. Los planes cambian, así que confirma con la fuente antes de ir.",
        proj="Programa de semanas pasadas, confirma", proj_t="Copiado de una semana anterior; la de esta semana aún no sale. Confírmalo con el lugar",
        insight="Nuestro directorio tiene {bars} bares y antros. {n_les_w} {verb} de lesbianas, y {n_men_bars} son solo para hombres toda la noche o parte de ella.",
        verb1="es", verbn="son", foot="Parte de PV Gays, la guía queer semanal de Puerto Vallarta.", nav_other="EN",
        months=["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
        days=["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]),
}


GA4 = ('<script async src="https://www.googletagmanager.com/gtag/js?id=G-31TKKTYS37"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}try{if(/[?&]notme=1/.test(location.search))localStorage.notme=1;if(navigator.webdriver||localStorage.notme)window["ga-disable-G-31TKKTYS37"]=true}catch(e){}gtag("js",new Date());gtag("config","G-31TKKTYS37");</script>')


def load():
    W = json.load(open(DATA, encoding="utf-8")) if os.path.exists(DATA) else {}
    import blocklist as BL  # 2026-12-23: blocked venues (data/blocklist.json) leave every list on this page too
    return {k: (BL.keep(v) if isinstance(v, list) else v) for k, v in W.items()}


def esc(s):
    return _h.escape(s or "")


def host(u):
    return re.sub(r"^www\.", "", (u or "").split("/")[2]) if (u or "").startswith("http") else ""


def src_date(d, L):
    m = re.match(r"(\d{4})-(\d\d)", d or "")
    return f'{L["months"][int(m.group(2)) - 1]} {m.group(1)}' if m else ""


def women_venues(W):
    return {n.lower() for x in W.get("spots", []) if x.get("women_focus") in WOMEN_RUN
            for n in [x["name"]] + x.get("aliases", [])}


def week_rows(week, W):
    """This week's women's events: the title says so, or the venue is run by queer women."""
    run = women_venues(W)
    # the same set the weekly page files under women (round-6 review: the Acoustic Duo's Girls' Night was on one, not the other)
    rows = [e for e in week if TITLE_RX.search(e.get("title", "")) or (e.get("venue") or "").lower() in run or e.get("category") == "women"]
    return sorted(rows, key=lambda e: (e["date"], e.get("start_time") or "99"))


def counts(week, W, master):
    # exactly the count the weekly page's "Bars & clubs" chip shows (round 6 found 114 here against 113 there)
    bars = {r["name"].lower() for r in master if r.get("section") == "Bars & clubs"}
    act = lambda k: [x for x in W.get(k, []) if x.get("status", "active") == "active"]
    return dict(n_week=len(week_rows(week, W)),
                n_spots=len(act("spots")) + len(act("groups")),
                n_men=len(W.get("men_only", [])),
                bars=len(bars),
                # counted from the men-only list itself against the directory's bars (round 7: the list showed five,
                # Spartacus Sauna included, while the sentence said four)
                n_men_bars=sum(1 for x in W.get("men_only", []) if any(b == x["name"].lower() or b.startswith(x["name"].lower() + " ") for b in bars)),
                n_les=sum(1 for x in W.get("spots", []) if x.get("women_focus") == "lesbian_owned" and x.get("kind") == "venue"))


def source_link(x, L):
    s = (x.get("sources") or [{}])[0]
    if not s.get("url"):
        return ""
    when = src_date(s.get("date"), L)
    return (f'<a class="src" href="{esc(s["url"])}" target="_blank" rel="noopener">{L["src"]}: {esc(host(s["url"]))}'
            + (f" · {esc(when)}" if when else "") + "</a>")


def card(x, L, tr):
    badge = L["badge"].get(x.get("women_focus"), "")
    meta = " · ".join(esc(tr(v)) for v in (x.get("when"), x.get("where")) if v)
    return (f'<article class="spot"><div class="top"><h3>{esc(x["name"])}</h3>'
            + (f'<span class="badge b-{esc(x.get("women_focus"))}">{esc(badge)}</span>' if badge else "") + "</div>"
            + (f'<p class="meta">{meta}</p>' if meta else "")
            + f'<p class="what">{esc(tr(x.get("what")))}</p>{source_link(x, L)}</article>')


_TT = {}  # Spanish event titles, filled from es.titles_es() before the pages render
import es as ES_  # noqa: E402


def event_row(e, L, tr):
    d = date.fromisoformat(e["date"])
    line = e.get("line_es" if L["lang"] == "es" else "line") or e.get("line")
    if L["lang"] == "es" and line:
        line = ES_.fix_es(line)
    url = (e.get("sources") or [""])[0]
    tm = e.get("time_label") or ""
    if L["lang"] == "es":
        tm = tr(tm)
    pic = (f'<a class="th" href="{esc(e.get("img_src"))}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">'
           f'<img src="/{esc(e["img"])}" alt="" loading="lazy" width="72" height="72"></a>') if e.get("img") else ""
    return (f'<li class="ev{" has-th" if pic else ""}"><div class="when"><b>{L["days"][d.weekday()]}</b><span>{d.day} {L["months"][d.month - 1]}</span>'
            f'<span class="t">{esc(tm)}</span></div><div class="body"><h3><a href="{esc(url)}" target="_blank" rel="noopener">'
            f'{esc(e["title"] if L["lang"] != "es" else ES_.title_es(e["title"], _TT))}</a>'
            # round-10 review: the main agenda marks rows copied from past weeks, and this page dropped the label
            + (f' <span class="proj" title="{esc(L["proj_t"])}">{esc(L["proj"])}</span>' if e.get("projected") else "")
            + f'</h3><p class="v">{esc(e.get("venue"))}</p>'
            + (f'<p class="ln">{esc(line)}</p>' if line else "") + f"</div>{pic}</li>")


def men_row(x, L, tr):
    q = (x.get("sources") or [{}])[0].get("quote") or ""
    return (f'<li><b>{esc(x["name"])}</b><span class="k">{esc(tr(x.get("what")))}</span>'
            + (f'<q>{esc(q[:150])}</q>' if q else "") + source_link(x, L) + "</li>")


CSS = """
:root{--night:#0b0a0f;--surface:#15131b;--surface-2:#1b1823;--line:#25212d;--line-2:#363140;--cream:#f6efe4;--ink:#d9d2c7;
--muted:#a29aa9;--pink:#FF2D6F;--sun:#FF9A56;--orchid:#D162A4;--display:"Anton","Arial Narrow",Impact,sans-serif;
--serif:"Cormorant Garamond","Iowan Old Style",Georgia,serif;--sans:"Hanken Grotesk","Segoe UI",system-ui,sans-serif;--max:1120px;--gut:28px}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--night);color:var(--ink);font:400 16px/1.6 var(--sans);-webkit-font-smoothing:antialiased;overflow-x:hidden}
a{color:inherit;text-decoration:none}
a:focus-visible{outline:2px solid var(--sun);outline-offset:3px;border-radius:6px}
.wrap{max-width:var(--max);margin:0 auto;padding:0 var(--gut)}
.topbar{position:sticky;top:0;z-index:50;background:rgba(11,10,15,.85);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.topbar .wrap{display:flex;align-items:center;gap:28px;height:60px}
.brand{font:400 22px/1 var(--display);color:var(--cream);white-space:nowrap}.brand .g{color:var(--pink)}
.topnav{display:flex;gap:22px;overflow-x:auto;scrollbar-width:none;flex:1}.topnav::-webkit-scrollbar{display:none}
.topnav a{font:600 11.5px/1 var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);white-space:nowrap;padding:8px 0;border-bottom:2px solid transparent}
.topnav a:hover{color:var(--cream);border-color:var(--sun)}
.lang{display:flex;gap:2px;border:1px solid var(--line-2);border-radius:999px;padding:3px;flex:none}
.lang a{font:700 11px/1 var(--sans);letter-spacing:.14em;color:var(--muted);padding:6px 9px;border-radius:999px}
.lang a[aria-current="page"]{background:var(--sun);color:#1a0f08}
.papel-top{height:118px;margin-bottom:-30px;opacity:.95}
svg.papel{display:block;width:100%;height:100%}
.papel .pp-string{fill:none;stroke:var(--cream);stroke-opacity:.4;stroke-width:1.3}
@media (prefers-reduced-motion:no-preference){.papel .flag{transform-box:fill-box;transform-origin:50% 0;animation:sway 6.5s ease-in-out infinite alternate;animation-delay:calc(var(--i) * -.53s)}}
@keyframes sway{from{transform:rotate(-2.4deg)}to{transform:rotate(2.4deg)}}
.hero{position:relative;padding:40px 0 64px;isolation:isolate}
.hero::before{content:"";position:absolute;inset:-120px 0 0;z-index:-1;background:radial-gradient(60% 70% at 78% 10%,rgba(255,154,86,.20),transparent 70%),radial-gradient(50% 60% at 12% 30%,rgba(209,98,164,.18),transparent 70%)}
.eyebrow{font:600 12px/1 var(--sans);letter-spacing:.22em;text-transform:uppercase;color:var(--sun);margin-bottom:18px}
h1{font:400 clamp(58px,11vw,148px)/.86 var(--display);color:var(--cream);text-transform:uppercase;letter-spacing:-.005em}
h1 em{font-style:normal;background:linear-gradient(90deg,var(--sun),var(--orchid));-webkit-background-clip:text;background-clip:text;color:transparent}
.lede{font:italic 500 clamp(21px,2.4vw,27px)/1.35 var(--serif);color:var(--ink);max-width:40ch;margin-top:26px}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:18px;overflow:hidden;margin-top:40px;max-width:780px}
.stats a{background:var(--surface);padding:20px 22px;display:block;transition:background .2s}.stats a:hover{background:var(--surface-2)}
.stats b{display:block;font:400 54px/1 var(--display);color:var(--cream)}.stats span{font:500 13px/1.35 var(--sans);color:var(--muted)}
.stats a:nth-child(1) b{color:var(--sun)}.stats a:nth-child(2) b{color:var(--orchid)}
.insight{margin-top:22px;font:500 15px/1.5 var(--sans);color:var(--muted);max-width:62ch}
.insight b{color:var(--cream)}
section{padding:56px 0;border-top:1px solid var(--line)}
.sh{display:flex;align-items:baseline;gap:18px;flex-wrap:wrap;margin-bottom:8px}
h2{font:400 clamp(36px,5vw,56px)/1 var(--display);color:var(--cream);text-transform:uppercase}
.kick{font:italic 500 20px/1.4 var(--serif);color:var(--muted);margin-bottom:28px;max-width:60ch}
.events{list-style:none;display:grid;gap:12px}
.ev{display:grid;grid-template-columns:118px 1fr;gap:20px;background:var(--surface);border:1px solid var(--line);border-left:3px solid var(--sun);border-radius:14px;padding:18px 20px}
.ev.has-th{grid-template-columns:118px 1fr 72px}.ev .th img{width:72px;height:72px;border-radius:12px;object-fit:cover;border:1px solid var(--line-2);display:block}
.ev .when b{display:block;font:400 26px/1 var(--display);color:var(--cream);text-transform:uppercase}
.ev .when span{display:block;font:600 12.5px/1.5 var(--sans);color:var(--muted)}.ev .when .t{color:var(--sun)}
.ev h3{font:700 19px/1.3 var(--sans);color:var(--cream)}.ev h3 a:hover{color:var(--sun)}
.ev .v{font:500 14px/1.4 var(--sans);color:var(--muted);margin-top:2px}
.ev .ln{font:italic 400 17px/1.4 var(--serif);color:var(--ink);margin-top:6px;max-width:62ch}
.none{font:italic 500 19px/1.4 var(--serif);color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.spot{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:20px 20px 16px;display:flex;flex-direction:column;gap:8px}
.spot .top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.spot h3{font:700 18.5px/1.25 var(--sans);color:var(--cream)}
.badge{flex:none;font:700 10.5px/1 var(--sans);letter-spacing:.12em;text-transform:uppercase;border-radius:999px;padding:6px 9px;border:1px solid var(--line-2);color:var(--muted);white-space:nowrap}
.b-lesbian_owned,.b-women_owned{color:#1a0f08;background:var(--sun);border-color:var(--sun)}
.b-women_night,.b-women_event{color:var(--orchid);border-color:var(--orchid)}
.spot .meta{font:600 13px/1.45 var(--sans);color:var(--sun)}
.spot .what{font:400 15.5px/1.5 var(--sans);color:var(--ink)}
.proj{display:inline-block;vertical-align:2px;margin-left:6px;font:600 10.5px/1 var(--sans);letter-spacing:.06em;text-transform:uppercase;color:#f2b8c6;border:1px solid rgba(255,45,111,.45);border-radius:999px;padding:4px 8px;max-width:100%;overflow-wrap:anywhere}
.src{margin-top:auto;padding-top:6px;font:500 12.5px/1.4 var(--sans);color:var(--muted);text-decoration:underline;text-decoration-color:var(--line-2);text-underline-offset:3px}
.src:hover{color:var(--cream)}
.men{list-style:none;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:10px 28px}
.men li{display:grid;gap:3px;padding:14px 0;border-bottom:1px solid var(--line)}
.men b{color:var(--cream);font:700 16px/1.3 var(--sans)}.men .k{font:500 13.5px/1.4 var(--sans);color:var(--muted)}
.men q{font:italic 500 16px/1.35 var(--serif);color:var(--ink)}
.checked{font:500 13px/1.5 var(--sans);color:var(--muted);margin-top:26px}
footer{padding:40px 0 60px;border-top:1px solid var(--line);font:500 14px/1.6 var(--sans);color:var(--muted)}
footer a{color:var(--cream);text-decoration:underline;text-underline-offset:3px}
.back{display:inline-flex;gap:8px;align-items:center;margin-top:30px;font:600 12px/1 var(--sans);letter-spacing:.16em;text-transform:uppercase;color:var(--cream);border:1px solid var(--line-2);border-radius:999px;padding:12px 16px}
.back:hover{border-color:var(--sun)}
@media (max-width:700px){:root{--gut:18px}.topnav{gap:16px;min-width:0}.lang{margin-left:auto}.stats{grid-template-columns:1fr}.stats a{display:flex;align-items:baseline;gap:14px}.stats b{font-size:44px}
.ev,.ev.has-th{grid-template-columns:1fr;gap:8px}.ev .th{order:-1}.ev .th img{width:100%;height:150px}.ev .when{display:flex;gap:10px;align-items:baseline}.ev .when span{display:inline}.papel-top{height:84px}}
"""


def ld_event(e, url, site_url):
    """One women's-night Event for the page's schema; event_ld.py adds what the listings' own markup or our rows carry."""
    import event_ld as EL
    addr = {"@type": "PostalAddress", "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX"}
    if e.get("address"):
        addr["streetAddress"] = e["address"]
    o = {"@type": "Event", "name": e["title"].replace("\u2014", ", ").replace("\u2013", "-"),
         "startDate": e["date"] + (f'T{e["start_time"]}:00-06:00' if e.get("start_time") else ""),
         "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
         "location": {"@type": "Place", "name": e.get("venue") or "Puerto Vallarta", "address": addr},
         "url": (e.get("sources") or [url])[0]}
    if e.get("description"):
        o["description"] = e["description"].replace("\u2014", ", ").replace("\u2013", "-")[:300]
    o.update(EL.extra(e, site_url))
    return o


def page(lang, week, W, master, dates, tr, papel, site_url, checked):
    L = U[lang]
    c = counts(week, W, master)
    active = lambda k: [x for x in W.get(k, []) if x.get("status", "active") == "active"]
    rows = week_rows(week, W)
    season = sorted(active("season"), key=lambda x: x.get("date_start") or "9999")
    words = {"en": ["No bar", "One", "Two", "Three"], "es": ["Ninguno", "Uno", "Dos", "Tres"]}[lang]
    ins = L["insight"].format(bars=c["bars"], n_men_bars=c["n_men_bars"],
                              n_les_w=words[c["n_les"]] if c["n_les"] < 4 else c["n_les"],
                              verb=L["verb1"] if c["n_les"] == 1 else L["verbn"]) if c["n_les"] else ""
    url = site_url + L["path"]
    alt_en, alt_es = site_url + U["en"]["path"], site_url + U["es"]["path"]
    jsonld = json.dumps({"@context": "https://schema.org", "@type": "CollectionPage", "name": L["title"], "url": url,
                         "inLanguage": lang, "isPartOf": {"@type": "WebSite", "name": "PV Gays", "url": site_url},
                         "about": {"@type": "Place", "name": "Puerto Vallarta, Jalisco, Mexico"},
                         "hasPart": [ld_event(e, url, site_url) for e in rows]}, ensure_ascii=False)
    sec = lambda sid, h, k, body: (f'<section id="{sid}"><div class="wrap"><div class="sh"><h2>{h}</h2></div>'
                                   f'<p class="kick">{k}</p>{body}</div></section>') if body else ""
    nav = "".join(f'<a href="#{a}">{b}</a>' for a, b in L["nav"])
    langsw = (f'<nav class="lang" aria-label="Language"><a href="{"./" if lang == "en" else L["other"]}" hreflang="en" lang="en"'
              f'{" aria-current=\"page\"" if lang == "en" else ""}>EN</a><a href="{"./" if lang == "es" else L["other"]}" hreflang="es" '
              f'lang="es"{" aria-current=\"page\"" if lang == "es" else ""}>ES</a></nav>')
    body = (
        f'<header class="topbar"><div class="wrap"><a class="brand" href="{L["root"]}">PV <span class="g">GAYS</span></a>'
        f'<nav class="topnav" aria-label="Sections">{nav}</nav>{langsw}</div></header>'
        f'<div class="papel-top" aria-hidden="true">{papel}</div>'
        f'<section class="hero" style="border-top:0"><div class="wrap"><p class="eyebrow">{L["eyebrow"]}</p>'
        f'<h1>{L["h1a"]}<br><em>{L["h1b"]}</em></h1><p class="lede">{L["lede"]}</p>'
        f'<div class="stats"><a href="#week"><b>{c["n_week"]}</b><span>{L["stat_week"]}</span></a>'
        f'<a href="#spots"><b>{c["n_spots"]}</b><span>{L["stat_run"]}</span></a>'
        f'<a href="#menonly"><b>{c["n_men"]}</b><span>{L["stat_men"]}</span></a></div>'
        + (f'<p class="insight">{esc(ins)}</p>' if ins else "") + "</div></section>"
        + sec("week", L["s_week"], L["s_week_k"].format(dates=dates),
              f'<ul class="events">{"".join(event_row(e, L, tr) for e in rows)}</ul>' if rows else f'<p class="none">{L["s_week_none"]}</p>')
        + sec("spots", L["s_spots"], L["s_spots_k"], (f'<div class="grid">{"".join(card(x, L, tr) for x in active("spots"))}</div>' if active("spots") else ""))
        + sec("season", L["s_season"], L["s_season_k"], (f'<div class="grid">{"".join(card(x, L, tr) for x in season)}</div>' if season else ""))
        + sec("groups", L["s_groups"], L["s_groups_k"], (f'<div class="grid">{"".join(card(x, L, tr) for x in active("groups"))}</div>' if active("groups") else ""))
        + sec("welcome", L["s_welcome"], L["s_welcome_k"], (f'<div class="grid">{"".join(card(x, L, tr) for x in active("welcoming"))}</div>' if active("welcoming") else ""))
        + sec("menonly", L["s_men"], L["s_men_k"], (f'<ul class="men">{"".join(men_row(x, L, tr) for x in W.get("men_only", []))}</ul>'
                                                    f'<p class="checked">{L["checked"].format(d=checked)}</p>' if W.get("men_only") else ""))
        + f'<footer><div class="wrap">{L["foot"]} <a href="{L["root"] + ("" if lang == "en" else "es/")}">{L["back"]}</a></div></footer>')
    desc = L["desc"].format(dates=dates, **c)
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">' + GA4 +
            f'<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'<title>{esc(L["title"])} · PV Gays</title><meta name="description" content="{esc(desc)}">'
            f'<link rel="canonical" href="{url}"><link rel="alternate" hreflang="en" href="{alt_en}">'
            f'<link rel="alternate" hreflang="es" href="{alt_es}"><link rel="alternate" hreflang="x-default" href="{alt_en}">'
            f'<link rel="icon" href="{L["root"]}favicon.svg" type="image/svg+xml"><meta name="theme-color" content="#0b0a0f">'
            f'<meta property="og:type" content="website"><meta property="og:site_name" content="PV Gays">'
            f'<meta property="og:locale" content="{L["locale"]}"><meta property="og:title" content="{esc(L["title"])}">'
            f'<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}">'
            f'<meta property="og:image" content="{site_url}og.png"><meta name="twitter:card" content="summary_large_image">'
            f'<script type="application/ld+json">{jsonld}</script>'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link href="https://fonts.googleapis.com/css2?family=Anton&family=Hanken+Grotesk:wght@400;500;600;700&family=Cormorant+Garamond:ital,wght@0,500;1,500;1,600&display=swap" rel="stylesheet">'
            f"<style>{CSS}</style></head><body>{body}</body></html>")


def build(week, master, site_url, papel_fn, log=print):
    """Write both pages; returns a one-line report for the build summary."""
    import es as ES
    import week as WK
    win = WK.window()
    es_d = ES.week_label(win)
    dates = {"en": WK.label(), "es": es_d[:1].lower() + es_d[1:]}  # "del 14 al 20 de diciembre", mid-sentence
    W = load()
    if not W:
        return "lesbian page: no data/women_pv.json yet"
    T = ES.Translator()
    rows = week_rows(week, W)
    for k in ("spots", "season", "groups", "welcoming", "men_only"):
        for x in W.get(k, []):
            for f in ("what", "when", "where"):
                T.want(x.get(f), [x["name"]])
    for e in rows:
        T.want(e["title"], [e.get("venue")])
        T.want(e.get("time_label"))
    T.run()
    _TT.update(ES.titles_es([(e["title"], e.get("venue")) for e in rows]))  # the same Spanish title the Spanish home page shows
    checked = W.get("checked", "")
    out = []
    for lang in ("en", "es"):
        tr = (lambda s: s) if lang == "en" else T.get
        d_ = date.fromisoformat(checked) if checked else None
        ck = (f'{U[lang]["months"][d_.month - 1]} {d_.day}, {d_.year}' if lang == "en" else
              f'{d_.day} de {["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"][d_.month - 1]} de {d_.year}') if d_ else ""
        html = page(lang, week, W, master, dates[lang], tr, papel_fn("lz" + lang, colors=LESBIAN_FLAG), site_url, ck)
        p = os.path.join(HERE, "docs", *U[lang]["path"].strip("/").split("/"), "index.html")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(html)
        out.append(f'{U[lang]["path"]} {len(html) // 1024} KB')
    c = counts(week, W, master)
    return f'lesbian page: {", ".join(out)}; this week {c["n_week"]}, spots {c["n_spots"]}, men-only {c["n_men"]}'
