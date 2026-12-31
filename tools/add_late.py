"""Add what a running week lacks, and never take anything off it.

Events get announced midweek, on Facebook most of all. A full merge in the middle of the week is the wrong tool: the raw files
on disk are often next week's already, and on 2026-12-30 a merge like that dropped 149 events. This one merges only the fresh
lanes you name, compares each row with the list that is live, and appends the ones the list doesn't have.

  python tools/add_late.py --week 2026-12-28 --lanes town,burly,aggregators     show what the list lacks, numbered
  python tools/add_late.py --week 2026-12-28 --lanes town --add 1,4,7           add those rows (or --add all)
  python tools/add_late.py --week 2026-12-28 --lanes posts                      the events read by hand (data/venue_posts.json)
  python tools/add_late.py --selftest

A lane file counts only for the days of --week, and only from today on. Then: picks.py --check, build_site.py, the checks.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def arg(name, default=""):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


WEEK = arg("--week")
if WEEK:
    os.environ["PV_WEEK_START"] = WEEK
import acts  # noqa: E402
import week as WK  # noqa: E402

LIST = os.path.join(ROOT, "data", "week_events.json")
SMALL = set("the and for with las los del por con una from your puerto vallarta live show shows night tribute starring".split())
HOLIDAY = set("new year years eve nye day party 2026 2027 fiesta celebration festival dinner happy hour".split())


@lru_cache(None)
def words(s):
    return {w.rstrip("s") for w in acts.fold(s).split() if len(w) > 2 and w not in SMALL}


@lru_cache(None)
def place(s):
    return words(s) - {"bar", "club", "cabaret", "hotel", "resort", "restaurant", "lounge", "beach", "cantina"}


def minutes(t):
    return int(t[:2]) * 60 + int(t[3:5]) if t else None


def have(row, week):
    """The event on the list that is already this one, or None."""
    a = words(row["title"]) - place(row["venue"])
    strong = {w for w in a if w not in {h.rstrip("s") for h in HOLIDAY}}
    for e in week:
        if e["date"] != row["date"]:
            continue
        b = words(e["title"]) | words(e.get("description", "")[:240])
        t0, t1 = minutes(row.get("start_time")), minutes(e.get("start_time"))
        near = t0 is None or t1 is None or abs(t0 - t1) <= 60
        same_place = bool(place(row["venue"]) & (place(e["venue"]) | place(e["title"]))) or bool(place(e["venue"]) & place(row["title"]))
        if strong:
            hit = len(strong & b) / len(strong)
            if hit >= 0.99 and len(strong) >= 2 or same_place and hit >= 0.5:
                return e
        elif same_place and near and a and len(a & words(e["title"])) / len(a) >= 0.5:
            return e
    return None


def fresh(lanes, days):
    """The named lanes' rows for those days, merged into finished rows by merge_week.py on their own."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, "raw")
        os.makedirs(raw)
        n = 0
        for lane in lanes:
            if lane == "posts":  # no file to fetch: the rows are in the repo
                sys.path.insert(0, os.path.join(ROOT, "scrapers"))
                import venue_sites
                d = {"lane": "venue_sites", "events": venue_sites.posted([dt.date.fromisoformat(x) for x in sorted(days)])}
            else:
                d = json.load(open(os.path.join(ROOT, "data", "week_raw", lane + ".json"), encoding="utf-8"))
            ev = [e for e in d["events"] if e.get("date") in days]
            n += len(ev)
            json.dump({"lane": d.get("lane", lane), "events": ev}, open(os.path.join(raw, lane + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
        out = os.path.join(tmp, "merged.json")
        r = subprocess.run([sys.executable, "merge_week.py"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, PV_RAW_DIR=raw, PV_MERGED_OUT=out, PYTHONIOENCODING="utf-8"))
        if r.returncode:
            raise SystemExit("merge_week.py failed: " + (r.stderr or r.stdout)[-600:])
        return json.load(open(out, encoding="utf-8")), n


def main():
    today = WK.today_pv()
    days = [d.isoformat() for d in WK.window() if d >= today]
    text = open(LIST, encoding="utf-8", newline="").read()
    week = json.loads(text)
    if not week or not {e["date"] for e in week} & {d.isoformat() for d in WK.window()}:
        raise SystemExit("data/week_events.json is not the week of %s: nothing to add to" % WK.window()[0])
    rows, n = fresh([x for x in arg("--lanes", "town").split(",") if x], set(days))
    new, seen = [], list(week)
    for r in rows:
        if r["date"] in days and not have(r, seen):
            new.append(r)
            seen.append(r)
    print("%d fresh rows from today to %s, %d finished, %d of them not on the list (%d events)" % (n, days[-1] if days else "-", len(rows), len(new), len(week)))
    for i, r in enumerate(new, 1):
        print("%3d  %s %-7s %-58s | %-26s | %s | %d" % (i, r["date"][5:], r["time_label"], r["title"][:58], r["venue"][:26], r["category"], r["score"]))
    want = arg("--add")
    if not want:
        return 0
    pick = range(1, len(new) + 1) if want == "all" else [int(x) for x in want.split(",")]
    add = [new[i - 1] for i in pick]
    ids = {e["id"] for e in week}
    clash = [r["id"] for r in add if r["id"] in ids]
    if clash:
        raise SystemExit("already on the list: %s" % clash)
    out = sorted(week + add, key=lambda r: (r["date"], r["start_time"] or "99", -r["score"], r["title"]))
    assert len(out) == len(week) + len(add) and all(e in out for e in week)
    body = json.dumps(out, ensure_ascii=False, indent=1)
    open(LIST, "w", encoding="utf-8", newline="").write(body.replace("\n", "\r\n") if "\r\n" in text else body)
    print("added %d, the list went from %d to %d and lost none" % (len(add), len(week), len(out)))
    return 0


def selftest():
    W = [{"date": "2026-12-31", "title": "New Years Eve 2027 Dinner", "venue": "The Top Sky Bar PV", "start_time": "21:00", "description": ""},
         {"date": "2026-12-31", "title": "Happy Hour", "venue": "Nacho Daddy", "start_time": "16:00", "description": "Drink deals"},
         {"date": "2026-12-31", "title": "Uncut XL: New Years Afters with Joshua Ruiz & Cindel", "venue": "Papi PV", "start_time": "04:00", "description": ""},
         {"date": "2026-12-31", "title": "Go-Go's", "venue": "CC Slaughters", "start_time": "00:00", "description": ""}]

    def r(t, v, h, d="2026-12-31"):
        return {"title": t, "venue": v, "start_time": h, "date": d}
    ok = [
        ("the same dinner under a longer name", bool(have(r("New Years Eve 2027 Dinner at The TOP", "The Top Sky Bar PV", "21:00"), W))),
        ("a one-night show isn't the venue's happy hour", have(r("Amy Armstrong's (Pre) New Year's Eve Show", "Nacho Daddy", "19:00"), W) is None),
        ("the party's own name beats a different venue name", bool(have(r("UNCUT XL: New Years Afters with Joshua Ruiz & Cindel", "Amaria The Experience", "04:00"), W))),
        ("a New Year's party isn't the go-go boys", have(r("New Year's Party", "CC Slaughters", "22:00"), W) is None),
        ("another day is another event", have(r("New Years Eve 2027 Dinner", "The Top Sky Bar PV", "21:00", "2027-01-01"), W) is None),
    ]
    for n, good in ok:
        print("ok  " if good else "FAIL", n)
    print("add_late selftest: %d of %d right" % (sum(g for _, g in ok), len(ok)))
    return 0 if all(g for _, g in ok) else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
