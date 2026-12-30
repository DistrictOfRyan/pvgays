"""The week's picks: the event of the week plus three picks a day, each with a one-line pitch.

They live in data/picks/<monday>.json, one file per week:

  {"week_start": "2026-12-14",
   "eotw": {"id": "<week_events id>", "title": "Lenchas Night: Sapphic Posada", "pitch": "...", "why": "...",
            "where": "optional override for the venue line"},
   "days": {"2026-12-14": [{"id": "...", "title": "...", "venue": null, "pitch": "...", "top": true}, ...]}}

The weekly run writes this file. `python picks.py --draft` ranks every day's events and writes a starter file
with the strongest three per day and pitches cut from each listing's own description, so the cards can always be
built. The weekly run then swaps picks and rewrites pitches by hand before anything is shown to anyone.

"specials" is the week's five, best first: what is new, one night only or about to end, and nothing that is on every week
(2026-12-30, "Five specials, best first"). The Reel and the cover are made from it:
  "specials": {"hook": ["Raja", "opens", "Wednesday"], "hook_es": "...", "items": [{"id": "...", "title": "...", "short": "Winner of Drag Race season 3", "short_es": "..."}]}
"short" is one checkable fact, 62 characters at most. Without this block the rules below choose, and the lines come from the listings.

Optional on any pick or on "eotw": "performer": ["Name", ...], the people the event's own listing names performing,
spelled as the listing spells them. It goes only into the page's schema.org markup (event_ld.py), where it wins over
the listing's own markup. Leave it out when the listing names nobody.

Rules a picks file must meet (check_cards.py enforces them):
  * every id is a real event on that day; three distinct venues per day; exactly one top pick per day
  * pitches say only what the event's own listing says; no em dashes; La Catrina Cantina is never called a gay bar
  * a weekly show or bar night is never one of the three, or the event of the week, while something special is on at another
    venue that day (special.py decides which is which; the lead since 2026-12-25, all three since 2026-12-30: "I want to
    highlight special events first and foremost as primary events, and then just fill in the gaps with any repeating events").
    `python picks.py --check` enforces it. A person can overrule it with "weekly_ok": "<reason>" on the pick.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import special as SP  # noqa: E402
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


def blocked(e):
    import blocklist as BL
    return BL.blocked(e)


def past_tops(start):
    """Titles that led a day or a week in the last four picks files: those have had their turn."""
    out = set()
    for f in sorted(x for x in os.listdir(DIR) if x.endswith(".json") and x[:-5] < start)[-4:]:
        p = json.load(open(os.path.join(DIR, f), encoding="utf-8"))
        out |= {norm_title(x["title"]) for rows in p["days"].values() for x in rows if x.get("top")}
        out |= {norm_title((p.get("eotw") or {}).get("title"))}
    return out


MOST_SPECIALS, SHORT = 5, 62


def specials(p, events, J, first=None):
    """The week's five as [(event, item)], best first. A special has a label we can prove (opening night, last date on sale, one night
    only, once a month); without one it waits for a person to check it. One a day while there are enough days to go round."""
    by, block = {e["id"]: e for e in events}, (p or {}).get("specials") or {}
    if block.get("items"):
        return [(by[x["id"]], x) for x in block["items"] if x["id"] in by and (not first or by[x["id"]]["date"] >= first)][:MOST_SPECIALS]
    start = (p or {}).get("week_start") or WEEK.week_start().isoformat()
    had, win = past_specials(start), {d.isoformat() for d in WEEK.window(start)}
    pool = sorted((e for e in events if e["date"] in win and (not first or e["date"] >= first) and e.get("start_time") and J.order(e) >= SP.ORDER["special bar night"]
                   and J.tag(e) and not NEVER.search(e["title"]) and not blocked(e)), key=lambda e: (-J.order(e), -rank(e), e["date"], e["start_time"]))
    out = []
    for per_day in (1, 2, 7):
        for e in pool:
            k = SP.key(e["title"], e["venue"])
            if (len(out) < MOST_SPECIALS and sum(o["date"] == e["date"] for o in out) < per_day and not any(SP.same(k, SP.key(o["title"], o["venue"])) for o in out)
                    and (J.judge(e)[0] == "special" or not any(SP.same(k, h) for h in had))):  # last week's five come back only for an opening or a last date
                out.append(e)
    out.sort(key=pool.index)
    return [(e, {"id": e["id"]}) for e in out]


def past_specials(start):
    """The shows in the last two weeks' fives."""
    out = []
    for f in sorted(x for x in os.listdir(DIR) if x.endswith(".json") and x[:-5] < start)[-2:]:
        for x in (json.load(open(os.path.join(DIR, f), encoding="utf-8")).get("specials") or {}).get("items") or []:
            out.append(SP.key(x.get("title") or "", x.get("venue") or ""))
    return out


def check(start=None, today=None):
    """Problems with this week's picks, from today on: something that repeats while something special was available."""
    start = start or WEEK.week_start().isoformat()
    p, today = load(start), today or WEEK.today_pv().isoformat()
    if not p:
        return ["no picks file for %s" % start]
    events = {e["id"]: e for e in SP.events_now()}
    J, bad = SP.Judge(list(events.values())), []
    good, once = SP.ORDER["limited"], SP.ORDER["special bar night"]
    # A festival picked on one day has had its turn: nothing repeats inside a week.
    turn = [(d, SP.key(events[x["id"]]["title"], events[x["id"]]["venue"])) for d, rows in p["days"].items() for x in rows if x["id"] in events]
    for d, rows in p["days"].items():
        if d < today:
            continue
        mine = [(x, events[x["id"]]) for x in rows if x["id"] in events]
        special = [x for x in events.values() if x["date"] == d and J.order(x) >= once and not NEVER.search(x["title"]) and not blocked(x)
                   and not any(dd != d and SP.same(k, SP.key(x["title"], x["venue"])) for dd, k in turn)]
        for x, e in mine:
            if x.get("weekly_ok") or J.order(e) >= (good if x.get("top") else once):
                continue
            theirs = {SP.key("", o["venue"])[1] for _, o in mine if o is not e}
            better = [o for o in special if J.order(o) > J.order(e) and SP.key("", o["venue"])[1] not in theirs and o["id"] not in {q["id"] for q, _ in mine}]
            if x.get("top"):  # the lead has to be the day's best, so a special in second place counts too
                better += [o for _, o in mine if o is not e and J.order(o) > J.order(e) and J.order(o) >= good]
            if better:
                bad.append("%s %s %r (%s) while %s" % (d, "leads with" if x.get("top") else "picks", x["title"], J.judge(e)[1],
                           "; ".join("%s at %s is %s" % (o["title"], o["venue"], J.judge(o)[0]) for o in better[:3])))
    block = p.get("specials") or {}
    for x in block.get("items") or []:
        e = events.get(x["id"])
        if not e:
            bad.append("special %r is not on the calendar" % (x.get("title") or x["id"]))
        elif J.order(e) < once and not x.get("weekly_ok"):
            bad.append("special %r is %s" % (x.get("title") or e["title"], J.judge(e)[1]))
        elif not J.tag(e):
            bad.append("special %r has no label we can prove" % (x.get("title") or e["title"]))
        if len(x.get("short") or "") > SHORT:
            bad.append("special %r: the line is %d characters, %d at most" % (x.get("title") or x["id"], len(x["short"]), SHORT))
    if len(block.get("items") or []) > MOST_SPECIALS:
        bad.append("%d specials, %d at most" % (len(block["items"]), MOST_SPECIALS))
    w = p.get("eotw") or {}
    e = events.get(w.get("id"))
    if e and not w.get("weekly_ok") and J.order(e) < good and any(J.order(x) >= good for x in events.values()):
        bad.append("event of the week %r is %s" % (w["title"], J.judge(e)[1]))
    return bad


def draft(start=None):
    start = start or WEEK.week_start().isoformat()
    events = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
    J, had = SP.Judge(events), past_tops(start)
    events = [e for e in events if start <= e["date"] <= WEEK.window(start)[-1].isoformat()]
    nights = {}
    for t in {(norm_title(e["title"]), e["date"]) for e in events}:
        nights[t[0]] = nights.get(t[0], 0) + 1
    # Special first (a festival, an opening night, a one-night show), then a short run, and only then the weekly
    # shows and bar nights; within a kind, the old queer-first ranking decides. A repeat lead goes to the back.
    R = lambda e: rank(e, nights) + 100 * J.order(e) - (50 if norm_title(e["title"]) in had else 0)
    days, used = {}, set()
    for d in WEEK.window(start):
        day = sorted([e for e in events if e["date"] == d.isoformat()], key=R, reverse=True)
        chosen, venues = [], set()
        for e in day:
            v = e["venue"].lower()
            if v in venues or rank(e, nights) < 0 or norm_title(e["title"]) in used or blocked(e):
                continue
            chosen.append(e)
            venues.add(v)
            used.add(norm_title(e["title"]))
            if len(chosen) == 3:
                break
        days[d.isoformat()] = [{"id": e["id"], "title": e["title"], "venue": None,
                                "pitch": first_sentence(e.get("description")) or e["title"] + ".",
                                "top": i == 0, "rarity": ": ".join(J.judge(e))} for i, e in enumerate(chosen)]  # best first
    best = max((e for e in events if not NEVER.search(e["title"]) and not blocked(e)), key=lambda e: (R(e), e["date"] >= start), default=None)
    out = {"week_start": start, "status": "draft",
           "eotw": {"id": best["id"], "title": best["title"], "pitch": first_sentence(best.get("description"), 200),
                    "why": "", "rarity": ": ".join(J.judge(best))} if best else None,
           "days": days}
    return out


if __name__ == "__main__":
    if "--check" in sys.argv:
        if not os.environ.get("PV_WEEK_START") and "--start" not in sys.argv:  # by default, the week we are in
            os.environ["PV_WEEK_START"] = SP.monday(WEEK.today_pv().isoformat())
        problems = check()
        for x in problems:
            print("WEEKLY LEAD", x)
        print("picks check %s: %d problems" % (WEEK.week_start(), len(problems)))
        sys.exit(1 if problems else 0)
    if "--draft" in sys.argv:
        os.makedirs(DIR, exist_ok=True)
        p = path()
        if os.path.exists(p) and "--force" not in sys.argv:
            raise SystemExit("%s already exists; pass --force to overwrite it" % p)
        json.dump(draft(), open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("draft picks ->", p)
    else:
        print(json.dumps(load(), ensure_ascii=False, indent=1) if load() else "no picks file for %s" % WEEK.week_start())
