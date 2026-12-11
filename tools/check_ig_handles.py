"""Check that the Instagram handles in the directory are real Puerto Vallarta accounts.

Asks Instagram's own Graph API (business_discovery) for each handle's name, bio and website.
A business or creator account must mention Vallarta/PV, its address street, or its own name.
A personal account cannot be read this way (Instagram answers code 110); it is reported, not failed.

  python tools/check_ig_handles.py            every directory entry with an instagram link
  python tools/check_ig_handles.py h1 h2 ...  just these handles
  --fresh                                     ignore the 30-day cache in data/ig_handle_checks.json
Instagram's answer for each handle is cached for 30 days (a personal-account answer too), so the weekly run only
asks about new handles. Meta's hourly limit is shared with Tulsa Gays: on hitting it the check stops, keeps what it
learned, and exits 2 ("rerun after the hour"), never reporting unchecked handles as mismatches.
Needs TULSAGAYS_PAGE_ACCESS_TOKEN and IG_LOOKUP_ACCOUNT_ID in the environment.
"""
import datetime as dt, json, os, re, sys, unicodedata
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scrapers"))
import burly as B

ROOT = os.path.join(os.path.dirname(__file__), "..")


def fold(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def handle_of(url):
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", url or "", re.I)
    return m.group(1).rstrip(".").lower() if m else ""


CACHE = os.path.join(ROOT, "data", "ig_handle_checks.json")
CACHE_DAYS = 30


def look(h, cache, fresh=False):
    c = cache.get(h)
    if c and not fresh and (dt.date.today() - dt.date.fromisoformat(c["checked"])).days <= CACHE_DAYS:
        return c["info"]
    try:
        info = B.graph("business_discovery.username(%s){username,name,biography,website,followers_count,media_count}" % h)["business_discovery"]
    except B.RateLimited:
        raise
    except Exception as ex:
        body = ex.read().decode("utf-8", "replace") if hasattr(ex, "read") else ""
        info = {"error": (str(ex) + " " + body)[:240]}
        if not ("110" in info["error"] or "Invalid user id" in info["error"]):
            return info  # a transient error is never cached
    cache[h] = {"checked": dt.date.today().isoformat(), "info": info}
    return info


def verdict(entry, info):
    if "error" in info:
        if "110" in info["error"] or "Invalid user id" in info["error"]:
            return "personal", "personal or missing account (API cannot read it)"
        return "error", info["error"]
    text = fold(" ".join(str(info.get(k) or "") for k in ("username", "name", "biography", "website")))
    name_toks = [t for t in re.split(r"[^a-z0-9]+", fold(entry.get("name", ""))) if len(t) > 3 and t not in ("puerto", "vallarta", "restaurant", "lounge", "cafe")]
    street = re.split(r"[\s,]+", fold(entry.get("address", "")))[:1]
    hits = [w for w in ["vallarta", "pvr", "zona romantica", "jalisco"] + name_toks + [s for s in street if len(s) > 3] if w and w in text]
    site = re.sub(r"^https?://(www\.)?", "", fold(entry.get("website", ""))).split("/")[0]
    if site and site in fold(info.get("website") or ""):
        return "ok", "same website: " + site
    if any(w in text for w in ("vallarta", "pvr", "zona romantica", "jalisco")) or (name_toks and any(t in text for t in name_toks)):
        return "ok", "matched: " + ", ".join(hits[:4])
    # Short-word names ("Cafe INA") have no token over 3 letters; match the name with spaces removed
    # against the account's own username and name ("cafeina" in "cafeinabar"). 7+ letters keeps generic names out.
    joined = re.sub(r"[^a-z0-9]", "", fold(entry.get("name", "")))
    acct = re.sub(r"[^a-z0-9]", "", fold(str(info.get("username") or "") + " " + str(info.get("name") or "")))
    if len(joined) >= 7 and joined in acct:
        return "ok", "name without spaces: " + joined
    return "mismatch", "name/bio/website: " + text[:120]


def main():
    master = json.load(open(os.path.join(ROOT, "data", "pv_master.json"), encoding="utf-8"))
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        todo = [({"name": h, "address": ""}, h.lower().lstrip("@")) for h in args]
    else:
        seen, todo = set(), []
        for e in master:
            h = handle_of(e.get("instagram"))
            if h and h not in seen:
                seen.add(h); todo.append((e, h))
    fresh = "--fresh" in sys.argv
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    bad, done = 0, 0
    try:
        for e, h in todo:
            v, why = verdict(e, look(h, cache, fresh))
            done += 1
            bad += v in ("mismatch", "error")
            print("%-9s @%-28s %-34s %s" % (v, h, e["name"][:34], why))
    except B.RateLimited as ex:
        print("STOPPED: %s" % ex)
    finally:
        json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
    if done < len(todo):
        print("%d of %d handles checked before Meta's hourly limit (%d mismatched or errored so far); rerun after the hour, answers are cached"
              % (done, len(todo), bad))
        return 2
    print("%d handles, %d mismatched or errored" % (len(todo), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
