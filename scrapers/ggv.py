#!/usr/bin/env python3
"""GayGuide Vallarta (gayguidevallarta.com) week scraper, lane `ggv`.

How the site works (probed 2026-12-10):
  * /calendar/day?eventDayDate=YYYY-MM-DD  -> server-rendered list of every listing for that day
    (title, @venue, site category, time, short blurb, link to /calendar/event/<id>).
  * /calendar/month?eventMonthDate=YYYY-MM and /calendar/shows -> month grid, per-day (id, venue, time).
    Used here as a completeness cross-check and for the venue -> /info/.../listinfo_N.html map.
  * /calendar/event/<id> -> detail page (venue, time, schedule label, long text). Expired ids return 410.
  * venue listinfo page -> "LOCATION & PHONES" block with street address + neighborhood.

Usage: python scrapers/ggv.py        (run from anywhere; paths are relative to the project folder)
"""
import html as ihtml
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

BASE = "https://www.gayguidevallarta.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import week as WEEK  # noqa: E402
DATES = [d.isoformat() for d in WEEK.window()]
OUT = os.path.join(ROOT, "data", "week_raw", "ggv.json")
WORKERS = 4

sources_tried = []


def fetch(url, tries=3):
    """Return (status, text). 4xx is returned, not raised."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=40) as r:
                raw = r.read()
                try:  # day pages are UTF-8; some detail pages are Windows-1252
                    return r.status, raw.decode("utf-8")
                except UnicodeDecodeError:
                    return r.status, raw.decode("cp1252", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410, 403):
                return e.code, ""
            last = "HTTP %s" % e.code
        except Exception as e:  # network hiccup
            last = repr(e)
        time.sleep(1.5 * (i + 1))
    return 0, "ERR " + str(last)


def pmap(fn, items):
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return list(ex.map(fn, items))


def clean(s):
    s = re.sub(r"<br\s*/?>", " ", s or "", flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = ihtml.unescape(s).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- time parsing
TIME_RE = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.I)


def _to24(h, m, ap):
    h = int(h) % 12
    if ap.lower() == "pm":
        h += 12
    return h * 60 + int(m or 0)


def parse_time(label):
    """'9:00 - 11:00 pm' -> ('21:00','23:00'). Returns (None,None) for All Day / unparseable."""
    if not label or re.search(r"all day", label, re.I):
        return None, None
    parts = re.split(r"\s+-\s+|\s*-\s*|\s+to\s+", label.strip())
    m1 = TIME_RE.fullmatch(parts[0].strip())
    if not m1:
        return None, None
    m2 = TIME_RE.fullmatch(parts[1].strip()) if len(parts) > 1 else None
    h1, mi1, ap1 = m1.groups()
    end = None
    if m2:
        h2, mi2, ap2 = m2.groups()
        if ap2:
            end = _to24(h2, mi2, ap2)
    if ap1:
        start = _to24(h1, mi1, ap1)
    elif end is not None:  # borrow meridiem from the end time
        start = _to24(h1, mi1, ap2)
        if start > end:
            start = (start - 720) % 1440
    else:
        return None, None
    fmt = lambda v: "%02d:%02d" % (v // 60, v % 60)
    return fmt(start), (fmt(end) if end is not None else None)


# ---------------------------------------------------------------- day pages
def parse_day(date, text):
    rows = []
    for blk in re.split(r'<div class="row cat-', text)[1:]:
        catid = re.match(r"(\d+)", blk).group(1)
        t = re.search(r"<h5>(.*?)<br>\s*<small>(.*?)</small>", blk, re.S)
        p = re.search(r"<p>(.*?)</p>", blk, re.S)
        if not (t and p):
            continue
        pm = re.search(r"^(.*?)\|\s*<a class=\"morelink\" href=\"[^\"]*?/calendar/event/(\d+)\"[^>]*>.*?</a>(.*)$",
                       p.group(1), re.S)
        if not pm:
            continue
        rest = pm.group(3)
        # last text line of the <p> is the time label ("7:00 pm", "9:00 - 11:00 pm", "All Day Event")
        lines = [clean(x) for x in re.split(r"<br\s*/?>", rest) if clean(x)]
        time_label = lines[-1] if lines and re.search(r"\d\s*(am|pm)|all day", lines[-1], re.I) else ""
        blurb = " ".join(lines[:-1] if time_label else lines)
        rows.append({
            "date": date, "id": pm.group(2), "catid": catid,
            "title": clean(t.group(1)), "venue": clean(t.group(2)).lstrip("@").strip(),
            "site_category": clean(pm.group(1)), "time_label": time_label, "blurb": blurb,
        })
    return rows


# ---------------------------------------------------------------- month / shows grids
def parse_grid(text, year, month):
    """-> (set of (date,id), {VENUE NAME UPPER: listinfo url}, {(date,id): (venue, time_text)})"""
    pairs, vmap, info = set(), {}, {}
    mab = WEEK.MONTH_ABBR[month - 1]
    for m in re.finditer(r'class="day"[^>]*>%s (\d+)</a>(.*?)(?=class="day"[^>]*>%s \d+</a>|$)' % (mab, mab), text, re.S):
        day = int(m.group(1))
        date = "%d-%02d-%02d" % (year, month, day)
        for biz in re.split(r'<div class="biz">', m.group(2))[1:]:
            vm = re.search(r'<a href="([^"]*listinfo[^"]*)"[^>]*class="mon-biz"[^>]*>(.*?)<', biz, re.S)
            vname = clean(vm.group(2)) if vm else ""
            if vm:
                vmap[vname.upper()] = BASE + vm.group(1).split("?")[0]
            for em in re.finditer(r'href="/calendar/event/(\d+)[^"]*"[^>]*class="event"[^>]*>(.*?)</a>', biz, re.S):
                pairs.add((date, em.group(1)))
                info[(date, em.group(1))] = (vname, clean(em.group(2)))
    return pairs, vmap, info


# ---------------------------------------------------------------- detail pages
def parse_detail(text):
    d = {}
    h1 = re.search(r"<h1>(.*?)</h1>", text, re.S)
    d["title"] = clean(h1.group(1)) if h1 else ""
    cat = re.search(r'class="post-category[^"]*">(.*?)</b>', text, re.S)
    d["category"] = clean(cat.group(1)) if cat else ""
    sec = re.search(r'<p style="padding-top:15px;">(.*?)</p>', text, re.S)
    if sec:
        s = sec.group(1)
        v = re.search(r"@\s*(.*?)<br", s, re.S)
        d["venue"] = clean(v.group(1)) if v else ""
        sched = re.search(r"<strong>(.*?)</strong>", s, re.S)
        d["schedule"] = clean(sched.group(1)) if sched else ""
        tm = re.search(r"<br\s*/?>\s*(.*?)<strong>", s, re.S)
        d["time_text"] = clean(tm.group(1)) if tm else ""
    em = re.search(r"<p><em>(.*?)</em>", text, re.S)
    d["summary"] = clean(em.group(1)) if em else ""
    body = ""
    i = text.find("<hr>", text.find("<p><em>")) if "<p><em>" in text else -1
    if i > 0:
        j = text.find("</p>", i)
        body = clean(text[i:j])
    d["body"] = body
    d["full"] = clean(text[text.find("<h1"):text.find("Aboute Block /-")]) if "<h1" in text else ""
    return d


PRICE_SENT = re.compile(
    r"(?i)([^.!?\n]*\b(cover|admission|ticket|tickets|entrance|entry|boletos?|cost|price|donation|"
    r"free|gratis|no charge|per person|pp)\b[^.!?\n]*[.!?]?)")
MONEY = re.compile(r"(?i)(\$\s?\d[\d,]*(?:\.\d+)?\s*(?:mxn|usd|pesos|dlls)?|\d[\d,]*\s*(?:pesos|mxn|usd))")


def find_price(text):
    """Only returns money / free wording the page itself ties to admission. '' otherwise."""
    for m in PRICE_SENT.finditer(text):
        s = m.group(1).strip()
        if re.search(r"(?i)\b(optional|additional|extra)\b", s):
            continue
        fm = re.search(r"(?i)\b(no cover(?: charge)?|free admission|free entry|free entrance|admission is free|"
                       r"entrada libre|entrada gratuita|free of charge|no admission fee)\b", s)
        if fm:
            return fm.group(1)
        if re.search(r"(?i)\b(cover|admission|ticket|tickets|entrance|entry|boletos?|per person|costs?)\b", s) \
                and not re.search(r"(?i)\bhappy hour|drink|beer|shot|margarita", s):
            mm = MONEY.search(s)
            if mm:
                tail = re.match(r"(?i)\s*(per person|pp)", s[mm.end():])
                usd = re.match(r"(?i)\s*\(\s*\$\s?[\d,.]+\s*(?:usd)?\s*\)", s[mm.end():])
                return (mm.group(1) + (usd.group(0) if usd else "") + (" per person" if tail else "")).strip()
    return ""


def parse_venue_page(text):
    m = re.search(r"LOCATION (?:&amp;|&) PHONES.*?<li>(.*?)(?:<a href='tel|</li>)", text, re.S)
    if not m:
        return "", ""
    lines = [clean(x) for x in re.split(r"<br\s*/?>", m.group(1)) if clean(x)]
    street = lines[0] if lines else ""
    hood = ""
    for l in lines[1:]:
        if not re.search(r"(?i)vallarta|jal|mexico|^tel", l):
            hood = l
            break
    if re.search(r"(?i)^tel", street):
        street = ""
    hood = re.sub(r"(?i),?\s*(pv|puerto vallarta|jal\.?)\.?\s*$", "", hood).strip(" ,.")
    return street, hood


# ---------------------------------------------------------------- categories
def cat_hint(site_cat, title, venue):
    sc = site_cat.lower()
    tl = (title + " " + venue).lower()
    if sc == "show":
        return "drag-cabaret"
    if sc in ("live music", "musical"):
        return "music"
    if sc in ("party event", "bar special"):
        return "party-club"
    if sc == "tour":
        return "boat" if re.search(r"yacht|boat|snorkel|sail|cruise|whale|marietas|yelapa|dolphin|catamaran", tl) else "other"
    if sc in ("12 step group", "fundraising", "open house"):
        return "community-support"
    if sc == "special event":
        return "community-support" if re.search(r"community center|gay \+|support|legal|psycholog|rapid test", tl) else "other"
    if sc in ("film screening", "art gallery showing", "theater", "play zone"):
        return "arts-film"
    if sc in ("happy hour", "restaurant special"):
        return "food-brunch"
    if sc == "holiday":
        return "holiday"
    return "other"


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def main():
    t0 = time.time()
    # 1. day pages
    day_html = pmap(lambda d: fetch("%s/calendar/day?eventDayDate=%s" % (BASE, d)), DATES)
    listed = []
    for d, (st, txt) in zip(DATES, day_html):
        rows = parse_day(d, txt) if st == 200 else []
        listed += rows
        sources_tried.append({"url": "%s/calendar/day?eventDayDate=%s" % (BASE, d),
                              "method": "GET, server-rendered HTML list (eventDayDate query param)",
                              "result": "HTTP %s, %d listings, %d distinct event ids" % (
                                  st, len(rows), len({r['id'] for r in rows}))})
    day_pairs = {(r["date"], r["id"]) for r in listed}

    # 2. month grid + shows grid (cross-check, venue map)
    vmap = {}
    grid_extra = {}
    grids = [("month", BASE + "/calendar/month?eventMonthDate=%d-%02d" % ym, ym) for ym in WEEK.months()]
    grids.append(("shows", BASE + "/calendar/shows", WEEK.months()[0]))
    for label, url, (gy, gm) in grids:
        st, txt = fetch(url)
        pairs, vm, info = parse_grid(txt, gy, gm) if st == 200 else (set(), {}, {})
        vmap.update(vm)
        win = {p for p in pairs if p[0] in DATES}
        missing = win - day_pairs
        for p in missing:
            grid_extra[p] = info[p]
        sources_tried.append({"url": url, "method": "GET, month grid HTML (cross-check + venue map)",
                              "result": "HTTP %s, %d (day,id) pairs in window, %d not on the day pages%s" % (
                                  st, len(win), len(missing),
                                  " (added)" if missing else "")})
        if label == "shows":
            sources_tried[-1]["note"] = "/calendar/shows is the same month grid filtered to the Show category"

    # 3. detail pages
    ids = sorted({r["id"] for r in listed} | {i for (_, i) in grid_extra})
    det = {}

    def get_detail(i):
        st, txt = fetch("%s/calendar/event/%s" % (BASE, i))
        return i, st, txt
    gone = []
    for i, st, txt in pmap(get_detail, ids):
        if st == 200:
            det[i] = parse_detail(txt)
        else:
            gone.append((i, st))
    sources_tried.append({"url": BASE + "/calendar/event/<id>", "method": "GET detail page per distinct id",
                          "result": "%d ids, %d HTTP 200, %d non-200 (dropped): %s" % (
                              len(ids), len(det), len(gone), gone[:10])})

    # 4. venue pages for address / neighborhood
    vnames = sorted({(det[i].get("venue") or "") for i in det} - {""})
    vurl = {}
    for v in vnames:
        for k, u in vmap.items():
            if norm(k) == norm(v):
                vurl[v] = u
    vinfo = {}

    def get_venue(v):
        st, txt = fetch(vurl[v])
        return v, (parse_venue_page(txt) if st == 200 else ("", ""))
    for v, a in pmap(get_venue, list(vurl)):
        vinfo[v] = a
    sources_tried.append({"url": BASE + "/info/<category>/listinfo_<n>.html",
                          "method": "GET venue listing for address/neighborhood",
                          "result": "%d venues, %d have a listing page, %d returned an address" % (
                              len(vnames), len(vurl), sum(1 for a in vinfo.values() if a[0]))})

    # 5. build rows
    todo = [dict(r) for r in listed]
    for (date, i), (vname, ttxt) in grid_extra.items():
        dd = det.get(i)
        if dd:
            todo.append({"date": date, "id": i, "catid": "", "title": dd["title"], "venue": dd.get("venue") or vname,
                         "site_category": dd["category"], "time_label": re.sub(r"\s*-\s*.*$", "", ttxt) if re.match(r"\d", ttxt) else "",
                         "blurb": dd.get("summary", ""), "from_grid_only": True})
    events, seen = [], set()
    dropped = {"closed_today": 0, "no_detail_200": 0, "dup": 0}
    for r in todo:
        if r["site_category"].lower() == "closed today":
            dropped["closed_today"] += 1
            continue
        dd = det.get(r["id"])
        if not dd:
            dropped["no_detail_200"] += 1
            continue
        venue = dd.get("venue") or r["venue"]
        key = (norm(r["title"]), r["date"], norm(venue))
        if key in seen:
            dropped["dup"] += 1
            continue
        seen.add(key)
        label = r["time_label"] or ""
        st, en = parse_time(label)
        addr, hood = vinfo.get(venue, ("", ""))
        desc = dd.get("summary") or r["blurb"] or dd.get("body", "")
        desc = desc[:320].rsplit(" ", 1)[0] + "..." if len(desc) > 320 else desc
        price = find_price(dd.get("body", "") + " " + r["blurb"])
        ev = {
            "title": r["title"], "date": r["date"], "start_time": st, "end_time": en,
            "time_label": label.replace("All Day Event", "All day") if label else "",
            "venue": venue, "address": addr, "neighborhood": hood, "price": price,
            "url": "%s/calendar/event/%s" % (BASE, r["id"]), "source": "gayguidevallarta.com",
            "description": desc,
            "category_hint": cat_hint(r["site_category"], r["title"], venue),
            "queer_basis": "listed on the GayGuide Vallarta calendar (gay guide)",
            "recurring_from_schedule": False,
            "site_category": r["site_category"],
            "site_schedule": dd.get("schedule", ""),
        }
        if re.search(r"catrina", venue, re.I):
            ev["queer_basis"] = "listed on the GayGuide Vallarta calendar (LGBT+ owned live music bar and cabaret, everyone welcome)"
        # flag listings whose stated hour looks like a data-entry slip (small-hours AM on a non-tour event)
        if st and st < "07:00" and ev["category_hint"] in ("drag-cabaret", "music", "party-club") and st != "00:00":
            ev["time_check"] = "source lists %s; verify (very early AM for this kind of event)" % label
        if st and "08:00" > st >= "00:00" and re.search(r"(?i)\b\d{1,2}:\d{2}\s*pm\b", dd.get("body", "")) \
                and re.search(r"(?i)\bam\b", label) and ev["category_hint"] not in ("boat",):
            ev["time_check"] = "source label says %s but its own text mentions a PM time; verify" % label
        events.append(ev)
    events.sort(key=lambda e: (e["date"], e["start_time"] or "99", e["title"]))
    out = {"lane": "ggv", "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "events": events, "sources_tried": sources_tried,
           "notes": {"dropped": dropped,
                     "method": "day pages via ?eventDayDate=YYYY-MM-DD; detail via /calendar/event/<id>",
                     "elapsed_s": round(time.time() - t0, 1)}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    per_day = {d: sum(1 for e in events if e["date"] == d) for d in DATES}
    print("ggv: %d rows | per day %s | dropped %s | %.0fs" % (len(events), per_day, dropped, time.time() - t0))


if __name__ == "__main__":
    sys.exit(main())
