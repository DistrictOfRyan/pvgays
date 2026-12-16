#!/usr/bin/env python
"""Turn the list of accounts @outandaboutpv follows into the weekly Instagram watch list.

Built 2026-12-16. the owner: "Look at who out and about PV is following on their Instagram account ... all those accounts
are businesses and local things that have events. We need to make sure that we are adding all those events from all
those people that PV is following on Instagram to our scrape for PVgays." Out & About PV follows about 4,100 accounts,
most of them people, so every account gets one of two outcomes, written to data/ig_watch/follow_sources.json:
  watch  - a business, venue, group, event brand or performer in or around Vallarta whose posts Meta's API can read.
           tools/ig_venue_watch.py reads these every week and flags captions that name a date, a weekly night or a closure.
  skip   - with the reason: private account, already in the directory watch, the name reads as a private person or a
           business elsewhere (a cheap model reads the handle and display name), a personal account Meta cannot read,
           no place in or near Vallarta in its name, bio or website, or no post in 180 days.

    python tools/ig_follow_sources.py [--account outandaboutpv]
Needs data/ig_watch/following_<account>.json (tools/ig_following.py), TULSAGAYS_PAGE_ACCESS_TOKEN + IG_LOOKUP_ACCOUNT_ID
(as ig_venue_watch.py) and WORKER_API_KEY / WORKER_BASE_URL / WORKER_MODEL for the name pass. Only accounts not decided
before are looked at, so re-running after a fresh following read costs little. Exit 0 = every account decided,
2 = stopped at Meta's hourly limit (progress saved; rerun after the hour).
"""
import datetime as dt, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scrapers")); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools"))
import burly as B  # noqa: E402
import ig_venue_watch as W  # noqa: E402

OUT = os.path.join(ROOT, "data", "ig_watch", "follow_sources.json")
CACHE = os.path.join(ROOT, "data", "ig_watch", "follow_lookup_cache.json")
LOCAL = re.compile(r"vallarta|\bpv\b|pvr\b|puertovallarta|bucer[ií]as|sayulita|punta ?mita|mismaloya|yelapa|nayarit|jalisco|"
                   r"banderas|zona rom[aá]ntica|romantic zone|conchas chinas|amapas|versalles|pitillal|marina vallarta|"
                   r"la cruz de huanacaxtle|san pancho|lo de marcos|el tuito|boca de tomatl|quimixto|las [aá]nimas|"
                   r"nuevo vallarta|5 de diciembre|centro pv|malec[oó]n", re.I)
KEEP_KINDS = {"business", "organization", "event", "performer"}


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def name_pass(rows):
    """[(handle, display name)] -> {handle: (kind, reason)} from a cheap model, 120 at a time."""
    from openai import OpenAI
    client = OpenAI(api_key=os.environ["WORKER_API_KEY"], base_url=os.environ.get("WORKER_BASE_URL") or "https://api.deepseek.com")
    model = os.environ.get("WORKER_MODEL") or "deepseek-chat"
    out = {}
    for i in range(0, len(rows), 120):
        chunk = rows[i:i + 120]
        listing = "\n".join("%s | %s" % (h, n or "") for h, n in chunk)
        prompt = ("Each line is an Instagram handle and its display name, from the accounts a Puerto Vallarta (Mexico) LGBTQ+ "
                  "news site follows. Label each one with exactly one kind:\n"
                  "business = a bar, club, restaurant, cafe, hotel, spa, gym, shop, tour, gallery, theater or other place or company\n"
                  "organization = a nonprofit, community group, club, team, government or school\n"
                  "event = an event brand, party series, festival or promoter\n"
                  "performer = a drag artist, DJ, singer, musician, comedian, dancer or show\n"
                  "person = a private individual (a person's name or a personal handle)\n"
                  "media = a magazine, news site, blog, travel influencer or guide\n"
                  "When a name could be a business or a performer, choose that over person. Answer with JSON only: "
                  '{"handle": ["kind", "five-word reason"], ...} with every handle.\n\n' + listing)
        for attempt in range(3):
            try:
                r = client.chat.completions.create(model=model, messages=[{"role": "user", "content": prompt}],
                                                   temperature=0, response_format={"type": "json_object"})
                got = json.loads(r.choices[0].message.content)
                break
            except Exception as ex:  # noqa: BLE001
                got = {}
                err = ex
        for h, n in chunk:
            v = got.get(h) or got.get("@" + h)
            if isinstance(v, list) and v:
                out[h] = (str(v[0]).lower(), str(v[1]) if len(v) > 1 else "")
            else:
                out[h] = ("unlabeled", "the name pass returned nothing for it")
        print("  name pass: %d/%d" % (min(i + 120, len(rows)), len(rows)), flush=True)
    return out


def lookup(handles, cache, limited):
    """business_discovery for handles not in cache, 10 per call through field aliases. Personal or missing accounts fail
    the whole call and Meta names them, so each is dropped and the rest asked again."""
    fields = "{username,name,biography,website,followers_count,media_count,media.limit(1){timestamp}}"
    todo = [h for h in handles if h not in cache]
    for i in range(0, len(todo), 10):
        rest = todo[i:i + 10]
        while rest:
            if limited:
                return
            f = ",".join("business_discovery.username(%s).as(%s)%s" % (h, W.alias(j), fields) for j, h in enumerate(rest))
            try:
                r = B.graph(f)
                for j, h in enumerate(rest):
                    v = r.get(W.alias(j)) or {}
                    cache[h] = {"name": v.get("name") or "", "bio": v.get("biography") or "", "website": v.get("website") or "",
                                "followers": v.get("followers_count"), "posts": v.get("media_count"),
                                "last_post": ((v.get("media") or {}).get("data") or [{}])[0].get("timestamp", "")[:10]}
                break
            except B.RateLimited as ex:
                limited.append(str(ex))
                return
            except Exception as ex:  # noqa: BLE001
                body = ex.read().decode("utf-8", "replace") if hasattr(ex, "read") else str(ex)
                m = re.search(r"username: ([A-Za-z0-9_.]+) cannot be found", body)
                bad = m.group(1).lower() if m else ""
                if bad in rest:
                    cache[bad] = {"error": "personal"}
                    rest.remove(bad)
                    continue
                for h in rest:
                    cache[h] = {"error": body[:160]}
                break
        if (i // 10) % 10 == 9:
            json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            print("  looked up %d/%d (Meta usage %s%%)" % (min(i + 10, len(todo)), len(todo), B.APP_USAGE.get("call_count", "?")), flush=True)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    acct = sys.argv[sys.argv.index("--account") + 1].lstrip("@").lower() if "--account" in sys.argv else "outandaboutpv"
    fol = load(os.path.join(ROOT, "data", "ig_watch", "following_%s.json" % acct), None)
    if not fol:
        print("no following list: run python tools/ig_following.py --account %s" % acct)
        return 1
    prof = fol.get("profiles", {})
    res = load(OUT, {"account": acct, "watch": {}, "skip": {}})
    decided = set(res["watch"]) | set(res["skip"])
    directory = W.watch_list()
    today = dt.date.today()
    new = [h for h in fol["handles"] if h not in decided]
    print("%d followed, %d decided before, %d new" % (len(fol["handles"]), len(decided), len(new)))

    names_needed = []
    for h in new:
        if h in directory:
            res["skip"][h] = "already watched through the directory (%s)" % directory[h]
        elif prof.get(h, {}).get("private"):
            res["skip"][h] = "private account: Instagram shows its posts only to followers"
        else:
            names_needed.append(h)
    kinds = name_pass([(h, prof.get(h, {}).get("name", "")) for h in names_needed]) if names_needed else {}
    candidates = []
    for h in names_needed:
        k, why = kinds[h]
        if k in KEEP_KINDS or k == "unlabeled":
            candidates.append(h)
        else:
            res["skip"][h] = "the name reads as %s (%s): %s" % ("a private person" if k == "person" else "media, not a host" if k == "media" else k,
                                                               prof.get(h, {}).get("name") or h, why)
    print("%d to look up after the name pass" % len(candidates))

    cache, limited = load(CACHE, {}), []
    lookup(candidates, cache, limited)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    for h in candidates:
        v = cache.get(h)
        if v is None:
            continue  # not looked up yet (hourly limit): decided on the next run
        if v.get("error") == "personal":
            res["skip"][h] = "personal Instagram account: Meta's API cannot read its posts"
            continue
        if v.get("error"):
            res["skip"][h] = "lookup failed: " + v["error"][:120]
            continue
        text = " ".join([h, v["name"], v["bio"], v["website"]])
        if not LOCAL.search(text):
            res["skip"][h] = "no place in or near Vallarta in its name, bio or website"
            continue
        if not v["last_post"] or (today - dt.date.fromisoformat(v["last_post"])).days > 180:
            res["skip"][h] = "no post in 180 days (last: %s)" % (v["last_post"] or "none")
            continue
        res["watch"][h] = {"name": v["name"] or h, "kind": kinds[h][0], "bio": re.sub(r"\s+", " ", v["bio"])[:200],
                           "website": v["website"], "followers": v["followers"], "last_post": v["last_post"],
                           "added": today.isoformat(), "why": "followed by @%s" % acct}
    res["built"] = dt.datetime.now().isoformat(timespec="seconds")
    res["followed"] = len(fol["handles"])
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    left = len(fol["handles"]) - len(res["watch"]) - len(res["skip"])
    print("watch %d | skip %d | undecided %d -> %s" % (len(res["watch"]), len(res["skip"]), left, os.path.relpath(OUT, ROOT)))
    if limited:
        print("INCOMPLETE: stopped at Meta's hourly limit (%s); rerun after the hour" % limited[0])
        return 2
    return 0 if left == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
