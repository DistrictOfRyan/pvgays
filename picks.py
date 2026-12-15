"""The week's picks: the event of the week plus three picks a day, each with a one-line pitch.

They live in data/picks/<monday>.json, one file per week:

  {"week_start": "2026-12-14",
   "eotw": {"id": "<week_events id>", "title": "Lenchas Night: Sapphic Posada", "pitch": "...", "why": "...",
            "where": "optional override for the venue line"},
   "days": {"2026-12-14": [{"id": "...", "title": "...", "venue": null, "pitch": "...", "top": true}, ...]}}

The weekly run writes this file. `python picks.py --draft` ranks every day's events and writes a starter file
with the strongest three per day and pitches cut from each listing's own description, so the cards can always be
built. The weekly run then swaps picks and rewrites pitches by hand before anything is shown to anyone.

Optional on any pick or on "eotw": "performer": ["Name", ...], the people the event's own listing names performing,
spelled as the listing spells them. It goes only into the page's schema.org markup (event_ld.py), where it wins over
the listing's own markup. Leave it out when the listing names nobody.

Rules a picks file must meet (check_cards.py enforces them):
  * every id is a real event on that day; three distinct venues per day; exactly one top pick per day
  * pitches say only what the event's own listing says; no em dashes; La Catrina Cantina is never called a gay bar
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import week as WEEK  # noqa: E402

DIR = os.path.join(HERE, "data", "picks")
OWN_SITE = re.compile(r"gayguidevallarta|gaypv|eventbrite|allevents|showmepv|meetup|outandabout")
# Listings we never pick for a social card: services and recurring support meetings are on the site, not the cards.
NEVER = re.compile(r"(?i)\b(rapid test|testing|clinic|support group|aa meeting|alcoholics|narcotics|al-anon|recovery|"
                   r"office hours|vaccin|prep consult|therapy)\b")


def path(start=None):
    return os.path.join(DIR, "%s.json" % (start or WEEK.week_start().isoformat()))


def load(start=None):
    p = path(start)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


PROMO_OPEN = re.compile(r"(?i)^(experience|enjoy|discover|join us for|join us at|don'?t miss|immerse yourself in|step into|"
                        r"embark on|get ready for|come and enjoy|come enjoy)\s+(the\s+)?")


def norm_title(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def first_sentence(text, limit=105):
    t = re.sub(r"\s+", " ", (text or "").replace("�", ", ").replace("—", ", ").replace("–", " to ")
               .replace("*", "")).strip()
    t = PROMO_OPEN.sub("", t)
    t = t[:1].upper() + t[1:]
    if not t:
        return ""
    s = re.split(r"(?<=[.!?])\s+", t)[0]
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "."
    return s


def rank(e, nights=None):
    """Higher is a better card pick. Queer score first, then things that make a night out worth a post.
    `nights` maps a normalized title to how many days this week it runs; a nightly show ranks below a one-off."""
    r = e["score"] * 10
    if nights and nights.get(norm_title(e["title"]), 1) >= 3:
        r -= 8
    r += {"drag": 6, "party": 5, "bear": 5, "women": 7, "pool": 4, "charity": 4, "holiday": 4, "music": 3,
          "arts": 3, "games": 3, "community": 1, "bar": 0}.get(e["category"], 1)
    if e.get("start_time"):
        r += 2
    if any(not OWN_SITE.search(u) for u in e["sources"]):
        r += 2  # the venue's own page lists it
    if len(e["sources"]) > 1:
        r += 1
    if NEVER.search(e["title"] + " " + (e.get("description") or "")):
        r -= 100
    return r


def draft(start=None):
    start = start or WEEK.week_start().isoformat()
    events = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
    events = [e for e in events if start <= e["date"] <= WEEK.window(start)[-1].isoformat()]
    nights = {}
    for t in {(norm_title(e["title"]), e["date"]) for e in events}:
        nights[t[0]] = nights.get(t[0], 0) + 1
    R = lambda e: rank(e, nights)
    days, used = {}, set()
    for d in WEEK.window(start):
        day = sorted([e for e in events if e["date"] == d.isoformat()], key=R, reverse=True)
        chosen, venues = [], set()
        for e in day:
            v = e["venue"].lower()
            if v in venues or R(e) < 0 or norm_title(e["title"]) in used:
                continue
            chosen.append(e)
            venues.add(v)
            used.add(norm_title(e["title"]))
            if len(chosen) == 3:
                break
        days[d.isoformat()] = [{"id": e["id"], "title": e["title"], "venue": None,
                                "pitch": first_sentence(e.get("description")) or e["title"] + ".",
                                "top": i == 0} for i, e in enumerate(chosen)]
    best = max((e for e in events if not NEVER.search(e["title"])), key=lambda e: (R(e), e["date"] >= start), default=None)
    out = {"week_start": start, "status": "draft",
           "eotw": {"id": best["id"], "title": best["title"], "pitch": first_sentence(best.get("description"), 200),
                    "why": ""} if best else None,
           "days": days}
    return out


if __name__ == "__main__":
    if "--draft" in sys.argv:
        os.makedirs(DIR, exist_ok=True)
        p = path()
        if os.path.exists(p) and "--force" not in sys.argv:
            raise SystemExit("%s already exists; pass --force to overwrite it" % p)
        json.dump(draft(), open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("draft picks ->", p)
    else:
        print(json.dumps(load(), ensure_ascii=False, indent=1) if load() else "no picks file for %s" % WEEK.week_start())
