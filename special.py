"""How special is each event? One place that answers "does this happen all the time?" (2026-12-25)

The rule: the event of the week and each day's top pick should be a good event that does not happen every week, and
not just another bar night. A weekly show can still be one of the three picks; it only leads when nothing special is on.

What counts as proof, strongest first:
  1. data/special_checks.json: a person read the organizer's page. Each row carries the page it came from.
  2. The theatre's own calendar (runs.py, data/runs.json): every date of every show at the Palm, Coco Cabaret and
     Act2PV, so opening nights, last dates and shows in their second month are facts (2026-12-30: Coco's Bodies had been
     on every Wednesday since November 11 and still led our lists as a short run).
  3. Act2PV's own show list (act2pv.com/shows), which says "SATURDAYS" or "SUNDAYS DEC 27, JAN 3, JAN 10".
  4. The listing's own words: "every Sunday", "nightly", "weekly", "Sundays".
  5. The same show at the same venue in another week: weeks we have already published (data/seen/<monday>.json), this
     week's calendar, and the months ahead (data/ahead.json: the Palm, Coco Cabaret and GayGuide Vallarta calendars).
"New to our list" is not proof of special: Act2PV's ballet gala looked new on December 26 and runs every Saturday.
So an event nobody's season calendar covers is "unproven": ahead of what we know repeats, behind what we know doesn't,
and it never gets a "one night only" tag until someone checks it.

  python special.py                 this week's special and unproven events, by day
  python special.py --save          remember this week's events, so next week can tell what repeats
  python special.py --refresh       re-read Act2PV's list (kept 3 days)
  python special.py --selftest
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import week as WEEK  # noqa: E402

SEEN = os.path.join(HERE, "data", "seen")
ACT2 = os.path.join(HERE, "data", "act2_season.json")
CHECKS = os.path.join(HERE, "data", "special_checks.json")
ORDER = {"special": 6, "limited": 5, "special bar night": 4, "closing": 4, "unproven": 3, "weekly show": 2, "weekly": 1, "weekly bar night": 0}
LABEL = {"special": "one night, opening or closing night, or a festival", "limited": "a short run, a few dates only", "closing": "its last date is within two weeks",
         "special bar night": "a one-off, but a bar night", "unproven": "new to our list, nobody's calendar says if it repeats",
         "weekly show": "runs most weeks", "weekly": "runs most weeks", "weekly bar night": "every week at a bar"}
# Never a headline, however rare: a dinner, a class, a drink deal, a game table.
NOT_A_HEADLINE = {"food", "classes", "fitness", "bar", "games", "tour", "other", "community"}
STAGE = {"drag", "cabaret", "music", "arts"}
SEASON_SOURCES = re.compile(r"thepalmcabaret\.com|coco-cabaret\.com|gayguidevallarta\.com")
STAGE_SOURCES = re.compile(r"thepalmcabaret\.com|coco-cabaret\.com|act2pv")
FESTIVAL = re.compile(r"(?i)\b(festival|grand finale|opening night|closing night|one night only|final show)\b")
# A few days in a row under one name ("STUDS New Year's Week", "Kings Fun Wknd") is a short run, not a weekly night.
MANY_DAYS = re.compile(r"(?i)\b(?:festival|week|weekend|wknd|fin de semana|semana)\b")
# A sign-up call is not a night out (2026-12-30: "Applications for Miss Paco's Ranch XL 2027 are now open" sat on three nights).
CALL = re.compile(r"(?i)\b(?:applications?|auditions?|registrations?|inscripciones|convocatoria)\b[^.!?]{0,60}\b(?:open|abiertas?|deadline)\b|\b(?:casting call|call for (?:artists|vendors|performers))\b")
_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?|lunes|martes|mi[e\u00e9]rcoles|jueves|viernes|s[a\u00e1]bados?|domingos?"
REPEATS = re.compile(r"(?i)\b(?:every|each|cada|todos los|todas las)\s+(?:single\s+)?(?:week|night|day|evening|d[i\u00ed]as?|noches?|%s)\b|\b(?:nightly|weekly|semanal|cada semana)\b|"
                     r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days\b" % _DAY)
MONTHLY = re.compile(r"(?i)\b(?:monthly|once a month|mensual|(?:first|second|third|fourth|last) (?:mon|tues|wednes|thurs|fri|satur|sun)day of (?:the|every|each) month)\b")
# "Starting on January 8th": the organizer's own words for a first night, where no theatre calendar shows one (2026-12-31).
STARTS = re.compile(r"(?i)(?<!doors )\b(?:start(?:s|ing)?|begin(?:s|ning)?|premier(?:es?|ing)|debut(?:s|ing)?|opens?|opening|estreno|a partir|inicia|comienza)\b"
                    r"(?:[\s:,|\u2013-]|\b(?:on|this|the|night|el|del|de|%s)\b)*\b" % _DAY +
                    r"(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b|(\d{1,2})\s+de\s+(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)[a-z]*)")
# A price or a plate is not a night out, whatever category a listing files it under ("$5 Wings", "Free Tequila Shot").
DEAL = re.compile(r"(?i)^\W*(?:\$\d|free\b(?!.*\b(?:show|concert|party)\b)|\d ?x ?\d|\d-for-\d|happy hour)|\b(?:wings|tequila shots?|drink specials?|special treats|open bar)\s*$|^(?!.*\bdrag\b).*\b(?:brunch|dinner|banquet|lunch|breakfast)\b")
RUN = {"one night": "special", "opening night": "special", "last night": "special", "opening week": "limited", "last week": "limited",
       "short run": "limited", "once a month": "limited", "closing soon": "weekly show", "running": "weekly show"}  # a long run is news in its first and last week, not in between
# The same night under two names on two calendars.
ALIAS = [(re.compile(r"\bgo ?gos?\b"), "gogo"), (re.compile(r"\bd[i\u00ed]selo a la drag\b"), "tell it to the drag")]
STOP = set("the a an at in of and with by to for on night nights show shows live de del la el los las y pv puerto vallarta gay "
           "starring star tribute world famous presents featuring".split())
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
DIAS = ["lunes", "martes", "mi\u00e9rcoles", "jueves", "viernes", "s\u00e1bado", "domingo"]
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MON = {m[:3].lower(): i + 1 for i, m in enumerate(WEEK.MONTHS)}


def fold(s):
    s = html.unescape(s or "").lower().replace("\u2019", "").replace("\u2018", "").replace("'", "").replace("&", " ")
    s = re.sub(r"\s+", " ", re.sub(r"[^\w ]+", " ", s)).strip()
    for rx, to in ALIAS:
        s = rx.sub(to, s)
    return s


def venue_name(v):
    """One name per place: Casa Cupula's pool is listed as Pool Club PV, The Pool Club and Pool Club @ Casa Cupula."""
    return "casa cupula" if re.match(r"(?i)(?:the )?pool club\b|casa c[u\u00fa]pula\b", v or "") else v


def key(title, venue):
    venue = venue_name(venue)
    vt = set(fold(venue).split())
    words = frozenset(w for w in fold(title).split() if w not in STOP and w not in vt)
    return words, re.sub(r"^(the|la|el)(?=\w)", "", re.sub(r"[^a-z0-9]", "", fold(venue)))[:7]


def same(a, b):
    """The same show at the same venue, however a source spells it."""
    if a[1] != b[1] or not a[0] or not b[0]:
        return False
    hit, small = len(a[0] & b[0]), min(len(a[0]), len(b[0]))
    return hit / small >= .6 and hit >= min(2, small)


def monday(d):
    x = dt.date.fromisoformat(d)
    return (x - dt.timedelta(days=x.weekday())).isoformat()


# ------------------------------------------------------------------ Act2PV's own list
def parse_act2(page, today):
    t = re.sub(r"<(script|style).*?</\1>", " ", page, flags=re.S)
    lines = [re.sub(r"\s+", " ", x).strip(" ,") for x in html.unescape(re.sub(r"<[^>]+>", "\n", t)).splitlines()]
    lines = [x for x in lines if x]
    out, block = [], []
    for ln in lines:
        if ln.upper() != "GET TICKETS":
            block.append(ln)
            continue
        i = next((n for n, x in reversed(list(enumerate(block))) if x in ("RED ROOM", "MAINSTAGE", "MAESTRO'S PIANO BAR", "MAESTRO\u2019S PIANO BAR")
                  and n + 1 < len(block) and n > 0 and block[n - 1].lower() in DAYS), None)
        if i is not None:
            cat = i  # walk back over "Saturday , NO COVER PIANO BAR ," to the title (the first block also holds the page's menu)
            while cat > 0 and (block[cat - 1].lower() in DAYS or block[cat - 1] == "NO COVER PIANO BAR"):
                cat -= 1
            body = " ".join(block[i + 1:]).lower()
            dates, last = [], None
            for mo, da in re.findall(r"(?:\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+|[,&]\s*)(\d{1,2})(?!\d|:)", body):
                last = MON.get(mo) or last
                if last:
                    y = min((today.year - 1, today.year, today.year + 1), key=lambda y: abs((dt.date(y, last, 1) - today).days))
                    try:
                        dates.append(dt.date(y, last, int(da)).isoformat())
                    except ValueError:
                        pass
            opens = dates[0] if dates and re.search(r"\bopening\b", body) else None
            wds = [n for n, d in enumerate(DAYS) if re.search(d + r"s?\b", body)]
            out.append({"title": block[cat - 1] if cat else block[0], "weekdays": wds, "opens": opens,
                        "dates": [] if opens else sorted(set(dates)), "says": " ".join(block[i + 1:])[:120]})
        block = []
    return out


def act2(refresh=False):
    old = json.load(open(ACT2, encoding="utf-8")) if os.path.exists(ACT2) else None
    if old and (not refresh or time.time() - old.get("t", 0) < 3 * 86400):
        return old["shows"]
    try:
        rq = urllib.request.Request("https://act2pv.com/shows/", headers={"User-Agent": "Mozilla/5.0"})
        shows = parse_act2(urllib.request.urlopen(rq, timeout=30).read().decode("utf-8", "replace"), WEEK.today_pv())
    except Exception as ex:  # keep the last good list; a missing list only makes Act2PV shows "unproven"
        print("special: Act2PV list not read (%s)" % ex, file=sys.stderr)
        return old["shows"] if old else []
    if len(shows) < 5:
        print("special: Act2PV list looks wrong (%d shows); keeping the last one" % len(shows), file=sys.stderr)
        return old["shows"] if old else []
    json.dump({"t": time.time(), "url": "https://act2pv.com/shows/", "shows": shows}, open(ACT2, "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=1)
    return shows


# ------------------------------------------------------------------ the judge
def bar_venues():
    m = json.load(open(os.path.join(HERE, "data", "pv_master.json"), encoding="utf-8"))
    return {key("", r["name"])[1] for r in m if r.get("kind") in ("venue", "business") and r.get("category") == "Bars & clubs"}


# What sort of evening it is (2026-12-31, the owner: "it looks like we're still just posting bar events").
THEATER = re.compile(r"act2|palm cabaret|coco cabaret|tryst|teatro|vidanta|black mirror|incanto", re.I)
NOT_A_BAR_NIGHT = re.compile(r"dungeons|\bdnd\b|board ?games?|juegos de mesa|pickleball|movie|cine\b|film|chess|ajedrez|garden club|whale|ballena|market|mercado|art ?walk|gay\+? mixer|rosca", re.I)
WOMEN_MEET = re.compile(r"(?:queer women|mujeres queer|lesbian\w*).{0,200}?(?:\bmeet|mingle|conoc)", re.I | re.S)   # a gathering, like the Gay+ mixer
CABARETS = re.compile(r"act2|palm cabaret|coco cabaret|nacho daddy", re.I)   # ticketed shows whatever a listing files them under
POOLSIDE = re.compile(r"pool|beach|mantamar|mangos|la palapa|alberca|playa", re.I)


def outing(e) -> str:
    """bar: a bar or club night. party: DJs by a pool or on a beach. show: cabaret, concert, theater. out: everything else."""
    c, t = e["category"], f"{e['title']} {e['venue']}"
    if NOT_A_BAR_NIGHT.search(e["title"]) or WOMEN_MEET.search(e.get("description") or "") or c in ("classes", "fitness", "tour", "food", "community", "charity", "trans") or "jet's" in t.lower():
        return "out"
    if c == "pool" or re.search(r"pool party", e["title"], re.I) or c in ("party", "bear", "holiday") and POOLSIDE.search(t):
        return "party"
    if c == "cabaret" or c in ("drag", "arts", "music") and THEATER.search(e["venue"]) or CABARETS.search(e["venue"]) and not re.search(r"\bdj\b", t, re.I):
        return "show"
    if c in ("music", "drag", "holiday") and re.search(r"\b(bash|rave|dance party|after ?party)\b", e["title"], re.I):
        return "party"   # a singer opens the 80s Bash, and then two DJs have it (2026-12-31)
    if c == "arts" or c == "music" and re.search(r"isla cuale|botanical|malecon|centro|parque|plaza", e["venue"], re.I):
        return "out"
    return "show" if c == "music" and not re.search(r"\bdj\b", t, re.I) else "bar"


NIGHTLY = re.compile(r"(?i)\bnightly\b(?! themes?)|\bevery (?:single )?night\b|\btodas las noches\b|\bcada noche\b")


def says_every(text, n) -> bool:
    """The listing's own words have it on this weekday every week: "every Thursday", "every Saturday and Sunday", "todos los jueves"."""
    for m in re.finditer(r"(?i)\b(?:every|each|cada|todos los)\s+(?:single\s+)?((?:%s)(?:\s*(?:,|and|&|y)\s*(?:%s))*)" % (_DAY, _DAY), text or ""):
        days = fold(m.group(1)).split()
        if any(d.startswith((DAYS[n], fold(DIAS[n]))) for d in days):
            return True
    return False


def starts(text, date) -> str:
    """The listing's own words when they say that this date is the first one, or ""."""
    me = dt.date.fromisoformat(date)
    for m in STARTS.finditer(text or ""):
        mon = (MON.get(m[1].lower()) if m[1] else next(i + 1 for i, x in enumerate(MESES) if x.startswith(m[4].lower())))
        if (mon, int(m[2] or m[3])) == (me.month, me.day):
            return m.group(0)
    return ""


class Judge:
    def __init__(self, events, seen=None, ahead=None, season=None, checks=None, bars=None, runs=None):
        import runs as RUNS
        self.runs, self.tagline = RUNS.Runs() if runs is None else runs, RUNS.tag
        if seen is None:
            seen = []
            for f in sorted(os.listdir(SEEN)) if os.path.isdir(SEEN) else []:
                seen += json.load(open(os.path.join(SEEN, f), encoding="utf-8"))
        if ahead is None:
            p, ahead = os.path.join(HERE, "data", "ahead.json"), []
            for mo in json.load(open(p, encoding="utf-8"))["months"] if os.path.exists(p) else []:
                for o in mo["weekly"] + mo["oneoff"]:
                    ahead += [[o["title"], o["venue"], d] for d in list(o["dates"]) + list(o.get("also") or [])]
        rows = list(seen) + list(ahead) + [[e["title"], e["venue"], e["date"]] for e in events]
        self.rows = {}
        for t, v, d in rows:
            k = key(t, v)
            self.rows.setdefault(k[1], []).append((k, d))
        self.season = act2() if season is None else season
        self.checks = checks if checks is not None else (json.load(open(CHECKS, encoding="utf-8")) if os.path.exists(CHECKS) else [])
        self.bars = bar_venues() if bars is None else bars
        self.events = events
        self.memo = {}

    def dates(self, e):
        k = key(e["title"], e["venue"])
        return sorted({d for kk, d in self.rows.get(k[1], []) if same(k, kk)} | {e["date"]})

    def under_one_name(self, e, ds):
        """The venue's regular nights a "festival" is made of, when every day of it is one of them at the same hour. Pool Club's
        "Kings Fun Wknd" (January 7 to 10, 2027) was its Thursday, Friday, Saturday and Sunday parties sold together, and it made
        the week's five; the owner's complaint is exactly that ("the same events that are happening every night at those bars")."""
        minute = lambda x: int(x["start_time"][:2]) * 60 + int(x["start_time"][3:5]) if x.get("start_time") else None
        me, place, found = key(e["title"], e["venue"]), key("", e["venue"])[1], []
        for d in ds:
            days = [x for x in self.events if x["date"] == d and key("", x["venue"])[1] == place]
            mine = next((x for x in days if same(key(x["title"], x["venue"]), me)), None)
            o = next((x for x in days if mine and x is not mine and not same(key(x["title"], x["venue"]), me) and minute(x) is not None and minute(mine) is not None
                      and abs(minute(x) - minute(mine)) <= 30 and (x.get("regular") or self.judge(x)[0].startswith("weekly"))), None)
            if not o:
                return []
            found.append(o["title"])
        return found

    def judge(self, e):
        """(kind, why) for one event."""
        m = (e["title"], e["venue"], e["date"])
        if m not in self.memo:
            self.memo[m] = self._judge(e)
        return self.memo[m]

    def _judge(self, e):
        k = key(e["title"], e["venue"])
        bar = k[1] in self.bars and e["category"] not in ("music", "arts", "cabaret")
        weekly = "weekly bar night" if bar else "weekly show" if e["category"] in STAGE else "weekly"
        once = "special bar night" if bar else "special"
        c = self.checked(e)
        if c:  # "headliner": a visiting star for one night is special wherever it is, a bar included
            return {"special": once, "weekly": weekly, "headliner": "special"}.get(c["kind"], c["kind"]), c["why"]
        m = self.runs.moment(e["title"], e["venue"], e["date"])
        if m:
            return RUN[m["kind"]], "%s, date %d of %d, %s to %s on the theatre's own calendar" % (m["kind"], m["number"], m["n"], m["first"], m["last"])
        if k[1].startswith("act2pv"):
            for s in self.season:
                a = key(s["title"], e["venue"])
                if a[0] and k[0] and len(a[0] & k[0]) / min(len(a[0]), len(k[0])) >= .6:
                    if s["opens"] == e["date"] or (s["dates"] and s["dates"][0] == e["date"]):
                        return "special", "opening night, Act2PV: %s" % s["says"]
                    if s["dates"]:
                        return ("special" if len(s["dates"]) == 1 else "limited" if len(s["dates"]) <= 4 else weekly), "Act2PV: " + s["says"]
                    return weekly, "Act2PV: " + s["says"]
        ds = self.dates(e)
        weeks = {monday(d) for d in ds}
        src = " ".join(e.get("sources") or [])
        says = "%s. %s" % (e["title"], e.get("description") or "")
        first = starts(says, e["date"]) if len(ds) > 1 and ds[0] == e["date"] else ""
        if first:
            return once, "first night: its own listing says %r" % first
        if MONTHLY.search(says):
            return "special bar night" if bar else "limited", "its own listing says once a month"
        if REPEATS.search(says) and not FESTIVAL.search(e["title"]):
            return weekly, "its own listing says %r" % REPEATS.search(says).group(0)
        if len(weeks) <= 2 and len(ds) >= 2 and MANY_DAYS.search(e["title"]) and (dt.date.fromisoformat(ds[-1]) - dt.date.fromisoformat(ds[0])).days < 12:
            made_of = self.under_one_name(e, ds)
            if made_of:
                return weekly, "the venue's regular nights under one name: %s" % ", ".join(made_of)
            return "limited", "a festival, %d days from %s to %s" % (len(ds), ds[0], ds[-1])
        if len(weeks) == 1:
            if len(ds) >= 5:
                return weekly, "on %d days this week" % len(ds)
            if SEASON_SOURCES.search(src):
                return once, "in no other week on the venue calendars we read, %d night%s" % (len(ds), "" if len(ds) == 1 else "s")
            if FESTIVAL.search(e["title"]):
                return once, "a festival, or its own opening or closing night"
            if e.get("regular"):  # 2026-12-30: the Banana Factory's Thursday drag show passed for a one-off its first week with us
                return weekly, "its own page has it every week"
            return "unproven", "not on our list in any other week, and no season calendar covers it"
        if len(weeks) <= 3 and STAGE_SOURCES.search(src):
            return "limited", "%d dates: %s" % (len(ds), ", ".join(ds[:4]))
        days = [dt.date.fromisoformat(d) for d in ds]
        far = [(b - a).days for a, b in zip(days, days[1:])]
        me = dt.date.fromisoformat(e["date"])
        was, comes = [d for d in days if d < me], [d for d in days if d > me]
        # Brenda Gavino sings on December 3, January 7 and February 4, and passed for a weekly show because of two dates in April (2027-01-01)
        alone = bool(was and comes) and (me - was[-1]).days >= 21 and (comes[0] - me).days >= 21
        if far and (min(far) >= 21 or alone):   # three or more weeks between any two dates: not a weekly night, whatever else it is (2026-12-31)
            return ("special bar night" if bar else "limited"), "%s: %s" % ("once a month" if len(far) >= 2 and 21 <= min(far) and max(far) <= 42 else "weeks apart", ", ".join(ds[:4]))
        return weekly, "in %d weeks of the calendars we read" % len(weeks)

    def checked(self, e):
        """The row a person wrote after reading the organizer's page, or None. A row with no venue covers a night that moves."""
        v = key("", e["venue"])[1]
        return next((c for c in self.checks if (not c["venue"] or key("", c["venue"])[1] == v) and fold(c["title"]) in fold(e["title"])
                     and c.get("date") in (None, e["date"], WEEK.calendar_day(e))), None)

    def headline(self, e):
        """Could this lead a day at all?"""
        c = self.checked(e)
        return ((e.get("score") or 0) >= 4 and not e.get("service") and not e.get("projected") and not DEAL.search(e["title"])
                and not CALL.search(e.get("description") or "") and (e["category"] not in NOT_A_HEADLINE or bool(c and c["kind"] != "weekly")))

    def order(self, e):
        return ORDER[self.judge(e)[0]] if self.headline(e) else -1

    def tag(self, e, lang="en"):
        """The few words printed above a title: what makes tonight different. Empty when we can't prove it."""
        m = self.runs.moment(e["title"], e["venue"], e["date"])
        if m:
            return self.tagline(m, lang)
        kind, why = self.judge(e)
        c = self.checked(e)
        if c and c.get("tag"):
            return c["tag"][0 if lang == "en" else 1]
        if why.startswith("first night"):
            return "First night" if lang == "en" else "Primera noche"
        if "once a month" in why:
            return "Once a month" if lang == "en" else "Una vez al mes"
        if re.match(r"a festival, \d", why):
            n = re.search(r"\d+", why).group(0)
            return "%s days only" % n if lang == "en" else "Solo %s d\u00edas" % n
        # "In no other week" is what our lists show, never proof: Casa Cupula's Friday pool party looked like a one-off that way.
        once = (c and c["why"].startswith("one night")) or re.search(r"(?i)\bone night only\b|\bsolo una noche\b", "%s. %s" % (e["title"], e.get("description") or ""))
        return ("One night only" if lang == "en" else "Solo una noche") if once else ""

    def moves(self, e):
        """On every week but somewhere new each time (a checked row with no venue): where it is is news, never one of the five."""
        c = self.checked(e)
        return bool(c and not c.get("venue"))

    def tier(self, e):
        """2 a special we can name, 0 a night that repeats, 1 neither is proven. Every list on the site and the cards goes by it."""
        if self.moves(e) or self.judge(e)[0].startswith("weekly"):
            return 0
        return 2 if self.order(e) >= ORDER["special bar night"] and self.tag(e) else 1

    def label(self, e, lang="en"):
        """The words printed with an event: why a special is worth this week, or that a regular night is on every week."""
        t = self.tier(e)
        if t == 2 or self.moves(e):
            return self.tag(e, lang)
        if t == 1:
            why = self.judge(e)[1]
            return self.tag(e, lang) if why.startswith(("first night", "once a month")) else self.usual(e, lang) if why.startswith("weeks apart") else ""
        late = (e.get("start_time") or "20:00") >= "17:00" or (e.get("start_time") or "") < "05:00"
        return self.usual(e, lang) or (("Regular night" if late else "On most weeks") if lang == "en" else ("Noche fija" if late else "Casi cada semana"))

    def days_a_week(self, e) -> int:
        """On how many days of one and the same week it is on, in the fullest week we know."""
        weeks = {}
        for d in set(self.dates(e)) | set(self.runs.dates(e["title"], e["venue"], e["date"])):
            weeks.setdefault(monday(d), set()).add(d)
        return max(len(x) for x in weeks.values())

    def usual(self, e, lang="en"):
        """For a night that repeats: "Every Friday", "Every other Friday", "Every night" or "Again February 4", from the dates we know, or "".
        Two Fridays on a calendar used to be enough for "Every Friday", so on 2026-12-31 eighteen shows of one week said it that play every
        other week or once a month: the Tina tribute on January 5, 19 and February 2 was "Every Tuesday"."""
        me = dt.date.fromisoformat(e["date"])
        ds = sorted({dt.date.fromisoformat(d) for d in set(self.dates(e)) | set(self.runs.dates(e["title"], e["venue"], e["date"]))})
        n, es = me.weekday(), lang != "en"
        day = ["lunes", "martes", "mi\u00e9rcoles", "jueves", "viernes", "s\u00e1bados", "domingos"][n] if es else DAYS[n].capitalize()
        days = self.days_a_week(e)
        # "Nightly Drag Shows" was on our list for three nights of the week and read "Again January 2" (2027-01-01). The title's word is enough;
        # the text's needs three nights in a row, because "Nightly drag show with comedy" plays on Tuesdays and Wednesdays
        in_a_row = any({a + dt.timedelta(days=k) for k in (1, 2)} <= set(ds) for a in ds)
        if NIGHTLY.search(e["title"]) or NIGHTLY.search(e.get("description") or "") and in_a_row:
            days = 7
        if days >= 5:   # the big drag show at Blue Chairs (Thursday to Monday) said "Every night"
            late = (e.get("start_time") or "20:00") >= "17:00" or (e.get("start_time") or "") < "05:00"
            if days == 7:
                return ("Todas las noches" if late else "Todos los d\u00edas") if es else ("Every night" if late else "Every day")
            return ("%s %s a la semana" % ({5: "Cinco", 6: "Seis"}[days], "noches" if late else "d\u00edas") if es
                    else "%s %s a week" % ({5: "Five", 6: "Six"}[days], "nights" if late else "days"))
        every = "Todos los " + day if es else "Every " + day
        if e.get("regular") or says_every("%s. %s" % (e["title"], e.get("description") or ""), n):  # the venue's own schedule, or its own words
            return every
        near = [d for d in ds if d.weekday() == n and -42 <= (d - me).days <= 56]
        gaps = [(b - a).days for a, b in zip(near, near[1:])]
        if gaps and 2 * gaps.count(7) >= len(gaps):   # a calendar may miss a week; half of them a week apart is a weekly night
            return every
        if len(gaps) >= 2 and 2 * gaps.count(14) > len(gaps):
            return "Cada dos " + day if es else "Every other " + day
        after = next((d for d in ds if d > me), None)
        if not after:
            return ""
        return "Otra vez el %d de %s" % (after.day, MESES[after.month - 1]) if es else "Again %s %d" % (WEEK.MONTHS[after.month - 1], after.day)


def events_now():
    return json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))


def save():
    os.makedirs(SEEN, exist_ok=True)
    byweek = {}
    for e in events_now():
        byweek.setdefault(monday(e["date"]), []).append([e["title"], e["venue"], e["date"]])
    for w, rows in byweek.items():
        json.dump(rows, open(os.path.join(SEEN, w + ".json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=0)
        print("seen", w, len(rows))


def selftest():
    def ev(t, v, d, c="cabaret", s=5, src=(), desc=""):
        return {"title": t, "venue": v, "date": d, "category": c, "score": s, "sources": list(src), "description": desc}
    act = parse_act2("".join("<p>%s</p>" % x for x in [
        "GET TICKETS", "GALA DE LOS BALLETS RUSOS DE DIAGHILEV", "Saturday", ",", "MAINSTAGE", "SATURDAYS", "6:00PM", "GET TICKETS",
        "NIGHTCAP WITH MARK HARTMAN", "NO COVER PIANO BAR", ",", "Saturday", ",", "MAESTRO'S PIANO BAR", "SATURDAYS", "9:00PM", "GET TICKETS",
        "JONI, LEONARDO, &amp; NEIL: Oh Canada!", "Sunday", ",", "RED ROOM", "FEATURING FREEPLAY", "SUNDAYS DEC 27, JAN 3, JAN 10", "5:00PM", "GET TICKETS",
        "TOTALLY 80\u2019S", "Monday", ",", "RED ROOM", "MONDAYS JAN 11 &amp; 18", "7:30PM", "GET TICKETS",
        "STAYIN ALIVE: BEE GEES TRIBUTE", "Sunday", ",", "RED ROOM", "OPENING JANUARY 10", "SUNDAYS", "7:30PM", "GET TICKETS"]), dt.date(2026, 12, 25))
    seen = [["Hedda Lettuce\u2019s World Famous Bingo!", "La Catrina Cantina", "2026-12-19"], ["Trivia", "STUDS Bear & Leather Bar", "2026-12-14"],
            ["Naughty Bingo", "The Palm Cabaret and Bar", "2026-12-20"]]
    ahead = [["Hedda Lettuce in Hedda's Here!", "Coco Cabaret", d] for d in ("2027-01-07", "2027-01-14", "2027-01-21", "2027-01-28")]
    E = [ev("Hedda Lettuce's World Famous Bingo", "La Catrina Cantina", "2026-12-26", "drag"),
         ev("Hedda Lettuce in Hedda\u2019s Here!", "Coco Cabaret", "2026-12-24", "drag", src=["https://coco-cabaret.com/x"]),
         ev("Gala De Los Ballets Rusos De Diaghilev", "Act2PV", "2026-12-26", "arts", 4),
         ev("Joni, Leonard & Neil: Oh Canada!", "Act2PV", "2026-12-27", "music", 4),
         ev("Joni, Leonard & Neil: Oh Canada!", "Act2PV", "2027-01-03", "music", 4),
         ev("Miss Conception - Naughty or Nice?", "The Palm Cabaret and Bar", "2026-12-24", "drag", src=["https://thepalmcabaret.com/x"]),
         ev("Stayin Alive: Bee Gees Tribute", "Act2PV", "2027-01-10", "music", 4),
         ev("Cowboy Fantasy Night", "The Banana Factory", "2026-12-26", "party", src=["https://www.gayguidevallarta.com/x"]),
         ev("Red Room Disco Night", "Eagle Puerto Vallarta", "2026-12-26", "party"),
         ev("Trivia", "STUDS Bear & Leather Bar", "2026-12-21", "party"),
         ev("Humans: Bodies Within", "Coco Cabaret", "2026-12-09"), ev("Humans: Bodies Within", "Coco Cabaret", "2026-12-30"),
         ev("Hot Go-gos", "Blue Chairs", "2027-01-01", "party", desc="Go-go dancers perform on the rooftop, nightly."),
         ev("Sunday Pool Party", "The Tryst Puerto Vallarta", "2027-01-03", "party", desc="The Pool Party is every Sunday from 1pm"),
         ev("Tell It to the Drag!", "La Catrina Cantina", "2027-01-01", "drag"), ev("First Saturday of 2027 drag show with Mia Starr", "CC Slaughter's", "2027-01-02", "drag"),
         ev("Bearadise Pool Party", "Cheeky Pool Club", "2027-01-02", "party", desc="Join us for a Monthly Pool Party")]
    seen.append(["\u00a1D\u00edselo a La Drag!", "La Catrina Cantina", "2026-12-18"])
    import runs as RUNS
    R = RUNS.Runs({"shows": [{"venue": "Coco Cabaret", "title": "Humans: Bodies Within", "dates": ["2026-11-11", "2026-11-18", "2026-11-25", "2026-12-02", "2026-12-09", "2026-12-16", "2026-12-23", "2026-12-30"]},
                             {"venue": "Coco Cabaret", "title": "Mama Tits", "dates": ["2026-11-28", "2027-04-24"]}]})
    fest = [ev("STUDS New Year's Week", "STUDS Bear & Leather Bar", "2026-12-%d" % d, "bear") for d in (28, 29, 30, 31)] + [ev("STUDS New Year's Week", "STUDS Bear & Leather Bar", "2027-01-0%d" % d, "bear") for d in (1, 2, 3)]
    fest += [ev("Temptation Pool Party", "Casa Cupula", "2027-01-01", "party"), ev("Miss Ranch XL", "Paco's Ranch", "2027-01-01", "drag", desc="Applications for Miss Ranch XL 2027 are now open!"),
             ev("Gay+ Mixer", "Lalo's Karaoke Bar", "2027-01-05", "community"), ev("Support circle", "SETAC", "2027-01-05", "community"), ev("Cattriona, winner", "CC Slaughter's", "2027-01-01", "drag")]
    seen.append(["Temptation Pool Party", "Pool Club @ Casa Cupula", "2027-01-08"])
    j = Judge(E + fest, runs=R, seen=seen, ahead=ahead, season=act, checks=[{"title": "red room", "venue": "Eagle Puerto Vallarta", "kind": "special", "why": "x"},
              {"title": "gay mixer", "venue": None, "kind": "limited", "why": "a new place every week", "tag": ["New place this week", "Nuevo lugar esta semana"]},
              {"title": "cattriona", "venue": "CC Slaughter's", "date": "2027-01-01", "kind": "headliner", "why": "one night: x"}],
              bars={key("", v)[1] for v in ("The Banana Factory", "Eagle Puerto Vallarta", "STUDS Bear & Leather Bar", "CC Slaughter's", "Paco's Ranch")})
    want = ["weekly show", "weekly show", "weekly show", "special", "limited", "special", "special", "special bar night", "special bar night", "weekly bar night",
            "weekly show", "special", "weekly", "weekly", "weekly show", "unproven", "limited"]
    got = [j.judge(e)[0] for e in E]
    bad = [(e["title"], g, w) for e, g, w in zip(E, got, want) if g != w]
    if act[3]["dates"] != ["2027-01-11", "2027-01-18"]:
        bad.append(("two dates, one month", act[3]["dates"], "Jan 11 and 18"))
    if j.headline(ev("Christmas Dinner", "X", "2026-12-25", "food")) or j.headline(ev("ELO night", "Nacho Daddy", "2026-12-21", "arts", 3)):
        bad.append(("a dinner or a straight bar could lead", True, False))
    if any(j.headline(ev(t, "X", "2026-12-25", "party")) for t in ("$5 Wings", "Free Tequila Shot", "New Years Eve 2027 Banquet")) or not j.headline(ev("The Tryst Drag Brunch", "X", "2026-12-27", "drag")):
        bad.append(("a drink deal could lead, or a drag brunch could not", True, False))
    if [j.tag(E[11]), j.tag(E[11], "es"), j.tag(E[10]), j.tag(E[16])] != ["Last date on sale", "\u00daltima fecha a la venta", "", "Once a month"]:
        bad.append(("tags", [j.tag(E[11]), j.tag(E[10]), j.tag(E[16])], "Last date on sale, nothing, Once a month"))
    pool = lambda t, d, h, r=False: dict(ev(t, "Pool Club @ Casa Cupula", d, "party"), start_time=h, regular=r)
    kings = [pool("Kings Fun Wknd", "2027-01-0%d" % d, "15:00") for d in (7, 8, 9)]
    sold = Judge(kings + [pool("Thrifty Thursday", "2027-01-07", "15:00", True), pool("Temptation", "2027-01-08", "15:00", True), pool("NKD", "2027-01-09", "15:00", True)],
                 runs=R, seen=[], ahead=[], season=[], checks=[], bars=set())
    real = Judge(kings + [pool("Thrifty Thursday", "2027-01-07", "15:00", True), pool("NKD", "2027-01-09", "11:00", True)], runs=R, seen=[], ahead=[], season=[], checks=[], bars=set())
    if [sold.judge(kings[0])[0], real.judge(kings[0])[0]] != ["weekly", "limited"]:
        bad.append(("regular nights under one name", [sold.judge(kings[0]), real.judge(kings[0])], "weekly, then limited"))
    if [sold.label(pool("NKD", "2027-01-09", "15:00", True)), sold.label(pool("Foam Party", "2027-01-09", "15:00"))] != ["Every Saturday", ""]:
        bad.append(("a night from the venue's own schedule names its weekday", sold.label(pool("NKD", "2027-01-09", "15:00", True)), "Every Saturday"))
    got2 = [(j.judge(e)[0], j.headline(e), j.tag(e)) for e in fest[6:]]
    want2 = [("limited", True, "7 days only"), ("weekly", True, ""), ("unproven", False, ""), ("limited", True, "New place this week"), ("unproven", False, ""), ("special", True, "One night only")]
    bad += [(e["title"], g, w) for e, g, w in zip(fest[6:], got2, want2) if g != w]
    # which kind of outing each is: at most one bar night among a day's three only works when a theater isn't filed as a bar (2026-12-31)
    kinds = [("Stayin Alive", "Act2PV", "party", "show"), ("Drama Queen", "Nacho Daddy", "arts", "show"), ("Sunday Pool Party", "The Tryst Rooftop Bar", "drag", "party"),
             ("Boardgame Club Adrian", "Playroom PV", "games", "out"), ("Rhythm on the Rocks Line Dance", "Vallarta Gay + Community Center", "classes", "out"),
             ("Bodies", "Coco Cabaret", "cabaret", "show"), ("Kings Fun Friday", "Pool Club", "party", "party"), ("DJ Night", "Act2PV", "party", "bar"),
             ("Bear Happy Hour", "Mr. Flamingo", "bear", "bar"), ("Gay+ Mixer", "Lalo's Bar", "party", "out"), ("80s Bash 2027 Puerto Vallarta Edition", "Sanctuary PV", "music", "party"),
             ("Jazz Under the Stars", "Sanctuary PV", "music", "show")]
    bad += [(t, outing(ev(t, v, "2027-01-10", c)), w) for t, v, c, w in kinds if outing(ev(t, v, "2027-01-10", c)) != w]
    her = ev("Her Night Out", "Black Mirror", "2027-01-10", "music", desc="Queer Women at Black Mirror. Cocktails and music in a welcoming space where queer women can meet, mingle, and be themselves.")
    bad += [("Her Night Out", outing(her), "out")] if outing(her) != "out" else []
    # how often it is on, in words a reader can hold us to (2026-12-31: eighteen shows a week said "Every Tuesday" and weren't)
    none = RUNS.Runs({"shows": []})
    def often(days, at=0, lang="en", **more):
        rows = [dict(ev("Some Show", "Somewhere", d, more.get("c", "cabaret"), desc=more.get("desc", "")), start_time=more.get("t", "20:00"), regular=more.get("regular", False)) for d in days]
        return Judge(rows, runs=none, seen=[], ahead=[], season=[], checks=[], bars=set()).label(rows[at], lang)
    full = ["2027-01-%02d" % d for d in range(4, 11)]
    words = [(["2027-01-05", "2027-01-19", "2027-02-02"], {}, "Every other Tuesday"), (["2027-01-09", "2027-01-23", "2027-02-06"], {"lang": "es"}, "Cada dos s\u00e1bados"),
             (["2026-12-06", "2027-01-08", "2027-02-05", "2027-02-25", "2027-03-05"], {"at": 1}, "Again February 5"), (["2026-12-06", "2027-01-08", "2027-02-05", "2027-02-25"], {"at": 1, "lang": "es"}, "Otra vez el 5 de febrero"),
             (["2027-01-08", "2027-01-15", "2027-01-22", "2027-02-05"], {}, "Every Friday"), (full, {}, "Every night"), (full, {"t": "11:00"}, "Every day"),
             (full[:5], {}, "Five nights a week"), (full[:6], {"t": "10:00", "lang": "es"}, "Seis d\u00edas a la semana"),
             (["2027-01-04", "2027-01-06", "2027-01-09", "2027-01-12", "2027-01-15"], {"regular": True}, "Every Monday"),
             (["2027-01-08", "2027-01-22", "2027-02-05"], {"desc": "Evenings of sass! Starting on January 8th | 5:00 pm"}, "First night"),
             (["2027-01-08", "2027-01-22", "2027-02-05"], {"desc": "Evenings of sass! Starting on January 8th | 5:00 pm", "at": 1}, "Every other Friday"),
             (["2027-01-08", "2027-01-22", "2027-02-05"], {"desc": "Una noche con ella. A partir del 8 de enero", "lang": "es"}, "Primera noche"),
             (["2027-01-08", "2027-01-22", "2027-02-05"], {"desc": "Doors open 8 pm, January 8 is sold out", "c": "music"}, "Every other Friday"),
             (["2027-01-07"], {"desc": "Bingo for a local charity, every Thursday at 2", "t": "14:00"}, "Every Thursday"),
             (["2027-01-09", "2027-01-10"], {"desc": "Mimosas every Saturday and Sunday", "at": 1, "t": "09:00"}, "Every Sunday"),
             (["2027-01-09", "2027-01-16"], {"desc": "Cada s\u00e1bado, show en vivo", "lang": "es"}, "Todos los s\u00e1bados"),
             (full[4:], {"desc": "Nightly drag shows at the club"}, "Every night"), (full[4:], {"desc": "Drag todas las noches", "lang": "es"}, "Todas las noches"),
             (["2027-01-05", "2027-01-06", "2027-01-12"], {"desc": "Nightly drag show with comedy"}, "Every Tuesday"),
             (["2027-01-10", "2027-03-14"], {"c": "music"}, "Again March 14"), (["2027-01-10", "2027-02-07", "2027-03-14"], {"c": "music"}, "Once a month"),
             (["2027-01-10", "2027-02-07", "2027-03-14"], {"c": "other", "lang": "es"}, "Una vez al mes")]
    bad += [(d, often(d, **o), w) for d, o, w in words if often(d, **o) != w]
    # a month apart in winter is no weekly show, although two dates in April are two weeks apart (Brenda Gavino, 2027-01-01)
    gaps = [(["2026-12-03", "2027-01-07", "2027-02-04", "2027-03-04", "2027-04-01", "2027-04-15"], 1, "limited"), (["2026-12-03", "2027-01-07", "2027-02-04", "2027-03-04", "2027-04-01", "2027-04-15"], 4, "weekly show"),
            (["2026-12-10", "2026-12-17", "2027-01-07", "2027-01-21"], 2, "weekly show")]
    for days, at, w in gaps:
        rows = [ev("Some Show", "Somewhere", d, "music") for d in days]
        got = Judge(rows, runs=none, seen=[], ahead=[], season=[], checks=[], bars=set()).judge(rows[at])[0]
        bad += [(days[at], got, w)] if got != w else []
    for b in bad:
        print("WRONG", b)
    n = len(want) + len(want2) + len(kinds) + len(words) + len(gaps) + 7
    print("special selftest: %d of %d right" % (n - len(bad), n))
    return 1 if bad else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if "--refresh" in sys.argv:
        print("Act2PV shows:", len(act2(refresh=True)))
    if "--save" in sys.argv:
        save()
    if "--refresh" in sys.argv or "--save" in sys.argv:
        return 0
    ev = events_now()
    j = Judge(ev)
    for d in sorted({e["date"] for e in ev}):
        print(d)
        for e in sorted((e for e in ev if e["date"] == d and j.headline(e) and not j.judge(e)[0].startswith("weekly")), key=lambda e: (-j.order(e), -e["score"])):
            k, why = j.judge(e)
            print("  %-17s %-8s %s | %s | %s" % (k, e["time_label"], e["title"][:70], e["venue"], why))
    new = maybe_new(ev, j)
    print("May open this week: on none of our lists before, with more dates ahead. Read each one's page; when it says so, add a row to"
          " data/special_checks.json with the tag First night and that page as evidence:" if new else "No show turns up for the first time this week.")
    for e, ds in new:
        print("  %s %s | %s | then %s | %s" % (e["date"], e["title"][:70], e["venue"], ", ".join(ds[1:4]), " ".join((e.get("sources") or [])[:2])))
    return 0


def maybe_new(ev, j) -> list:
    """Shows that turn up for the first time this week and have more dates ahead, where no theatre calendar tells us. The owner wants a brand-new
    show in its first weekend, and a lounge's new show was filed as "weekly" and never seen by anyone (2026-12-31: twelve in one week)."""
    out, had = [], set()
    for e in sorted(ev, key=lambda e: (e["date"], e.get("start_time") or "")):
        ds, k = j.dates(e), (e["title"], e["venue"])
        if k in had or len(ds) < 2 or ds[0] != e["date"] or e.get("regular") or e.get("service") or j.checked(e) or j.runs.moment(*k, e["date"]):
            continue
        if outing(e) == "show" or e["category"] in STAGE | {"food", "party"}:
            had.add(k)
            if (dt.date.fromisoformat(ds[-1]) - dt.date.fromisoformat(ds[0])).days >= 7:
                out.append((e, ds))
    return out


if __name__ == "__main__":
    sys.exit(main())
