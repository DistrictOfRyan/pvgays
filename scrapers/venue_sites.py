#!/usr/bin/env python
"""PV Gays week lane `venue_sites`: gay venues whose OWN website publishes a weekly schedule.

Why this lane exists: on 2026-12-11 the Eagle's whole weekly lineup (21 events: pickleball, yoga,
drawing class, underwear, sling, leather, jockstrap and frat nights, Sunday Funday) was missing
from the week, because nothing read eaglepuertovallarta.com/en/schedule. A venue's own schedule
page beats any guide, so each one gets a parser here.

A page usually shows its current week only. When it does not cover the week being built, its
nights are carried to the same weekday and marked projected; the card says which week the venue
published and to check their page.

    python scrapers/venue_sites.py [--week YYYY-MM-DD]     rewrites data/week_raw/venue_sites.json
"""
import datetime as dt, html, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "week_raw", "venue_sites.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
sys.path.insert(0, ROOT)
import week as WEEK  # noqa: E402

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def get(u):
    r = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(r, timeout=30) as x:
        return x.read().decode("utf-8", "replace")


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def t24(s):
    m = re.match(r"\s*(\d{1,2})(?::(\d\d))?\s*([ap])\.?\s*m", s.strip(), re.I)
    if not m:
        return None
    return "%02d:%02d" % (int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0), int(m.group(2) or 0))


def label(t):
    h, m = map(int, t.split(":"))
    return "%d%s%s" % ((h % 12) or 12, ":%02d" % m if m else "", "pm" if h >= 12 else "am")


def eagle_hint(title, desc):
    s = (title + " " + desc).lower()
    if re.search(r"christmas|navidad|new year|posada|thanksgiving|halloween|easter", title.lower()):
        return "holiday"
    if re.search(r"pickleball|yoga", s):
        return "sports-fitness"
    if re.search(r"drawing|lingo|spanish|class", s):
        return "classes"
    if re.search(r"leather|sling|fetish|jockstrap|underwear|harness|gear", s):
        return "bear-leather"
    return "party-club"


# A line ending in a price ("300 MXN.", "On the rooftop. 300 MXN.") or a button label is never an event title.
EAGLE_NOT_TITLE = re.compile(r"\d[\d,.]*\s*(?:MXN|pesos|USD)\.?\s*$|^(?:register|book now|buy tickets)\b", re.I)


def eagle(year_hint, days=None):
    """eaglepuertovallarta.com/en/schedule: <section aria-labelledby=mon> <h2>Monday, Dec 7</h2>
    <li><time/> title (a <span>, or an <a> to the session's own event page) note <a data-register-button/></li>

    Since the week of Dec 14 a session with its own event page puts its title in an <a class="text-lg"> and adds a
    "Register and pay" button, so the first <span> is the price line. Reading spans[0] as the title published
    "300 MXN." as four Eagle events; the title is now the text-lg element and every other line is the note."""
    u = "https://eaglepuertovallarta.com/en/schedule"
    page = get(u)
    rows = []
    for sec in re.findall(r"<section aria-labelledby=\"\w+\".*?</section>", page, re.S):
        h = re.search(r"<h2[^>]*>([^<]+)</h2>", sec)
        m = re.match(r"\s*\w+day,\s+([A-Za-z]{3})\w*\s+(\d{1,2})", text(h.group(1)) if h else "")
        if not m:
            continue
        mon, day = MONTHS[m.group(1).lower()], int(m.group(2))
        year = year_hint if abs(mon - dt.date.today().month) < 6 else (year_hint + 1 if mon < 6 else year_hint - 1)
        d = dt.date(year, mon, day)
        for li in re.findall(r"<li[^>]*>(.*?)</li>", sec, re.S):
            tm = re.search(r"<time[^>]*>(.*?)</time>", li, re.S)
            parts = [(attrs, text(inner)) for tag, attrs, inner in re.findall(r"<(a|span)\b([^>]*)>(.*?)</\1>", li, re.S)
                     if not (tag == "a" and ("data-register-button" in attrs or "#register" in attrs))]
            parts = [p for p in parts if p[1]]
            if not tm or not parts:
                continue
            ti = next((i for i, (attrs, _) in enumerate(parts) if re.search(r'class="[^"]*\btext-lg\b', attrs)), 0)
            title = parts[ti][1]
            if EAGLE_NOT_TITLE.search(title):  # fail the lane loudly rather than publish a price as an event
                raise ValueError("Eagle %s row title %r is a price or note line; the schedule layout changed" % (d, title))
            rows.append({"date": d, "start_time": t24(text(tm.group(1))), "title": title,
                         "desc": " ".join(t for i, (_, t) in enumerate(parts) if i != ti)})
    rows += eagle_specials(page, year_hint, days, rows)
    return u, rows


def first_time(s):
    """The first clock time in a line: "Doors at 6 PM, dinner served at 7 PM" -> "18:00"."""
    m = re.search(r"\d{1,2}(?::\d\d)?\s*[ap]\.?\s*m\b", s or "", re.I)
    return t24(m.group(0)) if m else None


def eagle_specials(page, year_hint, days, weekly):
    """The schedule page's "Upcoming special events" cards: <li data-event-until="2026-12-24"> <a href="/en/events/slug">
    <h3>title</h3> <p>Thursday, December 24</p> <p>time line</p> <p>price line</p> ...</a></li>.

    Added 2026-12-15: the weekly sections only show the current week, so Christmas Eve, Christmas Day and New Year's
    Eve never reached a build. A card with no date (data-event-until="") is a recurring class already in the weekly
    sections and is skipped. A dated card comes back with exact=True: main() puts it on its own date only, never
    projects it, and does not let it decide whether the weekly schedule covers the week. When the weekly sections
    list the same title on the same date, that weekly row is marked one_off (so a projected week does not repeat it a
    week later) and no second row is made. Title, date and time come from the card; the description comes from the
    event page's own schema.org Event, whose startDate must agree with the card or the card is left out."""
    sec = re.search(r'<section aria-labelledby="upcoming-events[^"]*".*?</section>', page, re.S)
    out = []
    for until, li in re.findall(r'<li data-event-until="([^"]*)"[^>]*>(.*?)</li>', sec.group(0) if sec else "", re.S):
        h3, href = re.search(r"<h3[^>]*>(.*?)</h3>", li, re.S), re.search(r'href="(/[^"#]+)"', li)
        if not until or not h3 or not href:
            continue
        title, ps = text(h3.group(1)), [text(x) for x in re.findall(r"<p[^>]*>(.*?)</p>", li, re.S)]
        ps = [p for p in ps if p and not p.lower().startswith("see details")]
        dm = next((m for m in (re.match(r"\w+day,\s+([A-Za-z]{3})\w*\s+(\d{1,2})$", p) for p in ps) if m), None)
        if not dm:
            continue
        y = int(until[:4]) if re.match(r"\d{4}-", until) else year_hint
        d = dt.date(y, MONTHS[dm.group(1).lower()], int(dm.group(2)))
        same = [r for r in weekly if r["date"] == d and re.sub(r"\W", "", r["title"].lower()) == re.sub(r"\W", "", title.lower())]
        for r in same:
            r["one_off"] = True
        if same or (days and d not in days):
            continue
        lines = [p for p in ps if p != dm.group(0)]
        tline = next((p for p in lines if first_time(p)), "")
        url = "https://eaglepuertovallarta.com" + href.group(1)
        desc, price = "", ""
        try:
            ld = [json.loads(x) for x in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", get(url), re.S)]
            ev = next((x for x in ld if isinstance(x, dict) and x.get("@type") == "Event"), None)
        except Exception:
            ev = None
        if ev and ev.get("startDate") and ev["startDate"][:10] != d.isoformat():
            continue  # the card and the event page disagree on the date: leave it out rather than guess
        if ev and ev.get("description"):
            desc = re.sub(r"\s+", " ", ev["description"]).strip()
        else:  # no event page to read: the card's own lines (a time line with more than a time, and the prices)
            desc = " ".join(p.rstrip(".") + "." for p in lines if (p == tline and not re.fullmatch(r"[\d:]+\s*[AP]M", p, re.I))
                            or re.search(r"\d\s*(?:MXN|USD)|free", p, re.I))
        pl = next((p for p in lines if re.fullmatch(r"\d[\d,]*\s*MXN\.?", p)), None)  # one plain price, e.g. "300 MXN"
        if pl:
            price = pl.rstrip(".")
        out.append({"date": d, "start_time": first_time(tline), "title": title, "desc": desc, "price": price, "url": url,
                    "exact": True})
    return out


JETS_ITEMS = [  # FareHarbor items whose PUBLIC departures belong on the week (private charters never do)
    (97393, "Jet's Public Naked Beach Tour (men only)",
     "Men-only nude boat trip to a boat-access-only beach, with open bar and food. Check in from 10:30am at La Chachalaca "
     "(Francisca Rodriguez 136), the boat leaves Los Muertos Pier at 11 and the day runs about six hours. Clothing optional, "
     "18 and over; you need to be able to swim and climb a ladder.", "boat"),
    (737838, "Jet's Sunset & Bioluminescence Plankton Tour",
     "Public evening boat tour from Jet's, the gay-run outfit behind the naked beach tours; everyone welcome. Check in at "
     "La Chachalaca (Francisca Rodriguez 136) 30 minutes before departure; about 2 to 3 hours on a 33-foot panga.", "boat"),
]


def jets(year_hint, days=None):
    """Jet's Private Boat Tours' own FareHarbor booking calendar (public JSON the booking widget reads)."""
    months = sorted({(d.year, d.month) for d in (days or [dt.date.today()])})
    rows = []
    for pk, title, desc, hint in JETS_ITEMS:
        for y, mth in months:
            cal = json.loads(get("https://fareharbor.com/api/v1/companies/jetsprivateboattours/items/%d/calendar/%d/%02d/" % (pk, y, mth)))
            for wk in cal["calendar"]["weeks"]:
                for day in wk["days"]:
                    for a in day.get("availabilities") or []:
                        if a.get("is_unlisted"):
                            continue
                        st, en = a["start_at"], a.get("end_at") or ""
                        rows.append({"date": dt.date.fromisoformat(st[:10]), "start_time": st[11:16], "end_time": en[11:16] or None,
                                     "title": title, "desc": desc + (" Jet's calendar says: %s." % a["headline"].strip().rstrip(".") if a.get("headline") else ""),
                                     "hint": hint, "url": "https://fareharbor.com/embeds/book/jetsprivateboattours/items/%d/calendar/" % pk,
                                     "price": "", "sold_out": bool(a.get("is_sold_out"))})
    return "https://fareharbor.com/embeds/book/jetsprivateboattours/", rows


LUNA_SHOWS = ["crazy-senoritas"]  # Luna Lounge's drag show; its other dinner-theater shows have no queer basis of their own


def luna(year_hint, days=None):
    """Luna Lounge Bucerias: show records live in the site's app bundle, dates on its FareHarbor booking calendar."""
    months = sorted({(d.year, d.month) for d in (days or [dt.date.today()])})
    home = get("https://lunaloungebucerias.com/")
    js = get("https://lunaloungebucerias.com" + re.search(r'src="(?:https://lunaloungebucerias\.com)?(/assets/index-[^"]+\.js)"', home).group(1))
    rows = []
    for slug in LUNA_SHOWS:
        i = js.find('slug:"%s"' % slug)
        if i < 0:
            continue
        o = js[i: js.find("{slug:", i + 10)]
        g = lambda k: (re.search(k + r':"((?:[^"\\]|\\.)*)"', o) or [None, ""])[1]
        pk = int(re.search(r"/items/(\d+)/", g("ticketLink")).group(1))
        pp = re.search(r"pricePerPerson:(\d+)", o)
        desc = re.split(r"(?<=[.!?]) ", re.sub(r"\s*[\u2014\u2013]\s*", ", ", g("descriptionEn")))
        sched = g("scheduleEn").replace(" \u2013 ", " to ").replace(" - ", " to ").replace(" \u00b7 ", "; ")
        desc = " ".join(desc[:2]) + " Dinner theater from %s. Schedule: " + sched + "."
        for y, mth in months:
            cal = json.loads(get("https://fareharbor.com/api/v1/companies/lunaloungebucerias/items/%d/calendar/%d/%02d/" % (pk, y, mth)))
            for wk in cal["calendar"]["weeks"]:
                for day in wk["days"]:
                    for a in day.get("availabilities") or []:
                        if a.get("is_unlisted"):
                            continue
                        st, en = a["start_at"], a.get("end_at") or ""
                        rows.append({"date": dt.date.fromisoformat(st[:10]), "start_time": st[11:16], "end_time": en[11:16] or None,
                                     "title": g("nameEn"),
                                     "desc": desc % label(st[11:16]), "hint": "drag-cabaret",
                                     "url": "https://lunaloungebucerias.com/shows/" + slug,
                                     "price": ("MXN %s per person" % format(int(pp.group(1)), ",")) if pp else "",
                                     "sold_out": bool(a.get("is_sold_out"))})
    return "https://lunaloungebucerias.com/", rows


# Playroom's activities page (playroompv.com/actividades) embeds a public Google Calendar, and that calendar is the
# lineup its daily Instagram Story shows (Gaymer Night, the LGBTQ+ TCG meetup, Spanish class, the 50+ cards meetup, the
# Kink & Leather Social). Stories cannot be read through the Graph API, so the calendar's iCal feed is the source.
# Added 2026-12-16 after the owner sent that day's "Hoy en Playroom" Story and asked why none of it was on the site.
PLAYROOM_ICS = "https://calendar.google.com/calendar/ical/playroompvinfo%40gmail.com/public/basic.ics"
MX = dt.timezone(dt.timedelta(hours=-6))  # America/Mexico_City: no DST since 2022, and the feed's VTIMEZONE is -0600 all year


def _ics_text(v):
    return re.sub(r"\s+", " ", v.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";")
                  .replace("\\\\", "\\")).strip()


def _ics_when(prop):
    """'DTSTART;TZID=America/Mexico_City:20261216T200000' / 'DTSTART:20261218T003000Z' / 'DTSTART;VALUE=DATE:20261222'
    -> (naive local datetime, all_day)."""
    v = prop.split(":", 1)[1].strip()
    if "T" not in v:
        return dt.datetime(int(v[:4]), int(v[4:6]), int(v[6:8])), True
    t = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        t = t.replace(tzinfo=dt.timezone.utc).astimezone(MX).replace(tzinfo=None)
    return t, False


def playroom_hint(title, desc):
    s = (title + " " + desc).lower()
    if re.search(r"posada|navide|navidad|noche vieja|noche buena|a\S*o nuevo|christmas|new year", s):
        return "holiday"
    if re.search(r"kink|leather|puppy", s):
        return "bear-leather"
    if re.search(r"\bclases?\b|\bclass(es)?\b|tejido|knit", s):
        return "classes"
    return "games"  # a gamer bar: TCG, Magic drafts, D&D, Catan, card and board game nights


def playroom(year, days):
    from dateutil.rrule import rrulestr
    raw = get(PLAYROOM_ICS).replace("\r\n", "\n").replace("\n ", "").replace("\n\t", "")
    blocks = [b.split("END:VEVENT")[0] for b in raw.split("BEGIN:VEVENT")[1:]]
    lo, hi = dt.datetime.combine(days[0], dt.time()), dt.datetime.combine(days[-1], dt.time(23, 59))
    evs, moved = [], set()
    for b in blocks:
        f = {}
        for line in b.strip().split("\n"):
            k = re.split(r"[;:]", line, maxsplit=1)[0]
            f.setdefault(k, []).append(line)
        if "DTSTART" not in f or "SUMMARY" not in f or "CANCELLED" in "".join(f.get("STATUS", [])):
            continue
        if "RECURRENCE-ID" in f:  # one changed night of a series (Dec 16: the weekly Gaymer Night became a Posada)
            moved.add((f["UID"][0], _ics_when(f["RECURRENCE-ID"][0])[0]))
        evs.append(f)
    occ, closed = [], set()
    for f in evs:
        start, all_day = _ics_when(f["DTSTART"][0])
        end = _ics_when(f["DTEND"][0])[0] if "DTEND" in f else None
        dur = (end - start) if end else None
        title = _ics_text(f["SUMMARY"][0].split(":", 1)[1])
        desc = _ics_text(f["DESCRIPTION"][0].split(":", 1)[1]) if "DESCRIPTION" in f else ""
        uid = f["UID"][0]
        if "RRULE" in f:
            rule = f["RRULE"][0].split(":", 1)[1]
            m = re.search(r"UNTIL=(\d{8})(T\d{6}Z?)?", rule)
            if m:  # dateutil wants UNTIL as naive as DTSTART; the feed writes it in UTC
                u = _ics_when("X:" + m.group(1) + (m.group(2) or ("T235959" if not all_day else "")))[0]
                rule = rule.replace(m.group(0), "UNTIL=" + u.strftime("%Y%m%dT%H%M%S"))
            ex = {_ics_when("X:" + v)[0] for line in f.get("EXDATE", []) for v in line.split(":", 1)[1].split(",")}
            starts = [s for s in rrulestr(rule, dtstart=start).between(lo - dt.timedelta(days=1), hi, inc=True)
                      if s not in ex and (uid, s) not in moved]
        else:
            starts = [start]
        for s in starts:
            if all_day:
                span = max(1, (dur.days if dur else 1))
                if re.search(r"cerrad|closed", title, re.I):
                    closed |= {(s + dt.timedelta(days=i)).date() for i in range(span)}
                continue  # an all-day row is a closure or shop hours, not a night out
            occ.append({"date": s.date(), "start": s, "end": (s + dur) if dur else None, "title": title, "desc": desc,
                        "series": "RRULE" in f})
    occ.sort(key=lambda o: (o["date"], o["start"]))
    rows = []
    for o in occ:
        if not (days[0] <= o["date"] <= days[-1]):
            continue
        if o["series"] and o["date"] in closed:
            continue  # a weekly night on a day the calendar marks the bar closed (Dec 24 and 25)
        base = re.sub(r"\s*\(sesi\S*n \d+\)\s*$", "", o["title"], flags=re.I).strip()
        prev = rows[-1] if rows else None
        if prev and prev["_base"] == base and prev["date"] == o["date"] and prev["_end"] == o["start"]:
            prev["end_time"], prev["_end"], prev["title"] = (o["end"].strftime("%H:%M") if o["end"] else None), o["end"], base
            continue  # back-to-back sessions of one class read as one block, the way the Story lists it
        note = "On Playroom's own events calendar (playroompv.com/actividades)."
        rows.append({"date": o["date"], "start_time": o["start"].strftime("%H:%M"),
                     "end_time": o["end"].strftime("%H:%M") if o["end"] else None, "title": base,
                     "desc": ((o["desc"][:240].rsplit(" ", 1)[0] + "...") if len(o["desc"]) > 240 else o["desc"]) + (" " if o["desc"] else "") + note,
                     "url": "https://www.playroompv.com/actividades", "price": "", "exact": False,
                     "_base": base, "_end": o["end"]})
    for r in rows:
        r.pop("_base"), r.pop("_end")
    return PLAYROOM_ICS, rows


VENUES = [
    {"key": "eagle", "parse": eagle, "venue": "Eagle Puerto Vallarta", "short": "the Eagle", "address": "Camichín 221",
     "neighborhood": "Zona Romantica", "queer_basis": "Gay leather bar and men's social club; its own weekly schedule",
     "url": "https://eaglepuertovallarta.com/en/schedule", "hint": eagle_hint},
    # Jet's posts exact departures (date + time) on its booking calendar, so it is never projected: a week with no
    # public departure gets no rows. Added 2026-12-11 after the owner asked why the naked tours were missing.
    {"key": "jets", "parse": jets, "venue": "Jet's Naked Beach Tour",  # exactly the directory name, so the merge finds its queer level (a longer label got the rows dropped) "short": "Jet's",
     "address": "Check-in at La Chachalaca, Francisca Rodriguez 136", "neighborhood": "Zona Romantica",
     "queer_basis": "Gay-run boat operator; the public naked beach tour is men only", "url": "https://jetsnakedbeach.com/",
     "hint": lambda title, desc: "boat", "exact_only": True},
    # Luna Lounge's drag dinner theater; dates come from its own FareHarbor calendar, so never projected. Found 2026-12-11
    # via the ChatGPT dive-4 week calendar (Crazy Senoritas, biweekly Tuesdays in December, weekly from Jan 5).
    {"key": "luna", "parse": luna, "venue": "Luna Lounge", "short": "Luna Lounge",
     "address": "Av. México 27, Centro, Bucerías", "neighborhood": "Bucerías",
     "queer_basis": "Crazy Señoritas is a drag comedy show, Luna Lounge's longest-running production",
     "url": "https://lunaloungebucerias.com/shows/crazy-senoritas", "hint": lambda title, desc: "drag-cabaret", "exact_only": True},
    # Playroom's own public calendar; every night is dated there, so never projected.
    {"key": "playroom", "parse": playroom, "venue": "Playroom PV", "short": "Playroom",
     "address": "Venustiano Carranza 370", "neighborhood": "Zona Romantica",
     "queer_basis": "Listed by GayPV and Out & About PV among the Zona Romantica gay bars; nights from its own public calendar",
     "url": "https://www.playroompv.com/actividades", "hint": playroom_hint, "exact_only": True},
]


def posted(days):
    """The events somebody read by hand on a venue's or organizer's own post (data/venue_posts.json; candidates come from
    tools/ig_venue_watch.py and the weekly Facebook read), for these days. tools/add_late.py and tools/check_posts.py use it too."""
    wd = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
    pfile = os.path.join(ROOT, "data", "venue_posts.json")
    out = []
    for r in (json.load(open(pfile, encoding="utf-8"))["rows"] if os.path.exists(pfile) else []):
        on = {dt.date.fromisoformat(x) for x in r.get("dates", [])}
        if r.get("weekly"):
            until = dt.date.fromisoformat(r["until"]) if r.get("until") else days[-1]
            on |= {d for d in days if d.weekday() in {wd[x] for x in r["weekly"].split(",")} and d <= until}
        on -= {dt.date.fromisoformat(x) for x in r.get("except", [])}  # nights a special replaces the weekly show (The Top, Dec 24-25)
        for d in sorted(on & set(days)):
            st, et = r.get("start_time"), r.get("end_time")
            out.append({
                "title": r["title"], "date": d.isoformat(), "start_time": st, "end_time": et,
                "time_label": (label(st) + ("-" + label(et) if et else "")) if st else "", "venue": r["venue"], "address": r.get("address", ""),
                "neighborhood": r.get("neighborhood", ""), "price": r.get("price", ""), "url": r["url"],
                "source": r["url"].split("/")[2], "description": r["description"],
                "category_hint": r.get("category_hint", "other"), "queer_basis": r.get("basis") or "Announced on the venue's own Instagram (%s)" % r["posted"],
                "recurring_from_schedule": bool(r.get("weekly")) and d not in {dt.date.fromisoformat(x) for x in r.get("dates", [])},
                "site_schedule": True, "venue_site_mode": "venue post"})
    return out


def main():
    wk = sys.argv[sys.argv.index("--week") + 1] if "--week" in sys.argv else WEEK.window()[0].isoformat()
    start = dt.date.fromisoformat(wk)
    days = [start + dt.timedelta(days=i) for i in range(7)]
    events, tried = [], []
    for v in VENUES:
        try:
            src, rows = v["parse"](start.year, days)
        except Exception as ex:
            tried.append({"venue": v["venue"], "result": "failed: %s" % ex})
            continue
        # A dated one-off (exact=True: the Eagle's special events) goes on its own date only. It is never projected and
        # never decides whether the weekly schedule covers this week, so next week's Christmas Eve card cannot switch
        # the venue to "published" and drop the carried weekly lineup.
        exact = [r for r in rows if r.get("exact") and r["date"] in days]
        rows = [r for r in rows if not r.get("exact")]

        def add(r, target, note, mode):
            url = r.get("url") or v["url"]
            events.append({
                "title": r["title"], "date": target.isoformat(), "start_time": r["start_time"], "end_time": r.get("end_time"),
                "time_label": label(r["start_time"]) if r["start_time"] else "", "venue": v["venue"],
                "address": v["address"], "neighborhood": v["neighborhood"], "price": r.get("price", ""),
                "url": url, "source": url.split("/")[2], "description": (r["desc"] + note).strip(),
                "category_hint": r.get("hint") or v["hint"](r["title"], r["desc"]), "queer_basis": v["queer_basis"],
                "recurring_from_schedule": mode == "projected", "site_schedule": True, "venue_site_mode": mode})

        n0 = len(events)
        pub = sorted({r["date"] for r in rows})
        covers = set(days) & set(pub)
        mode = "published" if covers else "projected"
        if not pub:
            result = "page parsed, no dated rows"
        elif not covers and v.get("exact_only"):
            result = "no public departures listed for this week"
        elif not covers and (start - pub[-1]).days > 14:
            result = "published week %s..%s is too old to carry" % (pub[0], pub[-1])
        else:
            for r in rows:
                if mode == "published" and r["date"] not in covers:
                    continue
                if mode == "projected" and r.get("one_off"):
                    continue  # a one-night event that happened to be on the published week (the Dec 20 Christmas Market)
                target = r["date"] if mode == "published" else next(d for d in days if d.weekday() == r["date"].weekday())
                note = "" if mode == "published" else (" On %s's own weekly schedule for %s %d to %d; check their page for changes."
                                                        % (v["short"], pub[0].strftime("%b"), pub[0].day, pub[-1].day) if pub[0].month == pub[-1].month else
                                                        " On %s's own weekly schedule for %s %d to %s %d; check their page for changes."
                                                        % (v["short"], pub[0].strftime("%b"), pub[0].day, pub[-1].strftime("%b"), pub[-1].day))
                if r.get("sold_out"):
                    note += " Sold out on the booking calendar; ask about the waitlist."
                add(r, target, note, mode)
            result = "%s: %d rows from %s (published %s..%s)" % (mode, len(events) - n0, src, pub[0], pub[-1])
        for r in exact:
            add(r, r["date"], "", "special event")
        if exact:
            result += "; %d dated special event%s" % (len(exact), "" if len(exact) == 1 else "s")
        tried.append({"venue": v["venue"], "result": result})
    mine = posted(days)
    events += mine
    tried.append({"venue": "venue posts (data/venue_posts.json)", "result": "%d rows in this week" % len(mine)})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"lane": "venue_sites", "week": wk, "run_at": dt.datetime.now().isoformat(timespec="seconds"),
               "events": events, "sources_tried": tried}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for t in tried:
        print(t["venue"], "|", t["result"])
    print("rows", len(events))
    return 0 if events else 1


if __name__ == "__main__":
    sys.exit(main())
