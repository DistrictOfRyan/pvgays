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
"short" is one checkable fact, 62 characters at most. `--draft` writes the block by rule; a person checks each line at its
source, and `--check` refuses a final file whose block is incomplete (3 to 5 items, a proven label each, two a venue at most).

"days_es", "specials_es" and "eotw_es" are the Spanish side's own, in the same shape (2027-01-01, the owner: "Some places ... mostly have English
speaking events and we're posting those on the Spanish page", and his yes to this: first what is in Spanish or needs no language; a show in
English only when it is really special, and then it says "en inglés"; the English side works the same way, the other way round). spoken.py says
which language a night is in. Every page, card and feed in Spanish reads the file through for_lang(); where a day has no Spanish three, both
languages show the one three.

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
  * one of the three is not a bar night, a pool party or a stage show, when the day has such a thing: a market, a film in a garden, a boat, a
    class, a concert in the park (2026-12-31: "it looks like we're still just posting bar events"). It may be a weekly one. "mix_ok":
    "<reason>" on any of the day's picks overrules it.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import special as SP  # noqa: E402
import spoken as SPK  # noqa: E402
import week as WEEK  # noqa: E402

DIR = os.path.join(HERE, "data", "picks")
OWN_SITE = re.compile(r"gayguidevallarta|gaypv|eventbrite|allevents|showmepv|meetup|outandabout")
# Listings we never pick for a social card: services and recurring support meetings are on the site, not the cards.
MENU = re.compile(r"(?i)\b(?:meatball|taco|wing|pizza|burger|sushi|rib|pasta|oyster|steak|lobster|curry|paella|pozole|ceviche)s?\b[^|]{0,20}\b"
                  r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?|nights?|lunes|martes|mi[e\u00e9]rcoles|jueves|viernes|s[a\u00e1]bados?|domingos?)\b")  # "Meatball Mondays" is a menu, not an outing
NEVER = re.compile(r"(?i)\b(rapid tests?|testing|clinic|support group|aa meeting|alcoholics|narcotics|al-anon|recovery|"
                   r"office hours|vaccin|prep consult|therapy)\b")
NEVER = re.compile(NEVER.pattern + "|" + MENU.pattern.replace("(?i)", ""))


def path(start=None):
    return os.path.join(DIR, "%s.json" % (start or WEEK.week_start().isoformat()))


def load(start=None):
    p = path(start)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


PROMO_OPEN = re.compile(r"(?i)^(experience|enjoy|discover|join us for|join us at|don'?t miss|immerse yourself in|step into|"
                        r"embark on|get ready for|come and enjoy|come enjoy)\s+(the\s+)?")


def for_lang(p, lang):
    """The picks file as the pages of one language show it."""
    if not p or lang != "es":
        return p
    own = p.get("days_es") or {}
    return dict(p, days={d: own.get(d) or rows for d, rows in (p.get("days") or {}).items()}, specials=p.get("specials_es") or p.get("specials"), eotw=p.get("eotw_es") or p.get("eotw"))


def suits(e, lang):
    """0 when readers of this language can follow the event, up to 4 when it is known to be in the other one (spoken.rank)."""
    return SPK.rank(SPK.of(e["title"], e.get("venue")), lang)


def norm_title(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def first_sentence(text, limit=105):
    t = re.sub(r"\s+", " ", (text or "").replace("�", ", ").replace("—", ", ").replace("–", " to ")
               .replace("*", ""))
    t = re.sub(r"\s+", " ", re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+", " ", t)).strip()  # a listing's emoji
    t = PROMO_OPEN.sub("", t)
    t = t[:1].upper() + t[1:]
    if not t:
        return ""
    s = re.split(r"(?<=[.!?])\s+", t)[0]
    if len(s) > limit:  # end where a phrase does ("... at The Palm Cabaret & Bar, an intimate." and "... starting this." were printed)
        cut = s[:limit].rsplit(" ", 1)[0]
        ends = [m.start() for m in re.finditer(r"[,;:]\s|\s(?:with|and|for|from|as|to|starting|where|that|who)\s", cut) if m.start() >= 40]
        s = (cut[:ends[-1]] if ends else cut).rstrip(",;: ") + "."
    return s


CARD = 112  # two lines under a title on a card


def pitch(e, limit=CARD):
    """The checked sentence for this event (lines.py), or the listing's own first one when there is none that fits."""
    line = e.get("line") or ""
    return line if 0 < len(line) <= limit else first_sentence(e.get("description")) or e["title"] + "."


def sentences(events):
    """Write, or reuse, the sentence for every event the draft shows, from its own page, in both languages (2026-12-30: the
    draft for January 4 cut each listing's advert at 105 characters, and nobody would go out for those)."""
    import es as ES
    import lines as LN
    import own_page as OP
    print("picks:", OP.attach(events), "|", LN.attach(events), file=sys.stderr)
    ES.remember({e["line"]: e["line_es"] for e in events if e.get("line") and e.get("line_es")})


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


def can_open(e):
    """A page we can read back. A night known only from a picture on Instagram can't be confirmed on Sunday, and then the pick is swapped by hand
    ("Money Ball Drag Karaoke" in the rehearsal of January 4, 2027)."""
    return any(not re.search(r"instagram\.com|facebook\.com/(?!events/)", u) for u in e["sources"])


SOLD_OUT = re.compile(r"(?i)\b(sold[ -]?out|agotad[oa]s?)\b")


def blocked(e):
    """Never picked: a venue on the blocklist, or a night nobody can get into any more."""
    import blocklist as BL
    return BL.blocked(e) or bool(SOLD_OUT.search("%s %s %s" % (e["title"], e.get("price") or "", e.get("note") or "")))


def elsewhere(day, events, start=None, skip=()):
    """The day's things that are neither nightlife nor a stage show, the one we have shown least first."""
    past = past_picks(start or WEEK.week_start().isoformat())
    ok = [e for e in events if e["date"] == day and SP.outing(e) == "out" and e["score"] >= 2 and e.get("start_time") and e.get("venue") and can_open(e) and not e.get("service")
          and not e.get("projected") and not e.get("hh") and e["category"] != "trans" and not NEVER.search(e["title"] + " " + (e.get("description") or "")) and not blocked(e) and norm_title(e["title"]) not in skip]
    return sorted(ok, key=lambda e: (shown(e, past), -e["score"], e["start_time"]))


def past_tops(start):
    """Titles that led a day or a week in the last four picks files: those have had their turn."""
    out = set()
    for f in sorted(x for x in os.listdir(DIR) if x.endswith(".json") and x[:-5] < start)[-4:]:
        p = json.load(open(os.path.join(DIR, f), encoding="utf-8"))
        out |= {norm_title(x["title"]) for rows in p["days"].values() for x in rows if x.get("top")}
        out |= {norm_title((p.get("eotw") or {}).get("title"))}
    return out


def past_picks(start):
    """What the last four weeks' day picks were, as word sets: a regular night we showed lately waits its turn."""
    out = []
    for f in sorted(x for x in os.listdir(DIR) if x.endswith(".json") and x[:-5] < start)[-4:]:
        p = json.load(open(os.path.join(DIR, f), encoding="utf-8"))
        out += [SP.key(x["title"], "")[0] for rows in p["days"].values() for x in rows]
    return out


def shown(e, past):
    k = SP.key(e["title"], e["venue"])[0]
    return sum(SP.same((k, ""), (x, "")) for x in past)


MOST_SPECIALS, FEWEST, SHORT, PER_VENUE = 5, 3, 62, 2
# Names short enough for a slide or a video.
VENUES = {"The Palm Cabaret and Bar": "The Palm Cabaret", "The Tryst Puerto Vallarta": "The Tryst", "STUDS Bear & Leather Bar": "Studs", "Eagle Puerto Vallarta": "The Eagle",
          "The Red Door Bar PV": "Red Door", "Vallarta Yacht Rentals, the Esplanade": "Vallarta Yacht Rentals"}
DAY_EN = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
DAY_ES = "lunes martes mi\u00e9rcoles jueves viernes s\u00e1bado domingo".split()


FILL = {"drag", "cabaret", "music", "arts", "games", "party", "bear", "women", "trans", "pool", "charity", "holiday"}
GENERIC = re.compile(r"(?i)^(happy hour|rooftop happy hour|live music|live dj|karaoke( night)?|game nights?|yoga class|zumba classes)$")


def between(e, J):
    """In the middle of a long run: not its opening week, not its last, not a monthly date. It stays in the full list and off the
    short ones (2026-12-30: Coco's Bodies led lists every Wednesday for seven weeks)."""
    m = J.runs.moment(e["title"], e["venue"], e["date"])
    return bool(m and m["n"] > 3 and m["kind"] in ("running", "closing soon"))


def grade(e, J):
    """What goes first on a short list: 2 a special, 1 a one-off we can't name, 0 a regular night, -1 never a headline."""
    t = J.tier(e)
    return t if t == 2 or J.order(e) >= 0 else -1


def every_night(e, J):
    """A thin day is filled with that weekday's own nights first: what is on every night can wait (2026-12-30, "Nightly local
    talent show" was a Monday pick). Twenty points, two steps of the score."""
    return 20 if J.days_a_week(e) >= 5 else 0


def weight(e, J, pick=0):
    """The home page's order, worked out here so the page and the replay can't disagree. `pick` is 2 for a day's top pick, 1 for the other
    two: they come before everything else, as on the slides and in the stories. Graded with the rest, a free dance class or the Art Walk
    came after every bar, and the box showed two stages and a bar instead (2027-01-01)."""
    return (grade(e, J) * 10000 + (100000 + pick * 200 if pick else 0) + e["score"] * 10 + {"drag": 6, "women": 6, "party": 5, "bear": 5, "pool": 4, "music": 3}.get(e["category"], 0)
            - (40 if e.get("projected") else 0) - (30 if GENERIC.match(e["title"]) else 0) - every_night(e, J))


def show_ids(events):
    """{event id: a number shared by every listing of one show at one venue}, so no short list carries a show twice."""
    seen, out = [], {}
    for e in events:
        k = SP.key(e["title"], e["venue"])
        n = next((i for i, h in enumerate(seen) if h == k or SP.same(k, h)), None)
        if n is None:
            seen.append(k)
            n = len(seen) - 1
        out[e["id"]] = n
    return out


def night(e):
    """A bar or club night, or a party by a pool: one of them at most on any short list (the owner's yes, 2026-12-31)."""
    return SP.outing(e) in ("bar", "party")


def usable(e, J):
    """Fit for one of a day's three: news, or a good regular night of the kind that makes a card."""
    return J.order(e) >= SP.ORDER["unproven"] or bool(e["category"] in FILL and e["score"] >= 4 and not e.get("service") and not e.get("projected")
                                                       and not SP.DEAL.search(e["title"]) and not GENERIC.match(e["title"]))


def tonight(day, J, picks=None, from_min=0, n=3):
    """What the home page's Tonight box shows for one day's events (app.js does the same from the numbers build_site writes). One bar
    night or party at most, like the day's three: on New Year's Day the box had three, with a free game night and five shows still to
    come (2027-01-01). A second one only fills a box that has nothing else left."""
    pk = {x["id"]: 2 if x.get("top") else 1 for x in picks or []}
    ids = show_ids(day)
    minute = lambda e: int(e["start_time"][:2]) * 60 + int(e["start_time"][3:5]) + (1440 if e["start_time"][:2] < "05" else 0)
    pool = [e for e in day if not e.get("service") and e.get("start_time") and minute(e) >= from_min and (e["id"] in pk or not between(e, J))]
    out, venues, shows = [], set(), set()
    for full in (False, True):
        for e in sorted(pool, key=lambda e: (-weight(e, J, pk.get(e["id"], 0)), minute(e), e["id"])):
            if len(out) < n and e["venue"].lower() not in venues and ids[e["id"]] not in shows and (full or not night(e) or not any(map(night, out))):
                venues.add(e["venue"].lower())
                shows.add(ids[e["id"]])
                out.append(e)
    return sorted(out, key=lambda e: (-J.tier(e), minute(e), e["id"]))


def venue_of(e):
    return SP.key("", e["venue"])[1]


def candidates(events, J, start, first=None):
    """Everything that could be one of the week's five, best first: a special we can name, with a start time, never a night
    that is on every week (not even one that moves)."""
    win = {d.isoformat() for d in WEEK.window(start)}
    return sorted((e for e in events if e["date"] in win and (not first or e["date"] >= first) and e.get("start_time") and J.tier(e) == 2
                   and not NEVER.search(e["title"]) and not blocked(e)), key=lambda e: (-J.order(e), -rank(e), e["date"], e["start_time"]))


def last_date(e, J):
    m = J.runs.moment(e["title"], e["venue"], e["date"])
    return bool(m and m["kind"] == "last night")


def choose(pool, J, had=()):
    """Five from the candidates: a place not used yet comes first when it has something limited or rarer, so five openings at
    three theaters never crowd out a festival (2026-12-30, the week of January 4). Then the rarer one, a day not used yet, and
    two from one venue at most unless nothing else is left. A last date is always in when there is one. One bar night or party a
    day at most, as in the day's three (the owner's yes, 2026-12-31): the week never announces two for one day."""
    out = []
    night = lambda e: SP.outing(e) in ("bar", "party")
    second = lambda e: night(e) and any(night(o) and o["date"] == e["date"] for o in out)
    at = lambda e: sum(venue_of(o) == venue_of(e) for o in out)
    fresh = lambda e: not any(SP.same(SP.key(e["title"], e["venue"]), SP.key(o["title"], o["venue"])) for o in out)
    back = lambda e: J.judge(e)[0] == "special" or not any(SP.same(SP.key(e["title"], e["venue"]), h) for h in had)  # last week's five come back only for an opening or a last date
    while len(out) < MOST_SPECIALS:
        left = [e for e in pool if fresh(e) and back(e) and not second(e)]
        left = [e for e in left if at(e) < PER_VENUE] or left
        if not left:
            break
        out.append(min(left, key=lambda e: (at(e) > 0 or J.order(e) < SP.ORDER["limited"], -J.order(e), at(e) + any(o["date"] == e["date"] for o in out), pool.index(e))))
    ends = [e for e in pool if last_date(e, J) and fresh(e) and not second(e)]
    if ends and len(out) == MOST_SPECIALS and not any(last_date(o, J) for o in out):
        e = ends[0]
        same = [o for o in out if venue_of(o) == venue_of(e)]
        out.remove(same[-1] if same else max(out, key=pool.index))
        out.append(e)
    return sorted(out, key=pool.index)


KNOWN = re.compile(r"(?i)drag race|la m[aá]s draga")


def choose_for(lang, pool, J, had=()):
    """The five for the readers of one language: what is in theirs or needs none, and one show in the other when it is really special, which
    here means an opening, a last date or one night only. With five of their own already, only a name from Drag Race still gets in: readers in
    Spanish know her too."""
    import lines as LN
    near, strange = [e for e in pool if suits(e, lang) < 3], [e for e in pool if suits(e, lang) >= 3 and J.judge(e)[0] == "special"]
    out = choose(near, J, had)
    about = lambda e: " ".join(str(x) for x in (e["title"], e.get("description"), *((LN.by_hand(e) or {}).get(k) for k in ("short", "facts"))) if x)
    strange.sort(key=lambda e: not KNOWN.search(about(e)))
    if strange and (len(out) < MOST_SPECIALS or KNOWN.search(about(strange[0]))):
        last = [e for e in reversed(out) if not last_date(e, J)]
        out = [e for e in out if len(out) < MOST_SPECIALS or e is not last[0]] + strange[:1]
    return sorted(out, key=lambda e: (suits(e, lang) >= 3, pool.index(e)))   # it never opens the list


def specials(p, events, J, first=None):
    """The week's five as [(event, item)], best first: the picks file's block, else the rule. A special has a label we can
    prove (opening night, last date on sale, one night only, once a month); without one it waits for a person to check it."""
    by, block = {e["id"]: e for e in events}, (p or {}).get("specials") or {}
    if block.get("items"):
        return [(by[x["id"]], x) for x in block["items"] if x["id"] in by and (not first or by[x["id"]]["date"] >= first)][:MOST_SPECIALS]
    start = (p or {}).get("week_start") or WEEK.week_start().isoformat()
    return [(e, {"id": e["id"]}) for e in choose_for((p or {}).get("lang") or "en", candidates(events, J, start, first), J, past_specials(start))]


def next_up(five, events, J, start, n=30, lang="en"):
    """The specials after the five, best first: the home page's list takes them in as the five pass (2026-12-30: on Saturday at
    noon it had one row left, and that night's one-night show wasn't it). What readers of this language can't follow comes last."""
    out = [e for e, _ in five]
    for e in sorted(candidates(events, J, start), key=lambda e: suits(e, lang) >= 3):
        if len(out) >= len(five) + n:
            break
        if not any(SP.same(SP.key(e["title"], e["venue"]), SP.key(o["title"], o["venue"])) for o in out) and sum(venue_of(o) == venue_of(e) for o in out) < PER_VENUE + 1:
            out.append(e)
    return out[len(five):]


def short_name(title):
    return re.split(r"\s*(?::|\||\u2013|-|,| starring | with )\s*", title)[0].strip()


def hook(e, J, title=None):
    """The first frame and the cover: the best one by name, what is happening to it, and the day."""
    title, tag, d = title or e["title"], J.tag(e), WEEK.dt.date.fromisoformat(e["date"]).weekday()
    verb = {"Opening night": "opens", "First night here": "opens", "Last date on sale": "last date", "Last date here": "last date"}.get(tag, "only")
    return {"hook": [short_name(title), verb, DAY_EN[d]], "hook_es": "%s: %s, %s" % (J.tag(e, "es"), title, DAY_ES[d])}


def block_for(events, J, start, lang="en"):
    """The specials block as the draft writes it. "short" comes from data/hand_lines.json, else it stays empty unless the
    listing's first sentence fits whole: a person writes it from the event's own page before the picks are final."""
    import lines as LN
    items = []
    for e, _ in specials({"week_start": start, "lang": lang}, events, J):
        line, h = first_sentence(e.get("description"), 10 ** 6), LN.by_hand(e) or {}
        items.append({"id": e["id"], "title": h.get("name") or e["title"].strip(" .:-"), "venue": VENUES.get(e["venue"], e["venue"]),
                      "short": h.get("short") or (line if 20 <= len(line) <= SHORT else ""), "short_es": h.get("short_es") or ""})
    top = next((e for e in events if items and e["id"] == items[0]["id"]), None)
    return dict(hook(top, J, items[0]["title"]) if top else {"hook": [], "hook_es": ""}, items=items)


# What a hook may say about an item besides its own name: only what its label and its day already say.
HOOK_WORDS = {"Opening night": "opens opening night", "Opening week": "opens opening week", "Last date on sale": "last date",
              "One night only": "one night only", "Once a month": "once a month only", "First night here": "opens first night here"}
HOOK_SMALL = set("the a an at in is on of and with s only".split())


def hook_problems(lines, x, e, J):
    d = WEEK.dt.date.fromisoformat(e["date"])
    tag = J.tag(e)
    ok = set(SP.fold("%s %s %s %s %s %s %s %d" % (x.get("title") or "", e["title"], x.get("venue") or e["venue"], x.get("short") or "",
                                                  HOOK_WORDS.get(tag, tag), DAY_EN[d.weekday()], WEEK.MONTHS[d.month - 1], d.day)).split()) | HOOK_SMALL
    odd = [w for w in SP.fold(" ".join(lines)).split() if w not in ok]
    return ["the hook says %r, which the first special (%s, %s) does not" % (" ".join(odd), x.get("title") or e["title"], tag)] if odd else []


def block_problems(p, events, J, today=None, lang="en"):
    """Problems with the specials block. `events` is {id: event}. A final picks file must carry a complete one."""
    block, bad = p.get("specials") or {}, []
    items = block.get("items") or []
    strange = [x for x in items if x["id"] in events and suits(events[x["id"]], lang) >= 3]
    if len(strange) > 1 or strange and items[0] is strange[0]:
        bad.append("the %s five: %s; one at most, never first" % ({"es": "Spanish", "en": "English"}[lang], " and ".join("%r is %s" % (x.get("title") or x["id"], SPK.words(SPK.of(events[x["id"]]["title"], events[x["id"]]["venue"]))) for x in strange)))
    final = p.get("status") == "final"
    found = []
    for x in items:
        e, name = events.get(x["id"]), x.get("title") or x["id"]
        if len(x.get("short") or "") > SHORT:
            bad.append("special %r: the line is %d characters, %d at most" % (name, len(x["short"]), SHORT))
        if final and not (x.get("short") and x.get("short_es")):
            bad.append("special %r needs a \"short\" and a \"short_es\", one checkable fact from its own page" % name)
        if not e:
            bad.append("special %r is not on the calendar" % name)
            continue
        found.append((x, e))
        if not J.tag(e):
            bad.append("special %r has no label we can prove" % name)
        elif J.tier(e) != 2 and not x.get("weekly_ok"):
            bad.append("special %r is %s" % (name, J.judge(e)[1] if not J.moves(e) else "on every week, somewhere new: it goes in the town post"))
    if len(items) > MOST_SPECIALS:
        bad.append("%d specials, %d at most" % (len(items), MOST_SPECIALS))
    if not final:
        return bad
    pool = candidates(list(events.values()), J, p["week_start"])
    if len(items) < FEWEST:
        more = [e["title"] for e in pool if e["id"] not in {x["id"] for x in items}][:5]
        bad.append("%d specials, %d at least. %s" % (len(items), FEWEST,
                   "Add from: %s" % "; ".join(more) if more else
                   "The calendar proves no more: check a listing at its organizer's page and add a row to data/special_checks.json, "
                   "or post town news instead of the Reel. Never fill up with regular nights."))
    venues = [venue_of(e) for _, e in found]
    crowded = {v for v in venues if venues.count(v) > PER_VENUE}
    if crowded and any(venue_of(e) not in venues and not any(SP.same(SP.key(e["title"], e["venue"]), SP.key(o["title"], o["venue"])) for _, o in found) for e in pool):
        bad.append("more than %d specials from one venue while another venue has one" % PER_VENUE)
    if found and block.get("hook"):
        bad += hook_problems(block["hook"], found[0][0], found[0][1], J)
    return bad


def past_specials(start):
    """The shows in the last two weeks' fives."""
    out = []
    for f in sorted(x for x in os.listdir(DIR) if x.endswith(".json") and x[:-5] < start)[-2:]:
        for x in (json.load(open(os.path.join(DIR, f), encoding="utf-8")).get("specials") or {}).get("items") or []:
            out.append(SP.key(x.get("title") or "", x.get("venue") or ""))
    return out


def other_than_a_party(day, mine, J, used=()):
    """What a day's second bar night or party could have been, from what draft() itself may pick: neither of the two, at another venue,
    not shown on another day. Empty when one of the three at most is a bar night or a party."""
    if sum(map(night, mine)) < 2:
        return []
    venues = {e["venue"].lower() for e in mine}
    return [e for e in day if usable(e, J) and not night(e) and e["venue"].lower() not in venues and norm_title(e["title"]) not in used and not blocked(e)
            and not between(e, J) and not NEVER.search(e["title"]) and rank(e) >= 0]


def check(start=None, today=None):
    """Problems with this week's picks, from today on: something that repeats while something special was available."""
    start = start or WEEK.week_start().isoformat()
    p, today = load(start), today or WEEK.today_pv().isoformat()
    if not p:
        return ["no picks file for %s" % start]
    events = {e["id"]: e for e in SP.events_now()}
    J = SP.Judge(list(events.values()))
    bad = problems_for(p, events, J, start, today)
    if p.get("days_es") or p.get("specials_es"):
        bad += ["Spanish: " + x for x in problems_for(for_lang(p, "es"), events, J, start, today, "es", bool(p.get("specials_es"))) if x not in bad]
    return bad


def problems_for(p, events, J, start, today, lang="en", own_five=True):
    """check() for the readers of one language: an event they can't follow is never the better choice, and never theirs unless their five have it."""
    bad, good, once = [], SP.ORDER["limited"], SP.ORDER["special bar night"]
    five, mine_all = {x["id"] for x in (p.get("specials") or {}).get("items") or []}, {x["id"] for rows in (p.get("days") or {}).values() for x in rows}
    for d, rows in (p.get("days") or {}).items() if start >= "2027-01-04" else ():
        strange = [x for x in rows if x["id"] in events and suits(events[x["id"]], lang) >= 3]
        odd = [x for x in strange if x["id"] not in five]
        if d >= today and (odd or len(strange) > 1):
            bad.append("%s picks %s, %s; only one of the week's five may be" % (d, " and ".join(repr(x["title"]) for x in odd or strange), SPK.words(SPK.of(events[(odd or strange)[0]["id"]]["title"], events[(odd or strange)[0]["id"]]["venue"]))))
    events = {i: e for i, e in events.items() if suits(e, lang) < 3 or i in mine_all or own_five and i in five}
    # A festival picked on one day has had its turn: nothing repeats inside a week.
    turn = [(d, SP.key(events[x["id"]]["title"], events[x["id"]]["venue"])) for d, rows in p.get("days", {}).items() for x in rows if x["id"] in events]
    for d, rows in p.get("days", {}).items():
        if d < today:
            continue
        mine = [(x, events[x["id"]]) for x in rows if x["id"] in events]
        special = [x for x in events.values() if x["date"] == d and J.order(x) >= once and not NEVER.search(x["title"]) and not blocked(x)
                   and not any(dd != d and SP.same(k, SP.key(x["title"], x["venue"])) for dd, k in turn)]
        out = [e for _, e in mine if SP.outing(e) == "out"]
        if d >= "2027-01-01" and not any(x.get("mix_ok") for x, _ in mine):
            could = other_than_a_party([e for e in events.values() if e["date"] == d], [e for _, e in mine], J,
                                       {norm_title(events[x["id"]]["title"]) for dd, r in p["days"].items() if dd != d for x in r if x["id"] in events})
            if could:
                bad.append("%s has %d bar nights or parties, one at most, and there is %s" % (d, sum(night(e) for _, e in mine), "; ".join("%s at %s" % (o["title"], o["venue"]) for o in could[:3])))
        if start >= "2027-01-04" and mine and not out and not any(x.get("mix_ok") for x, _ in mine):
            could = elsewhere(d, events.values(), start, {norm_title(events[x["id"]]["title"]) for dd, r in p["days"].items() if dd != d for x in r if x["id"] in events})
            if could:
                bad.append("%s is all bars and stages, and there is %s" % (d, "; ".join("%s at %s" % (o["title"], o["venue"]) for o in could[:3])))
        for x, e in mine:
            if x.get("weekly_ok") or (len(out) == 1 and e is out[0] and not x.get("top")):   # the one thing away from the stages may be a weekly one
                continue
            if between(e, J) and lang != "en" and len({venue_of(o) for o in events.values() if o["date"] == d and suits(o, lang) < 3 and not between(o, J) and not blocked(o)
                                                       and not any(o.get(k) for k in ("service", "projected", "hh"))
                                                       and not (night(o) and J.tier(o) == 0) and not NEVER.search(o["title"])}) < 3:
                continue   # with fewer than three other places that suit them, a long run they enjoy is better than a show they can't follow
            if between(e, J):
                bad.append("%s picks %r in the middle of its run: a long run shows in its first and last week only" % (d, x["title"]))
                continue
            regular = J.tier(e) == 0
            if not regular and J.order(e) >= (good if x.get("top") else once):
                continue
            theirs = {SP.key("", o["venue"])[1] for _, o in mine if o is not e}
            above = lambda o: suits(o, lang) <= suits(e, lang) and (J.order(o) > J.order(e) or (regular and J.tier(o) == 2))   # a rarer show they follow less well is not the better one
            full = any(night(o) for _, o in mine if o is not e)   # the day has its bar night or party: a second one is not "better" than a game night or a film
            better = [o for o in special if above(o) and SP.key("", o["venue"])[1] not in theirs and o["id"] not in {q["id"] for q, _ in mine} and not (full and night(o))]
            if x.get("top"):  # the lead has to be the day's best, so a special in second place counts too
                better += [o for _, o in mine if o is not e and J.order(o) > J.order(e) and J.order(o) >= good and suits(o, lang) <= suits(e, lang)]
            if better:
                bad.append("%s %s %r (%s) while %s" % (d, "leads with" if x.get("top") else "picks", x["title"], J.judge(e)[1],
                           "; ".join("%s at %s is %s" % (o["title"], o["venue"], J.judge(o)[0]) for o in better[:3])))
    bad += block_problems(p, events, J, lang=lang) if lang == "en" or own_five else []
    w = p.get("eotw") or {}
    e = events.get(w.get("id"))
    if e and not w.get("weekly_ok") and J.order(e) < good and any(J.order(x) >= good for x in events.values()):
        bad.append("event of the week %r is %s" % (w["title"], J.judge(e)[1]))
    return bad


WEAK = re.compile(r"(?i)\b(vibes?|unforgettable|don'?t miss|must[- ]see|get ready|something for everyone|inolvidable|imperdible|no te lo pierdas)\b")


def plan_for(day, events, J, root=HERE, lang="en"):
    """The edited day (data/daily/<date>.json) as three picks with headlines, or [] when there is none, it was never checked, or one of
    the three can't be shown any more: then the drafted three stay. An editor outside this repo writes it (2026-12-31, the owner: "it looks
    like we're still just posting bar events. The posts ... are very dry and boring"): three different kinds of outing, one bar night at most,
    each with a headline that says why to go, in both languages, every claim held against the event's own page by a second reader. The cards,
    the site and the daily stories read the same file."""
    try:
        plan = json.load(open(os.path.join(root, "data", "daily", day + ".json"), encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = plan.get("picks_es" if lang == "es" else "picks") or []
    ok = lambda x: (x.get("id") in events and events[x["id"]]["date"] == day and not blocked(events[x["id"]])  # noqa: E731
                    and all(x.get(k) and not WEAK.search(x[k]) for k in ("hook", "line", "hook_es", "line_es")))
    if not plan.get("checked") or plan.get("date") != day or len(rows) != 3 or len({x.get("id") for x in rows}) != 3 or not all(map(ok, rows)):
        return []
    return rows


def edited(p, events=None, J=None, root=HERE):
    """Puts the edited days into a picks file, and says which days kept the drafted three. What the week's cover announces leads its day."""
    events = {e["id"]: e for e in (SP.events_now() if events is None else events)}
    J = J or SP.Judge(list(events.values()))
    import lines as LN
    kept, own = [], {}
    for lang in ("en", "es"):
        five = [x["id"] for x in (for_lang(p, lang).get("specials") or {}).get("items") or []]
        if lang == "es" and not p.get("specials_es"):   # a week with one five for both: what its Spanish readers can't follow doesn't bind their days
            five = [i for i in five if i not in events or suits(events[i], "es") < 3]
        for d, old in p["days"].items():
            rows = plan_for(d, events, J, root, lang)
            if lang == "es" and not rows:
                continue   # one three for both languages
            missing = [i for i in five if i in events and events[i]["date"] == d and i not in {x["id"] for x in rows}]
            if not rows or missing or any(x.get("by") == "hand" for x in old):
                kept.append((d + (" in Spanish" if lang == "es" else ""), "edited by hand" if any(x.get("by") == "hand" for x in old) else "no good plan" if not rows else "the plan leaves out " + ", ".join(events[i]["title"] for i in missing)))
                continue
            # the cover's specials lead, then what is on once or for a few dates, then the rest in the editor's order: --check asks the same of a lead.
            # What these readers can't follow never leads
            news = lambda x: J.order(events[x["id"]]) >= SP.ORDER["limited"]  # noqa: E731
            strange = lambda x: suits(events[x["id"]], lang) >= 3  # noqa: E731
            rows = sorted(rows, key=lambda x: (strange(x), five.index(x["id"]) if x["id"] in five else 9, not news(x), not news(x) and J.tier(events[x["id"]]) == 0))
            (own if lang == "es" else p["days"])[d] = [{"id": x["id"], "title": (LN.by_hand(events[x["id"]]) or {}).get("name") or x.get("name") or events[x["id"]]["title"], "venue": None, "hook": x["hook"], "hook_es": x["hook_es"],
                                                        "pitch": x["line"], "pitch_es": x["line_es"], "top": i == 0, "rarity": ": ".join(J.judge(events[x["id"]])), "by": "editor"} for i, x in enumerate(rows)]
    if own:
        p["days_es"] = own
    else:
        p.pop("days_es", None)
    return kept


def draft(start=None, events=None):
    start, write = start or WEEK.week_start().isoformat(), events is None  # a rehearsal with made-up events writes no sentences
    events = SP.events_now() if events is None else events
    J, had, past = SP.Judge(events), past_tops(start), past_picks(start)
    events = [e for e in events if start <= e["date"] <= WEEK.window(start)[-1].isoformat()]
    nights = {}
    for t in {(norm_title(e["title"]), e["date"]) for e in events}:
        nights[t[0]] = nights.get(t[0], 0) + 1
    # Special first (a festival, an opening night, a one-night show), then a short run, and only then the weekly
    # shows and bar nights; within a kind, the old queer-first ranking decides. A repeat lead goes to the back.
    # A last night is news even when the show has led before, and comes before a run that is only starting.
    R = lambda e: (10000 * grade(e, J) + 100 * J.order(e) + rank(e, nights)
                   + (30 if last_date(e, J) else -50 if norm_title(e["title"]) in had else 0) - every_night(e, J))
    # A day short of three is filled with that weekday's own nights, bingo and karaoke included, a different one each week.
    # What is on every night comes last (2026-12-30: a "Nightly local talent show" was a Monday pick).
    news = lambda e: J.order(e) >= SP.ORDER["unproven"]
    turn = lambda e: (news(e), R(e) if news(e) else 0, news(e) or can_open(e), not every_night(e, J), -shown(e, past), J.order(e), rank(e, nights))
    days, used = {}, set()
    for d in WEEK.window(start):
        day = sorted([e for e in events if e["date"] == d.isoformat() and usable(e, J)], key=turn, reverse=True)
        chosen, venues, party = [], set(), lambda e: SP.outing(e) in ("bar", "party")
        for full in (False, True):   # one bar night or party a day at most (the owner's yes, 2026-12-31): a second one only fills a day that has nothing else
            for e in day:
                v = e["venue"].lower()
                if len(chosen) == 3 or v in venues or rank(e, nights) < 0 or norm_title(e["title"]) in used or blocked(e) or between(e, J):
                    continue
                if party(e) and any(party(x) for x in chosen) and not full:
                    continue
                chosen.append(e)
                venues.add(v)
                used.add(norm_title(e["title"]))
        if chosen and not any(SP.outing(e) == "out" for e in chosen):   # the day's third pick goes to something that is not a bar or a stage
            other = [e for e in elsewhere(d.isoformat(), events, start, used) if e["venue"].lower() not in venues]
            if other:
                chosen = chosen[:2] + other[:1]
                used.add(norm_title(other[0]["title"]))
        days[d.isoformat()] = chosen
    # the event of the week is the first of the week's five (2026-12-30: the cover said Raja and the home page said a folk duo's last date)
    lead = next((e for e, _ in specials({"week_start": start}, events, J)), None)
    lead_es = next((e for e, _ in specials({"week_start": start, "lang": "es"}, events, J)), None) or lead
    best = lead or max((e for e in events if not NEVER.search(e["title"]) and not blocked(e)), key=lambda e: (R(e), e["date"] >= start), default=None)
    if write:
        sentences(list({e["id"]: e for e in sum(days.values(), []) + [best, lead_es] if e}.values()))
    import lines as LN
    name = lambda e: (LN.by_hand(e) or {}).get("name") or e["title"]  # a shorter name for a card, from data/hand_lines.json
    days = {d: [{"id": e["id"], "title": name(e), "venue": None, "pitch": pitch(e), "top": i == 0, "rarity": ": ".join(J.judge(e))}
                for i, e in enumerate(rows)] for d, rows in days.items()}  # best first
    of_week = lambda e: {"id": e["id"], "title": name(e), "pitch": pitch(e, 200), "why": "", "rarity": ": ".join(J.judge(e))} if e else None
    out = {"week_start": start, "status": "draft", "eotw": of_week(best), "specials": block_for(events, J, start), "days": days,
           "eotw_es": of_week(lead_es or best), "specials_es": block_for(events, J, start, "es")}   # the Spanish side's own (for_lang)
    if len(out["specials"]["items"]) < FEWEST:
        print("picks: only %d specials this week, %d at least for a Reel. Check listings at their source, or post town news; "
              "never fill up with regular nights." % (len(out["specials"]["items"]), FEWEST))
    return out


def selftest():
    import runs as RUNS
    ev = lambda i, t, v, d, c="cabaret", s=5: {"id": i, "title": t, "venue": v, "date": d, "category": c, "score": s, "sources": [],
                                              "description": "", "start_time": "19:00"}
    weekly = lambda a, n: [(WEEK.dt.date.fromisoformat(a) + WEEK.dt.timedelta(7 * k)).isoformat() for k in range(n)]
    show = lambda v, t, ds: {"venue": v, "title": t, "dates": ds}
    R = RUNS.Runs({"shows": [show("Act2PV", "Alpha", weekly("2027-01-06", 8)), show("Act2PV", "Bravo", weekly("2027-01-06", 8)),
                             show("Act2PV", "Charlie", weekly("2027-01-07", 8)), show("Coco Cabaret", "Delta", weekly("2027-01-06", 8)),
                             show("The Palm Cabaret and Bar", "Echo", weekly("2027-01-07", 8)), show("La Catrina Cantina", "Golf", weekly("2027-01-09", 8)),
                             show("Act2PV", "Foxtrot", weekly("2026-11-29", 7)), show("Act2PV", "Later", ["2027-03-01"]),
                             show("Coco Cabaret", "Hotel", weekly("2026-11-13", 11)), show("Coco Cabaret", "Later", ["2027-03-01"])]})
    E = [ev("a", "Alpha", "Act2PV", "2027-01-06"), ev("b", "Bravo", "Act2PV", "2027-01-06"), ev("c", "Charlie", "Act2PV", "2027-01-07"),
         ev("d", "Delta", "Coco Cabaret", "2027-01-06"), ev("e", "Echo", "The Palm Cabaret and Bar", "2027-01-07"),
         ev("g", "Golf", "La Catrina Cantina", "2027-01-09"), ev("f", "Foxtrot", "Act2PV", "2027-01-10", "music", 4),
         ev("h", "Hotel", "Coco Cabaret", "2027-01-08"), ev("m", "Gay+ Mixer", "Lalo's Bar", "2027-01-05", "community"),
         ev("w", "Weekly Bingo", "La Noche", "2027-01-08", "drag"), ev("n", "House Show", "The Bar", "2027-01-08", "drag")]
    J = SP.Judge(E, runs=R, season=[], bars=set(), seen=[["Weekly Bingo", "La Noche", "2027-01-01"]] + [["House Show", "The Bar", "2027-01-0%d" % d] for d in range(1, 8)], ahead=[],
                 checks=[{"title": "gay mixer", "venue": None, "kind": "limited", "why": "moves", "tag": ["New place this week", "x"]}])
    by = {e["id"]: e for e in E}
    five = [e["id"] for e, _ in specials({"week_start": "2027-01-04"}, E, J)]
    at = [venue_of(by[i]) for i in five]
    item = lambda i, **k: dict({"id": i, "title": by[i]["title"], "short": "A fact.", "short_es": "Un dato."}, **k)
    said = lambda items, **k: block_problems({"week_start": "2027-01-04", "status": "final", "specials": dict({"items": items}, **k)}, by, J)
    calm = type("J", (), {"judge": lambda s, e: ("special",), "order": lambda s, e: 9, "runs": type("R", (), {"moment": lambda s, *a: None})()})()
    two = [ev("p", "DJ Friday", "Bar One", "2027-01-08", "party"), ev("q", "80s Bash", "Sanctuary PV", "2027-01-08", "music"), ev("r", "Bravo", "Act2PV", "2027-01-08"),
           ev("s", "DJ Saturday", "Bar Two", "2027-01-09", "party")]
    class Clubs:   # every bar night is special, every show a regular one: the day the box had three parties in it (2027-01-01)
        runs = calm.runs
        tier = lambda s, e: 2 if night(e) else 0  # noqa: E731
        order = lambda s, e: 9 if night(e) else 0  # noqa: E731
        days_a_week = lambda s, e: 1  # noqa: E731
    clubs = [ev(i, "DJ " + n, "Bar " + n, "2027-01-08", "party") for i, n in (("p", "One"), ("q", "Two"), ("r", "Three"))]
    shows = [ev("s", "Show A", "Act2PV", "2027-01-08"), ev("t", "Show B", "Coco Cabaret", "2027-01-08")]
    box = lambda rows, three=None: sorted(e["id"] for e in tonight(rows, Clubs(), three))  # noqa: E731
    dance = clubs + shows + [ev("c", "Line Dance", "Community Center", "2027-01-08", "community")]
    ours = box(dance, [{"id": "q", "top": True}, {"id": "s"}, {"id": "c"}])
    could = lambda mine: [e["id"] for e in other_than_a_party(clubs + shows, mine, Clubs())]  # noqa: E731
    tests = [("one party in the Tonight box", box(clubs + shows) == ["p", "s", "t"], box(clubs + shows)), ("the day's three come first in it, a weekly class too", ours == ["c", "q", "s"], ours), ("a box with nothing else left fills up", box(clubs) == ["p", "q", "r"], box(clubs)),
             ("a second party in the day's three is refused", could(clubs[:2] + shows[:1]) == ["t"] and not could(clubs[:1] + shows), could(clubs[:2] + shows[:1])),
             ("one bar night or party a day", [e["id"] for e in choose(two, calm)] == ["p", "r", "s"], [e["id"] for e in choose(two, calm)]), ("five", len(five) == 5, five), ("last date in", "f" in five, five), ("no weekly, no mover, no long run in between", not {"m", "w", "h"} & set(five), five),
             ("two a venue at most", max(at.count(v) for v in at) <= 2, at), ("venues spread", len(set(at)) >= 4, at),
             ("labels", [J.label(by[i]) for i in ("a", "f", "w", "h", "m")] == ["Opening night", "Last date on sale", "Every Friday", "Every Friday", "New place this week"],
              [J.label(by[i]) for i in ("a", "f", "w", "h", "m")]),
             ("a full block passes", not said([item(i) for i in five], hook=[by[five[0]]["title"], "opens", DAY_EN[WEEK.dt.date.fromisoformat(by[five[0]]["date"]).weekday()]]),
              said([item(i) for i in five])),
             ("two items fail and say what to do", any("at least. Add from" in x for x in said([item("a"), item("d")])), said([item("a"), item("d")])),
             ("no short fails", any("short_es" in x for x in said([item("a"), item("d"), item("e", short_es="")])), ""),
             ("63 characters fail", any("63 characters" in x for x in said([item("a"), item("d"), item("e", short="x" * 63)])), ""),
             ("a weekly night fails", any("'Weekly Bingo'" in x for x in said([item("a"), item("d"), item("w")])), said([item("a"), item("d"), item("w")])),
             ("three from one venue fail", any("one venue" in x for x in said([item("a"), item("b"), item("c"), item("d")])), ""),
             ("a made-up hook fails", any("the hook says" in x for x in said([item("a"), item("d"), item("e")], hook=["Legend", "returns", "Friday"])), ""),
             ("a weekly night before an every-night one", weight(by["w"], J) > weight(by["n"], J) and J.days_a_week(by["n"]) >= 5, (weight(by["w"], J), weight(by["n"], J), J.usual(by["n"]))),
             ("a draft is not held to it", not block_problems({"week_start": "2027-01-04", "status": "draft", "specials": {"items": [item("a", short="")]}}, by, J), "")]
    for name, ok, got in tests:
        if not ok:
            print("WRONG", name, got)
    print("picks selftest: %d of %d right" % (sum(ok for _, ok, _ in tests), len(tests)))
    return 0 if all(ok for _, ok, _ in tests) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--check" in sys.argv:
        if not os.environ.get("PV_WEEK_START") and "--start" not in sys.argv:  # by default, the week we are in
            os.environ["PV_WEEK_START"] = SP.monday(WEEK.today_pv().isoformat())
        problems = check()
        for x in problems:
            print("WEEKLY LEAD", x)
        print("picks check %s: %d problems" % (WEEK.week_start(), len(problems)))
        sys.exit(1 if problems else 0)
    if "--edited" in sys.argv:  # after the editor has written data/daily/<date>.json for the week
        p = load()
        if not p:
            raise SystemExit("no picks file for %s: --draft first" % WEEK.week_start())
        if p.get("status") == "final" and "--force" not in sys.argv:
            raise SystemExit("the picks are final; pass --force to put the edited days in anyway")
        kept = edited(p)
        json.dump(p, open(path(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("edited days: %d of %d%s" % (len(p["days"]) - len(kept), len(p["days"]), "".join("; %s: %s" % k for k in kept)))
        sys.exit(0)
    if "--draft" in sys.argv:
        os.makedirs(DIR, exist_ok=True)
        p = path()
        had = load()
        if had and "--force" not in sys.argv and (had.get("eotw") or had.get("status") != "draft"):
            raise SystemExit("%s already exists; pass --force to overwrite it" % p)
        out = draft()
        if had and "--force" not in sys.argv and had.get("specials"):
            out["specials"] = had["specials"]  # a week's five written ahead of the build: kept, the rest is drafted around them
        json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("draft picks ->", p)
    else:
        print(json.dumps(load(), ensure_ascii=False, indent=1) if load() else "no picks file for %s" % WEEK.week_start())
