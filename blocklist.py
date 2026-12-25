"""PV Gays venue blocklist (data/blocklist.json): venues the site and social accounts never list or repost.

The owner, 2026-12-23: "make sure PV gays takes Spartacus out of everything." The scrapers re-pull every venue each
week, so removing rows by hand does not hold; every builder filters through keep() instead.

A listing is DROPPED when an identity field (name, venue, address, links, id, handle, caption) names a blocked venue,
or its id is in also_block_ids. Any other listing keeps its place but loses the passing mention: a parenthetical
like "(below Spartacus Sauna)" goes, then any clause still naming it. Links are never rewritten.
"""
import copy
import json
import os
import re

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "blocklist.json")
IDENTITY = ("name", "title", "venue", "venue_name", "address", "neighborhood", "location", "website", "url",
            "instagram", "facebook", "id", "slug", "user", "username", "handle", "caption", "organizer", "host")


def _rows():
    try:
        return json.load(open(_PATH, encoding="utf-8")).get("venues", [])
    except (OSError, ValueError):
        # Fail closed on the known entry: a broken file must not put a blocked venue back on the site.
        return [{"name": "Spartacus", "match": ["spartacus"]}]


def _pat(row):
    return re.compile("|".join(re.escape(m) for m in row.get("match", [])), re.I) if row.get("match") else None


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)


def _drop_parens(s, pat):
    return re.sub(r"\s*\([^()]*\)", lambda m: "" if pat.search(m.group(0)) else m.group(0), s)


def blocked(obj):
    """The blocklist entry's name if obj is (or is held at) a blocked venue, else None."""
    for row in _rows():
        pat = _pat(row)
        if not pat:
            continue
        if isinstance(obj, str):
            if pat.search(obj):
                return row.get("name")
            continue
        if isinstance(obj, dict):
            if obj.get("id") in row.get("also_block_ids", []):
                return row.get("name")
            for k in IDENTITY:
                for s in _strings(obj.get(k)):
                    if pat.search(_drop_parens(s, pat)):
                        return row.get("name")
        elif isinstance(obj, (list, tuple)) and any(blocked(x) for x in obj):
            return row.get("name")
    return None


def _clean(s, pat):
    if s.startswith(("http://", "https://")) or not pat.search(s):
        return s
    s = _drop_parens(s, pat)
    if pat.search(s):
        parts = re.split(r"(?<=[.;])\s+", s)
        s = " ".join(p for p in parts if not pat.search(p)).strip()
        s = s[:1].upper() + s[1:]
    return s


def scrub(obj, _rows_cache=None):
    """A copy of obj with rewrites applied and every passing mention of a blocked venue removed."""
    rows = _rows_cache or _rows()
    out = copy.deepcopy(obj)
    if isinstance(out, dict):
        for row in rows:
            out.update(row.get("rewrite", {}).get(out.get("id"), {}))

    def walk(o):
        if isinstance(o, str):
            for row in rows:
                pat = _pat(row)
                if pat:
                    o = _clean(o, pat)
            return o
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o
    return walk(out)


def keep(items):
    """items minus anything blocked, with passing mentions scrubbed from the rest."""
    rows = _rows()
    return [scrub(x, rows) for x in items if not blocked(x)]


def selftest():
    ok = True
    cases = [({"venue": "Spartacus Sauna for Men"}, True), ({"name": "Club-Sauna Spartacus"}, True),
             ({"user": "spartacussaunapv", "caption": "hi"}, True), ({"user": "x", "caption": "tonight at SPARTACUS"}, True),
             ({"id": "picante-bar-cabaret", "name": "Picante"}, True),
             ({"name": "Happy Bottom", "address": "Spartacus Boutique Hostel"}, True),
             ({"name": "BOYS PV", "address": "Ignacio L. Vallarta 264 (below Spartacus Sauna)"}, False),
             ({"name": "Coco Loco", "description": "same owners as Spartacus"}, False),
             ({"venue": "Paco's Ranch"}, False)]
    for obj, want in cases:
        got = bool(blocked(obj))
        print(("  ok   " if got == want else "  FAIL ") + "blocked=%s " % got + json.dumps(obj)[:70])
        ok &= got == want
    s = scrub({"id": "boys-pv-cruising-bar", "address": "Ignacio L. Vallarta 264 (below Spartacus Sauna)",
               "reason": "Same owners as Spartacus; named an LGBTQ+ favorite by Out & About PV",
               "sources": ["https://outxout.com/venue/spartacussaunapuertovallarta"]})
    for got, want in [(s["address"], "Ignacio L. Vallarta 264"), (s["reason"], "Named an LGBTQ+ favorite by Out & About PV"),
                      (s["sources"][0], "https://outxout.com/venue/spartacussaunapuertovallarta")]:
        print(("  ok   " if got == want else "  FAIL ") + "scrub -> " + got)
        ok &= got == want
    c = scrub({"id": "coco-loco-restaurant", "description": "x Spartacus y"})
    print(("  ok   " if "Spartacus" not in c["description"] else "  FAIL ") + "rewrite -> " + c["description"])
    ok &= "Spartacus" not in c["description"]
    print("SELFTEST " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(selftest())
