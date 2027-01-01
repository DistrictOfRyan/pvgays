"""Build the PV Gays site: one self-contained docs/index.html plus a CSV and markdown master list.

Inputs: template.html, app.js, site/skyline.svg, data/pv_master.json, data/pv_sources.json, data/deep_picks.json.
Every number in the copy below is computed from those files at build time, never typed in.
"""
import csv
import datetime
import json
import sys
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(BASE, "docs")
sys.path.insert(0, BASE)
import week as WK  # noqa: E402
import blocklist as BL  # noqa: E402  data/blocklist.json, the last guard before any page
import picks as PK  # noqa: E402
import areas as AR  # noqa: E402
import es as ES  # noqa: E402
import site_nav as SN  # noqa: E402  the one menu
SECTIONS = ["Bars & clubs", "Shows, cabaret & live music", "Beaches & pool parties", "Stays & day passes", "On the water",
            "Outdoors & active", "Arts & culture", "Food & brunch", "Wellness", "Women, trans & nonbinary",
            "Community, health & groups", "Charity & fundraisers", "Pride, festivals & big weekends", "Shops & makers"]


def rd(*p):
    return open(os.path.join(BASE, *p), encoding="utf-8").read()


def js(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


_NO_MONEY = {"url", "href", "sources", "source", "image", "img", "thumb", "photo", "id", "slug", "key"}


def money(o, skip=frozenset(), k=None):
    """One price form across the page data (round-6/7 review): MX$ for pesos, US$ for dollars."""
    import lines as _LN
    if isinstance(o, str):
        return o if (k in _NO_MONEY or k in skip) else _LN.price_norm(o)
    if isinstance(o, list):
        return [money(x, skip, k) for x in o]
    if isinstance(o, dict):
        return {kk: money(v, skip, kk) for kk, v in o.items()}
    return o


def big_name(m, es=False):
    """The two longest big dates that start inside the month (Bearadise and BeefDip in January), year dropped."""
    inside = [b for b in m["big"] if b["date_start"][:7] == m["ym"]] or m["big"]
    span = lambda b: (datetime.date.fromisoformat(b["date_end"]) - datetime.date.fromisoformat(b["date_start"])).days
    top = sorted(inside, key=lambda b: (-span(b), b["date_start"]))[:2]
    names = [re.sub(r"\s+20\d\d$", "", b["name"].split(" / ")[0]) for b in top]
    return (" y " if es else " and ").join(names)


def ahead_kicker(A, es=False):
    """One factual line from the planner's own numbers: the first month's weekly shows and booked nights."""
    m = A["months"][0]
    mo = int(m["ym"][5:7])
    big = sorted({b["name"] for b in m["big"]})
    rest = bool(m.get("from"))   # what is left of this month
    if es:
        name = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"][mo - 1]
        ask = f"¿Vienes más adelante este mes? Para lo que queda de {name}" if rest else f"¿Planeas venir más adelante en la temporada? Para {name}"
        return (f"{ask} ya hay " + (f"{len(big)} fechas grandes como {big_name(m, True)}, " if big else "")
                + f"{len(m['oneoff'])} shows con fecha fija y {len(m['weekly'])} que se repiten cada semana, según los calendarios de los lugares y de GayGuide Vallarta. Elige un mes.")
    ask = f"Coming later this month? The rest of {WK.MONTHS[mo - 1]}" if rest else f"Coming later in the season? {WK.MONTHS[mo - 1]}"
    return (f"{ask} already has " + (f"{len(big)} big dates like {big_name(m)}, " if big else "")
            + f"{len(m['oneoff'])} shows booked for set nights and {len(m['weekly'])} that run every week, from the venues' own calendars and GayGuide Vallarta's. Pick a month.")


def papel_svg(prefix, W=1600, H=150, period=400, droop=22, base=10, step=92, colors=("var(--pink)", "var(--cream)"), year=""):
    """Papel picado for the page: the same flag as the weekly cards (zigzag band, cut-out star, two dots,
    toothed hem), strung in swags the way they hang over the Zona Romantica's streets. Each flag is
    cut with a mask, so the sky shows through the holes. With year="2027" the flags spell the new year between firework
    bursts, one full year always in the middle, where a phone shows it."""
    import math
    step = 96 if year else step
    FW, FH, T = 76, 78, 7
    body = f"M0,0 L{FW},0 " + " ".join(f"L{FW * k / 10:.1f},{FH - (T if k % 2 else 0)}" for k in range(10, -1, -1)) + " Z"
    zig = "".join(f'<path d="M{6 + k * 64 / 7:.2f},7 l{32 / 7:.2f},7 l{32 / 7:.2f},-7 Z"/>' for k in range(7))
    cx, cy = FW / 2, 40
    star = (f'<rect x="{cx - 11}" y="{cy - 11}" width="22" height="22"/>'
            f'<rect x="{cx - 11}" y="{cy - 11}" width="22" height="22" transform="rotate(45 {cx} {cy})"/>'
            f'<circle cx="{cx}" cy="{cy}" r="5" fill="#fff"/><circle cx="{cx}" cy="{cy}" r="2"/>')
    dots = f'<circle cx="{cx - 25}" cy="{cy}" r="2.6"/><circle cx="{cx + 25}" cy="{cy}" r="2.6"/>'
    mask = (f'<mask id="{prefix}m" maskUnits="userSpaceOnUse" x="-2" y="-2" width="{FW + 4}" height="{FH + 4}">'
            f'<rect x="-2" y="-2" width="{FW + 4}" height="{FH + 4}" fill="#fff"/><g fill="#000">{zig}{star}{dots}</g></mask>')
    if year:
        cuts = {"b": WK.burst(cx, cy + 3, 21, "#000")}
        cuts.update({g: f'<text x="{cx}" y="{cy + 23}" text-anchor="middle" font-family="Anton,Impact,sans-serif" font-size="45">{g}</text>'
                     for g in sorted(set(year))})
        mask = "".join(f'<mask id="{prefix}m{k}" maskUnits="userSpaceOnUse" x="-2" y="-2" width="{FW + 4}" height="{FH + 4}">'
                       f'<rect x="-2" y="-2" width="{FW + 4}" height="{FH + 4}" fill="#fff"/><g fill="#000">{zig}{g}</g></mask>'
                       for k, g in cuts.items())
    sag = lambda x: base + droop * math.sin(math.pi * ((x % period) / period))
    string = "M" + " L".join(f"{x},{sag(x):.1f}" for x in range(0, W + 1, 8))
    n = int(W // step)
    off = (W - n * step) / 2
    flags = []
    for i in range(n):
        xc = off + i * step + step / 2
        col = colors[i % len(colors)]
        which = "" if not year else year[(i - n // 2 + 2) % 6] if (i - n // 2 + 2) % 6 < 4 else "b"
        flags.append(f'<g transform="translate({xc - FW / 2:.1f} {sag(xc) - 3:.1f})"><g class="flag" style="--i:{i}">'
                     f'<use href="#{prefix}b" mask="url(#{prefix}m{which})" fill="{col}"/></g></g>')
    return (f'<svg class="papel" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMin slice" aria-hidden="true" focusable="false">'
            f'<defs><path id="{prefix}b" d="{body}"/>{mask}</defs><path class="pp-string" d="{string}"/>{"".join(flags)}</svg>')


def undash(x, keys=("title", "name", "t")):
    """week.plain_title() on every title the page shows (23 dashes stood on the home page, 2026-12-31). The week's own data keeps the venue's
    spelling: the translations go by it."""
    if isinstance(x, dict):
        return {k: WK.plain_title(v) if k in keys and isinstance(v, str) else undash(v, keys) for k, v in x.items()}
    return [undash(v, keys) for v in x] if isinstance(x, list) else x


def main():
    data = BL.keep(json.loads(rd("data", "pv_master.json")))
    data = [e for e in data if (e.get("until") or "9999") >= datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-6))).date().isoformat()]  # "until" = its last day
    sources = json.loads(rd("data", "pv_sources.json"))
    if isinstance(sources, dict):
        sources = sources.get("sources") or sources.get("sources_found") or []
    picks = json.loads(rd("data", "deep_picks.json"))
    by = {e["id"]: e for e in data}
    import merge_week as _mw
    META = re.compile(r"[^.]*\b(?:[Ss]ources? (?:says?|said)|implied, not stated)\b[^.]*\.\s*")
    WHEN_META = re.compile(r"\s*\((?:year not stated|stated|per )[^)]*\)|;?\s*exact date not stated in source|\s*per an? older listing|^Date not stated; recurrence unknown$")
    MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    POSTED = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2})(?:/\d{1,2})?(?:\s*-\s*(\d{1,2}))?,? (20\d\d)")
    NOTE = re.compile(r"\s*\((?:older listing[^)]*|[A-Z][a-z]{2,8}\.? \d{4} run)\)")
    # Editor's working notes that read as a to-do list to a visitor, rewritten in the reader's voice.
    REWRITE = [
        (r"\(symbol '\$' as published, currency not stated\)", "(currency not stated)"),
        (r";\s*check for December dates", "; December dates not posted yet"),
        (r";\s*no article confirms it is a rename", ""),
        (r";?\s*price conflicting in the source", "; prices vary by listing"),
        (r"One nightlife guide calls a PV bar the only lesbian-owned bar but the passage does not clearly name Lalo's, so ownership is unconfirmed\.", ""),
        (r"\s*Day of ballroom practice conflicts in the source, confirm\.", ""),
        (r"Treat 2026 as likely similar but unconfirmed\.", "The 2026 lineup hasn't been announced."),
        (r", successor not named in the source", "; a successor hasn't been announced"),
        (r"Most evidence is 2014 to 2017, current activity unconfirmed\.", "Most of its public record is from 2014 to 2017."),
        (r"\bin the source\b", "in its listing"),
        (r"\s*\([^()]*\bconfirm(?! means)[^()]*\)", ""),          # "(listing says 11:30am ..., confirm)"
        (r"[;,]\s*confirm\b[^.;]*", ""),                              # "...; confirm with the center"
        (r"\s*\(unconfirmed\)", ""),
        (r",? no fetched page dated June 2025 or later\.", "; nothing newer turned up."),
        (r"\bfetched\s+", ""),
        (r", so verify\.", "."),
        (r"Hours conflict across listings, so confirm\.", "Call ahead for hours."),
        (r", so confirm the 2027 date and route\.", "; the 2027 date and route aren't posted yet."),
        (r" per one guide\.", ", according to one guide."),
        (r"Address overlaps with an Out & About listing for ([^,.]+), so verify\.?", r"One listing gives it the same address as \1."),
        (r",? so verify\.?$", "."),
        (r"\bper posters seen in (\w+ \d{4})", r"on posters from \1"),
        (r"\s+per (?:an? |the |one )?(?:(?:[A-Z][a-z]+\.? )?\d{4} )?(?:guide|article|listing|launch|site|posters?)\b", ""),
        (r"\s+per (?:the )?(?:listing|site)\b", ""),
        (r"\bZona Romantica\b", "Zona Romántica"),
        (r"\bMXN\s?(\d[\d,]*)\b", r"$\1 MXN"),
        (r";\s*Bearadise runs several editions", ""),
        (r"\s*\(just ended\)", ""),
        (r"\s*No 20\d\d program (?:was )?found\.?", ""),
        (r"\b(\d{1,2})-(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (20\d\d)\b", r"\3 \1 to \2, \4"),
        (r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (20\d\d)\b", r"\2 \1, \3"),
        (r"\s*\(listed on GayGuide[^)]*\)", ""),
        (r"\b(\d{1,2})-(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December)\b(?!,? 20)", r"\3 \1 to \2"),
        (r"\b(Early|Mid|Late) (January|February|March|April|May|June|July|August|September|October|November|December) (20\d\d) edition listed", r"\1 \2 \3"),
        (r"In festival run as of [^;]*;\s*no release date", "Playing film festivals; no release date yet"),
        (r"Banderas News calls (20\d\d) the second consecutive year", r"\1 was its second year running"),
        (r",? per the city council vote,", " by city council vote"),
        (r"\bAmpas\b", "Amapas"),
    ]
    # Doubt and provenance belong in the research CSV, not on the page (third design review, 2026-12-11). A clause or
    # sentence whose point is "we could not confirm this" is dropped; the fact a visitor needs stays.
    DOUBT = re.compile(r"(?i)snippet|\bunconfirmed\b|\bnot (?:been )?confirmed\b|\bnot found\b|\bawaiting\b|\bconflicts?\b|"
                       r"already ended|almost certainly stale|no source found|weak directory|evidence is from|\bnot given\b|"
                       r"not captured|no search results|likely long defunct|only a 20\d\d source|\bstatus not\b|"
                       r"listed the same way in|current activity\b|search summar|sources? differ|differ by source|"
                       r"varies by source|conflicting|\bnot seen\b|\bwas found\b|\bwere found\b|status unknown|"
                       r"possibly outdated|older (?:sources|listings?)|one listing says|another listing|other sources|"
                       r"some sources|\bone source\b|treat as provisional|no evidence found|per banner|planned opening|"
                       r"\bper (?:two|several|older|search)\b")
    def scrub(v):
        v = clean(v)
        v = re.sub(r"\s*\([^()]*\)", lambda m: "" if DOUBT.search(m.group(0)) else m.group(0), v)
        v = re.sub(r",?\s*\bper (?:a|an|the|one|two|its|Out|search|older|listing|[A-Z][\w&/]*)\b[^.;,)]*", "", v)  # "per Atmosfy"; its comma goes too ("2019,." round 7)
        v = re.sub(r"\(\s*\)", "", v)
        out = []
        # a "?" inside a name is not a sentence end ("renamed Por Qué No? / Why Not? in June 1997", round 7)
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z¿¡\"(\d])", v):
            end = sent[-1] if re.search(r"[.!?]$", sent) else ""
            parts = []
            for part in re.split(r"\s*;\s*", sent.rstrip(".!? ") if end else sent):
                cl = part.split(", ")
                if DOUBT.search(cl[0]):
                    continue
                parts.append(", ".join([cl[0]] + [c for c in cl[1:] if not DOUBT.search(c)]))
            t = "; ".join(x for x in parts if x.strip()).strip()
            if t:
                out.append(t[0].upper() + t[1:] + end)
        return re.sub(r"\s{2,}", " ", " ".join(out)).strip()
    # one spelling per place: Spanish accents and the venue aliases the review found split three ways
    ACCENTS = [(r"\bMalecon\b", "Malecón"), (r"\bLazaro Cardenas\b", "Lázaro Cárdenas"), (r"\bPulpito\b", "Púlpito"),
               (r"\bBucerias\b", "Bucerías"), (r"\bCupula\b", "Cúpula"), (r"\bCallejon\b", "Callejón"),
               (r"\bAnonimo\b", "Anónimo"), (r"\bGomez\b", "Gómez"), (r"\bLas Mas\b", "Las Más"), (r"\bMunecas\b", "Muñecas"),
               (r"\bSonador\b", "Soñador"), (r"\bBahia\b", "Bahía"), (r"\bGaleria\b", "Galería"), (r"\bHistorico\b", "Histórico"),
               (r"\bRomantic Zone\b", "Zona Romántica"), (r"\bZona Romantica\b", "Zona Romántica"), (r"\bAna Lomeli\b", "Ana Lomelí"),
               (r"\bVallarta Gay \+ ", "Vallarta Gay+ "), (r"\bDiablos and Daddies\b", "Diablos & Daddies"),
               (r"\bStuds\b", "STUDS"), (r"\bEscenicos\b", "Escénicos"), (r"\bCardenas\b", "Cárdenas")]
    # one name per show, as the venue bills it (round-7 review; each re-read 2026-12-11 from the venue's or its ticket
    # site's own page: nachodaddy.mx, The Palm's and Coco Cabaret's ticket pages, act2pv.com, Out & About on Opal)
    NAMES = [(r"\bNomad Rythms\b", "Nomad Rhythms"), (r"\bAn Infiltered Musical\b", "An Unfiltered Musical"),
             (r"\bStarring Partiz\b", "Starring Patriz"), (r"\bMiss Concepci[oó]n\b", "Miss Conception"),
             (r"\bTina Burner\s*[-–:]\s*For The Gays\b", "Tina Burner – For The Gays"),
             (r"(?i)\bMonday Musical Mash-?up\b", "Monday Musical Mash-Up"), (r"\bAirOtic Soiree\b", "AirOtic Soirée"),
             (r"\bGaga: A Confession with Maru Prado\b", "Gaga: A Confession Starring Maru Prado"),
             (r"\bMadonna Tribute with Waleska\b", "Madonna: Tribute Starring Waleska"),
             (r"\bMadonna\s*-\s*Tribute Starring Waleska\b", "Madonna: Tribute Starring Waleska"),
             (r"\bMama Tits: Sweet Release\b", "Mama Tits & The Underwires: Sweet Release"),
             (r"\bMama Tits & the Underwires\b", "Mama Tits & The Underwires"),
             (r"\bPedro Aviles\b", "Pedro Avilez"), (r"\bPartiz\b", "Patriz"), (r"\bN K D\b", "NKD"), (r"\bThree hens & a Rooster\b", "Three Hens & a Rooster"),
             (r"\b(Olas Altas|Bucer[ií]as) Farmer's Market\b", r"\1 Farmers Market"),
             (r"\bQueens Of The Night\b", "Queens of the Night"), (r"\bScream Kween\b", "Scream Kweeen"), (r"\bfrozen rose\b", "frozen rosé")]
    NOWHERE = "Bay-wide & online"
    def accent(v):
        for a, b in ACCENTS + NAMES:
            v = re.sub(a, b, v)
        return v
    def clean(v):
        for a, b in REWRITE:
            v = re.sub(a, b, v)
        return re.sub(r"\s{2,}", " ", v).strip()
    NAME_FIX = {"zotano-por-que-no-why-not-1990s-disco": "Zótano / ¿Por Qué No? Why Not? (1990s disco)"}
    for p in picks["deep"]:
        p["why"] = clean(p.get("why") or "")
    sources = [{"name": s.get("name", ""), "url": s.get("url", "")} for s in sources]  # the page shows name + host only
    for e in data:  # nine real areas instead of 27 labels; research notes never reach the page
        e["name"] = NAME_FIX.get(e["id"], e["name"])
        for f in ("description", "when", "price", "unv_reason", "score_reason", "queer_level_reason"):
            if isinstance(e.get(f), str):
                e[f] = clean(e[f]) if f == "unv_reason" else scrub(e[f])
        for f in ("name", "address", "description", "when", "venue_label", "area", "day_pass", "unv_reason", "score_reason"):
            if isinstance(e.get(f), str):
                e[f] = accent(e[f])
        if isinstance(e.get("price"), str):
            e["price"] = _mw.price_fmt(e["price"])
        e["neighborhood"] = e.get("area") or ""  # the directory filter's own vocabulary, so a card and the filter agree
        for f in ("area", "address", "name", "day_pass"):  # one spelling of the neighborhood everywhere
            if isinstance(e.get(f), str):
                e[f] = re.sub(r"\bZona Romantica\b", "Zona Romántica", e[f])
        if isinstance(e.get("day_pass"), str):  # never "Day pass: Day pass from ..." (2026-12-11 review)
            e["day_pass"] = _mw.price_fmt(re.sub(r"(?i)^day pass:\s*(?=day pass\b)", "", e["day_pass"]))
        for f in ("address", "when", "description", "name", "price"):
            if isinstance(e.get(f), str):
                e[f] = NOTE.sub("", e[f]).strip()
        e["description"] = META.sub("", e.get("description") or "").strip()
        e["when"] = WHEN_META.sub("", e.get("when") or "").strip(" ;,")
        if not e.get("date_start") and e.get("kind") in ("annual_event", "dated_event"):
            m = POSTED.search(e.get("when") or "")
            if m:  # the listing posts a date range ("Jan 23/24-31, 2027"); the calendar should file it by that date
                mo = MONTHS.index(m.group(1)[:3].lower()) + 1
                e["date_start"] = f"{m.group(4)}-{mo:02d}-{int(m.group(2)):02d}"
                e["date_end"] = f"{m.group(4)}-{mo:02d}-{int(m.group(3) or m.group(2)):02d}"
    import datetime as _dt
    WS = WK.window()[0]
    MONS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    FULLDATE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2}),? (20\d\d)")
    FIXED = re.compile(r"(?i)\b(?:(\d{1,2}) (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|"
                       r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (\d{1,2}))\b,? (?:each year|every year|annually|yearly)")
    INTO = re.compile(r"(?i)\b(?:into|through|until|to) (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (\d{1,2})\b")
    for e in data:
        one_date = e.get("kind") == "recurring_event" and re.match(
            r"(?i)^(mon|tues|wednes|thurs|fri|satur|sun)day,? (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d", e.get("when") or "")
        if (e.get("kind") != "annual_event" and not one_date) or e.get("status") != "active":
            continue
        if e.get("date_start") and (e.get("date_end") or e["date_start"]) >= WS.isoformat():
            continue
        text = (e.get("when") or "") + " " + (e.get("description") or "")
        fut = sorted(_dt.date(int(y), MONS.index(m[:3].lower()) + 1, int(d)).isoformat()
                     for m, d, y in FULLDATE.findall(text) if int(d) <= 31)
        fut = [x for x in fut if x >= WS.isoformat()]
        if fut:
            e["date_start"] = e["date_end"] = fut[0]
            continue
        m = FIXED.search(text)
        if m:
            mo = MONS.index((m.group(2) or m.group(3))[:3].lower()) + 1
            dd = int(m.group(1) or m.group(4))
            nxt = _dt.date(WS.year, mo, dd)
            if nxt < WS:
                nxt = _dt.date(WS.year + 1, mo, dd)
            e["date_start"] = e["date_end"] = nxt.isoformat()
            continue
        m = INTO.search(e.get("when") or "")
        if m:  # it ran up to a date that has just gone by: not "next date not posted", just over for this year
            last = _dt.date(WS.year, MONS.index(m.group(1)[:3].lower()) + 1, int(m.group(2)))
            if 0 <= (WS - last).days <= 60:
                e["just_past"] = True
    byid = {e["id"]: e for e in data}
    # "New Year's Week at STUDS runs Saturday Dec 26 to Friday Jan 1 (2026-27)": the record still carried last year's dates
    if "studs-new-year-s-week-festival" in byid:
        byid["studs-new-year-s-week-festival"].update(date_start="2026-12-26", date_end="2027-01-01")
    # Olivia's own trip page: Hard Rock Hotel Vallarta, October 24 to 31, 2027. A trip with dates belongs in the dated
    # Season list (round-7 review), and keeps its directory card in Women, trans & nonbinary.
    # GayGuide event 11054 (re-read 2026-12-11): "Vallarta Lesbian Pride Weekend 2027", May 22 to 24, Ladies Touch
    if "vallarta-lesbian-pride-weekend-2027-ladies-touch" in byid:
        byid["vallarta-lesbian-pride-weekend-2027-ladies-touch"].update(date_start="2027-05-22", date_end="2027-05-24",
                                                                         when="Listed for May 22 to 24, 2027, just before Vallarta Pride. The organizer's own site still shows 2026.")
    if "olivia-travel-hard-rock-hotel-vallarta-2027" in byid:
        byid["olivia-travel-hard-rock-hotel-vallarta-2027"].update(date_start="2027-10-24", date_end="2027-10-31", season=True)
    # Bearadise MX's own record: "Bearadise Beach: Thu Jan 28 2027, boat 3:00 pm"
    if "bearadise-beach-at-las-caletitas" in byid:
        byid["bearadise-beach-at-las-caletitas"].update(date_start="2027-01-28", date_end="2027-01-28")
    # one Trans Day of Visibility entry: the walk record already names the march, the photo show and the crosswalk
    tdv_m, tdv_w = byid.get("trans-day-of-visibility-march-and-presencias-exhibit"), byid.get("trans-day-of-visibility-walk-and-painted-crosswalk")
    if tdv_m and tdv_w:
        tdv_w["sources"] = list(dict.fromkeys((tdv_w.get("sources") or []) + (tdv_m.get("sources") or [])))
        tdv_w["description"] = tdv_w["description"].replace("Colectivo Diverso and the PV Ballroom Community", "Colectivo Diverso, VGCC and the PV Ballroom Community")
        tdv_m["status"] = "merged"
    # one municipal Sexual Diversity Office: three records described the same city office (2026-12-11 review)
    sdo, sdo_park, sdo_desk = (byid.get("sexual-diversity-office-municipal"), byid.get("municipal-office-of-sexual-diversity-oficina-de-diversidad-s"),
                               byid.get("municipal-sexual-diversity-office-clinic-lazaro-cardenas-park"))
    if sdo and sdo_park and sdo_desk:
        sdo.update(
            name="Municipal Office of Sexual Diversity (Oficina de Diversidad Sexual)", address=sdo_park["address"],
            neighborhood=sdo_park["neighborhood"], area=sdo_park.get("area") or sdo.get("area"), when=sdo_park["when"], price="Free",
            obscure=False,
            description=("City office created by council reform on December 18, 2024, now in Lazaro Cardenas Park. It gives free legal "
                         "advice, psychological support, tourist information and tips on LGBTQ+ friendly businesses, and runs a health "
                         "desk with private consultation rooms, a small lab for basic tests and an on-site doctor. Headed by Carlos "
                         "Plascencia, formerly secretary of the Diversity Council and public relations director of Vallarta Pride (earlier "
                         "reports named Hector Ramirez Betancourt); coordinator Livier Rico."),
            sources=list(dict.fromkeys((sdo.get("sources") or []) + (sdo_park.get("sources") or []) + (sdo_desk.get("sources") or []))))
        sdo_park["status"] = sdo_desk["status"] = "merged"
    # a "recurring" listing that names one date ("Saturday May 23") is a yearly event, so it goes to the calendar, not the directory
    for e in data:
        if e.get("kind") == "recurring_event" and re.match(r"(?i)^(mon|tues|wednes|thurs|fri|satur|sun)day,? (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d", e.get("when") or ""):
            e["kind"] = "annual_event"
    data = [e for e in data if e.get("status") != "merged"]  # a merged record lives on inside the one it was folded into
    week = BL.keep(json.loads(rd("data", "week_events.json")))
    import own_page as OP  # the whole text of each show's own page: what the lines are written from and checked against
    import lines as LN  # one line per event, what it is and why you'd go (lines.py)
    lines_report = OP.attach(week) + "; " + LN.attach(week, log=lambda m: print(m, file=sys.stderr))
    for e in week:  # that text is the venue's, read to write from, never published
        e.pop("own_page", None)
    import images as IM
    lines_report += "; " + IM.attach(week, log=lambda m: print(m, file=sys.stderr))
    PLACE_KINDS = {"venue", "business", "organization", "org", "experience"}
    DIRAREA = {}
    for e in data:
        if e.get("kind") in PLACE_KINDS and e.get("area") and e.get("status") not in ("closed", "merged"):
            DIRAREA.setdefault(AR.fold(re.sub(r"\s*\(.*?\)", "", e["name"])), e["area"])
    # the event of the week's venue, one name everywhere. The third field is the label the row shows: Lenchas' own post
    # puts Pez Luna in La Vena, and the broad filter area ("Pitillal & east") read as the wrong part of town (review, 2026-12-11)
    VENUE_CANON = {"pez luna": ("Pez Luna Restaurante", "La Vena", "La Vena")}
    # One spelling per venue and show across the page (round 5 found the same thing under two names).
    # The venue's own page wins: The Palm prints "Scream Kweeen" and "Freddie: A Legendary Tribute" on every night,
    # GayGuide 11337's own body text spells Amy Armstrong, Burly's reel spells the quartet "Arbeda" two times of three,
    # and GayGuide 10319 ("Lenchas Night") is the Noche de Lenchas December posada.
    VENUE_NAME = {"the palm cabaret and bar": "The Palm Cabaret & Bar", "anonimo": "Anónimo Video Bar",
                  # round 6: one bar, one sauna, one name in every section
                  "diablos and daddies": "Diablos & Daddies",
                  "botanical gardens pv": "Vallarta Botanical Garden"}  # Spartacus aliases removed 2026-12-23 (data/blocklist.json)
    # rows whose venue name is not a directory name, placed from the directory card they belong to (round 6: seven rows had no area)
    VENUE_AREA = {"signature lounge at pinnacle": "Amapas & Conchas Chinas",  # pinnacle-resorts-day-pass: Pulpito 180
                  "puerto vallarta walking adventures": "Zona Romantica", "la cantina margarita": "Zona Romantica"}     # its Gay Tacos tour card
    TITLE_CANON = [(r"\bScream Kween\b", "Scream Kweeen"), (r"^Freddie Mercury: ", "Freddie: "),
                   (r"\bAmy Amstrong\b", "Amy Armstrong"), (r"\bArneda Quartet\b", "Arbeda Quartet"),
                   (r"^Lenchas Night$", "Noche de Lenchas: Posada Sáfica"),
                   # round 6: GayGuide 9953's group is Orgullo Sincrodestino PV (its own name and the directory card's);
                   # "Rythms" is a typo; The Tryst's Sunday party reads with its "at"
                   (r"^Support Group Synchrodestiny Pride PV$", "Orgullo Sincrodestino PV support group"),
                   (r"\bLatin Rythms\b", "Latin Rhythms"), (r"^Sunday Pool Party the Tryst$", "Sunday Pool Party at The Tryst")]
    def dir_area(venue):
        k = AR.fold(venue)
        if len(k) < 5:
            return ""
        if k in DIRAREA:
            return DIRAREA[k]
        hits = [a for n, a in DIRAREA.items() if n.startswith(k + " ") or k.startswith(n + " ")]
        return hits[0] if len(set(hits)) == 1 else ""
    for ev in week:
        ev["venue"] = VENUE_NAME.get(AR.fold(ev.get("venue") or ""), ev.get("venue"))
        for rx, to in TITLE_CANON:
            ev["title"] = re.sub(rx, to, ev.get("title") or "")
        canon = VENUE_CANON.get(AR.fold(ev.get("venue") or ""))
        if canon:
            ev["venue"], ev["address"] = canon[0], ev.get("address") or canon[1]
            ev["_hood"] = canon[2] if len(canon) > 2 else ""
        ev["description"] = scrub(ev.get("description") or "")
        for f in ("title", "venue", "address", "description", "price", "line", "line_es"):
            if isinstance(ev.get(f), str):
                ev[f] = accent(ev[f])
        ev["neighborhood"] = accent(dir_area(ev.get("venue") or "") or VENUE_AREA.get(AR.fold(ev.get("venue") or ""), "") or AR.area_for("", ev.get("address") or "") or
                                    AR.area_for(ev.get("neighborhood") or "") or AR.area_for(ev.get("venue") or "") or "")
        if ev.pop("_hood", ""):
            ev["neighborhood"] = canon[2]
    for ev in week:  # one spelling of the neighborhood on the page
        for f in ("description", "title", "venue", "address"):
            if isinstance(ev.get(f), str):
                ev[f] = re.sub(r"\bZona Romantica\b", "Zona Romántica", ev[f])
    # why each event is worth this week, and its place on a short list (special.py, picks.py). Worked out from the listings as
    # read, before a pick renames a row, so the page, the cards and the replay give the same answer (2026-12-30).
    import special as SP
    raw = json.loads(rd("data", "week_events.json"))
    import spoken as SPK
    judge, shows, asread = SP.Judge(raw), PK.show_ids(raw), {e["id"]: e for e in raw}
    LATER = {0: 0, 1: 0, 2: 0, 3: 50000, 4: 50000}  # below every other event of the night, above nothing at all (picks.weight stays under 50,000)
    for ev in week:
        r = asread[ev["id"]]
        ev.update(w=PK.weight(r, judge), tier=judge.tier(r), show=shows[r["id"]])
        if PK.between(r, judge):
            ev["mid"] = 1  # the middle of a long run stays in the full list, off the short ones
        if PK.night(r):
            ev["b"] = 1  # a bar night or a party: one of them at most on a short list (app.js, picks.tonight)
        if WK.stays(r) is not None and WK.stays(r) != WK.start_min(r.get("start_time")) + 45:
            ev["till"] = WK.stays(r)  # a party, or a posted end: "Tonight" keeps it until then; a boat, until it leaves (app.js tillMin)
        if judge.label(r):
            ev.update(why=judge.label(r), why_es=judge.label(r, "es"))
        # which language it is in, where that is known: said on the page of the other language, where it also stands behind the rest of a short
        # list (2027-01-01, the owner: "mostly have English speaking events and we're posting those on the Spanish page")
        spoken = SPK.of(r["title"], r.get("venue"))
        ev.update({k: v for k, v in (("lg", SPK.label(spoken, "en")), ("lg_es", SPK.label(spoken, "es"))) if v})
        ev.update(w=ev["w"] - LATER[SPK.rank(spoken, "en")], w_es=ev["w"] - LATER[SPK.rank(spoken, "es")])
    wstats = json.loads(rd("data", "week_stats.json"))
    import merge_week
    whosts = sorted({re.sub(r"^www\.", "", u.split("/")[2]) for e in week for u in e["sources"]})
    wvenues = len({e["venue"].lower() for e in week})
    multi = sum(1 for e in week if len({re.sub(r"^www\.", "", u.split("/")[2]) for u in e["sources"]}) >= 2)
    wdrag = sum(1 for e in week if e["category"] == "drag")
    wcab = sum(1 for e in week if e["category"] == "cabaret")
    wcomm = sum(1 for e in week if e["category"] in ("community", "charity"))

    # Round-7 review: a show or a night ("Hot Gogos at Blue Chairs"; Blue Chairs had five cards) folds into its venue's
    # card as a "regular nights" line, so the directory lists places and groups. The night itself stays in the data for
    # the agenda, picks and the season calendar.
    places = {}
    for e in data:
        if e["kind"] in merge_week.PLACE_KINDS and e["status"] not in ("closed", "dormant"):
            for nm in [e["name"], *re.findall(r"\(([^()]+)\)", e["name"])]:
                k = merge_week.vkey(re.sub(r"\(.*?\)", "", nm))
                if len(k) >= 4:
                    places.setdefault(k, e)
                    places.setdefault(re.sub(r"(?<=\w)s\b", "", k), e)  # "CC Slaughter's" card, "CC Slaughters" night
    for e in data:
        if e["kind"] != "recurring_event" or e.get("dir_hide") or e["status"] in ("closed", "dormant"):
            continue
        m = re.match(r"^(.+?) at (.+?)(?: \((.+)\))?$", e["name"])
        if m:
            vk = merge_week.vkey(m.group(2))
            host = places.get(vk) or places.get(re.sub(r"(?<=\w)s\b", "", vk)) or next((p for k, p in places.items() if len(vk) >= 5 and (k.startswith(vk + " ") or vk.startswith(k + " "))), None)
            night = m.group(1)
        else:  # the venue leads the name: "Blue Chairs Cotton Candy Sunday Drag Brunch", "The Tryst rooftop pool party" (round 8)
            ek, host, night = merge_week.vkey(e["name"]), None, ""
            for k, p in sorted(places.items(), key=lambda kv: -len(kv[0])):
                k2 = re.sub(r"\s+(?:resort|hotel|bar|club|cantina|rooftop bar|puerto vallarta|pv)$", "", k)
                if p is not e and len(k2) >= 6 and len(k2.split()) >= 2 and ek.startswith(k2 + " "):
                    words = e["name"].split()
                    n = len(k2.split()) + (1 if words[0].lower() in ("the", "la", "el") else 0)
                    host, night = p, " ".join(words[n:])
                    break
        if not host or host is e or not night:
            continue
        night = re.sub(r"^(?:nightly|daily|weekly)\s+", "", night.strip(), flags=re.I)
        night = night[:1].upper() + night[1:]
        host.setdefault("nights", [])
        if night.lower() not in [n.lower() for n in host["nights"]]:
            host["nights"].append(night)
        e["dir_hide"] = True
    # "Unconfirmed" means no 2025 or 2026 listing proves it is still going. A dated listing in THIS week's agenda is
    # that proof (round-7 review: The Swedes and Tunnel Bar were tagged while the agenda listed their nights), and so
    # is a 2025+ dated source the women's page already cites (Casa Tranquila, GayMexicoMap, March 2026).
    _idx, _eidx = merge_week.master_index(), merge_week.event_index()
    on_agenda = {}
    for ev in week:
        vm = merge_week.venue_match(ev.get("venue", ""), _idx)
        if vm and vm["how"] == "place":
            on_agenda.setdefault(vm["name"], ev)
        em = merge_week.event_match(ev.get("title", ""), _eidx)
        if em:
            on_agenda.setdefault(em["name"], ev)
    vgcc_rows = [ev for ev in week if "community center" in merge_week.fold(ev.get("venue", "")) and "vallarta gay" in merge_week.fold(ev.get("venue", ""))]
    women_dated = {src["url"] for lst in json.loads(rd("data", "women_pv.json")).values() if isinstance(lst, list) for w in lst if isinstance(w, dict) for src in (w.get("sources") or [])
                   if isinstance(src, dict) and str(src.get("date", ""))[:4] >= "2025"}
    for e in data:
        if e.get("status") != "unverified":
            continue
        ev = on_agenda.get(e["name"]) or (vgcc_rows[0] if vgcc_rows and re.search(r"\bVGCC\b", e["name"]) else None)
        if ev:
            e["status"], e["last_seen"] = "active", f"On this week's agenda ({ev['date']})"
            e.pop("unv_reason", None)
        elif any(u in women_dated for u in e.get("sources") or []):
            e["status"] = "active"
            e.pop("unv_reason", None)
    # Build check (round-7 review): no agenda row on a day its venue's own card says the place is closed. Diablos &
    # Daddies' card said "closed Mondays" while Monday's agenda opened with a happy hour there.
    DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    def closed_days(when):
        w = (when or "").lower()
        shut = {DAYS.index(m[:3]) for m in re.findall(r"closed (?:on )?(mon|tue|wed|thu|fri|sat|sun)\w*", w)}
        # only an hours line reads as open days: "Tue-Sun 6pm-2am", "Mon, Wed & Fri 5pm" (not "Wednesday Mid-Week Chill")
        D_ = r"(?:mon|tue|wed|thu|fri|sat|sun)\w*"
        if re.match(rf"^{D_}(?:\s*(?:-|–|to|through|,|&|/|and)\s*{D_})*\s*[,:]?\s*\d", w) and not re.search(r"daily|nightly|every day|7 days", w):
            open_ = set()
            for a, b in re.findall(r"\b(mon|tue|wed|thu|fri|sat|sun)\w*\s*(?:-|–|to|through)\s*(mon|tue|wed|thu|fri|sat|sun)\w*", w):
                i, j = DAYS.index(a), DAYS.index(b)
                open_ |= {(i + k) % 7 for k in range((j - i) % 7 + 1)}
            open_ |= {DAYS.index(d) for d in re.findall(r"\b(mon|tue|wed|thu|fri|sat|sun)", w)}
            shut |= set(range(7)) - open_
        return shut
    byname = {**{merge_week.vkey(re.sub(r"\(.*?\)", "", e["name"])): e for e in data}, **{e["name"]: e for e in data}}
    clash, ev_card = [], {}
    for ev in week:
        vm = merge_week.venue_match(ev.get("venue", ""), _idx)
        card = (byname.get(vm["name"]) or byname.get(merge_week.vkey(re.sub(r"\(.*?\)", "", vm["name"])))) if vm and vm["how"] == "place" else None
        if card:  # the directory opens each section with the places busiest this week (round-9 review)
            card["wk"] = card.get("wk", 0) + 1
            ev_card[ev.get("id")] = card
        # a special night the venue posts itself (Burly Bottom Designs' own Sunday party) is not a contradiction
        own = [x for x in [card.get("website"), card.get("instagram"), card.get("facebook")] if x] if card else []
        own = [re.sub(r"^https?://(www\.)?", "", x).rstrip("/").lower() for x in own]
        if own and any(o and o in u.lower() for o in own for u in ev.get("sources") or []):
            continue
        core = re.sub(r"\s*\(.*?\)", "", card["name"]).strip() if card else ""
        if core and re.search(rf"\bby {re.escape(core)}\b|\b{re.escape(core)} presents\b", ev.get("title", "") + " " + ev.get("description", ""), re.I):
            continue  # "Burly Bottom Designs presents..." after the shop closes: the venue's own special night
        if card and _dt.date.fromisoformat(ev["date"]).weekday() in closed_days(card.get("when")):
            clash.append(f'{ev["date"]} {ev["title"]} at {card["name"]} (card: {card.get("when")})')
    if clash:
        raise SystemExit("agenda rows on a day the venue's card says it is closed:\n  " + "\n  ".join(clash))
    for e in data:  # a production company is not a bar (round 7: Brian Kent Productions sat under Bars & clubs)
        if e["name"] == "Brian Kent Productions" and e.get("section") == "Bars & clubs":
            e["section"] = "Shows, cabaret & live music"
    # A group, a crisis line or a news site has no street address, so it says so instead of showing a blank (round-8
    # review: 48 live cards had no area). A card with an address and no area stays blank until someone places it.
    for e in data:
        offsite = re.search(r"(?i)^(nationwide|based in|los angeles|guadalajara)|\bbased\b", e.get("address") or "")
        if not e.get("area") and (offsite or not (e.get("address") or "").strip()) and e.get("kind") in ("organization", "org", "media", "business"):
            e["area"] = e["neighborhood"] = NOWHERE
    live = [e for e in data if e["status"] not in ("closed", "dormant") and e["kind"] != "history" and not e.get("dir_hide")
            and e["kind"] not in ("annual_event", "dated_event", "event")]  # events live in the season calendar
    bars = sum(1 for e in live if e["section"] == "Bars & clubs")

    PF = PK.load()
    if not PF or not PF.get("eotw"):
        raise SystemExit("no picks file with an event of the week for %s: run `python picks.py --draft`" % WK.week_start())
    for pid in [p_["id"] for rows_ in (PF.get("days") or {}).values() for p_ in rows_] + [PF["eotw"].get("id")]:
        if pid in ev_card:  # a stage hosting this week's picks leads its section (The Palm and Act2PV were behind "Show all")
            ev_card[pid]["hot"] = ev_card[pid].get("hot", 0) + 1
    E = PF["eotw"]
    # A pick's display name may tidy a title but never cut its subtitle: "Tina Burner: For The Gays" dropped
    # "An Honorable Discharge", which Coco's own page and Months at a glance both print (round-6 review, 2026-12-11).
    BYID = {e["id"]: e for e in week}
    for rows in (PF.get("days") or {}).values():
        for p_ in rows:
            nm = p_.get("title") or ""
            full = re.sub(r"\s+[-\u2013]\s+", ": ", (BYID.get(p_["id"]) or {}).get("title") or "")
            if nm and len(full) > len(nm) and full.lower().startswith(nm.lower()) and full[len(nm):].lstrip()[:1] in (":", "-"):
                p_["title"] = full
    # A picked event then carries that hand-checked name in the list too, so the pick and its row agree (round-8 review:
    # "Bearadise Posada Pool Party" above "Christmas Pool Party · Tummy Tuesday" for the same night).
    for rows in (PF.get("days") or {}).values():
        for p_ in rows:
            if p_.get("title") and p_["id"] in BYID:
                BYID[p_["id"]]["title"] = accent(p_["title"])
    wev = {e["id"]: e for e in week}
    if E["id"] not in wev:
        raise SystemExit("event of the week %s is not in this week's events" % E["id"])
    ev = wev[E["id"]]
    for e in week:
        e["pick"] = e["id"] == E["id"]
    if E.get("site"):  # a hand-written block (it can draw on the directory entry, not just the listing)
        eotw = dict(E["site"], why=E["why"])
    else:
        d_ = WK.dt.date.fromisoformat(ev["date"])
        eotw = {"name": E.get("title") or ev["title"],
                "when": "%s, %s %d · %s" % (d_.strftime("%A"), WK.MONTHS[d_.month - 1], d_.day, ev["time_label"]),
                "where": ev["venue"], "description": E.get("pitch") or ev["description"], "score": ev["score"],
                "sources": ev["sources"], "why": E.get("why") or ""}
    eotw["id"] = E["id"]  # so the agenda row shows the same name as the box
    E_ES = PK.for_lang(PF, "es")["eotw"]   # the Spanish page's own event of the week, and its own five
    FIVE_ES = PK.specials(PK.for_lang(PF, "es"), raw, judge)
    ev_es, eotw_es = wev.get(E_ES["id"]), None
    if ev_es and E_ES["id"] != E["id"]:
        d_ = WK.dt.date.fromisoformat(ev_es["date"])
        eotw_es = {"name": E_ES.get("title") or ev_es["title"], "when": "%s, %s %d · %s" % (d_.strftime("%A"), WK.MONTHS[d_.month - 1], d_.day, ev_es["time_label"]),
                   "where": ev_es["venue"], "description": E_ES.get("pitch") or ev_es["description"], "score": ev_es["score"], "sources": ev_es["sources"], "why": E_ES.get("why") or "", "id": E_ES["id"]}
    import lesbian as _LZ  # a women's night gets a link to the women's page under its box (round-6 review)
    _ev = next((x for x in week if x["id"] == E["id"]), {})
    eotw["women"] = bool(_ev.get("category") == "women" or _LZ.TITLE_RX.search(eotw.get("name") or "") or _LZ.TITLE_RX.search(_ev.get("title") or ""))
    TODAY = WK.today_pv()

    def pulled_on():
        # The date the calendars were last read, from the scraping lanes' own run_at stamps (Vallarta date), not the
        # build date: a --no-scrape rebuild on 2026-12-14 said "Pulled December 14" over listings read on Dec 13.
        # venue_sites is left out because it re-runs locally on every build.
        got = []
        for lane in ("aggregators", "ggv", "venues", "burly"):
            try:
                ra = json.loads(rd("data", "week_raw", lane + ".json")).get("run_at")
                t = datetime.datetime.fromisoformat(ra)
                if t.tzinfo:
                    t = t.astimezone(datetime.timezone(datetime.timedelta(hours=-6)))
                got.append(t.date())
            except Exception:
                pass
        return max(got) if got else TODAY
    PULLED = pulled_on()
    TODAY_TXT = "%s %d, %d" % (WK.MONTHS[TODAY.month - 1], TODAY.day, TODAY.year)

    # Months at a glance (ahead.py): from the day after this week, only if read in the last 8 days
    AHEAD = {}
    ap = os.path.join(BASE, "data", "ahead.json")
    if os.path.exists(ap):
        A = json.load(open(ap, encoding="utf-8"))
        import ahead as AH
        after = (WK.window()[-1] + datetime.timedelta(days=1)).isoformat()
        fresh = (TODAY - datetime.date.fromisoformat(A["built"])).days <= 8
        months = [m for m in (AH.later(m, after) for m in A["months"] if m["ym"] >= after[:7]) if m["weekly"] or m["oneoff"] or m["big"]]
        for m in months:  # the months ahead get the same one-name-per-show pass as the week
            for r in m["big"] + m["weekly"] + m["oneoff"]:
                for f in ("title", "name", "venue"):
                    if isinstance(r.get(f), str):
                        r[f] = accent(r[f])
        if fresh and months:
            AHEAD = {"built": A["built"], "months": months}
    config = {
        "ahead": AHEAD,
        "preview_date": TODAY.isoformat(),
        "week_start": WK.week_start().isoformat(),
        "eotw": eotw, "eotw_es": eotw_es,
        "sections": SECTIONS,
        "areas": [accent(a) for a in AR.AREAS] + [NOWHERE],
        "deep_picks": picks["deep"],
        "new_picks": picks["new"],
        "week_categories": merge_week.CATS,
        "tiers": [
            {"n": 5, "label": "Totally gay", "text": "A gay bar, a drag show, a Pride event, or a space built for the community."},
            {"n": 4, "label": "Mostly queer", "text": "Queer-owned, or a crowd that's mostly queer most nights."},
            {"n": 3, "label": "Queer-friendly", "text": "LGBTQ+ friendly, with a real queer turnout."},
            {"n": 2, "label": "Mixed crowd", "text": "Welcoming and mixed. You'll be fine, and you might be the only one."},
            {"n": 1, "label": "Not queer", "text": "No queer angle at all. It's here because it's worth knowing."},
        ],
        "dir_kicker": (f"{len(live)} places across {len({e['section'] for e in live})} sections and "
                       f"{len({e.get('area') for e in live if e.get('area') and e['area'] != NOWHERE})} parts of the bay, from Sayulita to Yelapa: "
                       f"bars, resort day passes, beach clubs, support groups and sports leagues. Every card links the page it came from. Unconfirmed means "
                       f"we couldn't find a 2025 or 2026 listing that proves it's still going; tap the tag for the reason."),
        "src_kicker": (f"This week's {len(week)} events were read from {len(whosts)} event calendars. The number beside each "
                       f"is how many of the week's events it listed; {multi} events turned up on two or more, which is how "
                       f"duplicates get caught. The directory draws on {len(sources)} sources, from venue sites to the "
                       f"community center's own pages."),
        "today": TODAY.isoformat(),
        "specials": [{"id": e["id"], "t": x.get("title") or "", "v": x.get("venue") or ""} for e, x in PK.specials(PF, raw, judge) if e["id"] in wev],
        "specials_next": [e["id"] for e in PK.next_up(PK.specials(PF, raw, judge), raw, judge, WK.week_start().isoformat()) if e["id"] in wev],  # they step in as the five pass
        "specials_es": [{"id": e["id"], "t": x.get("title") or "", "v": x.get("venue") or ""} for e, x in FIVE_ES if e["id"] in wev],  # the Spanish page's own (es.py)
        "specials_next_es": [e["id"] for e in PK.next_up(FIVE_ES, raw, judge, WK.week_start().isoformat(), lang="es") if e["id"] in wev],
        "day_picks": {d: [{"id": p["id"], "title": accent(p.get("title") or ""), "pitch": p.get("pitch"), "top": bool(p.get("top")), **{k: p[k] for k in ("hook", "hook_es", "pitch_es") if p.get(k)}} for p in rows]
                      for d, rows in (PF.get("days") or {}).items()},
        "day_picks_es": {d: [{"id": p["id"], "title": accent(p.get("title") or ""), "pitch": p.get("pitch"), "top": bool(p.get("top")), **{k: p[k] for k in ("hook", "hook_es", "pitch_es") if p.get(k)}} for p in rows]
                         for d, rows in (PK.for_lang(PF, "es").get("days") or {}).items()},
        "feed_names": {"gayguidevallarta.com": "GayGuide Vallarta", "gaypv.com": "GayPV", "showmepv.com": "ShowMe PV",
                       "eventbrite.com": "Eventbrite", "eventbrite.com.mx": "Eventbrite México",
                       "thepalmcabaret.com": "The Palm Cabaret", "coco-cabaret.com": "Coco Cabaret",
                       "bluechairs.com": "Blue Chairs Resort", "act2pv.com": "Act2PV", "cheekypv.com": "Cheeky Pool Club",
                       "allevents.in": "AllEvents", "outandaboutpv.com": "Out & About PV", "meetup.com": "Meetup",
                       "almarresort.com": "Almar Resort", "mantamarvallarta.com": "Mantamar Beach Club",
                       "instagram.com": "Burly Bottom Designs (Instagram)", "eaglepuertovallarta.com": "Eagle PV",
                       "blackmirrorpv.com": "Black Mirror", "fareharbor.com": "FareHarbor", "lunaloungebucerias.com": "Luna Lounge Bucerías",
                       "sailorgay.com": "Sailor Gay", "studsbarpv.com.mx": "STUDS"},
        "feed_urls": {"instagram.com": "https://www.instagram.com/burly_bottom_designs/"},
    }

    win = WK.window()
    a_, b_ = win[0], win[-1]
    short = (f"{WK.MONTHS[a_.month - 1][:3]} {a_.day} to " +
             (f"{b_.day}" if a_.month == b_.month else f"{WK.MONTHS[b_.month - 1][:3]} {b_.day}"))
    season, posada = WK.week_season(win), WK.posada_week(win)
    ny = str(WK.new_year(win[3])) if season == "new-year" else ""
    STAMP = __import__("datetime").datetime.now().strftime("%Y%m%d%H%M")
    CARD_FILES = ["cover"] + [d.strftime("%A").lower() for d in win] + ["closing"]
    CARD_LABELS = ["The cover"] + [d.strftime("%A") for d in win] + ["That's the week"]
    gallery = "".join(
        f'<a class="gcard" href="cards/pv-gays-{i + 1:02d}-{f}.png?v={STAMP}" target="_blank" rel="noopener">'
        f'<img src="cards/pv-gays-{i + 1:02d}-{f}.webp?v={STAMP}" width="540" height="675" loading="lazy" decoding="async" '
        f'alt="PV Gays card for {WK.label()}: {lab}"><span><b>{lab}</b>{"" if i in (0, 8) else " · " + WK.MONTHS[win[i - 1].month - 1][:3] + " " + str(win[i - 1].day)}</span></a>'
        for i, (f, lab) in enumerate(zip(CARD_FILES, CARD_LABELS)))

    copy = {
        "SEASON": season,
        "PAPEL": papel_svg("pp", year=ny),
        "PAPEL_FOOT": papel_svg("pf", H=120, droop=16, base=8, step=96, year=ny),
        "TAGLINE": ("Every drag show, pool party and posada, every week." if posada
                    else "Every drag show, pool party and countdown, all week." if ny
                    else "Every drag show, pool party and bear night, every week."),
        "DATES_SHORT": short,
        "GALLERY": gallery,
        "CARDS_KICKER": ("The cover, one card for each day with its three picks, and the wrap-up. Tap one to open it full size, "
                         "then save it and send it to the group chat."),
        "SASS": "More than bars. Beaches, boats, the community center, the deep cuts, and yes, the bars.",
        "BUILD_DATE": TODAY_TXT,
        "DATES": WK.label(),
        "WEEK_COUNT": str(len(week)),
        # round-10 review: the headline counted rows copied from past weeks' schedules with no word about them
        "WEEK_PROJ": (f" {sum(1 for e in week if e.get('projected'))} of them are copied from the last two weeks' schedules, because this week's list isn't out yet, and say so." if any(e.get("projected") for e in week) else ""),
        "WEEK_SOURCES": str(len(whosts)),
        "WEEK_KICKER": (f"{wdrag} drag shows, {wcab} cabaret and tribute nights, {wcomm} community, health and fundraising events, and everything "
                        f"in between. Pick a day for our three and the full list by time of day, or search the whole week."),
        "WEEK_NOTE": (f"Pulled {WK.MONTHS[PULLED.month - 1]} {PULLED.day} from the {len(whosts)} calendars listed above. "
                      f"{wstats['promo_or_not_queer']} listings were left out because they were hotel deals, sales, or tours "
                      f"and happy hours at places with no queer angle, and {wstats['merged_duplicates']} duplicates were merged. "
                      f"Seahorses start from the venue's score in the directory. Five are kept for drag, parties, bear and women's nights and "
                      f"events that are queer by name; a regular night at a gay bar gets four, and so does a service like testing or "
                      f"counseling. An event at a venue not scored yet gets two "
                      f"when a gay guide lists it."),
        "NEW_KICKER": "The newest names on the scene, each with the date it opened where anyone published one, and the page that announced it.",
        "SCORE_KICKER": ("Every listing gets one to five seahorses for how queer it is, not how good it is. The seahorse "
                         "is El Caballito, Rafael Zamarripa's boy on a seahorse on the Malecón. Tap any rating on the page to see why it got its number."),
        "SCORE_NOTE": "A low score isn't a knock. Plenty of twos and threes are worth a night out.",
        "DEEP_KICKER": ("What most guides skip: a trans flag crosswalk the city refreshes every March 31, a drag stage built on "
                        "the Zapotec muxe tradition, a pageant inside the Independence Day fiestas. Each pick says why it's here."),
        "AHEAD_KICKER": (ahead_kicker(AHEAD) if AHEAD else ""),
        "GUIDES": __import__("guides").strip("en"),
        "BIGWEEKS": __import__("guides").big_weeks("en", WK.week_start().isoformat()),
        "CAL_KICKER": ("Big weekends and annual events with confirmed dates, in order. Anything without a posted date "
                       "waits at the bottom until it has one."),
        "HIST_KICKER": ("From Los Balcones in 1982 to the community center taking over a disco space that opened in "
                        "1995, plus the bars that closed along the way and the groups and nights that went quiet."),
        "FOOTER": "Updated every week. Every listing links to the public page it came from, so check there before you go. Got an event? <a href=\"/submit/\">Send your calendar once</a>. Spotted a mistake? <a href=\"mailto:events@pvgays.com\">events@pvgays.com</a> · <a href=\"/privacy/\">Privacy</a>",
    }


    # Every single day: Burly Bottom Designs' standing list (happy hours, nightly shows, standing deals)
    import html as _h
    sys.path.insert(0, os.path.join(BASE, "scrapers"))
    import burly as BB
    START_ = WK.window()[0]
    st = BB.standing(START_.isoformat())
    if st:  # Burly's own spellings map to the directory's names; blocked venues (data/blocklist.json) leave the rows
        for r_ in st["rows"]:
            r_["venues"] = [v for v in r_["venues"] if not BL.blocked(v)]
        st["rows"] = [r_ for r_ in st["rows"] if r_["venues"]]
        for r_ in st["rows"]:
            r_["venues"] = [VENUE_NAME.get(AR.fold(v), v) for v in r_["venues"]]
            r_["what"] = re.sub(r"(?<![A-Za-z$])\$(?=\d)", "MX$", r_["what"])  # Burly prices in pesos; the page writes MX$ (round 6)
            # La Noche: GayPV's dated pages for this week give drag at 9pm and go-go at 9:45, 11 and 12:15; the reel's
            # "Go-Go's 10:30 & 1" has no current source, and the agenda carries the dated times (round-7 review)
            if any(re.search(r"\bla noche\b", AR.fold(v)) for v in r_["venues"]) and re.search(r"go-?go", r_["what"], re.I):
                r_["what"] = "Drag at 9pm, go-go sets at 9:45, 11 and 12:15"
    lane_p = os.path.join(BASE, "data", "week_raw", "burly.json")
    lane = json.load(open(lane_p, encoding="utf-8")) if os.path.exists(lane_p) else {}
    fixtures = BL.keep(lane.get("nightly", [])) if lane.get("week") == START_.isoformat() else []
    def tag_txt(t):
        return "".join(w.capitalize() if re.fullmatch(r"[A-Z]{3,}", w) else w for w in re.split(r"(\s|-)", t))  # split keeps the separators
    def _same(x):
        return x

    def hh_row(r, tr=_same):
        detail = tr(re.sub(r"^happy hour(\s*\+\s*|[,.]\s*|$)", "", r["what"].strip(), flags=re.I).strip())
        tags = "".join(f'<span class="tag">{_h.escape(tr(tag_txt(t)))}</span>' for t in r.get("tags", []))
        tm = (r["time_es"] if tr is not _same and r.get("time_es") else
              tr(re.sub(r"(\d{1,2}):00\s*([ap])\.?m\.?", r"\1\2m", r["time"], flags=re.I).lower()))
        return (f'<div class="hh"><span class="t">{_h.escape(tm)}</span><div><b>'
                f'{_h.escape(" · ".join(accent(v) for v in r["venues"]))}</b>{tags}'
                + (f'<small>{_h.escape(detail)}</small>' if detail else "") + "</div></div>")
    every_html, n_hh, n_shows, n_every, EVERY = "", 0, 0, 0, None
    if st:
        def still_on(r):
            m = re.match(r"DEC (\d+)-(\d+)$", r["time"].strip(), re.I)
            return not m or int(m.group(2)) >= START_.day or START_.month != 12
        def ends(t):
            m = re.search(r"-\s*(\d{1,2})(?::(\d\d))?\s*(am|pm)?", t or "", re.I)
            return (int(m.group(1)) % 12 + (0 if (m.group(3) or "pm").lower() == "am" else 12)) * 60 + int(m.group(2) or 0) if m else 9999
        def one_each(rows):
            out = []
            for r in rows:
                segs = re.split(r"(?<=\.)\s+", r["what"])
                for v in r["venues"]:
                    keep = []
                    for sg in segs:
                        m = re.match(r"^([^:]{3,30}):\s*(.+)$", sg)
                        if m and len(r["venues"]) > 1:
                            lab = BB.norm(m.group(1))
                            owner = next((x for x in r["venues"] if BB.norm(x).startswith(lab) or lab.startswith(BB.norm(x))), None)
                            if owner is not None:
                                if owner == v:
                                    keep.append(m.group(2))
                                continue
                        keep.append(sg)
                    out.append(dict(r, venues=[v], what=" ".join(keep)))
            return out
        DRINK = re.compile(r"2x1|3x2|\$\d|margarit|cosmo|beer|cerveza|drinks?\b|cocktail|shots?\b", re.I)
        SHOWY = re.compile(r"show|drag|go-?go|karaoke|music|piano|\bdj\b|bingo|trivia|sports|\bnfl\b|games?\b|dark room|cruising", re.I)
        nightly = [r for r in st["rows"] if r["kind"] == "nightly"]
        deals = [r for r in nightly if DRINK.search(r["what"] + " " + " ".join(r.get("tags", []))) and not SHOWY.search(r["what"])]
        shows = [r for r in nightly if r not in deals]
        show_bars = {BB.norm(v) for r in shows for v in r["venues"]}
        hh = []
        for r in one_each([r for r in st["rows"] if r["kind"] == "daily"]) + deals:
            if BB.norm(r["venues"][0]) in show_bars:  # its shows are listed once, under shows
                r = dict(r, what=re.split(r"\s*\+\s*", r["what"])[0])
            hh.append(r)
        # The happy hours themselves come from data/happy_hours.json: a bar is listed only with a start, an end and a
        # special a source names (The owner, 2026-12-11). The weekly list above still supplies the shows.
        import happy as HHM
        hh = []
        for t in sorted(HHM.load(max(WK.today_pv(), WK.window()[0])), key=lambda t: (t["start"], HHM.hm(t["end"]) or 1440, t["venue"])):
            if not HHM.complete(t):
                continue
            s_, e_ = HHM.hm(t["start"]), HHM.hm(t["end"]) or 24 * 60
            hh.append({"time": HHM.span(s_, e_), "time_es": HHM.span(s_, e_, "es"), "venues": [t["venue"]],
                       "what": HHM.deal_text(t, 9), "tags": ([] if t["days"] == "daily" else [t["days"]]) + list(t.get("tags") or []),
                       "every_day": t.get("every_day", True)})
        # A fixture listed on fewer than seven nights says which ones: Burly's Dec 7 list puts Boys PV and Santos &
        # Pecadores under CLOSED on Monday, so "nightly" was wrong for both (round-6 review, 2026-12-11).
        WD = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        def fx_days(f):
            wds = sorted({__import__("datetime").date.fromisoformat(d).weekday() for d in f.get("dates") or []})
            if not wds or len(wds) == 7:
                return ""
            if wds == list(range(wds[0], wds[-1] + 1)):
                return f"{WD[wds[0]]}-{WD[wds[-1]]}"
            return ", ".join(WD[i] for i in wds)
        shows += [{"time": (fx_days(f) or "nightly") if f["time"].upper() in ("TONIGHT", "TODAY") else f["time"], "venues": f["venues"],
                   "what": f["what"], "tags": [fx_days(f).upper()] if fx_days(f) and f["time"].upper() not in ("TONIGHT", "TODAY") else []}
                  for f in fixtures]
        know = [r for r in st["rows"] if r["kind"] == "standing" and "burly" not in BB.norm(" ".join(r["venues"])) and still_on(r)]
        n_hh, n_shows = len(hh), len(shows)
        # "MON-SAT", "MON-FRI", "NOT TUE": not every day, so the kicker counts them apart (2026-12-11 review)
        PART = re.compile(r"\b(MON|TUE|WED|THU|FRI|SAT|SUN)\s*-\s*(MON|TUE|WED|THU|FRI|SAT|SUN)\b|\bNOT\s+[A-Z]{3}", re.I)
        n_every = sum(1 for r in hh if r.get("every_day"))
        EVERY = {"hh": hh, "shows": shows, "know": know, "source": st["source"], "profile": BB.PROFILE, "row": hh_row,
                 "detail": lambda r: re.sub(r"^happy hour(\s*\+\s*|[,.]\s*|$)", "", r["what"].strip(), flags=re.I).strip(),
                 "tags": lambda r: [tag_txt(t) for t in r.get("tags", [])],
                 "time": lambda r: re.sub(r"(\d{1,2}):00\s*([ap])\.?m\.?", r"\1\2m", r["time"], flags=re.I).lower()}
        a = __import__("datetime").date.fromisoformat(st["listed_week"])
        b = a + __import__("datetime").timedelta(days=6)
        span = f"{WK.MONTHS[a.month - 1]} {a.day} to " + (f"{b.day}" if b.month == a.month else f"{WK.MONTHS[b.month - 1]} {b.day}")
        every_html = (
            '<div class="every"><div><h3 class="colh">Happy hours</h3>' + "".join(hh_row(r) for r in hh) + "</div>"
            '<div class="side"><h3 class="colh">Shows and regular nights</h3>' + "".join(hh_row(r) for r in shows)
            + ('<h3 class="colh next">Good to know</h3>' + "".join(hh_row(r) for r in know) if know else "")
            + "</div></div>"
            '<p class="credit">Happy hours: times and specials from each bar\'s own listing or post, checked December 11. '
            'A bar that doesn\'t post its specials isn\'t listed. '
            f'Shows: from <a href="{_h.escape(st["source"])}" target="_blank" rel="noopener">Burly Bottom Designs</a>\' '
            f'weekly list. They\'re a gift shop at Aquiles Serdán 265-D in Zona Romántica, and every Sunday '
            f'<a href="{BB.PROFILE}" target="_blank" rel="noopener">their Instagram</a> lists the week\'s happy hours and shows. '
            "Bars change their hours, so check with the bar before you go.</p>")
    copy["EVERYDAY"] = every_html or '<p class="note">This week\'s standing list hasn\'t been read yet.</p>'
    copy["EVERY_KICKER"] = ((f"{n_hh} happy hours, " + (f"{n_every} of them every day, " if n_every < n_hh else "all of them every day, ")
                             + f"and {n_shows} shows and regular nights, before you even get to tonight's agenda.")
                            if every_html else "The bars' standing happy hours and nightly shows.")

    SITE_CFG = json.loads(rd("site.json"))
    copy["SITE_URL"] = SITE_CFG["url"]
    # schema.org: the guide itself, plus the week's events (top three a day) so search engines can read the dates
    PFd = PK.load() or {}
    top_ids = [p["id"] for rows in (PFd.get("days") or {}).values() for p in rows]
    wev_ = {e["id"]: e for e in week}
    # the schema names an event the way the page does: the hand-written pick title wins over the scraped one
    NAMED = {p["id"]: p["title"] for rows in (PF.get("days") or {}).values() for p in rows if p.get("title")}
    NAMED[E["id"]] = eotw["name"]

    # Search Console 12/12 flagged missing offers, image, performer, endDate and organizer: event_ld.py fills each one
    # from this week's rows and the listing pages' own markup, and leaves it out when no source has it.
    import event_ld as EL
    import lesbian as _LZ2
    PERF = {p["id"]: p["performer"] for rows in (PF.get("days") or {}).values() for p in rows if p.get("performer")}
    if (PF.get("eotw") or {}).get("performer"):
        PERF[E["id"]] = PF["eotw"]["performer"]
    _ld_rows = [wev_[x] for x in top_ids if x in wev_] + _LZ2.week_rows(week, _LZ2.load() or {})
    lines_report += "; " + EL.harvest([u for e in _ld_rows for u in e["sources"]] + EL.guide_urls())
    _ld_cache = EL.load_cache()

    def ld_event(e):
        nd = lambda x: (x or "").replace("\u2014", ", ").replace("\u2013", "-")
        addr = {"@type": "PostalAddress", "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX"}
        if e.get("address"):
            addr = {"@type": "PostalAddress", "streetAddress": e["address"], **{k: v for k, v in addr.items() if k != "@type"}}
        o = {"@type": "Event", "name": nd(accent(NAMED.get(e["id"]) or e["title"])), "url": e["sources"][0],
             # filed under its night on the page; a calendar wants the day it falls on, so midnight on Friday's list is Saturday 00:00
             "startDate": ((datetime.date.fromisoformat(e["date"]) + datetime.timedelta(days=1)).isoformat() if (e.get("start_time") or "99") < "06:00" else e["date"])
             + ("T" + e["start_time"] + ":00-06:00" if e.get("start_time") else ""),
             "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
             "location": {"@type": "Place", "name": nd(e["venue"]) or "Puerto Vallarta", "address": addr}}
        if e.get("description"):
            o["description"] = nd(e["description"])[:300]
        # the Spanish page passes its translated row ("Gratis", "desde $700 MXN"): read the facts off the English one
        o.update(EL.extra(wev_.get(e["id"], e), SITE_CFG["url"], _ld_cache, PERF.get(e["id"])))
        return o
    graph = [{"@type": "WebSite", "@id": SITE_CFG["url"] + "#site", "name": "PV Gays", "url": SITE_CFG["url"],
              "description": "Puerto Vallarta's weekly queer guide: every LGBTQ+ event this week plus a directory of bars, beaches and community groups.",
              "inLanguage": "en"},
             {"@type": "ItemList", "name": "Top queer events in Puerto Vallarta, " + WK.label(),
              "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": ld_event(wev_[x])}
                                  for i, x in enumerate([x for x in top_ids if x in wev_])]}]
    copy["JSONLD"] = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
    svg = rd("docs", "skyline.svg")
    svg = re.sub(r"^<\?xml[^>]*>\s*", "", svg)
    URL = SITE_CFG["url"]

    def page(tpl, cp, data_, week_, config_):
        html = tpl
        for k, v in cp.items():
            html = html.replace(f"%%{k}%%", v)
        html = (html.replace("%%SKYLINE%%", svg)
                    .replace("%%DATA%%", js(undash(money(data_))))
                    .replace("%%WEEK%%", js(undash(money(week_, {"price"}))))  # app.js labels agenda price tags itself
                    .replace("%%SOURCES%%", js(sources))
                    .replace("%%CONFIG%%", js(undash(money(config_, {"price"}))))
                    .replace("%%APP_JS%%", rd("app.js")))
        left = re.findall(r"%%[A-Z_]+%%", html)
        if left:
            raise SystemExit(f"unfilled placeholders: {left}")
        if "\u2014" in html.split("<script>")[0]:
            raise SystemExit("em dash in page copy")
        return html

    copy.update(SITE_ROOT=URL, LOCALE="en_US", ALT=ES.alternates(URL), LANGSW=ES.switch(False), TOPNAV=SN.links("en", "week"), JUMP=SN.jump("en", SN.HOME["en"]), NAVCSS=SN.CSS)
    config["lang"] = "en"
    html = page(rd("template.html"), copy, data, [{k: v for k, v in e.items() if k not in ("line_es", "why_es", "lg_es", "w_es")} for e in week],
                {k: v for k, v in config.items() if k not in ("day_picks_es", "specials_es", "specials_next_es", "eotw_es")})
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(html)

    # The Spanish edition: same data, same layout, at /es/
    es_html, es_report = ES.build_page(dict(
        tpl=rd("template.html"), page=page, data=data, week=week, sources=sources, config=config, copy=copy, URL=URL,
        WK=WK, TODAY=TODAY, whosts=whosts, wdrag=wdrag, wcab=wcab, wcomm=wcomm, wstats=wstats, live=live, multi=multi,
        n_hh=n_hh, n_shows=n_shows, n_every=n_every, EVERY=EVERY, season=season, posada=posada, STAMP=STAMP, CARD_FILES=CARD_FILES,
        top_ids=top_ids, NAMED=NAMED, ld_event=ld_event, ahead_kicker=ahead_kicker, PULLED=PULLED))
    os.makedirs(os.path.join(SITE, "es"), exist_ok=True)
    open(os.path.join(SITE, "es", "index.html"), "w", encoding="utf-8").write(es_html)

    import calendar_feed as CF  # picks.ics: the calendar people subscribe to, made from the finished pages
    lines_report += "; " + CF.build(html, es_html, SITE, URL)

    # The master list, readable outside the page
    cols = ["name", "section", "score", "status", "kind", "area", "neighborhood", "address", "when", "day_pass", "description", "obscure",
            "website", "instagram", "sources"]
    with open(os.path.join(SITE, "pv_gays_master_list.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for e in data:
            w.writerow([" | ".join(e[c]) if c == "sources" else e.get(c, "") for c in cols])

    out = [f"# PV Gays master list ({len(data)} entries, built {TODAY.isoformat()})", ""]
    for sec in SECTIONS + ["History"]:
        rows = [e for e in data if e["section"] == sec]
        if not rows:
            continue
        out += [f"## {sec} ({len(rows)})", ""]
        for e in rows:
            tag = [f"{e['score']}/5"] + ([e["status"]] if e["status"] != "active" else []) + (["deep cut"] if e.get("obscure") else [])
            where = " · ".join(x for x in [e.get("address"), e.get("neighborhood")] if x)
            out.append(f"- **{e['name']}** ({', '.join(tag)}){' · ' + where if where else ''}")
            if e.get("when"):
                out.append(f"  - When: {e['when']}")
            if e.get("day_pass"):
                out.append(f"  - {e['day_pass']}")
            out.append(f"  - {e['description']}")
            own = " ".join(u for u in (e.get("website"), e.get("instagram")) if u)
            if own:
                out.append(f"  - Own pages: {own}")
            out.append(f"  - Sources: {' '.join(e['sources'])}")
        out.append("")
    open(os.path.join(SITE, "PV_GAYS_MASTER_LIST.md"), "w", encoding="utf-8").write("\n".join(out))
    import lesbian as LZ
    lz_report = LZ.build(week, live, URL, papel_svg)
    import guides as GD
    lz_report += "; " + GD.build()
    import topics as TP  # tonight, gay bars, drag, beach, 2027, hotels: read back out of the two pages written above
    lz_report += "; " + TP.build()
    import submit as SU  # how venues send us their calendar, and which ones we read
    lz_report += "; " + SU.build()
    import privacy as PR  # what we keep and how to have it deleted; Facebook reads it too
    lz_report += "; " + PR.build()
    import lost_page as LP  # what an address that isn't there shows
    lz_report += "; " + LP.build()
    print(f"index.html {len(html)//1024} KB; es/index.html {len(es_html)//1024} KB ({es_report}); {lines_report}; {lz_report}; {len(data)} entries; "
          f"{len(live)} live; bars {bars}; week {len(week)} events from {len(whosts)} hosts")


if __name__ == "__main__":
    main()
