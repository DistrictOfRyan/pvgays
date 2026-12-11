"""Which week PV Gays is building. One place for the date window, so every script agrees.

The week runs Monday to Sunday. By default it is the next Monday on or after tomorrow in Puerto Vallarta
(UTC-6 all year; Jalisco dropped daylight saving in 2022), so the Sunday 6pm run builds the week that starts
the next morning.

Override with the environment variable PV_WEEK_START=YYYY-MM-DD (must be a Monday) or pass --start to a script.
"""
import datetime as dt
import os
import sys

PV_TZ = dt.timezone(dt.timedelta(hours=-6), "America/Mexico_City")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def today_pv():
    return dt.datetime.now(PV_TZ).date()


def week_start(arg=None):
    s = arg
    if s is None:
        for i, a in enumerate(sys.argv):
            if a == "--start" and i + 1 < len(sys.argv):
                s = sys.argv[i + 1]
            elif a.startswith("--start="):
                s = a.split("=", 1)[1]
    s = s or os.environ.get("PV_WEEK_START")
    if s:
        d = dt.date.fromisoformat(s)
        if d.weekday() != 0:
            raise SystemExit(f"week start {d} is a {d:%A}; it must be a Monday")
        return d
    t = today_pv() + dt.timedelta(days=1)
    return t + dt.timedelta(days=(7 - t.weekday()) % 7)


def window(arg=None):
    """[monday, ..., sunday] as dates."""
    s = week_start(arg)
    return [s + dt.timedelta(days=i) for i in range(7)]


def label(arg=None):
    """'December 14 to 20, 2026' or 'December 28, 2026 to January 3, 2027'."""
    a, b = window(arg)[0], window(arg)[-1]
    if a.year != b.year:
        return f"{MONTHS[a.month - 1]} {a.day}, {a.year} to {MONTHS[b.month - 1]} {b.day}, {b.year}"
    if a.month != b.month:
        return f"{MONTHS[a.month - 1]} {a.day} to {MONTHS[b.month - 1]} {b.day}, {a.year}"
    return f"{MONTHS[a.month - 1]} {a.day} to {b.day}, {a.year}"


if __name__ == "__main__":
    print(week_start().isoformat(), label())


# ---------------------------------------------------------------- helpers for scrapers that read "Dec 15" style text
MONTH_ABBR = [m[:3] for m in MONTHS]


def window_date(day, month=None, arg=None):
    """The date in this week whose day number (and month, if given as 1-12) match, else None."""
    for d in window(arg):
        if d.day == int(day) and (month is None or d.month == int(month)):
            return d
    return None


def year_for(month, arg=None):
    """Year to give a bare month name: the one that puts it closest to this week (Dec read in Jan is last year)."""
    s = week_start(arg)
    best = None
    for y in (s.year - 1, s.year, s.year + 1):
        gap = abs((dt.date(y, int(month), 1) - s.replace(day=1)).days)
        if best is None or gap < best[0]:
            best = (gap, y)
    return best[1]


def months(arg=None):
    """[(year, month)] touched by this week, in order."""
    out = []
    for d in window(arg):
        if (d.year, d.month) not in out:
            out.append((d.year, d.month))
    return out


MONTH_RX = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
