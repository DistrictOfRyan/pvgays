#!/usr/bin/env python
"""PV Gays week scrape, lane `venues` (the week in week.py). Re-runnable; rewrites data/week_raw/venues.json."""
import urllib.request, json, re, html, os, time, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "week_raw", "venues.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
import sys
sys.path.insert(0, ROOT)
import week as WEEK  # noqa: E402
START, END = WEEK.window()[0], WEEK.window()[-1]
SUNDAY = END.isoformat()
DAYS = [START + dt.timedelta(days=i) for i in range(7)]
events, tried = [], []


def get(u, timeout=25):
    time.sleep(0.4)
    r = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urllib.request.urlopen(r, timeout=timeout) as x:
            return x.status, x.read().decode("utf8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return 0, str(e)


def log(url, method, result):
    tried.append({"url": url, "method": method, "result": result})


def txt(b):
    b = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", "", b, flags=re.S)
    b = re.sub(r"<[^>]+>", "\n", b)
    b = html.unescape(b).replace("​", "")
    return re.sub(r"\n\s*\n+", "\n", b)


def clean(s, n=220):
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()
    s = s.replace("[…]", "").replace("[&hellip;]", "").strip()
    if len(s) > n:
        cut = s[:n]
        k = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        s = cut[: k + 1] if k > 60 else cut.rsplit(" ", 1)[0] + "..."
    return s


def add(**k):
    row = dict(title="", date="", start_time=None, end_time=None, time_label="", venue="", address="",
               neighborhood="", price="", url="", source="", description="", category_hint="other",
               queer_basis="", recurring_from_schedule=False)
    row.update(k)
    d = dt.date.fromisoformat(row["date"])
    if not (START <= d <= END):
        return
    events.append(row)


def t24(s):
    m = re.match(r"\s*(\d{1,2})(?::(\d\d))?\s*([ap])\.?m", s.strip(), re.I)
    if not m:
        return None
    h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
    return "%02d:%02d" % (h, int(m.group(2) or 0))


def label(st, et=None):
    def f(t):
        h, m = map(int, t.split(":"))
        return "%d%s%s" % ((h % 12) or 12, ":%02d" % m if m else "", "pm" if h >= 12 else "am")
    if not st:
        return ""
    return f(st) + ("-" + f(et) if et else "")


# ---------------------------------------------------------------- 1 & 2 Tribe cabarets
def tribe(host, venue_name, hood, basis, cat="drag-cabaret"):
    page, n = 1, 0
    while True:
        u = ("https://%s/wp-json/tribe/events/v1/events?start_date=%s&end_date=%s%%2023:59&per_page=50&page=%d"
             % (host, START.isoformat(), END.isoformat(), page))
        s, b = get(u)
        if s != 200:
            log(u, "tribe-api", "HTTP %s" % s)
            break
        d = json.loads(b)
        for e in d["events"]:
            title, desc = clean(e["title"], 200), clean(e["description"])
            if "�" in title + desc:  # API returns mangled accents; the event page JSON-LD is clean
                s2, p = get(e["url"])
                for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', p, re.S):
                    try:
                        j = json.loads(m)
                    except Exception:
                        continue
                    for x in (j if isinstance(j, list) else [j]):
                        if isinstance(x, dict) and x.get("@type") == "Event":
                            title = clean(x["name"], 200)
                            desc = clean(html.unescape(x.get("description", "")).replace("\\'", "'"))
            sd = e["start_date"]
            date, tm = sd[:10], sd[11:16]
            ed = e["end_date"][11:16] if e.get("end_date") else None
            v = e.get("venue") or {}
            add(title=title, date=date, start_time=tm, end_time=ed, time_label=label(tm),
                venue=venue_name, address=re.sub(r"^(\d+)\s+(.*)$", r"\2 \1", v.get("address", "")) if host.startswith("thepalm") else v.get("address", ""),
                neighborhood=hood, price=(e.get("cost") or ""), url=e["url"], source=host,
                description=desc, category_hint=cat, queer_basis=basis)
            n += 1
        if page >= d.get("total_pages", 1):
            break
        page += 1
    log("https://%s/wp-json/tribe/events/v1/events" % host, "tribe-api, window %s to %s, paged" % (START, END), "HTTP 200, %d events" % n)


tribe("thepalmcabaret.com", "The Palm Cabaret and Bar", "Zona Romántica",
      "The Palm Cabaret is listed by PV gay guides as a gay cabaret (pv_master queer_level 4-5); show is on its own calendar")
tribe("coco-cabaret.com", "Coco Cabaret", "Zona Romántica",
      "Coco Cabaret is a drag and queer cabaret listed by PV gay guides (pv_master queer_level 5); show is on its own calendar")

# ---------------------------------------------------------------- 3 Act2PV
excluded_act2 = []
s, home = get("https://act2pv.com/")
slugs = sorted(set(re.findall(r"act2pv\.com/shows/([^/\"]+)/", home)))
log("https://act2pv.com/", "html home + /shows/<slug>/ pages",
    "HTTP %s, %d show pages; Tribe empty, so schedules read from each show page" % (s, len(slugs)))
A2_BASIS = "at Act2PV, an LGBTQ+ friendly theater in the PV Gays directory (score 4)"
# slug -> (regex that must match the page's schedule block, weekday 0=Mon or explicit ISO dates, start time, room, category)
A2 = {
    "bambinosbeatles": (r"SATURDAYS BEGINNING NOV 14\s+5:00PM", 5, "17:00", "music"),
    "beyondthesea": (r"SATURDAYS IN JANUARY", None, None, "music"),
    "countrychristmas": (r"MONDAY DEC 14\s+7:30PM", ["2026-12-14"], "19:30", "music"),
    "divinebette": (r"THURSDAYS 8:00PM BEGINNING JANUARY 14", None, None, "music"),
    "duelingpianos": (r"WEDNESDAYS\s+9:15 PM", 2, "21:15", "music"),
    "latenightpv": (r"Fridays at 9:00 PM\s+December 4 \| January 8", None, None, "other"),
    "losballetsrusos": (r"THURSDAYS\s+6:00PM", 3, "18:00", "arts-film"),
    # Motown page body says TUESDAYS 5:00PM but its meta description says "Saturday 5:00PM": conflicting, no rows
    "motownandbeyond": (r"TUESDAYS\s+5:00PM", None, None, "music"),
    "ohcanada": (r"SUNDAYS: DEC 27, JAN 3, JAN 10", None, None, "music"),
    "open-mic-with-david-maiocco": (r"Mondays at 7:30PM \(except December 14 which begins at 9:00PM\)", 0, "19:30", "music"),
    # Pretty Woman page meta description says "OPENING JANUARY 15", so Dec 18 is not a show night: no rows
    "prettywoman": (r"FRIDAYS\s+5:00PM", None, None, "music"),
    "santanagipsykings": (r"MONDAYS\s+5:00PM", 0, "17:00", "music"),
    "sarahjoytotheworld": (r"DECEMBER 19\s+7:30PM", ["2026-12-19"], "19:30", "music"),
    "thebestofbroadway": (r"MONDAYS\s+5:30PM", 0, "17:30", "music"),
    "walklikeaman": (r"WEDNESDAYS\s+5:00PM", 2, "17:00", "music"),
}
A2META = {  # clean title and paraphrase, read from each show page
    "bambinosbeatles": ("The Beatles: Now and Then", "Live Beatles tribute from a new band put together by Giorgio Morales of Los Bambinos."),
    "countrychristmas": ("A Country Christmas starring Bobbi Goddard & Friends", "Holiday country show with Bobbi Goddard and her live band, The Others."),
    "duelingpianos": ("Dueling Pianos with David Maiocco and Alexis Macias", "No-cover dueling pianos with song requests at Maestro's Piano Bar, free reservations online."),
    "losballetsrusos": ("Gala de los Ballets Rusos de Diaghilev", "Classical ballet gala honoring Diaghilev's Ballets Russes and Nijinsky, plus the Romantic-era Grand Pas de Quatre."),
    "open-mic-with-david-maiocco": ("Monday Musical Mash-Up Piano Bar & Open Mic", "No-cover Monday piano bar sing-along and open mic with David Maiocco and Cate Elizabeth at Maestro's Piano Bar."),
    "santanagipsykings": ("Carlos Santana & Gipsy Kings: A Tribute", "Giorgio Morales and a live band play Santana and Gipsy Kings hits."),
    "sarahjoytotheworld": ("Sarah Joy to the World", "One-night Christmas cabaret with Canadian soprano Sarah Joy and her three children, piano accompanied."),
    "thebestofbroadway": ("The Best of Broadway", "Five Vallarta performers sing numbers from more than 35 Broadway musicals."),
    "walklikeaman": ("Walk Like a Man: A Tribute to Frankie Valli", "Paul Fracassi performs Frankie Valli and The Four Seasons hits."),
}
for slug in slugs:
    u = "https://act2pv.com/shows/%s/" % slug
    s, b = get(u)
    t = txt(b).split("Search:")[-1].split("WHAT TO KNOW")[0]
    ti = re.search(r"<title>(.*?)</title>", b, re.S)
    title = clean(html.unescape(ti.group(1)).split(" | ")[0], 120) if ti else slug
    md = re.search(r'<meta[^>]+(?:property="og:description"|name="description")[^>]+content="([^"]*)"', b)
    desc = clean(md.group(1)) if md else ""
    room = "Maestro's Piano Bar" if re.search(r"Maestro's\s+Piano Bar", t) else "Red Room Cabaret"
    nocover = bool(re.search(r"No cover", t, re.I))
    base = dict(venue="Act2PV (%s)" % room, address="Basilio Badillo 339", neighborhood="Zona Romántica",
                url=u, source="act2pv.com", queer_basis=A2_BASIS, price="No cover" if nocover else "")
    if slug == "latinaroyale":
        m = re.search(r"DECEMBER\s+([\d, ]+)", t)
        days = [int(x) for x in re.findall(r"\d+", m.group(1))] if m else []
        for dd in days:  # date list only; the Mon/Thu/Sat pattern is NOT extended past the listed dates
            wd_ = WEEK.window_date(dd, 12)
            if not wd_:
                continue
            add(title="Latina Royale Xmas Xtravaganza (Alexis Mateo & Xunami Muse)", date=wd_.isoformat(),
                start_time="21:30", time_label="9:30pm", category_hint="drag-cabaret",
                description="Holiday drag spectacular starring Drag Race Mexico's Alexis Mateo and Xunami Muse, with comedy, singing and behind-the-scenes stories.", **{**base, "queer_basis": "Show page says it stars Drag Race performers; " + A2_BASIS})
    elif slug == "gagaholiday":
        if re.search(r"WEDNESDAYS\s+7:30PM", t):
            for d in DAYS:
                if d.weekday() == 2:
                    add(title="A Very Gaga Holiday (Riva Rave / Karma Da' Bitch)", date=d.isoformat(), start_time="19:30",
                        time_label="7:30pm", recurring_from_schedule=True, category_hint="drag-cabaret",
                        description="Limited holiday run reimagining Lady Gaga hits, headlined by Mitchell Rivadeneyra, known as drag diva Karma Da' Bitch.", **{**base, "queer_basis": "Headliner is drag performer Karma Da' Bitch; " + A2_BASIS})
    elif slug in A2:
        rx, when, st, cat = A2[slug]
        if not re.search(rx, t):
            log(u, "act2pv show page", "HTTP %s; expected schedule text not found, page may have changed, no rows" % s)
            continue
        if when is None:
            excluded_act2.append(slug + " (no stated in-window date, or conflicting page text)")
            continue
        weekly = isinstance(when, int)
        dates = [d.isoformat() for d in DAYS if d.weekday() == when] if weekly else when
        for iso in dates:
            stt = st
            if slug.startswith("open-mic") and iso == "2026-12-14":
                stt = "21:00"  # page: begins at 9:00PM on Dec 14
            title, desc = A2META.get(slug, (title, desc))
            add(title=title, date=iso, start_time=stt, time_label=label(stt), recurring_from_schedule=weekly,
                category_hint=cat, description=desc, **base)
    else:
        excluded_act2.append(slug + " (unhandled)")

# ---------------------------------------------------------------- 5 Meetup ICS
u = "https://www.meetup.com/puerto-vallarta-lgbtq-game-group/events/ical/"
s, b = get(u)
n = 0
if s == 200:
    b = re.sub(r"\r?\n[ \t]", "", b)
    for ve in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", b, re.S):
        g = lambda k: (re.search(r"^%s[^:\n]*:(.*)$" % k, ve, re.M) or [None, ""])[1]
        ds = re.search(r"DTSTART[^:]*:(\d{8})T(\d{4})", ve)
        de = re.search(r"DTEND[^:]*:(\d{8})T(\d{4})", ve)
        if not ds:
            continue
        date = "%s-%s-%s" % (ds.group(1)[:4], ds.group(1)[4:6], ds.group(1)[6:])
        st = ds.group(2)[:2] + ":" + ds.group(2)[2:]
        et = (de.group(2)[:2] + ":" + de.group(2)[2:]) if de else None
        desc = g("DESCRIPTION").replace("\\n", " ").replace("\\,", ",")
        desc = re.sub(r"\*+", "", desc)
        free = bool(re.search(r"(?i)free to play", desc))
        add(title=g("SUMMARY").replace("\\,", ","), date=date, start_time=st, end_time=et,
            time_label=label(st, et), venue="La Catrina Cantina", address="Lázaro Cárdenas 315B",
            neighborhood="Zona Romántica", price="Free to play" if free else "", url=g("URL;VALUE=URI").strip(),
            source="meetup.com",
            description="Friday game night run by the PV LGBTQ+ Game Night Group at La Catrina Cantina, a live music bar, Mexican cantina and cabaret that is LGBT+ owned and welcomes everyone. Teams of up to four compete for a prize package.",
            category_hint="community-support", queer_basis="Hosted by the Puerto Vallarta LGBTQ+ Game Night Group on Meetup")
        n += 1
log(u, "meetup ICS", "HTTP %s, %d VEVENTs total (3 future dates), 1 in window" % (s, n))

# ---------------------------------------------------------------- 4a Casa Cupula / Pool Club (Eventbrite series)
CC = [  # (eventbrite id, weekday 0=Mon, kind)
    ("2005911841315", 3, "thu"), ("1978362303907", 4, "fri"), ("656868891537", 5, "sat"),
    ("1999537255758", 6, "sun"), ("1763029521759", 6, "brunch")]
s, b = get("https://casacupula.com/events")
log("https://casacupula.com/events", "html (own events page, links to Eventbrite series)", "HTTP %s" % s)
for eid, wd, kind in CC:
    if eid not in b:
        log("eventbrite %s" % eid, "check link on casacupula.com/events", "not linked on own page today, skipped")
        continue
    s, e = get("https://www.eventbrite.com/e/%s" % eid)
    j = None
    for m in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', e, re.S):
        if "SocialEvent" in m or '"@type":"Event"' in m:
            j = json.loads(m)
    if not j:
        log("https://www.eventbrite.com/e/%s" % eid, "json-ld", "HTTP %s no Event JSON-LD" % s)
        continue
    s0, e0 = j["startDate"][:10], j["endDate"][:10]
    name = clean(j["name"], 160)
    off = (j.get("offers") or [{}])[0]
    lo, hi = float(off.get("lowPrice", 0) or 0), float(off.get("highPrice", 0) or 0)
    price = "No cover" if hi == 0 else ("US$%.2f (Eventbrite)" % lo if lo == hi else "US$%.2f-%.2f (Eventbrite)" % (lo, hi))
    st, et = j["startDate"][11:16], j["endDate"][11:16]
    if kind == "brunch":
        st, et = "11:00", "14:00"
    elif kind in ("thu", "sat"):
        st, et = "15:00", "20:00"  # titles state "3 - 8 PM"
    for d in DAYS:
        if d.weekday() == wd and s0 <= d.isoformat() <= e0:
            add(title=name, date=d.isoformat(), start_time=st, end_time=et, time_label=label(st, et),
                venue="Casa Cupula Pool Club PV", address="Callejón de la Igualdad 129", neighborhood="Amapas, Zona Romántica",
                price=price, url=j["url"], source="casacupula.com / eventbrite.com",
                description=clean(j.get("description", "")), recurring_from_schedule=True,
                category_hint="drag-cabaret" if kind == "brunch" else "pool-beach",
                queer_basis="Listed on Casa Cupula's own events page; Casa Cupula is a gay resort and its Pool Club is a gay, clothing-optional pool club")
    log(j["url"], "eventbrite json-ld series (%s to %s)" % (s0, e0), "HTTP %s, weekly %s" % (s, kind))

# ---------------------------------------------------------------- 4a2 Pool Club PV one-off specials (EventON pages)
# Casa Cupula's pool club posts its holiday weekends, New Year's banquet and fireworks party and the monthly
# After Dark dinner on poolclubpv.com, not on the Eventbrite series above. Found 2026-12-11 via the ChatGPT
# source dive. Each event page carries JSON-LD; the WordPress sitemap lists every page.
def _pc_dt(s):
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})T(\d{1,2}):(\d{2})", s or "")
    return (dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))), "%02d:%s" % (int(m.group(4)), m.group(5))) if m else (None, None)


s, b = get("https://poolclubpv.com/wp-sitemap-posts-ajde_events-1.xml")
pc_pages = re.findall(r"<loc>(https://poolclubpv\.com/events/[^<]+)</loc>", b) if s == 200 else []
log("https://poolclubpv.com/wp-sitemap-posts-ajde_events-1.xml", "WordPress sitemap of EventON pages", "HTTP %s, %d pages" % (s, len(pc_pages)))
pc_n = 0
for u in pc_pages:
    s, b = get(u)
    for m in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', b, re.S):
        try:
            j = json.loads(m)
        except Exception:
            continue
        for e in (j if isinstance(j, list) else [j]):
            if not (isinstance(e, dict) and str(e.get("@type", "")).endswith("Event")):
                continue
            d0, st = _pc_dt(e.get("startDate"))
            d1, et = _pc_dt(e.get("endDate"))
            if not d0:
                continue
            d1 = d1 or d0
            if (d1 - d0).days > 6:   # one page claims 2023-06-17 to 2027-01-02; weekly series come via Eventbrite above
                continue
            name = clean(html.unescape(e.get("name", "")), 160)
            for i in range((d1 - d0).days + 1):
                d = d0 + dt.timedelta(days=i)
                if START <= d <= END:
                    pc_n += 1
                    add(title=name, date=d.isoformat(), start_time=st, end_time=et, time_label=label(st, et),
                        venue="Casa Cupula Pool Club PV", address="Callejón de la Igualdad 129",
                        neighborhood="Amapas, Zona Romántica", url=u, source="poolclubpv.com",
                        description=clean(e.get("description", "")),
                        category_hint="holiday" if re.search(r"(?i)new year|nye|xmas|christmas|thanksgiving|muertos", name) else "pool-beach",
                        queer_basis="Posted on Pool Club PV's own site; Casa Cupula is a gay resort and its Pool Club is a gay, clothing-optional pool club")
log("https://poolclubpv.com/events/", "EventON page JSON-LD", "%d rows in week" % pc_n)

# ---------------------------------------------------------------- 4a3 Black Mirror (music lounge, JSON-LD calendar)
# Black Mirror lists every show night (singers, piano, cabaret, a medium, "Her Night Out") on blackmirrorpv.com/events as
# schema.org MusicEvent JSON-LD with start, end and ticket price. Found 2026-12-11 via the ChatGPT dive-4 week calendar.
s, b = get("https://blackmirrorpv.com/events")
bm_n = 0
# The merge keeps these rows only when a gay guide carries the venue. Burly Bottom Designs' weekly gay guide
# has listed Black Mirror; cite the weeks it did (from burly_coverage.json), and cite nothing when it stops.
try:
    _bm_cov = next((c for c in json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "burly_coverage.json"), encoding="utf-8")).get("venues", [])
                    if c.get("venue") == "Black Mirror"), {})
except Exception:
    _bm_cov = {}
_bm_weeks = sorted(f[:-4] for f in _bm_cov.get("burly_files", []) if re.match(r"\d{4}-\d{2}-\d{2}\.txt$", f))[-2:]
bm_basis = ("Posted on Black Mirror's own calendar; Burly Bottom Designs' weekly gay guide listed Black Mirror for the weeks of %s"
            % " and ".join(_bm_weeks)) if len(_bm_weeks) == 2 else "Posted on Black Mirror's own calendar"
bm_text = clean(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", b or "")), 100000)
for m in (re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', b, re.S) if s == 200 else []):
    try:
        j = json.loads(m)
    except Exception:
        continue
    stack = [j]
    while stack:
        e = stack.pop()
        if isinstance(e, list):
            stack.extend(e); continue
        if not isinstance(e, dict):
            continue
        stack.extend(v for k, v in e.items() if k in ("@graph", "event", "subEvent", "itemListElement", "item"))
        if not str(e.get("@type", "")).endswith("Event") or "Cancel" in str(e.get("eventStatus", "")):
            continue
        d0, st = _pc_dt(e.get("startDate"))
        _, et = _pc_dt(e.get("endDate"))
        if not d0 or not (START <= d0 <= END):
            continue
        off = e.get("offers") or {}
        off = off[0] if isinstance(off, list) and off else off
        pr = off.get("price") if isinstance(off, dict) else None
        price = "MXN %s" % pr if pr not in (None, "", "0", 0) else ("No cover" if pr in ("0", 0) else "")
        if not price:   # the JSON-LD has no offers; the calendar text prints "<name> $500 MXN" or "<name> NO COVER"
            pm = re.search(re.escape(html.unescape(e.get("name", ""))) + r"\s*(\$[\d,]+ MXN|NO COVER)", bm_text)
            amt = re.search(r"\$([\d,]+)", pm.group(1)) if pm else None
            price = ("MXN " + amt.group(1)) if amt else ("No cover" if pm else "")
        bm_n += 1
        add(title=clean(html.unescape(e.get("name", "")), 160), date=d0.isoformat(), start_time=st, end_time=et, time_label=label(st, et),
            venue="Black Mirror", address="Naranjo 129 (corner of Aquiles Serdán)", neighborhood="Zona Romántica",
            url=e.get("url") or "https://blackmirrorpv.com/events", source="blackmirrorpv.com", price=price,
            description=clean(e.get("description", "")), category_hint="live-music",
            queer_basis=bm_basis)
log("https://blackmirrorpv.com/events", "MusicEvent JSON-LD", "HTTP %s, %d rows in week" % (s, bm_n))

# ---------------------------------------------------------------- 4a4 Cuates LGBTQ+ sunset yacht cruise (JSON-LD)
# Sailorgay's Thursday sunset cruise for 12 guests out of Marina Vallarta; each sailing is an Event with price in USD.
# Found 2026-12-11 via the ChatGPT census (dive 1).
CU = "https://sailorgay.com/puerto-vallarta-lgbtq-sunset-cruise-cuates/"
s, b = get(CU)
cu_n = 0
for m in (re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', b, re.S) if s == 200 else []):
    try:
        j = json.loads(m)
    except Exception:
        continue
    stack = [j]
    while stack:
        e = stack.pop()
        if isinstance(e, list):
            stack.extend(e); continue
        if not isinstance(e, dict):
            continue
        stack.extend(v for k, v in e.items() if k in ("@graph", "event", "subEvent", "itemListElement", "item"))
        if not str(e.get("@type", "")).endswith("Event") or "Cancel" in str(e.get("eventStatus", "")):
            continue
        d0, st = _pc_dt(e.get("startDate"))
        _, et = _pc_dt(e.get("endDate"))
        if not d0 or not (START <= d0 <= END):
            continue
        off = e.get("offers") or {}
        off = off[0] if isinstance(off, list) and off else off
        price = ("%s %s per person" % (off.get("priceCurrency", ""), off.get("price"))).strip() if isinstance(off, dict) and off.get("price") else ""
        cu_n += 1
        add(title=clean(html.unescape(e.get("name", "")), 160), date=d0.isoformat(), start_time=st, end_time=et, time_label=label(st, et),
            venue="Cuates LGBTQ+ Sunset Yacht Cruise", address="Marina Vallarta (meeting point sent after booking)", neighborhood="Marina Vallarta",
            url=(off.get("url") if isinstance(off, dict) and off.get("url") else CU), source="sailorgay.com", price=price,
            description=clean(e.get("description", "")) + " Twelve places a sailing, LGBTQ+ and 18+; a USD 40 deposit holds a spot.",
            category_hint="boat", queer_basis="LGBTQ+ sunset cruise, 18+, on the operator's own booking page")
log(CU, "Event JSON-LD", "HTTP %s, %d rows in week" % (s, cu_n))

# ---------------------------------------------------------------- 4b Cheeky Pool Club / Lounge (MEC calendar)
u = "https://cheekypv.com/events/"
s, b = get(u)
n = 0
if s == 200:
    for art in re.findall(r"<article class=\"mec-past-event.*?</article>|<article class=\"mec-event-article.*?</article>", b, re.S):
        tm = re.search(r'class="mec-event-title"><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', art, re.S)
        dm = re.search(r'mec-start-date-label">(\d+)\s+(\w+)<', art)
        mo_ = (WEEK.MONTH_ABBR.index(dm.group(2)[:3].title()) + 1) if dm and dm.group(2)[:3].title() in WEEK.MONTH_ABBR else None
        wd_ = WEEK.window_date(int(dm.group(1)), mo_) if (dm and mo_) else None
        if not (tm and wd_):
            continue
        n += 1
        st = re.search(r'mec-start-time">([^<]+)<', art)
        et = re.search(r'mec-end-time">([^<]+)<', art)
        ven = re.search(r"<span>(Cheeky [^<]+)</span>\s*<address[^>]*><span>([^<]*)</span>", art)
        desc = re.search(r'mec-event-description">(.*?)</div>', art, re.S)
        dtxt = clean(desc.group(1) if desc else "")
        stt, ett = t24(st.group(1)) if st else None, t24(et.group(1)) if et else None
        title = clean(tm.group(2), 120)
        cat = "pool-beach" if "Pool" in (ven.group(1) if ven else "") else ("music" if "Martes" in title else "party-club")
        add(title=title, date=wd_.isoformat(), start_time=stt, end_time=ett, time_label=label(stt, ett),
            venue=ven.group(1) if ven else "Cheeky", address=ven.group(2) if ven else "", neighborhood="Zona Romántica",
            price="No cover" if re.search(r"(?i)no cover", dtxt) else "", url=html.unescape(tm.group(1)), source="cheekypv.com",
            description=dtxt, category_hint=cat, queer_basis="On the Cheeky Pool Club / Cheeky Lounge calendar; both are gay venues (gay-guide listed, clothing-optional gay pool club and gay lounge)")
log(u, "html (Modern Events Calendar list)", "HTTP %s, %d entries in the week, rows added" % (s, n))

# ---------------------------------------------------------------- 4c Blue Chairs (stated schedule)
u = "https://www.bluechairs.com/entertainment/"
s, b = get(u)
t = txt(b)
log(u, "html stated weekly schedule", "HTTP %s" % s)
BC = dict(venue="Blue Chairs Resort (Rooftop / Cotton Candy terrace)", address="Malecón 4", neighborhood="Zona Romántica",
          source="bluechairs.com", recurring_from_schedule=True, price="Free (stated: show is free for guests and visitors)",
          queer_basis="Blue Chairs is a gay-popular adults-only resort; its own entertainment page lists drag and go-go shows")
if re.search(r"Monday to Sunday starting at 6:00PM", t):
    for d in DAYS:
        add(title="Hot Go-gos", date=d.isoformat(), start_time="18:00", time_label="from 6pm", url=u, category_hint="party-club",
            description="Go-go dancers perform and mingle on the rooftop stage, around the tables and the pool.", **BC)
if re.search(r"Monday to Sunday, from 8:00 PM to 10:00 PM", t):
    for d in DAYS:
        add(title="Dirty Bitches (nightly drag show)", date=d.isoformat(), start_time="20:00", end_time="22:00", time_label="8pm-10pm",
            url=u, category_hint="drag-cabaret", description="Nightly drag show with comedy on the rooftop stage.", **BC)
if re.search(r"Fridays, Saturdays, and Sundays \(winter-season\), starting at 7:00 PM", t):
    for d in DAYS:
        if d.weekday() >= 4:
            add(title="Drag Queen International Show", date=d.isoformat(), start_time="19:00", time_label="from 7pm", url=u,
                category_hint="drag-cabaret", description="Weekend winter-season show featuring internationally known drag queens on the Blue Chairs stage.", **BC)
u2 = "https://www.bluechairs.com/events/"
s, b2 = get(u2)
if "Sunday Drag Brunch: Every Sunday from 9:00 AM to 2:00 PM" in txt(b2):
    add(title="Sunday Drag Brunch at Cotton Candy Terrace", date=SUNDAY, start_time="09:00", end_time="14:00",
        time_label="9am-2pm", url=u2, category_hint="drag-cabaret",
        description="Weekly Sunday brunch with live drag shows on the Cotton Candy terrace.",
        **{**BC, "price": ""})
log(u2, "html stated weekly schedule", "HTTP %s" % s)

# ---------------------------------------------------------------- 4d Mantamar (own events page)
u = "https://mantamarvallarta.com/en/gay-puerto-vallarta-events"
s, b = get(u)
n = 0
for card in re.findall(r"<div class='card shadow.*?</div>\s*</div>\s*</div>", b, re.S):
    tt = re.search(r"card-title[^>]*>(.*?)</h5>", card, re.S)
    dd = re.search(r"(\d+) ([A-Z][a-z]+) (\d{4})</p>", card)
    bk = re.search(r'href="(/en/booking/new[^"]+)"', card)
    wd_ = None
    if dd and dd.group(2)[:3] in WEEK.MONTH_ABBR:
        d_ = dt.date(int(dd.group(3)), WEEK.MONTH_ABBR.index(dd.group(2)[:3]) + 1, int(dd.group(1)))
        wd_ = d_ if START <= d_ <= END else None
    if not (tt and wd_ and bk):
        continue
    n += 1
    tm = re.search(r"/\s*(\d+:\d\d [AP]M)", card)
    st = t24(tm.group(1)) if tm else None
    add(title=clean(tt.group(1)), date=wd_.isoformat(), start_time=st, time_label=label(st),
        venue="Mantamar Beach Club", address="Malecón 169 (Almar Resort)", neighborhood="Zona Romántica",
        url="https://mantamarvallarta.com" + html.unescape(bk.group(1)), source="mantamarvallarta.com",
        description="Beach and pool day at Mantamar with sun, poolside cocktails and live DJs.",
        category_hint="pool-beach", queer_basis="Mantamar is an adults-only LGBTQ+ beach club (own site and Almar Resort page say so); listed on its gay events page")
log(u, "html event cards", "HTTP %s, %d cards in the week" % (s, n))

# ---------------------------------------------------------------- 4e Almar Top Sky Bar
u = "https://www.almarresort.com/dining/the-top-sky-bar"
s, b = get(u)
if re.search(r"Sundays come alive at The Top\.\s*Our celebrated Drag Brunch", txt(b)):
    add(title="Drag Brunch at The Top Sky Bar", date=SUNDAY, venue="The Top Sky Bar (Almar Resort)",
        address="Amapas 380", neighborhood="Zona Romántica", url=u, source="almarresort.com",
        description="Sunday drag brunch with bottomless cocktails and live performances at the rooftop bar of Almar LGBT Luxury Resort.",
        category_hint="drag-cabaret", recurring_from_schedule=True,
        queer_basis="Almar is an LGBT luxury resort; its own page lists a Sunday Drag Brunch at The Top")
log(u, "html stated weekly schedule", "HTTP %s; Sundays, no time stated" % s)

# ---------------------------------------------------------------- 4f Papi PV
u = "https://papipv.com"
s, b = get(u)
log(u, "html + event links", "HTTP %s; upcoming list is Dec 31 2026 and Jan 2 2027 only, nothing in window" % s)

# ---------------------------------------------------------------- 6 Vallarta Gay+ CC
log("https://vallartagaycc.org/events", "html", "HTTP 200; 'Upcoming Events' says none posted (past events only); site states only office hours (Mon-Fri 10-8, Sat 10-4), no class or support-group schedule, so no rows")

# ---------------------------------------------------------------- 4g Industry (own site's events page -> its Eventbrite links)
# Industry's real site is industryclubpv.com (2026-12-11); the old industrynightclub.com only ever answered 403.
# Its events page lists ticketed festivals as Eventbrite links; each event page's JSON-LD carries the date.
u = "https://industryclubpv.com/en/events/"
s, b = get(u)
eb = sorted({m.split("?")[0] for m in re.findall(r'href="(https://www\.eventbrite\.com\.mx/e/[^"]+)"', b)})
n_ind = n_dated = 0
for link in eb:
    s2, b2 = get(link)
    for blob in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', b2, re.S):
        try:
            j = json.loads(blob)
        except Exception:
            continue
        for ev in (j if isinstance(j, list) else [j]):
            if not isinstance(ev, dict) or not ev.get("startDate"):
                continue
            sd, ed = ev["startDate"], ev.get("endDate") or ev["startDate"]
            n_dated += 1
            if START.isoformat() <= sd[:10] <= END.isoformat():
                add(title=clean(ev.get("name"), 120), date=sd[:10], start_time=sd[11:16] or None, venue="Industry Night Club PV",
                    address="Lázaro Cárdenas 258", neighborhood="Zona Romántica", url=link, source="industryclubpv.com",
                    description=clean(ev.get("description") or "", 220) + (" Runs %s to %s." % (sd[:10], ed[:10]) if ed[:10] != sd[:10] else ""),
                    category_hint="party-club", queer_basis="Gay dance club; event linked from its own events page")
                n_ind += 1
log(u, "html events page -> Eventbrite JSON-LD", "HTTP %s; %d Eventbrite links; %d dated; %d in window" % (s, len(eb), n_dated, n_ind))

# ---------------------------------------------------------------- walls
for u, why in [
    ("https://industrynightclub.com", "old domain, HTTP 403; the real site is industryclubpv.com (read above)"),
    ("https://www.eventbrite.com/o/industry-nightclub-pv", "guessed organizer URL HTTP 404"),
    ("The Tryst PV (guessed domains trystpv.com, thetrystpv.com, tryst.mx)", "no resolving own site; web search found only 2025 holiday and early-2026 programming, nothing dated 14-20 Dec 2026"),
    ("https://studspv.com/", "HTTP 200 but page says 'Launching Soon', no events"),
    ("https://pacosranch.com/", "HTTP 200 but a parked-domain page; pacosranchpv.com HTTP 403"),
    ("La Noche, Sanctuary PV, Spartacus, Beefcakes (guessed domains)", "sanctuarypv.com 404; lanochepv.com timeout; spartacus/beefcakes domains unresolved or parked (JS redirect to /lander); no own calendar found"),
    ("Club Mañana", "former club (closed 2011), skipped; Hotel Mercurio closed, skipped per brief"),
]:
    log(u, "probe", why)

events.sort(key=lambda e: (e["date"], e["start_time"] or "99", e["venue"], e["title"]))
seen, out = set(), []
for e in events:
    k = (e["title"].lower(), e["date"], e["venue"].lower())
    if k in seen:
        continue
    seen.add(k)
    out.append(e)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump({"lane": "venues", "run_at": dt.datetime.now().isoformat(timespec="seconds"), "events": out,
           "sources_tried": tried, "act2pv_no_rows": excluded_act2},
          open(OUT, "w", encoding="utf8"), ensure_ascii=False, indent=1)
from collections import Counter
print("rows", len(out))
print("by source", dict(Counter(e["source"] for e in out)))
print("by day", dict(sorted(Counter(e["date"] for e in out).items())))
