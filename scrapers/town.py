#!/usr/bin/env python
"""PV Gays week scraper, lane "town": the city's big stage and the venues' public Facebook event pages.

Why it exists (2026-12-30): the owner opened Facebook's events for Puerto Vallarta and saw that night's concert at Teatro
Vallarta and a show at La Catrina that our guide didn't have. Facebook shows a page's events to anyone, with no login:

  https://www.facebook.com/<page>/events     the next eight, each with its name, day, time, place and link

data/fb_pages.json lists the pages we read, with where each one came from. A page of a gay venue counts on its own; for any
other page the event itself has to be for our readers (acts.py: an act from the gay stages is in it, or Out & About PV wrote
about it). What is left out is kept under "dropped" for a person to read.

  python scrapers/town.py [--week YYYY-MM-DD]    writes data/week_raw/town.json
  python scrapers/town.py --ahead                every event these pages have coming, whatever the week (data/town_ahead.json)
  python scrapers/town.py --selftest             no network

Read only, no login, one page a second. If Facebook starts refusing, it stops asking and says so.

Some pages give a signed-out reader nothing at all, with HTTP 200 (2026-12-30: 26 of 65). That is "hidden from us", not
"no events": those pages don't count as answered, don't fail the step, and are written to data/fb_hidden.json with the day,
so a person signed in can open just those each week. A row of fb_pages.json with "skip" is not asked, and the run says why.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
if "--week" in sys.argv:
    os.environ["PV_WEEK_START"] = sys.argv[sys.argv.index("--week") + 1]
import acts  # noqa: E402
import week as WK  # noqa: E402

OUT = os.path.join(ROOT, "data", "week_raw", "town.json")
AHEAD = os.path.join(ROOT, "data", "town_ahead.json")
PAGES = os.path.join(ROOT, "data", "fb_pages.json")
HIDDEN = os.path.join(ROOT, "data", "fb_hidden.json")
FB_HOW = "public Facebook events page, no login"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9",
           "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none"}
MO = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DEC = json.JSONDecoder()
TRIED = []


def get(url, timeout=30):
    """(status, text); never raises."""
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout)
        return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as ex:
        return ex.code, ""
    except Exception as ex:  # noqa: BLE001
        return 0, repr(ex)[:80]


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or "")).replace("\u202f", " ").replace("\xa0", " ")).strip()


# ------------------------------------------------------------------------------------------------ Facebook
DOW = "mon tue wed thu fri sat sun".split()


def fb_when(s, today):
    """'Sat, Jan 2, 2027 at 4:00 AM CST' -> (first day, last day, '04:00', more dates). Facebook leaves the year out of this
    year's dates, past ones too, so the weekday it prints decides the year: 'Thu, May 21' is 2026, not 2027. A span reads
    'Sun, Jan 24, 2027 - Feb 1, 2027'."""
    s = clean(s)
    more = re.search(r"and (\d+) more", s)
    more = int(more.group(1)) if more else 0
    t = re.search(r"at (\d{1,2}):(\d\d) ([AP])M", s)
    t = _h24(t) if t else None
    dated = re.findall(r"(?:\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*, )?\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (\d{1,2})(?:, (\d{4}))?", s)
    if not dated:
        if re.match(r"happening now|today", s, re.I):
            return today, today, t, more
        if re.match(r"tomorrow", s, re.I):
            return (today + dt.timedelta(days=1),) * 2 + (t, more)
        w = re.match(r"(?:this |next )?(mon|tue|wed|thu|fri|sat|sun)", s, re.I)
        if w:
            d = today + dt.timedelta(days=(DOW.index(w.group(1).lower()) - today.weekday()) % 7)
            return d, d, t, more
        return None
    days = []
    for wd, mo, dd, yy in dated:
        years = [int(yy)] if yy else [today.year, today.year + 1, today.year - 1]
        hit = None
        for y in years:
            try:
                d = dt.date(y, MO[mo.lower()], int(dd))
            except ValueError:
                continue
            if not wd or DOW[d.weekday()] == wd.lower():
                hit = d
                break
        if not hit:
            return None
        days.append(hit)
    return days[0], days[-1], t, more


def _h24(m):
    h = int(m.group(1)) % 12 + (12 if m.group(3) == "P" else 0)
    return "%02d:%s" % (h, m.group(2))


def fb_events(text, today):
    """Every event on a page's /events page, once each, with the past ones left out."""
    out = {}
    for m in re.finditer(r'\{"__typename":"Event"', text):
        try:
            o, _ = DEC.raw_decode(text[m.start():])
        except ValueError:
            continue
        if not o.get("name") or o.get("is_canceled"):
            continue
        w = fb_when(o.get("day_time_sentence"), today)
        if not w or w[1] < today:
            continue
        pl = o.get("event_place") or {}
        city = ((pl.get("location") or {}).get("reverse_geocode") or {}).get("city", "")
        key = (fold(o["name"]), w[0], w[2])   # a weekly event is listed once as itself and once as its next date
        out.setdefault(key, {"title": clean(o["name"]), "first": w[0], "last": w[1], "start": w[2], "more": w[3],
                             "place": clean(pl.get("contextual_name")), "city": clean(city),
                             "url": (o.get("url") or "").split("?")[0], "said": clean(o.get("day_time_sentence")), "host": clean((o.get("event_creator") or {}).get("name"))})
    return list(out.values())


def fold(s):
    return acts.fold(s)


def hidden(text):
    """True when Facebook answered but shows a signed-out reader nothing. A real page is titled with its own name; a hidden
    one is titled just "Facebook" (or has no title), or is a login wall. The error screen's words are not the test: some
    hidden pages come without them, and every real page carries the error screen's component too."""
    t = re.search(r"<title[^>]*>([^<]*)</title>", text)
    if not t or t.group(1).strip() in ("", "Facebook"):
        return True
    return bool(re.search(r'<meta property="og:title" content="Log in or sign up to view"', text))


def read_facebook(today, pages=None, pause=1.0):
    rows, bad = [], 0
    for p in pages or json.load(open(PAGES, encoding="utf-8"))["pages"]:
        if p.get("skip"):
            continue
        u = "https://www.facebook.com/%s/events" % p["page"].strip("/")
        if p["page"].isdigit():
            u = "https://www.facebook.com/profile.php?id=%s&sk=events" % p["page"]
        st, t = get(u)
        ev = fb_events(t, today) if st == 200 else []
        shut = st == 200 and not ev and hidden(t)
        TRIED.append({"url": u, "method": FB_HOW, "page": p["page"], "venue": p["venue"], "hidden": shut,
                      "result": "HTTP %s, %s" % (st, "hidden from a signed-out reader" if shut else "%d coming" % len(ev))})
        bad = 0 if st == 200 else bad + 1
        if bad >= 3:
            TRIED.append({"url": u, "method": FB_HOW, "result": "Facebook refused three pages in a row: stopped asking"})
            break
        for e in ev:
            rows.append(dict(e, page=p))
        time.sleep(pause)
    return rows


def tally(tried):
    """(sources that answered, sources that could have, hidden pages, did the step work). A hidden page is neither an answer
    nor a failure; a run in which no Facebook page at all answered still fails."""
    shut = [t for t in tried if t.get("hidden")]
    ok = [t for t in tried if "HTTP 200" in t["result"] and not t.get("hidden")]
    asked = len(tried) - len(shut)
    fb = any(t.get("method") == FB_HOW for t in ok)
    return len(ok), asked, shut, fb and len(ok) >= asked * 0.6


def write_hidden(today, tried, path=None):
    json.dump({"read": today.isoformat(),
               "about": "Facebook pages that show a signed-out reader nothing. Open these signed in, once a week.",
               "pages": [{"page": t["page"], "venue": t["venue"], "url": t["url"]} for t in tried if t.get("hidden")]},
              open(path or HIDDEN, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def report(tried, pages):
    fb = [t for t in tried if "page" in t]
    shut = [t for t in fb if t["hidden"]]
    got = [t for t in fb if "HTTP 200" in t["result"] and not t["hidden"]]
    print("facebook: %d of %d pages answered, %d hidden from a signed-out reader" % (len(got), len(fb), len(shut)))
    for t in shut:
        print("  hidden:", t["venue"], t["url"])
    for p in pages:
        if p.get("skip"):
            print("  skipped:", p["venue"], "(%s): %s" % (p["page"], p["skip"]))


# ------------------------------------------------------------------------------------------------ Teatro Vallarta
TV = "https://www.teatrovallarta.com/"


def tv_list(text):
    """The home page carries every show as data: name, day, hour, link, status."""
    s = text.replace('\\"', '"')
    out = []
    for m in re.finditer(r'"celebrationDate":"(\d{4}-\d\d-\d\d) (\d\d:\d\d):\d\d","name":"(.*?)","location":"(.*?)","url":"(.*?)","status":"(\d)"', s):
        d, t, name, loc, url, status = m.groups()
        out.append({"date": d, "start": t, "title": clean(name), "url": url if url.startswith("http") else TV + url.replace("\\", ""), "status": status})
    return out


def tv_detail(text):
    s = text.replace('\\"', '"')
    m = re.search(r'<div class="description_event_html">(.*?)</div>', text, re.S)
    about = clean(m.group(1)) if m else ""
    nights = re.findall(r'"celebrationDate":"(\d{4}-\d\d-\d\d) (\d\d:\d\d):\d\d","customizableText"', s)
    return about, sorted(set(nights))


def read_teatro():
    st, t = get(TV)
    shows = tv_list(t) if st == 200 else []
    TRIED.append({"url": TV, "method": "the theatre's own list of shows, in its page data", "result": "HTTP %s, %d shows" % (st, len(shows))})
    rows = []
    for x in shows:
        st, d = get(x["url"])
        about, nights = tv_detail(d) if st == 200 else ("", [])
        for day, hour in nights or [(x["date"], x["start"])]:
            rows.append({"title": tidy_caps(x["title"]), "date": day, "start": hour, "url": x["url"], "about": about, "nights": len(nights) or 1})
    return rows


def tidy_caps(s):
    small = {"of", "the", "and", "a", "in", "de", "la", "el", "los", "las", "y", "en", "del"}
    if s != s.upper():
        return s
    w = s.lower().split()
    return " ".join(x if i and x in small else x[:1].upper() + x[1:] for i, x in enumerate(w))


# ------------------------------------------------------------------------------------------------ rows for the week
def magazine(day):
    try:
        import aggregators as A
        return acts.Magazine(A.oa_posts(), day)
    except Exception as ex:  # noqa: BLE001
        TRIED.append({"url": "https://outandaboutpv.com", "method": "articles", "result": repr(ex)[:120]})
        return acts.Magazine()


def why(e, page, A, M, days):
    if page.get("gay"):
        return "own Facebook page: %s (%s)" % (page["venue"], page["gay"])
    from aggregators import KW
    m = KW.search(e["title"])
    if m:
        return "own title says '%s'" % m.group(0)
    return acts.basis(A, M, e["title"], e.get("about", ""), days)


def build(fb, tv, window, A, M):
    rows, dropped = [], []
    lo, hi = window[0], window[-1]
    for e in fb:
        p = e["page"]
        if e["city"] and not re.search(r"vallarta|nuevo|bucer|bah[ií]a|mezcales|boca|mismaloya|yelapa|punta|sayulita|cruz", e["city"], re.I):
            continue
        # a span longer than three nights (a festival, a package) is one event: it goes in on its first day of the week only
        n = (e["last"] - e["first"]).days
        days = [e["first"] + dt.timedelta(days=i) for i in range(n + 1)] if n <= 3 else [max(e["first"], lo)]
        days = [d for d in days if lo <= d <= hi]
        if not days:
            continue
        w = why(e, p, A, M, days)
        at = p["venue"] if p.get("own_room") else (e["place"] or p["venue"])
        if not w:
            dropped.append({"source": "facebook.com", "date": days[0].isoformat(), "title": e["title"], "venue": at, "url": e["url"]})
            continue
        for d in days:
            # a 4 AM after-hours party keeps the day on the clock, as the party itself, Burly and GayPV write it
            rows.append({"title": e["title"], "date": d.isoformat(), "start_time": e["start"], "end_time": None,
                         "time_label": "", "venue": at, "address": p.get("address", ""), "neighborhood": p.get("neighborhood", ""),
                         "price": "", "url": e["url"], "source": "facebook.com", "description": "", "category_hint": p.get("hint", ""),
                         "queer_basis": w, "recurring_label": "", "multi_day": n > 3})
    for x in tv:
        d = dt.date.fromisoformat(x["date"])
        if not lo <= d <= hi:
            continue
        w = acts.basis(A, M, x["title"], x["about"], [d])
        if not w:
            dropped.append({"source": "teatrovallarta.com", "date": x["date"], "title": x["title"], "venue": "Teatro Vallarta", "url": x["url"]})
            continue
        rows.append({"title": x["title"], "date": x["date"], "start_time": x["start"], "end_time": None, "time_label": "",
                     "venue": "Teatro Vallarta", "address": "Uruguay 184", "neighborhood": "Centro", "price": "", "url": x["url"],
                     "source": "teatrovallarta.com", "description": x["about"][:600], "category_hint": "music",
                     "queer_basis": w, "recurring_label": "", "multi_day": False})
    return rows, dropped


def saved(today):
    pages = {p["page"]: p for p in json.load(open(PAGES, encoding="utf-8"))["pages"]}
    if "--fresh" not in sys.argv and os.path.exists(AHEAD) and time.time() - os.path.getmtime(AHEAD) < 6 * 3600:
        d = json.load(open(AHEAD, encoding="utf-8"))
        if d.get("read") == today.isoformat() and set(pages) == set(d.get("pages", [])):
            TRIED.extend(d["tried"])
            return [dict(e, first=dt.date.fromisoformat(e["first"]), last=dt.date.fromisoformat(e["last"]), page=pages[e["page"]]) for e in d["facebook"]], d["teatro"]
    fb, tv = read_facebook(today), read_teatro()
    write_hidden(today, TRIED)
    json.dump({"read": today.isoformat(), "pages": sorted(pages), "tried": TRIED, "teatro": tv,
               "facebook": [dict(e, first=e["first"].isoformat(), last=e["last"].isoformat(), page=e["page"]["page"], venue=e["page"]["venue"]) for e in fb]},
              open(AHEAD, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return fb, tv


def main():
    today = WK.today_pv()
    A = acts.Acts()
    fb, tv = saved(today)   # one read serves every week built in the next six hours, so Facebook is asked once
    M = magazine(WK.window()[0])
    report(TRIED, json.load(open(PAGES, encoding="utf-8"))["pages"])
    if "--ahead" in sys.argv:
        for e in sorted(fb, key=lambda e: e["first"]):
            print(e["first"], e["start"] or "     ", e["title"][:64], "|", e["page"]["venue"][:26], "| +%d" % e["more"] if e["more"] else "")
        for x in tv:
            print(x["date"], x["start"], x["title"][:64], "| Teatro Vallarta")
        for t in TRIED:
            if "HTTP 200" not in t["result"]:
                print("  ??", t["url"], t["result"])
        return 0
    rows, dropped = build(fb, tv, WK.window(), A, M)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"lane": "town", "run_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=-6))).isoformat(timespec="seconds"),
               "events": rows, "dropped": dropped, "sources_tried": TRIED}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ok, asked, shut, worked = tally(TRIED)
    print("town: %d rows for %s..%s, %d set aside, %d of %d sources answered, %d hidden" % (len(rows), WK.window()[0], WK.window()[-1], len(dropped), ok, asked, len(shut)))
    return 0 if worked else 1


def selftest():
    T = dt.date(2026, 12, 30)
    w = [dt.date(2026, 12, 28) + dt.timedelta(days=i) for i in range(7)]
    A = acts.Acts([{"name": "Sutton Lee Seymour", "at": "The Palm Cabaret"}])
    ev = ('x{"__typename":"Event","id":"1","name":"THICC: New Years Afters","is_canceled":false,"event_place":{"contextual_name":"Amaria",'
          '"location":{"reverse_geocode":{"city":"Puerto Vallarta"}}},"day_time_sentence":"Sat, Jan 2, 2027 at 4:00\u202fAM CST","url":"https://www.facebook.com/events/1/"}'
          ',{"__typename":"Event","id":"2","name":"Old party","is_canceled":false,"day_time_sentence":"Fri, Jul 5, 2024","url":"u"}'
          ',{"__typename":"Event","id":"3","name":"Off","is_canceled":true,"day_time_sentence":"Sat, Jan 2, 2027 at 4:00 PM CST","url":"u"}y')
    got = fb_events(ev, T)
    page = {"venue": "Papi PV", "page": "papipv.official", "gay": "gay party"}
    tvp = '\\"celebrationDate\\":\\"2026-12-30 20:00:00\\",\\"name\\":\\"MUSIC OF THE NIGHT\\",\\"location\\":\\"Teatro\\",\\"url\\":\\"musica/motn-29\\",\\"status\\":\\"2\\"'
    show = {"title": "Music of the Night", "date": "2026-12-30", "start": "20:00", "url": "u", "about": "with guest host Sutton Lee Seymour", "nights": 1}
    other = dict(show, title="Mayahuel", about="a folk ballet")
    rows, drop = build([dict(e, page=page) for e in got], [show, other], w, A, acts.Magazine())
    # small saved examples of what Facebook sends a signed-out reader (2026-12-30)
    shut = ('<title>Facebook</title>{"allResources":[{"__dr":"CometErrorRoot.react"}],"props":{"title":"This content isn\'t '
            'available right now","body":"When this happens, it\'s usually because the owner only shared it"}}')
    quiet = '<title>Industry Night Club PV</title>{"__typename":"Page","name":"Industry Night Club PV"}'
    words = '<title>A Bar</title>{"__typename":"Page","text":"This content isn\'t available anywhere else"}'
    bare = '<title>Facebook</title>{"allResources":[{"__dr":"CometErrorRoot.react"}]}'
    wall = '<title>Black Mirror</title><meta property="og:title" content="Log in or sign up to view" />'
    served = {"shut": shut, "quiet": quiet, "busy": ev}
    real, TRIED[:] = list(TRIED), []
    real_get = globals()["get"]
    globals()["get"] = lambda u, timeout=30: (200, served[u.split("/")[-2]])
    try:
        read_facebook(T, [{"page": k, "venue": k} for k in served] + [{"page": "gone", "venue": "Gone", "skip": "no page"}], pause=0)
        seen, TRIED[:] = list(TRIED), real
    finally:
        globals()["get"] = real_get
    path = os.path.join(tempfile.mkdtemp(), "fb_hidden.json")
    write_hidden(T, seen, path)
    listed = json.load(open(path, encoding="utf-8"))
    n_ok, n_asked, n_shut, worked = tally(seen)
    ok = [
        ("Facebook's error screen is hidden, not empty", hidden(shut) and hidden(wall)),
        ("a page titled only 'Facebook' is hidden even without the error words", hidden(bare)),
        ("a page with nothing coming is not hidden", not hidden(quiet) and not hidden(words)),
        ("a hidden page is not counted as answered, and the step still works", (n_ok, n_asked, len(n_shut), worked) == (2, 2, 1, True)),
        ("hidden pages are listed with the day", listed["read"] == "2026-12-30" and [p["page"] for p in listed["pages"]] == ["shut"]),
        ("a skipped page is not asked", [t["page"] for t in seen] == ["shut", "quiet", "busy"]),
        ("every page hidden fails the step", not tally(seen[:1])[3]),
        ("a day with its year", fb_when("Sat, Jan 2, 2027 at 4:00 AM CST", T) == (dt.date(2027, 1, 2), dt.date(2027, 1, 2), "04:00", 0)),
        ("a day without its year", fb_when("Wed,\xa0Dec 30 at 7:00\u202fPM CST", T)[0] == T),
        ("January without a year is next year", fb_when("Fri, Jan 8 at 4:00 PM CST", T)[0] == dt.date(2027, 1, 8)),
        ("last May without a year stays last May", fb_when("Thu, May 21 at 2:00 PM CST", T)[0] == dt.date(2026, 5, 21)),
        ("tomorrow, and this Friday", (fb_when("Tomorrow at 8:00 PM CST", T)[0], fb_when("This Friday at 9:00 PM CST", T)[0]) == (dt.date(2026, 12, 31), dt.date(2027, 1, 1))),
        ("more dates are counted", fb_when("Fri, Jan 8, 2027 at 6:00 PM CST and 8 more", T)[3] == 8),
        ("a span keeps both ends", fb_when("Sun, Jan 24, 2027 - Feb 1, 2027", T)[:2] == (dt.date(2027, 1, 24), dt.date(2027, 2, 1))),
        ("past and cancelled events are left out", [e["title"] for e in got] == ["THICC: New Years Afters"]),
        ("a 4 AM party keeps the day on the clock", any(r["title"].startswith("THICC") and r["date"] == "2027-01-02" for r in rows)),
        ("the theatre's list is read", tv_list(tvp) == [{"date": "2026-12-30", "start": "20:00", "title": "MUSIC OF THE NIGHT", "url": TV + "musica/motn-29", "status": "2"}]),
        ("the concert with a gay-stage host is in", any(r["title"] == "Music of the Night" for r in rows)),
        ("the folk ballet is set aside, not lost", [d["title"] for d in drop] == ["Mayahuel"]),
        ("capitals are calmed", tidy_caps("MUSIC OF THE NIGHT") == "Music of the Night"),
    ]
    for n, good in ok:
        print("ok  " if good else "FAIL", n)
    print("town selftest: %d of %d right" % (sum(g for _, g in ok), len(ok)))
    return 0 if all(g for _, g in ok) else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
