#!/usr/bin/env python
"""Weekly Instagram watch: what did every queer venue post about the coming week?

Built 2026-12-11. Most PV gay bars announce their nights on Instagram only, and before this nothing read a venue's own
account (the Instagram rows in the week came second-hand through Burly Bottom Designs' list). The same day, this sweep
found The Red Door's Karaoke Sundays, Elixir's Dec 15 concert, Jardin's weekend talent brunches and Tunnel Bar's
Dec 16 closure, none of which any guide carried.

For every live directory venue with queer level 3+ and an Instagram handle (plus the local businesses and event groups
that @outandaboutpv follows, data/ig_watch/follow_sources.json, added 2026-12-16), it asks Instagram's Graph API
(business_discovery) for the latest 30 posts and flags captions that name a date in the target week, say
"every <weekday>" / "todos los <dia>", or say closed / cerrado. Flagged posts are candidates: a person reads the
post and adds a row to data/venue_posts.json with the post URL and the exact words.

NAMED NIGHT lines (added 2026-12-30) set what a directory venue's post says about one night beside the row we have for
that night, for the 14 days from the week's Monday, and mark "our line is generic" when our title is only the venue or
says festival, party or live music without the name in the post. Two real misses caused this: Industry's seven named
parties showed as "New Year's festival" seven nights running, and CC Slaughter's posted a named midnight guest with the
date only in the picture. `--selftest` replays both with no network.

    python tools/ig_venue_watch.py [--week YYYY-MM-DD] [--fresh | --skipped]    writes data/ig_watch/<week>.json, prints the flags
    (a rerun within 6 hours resumes: it asks only for the accounts the hourly limit skipped; --fresh reads them all again;
    --skipped resumes at any age, for a week whose second run never happened)
Needs TULSAGAYS_PAGE_ACCESS_TOKEN and IG_LOOKUP_ACCOUNT_ID in the environment. Personal accounts (code 110) are listed
as unreadable; their posts need a browser. Accounts are read 8 to a call (field aliases), so ~60 calls a run; Meta's hourly limit is shared with Tulsa Gays, so on
hitting it the rest are skipped and the run exits 2 (rerun after the hour).
"""
import datetime as dt, json, os, re, sys, unicodedata, concurrent.futures as cf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scrapers")); sys.path.insert(0, ROOT)
import burly as B  # noqa: E402  (B.graph: the Graph API call, token from env)
import week as WEEK  # noqa: E402

EN_M = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
ES_M = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
EN_D = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
ES_D = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]


def fold(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def handle_of(u):
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", u or "", re.I) or re.match(r"@?([A-Za-z0-9_.]{3,})$", (u or "").strip())
    h = m.group(1).rstrip(".").lower() if m else ""
    return "" if h in ("p", "reel", "explore", "stories") else h


def date_patterns(days):
    pats = []
    for d in days:
        en, es, ab = EN_M[d.month - 1], ES_M[d.month - 1], EN_M[d.month - 1][:3]
        n = d.day
        pats += [r"\b%s\.? ?%d(st|nd|rd|th)?\b" % (ab, n), r"\b%s %d\b" % (en, n), r"\b%d(st|nd|rd|th)? (of )?%s\b" % (n, en),
                 r"\b%d de %s\b" % (n, es), r"\b%d %s\b" % (n, es[:3]), r"\b%d/%d\b" % (d.month, n), r"\b%d/%d\b" % (n, d.month),
                 r"\bdic(iembre)?\.? %d\b" % n if d.month == 12 else r"$^"]
    return re.compile("|".join(pats))


AHEAD = 14  # days of posts to set against our rows
# who is on: a named guest, in the words venues use. The picture may hold the date, so these count with no date in the words.
GUEST = re.compile(r"\b(?:miss|special guests?|guest dj|invitad[oa] especial|dj internacional|international dj|ganador[a]? de|winner of)\s+@?([a-z0-9_.]{4,})")
GUEST_WORDS = re.compile(r"\b(special guest|invitad[oa]|ganador[a]?|winner|lamasdraga|mas draga|rupaul|drag ?race|por primera vez|for the first time|live show)\b")
NEW_YEAR = re.compile(r"\b(nye|new year'?s? eve|fin de (?:el )?ano|(?:comenzando|recibiendo|starting) (?:el )?(?:ano |year )?20\d\d)\b")
# "WELCOME PARTY | Monday, Dec 28": a program line, one name per night
PROGRAM = re.compile(r"(?:^|[^\w'])([A-Z0-9][A-Z0-9'&.! ]{2,40}?)\s*\|\s*(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,?\s*)?"
                     r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*(\d{1,2})")
GENERIC_WORDS = re.compile(r"\b(festival|party|fiesta|live music|musica en vivo)\b")
PLAIN = {"the", "bar", "and", "pv", "puerto", "vallarta", "night", "nights", "club", "party", "new", "years", "year", "show", "drag", "dj", "de", "el", "la", "at"}


def words_of(t):
    return set(re.findall(r"[a-z0-9]+", fold(t).replace("'", ""))) - PLAIN


def venue_key(v):
    return " ".join(re.findall(r"[a-z0-9]+", fold(v).replace("'", "").replace("\u2019", ""))).replace(" puerto vallarta", "").replace(" pv", "")


def said_nights(caption, start):
    """{date: [names the post gives that night]} for the 14 days from `start`. An empty list is a date with no name."""
    days = [start + dt.timedelta(days=i) for i in range(AHEAD)]
    text, c, out = caption or "", fold(caption), {}
    for m in PROGRAM.finditer(text):
        month, n = EN_M.index(next(x for x in EN_M if x.startswith(m.group(2).lower()))) + 1, int(m.group(3))
        for d in days:
            if (d.month, d.day) == (month, n):
                out.setdefault(d, []).append(" ".join(m.group(1).split()))
    guests = [g.strip("._") for g in GUEST.findall(c) if g not in ("internacional", "residente", "especial", "br", "desde", "queen", "queens")]
    dated = [d for d in days if date_patterns([d]).search(c)]
    if NEW_YEAR.search(c) and not dated:  # "Comenzando el 2027": the night is in the words, the date only in the picture
        dated = [d for d in days if (d.month, d.day) in ((12, 31), (1, 1))]
    for d in dated:
        out.setdefault(d, [])
        if len(dated) <= 2:  # a post naming a whole run of dates doesn't say who is on which
            out[d] += [g for g in guests if g not in out[d]]
    return out


def generic(title, venue, names):
    """Our line says less than the post: only the venue's name, or a festival, party or live music, without the post's name."""
    mine = words_of(title)
    short = "".join(w if w == "pv" else w[0] for w in re.findall(r"[a-z0-9]+", fold(title)))  # "WPPV" is "White Party PV"
    if any(len(n) >= 4 and short.startswith(fold(n)) for n in names):
        return False
    if any(words_of(n) and (words_of(n) <= mine or any(w in n.lower() for w in mine if len(w) >= 6)) for n in names):
        return False
    return not (mine - words_of(venue)) or bool(GENERIC_WORDS.search(fold(title)))


def named_nights(flags, rows, start):
    """The NAMED NIGHT list: [{date, venue, names, url, said, ours: [titles], generic}], generic and named first.
    `flags` need venue, url, posted and the whole caption; `rows` are events (date, venue, title)."""
    seen, out = {}, []
    have = {e["date"] for e in rows}
    for f in flags:
        c = fold(f["caption"])
        nights = said_nights(f["caption"], start)
        if not nights and (GUEST_WORDS.search(c) or GUEST.search(c)):
            nights = {None: [g.strip("._") for g in GUEST.findall(c)]}  # a guest and no date: open the picture
        for d, names in nights.items():
            key = (venue_key(f["venue"]), d)
            x = seen.get(key)
            if not x:
                x = seen[key] = {"date": d.isoformat() if d else "", "venue": f["venue"], "names": [], "url": f["url"],
                                 "said": " ".join(f["caption"].split())[:200]}
                out.append(x)
            if names and not x["names"]:
                x["url"], x["said"] = f["url"], " ".join(f["caption"].split())[:200]
            x["names"] += [n for n in names if n not in x["names"]]
    for x in out:
        v = venue_key(x["venue"])
        mine = [e for e in rows if e["date"] == x["date"] and (venue_key(e["venue"]) == v or venue_key(e["venue"]).startswith(v + " ") or v.startswith(venue_key(e["venue"]) + " "))]
        x["ours"] = [e["title"] for e in mine]
        x["listed"] = x["date"] in have
        x["generic"] = bool(mine) and all(generic(e["title"], e["venue"], x["names"]) for e in mine)
    return sorted(out, key=lambda x: (not x["generic"], not x["names"], x["date"] or "9", x["venue"]))


def our_rows():
    """Every row we hold, built week and hand-added posts, so a night is set beside all of them."""
    rows = []
    for name in ("week_events.json", "venue_posts.json"):
        try:
            d = json.load(open(os.path.join(ROOT, "data", name), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        d = d if isinstance(d, list) else d.get("events") or d.get("rows") or d.get("posts") or []
        rows += [e for e in d if isinstance(e, dict) and e.get("date") and e.get("venue") and e.get("title")]
    return rows


def print_named(named):
    for x in named:
        ours = "; ".join(x["ours"]) or ("no row for that night" if x["listed"] else "that date is not built yet")
        print("NAMED NIGHT %s  %s%s\n      ours: %s%s\n      post: %s  %s"
              % (x["date"] or "date only in the picture", x["venue"], ": " + ", ".join(x["names"]) if x["names"] else "",
                 ours, "   <- our line is generic" if x["generic"] else "", x["url"], x["said"]))


def selftest():
    """The two real misses of the week of December 28, 2026, from the venues' own captions. No network."""
    start = dt.date(2026, 12, 28)
    industry = ("NEW YEAR\u2019S CELEBRATION IS SET! Seven days. Incredible DJs.\nWELCOME PARTY | Monday, Dec 28 djbriansolis alan_pilo_official\n"
                "DARKNESS | Tuesday, Dec 29 djabelaguilera luisvazquezdj\nWPPV | Wednesday, Dec 30 bravatdj dj_diego_alvarez\n"
                "METAMORPHOSIS | Dec 31 \u2013 Jan 01 ivanguzmandj\nBLACK PARTY | Friday, Jan 01 adealanismusic\n"
                "RED ROOM | Saturday, Jan 02 djalexacosta\nCLOSING PARTY | Sunday, Jan 03 joserendondj alaanrossedj")
    ccs = ("Comenzando el 2027 con un REYNA DESDE lamasdraga La Gatita Galactica Ganadora de la temporada 6 Miss thecattriona_ "
           "ft Delta Queens Live show at Midnight 12:00 am #nye2027 Terminando el Show Abrimos pista con nuestro invitado Especial")
    flags = [{"venue": "Industry Night Club PV", "url": "u1", "posted": "2026-12-19", "caption": industry},
             {"venue": "CC Slaughter's", "url": "u2", "posted": "2026-12-22", "caption": ccs}]
    rows = [{"date": (start + dt.timedelta(i)).isoformat(), "venue": "Industry Night Club PV", "title": "Industry New Year\u2019s Celebration Festival Puerto Vallarta"} for i in range(7)]
    rows.append({"date": "2027-01-01", "venue": "CC Slaughters", "title": "New Year\u2019s Party"})
    got = named_nights(flags, rows, start)
    at = {(x["venue"], x["date"]): x for x in got}
    ind = lambda d: at.get(("Industry Night Club PV", d), {})
    cc = at.get(("CC Slaughter's", "2027-01-01"), {})
    want = [("each of Industry's seven nights is its own line", all(ind((start + dt.timedelta(i)).isoformat()) for i in range(7))),
            ("Monday is named Welcome Party", "WELCOME PARTY" in ind("2026-12-28").get("names", [])),
            ("Wednesday is named WPPV", "WPPV" in ind("2026-12-30").get("names", [])),
            ("Industry's festival row is marked generic", all(ind((start + dt.timedelta(i)).isoformat()).get("generic") for i in range(7))),
            ("Cattriona is flagged with no date in the words", "thecattriona" in cc.get("names", [])),
            ("our New Year's party row beside it is marked generic", cc.get("generic") is True),
            ("a row that carries the post's name is not generic", not generic("Black Party at Industry", "Industry Night Club PV", ["BLACK PARTY"])
             and not generic("Cattriona, winner of La M\u00e1s Draga", "CC Slaughter's", ["thecattriona"])),
            ("an initials name is read as our title", not generic("White Party PV at Industry", "Industry Night Club PV", ["WPPV"])),
            ("a venue's name alone is generic", generic("CC Slaughter's", "CC Slaughter's", ["thecattriona"]))]
    for name, ok in want:
        print("ok  " if ok else "FAIL", name)
    print("named-night selftest: %d of %d right" % (sum(ok for _, ok in want), len(want)))
    return 0 if all(ok for _, ok in want) else 1


def watch_list(only_flagged=False):
    """handle -> venue name for every live directory entry with an Instagram handle that is queer level 3+, or that
    carries "watch": true (an account the owner asked us to watch, added 2026-12-14 for YOGA POP-UP, Puerto Vallarta).
    A watched account's newest posts are flagged even with an empty caption, because some post class news as images."""
    master = json.load(open(os.path.join(ROOT, "data", "pv_master.json"), encoding="utf-8"))
    todo = {}
    for e in master:
        h = handle_of(e.get("instagram"))
        if not h or e.get("status") in ("closed", "dormant"):
            continue
        if e.get("watch") or (not only_flagged and int(e.get("queer_level") or 0) >= 3):
            todo.setdefault(h, e["name"])
    return todo


FOLLOW_SOURCES = os.path.join(ROOT, "data", "ig_watch", "follow_sources.json")


def follow_sources():
    """handle -> name for the Puerto Vallarta businesses and event groups that Out & About PV (@outandaboutpv) follows.

    Added 2026-12-16. The owner: "make sure that we are adding all those events from all those people that PV is following
    on Instagram to our scrape". tools/ig_following.py reads the list, tools/ig_follow_sources.py keeps the business and
    creator accounts that are in or around Vallarta and writes data/ig_watch/follow_sources.json (local, gitignored).
    They are read at any queer level and flagged only when a caption names a date in the week, a standing weekly night or a
    closure, so a restaurant's daily food photo is not a flag."""
    try:
        d = json.load(open(FOLLOW_SOURCES, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    import blocklist as BL  # 2026-12-23: a blocked venue's account is never scraped, even from an old file
    return {h: (v.get("name") or h) for h, v in d.get("watch", {}).items()
            if not BL.blocked({"user": h, "name": v.get("name"), "website": v.get("website")})}


def performers():
    """handle -> name for the women on the women's page whose own account Meta answers for (data/women_pv.json, "instagram").
    Added 2026-12-31: Joi Carter's Friday late set at Social Club and Kim Archer's New Year's Eve were announced on their own accounts."""
    d = json.load(open(os.path.join(ROOT, "data", "women_pv.json"), encoding="utf-8"))
    return {p["instagram"].lower(): p["name"] for p in d["performers"] if p.get("instagram")}


def last_skipped(wk):
    """Handles the newest earlier run could not reach because of Meta's hourly limit."""
    d = os.path.join(ROOT, "data", "ig_watch")
    runs = sorted(f for f in (os.listdir(d) if os.path.isdir(d) else []) if re.fullmatch(r"\d{4}-\d\d-\d\d\.json", f) and f[:10] < wk)
    if not runs:
        return set()
    if runs[-1] not in _LAST:
        _LAST[runs[-1]] = {u["handle"] for u in json.load(open(os.path.join(d, runs[-1]), encoding="utf-8")).get("unreadable", [])
                           if str(u.get("why", "")).startswith("skipped")}
    return _LAST[runs[-1]]


_LAST = {}


def alias(i):
    """Graph field aliases must be letters only ("u0 is not a valid name")."""
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(97 + r) + s
    return "acct" + s


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    wk = sys.argv[sys.argv.index("--week") + 1] if "--week" in sys.argv else WEEK.window()[0].isoformat()
    start = dt.date.fromisoformat(wk)
    days = [start + dt.timedelta(days=i) for i in range(7)]
    dates = date_patterns(days)
    every = re.compile(r"\b(every|each) (%s)s?\b|\btodos los (%s)\b|\bcada (%s)\b|\bnightly\b|\bevery night\b|\btodas las noches\b"
                       % ("|".join(EN_D), "|".join(ES_D), "|".join(ES_D)))
    closed = re.compile(r"\bclosed\b|\bcerrad[oa]s?\b|\bpermaneceremos cerrados\b")
    todo = watch_list()
    watched = watch_list(only_flagged=True)
    follows = 0
    for h, name in {**performers(), **follow_sources()}.items():
        if h not in todo:
            todo[h] = name
            follows += 1

    limited = []
    MEDIA = "{username,media.limit(30){caption,timestamp,permalink}}"
    MEDIA_FOLLOW = "{username,media.limit(12){caption,timestamp,permalink}}"  # 12 posts cover two weeks for nearly all; less API time

    def look_many(hs, media=MEDIA):
        """Up to 8 accounts in one Graph call, through field aliases, so ~400 accounts fit in Meta's hourly allowance.
        One personal or missing account fails the whole call and Meta's error names it: drop that one, ask again."""
        out, rest = {}, list(hs)
        while rest:
            if limited:
                out.update({h: {"error": "skipped: Meta hourly limit"} for h in rest})
                break
            f = ",".join("business_discovery.username(%s).as(%s)%s" % (h, alias(i), media) for i, h in enumerate(rest))
            try:
                r = B.graph(f)
                for i, h in enumerate(rest):
                    out[h] = r.get(alias(i)) or {"error": "no data returned"}
                break
            except B.RateLimited as ex:
                limited.append(str(ex))
            except Exception as ex:
                body = ex.read().decode("utf-8", "replace") if hasattr(ex, "read") else ""
                m = re.search(r"username: ([A-Za-z0-9_.]+) cannot be found", body)
                bad = m.group(1).lower() if m else ""
                if bad in rest:
                    out[bad] = {"error": "(#110) Invalid user id: personal account or not found"}
                    rest.remove(bad)
                    continue
                for h in rest:  # some other error: ask one by one so a single bad account cannot hide the rest
                    out[h] = look(h)[1]
                break
        return out

    def look(h):
        if limited:  # Meta's hourly limit (shared with Tulsa Gays) already hit: ask nothing more
            return h, {"error": "skipped: Meta hourly limit"}
        try:
            return h, B.graph("business_discovery.username(%s){username,media.limit(30){caption,timestamp,permalink}}" % h)["business_discovery"]
        except B.RateLimited as ex:
            limited.append(str(ex))
            return h, {"error": "skipped: Meta hourly limit"}
        except Exception as ex:
            body = ex.read().decode("utf-8", "replace") if hasattr(ex, "read") else ""
            return h, {"error": (str(ex) + " " + body)[:200]}

    # With Out & About PV's follows the list is ~680 accounts, more than one hour of Meta's allowance, so a rerun after the hour
    # must finish the job rather than start over (12/16: the first run read 304 and stopped at 93%). A rerun of the same week
    # within 6 hours keeps every account already read and asks only for the ones the limit skipped. --fresh reads them all.
    raw_path = os.path.join(ROOT, "data", "ig_watch", wk + ".raw.json")
    res = {}
    if "--fresh" not in sys.argv and os.path.exists(raw_path):
        try:
            prev = json.load(open(raw_path, encoding="utf-8"))
            age = dt.datetime.now() - dt.datetime.fromisoformat(prev["run_at"])
            if age < dt.timedelta(hours=6) or "--skipped" in sys.argv:
                res = {h: v for h, v in prev["res"].items() if h in todo and not str(v.get("error", "")).startswith("skipped")}
                print("resuming: %d accounts already read %d min ago, %d left to ask" % (len(res), age.seconds // 60, len(todo) - len(res)))
        except (ValueError, KeyError, OSError):
            res = {}
    directory = set(watch_list())
    left = [h for h in todo if h not in res]
    own = sorted(h for h in left if h in directory)
    # Accounts the limit skipped in the last run go first. In plain alphabetical order the same tail (s to z: The Top, Villa
    # Tita, Twisted Palms) was the part skipped every time the second run did not happen (2026-12-24).
    extra = sorted((h for h in left if h not in directory), key=lambda h: (h not in last_skipped(wk), h))
    jobs = [(own[i:i + 8], MEDIA) for i in range(0, len(own), 8)] + [(extra[i:i + 8], MEDIA_FOLLOW) for i in range(0, len(extra), 8)]
    with cf.ThreadPoolExecutor(3) as ex:
        for part in ex.map(lambda j: look_many(*j), jobs):
            res.update(part)
    os.makedirs(os.path.dirname(raw_path), exist_ok=True)
    json.dump({"week": wk, "run_at": dt.datetime.now().isoformat(timespec="seconds"), "res": res},
              open(raw_path, "w", encoding="utf-8"), ensure_ascii=False)
    since = (start - dt.timedelta(days=14)).isoformat()
    flags, unreadable, said = [], [], []
    for h, v in sorted(res.items()):
        if "error" in v:
            unreadable.append({"handle": h, "venue": todo[h], "why": "personal account or not found" if "110" in v["error"] or "Invalid user" in v["error"] else v["error"][:80]})
            continue
        for p in v.get("media", {}).get("data", []):
            if p["timestamp"][:10] < since:
                continue
            c = fold(p.get("caption"))
            why = [k for k, rx in (("date in week", dates), ("standing weekly", every), ("closure", closed)) if rx.search(c)]
            if not why and h in watched and p["timestamp"][:10] >= (start - dt.timedelta(days=7)).isoformat():
                why = ["watched account: read the image or Story" if not c.strip() else "watched account"]
            if h in directory and (why or said_nights(p.get("caption"), start) or GUEST.search(c)):
                said.append({"venue": todo[h], "url": p["permalink"], "posted": p["timestamp"][:10], "caption": p.get("caption") or ""})
            if why:
                flags.append({"venue": todo[h], "handle": h, "posted": p["timestamp"][:10], "url": p["permalink"], "why": why,
                              "caption": re.sub(r"\s+", " ", p.get("caption") or "")[:600]})
    named = named_nights(said, our_rows(), start)
    out = os.path.join(ROOT, "data", "ig_watch")
    os.makedirs(out, exist_ok=True)
    json.dump({"week": wk, "run_at": dt.datetime.now().isoformat(timespec="seconds"), "handles": len(todo), "follow_sources": follows,
               "readable": len(todo) - len(unreadable), "named_nights": named, "flags": flags, "unreadable": unreadable},
              open(os.path.join(out, wk + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for f in flags:
        print("%s  %-28s %-26s %s\n      %s" % (f["posted"], f["venue"][:28], ",".join(f["why"]), f["url"], f["caption"][:220]))
    print_named(named)
    print("%d named nights, %d where our line is generic" % (len(named), sum(x["generic"] for x in named)))
    print("%d handles (%d from @outandaboutpv's follows), %d readable, %d unreadable, %d flagged posts -> data/ig_watch/%s.json"
          % (len(todo), follows, len(todo) - len(unreadable), len(unreadable), len(flags), wk))
    skipped = [u["handle"] for u in unreadable if u["why"].startswith("skipped")]
    if skipped:
        print("INCOMPLETE: %d handles skipped at Meta's hourly limit (%s); rerun after the hour" % (len(skipped), limited[0]))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
