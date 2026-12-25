"""How special is each event? One place that answers "does this happen all the time?" (2026-12-25)

The rule: the event of the week and each day's top pick should be a good event that does not happen every week, and
not just another bar night. A weekly show can still be one of the three picks; it only leads when nothing special is on.

What counts as proof that something repeats, strongest first:
  1. data/special_checks.json: a person read the organizer's page. Each row carries the page it came from.
  2. Act2PV's own show list (act2pv.com/shows), which says "SATURDAYS" or "SUNDAYS DEC 27, JAN 3, JAN 10".
  3. The same show at the same venue in another week: weeks we have already published (data/seen/<monday>.json), this
     week's calendar, and the months ahead (data/ahead.json: the Palm, Coco Cabaret and GayGuide Vallarta calendars).
"New to our list" is not proof of special: Act2PV's ballet gala looked new on December 26 and runs every Saturday.
So an event nobody's season calendar covers is "unproven" and ranks with the weekly shows until someone checks it.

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
ORDER = {"special": 6, "limited": 5, "special bar night": 4, "unproven": 2, "weekly show": 2, "weekly": 1, "weekly bar night": 0}
LABEL = {"special": "one night, opening or closing night, or a festival", "limited": "a short run, a few dates only",
         "special bar night": "a one-off, but a bar night", "unproven": "new to our list, nobody's calendar says if it repeats",
         "weekly show": "runs most weeks", "weekly": "runs most weeks", "weekly bar night": "every week at a bar"}
# Never a headline, however rare: a dinner, a class, a drink deal, a game table.
NOT_A_HEADLINE = {"food", "classes", "fitness", "bar", "games", "tour", "other", "community"}
STAGE = {"drag", "cabaret", "music", "arts"}
SEASON_SOURCES = re.compile(r"thepalmcabaret\.com|coco-cabaret\.com|gayguidevallarta\.com")
STAGE_SOURCES = re.compile(r"thepalmcabaret\.com|coco-cabaret\.com|act2pv")
FESTIVAL = re.compile(r"(?i)\b(festival|grand finale|opening night|closing night|one night only|final show)\b")
STOP = set("the a an at in of and with by to for on night nights show shows live de del la el los las y pv puerto vallarta gay "
           "starring star tribute world famous presents featuring".split())
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MON = {m[:3].lower(): i + 1 for i, m in enumerate(WEEK.MONTHS)}


def fold(s):
    s = html.unescape(s or "").lower().replace("\u2019", "").replace("\u2018", "").replace("'", "").replace("&", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]+", " ", s)).strip()


def key(title, venue):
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


class Judge:
    def __init__(self, events, seen=None, ahead=None, season=None, checks=None, bars=None):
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
        self.memo = {}

    def dates(self, e):
        k = key(e["title"], e["venue"])
        return sorted({d for kk, d in self.rows.get(k[1], []) if same(k, kk)} | {e["date"]})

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
        for c in self.checks:
            if c["venue"] and key("", c["venue"])[1] == k[1] and fold(c["title"]) in fold(e["title"]) and c.get("date") in (None, e["date"]):
                kind = {"special": once, "weekly": weekly}.get(c["kind"], c["kind"])
                return kind, c["why"]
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
        if len(weeks) == 1:
            if len(ds) >= 5:
                return weekly, "on %d days this week" % len(ds)
            if SEASON_SOURCES.search(src):
                return once, "in no other week on the venue calendars we read, %d night%s" % (len(ds), "" if len(ds) == 1 else "s")
            if FESTIVAL.search(e["title"]):
                return once, "a festival, or its own opening or closing night"
            return "unproven", "not on our list in any other week, and no season calendar covers it"
        if len(weeks) <= 3 and STAGE_SOURCES.search(src):
            return "limited", "%d dates: %s" % (len(ds), ", ".join(ds[:4]))
        return weekly, "in %d weeks of the calendars we read" % len(weeks)

    def headline(self, e):
        """Could this lead a day at all?"""
        return (e.get("score") or 0) >= 4 and not e.get("service") and not e.get("projected") and e["category"] not in NOT_A_HEADLINE

    def order(self, e):
        return ORDER[self.judge(e)[0]] if self.headline(e) else -1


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
    def ev(t, v, d, c="cabaret", s=5, src=()):
        return {"title": t, "venue": v, "date": d, "category": c, "score": s, "sources": list(src)}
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
         ev("Trivia", "STUDS Bear & Leather Bar", "2026-12-21", "party")]
    j = Judge(E, seen=seen, ahead=ahead, season=act, checks=[{"title": "red room", "venue": "Eagle Puerto Vallarta", "kind": "special", "why": "x"}],
              bars={key("", v)[1] for v in ("The Banana Factory", "Eagle Puerto Vallarta", "STUDS Bear & Leather Bar")})
    want = ["weekly show", "weekly show", "weekly show", "special", "limited", "special", "special", "special bar night", "special bar night", "weekly bar night"]
    got = [j.judge(e)[0] for e in E]
    bad = [(e["title"], g, w) for e, g, w in zip(E, got, want) if g != w]
    if act[3]["dates"] != ["2027-01-11", "2027-01-18"]:
        bad.append(("two dates, one month", act[3]["dates"], "Jan 11 and 18"))
    if j.headline(ev("Christmas Dinner", "X", "2026-12-25", "food")) or j.headline(ev("ELO night", "Nacho Daddy", "2026-12-21", "arts", 3)):
        bad.append(("a dinner or a straight bar could lead", True, False))
    for b in bad:
        print("WRONG", b)
    print("special selftest: %d of %d right" % (len(want) + 2 - len(bad), len(want) + 2))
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
