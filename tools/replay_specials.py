"""What would the Reel, the home page and each day's lead have shown, and did a weekly night take a special's place?

  python tools/replay_specials.py [--dir <folder of saved <monday>.json weeks>]

It reads the last four weeks, the one being built included. Each week's events come from --dir, else data/week_events.json, else the
newest commit that held that week. From January 4, 2027 a day's three are the ones in the picks file (written first, by an editor); before
that, the ones the rule would pick. Fails (exit 1) when a weekly night was shown while a special was free that day, or when a long run was
shown outside its first and last week. The day's one thing away from the bars and the stages may be a weekly one, as in picks.py --check: a
market, a game night, a class (2027-01-01: this said otherwise, and the Sunday build is told to fix what it names).
"""
import datetime as dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import picks as PK  # noqa: E402
import special as SP  # noqa: E402

FIRST, EDITED = "2026-12-14", "2027-01-04"   # the oldest week with data that can be read back; the first week with edited days
FILE = "data/week_events.json"


def weeks(last, n=4):
    """The last n Mondays up to the week in the file, oldest first."""
    days = [(dt.date.fromisoformat(last) - dt.timedelta(days=7 * k)).isoformat() for k in range(n - 1, -1, -1)]
    return [d for d in days if d >= FIRST]


def of(week, rows):
    return bool(rows) and SP.monday(min(e["date"] for e in rows)) == week


def events_of(week, folder=None):
    # the worktree that builds next week sits beside this one
    for p, say in ([(os.path.join(folder, week + ".json"), "saved copy")] if folder else []) + [
            (os.path.join(HERE, "..", "pvgays-next", FILE), "the next week's worktree")]:
        if os.path.exists(p):
            rows = json.load(open(p, encoding="utf-8"))
            if of(week, rows):
                return rows, say
    rows = SP.events_now()
    if of(week, rows):
        return rows, FILE
    git = lambda *a: subprocess.run(["git", "-C", HERE] + list(a), capture_output=True, encoding="utf-8").stdout
    for c in git("log", "--all", "--format=%h", "--", FILE).split():
        try:
            rows = json.loads(git("show", "%s:%s" % (c, FILE)))
        except ValueError:
            continue
        if of(week, rows):
            return rows, "commit " + c
    return None, "not found"


def free(e, shown, specials, J, used=()):
    """A special that could have had this place: its venue and show aren't on the list already, and it isn't a second bar night or party."""
    ids, full = PK.show_ids(shown + specials), any(map(PK.night, shown))
    venues, shows = {PK.venue_of(o) for o in shown}, {ids[o["id"]] for o in shown}
    return [o for o in specials if PK.venue_of(o) not in venues and ids[o["id"]] not in shows and not (full and PK.night(o))
            and not any(SP.same(SP.key(o["title"], o["venue"]), k) for k in used)]


def away(three, top):
    """[the day's one thing away from bars and stages], which may be a weekly one, unless it leads the day."""
    out = [e for e in three if SP.outing(e) == "out"]
    return out if len(out) == 1 and out[0]["id"] != top else []


def in_the_middle(e, J, week):
    m = J.runs.moment(e["title"], e["venue"], e["date"])
    return bool(m and m["n"] > 3 and m["kind"] != "once a month" and week not in (SP.monday(m["first"]), SP.monday(m["last"])))


def replay(week, events):
    J = SP.Judge(events)
    by = {e["id"]: e for e in events}
    block = PK.load(week) or {}
    if not all(x["id"] in by for x in (block.get("specials") or {}).get("items") or []):
        block = {}  # the block was written for another read of this week's calendar
    five = [e for e, _ in PK.specials(dict(block, week_start=week), events, J)]
    days = PK.draft(week, events)["days"]
    if week >= EDITED:
        days.update({d: rows for d, rows in (block.get("days") or {}).items() if rows and all(x["id"] in by for x in rows)})
    weekly, middle = [], []

    def line(e):
        return "%s | %s at %s" % (J.label(e) or "-", e["title"][:52], e["venue"][:28])

    def middles(where, rows):
        middle.extend("%s: %s (%s)" % (where, e["title"], e["date"]) for e in rows if in_the_middle(e, J, week))

    print("\n=== week of %s ===" % week)
    print("Reel and the home page's first list%s:" % ("" if block.get("specials") else " (by rule)"))
    for n, e in enumerate(five, 1):
        print("  %d. %s %s" % (n, e["date"][5:], line(e)))
    if len(five) < PK.FEWEST:
        print("  ONLY %d SPECIALS: post town news instead of a Reel" % len(five))
    weekly += ["the five: %s" % e["title"] for e in five if J.tier(e) == 0]
    middles("the five", five)
    for d in sorted(days):
        day = [e for e in events if e["date"] == d]
        specials = [e for e in day if J.tier(e) == 2 and not PK.NEVER.search(e["title"]) and not PK.blocked(e)]
        three = [by[x["id"]] for x in days[d]]
        used = [SP.key(by[x["id"]]["title"], by[x["id"]]["venue"]) for dd, rows in days.items() if dd != d for x in rows]
        box = PK.tonight(day, J, days[d])
        other = away(three, next((x["id"] for x in days[d] if x.get("top")), three[0]["id"] if three else ""))
        print("  %s %s lead: %s" % (dt.date.fromisoformat(d).strftime("%a"), d[5:], line(three[0]) if three else "nothing"))
        for e in three[1:]:
            print("            also: %s" % line(e))
        print("         Tonight box: %s" % "; ".join("%s (%s)" % (e["title"][:32], J.label(e) or "-") for e in box))
        for where, rows, left in (("pick", three, free(None, three, specials, J, used) if three else []),
                                  ("Tonight box", box, free(None, box, [e for e in specials if e.get("start_time")], J))):
            rows = [e for e in rows if e not in other and (rows is three or e not in three)]   # the box starts with the day's three, judged once
            weekly += ["%s %s: %s while %s was free" % (d, where, e["title"], left[0]["title"]) for e in rows if J.tier(e) == 0 and left]
            middles("%s %s" % (d, where), rows)
        ids = PK.show_ids(box)
        if len({ids[e["id"]] for e in box}) < len(box):
            weekly.append("%s Tonight box: one show twice" % d)
    return weekly, middle


def main():
    folder = sys.argv[sys.argv.index("--dir") + 1] if "--dir" in sys.argv else None
    weekly, middle, missing = [], [], []
    WEEKS = weeks(SP.monday(min(e["date"] for e in SP.events_now())))
    for week in WEEKS:
        events, where = events_of(week, folder)
        if events is None:
            missing.append(week)
            continue
        print("\n(%s: %d events from %s)" % (week, len(events), where), end="")
        a, b = replay(week, events)
        weekly += a
        middle += b
    print()
    for x in weekly:
        print("WEEKLY NIGHT OVER A SPECIAL", x)
    for x in middle:
        print("LONG RUN IN ITS MIDDLE", x)
    for w in missing:
        print("NO DATA for the week of %s; pass --dir" % w)
    print("replay: %d weeks, %d weekly nights shown while a special was free, %d long runs shown mid-run, %d weeks without data"
          % (len(WEEKS) - len(missing), len(weekly), len(middle), len(missing)))
    return 1 if weekly or middle or missing else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
