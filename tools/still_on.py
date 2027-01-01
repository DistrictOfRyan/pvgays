"""Is everything on this week's list still on, and what has been announced since? Every morning (2026-12-31).

The list is made on Sunday. A second look on Wednesday, December 30 found the Eagle's Saturday party changed, a boat trip gone from
the operator's calendar, another band at Whiskey Kitchen on New Year's Eve, and four New Year's events the site didn't have.

  python tools/still_on.py              read the calendars again and say what changed; the site stays as it is
  python tools/still_on.py --publish    put right what is proven, if every check passes
  python tools/still_on.py --left       what a person still has to look at (kept in the private folder)
  python tools/still_on.py --handled KEY "what was done"
  python tools/still_on.py --selftest   no network

Proven, so done here:
  off       the venue's own calendar covers that day and doesn't have it, or the event's own page says cancelled or is gone
  instead   a one-off at the same place and hour as the venue's every-week night takes its place
  new       a one-off the calendars have now and the list doesn't
  sold out  tools/ticket_status.py
Everything else waits for the 7:40 check, which opens the page and decides. The work happens in the same clean copy of the live site
that take_submissions.py uses.
"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), ROOT]
LEFT = os.path.join(os.path.expanduser("~"), ".pvgays-social", "still_on.json")
LANES = ("ggv", "venues", "venue_sites", "aggregators")
# One page or feed with everything the venue does, by the days it covers.
OWN = {"eagle": "eaglepuertovallarta.com", "jets": "fareharbor.com", "playroom": "playroompv.com"}
PAGE = re.compile(r"//(?:www\.)?(?:eventbrite\.[a-z.]+/e/|(?:coco-cabaret|thepalmcabaret)\.com/event/|act2pv\.com/shows/\w|blackmirrorpv\.com/event\?e=|"
                  r"cheekypv\.com/cheeky-events/\w|poolclubpv\.com/events/\w|showmepv\.com/events/\w|gayguidevallarta\.com/calendar/event/\d)", re.I)
# The venue's own word: its page being gone beats a guide that still lists the night (Black Mirror, January 1, 2027).
VENUE_SITE = re.compile(r"//(?:www\.)?(?:blackmirrorpv|coco-cabaret|thepalmcabaret|act2pv|cheekypv|poolclubpv)\.com/", re.I)
CALLED_OFF = re.compile(r"\b(?:cancell?ed|postponed|cancelad[oa]s?|pospuest[oa]s?|aplazad[oa]s?)\b", re.I)
NOT_NEWS = re.compile(r"(?i)\b(?:holiday hours|special hours|opening hours|horarios?|catering|happy hour|open late)\b")
KINDS = ("off", "instead", "new", "moved", "sold out")
MOST_OFF, MOST_NEW = 8, 25  # more than this in one morning is a calendar that changed its layout, not a busy night
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36", "Accept-Language": "en-US,en"}


def host(u):
    m = re.match(r"https?://(?:www\.)?([^/]+)", u or "")
    return m.group(1).lower() if m else ""


def bare(u):
    """An address without its query, except where the query is the event."""
    return u if "event?e=" in (u or "") else re.sub(r"[?#].*$", "", u or "").rstrip("/")


def minutes(t):
    return int(t[:2]) * 60 + int(t[3:5]) if t else None


def near(a, b, most=60):
    a, b = minutes(a), minutes(b)
    return a is None or b is None or abs(a - b) <= most


def started(e, now):
    """Today and already under way: nothing to put right."""
    t = e.get("start_time") or ""   # midnight and 3 AM close the night: at 5:50 in the morning tonight's midnight show is still ahead (2026-12-31)
    return e["date"] == now.date().isoformat() and bool(t) and minutes(t) + (1440 if t < "06:00" else 0) <= now.hour * 60 + now.minute


def same_place(a, b):
    import add_late as A
    x, y = A.place(a["venue"]), A.place(b["venue"])
    return bool(x & y) if x and y else a["venue"].lower() == b["venue"].lower()


# ------------------------------------------------------------------ what the sources say now
def calendars(days):
    """{host: (days it covers, rows)} for the venues whose own calendar lists everything they do."""
    sys.path.insert(0, os.path.join(ROOT, "scrapers"))
    import venue_sites as V
    out = {}
    for v in V.VENUES:
        if v["key"] not in OWN:
            continue
        try:
            rows = v["parse"](days[0].year, days)[1]
        except Exception as ex:  # an unreadable calendar proves nothing
            print("not read: %s (%s)" % (v["venue"], str(ex)[:120]), file=sys.stderr)
            continue
        ds = sorted({r["date"] for r in rows if not r.get("exact")})
        if v["key"] == "eagle":
            covers = set(ds)
        elif v["key"] == "jets":
            covers = {d for d in days if ds and ds[0] <= d <= ds[-1]}
        else:
            covers = set(days) if ds else set()
        out[OWN[v["key"]]] = (covers, [dict(title=r["title"], venue=v["venue"], date=r["date"].isoformat(), start_time=r["start_time"] or "", description=r.get("desc") or "")
                                       for r in rows])
    return out


def page(u, day):
    """What an event's own page says: 'gone', 'off', 'on', or '' when it can't be read."""
    import requests
    for go in (0, 1):
        try:
            r = requests.get(u, headers=UA, timeout=25)
        except requests.RequestException:
            return ""
        if r.status_code not in (404, 410):
            break
        if go:
            return "gone"
        time.sleep(4)
    return says(r.text, day) if r.ok else ""


def says(text, day):
    for m in re.finditer(r'"startDate"\s*:\s*"(\d{4}-\d\d-\d\d)', text):
        if m.group(1) == day and re.search(r'"eventStatus"\s*:\s*"[^"]*Event(?:Cancelled|Postponed)"', text[max(0, m.start() - 1500):m.end() + 1500]):
            return "off"
    head = " ".join(a or b for a, b in re.findall(r"(?is)<title[^>]*>(.*?)</title>|<h1[^>]*>(.*?)</h1>", text)[:3])
    return "off" if CALLED_OFF.search(re.sub(r"<[^>]+>", " ", head)) else "on"


# ------------------------------------------------------------------ what to do about it
def find_off(week, cal, pages, first, fresh=()):
    """[(row, why)] the sources prove off, [(row, why)] to look at, and [(row, the dead address, the new one)]."""
    import add_late as A
    off, look, moved = [], [], []
    for e in week:
        if e["date"] < first:
            continue
        src = list(dict.fromkeys(e["sources"]))
        hosts = {host(u) for u in src}
        own = [h for h in hosts if h in cal]
        if own:
            covers, rows = cal[own[0]]
            if dt.date.fromisoformat(e["date"]) in covers and not A.have(e, rows):
                (off if len(hosts) == 1 else look).append((e, "%s has that day without it" % own[0]))
                continue
        mine = {u: pages.get((u, e["date"]), "") for u in src if PAGE.search(u)}
        if "off" in mine.values():
            off.append((e, "its own page says it's off: %s" % next(u for u, s in mine.items() if s == "off")))
        elif mine and set(mine.values()) == {"gone"}:
            again, own_word = A.have(e, [r for r in fresh if r["date"] == e["date"]]), [u for u in mine if VENUE_SITE.search(u)]
            there = [u for u in (again or {}).get("sources", []) if u not in mine and (not own_word or VENUE_SITE.search(u))]
            if there:
                moved += [(e, u, there[0]) for u in mine]
            else:
                (off if own_word or len(mine) == len(src) else look).append((e, "its page is gone: %s" % next(iter(own_word or mine))))
    return off, look, moved


def find_new(rows, week, J, first):
    """[(row, the weekly rows it takes the place of)], and [(row, why)] to look at."""
    import add_late as A
    import special as SP
    add, look = [], []
    weekly = lambda e: J.judge(e)[0].startswith("weekly")
    for r in rows:
        if r["date"] < first or A.have(r, week) or A.have(r, [x for x, _ in add]) or NOT_NEWS.search(r["title"]) or weekly(r):
            continue
        if SP.MANY_DAYS.search(r["title"]) and len({x["date"] for x in rows if x["title"] == r["title"]}) > 1:
            continue  # "New Year's Festival" on five nights: the list has each night under its own name
        day = [e for e in week if e["date"] == r["date"]]
        if bare(r["sources"][0]) in {bare(u) for e in day for u in e["sources"] if PAGE.search(u) or same_place(e, r) and host(u) not in OWN.values()}:
            continue  # the list has it under another title
        if any(A.place(e["venue"]) and A.place(e["venue"]) <= A.words(r.get("description") or "") and near(e["start_time"], r["start_time"]) and A.words(e["title"]) & A.words(r["title"]) for e in day):
            continue  # its own words name a place where the list has it ("Celebrate at Si Se\u00f1or Beach", filed under a street address)
        beside = [e for e in day if same_place(e, r) and near(e["start_time"], r["start_time"])]
        if re.search(r"\d{2,}", r["venue"]):
            look.append((r, "its place is only an address: is it a venue we list under a name?"))
        elif any(not weekly(e) for e in beside):
            look.append((r, "that hour there we have %r: the same night?" % next(e["title"] for e in beside if not weekly(e))))
        else:
            add.append((r, beside))
    return add, look


def own_words(r, raw, replaced):
    """The merge puts two events at one place and hour together, and the longer description wins: Whiskey Kitchen's New Year's
    party came out with the Thursday duo's text. A new row keeps the words of its own page only."""
    old = {bare(u) for e in replaced for u in e["sources"]}
    r = dict(r, sources=[u for u in r["sources"] if bare(u) not in old] or r["sources"])
    mine = next((x for x in raw if x.get("date") == r["date"] and bare(x.get("url")) == bare(r["sources"][0]) and x.get("description")), None)
    if replaced and mine:
        import merge_week as M
        r.update(url=r["sources"][0], description=M.short_desc(mine["description"]))
    return r


def without(picks, ids):
    """The picks file without rows that are off, on both languages' sides; a day's next pick leads when its first is gone."""
    for side in ("days", "days_es"):
        for d, rows in (picks.get(side) or {}).items():
            keep = [x for x in rows if x["id"] not in ids]
            if len(keep) < len(rows) and keep and not any(x.get("top") for x in keep):
                keep[0]["top"] = True
            picks[side][d] = keep
    for side in ("specials", "specials_es"):
        if (picks.get(side) or {}).get("items"):
            picks[side]["items"] = [x for x in picks[side]["items"] if x["id"] not in ids]
    if (picks.get("eotw_es") or {}).get("id") in ids:
        del picks["eotw_es"]   # the Spanish page then shows the one both languages share
    return picks


def write(path, data, like):
    s = json.dumps(data, ensure_ascii=False, indent=1)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write((s.replace("\n", "\r\n") if "\r\n" in like else s) + ("\n" if like.endswith("\n") else ""))


def look(apply):
    """Inside the clean copy: read everything again, compare, and change the list when asked. The last line printed is the result."""
    import week as WK
    days = [d for d in WK.window() if d >= WK.today_pv()]
    first, start = days[0].isoformat(), WK.window()[0].isoformat()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")

    def lane(args):
        r = subprocess.run([sys.executable] + args, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        return args[0], r.returncode, (r.stderr or r.stdout).strip()[-200:]
    jobs = [["scrapers/%s.py" % x] for x in LANES] + [["community_local.py", "--lane", start]]
    with ThreadPoolExecutor(len(jobs)) as box:  # --read: they were just read, for a second look at the same files
        ran = [(j[0], 0, "") for j in jobs] if "--read" in sys.argv else list(box.map(lane, jobs))
    lanes = [x for x, (_, rc, _) in zip(list(LANES) + ["community"], ran) if rc == 0]
    for name, rc, err in ran:
        if rc:
            print("not read: %s (%s)" % (name, err), file=sys.stderr)
    if not lanes:
        raise SystemExit("none of the calendars could be read")
    import add_late as A
    import special as SP
    path = os.path.join(ROOT, "data", "week_events.json")
    text = open(path, encoding="utf-8", newline="").read()
    week, now = json.loads(text), dt.datetime.now(WK.PV_TZ)
    raw = [e for x in lanes for e in json.load(open(os.path.join(ROOT, "data", "week_raw", x + ".json"), encoding="utf-8"))["events"]]
    fresh, _ = A.fresh(lanes, {d.isoformat() for d in days})
    fresh = [r for r in fresh if not started(r, now)]
    ahead = [e for e in week if e["date"] >= first and not started(e, now)]
    ask = sorted({(u, e["date"]) for e in ahead for u in e["sources"] if PAGE.search(u)})
    with ThreadPoolExecutor(8) as box:
        pages = dict(zip(ask, box.map(lambda k: page(*k), ask)))
    off, see, moved = find_off(ahead, calendars(days), pages, first, fresh)
    stay = [e for e in week if e["id"] not in {x["id"] for x, _ in off}]  # what is off makes room for what took its place
    add, more = find_new(fresh, stay, SP.Judge(week + [r for r in fresh if not A.have(r, week)]), first)
    see += more
    pf = os.path.join(ROOT, "data", "picks", start + ".json")
    ptext = open(pf, encoding="utf-8", newline="").read() if os.path.exists(pf) else ""
    picks = json.loads(ptext) if ptext else {}
    main_one = (picks.get("eotw") or {}).get("id")
    see += [(e, "the week's main event! " + w) for e, w in off if e["id"] == main_one]
    off = [(e, w) for e, w in off if e["id"] != main_one]
    if len(off) > MOST_OFF:
        see, off = see + off, []
    if len(add) > MOST_NEW:
        add.sort(key=lambda x: -x[0]["score"])
        see, add = see + [(r, "more than %d new in one morning" % MOST_NEW) for r, _ in add[MOST_NEW:]], add[:MOST_NEW]
    swap = [(e, r) for r, beside in add for e in beside]
    out_ids = {e["id"] for e, _ in off} | {e["id"] for e, _ in swap}
    new = [own_words(r, raw, [e for e in b if e["id"] in out_ids]) for r, b in add]
    for e, old, u in moved:
        e["sources"] = list(dict.fromkeys(u if x == old else x for x in e["sources"]))
        e["url"] = u if e.get("url") == old else e.get("url")
    if apply and (out_ids or new or moved):
        rows = sorted([e for e in week if e["id"] not in out_ids] + new, key=lambda r: (r["date"], r["start_time"] or "99", -r["score"], r["title"]))
        assert len({r["id"] for r in rows}) == len(rows) == len(week) - len(out_ids) + len(new)
        write(path, rows, text)
        if picks:
            write(pf, without(picks, out_ids), ptext)
    sold = []
    if apply:
        before = {e["id"]: e.get("price") for e in json.load(open(path, encoding="utf-8"))}
        lane(["tools/ticket_status.py", "--from", first, "--save"])
        sold = [e for e in json.load(open(path, encoding="utf-8")) if e.get("price") != before.get(e["id"])]
    tell = lambda e: "%s %s | %s | %s" % (e["date"], e.get("time_label") or "", e["title"], e["venue"])
    print("%d rows still to come from %s, %d of their pages opened (%d said nothing), %d calendars read" % (len(ahead), first, len(pages), sum(not s for s in pages.values()), len(lanes) + len(OWN)))
    print(json.dumps({"off": [[tell(e), w] for e, w in off], "instead": [[tell(e), tell(r)] for e, r in swap], "new": [[tell(r), r["sources"][0]] for r in new],
                      "moved": [[tell(e), u] for e, _, u in moved], "sold out": [[tell(e), e["sources"][0]] for e in sold], "look": [[tell(e), w, e["sources"][0]] for e, w in see], "titles": [r["title"] for r in new]}, ensure_ascii=False))
    return 0


# ------------------------------------------------------------------ the morning run
def left(items=None):
    """The private list of things a person has to look at; with items, add the ones it hasn't had."""
    have = json.load(open(LEFT, encoding="utf-8")) if os.path.exists(LEFT) else {"look": []}
    if items is not None:
        today = dt.date.today().isoformat()
        known = {x["key"] for x in have["look"]}
        have["look"] = [x for x in have["look"] if x["what"][:10] >= today] + [
            {"key": "%s-%d" % (today, i), "what": a, "why": b, "url": u, "handled": ""} for i, (a, b, u) in enumerate(items, 1)
            if not any(x["what"] == a and x["why"] == b for x in have["look"]) and "%s-%d" % (today, i) not in known]
        have["read"] = dt.datetime.now().isoformat(timespec="minutes")
        os.makedirs(os.path.dirname(LEFT), exist_ok=True)
        with open(LEFT + ".tmp", "w", encoding="utf-8") as f:
            json.dump(have, f, ensure_ascii=False, indent=1)
        os.replace(LEFT + ".tmp", LEFT)
    return [x for x in have["look"] if not x["handled"]]


def quiet(now):
    """Sunday 11:00 to Monday 00:30: next week waits on its own branch, and a push would stop GitHub's switch at 11:10 PM."""
    return now.weekday() == 6 and now.hour >= 11 or now.weekday() == 0 and (now.hour, now.minute) < (0, 30)


def main():
    import take_submissions as TS
    import week as WK
    put = "--publish" in sys.argv
    if put and quiet(dt.datetime.now(WK.PV_TZ)):
        print("still on: skipped, next week is about to go up")
        return 0
    TS.fresh_copy()
    if "--here" in sys.argv:  # this file as it is here, before it is on GitHub
        shutil.copy2(os.path.abspath(__file__), os.path.join(TS.LATE, "tools"))
    monday = TS.monday()
    rc, out, err = TS.step(["tools/still_on.py", "--look"] + (["--apply"] if put else []), monday, "", 1200)
    if rc:
        print("still on: FAILED, " + (err or out)[-400:])
        return 1
    if err:
        print(err[-600:])
    got = json.loads(out.splitlines()[-1])
    print(out.splitlines()[-2])
    for k in KINDS + ("look",):
        for x in got[k]:
            print("  %-8s %s" % (k, "  <-  ".join(x)))
    n = {k: len(got[k]) for k in KINDS + ("look",)}
    line = ", ".join("%d %s" % (v, k) for k, v in n.items())
    if not put:
        print("still on: %s (nothing changed on the site)" % line)
        return 0
    left(got["look"])
    if not any(n[k] for k in KINDS):
        print("still on: nothing to change, %d to look at" % n["look"])
        return 0
    ok, what = TS.put_up(monday, "This week, read again at every venue: %s" % ", ".join("%d %s" % (n[k], k) for k in KINDS if n[k]))
    if ok and what.startswith("live"):
        for a in glob.glob(os.path.join(TS.LATE, "data", "week_raw", "*.json")):  # so the next build here says when the calendars were read
            b = os.path.join(TS.HERE, "data", "week_raw", os.path.basename(a))
            if os.path.exists(b) and week_of(a) == week_of(b):
                shutil.copy2(a, b)
        if got["titles"]:
            print("on pvgays.com now: %s" % ("; ".join(TS.live(got["titles"])) or "NOT SEEN YET"))
    print("still on: %s, %s, %s" % ("PUT RIGHT" if ok else "NOT PUBLISHED", line, what))
    return 0 if ok else 1


def week_of(path):
    """The Monday most of a file's rows belong to."""
    ds = [e["date"] for e in json.load(open(path, encoding="utf-8"))["events"] if re.match(r"\d{4}-\d\d-\d\d$", e.get("date") or "")]
    ms = [(dt.date.fromisoformat(d) - dt.timedelta(days=dt.date.fromisoformat(d).weekday())).isoformat() for d in ds]
    return max(set(ms), key=ms.count) if ms else ""


def selftest():
    D = dt.date
    row = lambda t, v, d, h, u, **k: dict(dict(title=t, venue=v, date=d, start_time=h, time_label=h, description="", sources=[u] if isinstance(u, str) else u, id="%s-%s" % (d, t), score=5), **k)
    EAGLE, JET, G = "https://eaglepuertovallarta.com/en/schedule", "https://fareharbor.com/embeds/book/jetsprivateboattours/items/97393/calendar/", "https://www.gayguidevallarta.com/calendar/event/"
    W = [row("Yoga for Beginners with Christopher", "Eagle Puerto Vallarta", "2027-01-02", "12:00", EAGLE), row("Red Room Disco Night", "Eagle Puerto Vallarta", "2027-01-02", "21:00", EAGLE), row("Sunday Funday", "Eagle Puerto Vallarta", "2027-01-03", "16:00", EAGLE),
         row("Jet's Public Naked Beach Tour", "Jet's Naked Beach Tour", "2027-01-02", "11:00", JET), row("Jet's Public Naked Beach Tour", "Jet's Naked Beach Tour", "2027-01-03", "11:00", JET),
         row("The Acoustic Duo - Jordan & Dashs", "Whiskey Kitchen", "2026-12-31", "20:00", G + "11521"), row("New Year's Eve countdown with Tia Gloria", "STUDS Bear & Leather Bar", "2026-12-31", "21:00", "https://outandaboutpv.com/x"),
         row("New Year's Eve party at Playroom", "Playroom PV", "2026-12-31", "19:00", "https://www.instagram.com/reel/DhgW/"), row("Shangela", "The Palm Cabaret and Bar", "2027-01-01", "19:00", "https://thepalmcabaret.com/event/shangela-9/")]
    cal = {"eaglepuertovallarta.com": ({D(2027, 1, 2), D(2027, 1, 3)}, [row("Yoga for Beginners with Christopher", "Eagle Puerto Vallarta", "2027-01-02", "12:00", EAGLE), row("After DDark with DJ DubbulDee", "Eagle Puerto Vallarta", "2027-01-02", "21:00", EAGLE), row("Sunday Funday", "Eagle Puerto Vallarta", "2027-01-03", "16:00", EAGLE)]),
           "fareharbor.com": ({D(2026, 12, 31), D(2027, 1, 1), D(2027, 1, 2), D(2027, 1, 3)}, [row("Jet's Public Naked Beach Tour (men only)", "Jet's Naked Beach Tour", "2027-01-02", "11:00", JET)])}
    off, see, _ = find_off(W, cal, {}, "2026-12-30")
    PALM = "https://thepalmcabaret.com/event/shangela-9/"
    names = lambda x: sorted((e["title"], e["date"]) for e, _ in x)

    class J:  # what the week's judge says, without its files
        def judge(self, e):
            return ("weekly show", "") if re.search(r"Acoustic Duo|On Rotation", e["title"]) else ("unproven", "")
    F = [row("New Year\u2019s Eve PreParty", "Whiskey Kitchen", "2026-12-31", "20:00", [G + "11573", G + "11521"], description="the duo's words, and longer"), row("After DDark with DJ DubbulDee", "Eagle Puerto Vallarta", "2027-01-02", "21:00", EAGLE),
         row("STUDS New Year\u2019s Countdown Party", "STUDS Bear & Leather Bar", "2026-12-31", "21:00", G + "2"), row("Holiday Hours", "Whiskey Kitchen", "2027-01-01", "09:00", G + "3"), row("Live DJ: On Rotation", "El So\u00f1ador", "2026-12-31", "22:00", G + "4"),
         row("New Year's Eve Party - Fiesta", "Amapas 114C, Zona Rom\u00e1ntica", "2026-12-31", "18:00", "https://allevents.in/x")] + [row("Mantamar New Year\u2019s Festival", "Mantamar Beach Club", d, "23:00", "https://gaypv.com/y") for d in ("2026-12-31", "2027-01-01")]
    add, more = find_new(F, [e for e in W if e["id"] not in {x["id"] for x, _ in off}], J(), "2026-12-30")
    party = own_words(add[0][0], [dict(date="2026-12-31", url=G + "11573", description="Fernanda & Carlos play from 8 to 10.")], add[0][1])
    P = without({"days": {"2027-01-02": [{"id": "a", "top": True}, {"id": "b", "top": False}]}, "specials": {"items": [{"id": "a"}, {"id": "c"}]},
                 "days_es": {"2027-01-02": [{"id": "b", "top": True}, {"id": "a", "top": False}]}, "specials_es": {"items": [{"id": "a"}, {"id": "b"}]}, "eotw_es": {"id": "a"}}, {"a"})
    ok = [("the Eagle's old Saturday and the boat that doesn't run are off, the rest stays", names(off) == [("Jet's Public Naked Beach Tour", "2027-01-03"), ("Red Room Disco Night", "2027-01-02")] and not see),
          ("a calendar that can't be read proves nothing", find_off(W, {}, {}, "2026-12-30") == ([], [], [])),
          ("a day the calendar doesn't cover proves nothing", find_off(W, {"eaglepuertovallarta.com": (set(), [])}, {}, "2026-12-30") == ([], [], [])),
          ("a page that says cancelled takes its row off", names(find_off(W, {}, {("https://thepalmcabaret.com/event/shangela-9/", "2027-01-01"): "off"}, "2026-12-30")[0]) == [("Shangela", "2027-01-01")]),
          ("a page that is gone takes its row off", names(find_off(W, {}, {("https://thepalmcabaret.com/event/shangela-9/", "2027-01-01"): "gone"}, "2026-12-30")[0]) == [("Shangela", "2027-01-01")]),
          ("the venue's own page being gone beats a guide that still lists it", names(find_off(W, {}, {(PALM, "2027-01-01"): "gone"}, "2026-12-30", [row("Shangela", "The Palm Cabaret and Bar", "2027-01-01", "19:00", "https://showmepv.com/events/shangela")])[0]) == [("Shangela", "2027-01-01")]),
          ("a page that moved gets its new address", [(o, n) for _, o, n in find_off(W, {}, {(PALM, "2027-01-01"): "gone"}, "2026-12-30", [row("Shangela", "The Palm Cabaret and Bar", "2027-01-01", "19:00", PALM.replace("-9", "-10"))])[2]] == [(PALM, PALM.replace("-9", "-10"))]),
          ("a show that has begun is left alone", started(W[5], dt.datetime(2026, 12, 31, 20, 5)) and not started(W[5], dt.datetime(2026, 12, 31, 5, 50))),
          ("yesterday is left alone", not find_off(W, cal, {}, "2027-01-04")[0]),
          ("New Year's Eve takes the place of the Thursday duo", [(r["title"], [e["title"] for e in b]) for r, b in add][:1] == [("New Year\u2019s Eve PreParty", ["The Acoustic Duo - Jordan & Dashs"])]),
          ("the new row keeps its own page's words", party["description"].startswith("Fernanda") and party["sources"] == [G + "11573"]),
          ("hours, a DJ who plays every week and a festival's name are not new", [r["title"] for r, _ in add[1:]] == ["After DDark with DJ DubbulDee"]),
          ("a place that is only an address is looked at", [r["title"] for r, _ in more] == ["New Year's Eve Party - Fiesta"]),
          ("two one-offs at one hour are looked at", [r["title"] for r, _ in find_new([row("Tina Burner", "Coco Cabaret", "2027-01-01", "19:30", G + "7")], [row("Hedda Lettuce", "Coco Cabaret", "2027-01-01", "19:00", G + "8")], J(), "2026-12-30")[1]] == ["Tina Burner"]),
          ("cancelled in the page's data", says('{"startDate":"2027-01-01T19:00","eventStatus":"https://schema.org/EventCancelled"}', "2027-01-01") == "off"),
          ("another date's cancellation isn't ours", says('{"startDate":"2027-01-09T19:00","eventStatus":"https://schema.org/EventCancelled"}', "2027-01-01") == "on"),
          ("free cancellation is not a cancellation", says("<title>Sunset cruise, free cancellation</title>", "2027-01-01") == "on"),
          ("a cancelled title", says("<title>CANCELLED: Bingo</title><h1>Bingo</h1>", "2027-01-01") == "off"),
          ("the day's next pick leads when the first is off", P["days"]["2027-01-02"] == [{"id": "b", "top": True}] and P["specials"]["items"] == [{"id": "c"}]),
          ("a show that is off leaves the Spanish side too", P["days_es"]["2027-01-02"] == [{"id": "b", "top": True}] and P["specials_es"]["items"] == [{"id": "b"}] and "eotw_es" not in P),
          ("no push while next week waits to go up", quiet(dt.datetime(2027, 1, 3, 12)) and quiet(dt.datetime(2027, 1, 4, 0, 10)) and not quiet(dt.datetime(2027, 1, 3, 6)) and not quiet(dt.datetime(2027, 1, 4, 6)))]
    for n, g in ok:
        print("ok  " if g else "FAIL", n)
    print("still_on: %d of %d right" % (sum(bool(g) for _, g in ok), len(ok)))
    return 0 if all(g for _, g in ok) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--look" in sys.argv:
        sys.exit(look("--apply" in sys.argv))
    if "--left" in sys.argv:
        open_ones = left()
        for x in open_ones:
            print("%s | %s | %s | %s" % (x["key"], x["what"], x["why"], x["url"]))
        print("%d to look at" % len(open_ones))
        sys.exit(0)
    if "--handled" in sys.argv:
        k, words = sys.argv[sys.argv.index("--handled") + 1:][:2]
        d = json.load(open(LEFT, encoding="utf-8"))
        hit = [x for x in d["look"] if x["key"] == k]
        for x in hit:
            x["handled"] = words
        json.dump(d, open(LEFT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("handled: %d" % len(hit))
        sys.exit(0 if hit else 1)
    sys.exit(main())
