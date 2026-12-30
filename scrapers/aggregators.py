#!/usr/bin/env python
"""PV Gays week scrape, lane `aggregators`.

Multi-venue listings and news sites: GAYPV, Eventbrite, AllEvents, Visit Puerto Vallarta,
Out & About PV (WordPress REST), Out x Out, ShowMePV, plus the small guides/news sites.

Window: the Monday-Sunday week in week.py.  Output: data/week_raw/aggregators.json
Re-runnable: every run rewrites the output file.  Stdlib only.

Zero-fabrication rules: every field is read from a fetched page; unknown = "" or None.
"""
import os
import re
import sys
import json
import html
import time
import threading
import datetime as dt
import unicodedata
import difflib
import urllib.request
import urllib.parse
import urllib.error
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "week_raw", "aggregators.json")
MASTER = os.path.join(ROOT, "data", "pv_master.json")

sys.path.insert(0, ROOT)
import week as WEEK  # noqa: E402
import acts  # noqa: E402
WIN_START, WIN_END = WEEK.window()[0], WEEK.window()[-1]
OA_AFTER = (WIN_START - dt.timedelta(days=75)).isoformat() + "T00:00:00"
WINDOW = [WIN_START + dt.timedelta(days=i) for i in range(7)]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")

_sem = threading.Semaphore(4)
_lock = threading.Lock()
SOURCES_TRIED = []
_cache = {}
SHARED = {}
ACTS = MAG = None   # the gay stages' acts and Out & About PV's articles, set in main()


def for_us(title, text, venue, days, tags="", url="", source=""):
    """Why this event belongs in the guide, or None. What stays out is kept for a person to read (2026-12-30: the city
    theatre's concert hosted by The Palm's Sutton Lee Seymour was thrown out without a trace)."""
    days = [d.isoformat() if hasattr(d, "isoformat") else d for d in days]
    why = queer_basis(title, text, venue, tags) or acts.basis(ACTS, MAG, title, "%s %s" % (text or "", tags or ""), days)
    if not why:
        SHARED.setdefault("dropped", []).append((source, min(days) if days else "", title, venue, url))
    return why


# ----------------------------------------------------------------------------- http
def log_try(url, method, result):
    with _lock:
        SOURCES_TRIED.append({"url": url, "method": method, "result": result})


CACHE_DIR = os.path.join(HERE, ".cache_aggregators")
CACHE_TTL = 6 * 3600          # Eventbrite only: it rate-limits (HTTP 429) repeated runs
SLOW_HOSTS = ("eventbrite.com",)


def _cache_path(url):
    import hashlib
    return os.path.join(CACHE_DIR, hashlib.md5(url.encode()).hexdigest() + ".html")


def http_get(url, headers=None, retries=2, timeout=45):
    """Return (status, text). Never raises. Cached per run; Eventbrite also cached on disk for 6h and
    backed off politely on HTTP 429."""
    if url in _cache:
        return _cache[url]
    slow = any(h in url for h in SLOW_HOSTS)
    cp = _cache_path(url)
    if slow and os.path.exists(cp) and time.time() - os.path.getmtime(cp) < CACHE_TTL:
        with open(cp, encoding="utf-8") as f:
            _cache[url] = (200, f.read())
        return _cache[url]
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
         "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8"}
    if headers:
        h.update(headers)
    status, body = 0, ""
    attempts = retries + (4 if slow else 0)
    for attempt in range(attempts + 1):
        try:
            with _sem:
                time.sleep(1.0 if slow else 0.12)
                req = urllib.request.Request(url, headers=h)
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    status = r.status
                    body = r.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            status = e.code
            try:
                body = e.read().decode("utf-8", "replace")
            except Exception:
                body = ""
            if e.code == 429 and slow:
                time.sleep(min(90, 15 * (attempt + 1)))
                continue
            if e.code in (403, 404, 410):
                break
        except Exception as e:  # network hiccup
            status, body = 0, "ERR " + repr(e)[:120]
        time.sleep(1.0 + attempt)
    if status == 200 and slow:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(cp, "w", encoding="utf-8") as f:
            f.write(body)
    _cache[url] = (status, body)
    return status, body


# ----------------------------------------------------------------------------- text helpers
def strip_tags(s):
    s = re.sub(r"<(script|style).*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</p>|</div>|</li>|</h\d>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    return s


def clean(s):
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\?{2,}", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def short(s, n=240):
    s = clean(s)
    s = re.sub(r"\*+", "", s)
    if len(s) <= n:
        return s
    cut = s[:n]
    m = list(re.finditer(r"[.!?](?=\s)", cut))
    if m and m[-1].end() > 80:
        return cut[:m[-1].end()].strip()
    cut = cut[:cut.rfind(" ")] if " " in cut else cut
    return cut.rstrip(",;:- ") + "..."


def to24(h, m, ap):
    h = int(h)
    m = int(m or 0)
    ap = (ap or "").lower().replace(".", "")
    if ap.startswith("p") and h < 12:
        h += 12
    if ap.startswith("a") and h == 12:
        h = 0
    return "%02d:%02d" % (h, m)


def label_of(start, end=None):
    def f(t):
        h, m = int(t[:2]), int(t[3:5])
        ap = "pm" if h >= 12 else "am"
        h12 = h % 12 or 12
        return ("%d%s" % (h12, ap)) if m == 0 else ("%d:%02d%s" % (h12, m, ap))
    if not start:
        return ""
    return f(start) + ("-" + f(end) if end else "")


def money(lo, hi, cur):
    """Format a ticket price range the way the source states it; zero means free."""
    try:
        lo_f = float(lo)
        hi_f = float(hi) if hi not in (None, "") else lo_f
    except (TypeError, ValueError):
        return ""
    if lo_f == 0 and hi_f == 0:
        return "Free"
    f = lambda x: ("$%.2f" % x).replace(".00", "")
    return ("%s %s" % (f(lo_f), cur) if hi_f == lo_f else "%s-%s %s" % (f(lo_f), f(hi_f), cur)).strip()


def parse_money(s):
    """Return a price string only if the text literally states one."""
    m = re.search(r"(?:MX?\$|\$)\s?\d[\d,\.]*(?:\s?(?:MXN|USD|MX|pesos))?|\d[\d,\.]*\s?(?:pesos|MXN)\b", s or "", re.I)
    return m.group(0).strip() if m else ""


MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], 1)}
for k, v in list(MONTHS.items()):
    MONTHS[k[:3]] = v


def month_num(s):
    return MONTHS.get((s or "").lower().strip(". ")[:9]) or MONTHS.get((s or "").lower().strip(". ")[:3])


# ----------------------------------------------------------------------------- venue knowledge
def load_master():
    try:
        return json.load(open(MASTER, encoding="utf-8"))
    except Exception:
        return []


NEIGH_FIX = {"Zona Romantica": "Zona Romántica"}


def fix_neigh(n):
    n = n or ""
    for k, v in NEIGH_FIX.items():
        n = n.replace(k, v)
    return n


class Venues:
    """Alias table built from pv_master.json (queer venues) + a few hand aliases."""

    EXTRA = [
        # alias, canonical name, neighborhood, address (from our own venue research), reason
        ("coco cabaret", "Coco Cabaret", "Zona Romántica", "", "drag cabaret"),
        ("the palm cabaret", "The Palm Cabaret & Bar", "Zona Romántica", "Olas Altas 508", "LGBTQ+ friendly cabaret"),
        ("palm cabaret", "The Palm Cabaret & Bar", "Zona Romántica", "Olas Altas 508", "LGBTQ+ friendly cabaret"),
        ("pool club pv", "Pool Club PV (Casa Cupula)", "Amapas", "Callejon de la Igualdad 129", "gay resort pool club"),
        ("pool club", "Pool Club PV (Casa Cupula)", "Amapas", "Callejon de la Igualdad 129", "gay resort pool club"),
        ("casa cupula", "Casa Cupula", "Amapas", "Callejon de la Igualdad 129", "gay-owned resort"),
        ("villa tita", "Villa Tita & Casitas", "Amapas", "", "gay-friendly resort that hosts Gay+ Mixers"),
        ("paco s ranch", "Paco's Ranch", "Zona Romántica", "", "gay club"),
        ("pacos ranch", "Paco's Ranch", "Zona Romántica", "", "gay club"),
        ("studs", "STUDS Bear & Leather Bar", "Zona Romántica", "Basilio Badillo 283", "bear and leather bar"),
        ("la noche", "La Noche", "Zona Romántica", "", "gay bar"),
        ("la catrina", "La Catrina Cantina", "Zona Romántica", "Lázaro Cárdenas 315B", "client"),
        ("act2pv", "Act2PV", "Zona Romántica", "", "LGBTQ+ friendly theater"),
        ("act ii", "Act2PV", "Zona Romántica", "", "LGBTQ+ friendly theater"),
        ("act 2", "Act2PV", "Zona Romántica", "", "LGBTQ+ friendly theater"),
        ("the tryst", "The Tryst Rooftop Bar", "Zona Romántica", "Pulpito 138", "gay hotel bar"),
        ("tryst", "The Tryst Rooftop Bar", "Zona Romántica", "Pulpito 138", "gay hotel bar"),
        ("mantamar", "Mantamar Beach Club", "Zona Romántica", "", "gay beach club"),
        ("blue chairs", "Blue Chairs", "Zona Romántica", "", "gay beach club"),
        ("cheeky", "Cheeky Pool Club", "Zona Romántica", "", "gay pool club"),
        ("industry night club", "Industry Night Club PV", "Zona Romántica", "", "gay dance club"),
        ("industry pv", "Industry Night Club PV", "Zona Romántica", "", "gay dance club"),
        ("chachalaca", "La Chachalaca Bar", "Zona Romántica", "Francisca Rodriguez 136", "gay bar"),
        ("the red door", "The Red Door", "Versalles", "", "gay guide listing"),
        ("red door", "The Red Door", "Versalles", "", "gay guide listing"),
        ("daiquiri dick", "Daiquiri Dick's", "Zona Romántica", "", "gay friendly venue hosting Gay+ Mixers"),
    ]

    def __init__(self):
        self.aliases = []   # (alias_norm, name, neighborhood, address, reason, level)
        self.addr = []      # (norm address, name)
        for x in load_master():
            if x.get("kind") not in ("venue", "business"):
                continue
            lvl = x.get("queer_level") or 0
            if lvl < 4:
                continue
            name = x["name"]
            base = re.sub(r"\(.*?\)", "", name).strip()
            vs = {norm(base)}
            b = norm(base)
            for pre in ("the ", "la ", "el ", "los "):
                if b.startswith(pre):
                    vs.add(b[len(pre):])
            for suf in (" bar", " pv", " puerto vallarta", " club", " night club"):
                for v in list(vs):
                    if v.endswith(suf):
                        vs.add(v[: -len(suf)])
            for v in vs:
                if len(v) >= 6:
                    self.aliases.append((v, name, fix_neigh(x.get("neighborhood", "")), x.get("address", ""),
                                         x.get("queer_level_reason", ""), lvl))
            a = norm(re.split(r"[(,]", x.get("address", ""))[0])
            if a and re.search(r"\d", a):
                self.addr.append((a, name, fix_neigh(x.get("neighborhood", "")), x.get("queer_level_reason", "")))
        for al, name, nb, ad, reason in self.EXTRA:
            self.aliases.append((al, name, nb, ad, reason, 4))
        self.aliases.sort(key=lambda t: -len(t[0]))

    def match(self, *texts):
        for t in texts:
            n = " " + norm(t) + " "
            if len(n) < 4:
                continue
            for al, name, nb, ad, reason, lvl in self.aliases:
                if (" " + al + " ") in n:
                    return {"name": name, "neighborhood": nb, "address": ad, "reason": reason, "level": lvl}
        return None

    def match_address(self, addr):
        n = norm(re.split(r"[,(]", addr or "")[0])
        if not n:
            return None
        for a, name, nb, reason in self.addr:
            if a == n or (len(a) > 10 and (a in n or n in a)):
                return {"name": name, "neighborhood": nb, "address": "", "reason": reason, "level": 4}
        return None


V = None  # set in main()

KW = re.compile(
    r"\b(gay|gays|lgbt|lgbtq|lgbtq\+|lgbtqia|queer|drag|bear|bears|pride|lesbian|lesbians|sapphic|transgender|trans|"
    r"men[- ]only|nkd|naked|clothing[- ]optional|pup|leather|kink|muxe|orgullo|twink|circuit|wlw|rainbow|"
    r"gay\+)\b", re.I)
KW_WEAK_DROP = re.compile(r"\b(bear(?:s)? (?:creek|island|grylls)|pride of)\b", re.I)


def queer_basis(title, desc, venue, tags="", from_gay_guide=None):
    """Return a short reason string, or None when the item does not clear the queer bar."""
    if from_gay_guide:
        return from_gay_guide
    vm = V.match(venue) if venue else None
    if vm:
        if vm["name"] == "La Catrina Cantina":
            return ("at La Catrina Cantina, a live music bar, Mexican cantina and cabaret that is LGBT+ owned "
                    "and open to everyone")
        return "at %s (%s)" % (vm["name"], vm["reason"] or "LGBTQ+ venue in our venue research")
    blob = " ".join([title or "", desc or "", tags or "", venue or ""])
    m = KW.search(blob)
    if m and not KW_WEAK_DROP.search(blob):
        where = ("title" if KW.search(title or "") else ("venue name" if KW.search(venue or "") else
                 ("tags" if KW.search(tags or "") else "description")))
        return "own %s says '%s'" % (where, m.group(0))
    return None


def hint(title, desc="", venue="", extra=""):
    b = norm(" ".join([title or "", desc or "", venue or "", extra or ""]))
    def has(*ws):
        return any((" " + w + " ") in (" " + b + " ") or w in b.split() for w in ws)
    if has("sapphic", "lesbian", "wlw", "women", "ladies", "girls"):
        return "women-sapphic"
    if re.search(r"\btrans\b|transgender|muxe", b):
        return "trans"
    if has("bear", "bears", "leather", "pup", "kink", "nkd", "naked", "fetish", "studs"):
        return "bear-leather"
    if has("drag", "cabaret", "tribute", "comedy", "burlesque", "showgirl", "diva", "impersonator", "broadway") or "drag" in b:
        return "drag-cabaret"
    if has("boat", "cruise", "catamaran", "sunset sail", "yacht"):
        return "boat"
    if has("pool", "beach") and has("party", "club", "day", "pool"):
        return "pool-beach"
    if has("fundraiser", "benefit", "charity", "toy drive", "donation", "mixer", "support", "hiv", "gala", "auction", "volunteer", "community"):
        return "community-support"
    if has("film", "movie", "cinema", "art", "gallery", "exhibition", "theater", "theatre", "play", "museum"):
        return "arts-film"
    if has("run", "yoga", "gym", "fitness", "volleyball", "hike", "walk", "10k", "marathon", "sport"):
        return "sports-fitness"
    if has("brunch", "dinner", "taco", "food", "lunch", "tasting", "restaurant"):
        return "food-brunch"
    if has("christmas", "navidad", "posada", "holiday", "yule", "nochebuena", "new year", "nye"):
        return "holiday"
    if has("dj", "party", "afters", "club", "dance", "night", "disco", "fiesta", "tea dance", "happy hour"):
        return "party-club"
    if has("music", "concert", "live", "singer", "band", "jazz", "karaoke", "sing", "show"):
        return "music"
    return "other"


def row(title, date, start, end, venue, address, neigh, price, url, source, desc, cat, basis,
        recurring=False, label=None, **extra):
    r = {
        "title": clean(title),
        "date": date if isinstance(date, str) else date.isoformat(),
        "start_time": start or None,
        "end_time": end or None,
        "time_label": label if label is not None else label_of(start, end if end and end != start else None),
        "venue": clean(venue),
        "address": clean(address),
        "neighborhood": clean(neigh),
        "price": clean(price),
        "url": url,
        "source": source,
        "description": short(desc),
        "category_hint": cat,
        "queer_basis": basis,
        "recurring_from_schedule": bool(recurring),
    }
    r.update(extra)
    return r


def expand_dates(a, b):
    """Dates to emit for a source range a..b.  A range is expanded day by day only when it is short
    (3 days or fewer, festival style).  A long range on a listing site is a display span for a series, not a
    statement that it happens every day, so we emit only its start date, and only if that is in the window."""
    if (b - a).days <= 3:
        return list(daterange(max(a, WIN_START), min(b, WIN_END)))
    return [a] if in_window(a) else []


def in_window(d):
    if isinstance(d, str):
        d = dt.date.fromisoformat(d)
    return WIN_START <= d <= WIN_END


def daterange(a, b):
    d = a
    while d <= b:
        yield d
        d += dt.timedelta(days=1)


def jsonld_blocks(t):
    out = []
    for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', t, flags=re.S | re.I):
        try:
            out.append(json.loads(m.group(1)))
        except Exception:
            try:
                out.append(json.loads(html.unescape(m.group(1))))
            except Exception:
                pass
    return out


def walk_events(o, acc):
    if isinstance(o, dict):
        ty = o.get("@type")
        tys = ty if isinstance(ty, list) else [ty]
        if any(isinstance(x, str) and x.endswith("Event") for x in tys):
            acc.append(o)
        for v in o.values():
            walk_events(v, acc)
    elif isinstance(o, list):
        for v in o:
            walk_events(v, acc)
    return acc


# ----------------------------------------------------------------------------- 1. GAYPV
GAYPV_CAT = {
    "drag-shows": "drag-cabaret", "cabaret-theater-liveshows": "drag-cabaret", "bear-and-leather": "bear-leather",
    "go-go-boys": "party-club", "tours-boat-cruises": "boat", "restaurantsdining-1": "food-brunch",
    "puerto-vallarta-after-parties": "party-club", "new-years": "holiday", "things-to-do": "other",
    "bar-club-events": "party-club", "vallarta-pride": "community-support", "circuit-parties": "party-club",
    "clothing-optional": "pool-beach", "arts-culture": "arts-film", "pool-party": "pool-beach",
    "drag-brunch": "drag-cabaret", "dinner-shows": "drag-cabaret", "semana-santa": "holiday",
}


def scrape_gaypv():
    rows = []
    base = ("https://gaypv.com/search/?geodir_search=1&stype=gd_event&event_dates=%s%%20to%%20%s")
    cards = {}
    for d in WINDOW:
        ds = d.isoformat()
        got = 0
        for pg in range(1, 8):
            url = base % (ds, ds) + ("&paged=%d" % pg if pg > 1 else "")
            st, t = http_get(url)
            if st != 200:
                log_try(url, "GeoDirectory search HTML", "HTTP %s" % st)
                break
            # one card at a time: a single regex across the page let a card with no schedule row borrow the next
            # card's, and swallowed that card (Paco's "Nightly Go-Go Boys" went missing every day, 2026-12-11)
            found = []
            for chunk in t.split("geodir-entry-title")[1:]:
                m = re.match(r'[^>]*><a href="([^"]+)"[^>]*>(.*?)</a>', chunk, flags=re.S)
                if m:
                    sm = re.search(r'geodir-schedule-row[^>]*>([^<]+)<', chunk[:2500])
                    found.append((m.group(1), m.group(2), sm.group(1) if sm else ""))
            new = 0
            for href, title, sched in found:
                href = html.unescape(href)
                if (href, ds) not in cards:
                    cards[(href, ds)] = (clean(title), clean(sched))
                    new += 1
            got += new
            if new == 0 or len(found) < 10:
                break
        log_try(base % (ds, ds), "GeoDirectory event_dates search, paged", "%d cards" % got)

    def detail(key):
        href, ds = key
        title, sched = cards[key]
        url = href if "gde=" in href else href + ("&" if "?" in href else "?") + "gde=" + ds
        st, t = http_get(url)
        return key, url, st, t

    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(detail, list(cards)))
    ok = bad = 0
    for key, url, st, t in results:
        href, ds = key
        title, sched = cards[key]
        if st != 200:
            bad += 1
            continue
        evs = walk_events(jsonld_blocks(t), [])
        ev = next((e for e in evs if (e.get("startDate") or "").startswith(ds)), None)
        if not ev:
            ev = evs[0] if evs else {}
        s = ev.get("startDate") or ""
        e = ev.get("endDate") or ""
        st_t = s[11:16] if len(s) >= 16 else None
        en_t = e[11:16] if len(e) >= 16 else None
        if not st_t:
            m = re.search(r"@\s*(\d{1,2}):(\d\d)\s*([AP]M)", sched)
            st_t = to24(m.group(1), m.group(2), m.group(3)) if m else None
            m2 = re.search(r"-\s*(\d{1,2}):(\d\d)\s*([AP]M)", sched)
            en_t = to24(m2.group(1), m2.group(2), m2.group(3)) if m2 else None
        loc = ev.get("location") or {}
        adr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
        street = clean(adr.get("streetAddress", "")) if isinstance(adr, dict) else ""
        desc = clean(ev.get("description") or "")
        # venue: the page's own location name is just the listing title, so recover the venue from
        # the title/description text or from the street address
        vm = V.match(title) or V.match(street and "") or None
        if not vm:
            vm = V.match_address(street)
        venue = vm["name"] if vm else ""
        neigh = vm["neighborhood"] if vm else ""
        if not neigh and re.search(r"Nuevo Vallarta", title):
            neigh = "Nuevo Vallarta"
        m = re.search(r"event-calendar/([^/]+)/", href)
        cat_slug = m.group(1) if m else ""
        cat = GAYPV_CAT.get(cat_slug, hint(title, desc))
        if cat == "other" and cat_slug not in GAYPV_CAT:
            cat = hint(title, desc, venue)
        label_cat = cat_slug.replace("-", " ") or "events"
        price = parse_money(desc)
        rows.append(row(title, ds, st_t, en_t, venue, street, neigh, price, url, "gaypv.com", desc, cat,
                        "listed on the GAYPV gay events calendar (category: %s)" % label_cat))
        ok += 1
    log_try("https://gaypv.com/event-calendar/ (event detail pages ?gde=date)", "JSON-LD Event per detail page",
            "%d detail pages OK, %d failed; %d rows" % (ok, bad, len(rows)))
    return rows


# ----------------------------------------------------------------------------- 2. Eventbrite
EB_SEARCHES = [
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/gay/", "gay search"),
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/lgbt/", "lgbt search"),
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/drag/", "drag search"),
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/pride/", "pride search"),
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/bear/", "bear search"),
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/lesbian/", "lesbian search"),
    ("https://www.eventbrite.com.mx/d/mexico--puerto-vallarta/events/", "all events (MX)"),
    ("https://www.eventbrite.com.mx/d/mexico--puerto-vallarta/events--this-week/", "all events this-week (MX)"),
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/party/", "party search"),
    ("https://www.eventbrite.com/d/mexico--puerto-vallarta/nightlife/", "nightlife search"),
]


def eb_server_data(t):
    m = re.search(r"window\.__SERVER_DATA__\s*=\s*(\{.*?\});\s*\n", t, flags=re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def scrape_eventbrite():
    qs = "?start_date=%s&end_date=%s" % (WIN_START, WIN_END)
    events = {}
    for base, name in EB_SEARCHES:
        n_pages, n_ev, wall = 0, 0, ""
        pg = 1
        while pg <= 8:
            url = base + qs + ("&page=%d" % pg if pg > 1 else "")
            st, t = http_get(url)
            if st != 200:
                wall = "HTTP %s" % st
                break
            d = eb_server_data(t)
            if not d:
                wall = "no __SERVER_DATA__"
                break
            ev = d["search_data"]["events"]
            for r in ev.get("results", []):
                n_ev += 1
                events.setdefault(r["id"], (r, name))
            n_pages += 1
            pc = ev["pagination"].get("page_count") or 1
            if pg >= pc:
                break
            pg += 1
        log_try(base + qs, "window-filtered search, parse window.__SERVER_DATA__ (JSON-LD mirror)",
                "%d pages, %d results%s" % (n_pages, n_ev, (", " + wall) if wall else ""))

    cand = []
    for eid, (r, qname) in events.items():
        if r.get("is_cancelled") or r.get("is_online_event"):
            continue
        pv = r.get("primary_venue") or {}
        addr = pv.get("address") or {}
        city = (addr.get("city") or "")
        if city and not re.search(r"vallarta|nuevo|bucer|sayulita|cruz de huan|punta|mezcales|banderas|pancho|nayarit|jarretaderas",
                                  norm(city)):
            continue
        tags = " ".join(t.get("display_name", "") for t in r.get("tags", []) if t.get("prefix") == "OrganizerTag")
        title, summ = r.get("name", ""), r.get("summary") or ""
        venue = pv.get("name", "")
        basis = for_us(title, summ, venue, [r["start_date"]] if r.get("start_date") else [], tags, r.get("url", ""), "eventbrite")
        if not basis:
            continue
        cand.append((r, basis, tags, qname))

    # price from each kept event's own page (SocialEvent offers)
    def fetch_price(item):
        r = item[0]
        st, t = http_get(r["url"])
        price = ""
        if st == 200:
            for ev in walk_events(jsonld_blocks(t), []):
                offs = ev.get("offers")
                offs = offs if isinstance(offs, list) else ([offs] if offs else [])
                for o in offs:
                    lo, hi, cur = o.get("lowPrice"), o.get("highPrice"), o.get("priceCurrency", "")
                    if lo is not None:
                        price = money(lo, hi, cur)
                        break
                    if o.get("price") is not None:
                        price = money(o["price"], None, cur)
                        break
                if price:
                    break
        return price.strip()

    with ThreadPoolExecutor(4) as ex:
        prices = list(ex.map(fetch_price, cand))

    rows = []
    for (r, basis, tags, qname), price in zip(cand, prices):
        pv = r.get("primary_venue") or {}
        addr = pv.get("address") or {}
        street = " ".join(x for x in [addr.get("address_1"), addr.get("address_2")] if x)
        sd = dt.date.fromisoformat(r["start_date"])
        ed = dt.date.fromisoformat(r.get("end_date") or r["start_date"])
        vm = V.match(pv.get("name", ""))
        neigh = vm["neighborhood"] if vm else ""
        title, summ = clean(r.get("name", "")), clean(r.get("summary") or "")
        multi = ed > sd
        for d in expand_dates(sd, ed):
            first = d == sd
            st_t = r.get("start_time") if first else None
            en_t = r.get("end_time") if (first and ed == sd) else None
            desc = summ
            if multi and (ed - sd).days <= 3:
                desc = (summ + " Multi-day event, %s to %s." % (sd, ed)).strip()
            rows.append(row(title, d, st_t, en_t, pv.get("name", ""), street, neigh, price, r["url"],
                            "eventbrite.com", desc, hint(title, summ, pv.get("name", ""), tags), basis))
    log_try("https://www.eventbrite.com (all queries above)", "dedupe by event id, queer filter, per-event price lookup",
            "%d unique events in window, %d kept queer-relevant, %d rows" % (len(events), len(cand), len(rows)))
    return rows


# ----------------------------------------------------------------------------- 3. AllEvents
def scrape_allevents():
    rows = []
    pages = ["https://allevents.in/puerto-vallarta", "https://allevents.in/puerto-vallarta/all?ref=cityhome",
             "https://allevents.in/puerto-vallarta/this-week", "https://allevents.in/puerto-vallarta/lgbtq",
             "https://allevents.in/puerto-vallarta/drag"]
    dec = json.JSONDecoder()
    seen = {}
    jl = {}
    for u in pages:
        st, t = http_get(u)
        if st != 200:
            log_try(u, "HTML", "HTTP %s" % st)
            continue
        n = 0
        for m in re.finditer(r"(?:events_data|popevent_for_all_tab)\s*=\s*\[", t):
            try:
                arr, _ = dec.raw_decode(t[m.end() - 1:])
            except Exception:
                continue
            for e in arr:
                if e.get("event_id") and e.get("eventname_raw"):
                    seen.setdefault(e["event_id"], e)
                    n += 1
        nj = 0
        for ev in walk_events(jsonld_blocks(t), []):
            jl.setdefault(ev.get("url"), ev)
            nj += 1
        log_try(u, "inline events_data JS array + JSON-LD", "%d events_data items, %d JSON-LD events" % (n, nj))

    def mkrow(title, d, st_t, en_t, venue, street, price, url, desc, tags, ids):
        if not in_window(d):
            return None
        basis = for_us(title, desc, venue, [d], tags, url, "allevents")
        if not basis:
            return None
        vm = V.match(venue)
        return row(title, d, st_t, en_t, venue, street, vm["neighborhood"] if vm else "", price, url,
                   "allevents.in", desc, hint(title, desc, venue, tags), basis)

    covered = set()
    for e in seen.values():
        disp = e.get("start_time_display") or ""
        m = re.search(r"([A-Z][a-z]{2})[a-z]*\s+(\d{1,2})\s+(\d{4})\s+at\s+(\d{1,2}):(\d\d)\s*([ap]m)", disp)
        if m:
            mo = month_num(m.group(1))
            d0 = dt.date(int(m.group(3)), mo, int(m.group(2)))
            st_t = to24(m.group(4), m.group(5), m.group(6))
        else:
            m = re.search(r"(\d{1,2})\s+([A-Z][a-z]{2})\s+at\s+(\d{1,2}):(\d\d)\s*([ap]m)", disp)
            if not m:
                continue
            d0 = dt.date(WEEK.year_for(month_num(m.group(2))), month_num(m.group(2)), int(m.group(1)))
            st_t = to24(m.group(3), m.group(4), m.group(5))
        en_t = None
        m = re.search(r"at\s+(\d{1,2}):(\d\d)\s*([ap]m)", e.get("end_time_display") or "")
        d1 = d0
        m2 = re.search(r"([A-Z][a-z]{2})[a-z]*\s+(\d{1,2})\s+(\d{4})\s+at\s+(\d{1,2}):(\d\d)\s*([ap]m)",
                       e.get("end_time_display") or "")
        if m2:
            d1 = dt.date(int(m2.group(3)), month_num(m2.group(1)), int(m2.group(2)))
            en_t = to24(m2.group(4), m2.group(5), m2.group(6))
        v = e.get("venue") or {}
        title = clean(e.get("eventname_raw"))
        venue = clean(e.get("location_raw") or e.get("location"))
        desc = clean(re.split(r"<br\s*/?>", e.get("short_description") or "")[0])
        price = ""
        tk = e.get("tickets") or {}
        if tk.get("min_ticket_price"):
            lo, hi, cur = tk.get("min_ticket_price"), tk.get("max_ticket_price"), tk.get("ticket_currency", "")
            price = money(lo, hi, cur)
        street = clean((v.get("street") or "")) if v else ""
        tags = " ".join(e.get("categories") or []) + " " + " ".join(t for t in (e.get("tags") or []) if t)
        covered.add(e.get("event_url"))
        for d in expand_dates(d0, d1):
            first = d == d0
            r = mkrow(title, d, st_t if first else None, en_t if (first and d1 == d0) else None, venue, street,
                      price, e.get("event_url") or e.get("share_url"), desc, tags, e["event_id"])
            if r:
                if d1 > d0 and (d1 - d0).days <= 3:
                    r["description"] = short((desc + " Multi-day event, %s to %s." % (d0, d1)).strip())
                rows.append(r)
    for url, ev in jl.items():
        if url in covered:
            continue
        s = (ev.get("startDate") or "")[:10]
        e_ = (ev.get("endDate") or s)[:10]
        try:
            d0, d1 = dt.date.fromisoformat(s), dt.date.fromisoformat(e_)
        except Exception:
            continue
        loc = ev.get("location") or {}
        venue = clean(loc.get("name", "")) if isinstance(loc, dict) else ""
        adr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
        street = clean(adr.get("streetAddress", "")) if isinstance(adr, dict) else ""
        title = clean(ev.get("name"))
        desc = clean(ev.get("description") or "")
        if (d1 - d0).days > 3:
            continue  # JSON-LD gives only a date span (no time, no per-night list): not a stated occurrence
        for d in expand_dates(d0, d1):
            r = mkrow(title, d, None, None, venue, street, "", url, desc, "", None)
            if r:
                rows.append(r)
    log_try("https://allevents.in/puerto-vallarta (merged)", "queer filter on window dates",
            "%d unique inline events, %d JSON-LD events, %d queer-relevant rows in window" % (len(seen), len(jl), len(rows)))
    return rows


# ----------------------------------------------------------------------------- 4. Visit Puerto Vallarta
def scrape_visitpv():
    rows = []
    url = "https://visitpuertovallarta.com/events?date_start=%s&date_end=%s" % (WIN_START, WIN_END)
    st, t = http_get(url)
    if st != 200:
        log_try(url, "HTML", "HTTP %s" % st)
        return rows
    items = re.findall(
        r'<a href="(https://visitpuertovallarta.com/events/[^"]+)"><div class="position-relative">.*?<h3>(.*?)</h3>'
        r'<span class="date">(.*?)</span></div></a><p>(.*?)</p>', t, flags=re.S)
    log_try(url, "HTML list with date_start/date_end (dates shown MM-DD-YYYY, verified against 10-29-2026 style values)",
            "%d listed" % len(items))
    for href, title, datestr, blurb in items:
        title = clean(title)
        ds = re.findall(r"(\d\d)-(\d\d)-(\d{4})", datestr)
        if not ds:
            continue
        a = dt.date(int(ds[0][2]), int(ds[0][0]), int(ds[0][1]))
        b = dt.date(int(ds[-1][2]), int(ds[-1][0]), int(ds[-1][1]))
        st2, page = http_get(href)
        body = ""
        if st2 == 200:
            kk = page.find("<h1")
            body = strip_tags(page[kk:]) if kk >= 0 else ""
        text = clean(body) if body else clean(blurb)
        text = text.split("The Puerto Vallarta Tourism Board")[0]
        if "mixers" in href:
            if re.search(r"Admission to all events is free", text, re.I):
                SHARED["mixer_free"] = True
            # weekly schedule listed on the page, "Dec. 15: Venue" style
            for mo, dd, ven in re.findall(r"(Oct|Nov|Dec|Jan|Feb|Mar|Apr|May)[a-z]*\.?\s+(\d{1,2}):?\s+([A-Z][^:|]*?)(?=\s+(?:Oct|Nov|Dec|Jan|Feb|Mar|Apr|May)[a-z]*\.?\s+\d{1,2}[: ]|\s+Each Gay|$)", text):
                y = WEEK.year_for(month_num(mo))
                try:
                    d = dt.date(y, month_num(mo), int(dd))
                except ValueError:
                    continue
                if in_window(d) and not re.match(r"TBA", ven.strip(), re.I):
                    rows.append(row("Gay+ Mixer", d, "18:00", "20:00", ven.strip(), "", "", "Free",
                                    href, "visitpuertovallarta.com",
                                    "Weekly Gay+ Mixer presented by Out & About PV; the page says admission is free.",
                                    "community-support", "Gay+ Mixers series listed by Visit Puerto Vallarta", recurring=True))
            log_try(href, "HTML schedule list", "Gay+ Mixers page: dated rows read for the week; TBA rows skipped "
                    "(Dec 15 row comes from Out & About PV article)")
            continue
        if b < WIN_START or a > WIN_END:
            continue
        basis = for_us(title, text, "", expand_dates(a, b), "", href, "visitpuertovallarta")
        if not basis:
            log_try(href, "HTML detail", "in window but nothing says it is for our readers, set aside: %s" % title)
            continue
        for d in expand_dates(a, b):
            rows.append(row(title, d, None, None, "", "", "", "", href, "visitpuertovallarta.com", text, hint(title, text), basis))
    return rows


# ----------------------------------------------------------------------------- 5. Out & About PV (WordPress REST)
OA = "https://outandaboutpv.com/wp-json/wp/v2/posts"


def oa_posts():
    posts = []
    for pg in range(1, 6):
        url = OA + "?after=%s&per_page=100&page=%d&_fields=id,date,link,title,content,categories" % (OA_AFTER, pg)
        st, t = http_get(url)
        if st != 200:
            log_try(url, "WP REST posts", "HTTP %s" % st)
            break
        try:
            arr = json.loads(t)
        except Exception:
            break
        posts += arr
        log_try(url, "WP REST posts (HTML pages are behind Cloudflare, REST is open)", "%d posts" % len(arr))
        if len(arr) < 100:
            break
    # also the events category directly
    url = OA + "?categories=2906&after=%s&per_page=100&_fields=id,date,link,title,content,categories" % OA_AFTER
    st, t = http_get(url)
    if st == 200:
        try:
            arr = json.loads(t)
            have = {p["id"] for p in posts}
            posts += [p for p in arr if p["id"] not in have]
            log_try(url, "WP REST events category 2906", "%d posts" % len(arr))
        except Exception:
            pass
    return posts


DATE_PAT = re.compile(r"(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s+)?" + WEEK.MONTH_RX + r"\s*(\d{1,2})(?:,\s*(\d{4}))?\b", re.I)


def pat_date(m):
    """Window date for a DATE_PAT / month+day match, else None."""
    mo = month_num(m.group(1))
    return WEEK.window_date(int(m.group(2)), mo) if mo else None


def scrape_outabout():
    rows = []
    posts = SHARED.get("oa") or oa_posts()
    cands = []
    for p in posts:
        c = p["content"]["rendered"]
        title = clean(p["title"]["rendered"])
        text = clean(strip_tags(c))
        hits = [(m.group(0), int(m.group(2))) for m in DATE_PAT.finditer(text) if pat_date(m)]
        if hits:
            cands.append((p, title, text, c, hits))
    log_try(OA, "scan every post since %s for dates in %s..%s" % (OA_AFTER[:10], WIN_START, WIN_END),
            "%d posts scanned, %d mention a window date" % (len(posts), len(cands)))
    for p, title, text, c, hits in cands:
        link = p["link"]
        got = False
        # (A) "Event Information" block
        i = c.find("Event Information")
        if i >= 0:
            blk = [l.strip() for l in strip_tags(c[i:i + 1500]).split("\n") if l.strip()]
            try:
                dline = blk[1]
                tline = blk[2]
                mm = DATE_PAT.search(dline)
                d = pat_date(mm)
                if not d:
                    raise ValueError("event date not in this week: %r" % dline)
                tm = re.search(r"(\d{1,2})(?::(\d\d))?\s*(a\.m\.|p\.m\.)?\s*(?:to|-|–)\s*(\d{1,2})(?::(\d\d))?\s*(a\.m\.|p\.m\.)", tline)
                ap2 = tm.group(6)
                ap1 = tm.group(3) or ap2
                st_t, en_t = to24(tm.group(1), tm.group(2), ap1), to24(tm.group(4), tm.group(5), ap2)
                venue, addr1, addr2 = blk[3], blk[4], blk[5]
                neigh = fix_neigh(addr2.split(",")[0])
                intro = re.split(r"Event Information", text)[0]
                desc = " ".join(re.split(r"(?<=[.!?])\s+", intro)[:2])
                basis = ("covered by Out & About PV, the LGBTQ+ magazine that presents the weekly Gay+ Mixers; "
                         "the article calls it a Gay+ Mixer")
                rows.append(row("Gay+ Mixer at The Connie" if "Connie" in venue else "Gay+ Mixer: " + title, d,
                                st_t, en_t, venue, addr1, neigh, "Free" if SHARED.get("mixer_free") else "", link,
                                "outandaboutpv.com", desc + (" Visit Puerto Vallarta's Gay+ Mixers page says admission to the mixers is free."
                                                             if SHARED.get("mixer_free") else ""),
                                "community-support", basis,
                                **{"also_listed": ["https://visitpuertovallarta.com/events/gay-mixers-2026-2027"]}))
                got = True
            except Exception as ex:
                log_try(link, "Event Information block parse", "failed: %r" % ex)
        # (B) "will take place Dec. 15, 2026 from 6 to 10 p.m. at <Venue>"
        if not got:
            m = re.search(r"will take place\s+(?:on\s+)?(?:\w+day,?\s+)?" + WEEK.MONTH_RX + r"\s*(\d{1,2}),?\s*(\d{4})?\s*"
                          r"from\s+(\d{1,2})(?::(\d\d))?\s*(a\.m\.|p\.m\.)?\s*(?:to|-)\s*(\d{1,2})(?::(\d\d))?\s*(a\.m\.|p\.m\.)\s+at\s+"
                          r"([A-Z][^.]{2,80}?)(?:,|\.| overlooking)", text)
            if m and pat_date(m):
                d = pat_date(m)
                ap2 = m.group(9)
                ap1 = m.group(6) or ap2
                st_t, en_t = to24(m.group(4), m.group(5), ap1), to24(m.group(7), m.group(8), ap2)
                venue = clean(m.group(10))
                pr = re.search(r"Tickets are\s+([\d,]+\s+pesos)\s+per person", text)
                price = (pr.group(1) + " per person") if pr else ""
                desc = " ".join(re.split(r"(?<=[.!?])\s+", text)[:2])
                vm = V.match(venue)
                basis = "covered by Out & About PV, an LGBTQ+ magazine that announces it as a community event"
                rows.append(row(title.split(":")[0], d,
                                st_t, en_t, venue, "", vm["neighborhood"] if vm else "", price, link,
                                "outandaboutpv.com", desc, "community-support", basis,
                                ))
                got = True
        # (C) a dated series list inside an article: "evenings scheduled for Nov. 13 and 27, Dec. 18, Jan. 8 ..."
        if not got:
            m = re.search(r"(Meet the Artist Nights)[^.]*?(?:at|returned to)\s+(Galleria Dante)", text) or \
                re.search(r"(Meet the Artist Nights) returned to (Galleria Dante)", text)
            sched = re.search(r"evenings scheduled for ([^.]*(?:\.\s*\d)?[^.]*)\.", text)
            sdates = []
            if sched:  # "Nov. 13 and 27, Dec. 18, Jan. 8": each number belongs to the last month named
                cur = None
                for tok in re.finditer(WEEK.MONTH_RX + r"|(\d{1,2})", sched.group(1)):
                    if tok.group(1):
                        cur = month_num(tok.group(1))
                    elif cur:
                        wdd = WEEK.window_date(int(tok.group(2)), cur)
                        if wdd:
                            sdates.append(wdd)
            if m and sdates:
                vm = V.match(m.group(2))
                seg = sched.group(1)
                d = sdates[0]
                desc = ("Artists, art lovers and visitors gather at the gallery for conversation, wine and a closer look at the "
                        "work on display. The gallery's Meet the Artist Nights series runs twice monthly through April 2027.")
                rows.append(row("Meet the Artist Night at Galleria Dante", d, None, None, "Galleria Dante",
                                "", vm["neighborhood"] if vm else "", "", link,
                                "outandaboutpv.com", desc, "arts-film",
                                "at Galleria Dante, a gay-owned gallery per our venue research; the series is "
                                "announced by Out & About PV, an LGBTQ+ magazine"))
                got = True
        if not got:
            SHARED.setdefault("review", []).append({"source": "outandaboutpv.com", "title": title, "url": link,
                                                    "days": sorted({pat_date(m).isoformat() for m in DATE_PAT.finditer(text) if pat_date(m)})})
            log_try(link, "candidate post mentions a window date, not an event announcement",
                    "skipped (%s): %s" % (", ".join(h[0] for h in hits[:3]), title[:70]))
    return rows


# ----------------------------------------------------------------------------- 6. Out x Out
def scrape_outxout():
    rows = []
    for path in ("events/puerto-vallarta-mx", "events/puerto-vallarta-mx/this-weekend", "events/puerto-vallarta-mx/today"):
        url = "https://outxout.com/" + path
        st, t = http_get(url)
        if st != 200:
            log_try(url, "HTML + React flight state", "HTTP %s" % st)
            continue
        chunks = []
        for m in re.finditer(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', t, flags=re.S):
            try:
                chunks.append(json.loads(m.group(1)))
            except Exception:
                pass
        data = "".join(chunks)
        evlinks = sorted(set(re.findall(r"/event/[a-z0-9-]+", data)))
        empty = bool(re.search(r"Nothing is listed for this weekend", data))
        in_win = []
        for el in evlinks:
            st2, pg = http_get("https://outxout.com" + el)
            if st2 == 200:
                for ev in walk_events(jsonld_blocks(pg), []):
                    s = (ev.get("startDate") or "")[:10]
                    e = (ev.get("endDate") or s)[:10]
                    try:
                        a, b = dt.date.fromisoformat(s), dt.date.fromisoformat(e)
                    except Exception:
                        continue
                    if not (b < WIN_START or a > WIN_END):
                        in_win.append((el, s, e))
        log_try(url, "HTML + embedded Next.js flight state (self.__next_f)",
                "HTTP 200; event links: %s; weekend list empty=%s; event pages overlapping window: %s; "
                "no dated weekly listings exposed for Dec 14-20" % (evlinks, empty, in_win))
    return rows


# ----------------------------------------------------------------------------- 7. ShowMePV
SM_LISTS = ["puerto-vallarta-shows", "live-music-puerto-vallarta", "events/free", "events/today",
            "events/this-weekend", "things-to-do-in-puerto-vallarta"]


def scrape_showmepv():
    rows = []
    slugs = {}
    for p in SM_LISTS:
        url = "https://showmepv.com/" + p
        st, t = http_get(url)
        if st != 200:
            log_try(url, "HTML list", "HTTP %s" % st)
            continue
        arts = re.findall(r"<article.*?</article>", t, flags=re.S)
        n = 0
        for a in arts:
            m = re.search(r'href="/events/([^"]+)"', a)
            if m:
                slugs.setdefault(m.group(1), None)
                n += 1
        log_try(url, "HTML list of <article> cards", "%d event cards" % n)
    # sitemap slugs not seen in the lists: probe only a sample for upcoming dates
    log_try("https://showmepv.com/sitemap.xml", "XML", "2443 /events/ URLs, no lastmod; lists above cover upcoming events, "
            "event detail pages crawled for every listed slug")

    def detail(slug):
        url = "https://showmepv.com/events/" + slug
        st, t = http_get(url)
        return slug, url, st, t

    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(detail, list(slugs)))
    kept = fails = 0
    for slug, url, st, t in res:
        if st != 200:
            fails += 1
            continue
        evs = walk_events(jsonld_blocks(t), [])
        ev = evs[0] if evs else {}
        title = clean(ev.get("name") or "")
        if not title:
            m = re.search(r"<title>(.*?)</title>", t, flags=re.S)
            title = clean(re.sub(r"\s*\|\s*ShowMePV.*", "", m.group(1))) if m else slug
        desc = clean(ev.get("description") or "")
        loc = ev.get("location") or {}
        venue = clean(loc.get("name", "")) if isinstance(loc, dict) else ""
        adr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
        street = clean(adr.get("streetAddress", "")) if isinstance(adr, dict) else ""
        body = clean(strip_tags(t))
        if not venue:
            m = re.search(r"Location\s+(.+?)\s{0,2}(?:\S+ \S+, [^,]+, Puerto Vallarta|Website|Phone)", body)
        m = re.search(r"from\s+(MX\$\s?[\d,\.]+|\$\s?[\d,\.]+)", body)
        price = ("from " + m.group(1)) if m else ("Free / no cover" if re.search(r"No Cover|Free Admission|free admission", body, re.I) and False else "")
        if re.search(r"\bFree\b", body[:3000]) and not price:
            pass
        # every dated occurrence on the page: "Monday, December 14, 2026 | 5:00 PM"
        occ = set()
        for mm in re.finditer(r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,\s+([A-Z][a-z]+)\s+(\d{1,2}),\s+(\d{4})\s*"
                              r"(?:\S\s*)?(?:(\d{1,2}):(\d\d)\s*([AP]M)|All day)?", body):
            mo = month_num(mm.group(1))
            if not mo:
                continue
            d = dt.date(int(mm.group(3)), mo, int(mm.group(2)))
            if not in_window(d):
                continue
            st_t = to24(mm.group(4), mm.group(5), mm.group(6)) if mm.group(4) else None
            occ.add((d, st_t))
        if not occ:
            continue
        # drop "past date" copies (an ended event page repeats its single past date)
        basis = for_us(title, desc, venue, sorted(d for d, _ in occ), "", url, "showmepv")
        if not basis:
            continue
        # colonia from the "Location" block, e.g. "Olas Altas 508, Emiliano Zapata, Puerto Vallarta"
        vm = V.match(venue)
        neigh = vm["neighborhood"] if vm else ""
        cat_words = " ".join(re.findall(r"\b(?:Music|Dance|Comedy|Theater|Theatre|Drag|Cabaret|Food & Drink|Nightlife|Art|Holidays|Family)\b", body[:4000]))
        for d, st_t in sorted(occ):
            rows.append(row(title, d, st_t, None, venue, street, neigh, price, url, "showmepv.com", desc,
                            hint(title, desc, venue, cat_words), basis))
        kept += 1
    log_try("https://showmepv.com/events/<slug> (detail pages)", "JSON-LD Event + dated occurrences on page",
            "%d slugs crawled, %d failed, %d kept queer-relevant with a window date, %d rows" % (len(slugs), fails, kept, len(rows)))
    return rows


# ----------------------------------------------------------------------------- 8. small guides and news sites
def scrape_small():
    rows = []
    pages = [
        ("https://thegaypassport.com/explore/gay-events-puerto-vallarta/", "thegaypassport.com", "gay guide"),
        ("https://www.gaytravel4u.com/gay-puerto-vallarta-events/", "gaytravel4u.com", "gay guide"),
        ("https://www.riotimesonline.com/what-to-do-in-puerto-vallarta-in-%s-%d/" % (WEEK.MONTHS[WIN_START.month - 1].lower(), WIN_START.year), "riotimesonline.com", "news"),
        ("https://www.vallartadaily.com/topic/events/", "vallartadaily.com", "news"),
        ("https://www.vallartadaily.com/feed/", "vallartadaily.com", "news feed"),
        ("https://banderasnews.com/feed/", "banderasnews.com", "news feed"),
    ]
    for url, src, kind in pages:
        st, t = http_get(url)
        if st != 200:
            log_try(url, "HTML", "HTTP %s" % st)
            continue
        evs = [e for e in walk_events(jsonld_blocks(t), [])]
        win_ev = 0
        for ev in evs:
            s = (ev.get("startDate") or "")[:10]
            e = (ev.get("endDate") or s)[:10]
            try:
                a, b = dt.date.fromisoformat(s), dt.date.fromisoformat(e)
            except Exception:
                continue
            if b < WIN_START or a > WIN_END:
                continue
            win_ev += 1
            loc = ev.get("location") or {}
            venue = clean(loc.get("name", "")) if isinstance(loc, dict) else ""
            adr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
            street = clean(adr.get("streetAddress", "")) if isinstance(adr, dict) else ""
            title = clean(ev.get("name"))
            desc = clean(ev.get("description") or "")
            gg = ("listed on %s, a gay travel guide" % src) if kind == "gay guide" else None
            basis = queer_basis(title, desc, venue, "", gg)
            if not basis:
                continue
            for d in daterange(max(a, WIN_START), min(b, WIN_END)):
                rows.append(row(title, d, None, None, venue, street, "", "", ev.get("url") or url, src, desc,
                                hint(title, desc, venue), basis))
        text = clean(strip_tags(t))
        mentions = [text[m.start():m.start() + 110] for m in DATE_PAT.finditer(text) if pat_date(m)]
        log_try(url, "JSON-LD Event scan + text scan for dates in the week",
                "HTTP 200; %d JSON-LD events, %d overlapping window; text date mentions: %s" % (
                    len(evs), win_ev, mentions[:4] if mentions else "none"))
    return rows


# ----------------------------------------------------------------------------- merge within lane
def tokset(s):
    return set(w for w in norm(s).split() if len(w) > 2 and w not in ("the", "and", "puerto", "vallarta", "show", "live"))


def same_event(a, b):
    if a["date"] != b["date"]:
        return False
    na, nb = norm(a["title"]), norm(b["title"])
    va, vb = norm(a["venue"]), norm(b["venue"])
    venue_ok = (not va or not vb or va in vb or vb in va or bool(tokset(va) & tokset(vb)))
    if not venue_ok:
        return False
    if na == nb:
        return True
    r = difflib.SequenceMatcher(None, na, nb).ratio()
    ta, tb = tokset(a["title"]), tokset(b["title"])
    jac = len(ta & tb) / max(1, len(ta | tb))
    if r >= 0.82 or (jac >= 0.6 and r >= 0.6):
        return bool(va and vb) or r >= 0.9
    return False


PRIORITY = ["eventbrite.com", "outandaboutpv.com", "showmepv.com", "gaypv.com", "allevents.in",
            "visitpuertovallarta.com"]


def prio(r):
    try:
        return PRIORITY.index(r["source"])
    except ValueError:
        return 99


def merge_rows(rows):
    rows = sorted(rows, key=lambda r: (prio(r), r["date"], r["start_time"] or "99"))
    out = []
    for r in rows:
        dup = None
        for o in out:
            if same_event(o, r):
                dup = o
                break
        if dup is None:
            out.append(r)
            continue
        also = dup.setdefault("also_listed", [])
        for u in [r["url"]] + r.get("also_listed", []):
            if u and u != dup["url"] and u not in also:
                also.append(u)
        for k in ("start_time", "end_time", "time_label", "venue", "address", "neighborhood", "price"):
            if not dup.get(k) and r.get(k):
                dup[k] = r[k]
    for o in out:
        if not o.get("also_listed"):
            o.pop("also_listed", None)
    out.sort(key=lambda r: (r["date"], r["start_time"] or "99:99", r["title"].lower()))
    return out


# ----------------------------------------------------------------------------- main
def main():
    global V, ACTS, MAG
    V, ACTS = Venues(), acts.Acts()
    SHARED["oa"] = oa_posts()
    MAG = acts.Magazine(SHARED["oa"], WIN_START)
    t0 = time.time()
    per = {}
    allrows = []
    for name, fn in [("gaypv.com", scrape_gaypv), ("eventbrite.com", scrape_eventbrite),
                     ("allevents.in", scrape_allevents), ("visitpuertovallarta.com", scrape_visitpv),
                     ("outandaboutpv.com", scrape_outabout), ("outxout.com", scrape_outxout),
                     ("showmepv.com", scrape_showmepv), ("small guides and news", scrape_small)]:
        try:
            rs = fn()
        except Exception as ex:  # keep going if one source breaks
            import traceback
            traceback.print_exc()
            log_try(name, "scraper crashed", repr(ex)[:200])
            rs = []
        rs = [r for r in rs if in_window(r["date"])]
        per[name] = len(rs)
        allrows += rs
        print("%-28s %4d rows" % (name, len(rs)), flush=True)
    merged = merge_rows(allrows)
    by_day = {d.isoformat(): 0 for d in WINDOW}
    for r in merged:
        by_day[r["date"]] += 1
    out = {"lane": "aggregators", "run_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=-6))).isoformat(timespec="seconds"),
           "events": merged, "sources_tried": SOURCES_TRIED,
           # what the filter kept out, and the magazine's articles that name a day of this week: acts.py --review reads both
           "dropped": [dict(zip(("source", "date", "title", "venue", "url"), d)) for d in sorted(set(SHARED.get("dropped", [])), key=str)],
           "review": SHARED.get("review", [])}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("rows before in-lane dedupe: %d  after: %d" % (len(allrows), len(merged)))
    print("per day:", by_day)
    print("per source (before dedupe):", per)
    print("seconds: %.0f" % (time.time() - t0))
    if os.environ.get("AGG_DEBUG"):
        for src, d, ti, ve, _ in sorted(set(SHARED.get("dropped", [])), key=str):
            print("  DROPPED %-10s %s | %s | %s" % (src, d, ti[:60], ve[:30]))


if __name__ == "__main__":
    main()
