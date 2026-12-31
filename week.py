"""Which week PV Gays is building. One place for the date window, so every script agrees.

The week runs Monday to Sunday. By default it is the next Monday on or after tomorrow in Puerto Vallarta
(UTC-6 all year; Jalisco dropped daylight saving in 2022), so the Sunday 6pm run builds the week that starts
the next morning.

Override with the environment variable PV_WEEK_START=YYYY-MM-DD (must be a Monday) or pass --start to a script.
"""
import datetime as dt
import re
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


# Seasons (2026-12-28: "posada" was still on the home page after Christmas, because one switch ran from December 1 to January 6).
# A single day's card uses that day's season; anything that speaks for the whole week uses the season of its Thursday.
SEASONS = (("holidays", (12, 1), (12, 25)), ("new-year", (12, 26), (12, 31)), ("new-year", (1, 1), (1, 3)))


def season(day):
    """'holidays', 'new-year' or '' for one date."""
    return next((k for k, a, b in SEASONS if a <= (day.month, day.day) <= b), "")


def week_season(win=None):
    return season((win or window())[3])


def posada_week(win=None):
    """Posadas run to Christmas Eve, so the word is only used in a week that is over by Christmas Day."""
    return all(season(d) == "holidays" for d in (win or window()))


def new_year(day):
    """The year being rung in: 2027 for December 28, 2026 and for January 2, 2027."""
    return day.year + (1 if day.month == 12 else 0)


def burst(cx, cy, r, color):
    """A firework for a cut-paper flag: eight spokes from a hollow middle, a dot past every other tip."""
    import math
    out = []
    for k in range(8):
        c, s, reach = math.cos(math.pi * k / 4), math.sin(math.pi * k / 4), r * (1 if k % 2 == 0 else .8)
        out.append(f'<path d="M{cx + r * .28 * c:.1f},{cy + r * .28 * s:.1f} L{cx + reach * .72 * c:.1f},{cy + reach * .72 * s:.1f}" '
                   f'stroke="{color}" stroke-width="{r * .15:.1f}" stroke-linecap="round"/>'
                   f'<circle cx="{cx + reach * c:.1f}" cy="{cy + reach * s:.1f}" r="{r * .11:.1f}"/>')
    return "".join(out)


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


def plain_title(s):
    """A title in the site's own punctuation: a venue's "Varla Jean Merman \u2013 TELE-NO-VARLA" reads "Varla Jean Merman: TELE-NO-VARLA" (2026-12-31)."""
    s = re.sub(r"(?<=[!?])\s*[\u2013\u2014]\s*|(?<=[!?])\s+-\s+", " ", s or "")
    s = s if ":" in s else re.sub(r"(?<!\d)\s+[-\u2013\u2014]\s+", ": ", s, count=1)
    return re.sub(r"(?<!\d)\s+[-\u2013]\s+|\s*\u2014\s*", ", ", s).replace("\u2013", "-")


def night_key(t):
    """Order inside one day. A midnight or 2am start is the end of that night, not the morning, as on the site (app.js sortKey)."""
    return "99" if not t else ("3" if t < "06:00" else "1") + t


def clock(label):
    """("9:30", "pm") from a time label; Midnight and Noon count as 12."""
    low = {"midnight": "12am", "noon": "12pm"}.get((label or "").lower().strip(), (label or "").lower())
    m = re.match(r"(\d{1,2}(?::\d\d)?)\s*(am|pm)", low)
    return m.groups() if m else None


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
