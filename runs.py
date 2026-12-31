"""When did each show open, and when does it close? (2026-12-30)

The owner: "I'm okay with new shows. I want them to be on there if they're brand new, this is the first weekend", and of
a show near its end, "we should highlight that it's last chance". special.py could not tell either one. Its memory starts
on December 14, so a show in its second month looked like a short run and a last night looked like any other Wednesday.

Every date here is the venue's own, and public:
  * The Palm and Coco Cabaret list every date of a show on their calendars, past ones too (The Events Calendar, JSON).
  * Act2PV links each show to its ticket page, and that page has the run's first and last date. The words on Act2PV's own
    list go stale: on December 30 it still said "only 2 shows remaining" for a show that closed that night.

"Last" means the last date the venue has on sale. A run can be extended, so the copy says "last date on the calendar",
never "closed for good". The final two weeks of a calendar are never called last: the next month may not be posted yet.

  python runs.py --refresh      read them again (kept 20 hours; one request at a time per site, sites side by side)
  daily()                       the stories' re-read: at most once a day, and it never raises
  python runs.py [2027-01-04]   that week's openings, last dates and short runs
  python runs.py --selftest     no network
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "data", "runs.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
STAGES = {"coco-cabaret.com": "Coco Cabaret", "thepalmcabaret.com": "The Palm Cabaret and Bar"}
FRESH_HOURS, EDGE_DAYS = 20, 14
WD = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
D = dt.date.fromisoformat


# ---------------------------------------------------------------- reading
def get(url: str) -> str:
    for n in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40).read().decode("utf-8", "replace")
        except Exception:
            if n == 2:
                raise
            time.sleep(4 * (n + 1))


def season(today: dt.date) -> tuple:
    """October to May: the cabaret season the calendars are booked in."""
    y = today.year if today.month >= 8 else today.year - 1
    return dt.date(y, 10, 1), dt.date(y + 1, 7, 31)


def stage(host: str, today: dt.date) -> list:
    """Every date of every show on one theatre's own calendar."""
    a, b = season(today)
    shows, page, pages = {}, 1, 1
    while page <= pages and page <= 30:
        j = json.loads(get(f"https://{host}/wp-json/tribe/events/v1/events?start_date={a}&end_date={b}&per_page=50&page={page}"))
        pages = int(j.get("total_pages") or 1)
        for e in j.get("events", []):
            t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", e["title"]))).strip()
            shows.setdefault(t, set()).add(e["start_date"][:10])
        page += 1
    return [{"venue": STAGES[host], "title": t, "dates": sorted(d)} for t, d in sorted(shows.items())]


def ticket_run(page: str) -> tuple:
    """(first day, last day) from a ticket page's own event markup, or (None, None)."""
    for m in re.findall(r"<script[^>]+ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            j = json.loads(m)
        except ValueError:
            continue
        for x in j if isinstance(j, list) else [j]:
            if isinstance(x, dict) and x.get("startDate") and x.get("endDate"):
                return x["startDate"][:10], x["endDate"][:10]
    return None, None


def show_name(page: str) -> str:
    """The page's own title, unless its first heading names another show: on 2026-12-30 three Act2PV pages still carried the title of
    the page they were copied from, so Totally 80's was filed as the Dolly Parton tribute and lost its opening night."""
    import special as SP
    text = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
    t = text((re.findall(r"<title>(.*?)</title>", page, re.S) or [""])[0]).split("|")[0].strip()
    head = next((h for h in map(text, re.findall(r"<h[1-3][^>]*>(.*?)</h[1-3]>", page, re.S)) if h), "")
    words = lambda x: {w for w in SP.fold(x).split() if len(w) > 2}
    return head if head and words(head) and not words(head) & words(t) else t


def act2(old: dict) -> list:
    """Act2PV: its show list says which weekdays, each show's ticket page says from when to when."""
    import special as SP
    page = get("https://act2pv.com/shows/")
    said = {SP.fold(s["title"]): s for s in SP.parse_act2(page, dt.date.today())}
    links, out = re.findall(r'<a[^>]+href="(https://act2pv\.com/shows/[^"/]+/)"[^>]*>(?:\s|<[^>]+>)*get tickets', page, re.I), []
    # Two sites, one request at a time on each, side by side: the show pages here, the ticket pages on the other thread.
    pages, tickets = [], {}
    with ThreadPoolExecutor(1) as box:
        for u in dict.fromkeys(links):
            show = get(u)
            m = re.search(r"eventId['\"]?\s*:\s*['\"]?(\d{9,})", show)
            if m:
                tickets[u] = box.submit(lambda i=m.group(1): ticket_run(get(f"https://www.eventbrite.com/e/{i}")))
            pages.append((u, show, m))
    for u, show, m in pages:
        t = show_name(show)
        first, last = tickets[u].result() if u in tickets else (None, None)
        s = said.get(SP.fold(t)) or next((v for k, v in said.items() if SP.same((frozenset(k.split()), "x"), (frozenset(SP.fold(t).split()), "x"))), {})
        if s.get("dates"):
            dates = s["dates"]
        elif first and last and s.get("weekdays"):
            a, b = D(first), D(last)
            dates = [d.isoformat() for d in (a + dt.timedelta(n) for n in range((b - a).days + 1)) if d.weekday() in s["weekdays"] or d in (a, b)]
        else:
            dates = [x for x in dict.fromkeys((first, last)) if x]
        if t and dates:
            out.append({"venue": "Act2PV", "title": t, "dates": dates, "url": u, "tickets": m and f"https://www.eventbrite.com/e/{m.group(1)}"})
    return out


def read_file() -> dict:
    return json.load(open(FILE, encoding="utf-8")) if os.path.exists(FILE) else {"read": {}, "shows": []}


def write_file(data: dict) -> None:
    """Whole or not at all: the stories read this file while the build writes it."""
    tmp = f"{FILE}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=0)
    os.replace(tmp, FILE)


def refresh(force=False) -> dict:
    """Read the three theatres again. A theatre that can't be read, or comes back half empty, keeps its last good list.
    "trouble" in the answer (never in the file) names the theatres that failed this time."""
    old = read_file()
    now, today = time.time(), dt.date.today()
    jobs = {h: (lambda h=h: stage(h, today)) for h in STAGES}
    jobs["act2pv.com"] = lambda: act2(old)
    due = [h for h in jobs if force or now - old["read"].get(h, 0) > FRESH_HOURS * 3600]

    def one(h):
        had = [s for s in old["shows"] if s.get("host") == h]
        try:
            got = [dict(s, host=h) for s in jobs[h]()]
        except Exception as ex:
            return h, had, f"not read ({type(ex).__name__}), keeping {len(had)} shows"
        if len(got) < max(5, len(had) // 2):
            return h, had, f"only {len(got)} shows, which looks wrong; keeping {len(had)}"
        return h, got, ""
    failed = []
    with ThreadPoolExecutor(3) as ex:
        for h, shows, trouble in ex.map(one, due):
            old["shows"] = [s for s in old["shows"] if s.get("host") != h] + shows
            if trouble:
                failed.append(f"{h} {trouble}")
                print("runs:", h, trouble, file=sys.stderr)
            else:
                old["read"][h] = now
    if due:
        old["shows"].sort(key=lambda s: (s["venue"], s["title"]))
        write_file(old)
    return dict(old, trouble=failed)


def daily(timeout=150) -> str:
    """Before a story is drawn: labels go stale (a "last date" can get more dates). Asks the theatres at most once a day,
    in a process of its own with a deadline, and never raises. Returns "" or what went wrong."""
    stamp = FILE + ".tried"
    try:
        if os.environ.get("PV_NO_REFRESH") or (os.path.exists(stamp) and time.time() - os.path.getmtime(stamp) < FRESH_HOURS * 3600):
            return ""
        open(stamp, "w").close()
        p = subprocess.run([sys.executable, os.path.abspath(__file__), "--refresh"], capture_output=True, text=True, errors="replace", timeout=timeout)
        said = "" if p.returncode == 0 else (p.stderr.strip().splitlines() or ["exit %d" % p.returncode])[-1]
    except Exception as ex:
        said = f"{type(ex).__name__}"
    if said:
        print("!!! SHOW CALENDARS NOT RE-READ (%s): labels come from the last good read" % said, file=sys.stderr)
    return said


# ---------------------------------------------------------------- what one night is in its run
def monday(d: dt.date) -> dt.date:
    return d - dt.timedelta(d.weekday())


class Runs:
    def __init__(self, data=None):
        if data is None:
            data = json.load(open(FILE, encoding="utf-8")) if os.path.exists(FILE) else {"shows": []}
        import special as SP
        self.SP, self.by, self.end = SP, {}, {}
        for s in data["shows"]:
            v = SP.key("", s["venue"])[1]
            self.by.setdefault(v, []).append((SP.fold(s["title"]), SP.key(s["title"], s["venue"]), s["dates"]))
            self.end[v] = max(self.end.get(v, ""), s["dates"][-1])

    def elsewhere(self, title: str, venue: str) -> list:
        """The same show's dates on another stage we read. 2026-12-31: Beyond the Sea played The Palm on December 28 and opens at
        Act2PV on January 9, so to a local that Saturday is no opening. One title must hold every word of the other: two shows by
        one singer are two shows."""
        k = self.SP.key(title, venue)
        return sorted({d for v, rows in self.by.items() if v != k[1] for _, kk, ds in rows for d in ds
                       if min(len(k[0]), len(kk[0])) >= 2 and (k[0] <= kk[0] or kk[0] <= k[0])})

    def covers(self, venue: str) -> bool:
        return self.SP.key("", venue)[1] in self.by

    def dates(self, title: str, venue: str, date: str) -> list:
        """All the dates of this show. The exact title first; another source's spelling only if the show plays that day."""
        k = self.SP.key(title, venue)
        rows = self.by.get(k[1], [])
        for t, _, ds in rows:
            if t == self.SP.fold(title) and date in ds:
                return ds
        near = [(len(k[0] & kk[0]), ds) for _, kk, ds in rows if date in ds and self.SP.same(k, kk)]
        return max(near, key=lambda x: x[0])[1] if near else []

    def off(self, title: str, venue: str, date: str) -> list:
        """The show's real dates when its theatre isn't staging it that night, else []. 2026-12-30: we listed Walk Like a Man
        at Act2PV a week before it opened, and next week's list had four shows on nights their theatres don't have them."""
        k = self.SP.key(title, venue)
        rows = self.by.get(k[1], [])
        if not rows or self.dates(title, venue, date):
            return []
        known = [(t == self.SP.fold(title), len(k[0] & kk[0]), ds) for t, kk, ds in rows if t == self.SP.fold(title) or self.SP.same(k, kk)]
        if known:
            return max(known, key=lambda x: x[:2])[2]
        # The Palm and Coco sell every show from their own calendar. Act2PV's free piano-bar nights have no ticket page, so no verdict there.
        full = {self.SP.key("", v)[1] for v in STAGES.values()}
        return ["never"] if k[1] in full and any(date in ds for _, _, ds in rows) else []

    def moment(self, title: str, venue: str, date: str) -> dict | None:
        """What this night is in the show's run, or None when no calendar we read has the show."""
        ds = self.dates(title, venue, date)
        if not ds:
            return None
        d, first, last, n = D(date), D(ds[0]), D(ds[-1]), len(ds)
        gaps = [abs((d - D(x)).days) for x in ds if x != date]
        sure = (D(self.end[self.SP.key("", venue)[1]]) - last).days >= EDGE_DAYS  # the calendar goes on without this show
        left = sum(x > date for x in ds)
        out = {"n": n, "number": ds.index(date) + 1, "left": left, "first": ds[0], "last": ds[-1]}
        if n == 1:
            kind = "one night"
        elif sure and left == 0:
            kind = "last night"
        elif d == first:
            kind = "opening night"
        elif monday(first) == monday(d):
            kind = "opening week"
        elif sure and monday(last) == monday(d):
            kind = "last week"
        elif n <= 3:
            kind = "short run"
        elif min(gaps) >= 21:
            kind = "once a month"
        elif sure and (last - d).days <= 14:
            kind = "closing soon"
        else:
            kind = "running"
        other = self.elsewhere(title, venue)
        moved = other and {"one night": True, "opening night": other[0] < ds[0], "opening week": other[0] < ds[0], "last night": other[-1] > ds[-1]}.get(kind)
        return dict(out, kind=kind, **({"moved": True} if moved else {}))


# The tag printed on a card: what a person who lives here can't see next week. Regular shows get no tag at all.
MON_EN = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MON_ES = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def tag(m: dict | None, lang="en") -> str:
    """"Last date on sale", never "last chance" alone: the Palm and Coco added more dates after 11 of 36 "last" ones (2026-12-30)."""
    if not m:
        return ""
    en, d = lang == "en", D(m["last"])
    if m["kind"] == "short run":
        return f"{m['n']} nights only" if en else f"Solo {m['n']} noches"
    if m["kind"] in ("last week", "closing soon"):
        return f"Closes {MON_EN[d.month - 1]} {d.day}" if en else f"Termina el {d.day} de {MON_ES[d.month - 1]}"
    if m.get("moved"):
        return {"one night": ("One night here", "Aqu\u00ed, solo una noche"), "opening night": ("First night here", "Primera noche aqu\u00ed"),
                "opening week": ("First week here", "Primera semana aqu\u00ed"), "last night": ("Last date here", "\u00daltima fecha aqu\u00ed")}[m["kind"]][0 if en else 1]
    return {"one night": ("One night only", "Solo una noche"), "opening night": ("Opening night", "Noche de estreno"),
            "opening week": ("Opening week", "Semana de estreno"), "last night": ("Last date on sale", "\u00daltima fecha a la venta"),
            "once a month": ("Once a month", "Una vez al mes")}.get(m["kind"], ("", ""))[0 if en else 1]


def selftest() -> int:
    wk = lambda a, n, step=7: [(D(a) + dt.timedelta(i * step)).isoformat() for i in range(n)]
    data = {"shows": [
        {"venue": "Coco Cabaret", "title": "Humans: Bodies Within", "dates": wk("2026-11-11", 8)},
        {"venue": "Coco Cabaret", "title": "Mama Tits &#038; The Underwires", "dates": wk("2026-11-28", 23)},
        {"venue": "Coco Cabaret", "title": "Don\u2019t Cry For Me Argentina", "dates": ["2026-11-29", "2027-01-03", "2027-02-07", "2027-03-07", "2027-04-04"]},
        {"venue": "Coco Cabaret", "title": "Levi Kreis \u2013 Home for the Holidays", "dates": ["2026-12-23", "2026-12-28"]},
        {"venue": "Coco Cabaret", "title": "New Year\u2019s Eve with  Levi Kreis", "dates": ["2026-12-31"]},
        {"venue": "Coco Cabaret", "title": "The Vampire", "dates": wk("2026-11-30", 7)},
        {"venue": "The Palm Cabaret and Bar", "title": "Raja", "dates": wk("2027-01-06", 6)},
        {"venue": "The Palm Cabaret and Bar", "title": "KEiiNO", "dates": ["2027-01-24", "2027-01-25"]},
        {"venue": "The Palm Cabaret and Bar", "title": "Sutton Lee Seymour: Sasshole", "dates": sorted(wk("2026-12-01", 18) + wk("2026-12-04", 17))}]}
    R = Runs(data)
    cases = [("Humans: Bodies Within", "Coco Cabaret", "2026-12-30", "last night"), ("Humans: Bodies Within", "Coco Cabaret", "2026-12-23", "closing soon"),
             ("Humans: Bodies Within", "Coco Cabaret", "2026-12-09", "running"), ("Humans: Bodies Within", "Coco Cabaret", "2026-11-11", "opening night"),
             ("Mama Tits & The Underwires: Sweet Release", "Coco Cabaret", "2027-01-02", "running"),
             ("Don't Cry For Me Argentina", "Coco Cabaret", "2027-01-03", "once a month"),
             ("New Year\u2019s Eve with Levi Kreis", "Coco Cabaret", "2026-12-31", "one night"),
             ("Levi Kreis - Home for the Holidays", "Coco Cabaret", "2026-12-28", "last night"),
             ("The Vampire", "Coco Cabaret", "2027-01-11", "last night"), ("The Vampire", "Coco Cabaret", "2027-01-04", "closing soon"),
             ("Raja", "The Palm Cabaret & Bar", "2027-01-06", "opening night"), ("Raja", "The Palm Cabaret & Bar", "2027-02-10", "last night"),
             ("KEiiNO", "The Palm Cabaret and Bar", "2027-01-24", "opening night"),
             ("Sutton Lee Seymour: Sasshole", "The Palm Cabaret and Bar", "2026-12-04", "opening week"),
             ("Sutton Lee Seymour: Sasshole", "The Palm Cabaret and Bar", "2027-03-30", "running"),  # the calendar's own last day proves nothing
             ("Trivia", "STUDS Bear & Leather Bar", "2027-01-04", None), ("Raja", "The Palm Cabaret & Bar", "2027-01-07", None)]
    bad = [(t, d, w, g) for t, v, d, w in cases for g in [(R.moment(t, v, d) or {}).get("kind")] if g != w]
    offs = [("Raja", "The Palm Cabaret & Bar", "2027-01-07", "2027-01-06"), ("Raja", "The Palm Cabaret & Bar", "2027-01-06", None), ("The Vampire", "Coco Cabaret", "2026-12-30", "2026-11-30"),
            ("Madonna Tribute Starring Waleska", "Coco Cabaret", "2026-12-30", "never"), ("Madonna Tribute Starring Waleska", "Coco Cabaret", "2027-05-02", None), ("Trivia", "STUDS Bear & Leather Bar", "2027-01-04", None)]
    bad += [("off", t, d, w) for t, v, d, w in offs if (R.off(t, v, d) or [None])[0] != w]
    page = '<script type="application/ld+json">{"@type":"WebPage"}</script><script type="application/ld+json">{"startDate":"2026-11-25T19:30:00-06:00","endDate":"2026-12-30T21:00:00-06:00"}</script>'
    if ticket_run(page) != ("2026-11-25", "2026-12-30") or ticket_run("<p>x</p>") != (None, None):
        bad.append(("ticket page", "", "Nov 25 to Dec 30", ticket_run(page)))
    copied = "<title>A VERY GAGA HOLIDAY | ACT2PV PUERTO VALLARTA</title><h1></h1><h2>ZO\u00cb WITH A Z</h2><h2>Zo\u00eb Lewis</h2>"
    own = "<title>A DOLLY PARTON TRIBUTE STARRING VANCIE VEGA | ACT2PV</title><h2>A DOLLY PARTON TRIBUTE</h2>"
    if (show_name(copied), show_name(own)) != ("ZO\u00cb WITH A Z", "A DOLLY PARTON TRIBUTE STARRING VANCIE VEGA"):
        bad.append(("show name", show_name(copied), show_name(own), "the heading, then the title"))
    m = R.moment("The Vampire", "Coco Cabaret", "2027-01-04")
    if (tag(m), tag(m, "es"), tag(R.moment("Humans: Bodies Within", "Coco Cabaret", "2026-12-30"), "es"), tag(R.moment("Humans: Bodies Within", "Coco Cabaret", "2026-12-09"))) != \
            ("Closes Jan 11", "Termina el 11 de ene", "\u00daltima fecha a la venta", ""):
        bad.append(("tags", tag(m), tag(m, "es"), ""))
    # Beyond the Sea moved house; two shows by one band did not.
    two = Runs({"shows": [{"venue": "The Palm Cabaret and Bar", "title": "Sol Rose in Beyond the Sea\u2026 and Beyond!", "dates": ["2026-12-28"]},
                          {"venue": "Act2PV", "title": "BEYOND THE SEA AND BEYOND", "dates": wk("2027-01-09", 4)},
                          {"venue": "The Palm Cabaret and Bar", "title": "Circoncierto by Tromba Vetusta", "dates": wk("2026-11-14", 13)},
                          {"venue": "Coco Cabaret", "title": "ODA by Tromba Vetusta", "dates": wk("2026-12-10", 8)}]})
    got = [tag(two.moment(t, v, d), l) for t, v, d, l in (("Beyond The Sea..and Beyond", "Act2PV", "2027-01-09", "en"), ("Beyond The Sea..and Beyond", "Act2PV", "2027-01-09", "es"),
                                                          ("Sol Rose in Beyond the Sea", "The Palm Cabaret and Bar", "2026-12-28", "en"), ("ODA by Tromba Vetusta", "Coco Cabaret", "2026-12-10", "en"))]
    if got != ["First night here", "Primera noche aqu\u00ed", "One night here", "Opening night"]:
        bad.append(("moved house", got, "", ""))
    for b in bad:
        print("WRONG", b)
    print(f"runs selftest: {len(cases) + len(offs) + 4 - len(bad)} of {len(cases) + len(offs) + 4} right")
    return 1 if bad else 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    if "--refresh" in sys.argv:
        d = refresh(force="--force" in sys.argv)
        print("runs:", len(d["shows"]), "shows,", sum(len(s["dates"]) for s in d["shows"]), "dates,",
              ", ".join(f"{h} read {dt.datetime.fromtimestamp(t):%b %d %H:%M}" for h, t in sorted(d["read"].items())))
        return 1 if d["trouble"] or len(d["read"]) < 3 else 0
    day = next((D(a) for a in sys.argv[1:] if re.fullmatch(r"\d{4}-\d\d-\d\d", a)), dt.date.today())
    a = monday(day)
    data = json.load(open(FILE, encoding="utf-8"))
    R = Runs(data)
    for s in sorted(data["shows"], key=lambda s: s["dates"][0]):
        for d in s["dates"]:
            if a <= D(d) <= a + dt.timedelta(6):
                m = R.moment(s["title"], s["venue"], d)
                if m["kind"] != "running":
                    print(d, m["kind"].ljust(14), tag(m).ljust(16), f"{m['number']} of {m['n']}".ljust(9), s["title"][:60], "|", s["venue"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
