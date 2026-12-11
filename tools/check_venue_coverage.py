#!/usr/bin/env python
"""Venue coverage: does every queer venue in the directory show up in this week's events?

Built 2026-12-11 after the owner asked, venue by venue, whether the Eagle, Blue Chairs, Industry, Act2PV, Coco Cabaret,
The Palm, Cheeky, Blondies and "all the other places" were accounted for. A venue with zero events this week is either
quiet (fine, if its own channels show nothing) or a source we are not reading (a bug). This prints both kinds so the
difference gets checked, never assumed.

    python tools/check_venue_coverage.py            table of queer venues (level 4-5, live) with this week's count
    python tools/check_venue_coverage.py --zeros    only the venues at zero, with the channels to check
    python tools/check_venue_coverage.py --json F   also write the table to F
Exit 0 always: zero events can be correct. The table is the work list.
"""
import json, os, re, sys, unicodedata, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = {"the", "and", "bar", "club", "restaurante", "restaurant", "pv", "puerto", "vallarta", "cafe", "de", "la", "el",
        "los", "las", "y", "at", "en", "nightclub", "lounge", "hotel", "beach", "s", "for", "men", "gay", "y", "&"}
VENUE_KINDS = {"venue", "business"}
VENUE_SECTIONS = {"Bars & clubs", "Shows, cabaret & live music", "Beaches & pool parties", "Food & brunch", "Wellness",
                  "Stays & day passes", "On the water", "Community, health & groups", "Women, trans & nonbinary", "Arts & culture"}


def fold(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s.replace("&", " and "))


def keys(name):
    toks = [t for t in fold(re.sub(r"\(.*?\)", "", name)).split() if t not in STOP and len(t) > 2]
    return toks


def matches(name_toks, text):
    t = " " + fold(text) + " "
    if not name_toks:
        return False
    if len(name_toks) == 1:
        return " %s " % name_toks[0] in t
    return all(" %s " % x in t for x in name_toks[:2])


def at_phrase(name_toks, title):
    t = " " + fold(title) + " "
    return bool(name_toks) and (" at %s " % " ".join(name_toks[:2]) in t or " en %s " % " ".join(name_toks[:2]) in t)


def hit(v, ev):
    k = keys(v["name"])
    if matches(k, ev.get("venue", "")) or at_phrase(k, ev.get("title", "")):
        return True
    # "<thing> at <place>" names (The Pool Club at Casa Cupula): the event's venue is the place and its
    # title or venue names the thing. Without this the pool club read zero while Casa Cupula carried its parties.
    m = re.match(r"(.+?) at (.+)$", re.sub(r"\(.*?\)", "", v["name"]).strip(), re.I)
    if m:
        thing, place = keys(m.group(1)), keys(m.group(2))
        return matches(place, ev.get("venue", "")) and matches(thing, ev.get("title", "") + " " + ev.get("venue", ""))
    return False


def main():
    master = json.load(open(os.path.join(ROOT, "data", "pv_master.json"), encoding="utf-8"))
    week = json.load(open(os.path.join(ROOT, "data", "week_events.json"), encoding="utf-8"))
    venues = [e for e in master if e.get("status") not in ("closed", "dormant") and e.get("kind") in VENUE_KINDS
              and int(e.get("queer_level") or 0) >= 4 and e.get("section") in VENUE_SECTIONS]
    rows = []
    for v in venues:
        # Match on the event's venue field. A title alone counts only as "at <venue>", because titles like
        # "Industry Staff Night" at Jardin once counted for Industry nightclub (2026-12-11).
        hits = [ev for ev in week if hit(v, ev)]
        hosts = collections.Counter((ev.get("url") or "").split("/")[2] if "//" in (ev.get("url") or "") else "?" for ev in hits)
        rows.append({"name": v["name"], "section": v["section"], "queer_level": v["queer_level"], "events": len(hits),
                     "days": len({ev["date"] for ev in hits}), "hosts": dict(hosts.most_common(4)),
                     "when": v.get("when", ""), "website": v.get("website", ""), "instagram": v.get("instagram", ""),
                     "facebook": v.get("facebook", "")})
    rows.sort(key=lambda r: (r["events"] == 0, -r["events"], r["name"]))
    zeros = [r for r in rows if r["events"] == 0]
    show = zeros if "--zeros" in sys.argv else rows
    for r in show:
        ch = " ".join(x for x in (r["website"], r["instagram"], r["facebook"]) if x)[:110]
        print("%3d ev %d d  %-42s %-28s %s" % (r["events"], r["days"], r["name"][:42], r["section"][:28],
                                              (", ".join("%s:%d" % kv for kv in r["hosts"].items()) if r["events"] else "ZERO  " + ch)))
    print("%d queer venues (level 4-5, live); %d with events this week; %d at zero" % (len(rows), len(rows) - len(zeros), len(zeros)))
    if "--json" in sys.argv:
        json.dump(rows, open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
