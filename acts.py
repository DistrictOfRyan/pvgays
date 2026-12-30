"""Is a show at an ordinary venue still one for our readers? (2026-12-30)

That night the city theatre had CelloVoci's "Music of the Night", hosted by Sutton Lee Seymour, who plays The Palm. Visit
Puerto Vallarta listed it and Out & About PV had written about it on December 6. Our filter threw both out: the theatre isn't
a gay venue, and neither text says "gay". Two things now save a show like that one:

  * an act from the town's gay stages is in it (data/acts.json, each name with the page that puts them on one), or
  * Out & About PV, the LGBTQ+ magazine, wrote about that event and names that date.

Whatever is still dropped is kept in the lane's own file under "dropped", so a person reads the list every week.

  python acts.py --suggest      names on this season's gay stages that data/acts.json doesn't have yet
  python acts.py --selftest     no network
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "data", "acts.json")
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DATE = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})\b(?:,\s*(\d{4}))?", re.I)
PIECES = re.compile(r"\s*(?::|\||\u2013|\u2014| - | presents? | presenta | at | en )\s*", re.I)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&", " and ")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", re.sub(r"['\u2019]s\b", "", s)).split())


class Acts:
    def __init__(self, rows=None):
        rows = rows if rows is not None else json.load(open(FILE, encoding="utf-8"))["acts"] if os.path.exists(FILE) else []
        self.rows = [(a, " %s " % fold(a["name"])) for a in rows]

    def find(self, text: str):
        """The first act named in the text. A one-word name has to appear exactly as they write it."""
        t = " %s " % fold(text)
        for a, n in self.rows:
            if n in t and (" " in n.strip() or re.search(r"\b%s\b" % re.escape(a["name"]), text)):
                return a
        return None


class Magazine:
    """Out & About PV's articles, and the dates each one names."""

    def __init__(self, posts=(), today=None):
        self.rows, today = [], today or dt.date.today()
        for p in posts:
            title = html.unescape(re.sub(r"<[^>]+>", " ", p["title"]["rendered"]))
            text = html.unescape(re.sub(r"<[^>]+>", " ", p["content"]["rendered"]))
            days = set()
            for m in DATE.finditer(text):
                mo = MONTHS[m.group(1)[:3].lower()]
                y = int(m.group(3)) if m.group(3) else today.year + (1 if mo < today.month - 5 else 0)
                try:
                    days.add(dt.date(y, mo, int(m.group(2))))
                except ValueError:
                    pass
            self.rows.append({"title": title, "link": p["link"], "days": days, "text": " %s " % fold(title + " " + text)})

    def wrote(self, title: str, days):
        """The article that names this event and one of these dates, or None. Short, everyday titles prove nothing."""
        days = {dt.date.fromisoformat(d) if isinstance(d, str) else d for d in days}
        names = [n for n in dict.fromkeys([fold(title)] + [fold(x) for x in PIECES.split(title)]) if len(n.split()) >= 3 and len(n) >= 12]
        for p in self.rows:
            if p["days"] & days and any(" %s " % n in p["text"] for n in names):
                return p
        return None


def basis(acts: Acts, mag: Magazine, title: str, text: str, days) -> str | None:
    a = acts.find("%s. %s" % (title, text or ""))
    if a:
        return "gay stage act: %s, who also plays %s, is in it" % (a["name"], a["at"])
    p = mag.wrote(title, days) if days else None
    return "Out & About PV, the LGBTQ+ magazine, wrote about it: %s" % p["link"] if p else None


def suggest() -> int:
    """Names on this season's stages we don't have: a person decides, because half the titles name who is being sung."""
    acts, seen = Acts(), {}
    for s in json.load(open(os.path.join(HERE, "data", "runs.json"), encoding="utf-8"))["shows"]:
        t = html.unescape(s["title"])
        if not acts.find(t):
            seen[t] = (s["venue"], s.get("url", ""))
    for t, (v, u) in sorted(seen.items()):
        print("%-60s | %-26s | %s" % (t[:60], v[:26], u))
    print("acts: %d known, %d titles this season name none of them" % (len(acts.rows), len(seen)))
    return 0


def selftest() -> int:
    A = Acts([{"name": "Sutton Lee Seymour", "at": "The Palm Cabaret"}, {"name": "Shangela", "at": "The Palm Cabaret"},
              {"name": "Branden & James", "at": "Coco Cabaret"}])
    post = {"title": {"rendered": "CelloVoci&#8217;s Music of the Night Returns to Teatro Vallarta"}, "link": "https://x/y",
            "content": {"rendered": "<p>The concert is Wednesday, December 30, at Teatro Vallarta.</p>"}}
    old = {"title": {"rendered": "Where to Ring in 2027"}, "link": "https://x/z", "content": {"rendered": "<p>Live music on Dec. 31 at the Malecon.</p>"}}
    M = Magazine([post, old], dt.date(2026, 12, 6))
    ok = [
        ("a host from the gay stages counts", bool(basis(A, Magazine(), "MUSIC OF THE NIGHT", "with special guest host Sutton Lee Seymour, plus a live orchestra", []))),
        ("the name works with & or and", A.find("international duo Branden and James")["at"] == "Coco Cabaret"),
        ("the magazine counts, on its date", "Out & About PV" in (basis(Acts([]), M, "MUSIC OF THE NIGHT", "", ["2026-12-30"]) or "")),
        ("not on another date", basis(Acts([]), M, "Music of the Night", "", ["2026-12-31"]) is None),
        ("an everyday title proves nothing", M.wrote("Live Music", ["2026-12-31"]) is None),
        ("an ordinary gig stays out", basis(A, M, "Elton John Tribute Show", "Dinner and a show at the grill", ["2027-01-02"]) is None),
        ("a one-word name needs its own spelling", A.find("the shangela of tea") is None and bool(A.find("Shangela in Star Struck"))),
        ("January belongs to next year in December", dt.date(2027, 1, 8) in Magazine([{"title": {"rendered": "x"}, "link": "", "content": {"rendered": "Jan. 8"}}], dt.date(2026, 12, 6)).rows[0]["days"]),
    ]
    for n, good in ok:
        print("ok  " if good else "FAIL", n)
    print("acts selftest: %d of %d right" % (sum(g for _, g in ok), len(ok)))
    return 0 if all(g for _, g in ok) else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else suggest())
