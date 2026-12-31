"""Months at a glance: what is already on the calendar from the day after the guide's week to four months out (2026-12-11).

The owner, for a friend arriving in mid-January: "are there things that are CONSISTENT unchanging on the calendar? That
maybe could be put into like FUTURE MONTHS AT A GLANCE ... for long range planning ... something he can peek at that's
gonna be reliably there a month or so out."

Nothing here is a guess. Every row is a date a source has already published for that month:
  * The Palm Cabaret and Coco Cabaret: their own show calendars (The Events Calendar REST API), which book the season
    months ahead.
  * GayGuide Vallarta: its day-by-day calendar (/calendar/day?eventDayDate=), which carries the long-run shows, markets
    and nights its venues have entered for future dates.
  * The season calendar in data/pv_master.json (BeefDip, Bearadise and the other dated events).
  * Dated rows in data/venue_posts.json: official programs and schedules read by hand (BeefDip's day by day, the Gay+
    Mixers, Galleria Dante's artist nights), added 2026-12-24.

"Every week" means a source lists the same show at the same venue and time on at least 3 of that month's same
weekdays (and on all but at most one of them). Everything else is a dated one-off. Happy hours, hotel deals, gift
cards and service listings are left out; happy hours have their own section.

Writes data/ahead.json. Re-reads a source page only after 3 days (cache in data/ahead_cache.json).
"""
import calendar
import html
import json
import os
import re
import sys
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scrapers"))
sys.path.insert(0, HERE)
import week as WK  # noqa: E402

OUT = os.path.join(HERE, "data", "ahead.json")
CACHE = os.path.join(HERE, "data", "ahead_cache.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
GGV = "https://www.gayguidevallarta.com"
TRIBE = [("thepalmcabaret.com", "The Palm Cabaret & Bar"), ("coco-cabaret.com", "Coco Cabaret")]
GGV_KEEP = {"show", "live music", "party", "special event", "film screening", "sale!"}
GGV_DROP = re.compile(r"gift certificate|high season hours|deals?\b|rapid test|appreciation day|happy hour|"
                      r"psycholog|nutrition|consult|support group|clinic|massage|\bspa\b|menu|brunch special|"
                      r"new season|sea turtle|whale watch|gift card|t-?shirts?\b|^new event$|late kitchen", re.I)  # last four: ads, 2026-12-24
MONTHS = 4


MAX_AGE = float(os.environ.get("PV_AHEAD_MAX_AGE") or 3)      # days a page read before still counts


def get(u, cache, max_age_days=MAX_AGE):
    c = cache.get(u)
    if c and time.time() - c["t"] < max_age_days * 86400:
        return c["s"], c["b"]
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=40)
        s, b = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        s, b = e.code, ""
    except Exception:
        return 0, ""
    cache[u] = {"t": time.time(), "s": s, "b": b}
    return s, b


def norm(s):
    s = html.unescape(s or "").lower().replace("&", "and")
    s = re.sub(r"[‘’']", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def months_ahead(wk):
    """What is left of the month the guide's week sits in, then the next MONTHS. Until 2026-12-31 the week's own month was left out, so
    from January 4 this page and the women's page would have had nothing between January 11 and 31, Bear Week included."""
    y, m, after = wk[0].year, wk[0].month, wk[-1] + timedelta(1)
    out = [(y, m)] if (after.year, after.month) == (y, m) else []
    for _ in range(MONTHS):
        m += 1
        if m > 12:
            y, m = y + 1, 1
        out.append((y, m))
    return out


def t24(label):
    m = re.match(r"\s*(\d{1,2})(?::(\d\d))?\s*([ap])\.?m", label or "", re.I)
    if not m:
        return ""
    h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
    return "%02d:%s" % (h, m.group(2) or "00")


def later(m, after):
    """One month of data/ahead.json without the days before `after` (ISO). A weekly show keeps how many of the month's dates it has ("listed" of "of")."""
    out = dict(m, big=[b for b in m["big"] if (b.get("date_end") or b["date_start"]) >= after], weekly=[], oneoff=[])
    for w in m["weekly"]:
        ds = [d for d in w["dates"] if d >= after]
        if ds:
            out["weekly"].append(dict(w, dates=ds, listed=w.get("listed") or len(w["dates"]), also=[d for d in w.get("also") or [] if d >= after]))
    for o in m["oneoff"]:
        ds = [d for d in o["dates"] if d >= after]
        if ds:
            at = [[lab, [d for d in x if d >= after]] for lab, x in o["at"]]
            at = [[lab, x] for lab, x in at if x]
            out["oneoff"].append(dict(o, date=ds[0], dates=ds, at=at, times=[lab for lab, _ in at], **({"time_label": at[0][0]} if at else {})))
    out["oneoff"].sort(key=lambda o: (o["date"], o["time"] or "99", o["title"]))
    out.pop("from", None)
    if after[:7] == m["ym"] and after[8:] > "07":
        out["from"] = after   # "Rest of January"
    return out


def nice(t):
    if not t:
        return ""
    h, mi = int(t[:2]), t[3:5]
    return "%d%s%s" % (h % 12 or 12, "" if mi == "00" else ":" + mi, "am" if h < 12 else "pm")


def tribe(host, venue, start, end, cache):
    rows, page = [], 1
    while page < 12:
        u = ("https://%s/wp-json/tribe/events/v1/events?start_date=%s&end_date=%s%%2023:59&per_page=50&page=%d"
             % (host, start.isoformat(), end.isoformat(), page))
        s, b = get(u, cache)
        if s != 200:
            break
        d = json.loads(b)
        for e in d.get("events", []):
            title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", e["title"]))).strip()
            rows.append({"date": e["start_date"][:10], "time": e["start_date"][11:16], "title": title, "venue": venue,
                         "url": e["url"], "source": host})
        if page >= d.get("total_pages", 1):
            break
        page += 1
    return rows


# Lounges whose own site carries its calendar as event data. On 2026-12-30 Black Mirror's free night for queer women on
# January 10 was on its own page and in no guide, and nothing here read past the coming week.
FEEDS = [("https://blackmirrorpv.com/events", "Black Mirror")]
FOR_WOMEN = re.compile(r"queer women|\blesbians?\b|\bsapphic|mujeres (?:queer|diversas|lesbianas)|\bs[aá]fic[ao]s?\b|\blenchas?\b", re.I)


def feeds(start, end, cache):
    import calendar_reader as CR
    out = []
    for url, venue in FEEDS:
        c = cache.get("feed " + url)
        if not c or time.time() - c["t"] >= MAX_AGE * 86400:
            try:
                got = CR.read(url, tz=CR.TZ, days=150)["events"]
            except Exception as ex:
                got = []
                print("feed not read:", url, type(ex).__name__, str(ex)[:80], file=sys.stderr)
            if got:
                c = cache["feed " + url] = {"t": time.time(), "rows": [
                    {"date": e["start"].date().isoformat(), "time": "" if e["all_day"] else e["start"].strftime("%H:%M"), "title": e["title"], "venue": venue,
                     "url": e["url"], "source": CR.host(url), "w": bool(FOR_WOMEN.search(e["title"] + " " + (e["about"] or "")))} for e in got]}
        out += [r for r in (c or {}).get("rows", []) if start.isoformat() <= r["date"] <= end.isoformat()]
    return out


def ggv_days(days, cache):
    import ggv
    def one(d):
        s, b = get("%s/calendar/day?eventDayDate=%s" % (GGV, d.isoformat()), cache)
        return d, (ggv.parse_day(d.isoformat(), b) if s == 200 else [])
    rows = []
    with ThreadPoolExecutor(4) as ex:
        for d, got in ex.map(one, days):
            for r in got:
                cat = (r.get("site_category") or "").lower()
                title = re.sub(r"\s+", " ", html.unescape(r.get("title") or "")).strip()
                if cat not in GGV_KEEP or GGV_DROP.search(title) or not title:
                    continue
                if (r.get("time_label") or "").lower().startswith("all day"):
                    continue
                tm = t24(r.get("time_label") or "")
                # A night show posted before 9am is a slip on the guide: "Come Blow Your Horn - Open Mic" is listed at
                # 7:00 am while its own blurb says 7:30 PM. Take the evening time from the listing's own text, else drop it.
                if tm and tm < "09:00" and not re.search(r"brunch|breakfast|market|yoga|walk|tour|hike|swim", title, re.I):
                    bm = re.search(r"\b(\d{1,2}(?::\d\d)?\s*[pP]\.?\s*[mM])", r.get("blurb") or "")
                    if bm:
                        tm = t24(bm.group(1).replace(" ", ""))
                    elif re.search(r"show|drag|open mic|karaoke|concert|cabaret|bingo|party|music", title + " " + cat, re.I):
                        continue
                rows.append({"date": d.isoformat(), "time": tm, "title": title,
                             "venue": html.unescape(r.get("venue") or ""), "url": "%s/calendar/event/%s" % (GGV, r["id"]),
                             "source": "gayguidevallarta.com"})
    return rows


def posted(start, end):
    """The dated rows of data/venue_posts.json, each read from the organizer's own page or post."""
    p = os.path.join(HERE, "data", "venue_posts.json")
    out = []
    for r in (json.load(open(p, encoding="utf-8"))["rows"] if os.path.exists(p) else []):
        for d in r.get("dates", []):
            if start.isoformat() <= d <= end.isoformat():
                out.append({"date": d, "time": r.get("start_time") or "", "title": r["title"], "venue": r["venue"], "url": r["url"],
                            "source": r["url"].split("/")[2].replace("www.", "")})
    return out


def where(venue, _seen={}):
    """One name for one place: "Coco Cabaret by The Palm" on a ticket site is our "Coco Cabaret"."""
    if venue not in _seen:
        import community_local
        m = community_local.place(venue)
        _seen[venue] = m["name"] if m else venue
    return _seen[venue]


def only_new(sent, rows):
    """The sent calendars' dates nobody else has. Same place, same day and the same hour or the same first word is the same show, whatever
    the ticket site calls it: on 2026-12-30 it brought "Boys on Fire: Villains (Season 6)" beside Coco's own "Boys on Fire: Villains"."""
    have = defaultdict(set)
    for r in rows:
        k = (r["date"], norm(where(r["venue"])))
        have[k] |= {r["time"], norm(r["title"]).split(" ")[0]} - {""}
    out = []
    for r in sent:
        if not {r["time"], norm(r["title"]).split(" ")[0]} & have[(r["date"], norm(where(r["venue"])))]:
            out.append(dict(r, venue=where(r["venue"])))
    return out


SMALL = set("the a an and of at in on by with live show s la el en de y new pv puerto vallarta".split())


def one_show(rows):
    """One stage, one hour, one show: (rows, clashes). The venue's own calendar outranks the guide's, and the same show under two titles
    is one row. Two different shows on one calendar stay, and are printed for the weekly review."""
    own, by = {h for h, _ in TRIBE}, defaultdict(list)
    for r in rows:
        by[(r["date"], norm(where(r["venue"])), r["time"])].append(r)
    out, clash = [], []
    for k, rs in by.items():
        if k[2] and len(rs) > 1:
            if any(r["source"] in own for r in rs):
                rs = [r for r in rs if r["source"] != "gayguidevallarta.com"]
            kept = []
            for r in rs:
                w = set(norm(r["title"]).split()) - SMALL - set(k[1].split())
                if not any(w and x and len(w & x) >= 0.6 * min(len(w), len(x)) for x, _ in kept):
                    kept.append((w, r))
            rs = [r for _, r in kept]
            if len(rs) > 1:
                clash.append("%s %s %s: %s" % (k[0], k[2], rs[0]["venue"], " / ".join(r["title"] for r in rs)))
        out += rs
    return out, clash


def sent_in(start, end):
    """Later dates on the calendars people sent us: community_local.py leaves them beside the week's own rows."""
    p = os.path.join(HERE, "data", "week_raw", "community.json")
    return [{"date": r["date"], "time": r["start_time"] or "", "title": r["title"], "venue": r["venue"], "url": r["url"], "source": r["source"]}
            for r in (json.load(open(p, encoding="utf-8")).get("later", []) if os.path.exists(p) else [])
            if start.isoformat() <= r["date"] <= end.isoformat()]


CITY = {"", "puerto vallarta", "pv", "vallarta", "puerto vallarta jalisco", "puerto vallarta mexico"}
CANON = [(r"\bAmy Amstrong\b", "Amy Armstrong"), (r"\bLatin Rythms\b", "Latin Rhythms"), (r"\bScream Kween\b", "Scream Kweeen"),
         (r"\bArneda Quartet\b", "Arbeda Quartet")]
NOT_QUEER = re.compile(r"\bcharro\b|\bcharreria\b", re.I)  # a city rodeo championship is not a queer calendar date


def main():
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    wk = WK.window()
    after = (wk[-1] + timedelta(1)).isoformat()
    months = months_ahead(wk)   # each month is read whole, so "every week" is judged on all of it, then cut to what is still to come
    start = date(months[0][0], months[0][1], 1)
    end = date(months[-1][0], months[-1][1], calendar.monthrange(*months[-1])[1])
    days = [start + timedelta(i) for i in range((end - start).days + 1)]

    rows = []
    for host, venue in TRIBE:
        got = tribe(host, venue, start, end, cache)
        print(host, len(got), file=sys.stderr)
        rows += got
    got = feeds(start, end, cache)
    print("venues' own feeds", len(got), "of them for women", sum(1 for r in got if r["w"]), file=sys.stderr)
    rows += got
    got = posted(start, end)
    print("venue_posts.json", len(got), file=sys.stderr)
    rows += got
    g = ggv_days(days, cache)
    print("gayguidevallarta.com", len(g), file=sys.stderr)
    # the venue's own calendar wins over the guide's copy of the same show
    own = {(r["date"], norm(r["venue"])[:8], norm(r["title"]).split(" ")[0]) for r in rows}
    rows += [r for r in g if (r["date"], norm(r["venue"])[:8], norm(r["title"]).split(" ")[0]) not in own]
    got = sent_in(start, end)
    new = only_new(got, rows)
    print("sent calendars", len(got), "of them new", len(new), file=sys.stderr)
    rows += new
    # The agenda's cleanup applies here too, and the city is never a venue: fill the place from this week's agenda
    # when it has the same show, otherwise drop the row (round-6 review, 2026-12-11: "Movie Picnic" at "Puerto Vallarta",
    # "Chili Cook-Off" at "Chili Cook-Off", "Farmer´s", "Steven Retchless - Zona Romántica", "Amy Amstrong").
    wk_path = os.path.join(HERE, "data", "week_events.json")
    wk_venue = {norm(e["title"]): e["venue"] for e in (json.load(open(wk_path, encoding="utf-8")) if os.path.exists(wk_path) else [])
                if e.get("venue") and norm(e["venue"]) not in CITY}
    clean = []
    for r in rows:
        t = re.sub(r"[\u00b4`]", "'", r["title"])
        t = re.sub(r"\s+[-\u2013]\s+(Zona Rom[a\u00e1]ntica|Puerto Vallarta|PV)$", "", t)
        for rx, to in CANON:
            t = re.sub(rx, to, t)
        v = (r.get("venue") or "").strip()
        if norm(v) in CITY or norm(v) == norm(t):
            v = wk_venue.get(norm(t), "")
        if not v or NOT_QUEER.search(t):
            continue
        clean.append(dict(r, title=t, venue=v))
    print("ahead: %d rows kept of %d after cleanup" % (len(clean), len(rows)), file=sys.stderr)
    rows, clash = one_show(clean)
    print("ahead: %d repeats dropped; %d hours with two shows%s" % (len(clean) - len(rows), len(clash), "".join("\n   " + c for c in clash)), file=sys.stderr)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))

    master = json.load(open(os.path.join(HERE, "data", "pv_master.json"), encoding="utf-8"))
    big = [r for r in master if r.get("kind") in ("annual_event", "dated_event") and r.get("status") == "active"
           and r.get("date_start") and r["date_start"] <= end.isoformat() and (r.get("date_end") or r["date_start"]) >= start.isoformat()]

    out = {"built": date.today().isoformat(), "sources": ["thepalmcabaret.com", "coco-cabaret.com", "gayguidevallarta.com", "pv_master season calendar", "venue_posts official programs"],
           "months": []}
    for (y, m) in months:
        first, last = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
        mrows = [r for r in rows if first.isoformat() <= r["date"] <= last.isoformat()]
        n_wd = {wd: sum(1 for d in range(1, last.day + 1) if date(y, m, d).weekday() == wd) for wd in range(7)}
        series = defaultdict(list)
        for r in mrows:
            wd = date.fromisoformat(r["date"]).weekday()
            series[(norm(r["title"]), norm(r["venue"]), wd, r["time"])].append(r)
        weekly, oneoff = [], []
        for (nt, nv, wd, tm), rs in series.items():
            dates = sorted({r["date"] for r in rs})
            if len(dates) >= 3 and len(dates) >= n_wd[wd] - 1:
                r0 = rs[0]
                weekly.append({"wd": wd, "time": tm, "time_label": nice(tm), "title": r0["title"], "venue": r0["venue"],
                               "url": r0["url"], "source": r0["source"], "dates": dates, "of": n_wd[wd], **({"w": True} if any(r.get("w") for r in rs) else {})})
            else:
                for r in rs:
                    oneoff.append({"date": r["date"], "time": r["time"], "time_label": nice(r["time"]), "title": r["title"],
                                   "venue": r["venue"], "url": r["url"], "source": r["source"], **({"w": True} if r.get("w") else {})})
        # a title that is weekly on some nights is not also a one-off on the others
        wk_titles = {(norm(w["title"]), norm(w["venue"])) for w in weekly}
        extra = [o for o in oneoff if (norm(o["title"]), norm(o["venue"])) in wk_titles]
        oneoff = [o for o in oneoff if (norm(o["title"]), norm(o["venue"])) not in wk_titles]
        for w in weekly:
            w["also"] = sorted({o["date"] for o in extra if norm(o["title"]) == norm(w["title"]) and norm(o["venue"]) == norm(w["venue"])})
        weekly.sort(key=lambda w: (w["wd"], w["time"] or "99", w["title"]))
        # a show booked on several scattered nights is one line with its dates, not one line per night
        runs = defaultdict(list)
        for o in oneoff:
            runs[(norm(o["title"]), norm(o["venue"]))].append(o)
        oneoff = []
        for rs in runs.values():
            rs.sort(key=lambda o: (o["date"], o["time"] or "99"))
            at = defaultdict(set)          # which nights at which hour: a reader can't act on "5pm, 7pm"
            for o in rs:
                if o["time_label"]:
                    at[(o["time"], o["time_label"])].add(o["date"])
            oneoff.append({**rs[0], "dates": sorted({o["date"] for o in rs}), "times": [lab for _, lab in sorted(at)],
                           "at": [[lab, sorted(ds)] for (_, lab), ds in sorted(at.items())]})
        oneoff.sort(key=lambda o: (o["date"], o["time"] or "99", o["title"]))
        bigm = sorted(({"id": r["id"], "name": r["name"], "date_start": r["date_start"], "date_end": r.get("date_end") or r["date_start"],
                        "url": (r.get("sources") or [""])[0]}
                       for r in big if r["date_start"] <= last.isoformat() and (r.get("date_end") or r["date_start"]) >= first.isoformat()),
                      key=lambda b: b["date_start"])
        got = later({"ym": "%d-%02d" % (y, m), "big": bigm, "weekly": weekly, "oneoff": oneoff, "n_rows": sum(r["date"] >= after for r in mrows)}, after)
        out["months"].append(got)
        print("%s: %d rows, %d weekly, %d one-off, %d big%s" % (got["ym"], got["n_rows"], len(got["weekly"]), len(got["oneoff"]), len(got["big"]),
                                                               ", from " + got["from"] if got.get("from") else ""), file=sys.stderr)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def selftest():
    wk = lambda d: [date.fromisoformat(d) + timedelta(i) for i in range(7)]
    jan = {"ym": "2027-01", "big": [{"name": "Bear Week", "date_start": "2027-01-25", "date_end": "2027-01-31"}, {"name": "Kings", "date_start": "2027-01-06", "date_end": "2027-01-06"}],
           "weekly": [{"title": "Madonna", "wd": 6, "dates": ["2027-01-03", "2027-01-10", "2027-01-17", "2027-01-24"], "of": 5}],
           "oneoff": [{"title": "Tina", "date": "2027-01-05", "time": "19:00", "time_label": "7pm", "dates": ["2027-01-05", "2027-01-12"], "times": ["5pm", "7pm"],
                       "at": [["5pm", ["2027-01-12"]], ["7pm", ["2027-01-05"]]]},
                      {"title": "Gone", "date": "2027-01-08", "time": "19:00", "time_label": "7pm", "dates": ["2027-01-08"], "times": ["7pm"], "at": [["7pm", ["2027-01-08"]]]}]}
    cut = later(jan, "2027-01-11")
    row = lambda d, t, title, v: {"date": d, "time": t, "title": title, "venue": v}
    have = [row("2027-01-06", "21:00", "Boys on Fire: Villains", "Coco Cabaret"), row("2027-01-07", "17:00", "Ada Vox", "Coco Cabaret")]
    sent = [row("2027-01-06", "21:00", "Boys on Fire: Villains (Season 6)", "Coco Cabaret by The Palm"), row("2027-01-07", "17:30", "Ada Vox: Music Speaks", "Coco Cabaret by The Palm"),
            row("2027-01-07", "21:00", "Shangela", "Coco Cabaret by The Palm"), row("2027-01-06", "21:00", "Bear Night", "The Corner Nobody Knows")]
    got = only_new(sent, have)
    ok = [("the week of January 4 keeps the rest of January", months_ahead(wk("2027-01-04"))[0] == (2027, 1) and months_ahead(wk("2027-01-04"))[-1] == (2027, 5)),
          ("a week that ends its month starts with the next one", months_ahead(wk("2027-01-25"))[0] == (2027, 2) and months_ahead(wk("2026-12-28"))[0] == (2027, 1)),
          ("days up to the week's Sunday are gone, a weekly show keeps its count", cut["weekly"][0]["dates"] == ["2027-01-17", "2027-01-24"] and cut["weekly"][0]["listed"] == 4),
          ("a one-off keeps only the nights and hours still to come", [(o["title"], o["dates"], o["times"], o["time_label"]) for o in cut["oneoff"]] == [("Tina", ["2027-01-12"], ["5pm"], "5pm")]),
          ("a big date that is over is gone and the month says from when", [b["name"] for b in cut["big"]] == ["Bear Week"] and cut["from"] == "2027-01-11" and "from" not in later(jan, "2027-01-04")),
          ("cutting twice changes nothing", later(cut, "2027-01-11") == cut),
          ("a show the venue lists itself doesn't come in twice under a ticket site's name", [r["title"] for r in got] == ["Shangela", "Bear Night"]),
          ("a place we know keeps our name for it", got[0]["venue"] == "Coco Cabaret" and got[1]["venue"] == "The Corner Nobody Knows")]
    src = lambda r, s: dict(r, source=s)
    kept, clash = one_show([src(row("2027-01-05", "19:00", "Michael Jackson Tribute", "Coco Cabaret"), "coco-cabaret.com"), src(row("2027-01-05", "19:00", "Branden & James", "Coco Cabaret"), "gayguidevallarta.com"),
                            src(row("2027-01-01", "17:00", "New Year's Day - Dinner Buffet", "Bar Frida"), "gayguidevallarta.com"), src(row("2027-01-01", "17:00", "New Year\u2019s Day Dinner Buffet at Frida", "Bar Frida"), "gayguidevallarta.com"),
                            src(row("2027-01-07", "20:00", "Brenda Gavi\u00f1o", "Nacho Daddy's Stage"), "gayguidevallarta.com"), src(row("2027-01-07", "20:00", "American Songbirds", "Nacho Daddy's Stage"), "gayguidevallarta.com")])
    ok += [("a venue's own calendar outranks the guide for the same hour", "Branden & James" not in [r["title"] for r in kept]),
           ("one show under two titles is one line", sum("Buffet" in r["title"] for r in kept) == 1),
           ("two different shows at one hour both stay and are reported", len(clash) == 1 and "American Songbirds" in clash[0])]
    for n, g in ok:
        print("ok  " if g else "FAIL", n)
    return 0 if all(g for _, g in ok) else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main() and 0)
