"""schema.org Event properties that only real data can fill (2026-12-15).

Search Console, 12/12: pvgays.com had "7 Events structured data issue(s)", the top ones "Missing field" offers, image,
performer, endDate and organizer. Every value this module adds comes from one of three places, and a property is left
out rather than guessed:

  1. this week's scraped rows: the price the page shows, the end time the raw lanes read off the same listing, and the
     flyer images.py found (its full-size original and our thumbnail of it);
  2. the event's own listing page. Most of them (Eventbrite, the cabarets' own sites, showmepv, Cheeky, Black Mirror,
     Meetup, allevents) publish their own Event JSON-LD, and we take organizer, performer, endDate, offers and image
     from the entry whose date and start time match ours;
  3. for the guides, the hand-checked fields in data/guides/*.json (guides.py), then the listing page as in 2.

Not read: Instagram and Facebook (no JSON-LD), and gaypv.com, a rival guide whose markup gives every event a
"0 USD" price from its template. A "0" price from any listing is never taken as free on its own: an event is free in
our markup only when our own row says Free.

Cache: data/source_ld.json, keyed by listing URL, re-read after 7 days (after 1 day when the read failed).
"""
import html
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "source_ld.json")
RAW = os.path.join(HERE, "data", "week_raw")
PV = timezone(timedelta(hours=-6))  # Puerto Vallarta: UTC-6 all year (Mexico dropped daylight time in 2022)
SKIP = ("instagram.com", "facebook.com", "fb.com", "gaypv.com", "cdninstagram", "fbcdn")
LD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
STATUS = {"EventScheduled", "EventCancelled", "EventPostponed", "EventRescheduled", "EventMovedOnline"}
AVAIL = {"InStock", "SoldOut", "PreOrder", "LimitedAvailability", "OnlineOnly", "InStoreOnly", "BackOrder", "Discontinued"}
PARTY_TYPES = {"Person", "Organization", "PerformingGroup", "MusicGroup", "DanceGroup", "TheaterGroup", "LocalBusiness",
               "NGO", "Corporation", "EducationalOrganization", "NightClub", "BarOrPub", "Restaurant"}
# what event plugins print when the field was left empty ("performer": "Organization" on the cabarets' WordPress sites)
JUNK_NAMES = {"", "organization", "person", "performer", "performers", "organizer", "organiser", "tba", "tbd", "n/a",
              "na", "none", "null", "unknown", "various", "various artists"}
_raw_index = None


def host(u):
    return re.sub(r"^www\.", "", u.split("/")[2]) if u.startswith("http") else ""


def readable(u):
    return u.startswith("http") and not any(s in u for s in SKIP)


# ---------------------------------------------------------------- reading listing pages

def _events_in(x):
    out = []
    if isinstance(x, list):
        for y in x:
            out += _events_in(y)
    elif isinstance(x, dict):
        t = x.get("@type")
        t = t if isinstance(t, list) else [t]
        if any(isinstance(tt, str) and tt.endswith("Event") and tt != "EventSeries" for tt in t):
            out.append(x)
        for k in ("@graph", "mainEntity", "itemListElement", "item", "subEvent"):
            if k in x:
                out += _events_in(x[k])
    return out


def _compact(ev):
    keep = ("name", "startDate", "endDate", "organizer", "performer", "offers", "image", "eventStatus")
    return {k: ev[k] for k in keep if k in ev}


def read_page(u):
    """The Event entries a listing page publishes; None when the page could not be read."""
    import images as IM  # same browser headers and size cap as the flyer reader
    from urllib.parse import quote
    try:  # allevents puts a "·" in its paths, which urllib won't send unencoded
        _, body = IM.get(quote(u, safe=":/?&=%#+,;@!$'()*~"), 2_500_000)
    except Exception:
        return None
    out = []
    for blob in LD.findall(body.decode("utf-8", "replace")):
        try:
            out += [_compact(e) for e in _events_in(json.loads(blob.strip(), strict=False))]
        except Exception:
            continue
    return out


def load_cache():
    return json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}


def harvest(urls, log=print):
    """Read (or reuse) the JSON-LD of each listing URL; returns a one-line report."""
    cache = load_cache()
    today = date.today()

    def fresh(c):
        if not c:
            return False
        age = (today - date.fromisoformat(c.get("checked", "2000-01-01"))).days
        return age < (1 if c.get("error") else 7)
    urls = sorted({u for u in urls if readable(u)})
    todo = [u for u in urls if not fresh(cache.get(u))]
    with ThreadPoolExecutor(8) as ex:
        for u, evs in zip(todo, ex.map(read_page, todo)):
            cache[u] = {"checked": today.isoformat(), "events": evs or []}
            if evs is None:
                cache[u]["error"] = True
    json.dump(dict(sorted(cache.items())), open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    with_ld = sum(1 for u in urls if (cache.get(u) or {}).get("events"))
    return f"listing schema {with_ld}/{len(urls)} pages (read {len(todo)})"


# ---------------------------------------------------------------- matching a listing's entry to our event

def _dt(s):
    """A schema date or datetime as PV local time; (datetime, has_time)."""
    s = str(s or "").strip()
    if not re.match(r"\d{4}-\d\d-\d\d", s):
        return None, False
    if len(s) == 10:
        return datetime.fromisoformat(s).replace(tzinfo=PV), False
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    return (d.replace(tzinfo=PV) if d.tzinfo is None else d.astimezone(PV)), True


def _words(s):
    return {w for w in re.findall(r"[a-z0-9]+", html.unescape(s or "").lower()) if len(w) >= 4}


def match(e, entries):
    """The one entry for our event: same day, start within 30 minutes, and on a page with several, a shared word."""
    want_t = e.get("start_time")
    cands = []
    for x in entries:
        d, has_t = _dt(x.get("startDate"))
        if not d or d.date().isoformat() != e["date"]:
            continue
        gap = 0
        if want_t and has_t:
            gap = abs((d.hour * 60 + d.minute) - (int(want_t[:2]) * 60 + int(want_t[3:5])))
            if gap > 30:
                continue
        cands.append((gap, x))
    if len(entries) > 1:
        # A page listing several events: the names have to agree too, mostly, both ways. One shared word is not
        # enough: Eventbrite's "Bear Week PV City 2027" collection page lists six parties that all say "Bear Week".
        mine = _words(e.get("title"))

        def agrees(x):
            theirs = _words(x.get("name"))
            both = mine & theirs
            return bool(both) and len(both) >= 0.6 * len(mine) and len(both) >= 0.5 * len(theirs)
        cands = [(g, x) for g, x in cands if agrees(x)]
    if not cands:
        return None
    cands.sort(key=lambda c: c[0])
    if len(cands) > 1 and cands[0][0] == cands[1][0]:
        return None  # two equally good entries: not ours to pick
    return cands[0][1]


def matched(e, cache):
    """(url, entry) for each of the event's listing pages whose markup has this event."""
    out = []
    for u in e.get("sources") or []:
        x = match(e, (cache.get(u) or {}).get("events") or []) if readable(u) else None
        if x:
            out.append((u, x))
    return out


# ---------------------------------------------------------------- cleaning what a listing says

def _party(v):
    out = []
    for it in v if isinstance(v, list) else [v]:
        if not isinstance(it, dict):
            continue  # a bare string here is the plugin's placeholder ("Organization"), not a name
        name = re.sub(r"\s+", " ", html.unescape(str(it.get("name") or ""))).strip()
        name = re.sub(r"(?i)^(?:hosted by|featuring|feat\.|starring|with)\s+", "", name)  # Eventbrite: "Hosted by Lalo Gil"
        if name.lower() in JUNK_NAMES or len(name) > 120:
            continue
        t = it.get("@type")
        t = t[0] if isinstance(t, list) and t else t
        o = {"@type": t if t in PARTY_TYPES else "Organization", "name": name}
        if str(it.get("url") or "").startswith("http"):
            o["url"] = it["url"]
        out.append(o)
    return out


def _images(v):
    out = []
    for it in v if isinstance(v, list) else [v]:
        u = it if isinstance(it, str) else (it.get("url") or it.get("contentUrl") or it.get("@id") or "") if isinstance(it, dict) else ""
        u = html.unescape(str(u)).strip()
        if u.startswith("http") and not any(s in u for s in SKIP) and not re.search(r"logo|favicon|placeholder|default", u, re.I):
            out.append(u)
    return out


def _schema_url(v, allowed):
    v = str(v or "").strip()
    tail = v.rsplit("/", 1)[-1]
    return "https://schema.org/" + tail if tail in allowed else None


def _listing_offer(v):
    """A priced offer from a listing's own markup: price above zero and a currency, or nothing."""
    for it in v if isinstance(v, list) else [v]:
        if not isinstance(it, dict):
            continue
        cur = str(it.get("priceCurrency") or "").upper()
        p = it.get("price") if it.get("price") not in (None, "") else it.get("lowPrice")
        try:
            p = float(str(p).replace(",", ""))
        except (TypeError, ValueError):
            continue
        if p > 0 and re.fullmatch(r"[A-Z]{3}", cur):
            return {"price": p, "currency": cur, "availability": _schema_url(it.get("availability"), AVAIL),
                    "validFrom": it.get("validFrom") if _dt(it.get("validFrom"))[0] else None}
    return None


def _listing_meta(v):
    """availability and validFrom from a listing's offer, priced or not (they don't depend on the price)."""
    for it in v if isinstance(v, list) else [v]:
        if isinstance(it, dict):
            return _schema_url(it.get("availability"), AVAIL), (it.get("validFrom") if _dt(it.get("validFrom"))[0] else None)
    return None, None


def _num(p):
    return str(int(p)) if float(p).is_integer() else f"{p:.2f}"


def own_price(s):
    """The page's own price line as (price, currency), or None. Approximate ("about $40 with fees") is left out."""
    s = (s or "").strip()
    if re.fullmatch(r"(?i)free(?: entry| admission)?", s):
        return 0.0, "MXN"
    m = re.fullmatch(r"(?:from )?\$([\d,]+(?:\.\d\d)?)(?:-\$[\d,]+(?:\.\d\d)?)? (MXN|USD)(?: per person)?", s)
    if m:  # "from $700" and "$1,081-$1,297": the lowest ticket is a real offer at that price
        return float(m.group(1).replace(",", "")), m.group(2)
    return None


# ---------------------------------------------------------------- the end time the raw lanes read

def _raw():
    global _raw_index
    if _raw_index is None:
        _raw_index = {}
        for f in sorted(os.listdir(RAW)) if os.path.isdir(RAW) else []:
            if not f.endswith(".json"):
                continue
            try:
                rows = json.load(open(os.path.join(RAW, f), encoding="utf-8")).get("events", [])
            except Exception:
                continue
            for r in rows:
                if r.get("end_time") and r.get("start_time") and r.get("url"):
                    _raw_index.setdefault((r["url"], r["date"], r["start_time"]), []).append((r.get("title"), r["end_time"]))
    return _raw_index


def _end_from_raw(e):
    if not e.get("start_time"):
        return None
    mine = _words(e.get("title"))
    for u in e.get("sources") or []:
        # A venue's schedule page holds many rows, and a lane re-read after the merge can put a different act in
        # the same slot, so the row must also share a word with our title before its end time is ours.
        ends = [end for t, end in _raw().get((u, e["date"], e["start_time"]), []) if mine & _words(t)]
        end = ends[0] if len(set(ends)) == 1 else None
        if end and re.fullmatch(r"\d\d:\d\d", end):
            start = datetime.fromisoformat(e["date"] + "T" + e["start_time"]).replace(tzinfo=PV)
            stop = datetime.fromisoformat(e["date"] + "T" + end).replace(tzinfo=PV)
            if stop <= start:
                stop += timedelta(days=1)  # "10pm to 2am"
            if stop - start <= timedelta(hours=16):
                return stop
    return None


_flyer_cache = None


def _flyers():
    """images.py's cache: listing URL -> the flyer it found ("og") and our thumbnail of it."""
    global _flyer_cache
    if _flyer_cache is None:
        f = os.path.join(HERE, "data", "event_images.json")
        _flyer_cache = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
    return _flyer_cache


def _iso(d):
    return d.isoformat(timespec="minutes") if d.second == 0 else d.isoformat(timespec="seconds")


# ---------------------------------------------------------------- the properties

def extra(e, site_url, cache=None, performers=None):
    """offers, image, performer, endDate, organizer and eventStatus for one week row, from real data only.

    performers: the hand-checked names a pick carries ("performer" in data/picks/<monday>.json), read off the
    listing by whoever wrote the pitch; they win over the listing's markup.
    """
    cache = load_cache() if cache is None else cache
    hits = matched(e, cache)
    start = datetime.fromisoformat(e["date"] + ("T" + e["start_time"] if e.get("start_time") else "")).replace(tzinfo=PV)
    o = {}
    first = lambda k: next((x[k] for _, x in hits if x.get(k)), None)

    # endDate: the raw lane's end time for this listing, else the listing's own markup (same day or the night after)
    end = _end_from_raw(e)
    if not end:
        for _, x in hits:
            d, has_t = _dt(x.get("endDate"))
            if d and has_t and e.get("start_time") and start < d <= start + timedelta(hours=16):
                end = d
                break
    if end:
        o["endDate"] = _iso(end)

    st = next((s for s in (_schema_url(x.get("eventStatus"), STATUS) for _, x in hits) if s), None)
    o["eventStatus"] = st or "https://schema.org/EventScheduled"  # Google's own default when the field is absent

    for key in ("organizer", "performer"):
        for _, x in hits:
            p = _party(x.get(key))
            if p:
                o[key] = p[0] if len(p) == 1 else p
                break
    hand = _party([{"@type": "PerformingGroup" if " & " in n else "Person", "name": n}  # "Big Molly & Tessa" is one act
                   for n in performers or [] if isinstance(n, str)])
    if hand:
        o["performer"] = hand[0] if len(hand) == 1 else hand

    # offers: our own price line first (it is what the page shows), else a priced offer from the listing's markup
    url = e.get("url") or e["sources"][0]
    mine = own_price(e.get("price"))
    theirs = next((y for y in (_listing_offer(x.get("offers")) for _, x in hits) if y), None)
    meta = next(((a, v) for a, v in (_listing_meta(x.get("offers")) for _, x in hits) if a or v), (None, None))
    if mine:
        offer = {"@type": "Offer", "price": _num(mine[0]), "priceCurrency": mine[1], "url": url}
    elif theirs:
        offer = {"@type": "Offer", "price": _num(theirs["price"]), "priceCurrency": theirs["currency"], "url": url}
        meta = (theirs["availability"] or meta[0], theirs["validFrom"] or meta[1])
    else:
        offer = None
    if offer:
        if meta[0]:
            offer["availability"] = meta[0]
        if meta[1]:
            offer["validFrom"] = meta[1]
        o["offers"] = offer

    # image: the flyer images.py found (full size, then our thumbnail of it), then the listing's own image
    imgs = []
    if e.get("img"):
        og = (_flyers().get(e.get("img_src") or "") or {}).get("og")
        if og:
            imgs.append(og)
        imgs.append(site_url + e["img"])
    for _, x in hits:
        imgs += _images(x.get("image"))
    imgs = list(dict.fromkeys(imgs))[:3]
    if imgs:
        o["image"] = imgs if len(imgs) > 1 else imgs[0]
    return o


def extra_guide(ev, cache=None):
    """offers, image and performer for a guide's hand-listed event, from its listing page's markup (cache only)."""
    cache = load_cache() if cache is None else cache
    d, has_t = _dt(ev.get("start"))
    if not d:
        return {}
    row = {"date": d.date().isoformat(), "start_time": d.strftime("%H:%M") if has_t else "", "title": ev.get("name"),
           "sources": [ev.get("url") or ""]}
    hits = matched(row, cache)
    o = {}
    for _, x in hits:
        p = _party(x.get("performer"))
        if p:
            o["performer"] = p[0] if len(p) == 1 else p
            break
    theirs = next((y for y in (_listing_offer(x.get("offers")) for _, x in hits) if y), None)
    if theirs:
        o["offers"] = {"@type": "Offer", "price": _num(theirs["price"]), "priceCurrency": theirs["currency"], "url": ev["url"]}
        if theirs["availability"]:
            o["offers"]["availability"] = theirs["availability"]
        if theirs["validFrom"]:
            o["offers"]["validFrom"] = theirs["validFrom"]
    imgs = list(dict.fromkeys(i for _, x in hits for i in _images(x.get("image"))))[:3]
    if imgs:
        o["image"] = imgs if len(imgs) > 1 else imgs[0]
    return o


def guide_urls():
    out = []
    d = os.path.join(HERE, "data", "guides")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith(".json"):
            out += [ev.get("url") or "" for ev in json.load(open(os.path.join(d, f), encoding="utf-8")).get("events", [])]
    return out


if __name__ == "__main__":
    # coverage for this week's schema events: python event_ld.py
    import sys
    sys.path.insert(0, HERE)
    W = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
    import picks as PK
    P = PK.load() or {}
    top = {p["id"] for rows in (P.get("days") or {}).values() for p in rows}
    rows = [e for e in W if e["id"] in top]
    print(harvest([u for e in rows for u in e["sources"]] + guide_urls()))
    c = load_cache()
    for e in rows:
        x = extra(e, "https://pvgays.com/", c)
        print(e["date"], e["title"][:40].ljust(40), " ".join(k for k in ("offers", "image", "performer", "endDate", "organizer") if k in x))
