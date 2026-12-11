"""Check that the Instagram handles in the directory are real Puerto Vallarta accounts.

Asks Instagram's own Graph API (business_discovery) for each handle's name, bio and website.
A business or creator account must mention Vallarta/PV, its address street, or its own name.
A personal account cannot be read this way (Instagram answers code 110); it is reported, not failed.

  python tools/check_ig_handles.py            every directory entry with an instagram link
  python tools/check_ig_handles.py h1 h2 ...  just these handles
Needs TULSAGAYS_PAGE_ACCESS_TOKEN and IG_LOOKUP_ACCOUNT_ID in the environment.
"""
import json, os, re, sys, unicodedata
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scrapers"))
import burly as B

ROOT = os.path.join(os.path.dirname(__file__), "..")


def fold(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def handle_of(url):
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", url or "")
    return m.group(1).rstrip(".").lower() if m else ""


def look(h):
    try:
        d = B.graph("business_discovery.username(%s){username,name,biography,website,followers_count,media_count}" % h)
        return d["business_discovery"]
    except Exception as ex:
        body = ex.read().decode("utf-8", "replace") if hasattr(ex, "read") else ""
        return {"error": (str(ex) + " " + body)[:240]}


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
    return "mismatch", "name/bio/website: " + text[:120]


def main():
    master = json.load(open(os.path.join(ROOT, "data", "pv_master.json"), encoding="utf-8"))
    if len(sys.argv) > 1:
        todo = [({"name": h, "address": ""}, h.lower().lstrip("@")) for h in sys.argv[1:]]
    else:
        seen, todo = set(), []
        for e in master:
            h = handle_of(e.get("instagram"))
            if h and h not in seen:
                seen.add(h); todo.append((e, h))
    bad = 0
    for e, h in todo:
        v, why = verdict(e, look(h))
        bad += v in ("mismatch", "error")
        print("%-9s @%-28s %-34s %s" % (v, h, e["name"][:34], why))
    print("%d handles, %d mismatched or errored" % (len(todo), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
