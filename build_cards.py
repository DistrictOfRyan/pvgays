"""PV Gays weekly social cards for the week in week.py (picks from data/picks/<monday>.json, see picks.py).

Same shape as the Tulsa Gays carousel: a cover with the event of the week, one card per day with three picks
(the day's top pick boxed, drawn in start-time order so the box lands wherever the pick falls), and a closing card.
Every event is referenced by its id in data/week_events.json; titles, times, venues and prices are read from that
record. The only hand-written text is the one-line pitch, and each pitch says only what the event's own listing says
(check_cards.py live re-reads each listing page before the cards are shown to anyone).

  python build_cards.py            -> cards/cards.html + cards/cards.json
  PV_LANG=es python build_cards.py -> cards/es/ (the Spanish set: same picks, the pitches from data/i18n/es.json)
"""
import html, json, os, re, sys
from datetime import date
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
LANG = "es" if os.environ.get("PV_LANG") == "es" else "en"
OUT = os.path.join(HERE, "cards", "es") if LANG == "es" else os.path.join(HERE, "cards")
sys.path.insert(0, HERE)
import week as WK  # noqa: E402
import picks as PK  # noqa: E402
import es as ESL  # noqa: E402
import special as SP  # noqa: E402
import spoken as SPK  # noqa: E402
START = WK.week_start()
DAYS7 = [d.isoformat() for d in WK.window()]
WEEK = [e for e in json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8")) if e["date"] in DAYS7]
BY_ID = {e["id"]: e for e in WEEK}
JUDGE = SP.Judge(json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8")))  # why each event is worth this week
PFILE = PK.for_lang(PK.load(), LANG)  # the Spanish slides have their own three a day and their own five (2027-01-01)
if not PFILE:
    raise SystemExit("no picks file for %s: run `python picks.py --draft` first, then edit it" % START)
# (id, display title or None, venue line or None, pitch, top pick)
PICKS = {d: [(p["id"], p.get("title"), p.get("venue"), p["pitch"], bool(p.get("top"))) for p in rows]
         for d, rows in PFILE["days"].items()}
# the edited day's headline and its Spanish, by event (picks.edited)
EDIT = {p["id"]: p for rows in PFILE["days"].values() for p in rows if p.get("hook")}

# plain words that read as a ladder without a key, the same as the site (2026-12-11: "Bien queer" and "Abierto" needed one)
TIERS = ([(5, "Totalmente gay"), (4, "Mayoría queer"), (3, "Amigable LGBT+"), (2, "Público mixto"), (1, "No es queer")]
         if os.environ.get("PV_LANG") == "es" else
         [(5, "Totally gay"), (4, "Mostly queer"), (3, "Queer-friendly"), (2, "Mixed crowd"), (1, "Not queer")])
VENUE_FIX = {"The Palm Cabaret and Bar": "The Palm Cabaret", "Sanctuary - PV": "Sanctuary", "Pez Luna": "Pez Luna, La Vena"}
DOW = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ES = LANG == "es"
TR = ESL.Translator() if ES else None
tr = TR.get if ES else (lambda s: s)
TITLES = {}  # the Spanish titles the site uses, filled in build() (2026-12-31: "Drag Race season 19 premiere" sat on a Spanish slide)


def ttl(t):
    """A title in this set's language. A proper name stays as it is; a description reads as on the site."""
    return WK.plain_title(ESL.title_es(t, TITLES) if ES else t) if t else t


S = {  # the card chrome, by hand in both languages
    "eyebrow": ("Your queer week in Puerto Vallarta", "Tu semana queer en Puerto Vallarta"),
    "lede": ("<b>{total}</b> events this week, from {hosts} calendars. Here are the three we'd pick each day.",
             "<b>{total}</b> eventos esta semana, de {hosts} calendarios. Aquí van los tres que elegiríamos cada día."),
    "eotw": ("Event of the week", "Evento de la semana"),
    "top": ("Top pick", "El favorito"),
    "not_weekly": ("Special this week", "Lo especial de la semana"),
    "cover_more": ("<b>{total}</b> events this week. Swipe for every day.", "<b>{total}</b> eventos esta semana. Desliza para ver cada día."),
    "day_eyebrow": ("PV Gays · the week", "PV Gays · la semana"),
    "legend": ("How queer it is, not how good it is", "Qué tan queer es, no qué tan bueno es"),
    "more": ("<b>+{more}</b> more {dow} in the full guide", "<b>+{more}</b> más del {dow} en la guía"),
    "close_eyebrow": ("That's the week", "Así va la semana"),
    "big": ("<b>{total}</b> events.<br><b>{hosts}</b> calendars.<br><em>One list.</em>",
            "<b>{total}</b> eventos.<br><b>{hosts}</b> calendarios.<br><em>Una lista.</em>"),
    "close_lede": ("Every drag show, pool party, bingo night and support group we could find from Monday to Sunday, each one linked to the page it came from.",
                   "Cada show de drag, pool party, noche de bingo y grupo de apoyo que encontramos de lunes a domingo, cada uno con el enlace a la página de donde salió."),
    # every listing read is accounted for, so the numbers on the card add up to {raw} (2026-12-11 review: 31 were missing)
    "fine": ("We read {raw} listings to get here. {promo} were ads, or tours and classes at places that aren't queer. {dup} were the same event "
             "listed twice, {hh} were happy hours with no posted end time or special, and {other} were venue pages, booking pages, "
             "online-only or a daily tour we list once.",
             "Leímos {raw} anuncios para llegar aquí. {promo} eran promociones, o tours y clases en lugares que no son queer. {dup} eran el mismo "
             "evento publicado dos veces, {hh} eran happy hours sin hora de cierre ni promoción publicada, y {other} eran páginas de un lugar, "
             "de reservas, eventos en línea o un tour diario que listamos una vez."),
    "send": ("Save this. Send it to whoever lands Thursday.", "Guárdala. Mándasela a quien llega el jueves."),
}
L = lambda k: S[k][1 if ES else 0]

esc = html.escape
SEAHORSE = ('<svg viewBox="0 0 24 32" aria-hidden="true"><path fill="currentColor" fill-rule="evenodd" d="M9 3C11 1.2 14.2 1.4 15.4 3.6L20.6 4.6C21.4 4.8 21.4 5.9 20.6 6.1L15.6 7.2C15.4 8.6 14.6 9.8 13.6 10.6C16.4 12 17.6 14.8 17 17.8C16.4 20.6 14 22.6 11.4 23.4C10.2 23.8 9.6 24.8 10.2 25.8C10.8 26.8 12.4 26.8 13 25.8C13.4 25.2 14.4 25.4 14.4 26.2C14.4 28.4 12.2 29.8 10 29.4C7.4 29 6.2 26.4 7 24.2C7.6 22.6 8.8 21.6 9.8 20.6C11.2 19.2 11.4 17 10 15.6C8.6 14.2 7.4 12.4 7.6 10.4L6 9.2C5.4 8.8 5.8 7.8 6.6 8L7.8 8.2C7.6 6.2 7.8 4.2 9 3ZM12.2 4.2A1.1 1.1 0 1 0 12.21 4.2Z"/>'
            '<path fill="currentColor" d="M9.6 14.8L5.4 15.2L5.8 17.2L9.9 16.9ZM9.9 17.6L6 18.4L6.6 20.2L9.8 19.4Z"/></svg>')


def horses(n, big=False):
    lab = dict(TIERS)[n]
    icons = "".join(f'<i class="{"on" if k < n else "off"}">{SEAHORSE}</i>' for k in range(5))
    return f'<span class="sh s{n}{" big" if big else ""}">{icons}<b>{esc(lab)}</b></span>'


def host(u):
    return urlparse(u).hostname.replace("www.", "")


def best_source(e):  # the venue's own page when there is one, else the first listing
    own = [u for u in e["sources"] if not re.search(r"gayguidevallarta|gaypv|eventbrite|allevents|showmepv|meetup|outandabout", u)]
    return (own or e["sources"])[0]


def papel(seed, day=None):
    """A string of papel picado across the top: pink and cream flags with cut-out stars and a zigzag band. December only;
    from December 26 to January 3 the flags spell the new year between firework bursts. A day's card goes by its own date."""
    season = WK.season(day) if day else WK.week_season()
    if not season:
        return '<svg class="papel" viewBox="0 0 1080 130" aria-hidden="true" data-season=""></svg>'
    yr = str(WK.new_year(day or WK.window()[3]))
    n, W = 12, 1080
    sag = lambda x: 16 + 22 * (1 - ((x / W) * 2 - 1) ** 2)  # the string droops in the middle
    flags = []
    for i in range(n):
        w = W / n
        x0, fw, fh = i * w + 7, w - 14, 66
        y0 = sag(x0 + fw / 2)
        cx, cy = x0 + fw / 2, y0 + 36
        col = "var(--pink)" if (i + seed) % 2 == 0 else "var(--cream)"
        zig = "".join(f'<path d="M{x0 + 6 + k * (fw - 12) / 5:.1f},{y0 + 7:.1f} l{(fw - 12) / 10:.1f},8 l{(fw - 12) / 10:.1f},-8 Z"/>' for k in range(5))
        star = (f'<rect x="{cx - 10:.1f}" y="{cy - 10:.1f}" width="20" height="20"/>'
                f'<rect x="{cx - 10:.1f}" y="{cy - 10:.1f}" width="20" height="20" transform="rotate(45 {cx:.1f} {cy:.1f})"/>')
        dots = "".join(f'<circle cx="{cx + dx:.1f}" cy="{cy:.1f}" r="2.6"/>' for dx in (-fw * .38, fw * .38))
        burst = season == "new-year" and i % 6 in (0, 5)
        if burst:
            star, dots = WK.burst(cx, cy + 2, 20, "#0b0a0f"), ""
        elif season == "new-year":
            star, dots = (f'<text x="{cx:.1f}" y="{cy + 21:.1f}" text-anchor="middle" font-family="Anton,Impact,sans-serif" '
                          f'font-size="42">{yr[i % 6 - 1]}</text>'), ""
        edge = " ".join(f"L{x0 + fw * k / 8:.1f},{y0 + fh - (6 if k % 2 else 0):.1f}" for k in range(8, -1, -1))
        flags.append(f'<g><path d="M{x0:.1f},{y0:.1f} L{x0 + fw:.1f},{y0:.1f} {edge} Z" fill="{col}" fill-opacity=".92"/>'
                     f'<g fill="#0b0a0f">{zig}{star}{dots}</g>' + ("" if season == "new-year" else f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{col}"/>') + '</g>')
    string = " ".join(f"L{k * W / 48:.1f},{sag(k * W / 48):.1f}" for k in range(49))
    return (f'<svg class="papel" viewBox="0 0 1080 130" aria-hidden="true" data-season="{season}"><path d="M{string[1:]}" fill="none" '
            f'stroke="var(--cream)" stroke-opacity=".45" stroke-width="1.6"/>{"".join(flags)}</svg>')


SKY = open(os.path.join(HERE, "docs", "skyline.svg"), encoding="utf-8").read().replace('class="pv-skyline"', 'class="sky"')


def hook_of(e):
    x = EDIT.get(e["id"]) or {}
    return x.get("hook_es" if ES else "hook") or ""


def tongue(e):
    """"en inglés" or "in Spanish", when it is known and these readers may not speak it."""
    return esc(SPK.label(SPK.of(e["title"], e.get("venue")), LANG))


def ev_block(e, title, venue, pitch, top):
    """With a headline the reason to go is the big type and the event's name stands under it (2026-12-31, the owner: "very dry and boring")."""
    hook = hook_of(e)
    price = tr(e["price"] or "")
    m = WK.clock(e["time_label"])
    tl_html = f'<b>{m[0]}</b><small>{m[1].upper()}</small>' if m else esc(e["time_label"])
    v = venue or VENUE_FIX.get(e["venue"], e["venue"])
    why = JUDGE.label(e, LANG)
    return (f'<article class="ev{" top" if top else ""}" data-id="{esc(e["id"])}">'
            f'{"<span class=tag>%s</span>" % L("top") if top else ""}'
            f'<div class="tm">{tl_html}</div><div class="bd">{f"<div class=\'why w{JUDGE.tier(e)}\'>{esc(why)}</div>" if why else ""}<h3>{esc(hook or title)}</h3>{f"<div class=nm>{esc(title)}</div>" if hook else ""}'
            f'<div class="where">{esc(v)}{(" · " + esc(price)) if price else ""}{" · " + tongue(e) if tongue(e) else ""}</div>'
            f'<p>{esc(pitch)}</p><div class="meta">{horses(e["score"])}<span class="src">{esc(host(best_source(e)))}</span></div></div></article>')


def five():
    """The week's specials for the cover, best first: (event, title, venue, reason, the checked line)."""
    out = []
    for e, x in PK.specials(PFILE, list(BY_ID.values()), JUDGE):
        venue = x.get("venue") or PK.VENUES.get(e["venue"]) or VENUE_FIX.get(e["venue"], e["venue"])
        short = (x.get("short_es") if ES else x.get("short")) or ""
        out.append((e, ttl((x.get("title") or e["title"]).strip(" .:-")), venue, JUDGE.tag(e, LANG), short))
    return out


# The caption opens with one event and one question a reader can answer, never a list (2026-12-30: Meta's own advice for the
# page, and the owner said yes). Nine questions, turned over by the week, so one takes nine weeks to come back.
ASK = [("Who are you taking?", "¿Con quién vas?"), ("Front row or back by the bar?", "¿Primera fila o cerca de la barra?"),
       ("Who's your plus-one?", "¿A quién te llevas?"), ("What are you wearing?", "¿Qué te vas a poner?"),
       ("Dinner before or drinks after?", "¿Cena antes o tragos después?"), ("Who are you saving a seat for?", "¿A quién le apartas lugar?"),
       ("Who needs to be talked into it?", "¿A quién hay que convencer?"), ("Which friend always says maybe?", "¿Qué amigo siempre dice \u201ca ver\u201d?"),
       ("Early, or fashionably late?", "¿Llegas temprano o a la hora vallartense?")]
SOLEMN = re.compile(r"vigil|memorial|remembrance|in memory|velada|homenaje p[oó]stumo|d[ií]a de la memoria", re.I)


def opener(title, venue, why, day, monday, es=ES):
    """One sentence about the week's best event and one question. A memorial gets the sentence and no question."""
    d = day.weekday()
    w, dow = (why or "").lower(), ESL.DOW[d] if es else DOW[d]
    if es:
        line = ("%s se estrena el %s en %s." if "noche de estreno" in w else "%s está en su semana de estreno: el %s en %s." if "semana de estreno" in w else "%s es solo una noche: el %s en %s." if "solo una noche" in w
                else "Última fecha a la venta de %s, el %s en %s." if "ltima fecha" in w else "%s es el %s en %s.") % (title, dow, venue)
    else:
        line = ("%s opens %s at %s." if "opening night" in w else "%s is in its opening week, %s at %s." if "opening week" in w else "%s is one night only, %s at %s." if "one night only" in w
                else "Last date on sale for %s, %s at %s." if "last date" in w else "%s is %s at %s.") % (title, dow, venue)
    return line if SOLEMN.search(title) else line + " " + ASK[(monday.toordinal() // 7) % len(ASK)][1 if es else 0]


def day_of(e):
    d = date.fromisoformat(e["date"])
    return "%s %d" % (ESL.DOW[d.weekday()].capitalize(), d.day) if ES else "%s %d" % (DOW[d.weekday()], d.day)


def cover_list(rows, total):
    """The cover names the best one and lists the rest, each with why and when."""
    out = []
    for n, (e, title, venue, why, short) in enumerate(rows):
        t = WK.clock(e["time_label"])
        when = "%s, %s %s" % (day_of(e), t[0], t[1].upper()) if t else day_of(e)
        long = " long" if len(title) > 36 else ""   # two lines of the big type push the last line of the cover off the picture (2027-01-01, the Spanish one)
        out.append(f'<li class="{"best" + long if n == 0 else ""}"><div class="why w2">{esc(why)} · {esc(when)}</div><h3>{esc(title)}</h3>'
                   f'<div class="where">{esc(venue)}{" · " + tongue(e) if tongue(e) else ""}</div>{f"<p>{esc(short)}</p>" if n == 0 and short else ""}</li>')
    return (f'<div class="nw">{L("not_weekly")}</div><ol class="five">{"".join(out)}</ol>'
            f'<p class="count">{L("cover_more").format(total=total)}</p>')


def build():
    os.makedirs(OUT, exist_ok=True)
    cards, manifest = [], []
    days = sorted(PICKS)
    E = dict(PFILE["eotw"])
    eotw = BY_ID[E["id"]]
    if ES:  # the pitches come from the translation cache the site build fills; anything new is translated here
        TR.want(E.get("pitch"), [E.get("title")])
        TR.want(E.get("where"), [VENUE_FIX.get(eotw["venue"], eotw["venue"]), "Pez Luna", "La Vena"])
        for rows in PICKS.values():
            for pid, t_, v_, p_, top_ in rows:
                if not EDIT.get(pid):  # an edited day brings its own Spanish
                    TR.want(p_, [t_ or BY_ID[pid]["title"]])
                TR.want(BY_ID[pid]["price"])
        TR.run()
        E["pitch"], E["where"] = tr(E.get("pitch")), tr(E.get("where"))
        TITLES.update(ESL.titles_es([(t_ or BY_ID[pid]["title"], v_ or BY_ID[pid]["venue"]) for rows in PICKS.values() for pid, t_, v_, _, _ in rows]
                                    + [((x.get("title") or e["title"]).strip(" .:-"), e["venue"]) for e, x in PK.specials(PFILE, list(BY_ID.values()), JUDGE)]
                                    + [(E.get("title") or eotw["title"], eotw["venue"])]))
    et = ttl(E.get("title") or eotw["title"])
    eh = esc(et.split(": ", 1)[0]) + (": <em>%s</em>" % esc(et.split(": ", 1)[1]) if ": " in et else "")
    ed = date.fromisoformat(eotw["date"])
    ewhere = E.get("where") or ("%s · %s %d de %s · %s" % (VENUE_FIX.get(eotw["venue"], eotw["venue"]), ESL.DOW[ed.weekday()],
                                                            ed.day, ESL.MON3[ed.month - 1], eotw["time_label"]) if ES else
                                "%s · %s, %s %d · %s" % (VENUE_FIX.get(eotw["venue"], eotw["venue"]), DOW[ed.weekday()],
                                                        WK.MONTH_ABBR[ed.month - 1], ed.day, eotw["time_label"]))
    total = len(WEEK)
    hosts = len({host(u) for e in WEEK for u in e["sources"]})
    # cover: this week's specials, or the event of the week when nothing can be proven special
    best = five()
    if best:
        cards.append(f'''<section class="card cover list" id="c0">{papel(0)}
  <div class="eyebrow">{L("eyebrow")}</div>
  <h1 class="wm">PV <span>Gays</span></h1>
  <div class="dates">{esc(ESL.week_label(WK.window()) if ES else WK.label())}</div>
  {cover_list(best, total)}
  {SKY}
</section>''')
    else:
        cards.append(f'''<section class="card cover" id="c0">{papel(0)}
  <div class="eyebrow">{L("eyebrow")}</div>
  <h1 class="wm">PV <span>Gays</span></h1>
  <div class="dates">{esc(ESL.week_label(WK.window()) if ES else WK.label())}</div>
  <p class="lede">{L("lede").format(total=total, hosts=hosts)}</p>
  <div class="eotw"><span class="tag">{L("eotw")}</span>
    <h2>{eh}</h2>
    <div class="where">{esc(ewhere)}</div>
    <p>{esc(E["pitch"])}</p>
    <div class="meta">{horses(eotw["score"])}<span class="src">{esc(host(best_source(eotw)))}</span></div></div>
  <div class="legend"><span class="lt">{L("legend")}</span>{"".join(f'<div>{horses(n)}</div>' for n, _ in sorted(TIERS))}</div>
  {SKY}
</section>''')
    manifest.append({"card": "cover", "events": [r[0]["id"] for r in best] or [eotw["id"]],
                     "why": [r[3] for r in best]})
    for i, d in enumerate(days):
        dt = date.fromisoformat(d)
        rows = [(BY_ID[pid], ttl(t or BY_ID[pid]["title"]), v, (EDIT.get(pid) or {}).get("pitch_es") or tr(p) if ES else p, top) for pid, t, v, p, top in PICKS[d]]
        rows.sort(key=lambda r: WK.night_key(r[0]["start_time"]))  # time order; the box goes wherever the pick falls
        more = sum(1 for e in WEEK if e["date"] == d) - len(rows)
        cards.append(f'''<section class="card day" id="c{i + 1}">{papel(i + 1, date.fromisoformat(d))}
  <header><div class="eyebrow">{L("day_eyebrow")}</div><h2 class="dow{' acc' if ES and ESL.DOW[dt.weekday()][:2] in ('mi', 'sá') else ''}">{ESL.DOW[dt.weekday()].capitalize() if ES else DOW[dt.weekday()]}</h2>
  <div class="dd">{ESL.md(dt) if ES else "%s %d" % (WK.MONTHS[dt.month - 1], dt.day)}</div></header>
  <div class="evs">{"".join(ev_block(*r) for r in rows)}</div>
  <footer><span>{L("more").format(more=more, dow=ESL.DOW[dt.weekday()] if ES else DOW[dt.weekday()])}</span><span class="wm-s">PV <i>Gays</i></span></footer>
  {SKY}
</section>''')
        manifest.append({"card": DOW[dt.weekday()].lower(), "date": d, "more": more,
                         "events": [r[0]["id"] for r in rows], "top": [r[0]["id"] for r in rows if r[4]][0],
                         "why": [JUDGE.label(r[0], LANG) for r in rows],
                         "copy": [{"id": r[0]["id"], "title": r[1], "pitch": (hook_of(r[0]) + " " + r[3]).strip(), "hook": hook_of(r[0])} for r in rows]})
    stats = json.load(open(os.path.join(HERE, "data", "week_stats.json"), encoding="utf-8"))
    dup = stats["merged_duplicates"]  # merge_week counts both kinds of duplicate
    cards.append(f'''<section class="card close" id="c8">{papel(8)}
  <div class="eyebrow">{L("close_eyebrow")}</div>
  <h2 class="big">{L("big").format(total=total, hosts=hosts)}</h2>
  <p class="lede">{L("close_lede")}</p>
  <p class="fine">{L("fine").format(raw=stats["raw"], promo=stats["promo_or_not_queer"], dup=dup, hh=stats.get("hh_incomplete", 0), other=stats["raw"] - stats["kept"] - stats["promo_or_not_queer"] - dup - stats.get("hh_incomplete", 0))}</p>
  <p class="send">{L("send")}</p>
  {SKY}
</section>''')
    manifest.append({"card": "closing", "events": []})
    page = open(os.path.join(HERE, "cards_template.html"), encoding="utf-8").read().replace("%%CARDS%%", "\n".join(cards))
    if ES:
        page = page.replace('<html lang="en">', '<html lang="es" class="es">')
    open(os.path.join(OUT, "cards.html"), "w", encoding="utf-8").write(page)
    json.dump(manifest, open(os.path.join(OUT, "cards.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # the post's caption, in the card set's language (Spanish goes out in the morning, English that evening)
    where = ewhere.split(" · ")[0]
    lead = ("Evento de la semana: %s, en %s. %s" if ES else "Event of the week: %s, at %s. %s") % (et, where, E["pitch"])
    if best:
        lead = "%s: %s." % (L("not_weekly"), "; ".join("%s (%s, %s%s), %s" % (title, why.lower(), day_of(e).lower() if ES else day_of(e), ", " + html.unescape(tongue(e)) if tongue(e) else "", venue)
                                                    for e, title, venue, why, _ in best))
    top = (best[0][1], best[0][2], best[0][3], best[0][0]["date"]) if best else (et, where, "", eotw["date"])
    first = opener(*top[:3], date.fromisoformat(top[3]), WK.window()[0])
    if ES:
        cap = (f"{first}\n\nTu semana queer en Puerto Vallarta, {ESL.week_label(WK.window()).lower()}. 🌴\n\n"
               f"{total} eventos de {hosts} calendarios, y estos son los tres que elegiríamos cada día. "
               f"{lead}\n\n"
               f"Desliza para ver toda la semana y encuentra los {total} en pvgays.com/es (link en la bio).\n\n"
               "#PuertoVallarta #VallartaGay #GayPV #ZonaRomantica #LGBTQ #OrgulloLGBT")
    else:
        cap = (f"{first}\n\nYour queer week in Puerto Vallarta, {WK.label()}. 🌴\n\n"
               f"{total} events from {hosts} calendars, and these are the three we'd pick each day. "
               f"{lead}\n\n"
               f"Swipe through the week, then find all {total} at pvgays.com (link in bio).\n\n"
               "#PuertoVallarta #GayPV #VallartaGay #ZonaRomantica #LGBTQ #GayMexico")
    open(os.path.join(OUT, "caption.txt"), "w", encoding="utf-8").write(cap + "\n")
    print(f"{len(cards)} cards -> {os.path.relpath(OUT, HERE)}/cards.html")


if __name__ == "__main__":
    build()
