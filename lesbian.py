"""The women's page: where queer women go in Puerto Vallarta (the owner, 2026-12-11; rebuilt 2026-12-30).

"We should do a page on lesbian PV since there's a lot of men. Men's-only places, and it's hard for them to figure out
where to go." Then, on 2026-12-30: "that page needs to be beefed up by the way it's out of date and it needs more events."
It had three events, called a bar lesbian-owned five months after two men bought it, and used nothing of the three months of
shows the site already held.

What it shows, in order: this week by day (nights made for women, and shows with a woman out front), the regular nights and
whether they are on right now, what is coming through the next eleven weeks, local lesbian singers and their next dates, then
places, groups, mixed rooms, and the doors that are men-only.

Inputs:
  data/women_pv.json   the checked list. Every entry carries its source URL, a quote and the source's date. "performers" are
                       women on stage, each with the page that says so; "shows" gives a listing its display name and one line.
  the week             passed in by build_site.py, one-liners already attached
  data/ahead.json, data/runs.json, data/burly/*.txt    dates come from these at every build, so nothing here goes stale by hand
Outputs: docs/lesbian/index.html and docs/es/lesbianas/index.html, rebuilt with the weekly site.

    python lesbian.py --check       the built pages and the list behind them (exit 1 names what is wrong)
    python tools/check_women.py     opens every source again and looks for its quote; the weekly run does this
"""
import calendar
import glob
import html as _h
import json
import os
import re
import sys
import unicodedata
from datetime import date, timedelta

import share_cards as SC  # the picture a shared link shows
import site_nav as SN  # the one menu

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "women_pv.json")

# A women's event by its own name. "Ladies Night" at a sports bar is a drink promo, and "The Girls From Paco's Ranch"
# is a drag show, so neither counts on its name alone.
TITLE_RX = re.compile(r"\blesbian|\bsapphic|\bs[aá]fic|\blenchas?\b|\bwomen'?s\b|\bqueer women\b|\bgirls'? night\b|\bwlw\b"
                      r"|\blesbianas?\b|\bmujeres\b|\bher thursday\b|\bher night out\b", re.I)
WOMEN_RUN = ("lesbian_owned", "women_owned")
LESBIAN_FLAG = ("#FF9A56", "var(--cream)", "#D162A4")  # papel picado in the lesbian flag's sunset tones
WEEKS_AHEAD = 11
MISSING_OK = 21   # days a regular night may be missing from the lists before it leaves the page

U = {
    "en": dict(
        lang="en", locale="en_US", path="lesbian/", root="../", other="../es/lesbianas/",
        title="Lesbian Puerto Vallarta: women's nights, shows and stays",
        desc=("Where queer women go in Puerto Vallarta this week ({dates}): women's nights, {n_stage} shows with a woman out front, "
              "what's coming through {upto}, and the {n_men} men-only places to skip."),
        eyebrow="Lesbian Puerto Vallarta", h1a="Where the", h1b="women go",
        lede=("Puerto Vallarta has no lesbian bar right now. The two women who opened Elixir sold it in July. What the town does "
              "have is nights, and this page keeps track of them."),
        nav=[("week", "This week"), ("weekly", "Every week"), ("season", "Coming up"), ("singers", "Lesbian singers"), ("spots", "Bars and stays"),
             ("groups", "Groups"), ("welcome", "Mixed places"), ("menonly", "Men-only places")],
        back="The full week", s_week="This week",
        s_week_k="{dates}. Nights for women carry a pink line. The rest are shows with a woman out front, open to everyone.",
        s_week_none="Nothing on this week's calendars. The regular nights are just below.",
        week_over="That's it for this week. The new list goes up Sunday night.",
        s_weekly="Every week", s_weekly_k="The regular nights, and whether they're on right now.",
        s_season="Coming up", s_season_k="Dates already on the venues' own calendars.",
        s_singers="Lesbian singers", s_singers_k="Four local singers who told Out & About PV their stories, and where to hear them next.",
        s_spots="Bars and stays", s_spots_k="Run by queer women, or where women already go.",
        s_groups="Find your people", s_groups_k="The groups behind the nights above.",
        s_welcome="Mixed places", s_welcome_k="Mostly gay men, and open to you too.",
        s_men="Men-only places", s_men_k=("Not a judgment, just a saved cab ride. Each one is listed as men-only, all night or part "
                                          "of it, by its own page or the guide quoted under it."),
        badge=dict(lesbian_owned="Lesbian-owned", women_owned="Women-owned", women_run="Run by queer women", women_night="Women's night",
                   women_event="Women's event", women_group="For women", queer_group="Everyone queer", women_stay="Women's stay", welcomes_women=""),
        tag=dict(women="For women", stage="On stage"), src="Source", next="Next", also="Also", every="Every", monthly_on="Next",
        checked="Checked {d}. Plans change, so check the source before you go.",
        missing="Not in this week's bar guide (last listed the week of {d}), so ask before you go.", since="starts {d}",
        pick_missing="The {name} isn't in this week's bar guide, so ask before you go.", on_stage="On stage in {m}",
        proj="Past weeks' schedule, confirm", proj_t="Copied from an earlier week's listing; this week's is not out yet. Confirm with the venue",
        insight="Of the {bars} bars and clubs in our directory, {n_men_bars} are men-only for some or all of the night.",
        send="Run a night for women? <a href=\"{submit}\">Send us your calendar once</a> and your dates go up on their own.",
        foot="Part of PV Gays, Puerto Vallarta's weekly queer guide.", nav_other="ES", today="Today", tonight="tonight",
        months=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        long_months=["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
        days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        long_days=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        plural_days=["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]),
    "es": dict(
        lang="es", locale="es_MX", path="es/lesbianas/", root="../../", other="../../lesbian/",
        title="Puerto Vallarta lésbico: noches, shows y hospedaje para mujeres",
        desc=("A dónde van las mujeres queer en Puerto Vallarta esta semana ({dates}): noches de mujeres, {n_stage} shows con una mujer al frente, "
              "lo que viene hasta {upto} y los {n_men} lugares solo para hombres."),
        eyebrow="Puerto Vallarta lésbico", h1a="A dónde van", h1b="las mujeres",
        lede=("Hoy Puerto Vallarta no tiene bar de lesbianas. Las dos mujeres que abrieron Elixir lo vendieron en julio. Lo que sí "
              "tiene son noches, y aquí las llevamos al día."),
        nav=[("week", "Esta semana"), ("weekly", "Cada semana"), ("season", "Lo que viene"), ("singers", "Cantantes lesbianas"), ("spots", "Bares y hospedaje"),
             ("groups", "Grupos"), ("welcome", "Lugares mixtos"), ("menonly", "Solo hombres")],
        back="La semana completa", s_week="Esta semana",
        s_week_k="{dates}. Las noches para mujeres llevan una línea rosa. Lo demás son shows con una mujer al frente, para todo público.",
        s_week_none="No hay nada en los calendarios de esta semana. Las noches fijas están justo abajo.",
        week_over="Eso es todo por esta semana. La lista nueva sale el domingo por la noche.",
        s_weekly="Cada semana", s_weekly_k="Las noches fijas, y si siguen en pie ahora mismo.",
        s_season="Lo que viene", s_season_k="Fechas que ya están en los calendarios de los propios lugares.",
        s_singers="Cantantes lesbianas", s_singers_k="Cuatro cantantes locales que le contaron su historia a Out & About PV, y dónde escucharlas.",
        s_spots="Bares y hospedaje", s_spots_k="De mujeres queer, o a donde ya van las mujeres.",
        s_groups="Encuentra a tu gente", s_groups_k="Los grupos detrás de las noches de arriba.",
        s_welcome="Lugares mixtos", s_welcome_k="Van sobre todo hombres gay, y tú también puedes entrar.",
        s_men="Solo hombres", s_men_k=("No es un juicio, es un taxi que te ahorras. Cada uno aparece como solo para hombres, "
                                       "toda la noche o parte de ella, en su propia página o en la guía que citamos abajo."),
        badge=dict(lesbian_owned="De lesbianas", women_owned="De mujeres", women_run="De mujeres queer", women_night="Noche de mujeres",
                   women_event="Evento de mujeres", women_group="Para mujeres", queer_group="Para personas queer", women_stay="Hospedaje para mujeres", welcomes_women=""),
        tag=dict(women="Para mujeres", stage="En escena"), src="Fuente", next="Próximas", also="También", every="Cada", monthly_on="Próxima",
        checked="Revisado el {d}. Los planes cambian, así que confirma con la fuente antes de ir.",
        missing="No sale en la guía de bares de esta semana (la última vez fue la semana del {d}). Pregunta antes de ir.", since="desde el {d}",
        pick_missing="{name} no sale en la guía de bares de esta semana, así que pregunta antes de ir.", on_stage="En escena en {m}",
        proj="Programa de semanas pasadas, confirma", proj_t="Copiado de una semana anterior; la de esta semana aún no sale. Confírmalo con el lugar",
        insight="De los {bars} bares y antros de nuestro directorio, {n_men_bars} son solo para hombres toda la noche o parte de ella.",
        send="¿Organizas noches para mujeres? <a href=\"{submit}\">Manda tu calendario una vez</a> y tus fechas salen solas.",
        foot="Parte de PV Gays, la guía queer semanal de Puerto Vallarta.", nav_other="EN", today="Hoy", tonight="hoy",
        months=["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
        long_months=["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
        days=["lun", "mar", "mié", "jue", "vie", "sáb", "dom"],
        long_days=["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"],
        plural_days=["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"]),
}


GA4 = ('<script async src="https://www.googletagmanager.com/gtag/js?id=G-31TKKTYS37"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}try{if(/[?&]notme=1/.test(location.search))localStorage.notme=1;if(navigator.webdriver||localStorage.notme)window["ga-disable-G-31TKKTYS37"]=true}catch(e){}gtag("js",new Date());gtag("config","G-31TKKTYS37");</script>')
_C = {}


def _rx(p):
    return _C.setdefault(p, re.compile(p, re.I))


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


def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip()


# ---------------------------------------------------------------- which rows are for this page
def women_venues(W):
    return {n.lower() for x in W.get("spots", []) if x.get("women_focus") in WOMEN_RUN
            for n in [x["name"]] + x.get("aliases", [])}


def shown(title, W):
    """The listing's entry under "shows" in data/women_pv.json: a name that reads like a sentence, a price, one line."""
    return next((x for x in W.get("shows", []) if _rx(x["rx"]).search(title or "")), {})


def kind(e, W):
    """'women' for a night made for women, 'stage' for a show a woman leads, '' for everything else."""
    t = e.get("title") or ""
    # the same set the weekly page files under women (round-6 review: the Acoustic Duo's Girls' Night was on one, not the other)
    if (TITLE_RX.search(t) or e.get("category") == "women" or e.get("w") is True or (e.get("venue") or "").lower() in women_venues(W)
            or any(_rx(x["match"]).search(t) for x in W.get("weekly", []) if x.get("for") == "women")):
        return "women"
    return "stage" if any(_rx(p["rx"]).search(t) for p in W.get("performers", [])) else ""


def late(t):
    """The small hours belong to the night before, so 12:30am sorts after 9pm."""
    t = t or "99"
    return t if t >= "05" else f"{int(t[:2]) + 24}{t[2:]}"


def hhmm(label):
    m = re.search(r"(\d{1,2})(?::(\d\d))?\s*([ap])m", label or "", re.I)
    return f"{int(m.group(1)) % 12 + (12 if m.group(3).lower() == 'p' else 0):02d}:{m.group(2) or '00'}" if m else ""


def week_rows(week, W):
    """This week's rows for this page, each with its kind, in the order the week happens."""
    rows = [dict(e, kind=k) for e in week for k in [kind(e, W)] if k]
    return sorted(rows, key=lambda e: (e["date"], late(e.get("start_time")), e["title"]))


def place(v):
    """One name per room: the calendars say "Nacho Daddy's Stage" and "The Palm Cabaret & Bar"."""
    return re.sub(r"\s+(?:&|and) Bar$|['’]s Stage$", "", v or "")


def _json(*p):
    p = os.path.join(HERE, "data", *p)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def coming(W, start, weeks=WEEKS_AHEAD):
    """Every dated show for women, or led by one, on the calendars this site already reads, once each with all its dates."""
    a, b = start.isoformat(), (start + timedelta(weeks=weeks)).isoformat()
    out = {}

    def add(title, venue, url, at, w=False):
        k = kind({"title": title, "venue": venue, "w": w}, W)
        if not k:
            return
        x = shown(title, W)
        r = out.setdefault(fold(x.get("title") or title), dict(x, title=x.get("title") or title, raw=title, venue=x.get("venue") or place(venue), url=url, kind=k, at={}))
        for d, t in at.items():
            if a <= d <= b:
                r["at"].setdefault(d, t or (x.get("time_on") or {}).get(d) or x.get("time") or "")

    for m in _json("ahead.json").get("months", []):
        for r in m["weekly"] + m["oneoff"]:
            add(r["title"], r["venue"], r["url"], {d: t for t, ds in r.get("at") or [[r.get("time_label"), r["dates"]]] for d in ds}, r.get("w"))
    for s in _json("runs.json").get("shows", []):
        if s["venue"] == "Act2PV":  # the only theatre whose dates ahead.json does not carry
            add(s["title"], s["venue"], s["url"], {d: "" for d in s["dates"]})
    import blocklist as BL
    return BL.keep([r for r in out.values() if r["at"]])


def steady(at):
    """True for a show on the same weekday week after week: at least four, with at most one week skipped."""
    ds = sorted(map(date.fromisoformat, at))
    gaps = [(y - x).days for x, y in zip(ds, ds[1:])]
    return len(ds) >= 4 and all(g in (7, 14) for g in gaps) and gaps.count(14) <= 1


def last_listed(pattern, monday):
    """(newest weekly bar guide up to this Monday, newest one that lists the night), from data/burly/<monday>.txt."""
    have, hit = "", ""
    for p in sorted(glob.glob(os.path.join(HERE, "data", "burly", "20??-??-??.txt"))):
        d = os.path.basename(p)[:10]
        if d <= monday.isoformat():
            have = d
            if _rx(pattern).search(open(p, encoding="utf-8").read()):
                hit = d
    return have, hit


def weekly(W, monday, rows, com):
    """The regular nights that are on right now. A night leaves the page when its source stops listing it."""
    end, out = monday + timedelta(days=6), []
    for x in W.get("weekly", []):
        seen = ""
        if x.get("burly"):
            newest, hit = last_listed(x["burly"], monday)
            if not hit or (monday - date.fromisoformat(hit)).days > MISSING_OK:
                continue
            seen = hit if hit != newest else ""
        else:
            ds = [e["date"] for e in rows if _rx(x["ahead"]).search(e["title"])] + [d for r in com if _rx(x["ahead"]).search(r["raw"]) for d in r["at"]]
            if not ds or date.fromisoformat(min(ds)) > end + timedelta(days=14):
                continue
        out.append(dict(x, seen=seen, since=x["from"] if x.get("from", "") > end.isoformat() else ""))
    for r in com:
        if r["kind"] == "stage" and steady(r["at"]) and not any(_rx(x["match"]).search(r["raw"]) for x in W.get("weekly", [])):
            first = min(r["at"])
            out.append({"name": r["title"], "name_es": r.get("title_es"), "wd": date.fromisoformat(first).weekday(), "start": hhmm(r["at"][first]),
                        "time": r["at"][first], "venue": r["venue"], "price": r.get("price"), "price_es": r.get("price_es"), "what": r.get("what"),
                        "what_es": r.get("what_es"), "for": "stage", "url": r["url"], "seen": "", "fromshow": r["raw"],
                        "since": first if first > (end + timedelta(days=7)).isoformat() else ""})
    return sorted(out, key=lambda x: (x["wd"], late(x.get("start")), x["name"]))


def nth_dates(x, after, n=2):
    """The next dates of a night like "last Friday of the month"."""
    out, y, m = [], after.year, after.month
    while len(out) < n:
        ds = [d for d in calendar.Calendar().itermonthdates(y, m) if d.month == m and d.weekday() == x["dow"]]
        d = ds[x["nth"] if x["nth"] < 0 else x["nth"] - 1]
        if d >= after and d.isoformat() not in x.get("skip", []):
            out.append(d.isoformat())
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def counts(week, W, master):
    # exactly the count the weekly page's "Bars & clubs" chip shows (round 6 found 114 here against 113 there)
    bars = {r["name"].lower() for r in master if r.get("section") == "Bars & clubs"}
    rows = week_rows(week, W)
    return dict(n_week=len(rows), n_women=sum(e["kind"] == "women" for e in rows), n_stage=sum(e["kind"] == "stage" for e in rows),
                n_men=len(W.get("men_only", [])), bars=len(bars),
                # counted from the men-only list itself against the directory's bars (round 7: the list showed five,
                # Spartacus Sauna included, while the sentence said four)
                n_men_bars=sum(1 for x in W.get("men_only", []) if any(b == x["name"].lower() or b.startswith(x["name"].lower() + " ") for b in bars)))


# ---------------------------------------------------------------- pieces
_TT = {}  # Spanish event titles, filled from es.titles_es() before the pages render
import es as ES_  # noqa: E402
import lines as LN  # noqa: E402


def say(x, k, L, tr):
    """A field in the page's language: the hand-written Spanish when there is one, else the translator's."""
    return (x.get(k + "_es") or tr(x.get(k))) if L["lang"] == "es" else x.get(k)


def dm(iso, L):
    d = date.fromisoformat(iso)
    return f'{L["months"][d.month - 1]} {d.day}' if L["lang"] == "en" else f'{d.day} {L["months"][d.month - 1]}'


def source_link(x, L):
    s = (x.get("sources") or [{}])[0]
    if not s.get("url"):
        return ""
    when = src_date(s.get("date"), L)
    return (f'<a class="src" href="{esc(s["url"])}" target="_blank" rel="noopener">{L["src"]}: {esc(host(s["url"]))}'
            + (f" · {esc(when)}" if when else "") + "</a>")


def link(url, text):
    return f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(text)}</a>' if url else esc(text)


def tidy(t):
    return re.sub(r"\s+[–—]\s+", ": ", t or "")


def dots(*parts):
    return " · ".join(esc(p) for p in parts if p)


def card(x, L, tr):
    badge = L["badge"].get(x.get("women_focus"), "")
    meta = dots(say(x, "when", L, tr), say(x, "where", L, tr))
    end = x.get("date_end")
    return (f'<article class="spot"{f" data-d={chr(34)}{end}{chr(34)}" if end else ""}><div class="top"><h3>{esc(say(x, "name", L, lambda s: s))}</h3>'
            + (f'<span class="badge b-{esc(x.get("women_focus"))}">{esc(badge)}</span>' if badge else "") + "</div>"
            + (f'<p class="meta">{meta}</p>' if meta else "")
            + f'<p class="what">{esc(say(x, "what", L, tr))}</p>{source_link(x, L)}</article>')


def event_row(e, L, tr, W):
    x = shown(e["title"], W)
    if L["lang"] == "es":
        title = x.get("title_es") or x.get("title") or ES_.title_es(e["title"], _TT)
        line = ES_.fix_es(e.get("line_es") or "") or x.get("what_es")
    else:
        title, line = x.get("title") or e["title"], e.get("line") or x.get("what")
    price = LN.price_norm(e.get("price") or "") or say(x, "price", L, tr)
    price = tr(price) if L["lang"] == "es" and price else price
    pic = (f'<a class="th" href="{esc(e.get("img_src"))}" target="_blank" rel="noopener" tabindex="-1" aria-hidden="true">'
           f'<img src="/{esc(e["img"])}" alt="" loading="lazy" width="60" height="60"></a>') if e.get("img") else ""
    return (f'<li class="r {e["kind"]}{" has-th" if pic else ""}"><span class="t">{esc(tr(e.get("time_label")) if L["lang"] == "es" else e.get("time_label"))}</span><div>'
            + (f'<span class="tag">{esc(L["tag"]["women"])}</span>' if e["kind"] == "women" else "")
            + f'<h4>{link((e.get("sources") or [""])[0], tidy(title))}'
            # round-10 review: the main agenda marks rows copied from past weeks, and this page dropped the label
            + (f' <span class="proj" title="{esc(L["proj_t"])}">{esc(L["proj"])}</span>' if e.get("projected") else "") + "</h4>"
            + f'<p class="v">{dots(place(e.get("venue")), price if len(price or "") < 40 else "")}</p>'
            + (f'<p class="ln">{esc(line)}</p>' if line else "") + f"</div>{pic}</li>")


def day_block(iso, rows, L, tr, W):
    d = date.fromisoformat(iso)
    return (f'<div class="day" data-d="{iso}"><h3 class="dh">{L["long_days"][d.weekday()]} <span>{dm(iso, L)}</span></h3>'
            f'<ul class="rows">{"".join(event_row(e, L, tr, W) for e in rows)}</ul></div>')


def weekly_block(wd, xs, L, tr):
    out = []
    for x in xs:
        note = (L["missing"].format(d=dm(x["seen"], L)) if x.get("seen") else "")
        url = x.get("url") or (x.get("sources") or [{}])[0].get("url")
        out.append(f'<li class="r {"women" if x["for"] == "women" else "stage"}"><span class="t">{esc((tr(x["time"]) if not x.get("time_es") else x["time_es"]) if L["lang"] == "es" else x["time"])}</span><div>'
                   + (f'<span class="tag">{esc(L["tag"]["women"])}</span>' if x["for"] == "women" else "")
                   + f'<h4>{link(url, tidy(say(x, "name", L, lambda s: s)))}</h4>'
                   + f'<p class="v">{dots(x["venue"], x.get("address"), say(x, "price", L, tr), L["since"].format(d=dm(x["since"], L)) if x.get("since") else "")}</p>'
                   + (f'<p class="ln">{esc(say(x, "what", L, tr))}</p>' if x.get("what") else "")
                   + (f'<p class="note">{esc(note)}</p>' if note else "") + "</div></li>")
    return f'<div class="day"><h3 class="dh">{L["plural_days"][wd]}</h3><ul class="rows">{"".join(out)}</ul></div>'


def chips(at, L):
    ts = {t for t in at.values() if t}
    return "".join(f'<li data-d="{d}">{esc(dm(d, L))}{f", {esc(t)}" if len(ts) > 1 and t else ""}</li>' for d, t in sorted(at.items()))


def show_row(r, L, tr):
    ts = {t for t in r["at"].values() if t}
    title = (r.get("title_es") or (r["title"] if r.get("rx") or r.get("sources") else ES_.title_es(r["title"], _TT))) if L["lang"] == "es" else r["title"]
    return (f'<li class="show {r["kind"]}" data-d="{max(r["at"])}"><h4>{link(r["url"], tidy(title))}</h4>'
            f'<p class="v">{dots(r["venue"], ts.copy().pop() if len(ts) == 1 else "", say(r, "price", L, tr))}</p>'
            + (f'<p class="ln">{esc(say(r, "what", L, tr))}</p>' if r.get("what") else "")
            + f'<ul class="dates">{chips(r["at"], L)}</ul></li>')


def men_row(x, L, tr):
    q = (x.get("sources") or [{}])[0].get("quote") or ""
    return (f'<li><b>{esc(x["name"])}</b><span class="k">{esc(say(x, "what", L, tr))}</span>'
            + (f'<q>{esc(q[:150])}</q>' if q else "") + source_link(x, L) + "</li>")


def nights(W, com, start, L, tr):
    """The nights made for women in the months ahead, nearest first: venues' own, the monthly party, then the big weekends."""
    out = []
    for r in com:
        if r["kind"] == "women" and not steady(r["at"]):
            first = min(r["at"])
            out.append((first, max(r["at"]), {"name": r["title"], "name_es": r.get("title_es"), "women_focus": "women_night", "at": r["at"], "where": r["venue"],
                                              "price": r.get("price"), "price_es": r.get("price_es"), "what": r.get("what"), "what_es": r.get("what_es"), "url": r["url"]}))
    for x in W.get("monthly", []):
        at = {d: x["time"] for d in nth_dates(x, start)}
        out.append((min(at), max(at), dict(x, at=at, where=f'{x["venue"]}, {x["address"]}', women_focus="women_night", url=x["sources"][0]["url"], often=x["when"], often_es=x["when_es"])))
    cards = []
    for first, last, x in sorted(out, key=lambda o: o[0]):
        t = next(iter({t for t in x["at"].values() if t}), "")
        ds = "".join(f'<li data-d="{d}">{L["days"][date.fromisoformat(d).weekday()]} {esc(dm(d, L))}</li>' for d in sorted(x["at"]))
        cards.append(f'<article class="spot" data-d="{last}"><div class="top"><h3>{link(x["url"], say(x, "name", L, lambda s: s))}</h3>'
                     f'<span class="badge b-women_night">{esc(L["badge"]["women_night"])}</span></div><ul class="dates">{ds}</ul>'
                     f'<p class="meta">{dots(say(x, "often", L, tr), t, x["where"], say(x, "price", L, tr))}</p>'
                     f'<p class="what">{esc(say(x, "what", L, tr))}</p></article>')
    big = sorted((x for x in W.get("season", []) if x.get("status", "active") == "active"), key=lambda x: x.get("date_start") or "9999")
    return "".join(cards) + "".join(card(x, L, tr) for x in big)


def headliner(x, rows, com, L, tr):
    """A singer's card with her next dates, read from the same rows as the rest of the page."""
    ds = [(e["date"], late(e.get("start_time")), e.get("time_label") or "", place(e["venue"])) for e in rows if _rx(x["rx"]).search(e["title"])]
    ds += [(d, hhmm(t), t, r["venue"]) for r in com if _rx(x["rx"]).search(r["raw"]) for d, t in r["at"].items()]
    li = "".join(f'<li data-d="{d}"><b>{L["days"][date.fromisoformat(d).weekday()]} {esc(dm(d, L))}</b> {dots(t, v)}</li>' for d, _, t, v in sorted(set(ds))[:14])
    s = x["sources"][0]
    return (f'<article class="spot singer"><h3>{esc(x["name"])}</h3><p class="what">{esc(say(x, "what", L, tr))}</p>'
            + (f'<ul class="next" data-max="4">{li}</ul>' if li else "") + source_link({"sources": [s]}, L) + "</article>")


CSS = """
:root{--night:#0b0a0f;--surface:#15131b;--surface-2:#1b1823;--line:#25212d;--line-2:#363140;--cream:#f6efe4;--ink:#d9d2c7;
--muted:#a29aa9;--pink:#FF2D6F;--sun:#FF9A56;--orchid:#D162A4;--orchid-2:#ee9bcb;--here:#FF9A56;--display:"Anton","Arial Narrow",Impact,sans-serif;
--serif:"Cormorant Garamond","Iowan Old Style",Georgia,serif;--sans:"Hanken Grotesk","Segoe UI",system-ui,sans-serif;--max:1120px;--gut:28px}
*{box-sizing:border-box;margin:0;padding:0}
[hidden]{display:none!important}
body{background:var(--night);color:var(--ink);font:400 16px/1.6 var(--sans);-webkit-font-smoothing:antialiased;overflow-x:hidden}
a{color:inherit;text-decoration:none}
a:focus-visible{outline:2px solid var(--sun);outline-offset:3px;border-radius:6px}
.wrap{max-width:var(--max);margin:0 auto;padding:0 var(--gut)}
.topbar{position:sticky;top:0;z-index:50;background:rgba(11,10,15,.85);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
.brand{font:400 22px/1 var(--display);color:var(--cream);white-space:nowrap}.brand .g{color:var(--pink)}
.lang{display:flex;gap:2px;border:1px solid var(--line-2);border-radius:999px;padding:3px;flex:none}
.lang a{font:700 11px/1 var(--sans);letter-spacing:.14em;color:var(--muted);padding:6px 9px;border-radius:999px}
.lang a[aria-current="page"]{background:var(--sun);color:#1a0f08}
.papel-top{height:118px;margin-bottom:-30px;opacity:.95}
svg.papel{display:block;width:100%;height:100%}
.papel .pp-string{fill:none;stroke:var(--cream);stroke-opacity:.4;stroke-width:1.3}
@media (prefers-reduced-motion:no-preference){.papel .flag{transform-box:fill-box;transform-origin:50% 0;animation:sway 6.5s ease-in-out infinite alternate;animation-delay:calc(var(--i) * -.53s)}}
@keyframes sway{from{transform:rotate(-2.4deg)}to{transform:rotate(2.4deg)}}
.hero{position:relative;padding:34px 0 46px;isolation:isolate}
.hero::before{content:"";position:absolute;inset:-120px 0 0;z-index:-1;background:radial-gradient(60% 70% at 78% 10%,rgba(255,154,86,.20),transparent 70%),radial-gradient(50% 60% at 12% 30%,rgba(209,98,164,.18),transparent 70%)}
h1{font:400 clamp(50px,8.6vw,112px)/.9 var(--display);color:var(--cream);text-transform:uppercase;letter-spacing:-.005em}
h1 em{font-style:normal;background:linear-gradient(90deg,var(--sun),var(--orchid));-webkit-background-clip:text;background-clip:text;color:transparent}
.lede{font:500 clamp(17.5px,1.9vw,21px)/1.5 var(--sans);color:var(--ink);max-width:56ch;margin-top:20px}
.insight{font:500 15px/1.5 var(--sans);color:var(--muted);max-width:62ch;margin:-14px 0 24px}
section{padding:52px 0;border-top:1px solid var(--line)}
.sh{display:flex;align-items:baseline;gap:18px;flex-wrap:wrap;margin-bottom:8px}
h2{font:400 clamp(34px,5vw,54px)/1 var(--display);color:var(--cream);text-transform:uppercase}
.kick{font:500 16.5px/1.5 var(--sans);color:var(--muted);margin-bottom:24px;max-width:62ch}
.sub{font:700 21px/1.2 var(--sans);color:var(--cream);margin:38px 0 14px}
.day{display:grid;grid-template-columns:150px 1fr;gap:10px 26px;padding:20px 0;border-top:1px solid var(--line)}
.dh{font:400 25px/1.05 var(--display);color:var(--cream);text-transform:uppercase}
.dh span{display:block;font:600 13.5px/1.5 var(--sans);color:var(--muted);text-transform:none}
.dh i{font:700 11.5px/1 var(--sans);font-style:normal;color:#1a0f08;background:var(--sun);border-radius:999px;padding:5px 9px;text-transform:none;display:block;width:max-content;margin:8px 0 2px}
.rows{list-style:none;display:grid;gap:18px}
.r{display:grid;grid-template-columns:76px 1fr;gap:4px 14px;align-items:start}
.r.has-th{grid-template-columns:76px 1fr 60px}
.r .t{font:700 14.5px/1.55 var(--sans);color:var(--sun)}
h4{font:700 17.5px/1.32 var(--sans);color:var(--cream)}h4 a:hover,.spot h3 a:hover{color:var(--sun);text-decoration:underline;text-underline-offset:3px}
.v{font:500 14.5px/1.45 var(--sans);color:var(--muted)}
.ln{font:400 15.5px/1.5 var(--sans);color:var(--ink);margin-top:3px;max-width:62ch}
.note{font:600 13.5px/1.45 var(--sans);color:#f2b8c6;margin-top:4px}
.th img{width:60px;height:60px;border-radius:10px;object-fit:cover;border:1px solid var(--line-2);display:block}
.r.women>div{border-left:3px solid var(--orchid);padding-left:12px}
.tag{display:inline-block;font:700 12px/1 var(--sans);color:var(--orchid-2);margin-bottom:5px}
.pick{border:1px solid var(--orchid);background:linear-gradient(120deg,rgba(209,98,164,.16),rgba(255,154,86,.10));border-radius:16px;padding:20px 22px;margin-bottom:26px;max-width:760px}
.pick h3{font:400 28px/1.05 var(--display);color:var(--cream);text-transform:uppercase;margin-bottom:8px}.pick p{font:500 16.5px/1.5 var(--sans);color:var(--ink)}.pick p+p{margin-top:6px;color:#f2b8c6;font-size:14.5px}
.shows{list-style:none;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(330px,100%),1fr));gap:22px 28px}
.show{border-top:1px solid var(--line);padding-top:13px}
.dates{list-style:none;display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.dates li{font:600 13px/1 var(--sans);color:var(--cream);border:1px solid var(--line-2);border-radius:999px;padding:7px 10px;white-space:nowrap}
.next{list-style:none;display:grid;gap:3px;font:500 14px/1.45 var(--sans);color:var(--muted)}.next b{color:var(--sun);font-weight:700}
.none{font:500 17px/1.5 var(--sans);color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr));gap:14px}
.spot{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:19px 20px 16px;display:flex;flex-direction:column;gap:8px}
.spot .top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.spot h3{font:700 18.5px/1.25 var(--sans);color:var(--cream)}.spot .dates{margin-top:0}
.badge{flex:none;font:700 12px/1 var(--sans);border-radius:999px;padding:6px 9px;border:1px solid var(--line-2);color:var(--muted);white-space:nowrap}
.b-lesbian_owned,.b-women_owned,.b-women_run{color:#1a0f08;background:var(--sun);border-color:var(--sun)}
.b-women_night,.b-women_event,.b-women_group{color:var(--orchid-2);border-color:var(--orchid)}
.spot .meta{font:600 14px/1.45 var(--sans);color:var(--sun)}
.spot .what{font:400 15.5px/1.5 var(--sans);color:var(--ink)}
.proj{display:inline-block;vertical-align:2px;margin-left:6px;font:600 11.5px/1 var(--sans);color:#f2b8c6;border:1px solid rgba(255,45,111,.45);border-radius:999px;padding:4px 8px;max-width:100%;overflow-wrap:anywhere}
.src{margin-top:auto;padding-top:6px;font:500 13px/1.4 var(--sans);color:var(--muted);text-decoration:underline;text-decoration-color:var(--line-2);text-underline-offset:3px}
.src:hover{color:var(--cream)}
.men{list-style:none;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:10px 28px}
.men li{display:grid;gap:3px;padding:14px 0;border-bottom:1px solid var(--line)}
.men b{color:var(--cream);font:700 16px/1.3 var(--sans)}.men .k{font:500 14.5px/1.4 var(--sans);color:var(--muted)}
.men q{font:italic 500 16px/1.35 var(--serif);color:var(--ink)}
.checked{font:500 14px/1.5 var(--sans);color:var(--muted);margin-top:26px}
.send{font:500 16.5px/1.5 var(--sans);color:var(--ink);margin-top:14px}.send a{color:var(--sun);text-decoration:underline;text-underline-offset:3px}
footer{padding:40px 0 60px;border-top:1px solid var(--line);font:500 14px/1.6 var(--sans);color:var(--muted)}
footer a{color:var(--cream);text-decoration:underline;text-underline-offset:3px}
@media (max-width:760px){:root{--gut:18px}.papel-top{height:84px}.hero{padding:26px 0 34px}section{padding:40px 0}.day{grid-template-columns:1fr;gap:14px;padding:18px 0}.dh span{display:inline;margin-left:6px}.dh i{display:inline-block;vertical-align:4px;margin:0 0 0 6px}
.r{grid-template-columns:62px 1fr;gap:4px 10px}.r.has-th{grid-template-columns:62px 1fr 56px}.th img{width:56px;height:56px}.jump a{padding:10px 12px}}
"""
# Days that are over leave the page on their own; a night counts until 4am. Without scripts the whole week shows.
JS = ("(function(){var p=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Mexico_City',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(Date.now()-144e5)),"
      "q=function(s,r){return[].slice.call((r||document).querySelectorAll(s))};q('[data-d]').forEach(function(x){if(x.dataset.d<p)x.hidden=true});"
      "q('#week .day').forEach(function(x){if(x.dataset.d===p){var i=document.createElement('i');i.textContent=x.closest('[data-today]').dataset.today;x.querySelector('.dh').insertBefore(i,x.querySelector('.dh span'))}});"
      "q('.next').forEach(function(u){q('li:not([hidden])',u).slice(+u.dataset.max).forEach(function(x){x.hidden=true})});"
      "q('.month').forEach(function(m){if(!q('.show:not([hidden])',m).length)m.hidden=true});"
      "var o=document.getElementById('over');if(o&&!q('#week .day:not([hidden])').length)o.hidden=false})();")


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


def page(lang, week, W, master, dates, tr, papel, site_url, checked, monday):
    L = U[lang]
    c = counts(week, W, master)
    active = lambda k: [x for x in W.get(k, []) if x.get("status", "active") == "active"]
    rows, after = week_rows(week, W), monday + timedelta(days=7)
    com = coming(W, after)
    com += [dict(x, raw=x["title"], url=x["sources"][0]["url"], kind=x["for"], at={d: x["time"] for d in x["dates"] if d >= after.isoformat()})
            for x in W.get("coming", []) if max(x["dates"]) >= after.isoformat()]
    regular = weekly(W, monday, rows, com)
    said = {x.get("fromshow") for x in regular} | {r["raw"] for r in com for x in W.get("weekly", []) if _rx(x["match"]).search(r["raw"])}
    url = site_url + L["path"]
    alt_en, alt_es = site_url + U["en"]["path"], site_url + U["es"]["path"]
    upto = (after + timedelta(weeks=WEEKS_AHEAD)).isoformat()
    c.update(dates=dates, upto=(f'{L["long_months"][int(upto[5:7]) - 1]}'))
    jsonld = json.dumps({"@context": "https://schema.org", "@type": "CollectionPage", "name": L["title"], "url": url,
                         "inLanguage": lang, "isPartOf": {"@type": "WebSite", "name": "PV Gays", "url": site_url},
                         "about": {"@type": "Place", "name": "Puerto Vallarta, Jalisco, Mexico"},
                         "hasPart": [ld_event(e, url, site_url) for e in rows]}, ensure_ascii=False)
    sec = lambda sid, h, k, body: (f'<section id="{sid}"><div class="wrap"><div class="sh"><h2>{h}</h2></div>'
                                   f'<p class="kick">{k}</p>{body}</div></section>') if body else ""
    grid = lambda xs: f'<div class="grid">{"".join(card(x, L, tr) for x in xs)}</div>' if xs else ""
    langsw = (f'<nav class="lang" aria-label="Language"><a href="{"./" if lang == "en" else L["other"]}" hreflang="en" lang="en"'
              f'{" aria-current=\"page\"" if lang == "en" else ""}>EN</a><a href="{"./" if lang == "es" else L["other"]}" hreflang="es" '
              f'lang="es"{" aria-current=\"page\"" if lang == "es" else ""}>ES</a></nav>')

    # the one-line advice, only while every night it names is on this page
    cal, pick = W.get("callout") or {}, ""
    named = [x for x in regular if x["name"] in cal.get("needs", [])]
    if cal and len(named) == len(cal["needs"]):
        off, new = [x for x in named if x.get("seen")], max(x.get("since") or "" for x in named)
        d = date.fromisoformat(new) if new else None
        since = "" if not d else f' from {L["long_months"][d.month - 1]} {d.day}' if lang == "en" else f' desde el {d.day} de {L["long_months"][d.month - 1]}'
        pick = (f'<div class="pick"><h3>{esc(say(cal, "title", L, tr))}</h3><p>{esc(say(cal, "text", L, tr).format(since=since))}</p>'
                + (f'<p>{esc(L["pick_missing"].format(name=say(off[0], "name", L, lambda s: s)))}</p>' if off else "") + "</div>")
    by_day = {}
    for e in rows:
        by_day.setdefault(e["date"], []).append(e)
    this = (f'<div data-today="{esc(L["today"])}">' + "".join(day_block(d, es, L, tr, W) for d, es in sorted(by_day.items()))
            + f'<p class="none" id="over" hidden>{L["week_over"]}</p></div>') if rows else f'<p class="none">{L["s_week_none"]}</p>'
    every = "".join(weekly_block(wd, [x for x in regular if x["wd"] == wd], L, tr) for wd in range(7) if any(x["wd"] == wd for x in regular))
    months = {}
    for r in sorted((r for r in com if r["kind"] == "stage" and r["raw"] not in said), key=lambda r: (min(r["at"]), hhmm(r["at"][min(r["at"])]), r["title"])):
        months.setdefault(min(r["at"])[:7], []).append(r)
    ahead = "".join(f'<div class="month"><h3 class="sub">{L["on_stage"].format(m=L["long_months"][int(ym[5:]) - 1])}</h3><ul class="shows">{"".join(show_row(r, L, tr) for r in rs)}</ul></div>'
                    for ym, rs in sorted(months.items()))
    big = nights(W, com, after, L, tr)
    singers = "".join(headliner(x, rows, com, L, tr) for x in W.get("headliners", []))
    body = (
        f'<header class="topbar"><div class="wrap"><a class="brand" href="{L["root"]}">PV <span class="g">GAYS</span></a>'
        f'{SN.links(lang, "women")}{langsw}</div></header>'
        f'<div class="papel-top" aria-hidden="true">{papel}</div>'
        f'<section class="hero" style="border-top:0"><div class="wrap">'
        f'<h1>{L["h1a"]}<br><em>{L["h1b"]}</em></h1><p class="lede">{L["lede"]}</p>%%JUMP%%</div></section>'
        + sec("week", L["s_week"], L["s_week_k"].format(dates=dates[:1].upper() + dates[1:]), pick + this)
        + sec("weekly", L["s_weekly"], L["s_weekly_k"], every)
        + sec("season", L["s_season"], L["s_season_k"], (f'<div class="grid">{big}</div>' if big else "") + ahead)
        + sec("singers", L["s_singers"], L["s_singers_k"], f'<div class="grid">{singers}</div>' if singers else "")
        + sec("spots", L["s_spots"], L["s_spots_k"], grid(active("spots")))
        + sec("groups", L["s_groups"], L["s_groups_k"], grid(active("groups")))
        + sec("welcome", L["s_welcome"], L["s_welcome_k"], grid(active("welcoming")))
        + sec("menonly", L["s_men"], L["s_men_k"], (f'<p class="insight">{esc(L["insight"].format(**c))}</p><ul class="men">{"".join(men_row(x, L, tr) for x in W.get("men_only", []))}</ul>'
                                                    f'<p class="checked">{L["checked"].format(d=checked)}</p><p class="send">{L["send"].format(submit="/submit/" if lang == "en" else "/es/enviar/")}</p>'
                                                    if W.get("men_only") else ""))
        + f'<footer><div class="wrap">{L["foot"]} <a href="{L["root"] + ("" if lang == "en" else "es/")}">{L["back"]}</a> · <a href="/{"privacy/" if lang == "en" else "es/privacidad/"}">{"Privacy" if lang == "en" else "Privacidad"}</a></div></footer><script>{JS}</script>')
    body = body.replace("%%JUMP%%", SN.jump(lang, [(a, b) for a, b in L["nav"] if f'<section id="{a}">' in body]))
    desc = L["desc"].format(**c)
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">' + GA4 +
            f'<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'<title>{esc(L["title"])} · PV Gays</title><meta name="description" content="{esc(desc)}">'
            f'<link rel="canonical" href="{url}"><link rel="alternate" hreflang="en" href="{alt_en}">'
            f'<link rel="alternate" hreflang="es" href="{alt_es}"><link rel="alternate" hreflang="x-default" href="{alt_en}">'
            f'<link rel="icon" href="{L["root"]}favicon.svg" type="image/svg+xml"><meta name="theme-color" content="#0b0a0f">'
            f'<meta property="og:type" content="website"><meta property="og:site_name" content="PV Gays">'
            f'<meta property="og:locale" content="{L["locale"]}"><meta property="og:title" content="{esc(L["title"])}">'
            f'<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{url}">'
            f'<meta property="og:image" content="{SC.url(site_url, lang, L["title"])}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">'
            f'<script type="application/ld+json">{jsonld}</script>'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link href="https://fonts.googleapis.com/css2?family=Anton&family=Hanken+Grotesk:wght@400;500;600;700&family=Cormorant+Garamond:ital,wght@0,500;1,500;1,600&display=swap" rel="stylesheet">'
            f"<style>{CSS}</style><style>{SN.CSS}</style></head><body>{body}</body></html>")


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
    rows, com = week_rows(week, W), coming(W, win[0] + timedelta(days=7))
    for k in ("spots", "season", "groups", "welcoming", "men_only", "headliners", "weekly", "monthly", "coming", "shows"):
        for x in W.get(k, []):
            for f in ("what", "when", "where", "price"):
                if not x.get(f + "_es"):
                    T.want(x.get(f), [x.get("name") or x.get("title")])
    for e in rows:
        T.want(e.get("time_label"))
        T.want(LN.price_norm(e.get("price") or ""))
    T.run()
    _TT.update(ES.titles_es([(e["title"], e.get("venue")) for e in rows] + [(r["title"], r["venue"]) for r in com if not r.get("rx")]))  # the same Spanish title the Spanish home page shows
    checked = W.get("checked", "")
    out = []
    for lang in ("en", "es"):
        tr = (lambda s: s) if lang == "en" else (lambda s: T.get(s) if s else s)
        d_ = date.fromisoformat(checked) if checked else None
        ck = (f'{U[lang]["months"][d_.month - 1]} {d_.day}, {d_.year}' if lang == "en" else
              f'{d_.day} de {U[lang]["long_months"][d_.month - 1]} de {d_.year}') if d_ else ""
        html = page(lang, week, W, master, dates[lang], tr, papel_fn("lz" + lang, colors=LESBIAN_FLAG), site_url, ck, win[0])
        p = os.path.join(HERE, "docs", *U[lang]["path"].strip("/").split("/"), "index.html")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(html)
        out.append(f'{U[lang]["path"]} {len(html) // 1024} KB')
    c = counts(week, W, master)
    return f'lesbian page: {", ".join(out)}; this week {c["n_women"]} for women and {c["n_stage"]} led by one, {len(com)} shows ahead, men-only {c["n_men"]}'


# ---------------------------------------------------------------- the page's own check
_MON = {m: i + 1 for L in U.values() for m, i in zip(L["long_months"] + L["months"], list(range(12)) * 2)}


def past_dates(text, today):
    """Dates written in a sentence that are already over ("the last was November 27 to 29", "el 7 de enero")."""
    out = []
    for m in re.finditer(r"\b([A-Za-z]{3,10})\.? (\d{1,2})\b(?:, (20\d\d))?|\b(\d{1,2}) de ([a-z]{4,10})\b(?: de (20\d\d))?", text or ""):
        mon = _MON.get(m.group(1) or m.group(5)) or _MON.get((m.group(1) or m.group(5)).lower())
        day = int(m.group(2) or m.group(4))
        if not mon or not 1 <= day <= 31:
            continue
        y = m.group(3) or m.group(6) or next(iter(re.findall(r"\b20\d\d\b", (text or "")[m.end():])), "")  # "Oct 24 to 31, 2027"
        try:
            d = date(int(y), mon, day) if y else min((date(today.year + k, mon, day) for k in (-1, 0, 1)), key=lambda d: abs((d - today).days))
        except ValueError:
            continue
        if d < today:
            out.append(m.group(0))
    return out


def check(today=None):
    """Exit 1 only for a page that is broken or untrue. A fact that is getting old is a NOTE: the weekly run works those, and
    one of them must never hold up the whole site."""
    import week as WK
    today = today or WK.today_pv()
    W, bad, old = load(), [], []
    for k in ("weekly", "monthly", "performers", "headliners", "coming", "season", "spots", "groups", "welcoming", "men_only"):
        for x in W.get(k, []):
            name = x.get("name") or x.get("title")
            if not (x.get("sources") or [{}])[0].get("url") or not x["sources"][0].get("quote"):
                bad.append(f"{k}: {name} has no source with a quote")
            for f in ("what", "what_es", "when", "when_es"):
                for d in ([] if x.get("past_ok") else past_dates(x.get(f), today)):
                    old.append(f"{k}: {name} still says {d!r} ({f}), which is over")
            for s in x.get("sources", []):
                if k in ("weekly", "monthly", "groups") and s.get("date") and (today.year * 12 + today.month) - (int(s["date"][:4]) * 12 + int(s["date"][5:7])) > 9:
                    old.append(f"{k}: {name}'s source is from {s['date']}, old for something we send people to")
    if any(x["name"] == "Elixir Mixology Bar" and x.get("women_focus") in WOMEN_RUN for x in W.get("spots", [])):
        bad.append("Elixir is filed as run by women again; two men bought it in July 2026")
    if W.get("checked") and (today - date.fromisoformat(W["checked"])).days > 45:
        old.append(f"the list was last checked {W['checked']}; run tools/check_women.py and read what changed")
    for lang, L in U.items():
        p = os.path.join(HERE, "docs", *L["path"].strip("/").split("/"), "index.html")
        t = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
        for sid in ("week", "weekly", "season", "singers", "spots", "groups", "welcome", "menonly"):
            if f'<section id="{sid}">' not in t:
                bad.append(f"/{L['path']}: the {sid} section is missing")
        n = len(set(re.findall(r'<li class="show [^"]*" data-d', t))) and t.count('<li class="show ')
        if n < 8:
            bad.append(f"/{L['path']}: only {n} shows ahead; data/ahead.json may not have been read")
        for w in ("undefined", "None ·", "{d}", "{name}", "%%", "()"):
            if w in re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", t):
                bad.append(f"/{L['path']}: {w!r} is on the page")
        for m in re.finditer(r"(?i)(lesbian-owned|dueñas lesbianas)[^<]{0,80}elixir|elixir[^<]{0,80}(is lesbian-owned|dueñas lesbianas)", t):
            bad.append(f"/{L['path']}: says {m.group(0)[:70]!r}")
    for b in old:
        print("NOTE", b)
    for b in bad:
        print("FAIL", b)
    print("women's page: " + (f"{len(bad)} problems" if bad else "every section is there and every fact has a source" + (f", {len(old)} to freshen" if old else ", nothing on it is over")))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(check())
