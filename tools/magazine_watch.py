#!/usr/bin/env python
"""Is there a new issue of either local gay magazine?

The owner, 2026-12-24, with photos of both covers: "Find these magazines online and make sure you have all the sources of
bars and events on your calendars". Both were read cover to cover that day. This says when the next one is out, so the
weekly build can read it too. Both publishers post an article on their own site when an issue lands.

    python tools/magazine_watch.py                 exit 0 = nothing new, 2 = a new issue to read, 1 = could not tell
    python tools/magazine_watch.py --read KEY N    record that issue N of gaypv or outandabout has been read
    python tools/magazine_watch.py --selftest

Reading an issue means: list every bar, place and dated event in it, compare with data/pv_master.json and
data/venue_posts.json, check each gap on the venue's own page, then add it. Facts only, never the magazine's wording or
pictures. State: data/magazines.json.
"""
import html, json, os, re, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "magazines.json")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
SEASON = {"winter": 0, "spring": 1, "summer": 2, "fall": 3, "autumn": 3}


def edition(title):
    """'GAYPV Magazine 45th Edition' -> 45"""
    m = re.search(r"\b(\d{2,3})(?:st|nd|rd|th)\s+edition", html.unescape(title), re.I)
    return int(m.group(1)) if m else None


def season(title, date):
    """'... Inside Our Fall Issue' posted 2026-10-03 -> 20263 (year, then season order)."""
    m = re.search(r"\b(winter|spring|summer|fall|autumn)\b(?:\s+20\d\d)?\s+(?:issue|edition|magazine)", html.unescape(title), re.I)
    if not m:
        return None
    s, y = SEASON[m.group(1).lower()], int(date[:4])
    if s == 0 and int(date[5:7]) >= 10:  # a winter issue out in November belongs to the next year
        y += 1
    return y * 10 + s


SITES = {
    "gaypv": ("https://gaypv.com/wp-json/wp/v2/posts?search=magazine+edition&per_page=20&_fields=date,title,link", lambda p: edition(p["title"]["rendered"])),
    "outandabout": ("https://outandaboutpv.com/wp-json/wp/v2/posts?search=issue&per_page=50&_fields=date,title,link", lambda p: season(p["title"]["rendered"], p["date"])),
}


def newest(posts, num):
    got = [(num(p), p["link"], p["date"][:10]) for p in posts if num(p)]
    return max(got) if got else None


def main():
    state = json.load(open(STATE, encoding="utf-8"))
    if "--read" in sys.argv:
        k, n = sys.argv[sys.argv.index("--read") + 1:][:2]
        state[k]["read"] = int(n)
        json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("recorded: %s issue %s read" % (k, n))
        return 0
    rc = 0
    for k, (u, num) in SITES.items():
        try:
            posts = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read().decode("utf-8", "replace"))
        except Exception as ex:
            print("could not check %s: %s" % (k, str(ex)[:120]))
            rc = rc or 1
            continue
        got = newest(posts, num)
        if not got:
            print("could not check %s: no issue announcement found, its titles may have changed" % k)
            rc = rc or 1
        elif got[0] > state[k]["read"]:
            print("NEW ISSUE %s %s (posted %s): %s  read it at %s" % (k, got[0], got[2], got[1], state[k]["where"]))
            rc = 2
        else:
            print("ok %s: newest is %s, already read" % (k, got[0]))
    return rc


def selftest():
    assert edition("GayPV Magazine 45th Edition &#8211; Winter 2026-2027") == 45 and edition("Boys on Fire 2027") is None
    assert season("Corsica Turns 25 &#8212; Inside Our Fall Issue", "2026-10-03") == 20263
    assert season("Inside Our Winter Issue", "2026-12-28") == 20270 > season("Inside Our Fall Issue", "2026-10-03")
    assert season("Magazine Offered For Sale", "2026-10-19") is None
    assert newest([{"title": {"rendered": "A 46th Edition"}, "link": "x", "date": "2027-03-01"}], SITES["gaypv"][1])[0] == 46
    print("selftest ok")


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
