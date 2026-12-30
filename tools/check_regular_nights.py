"""Read again every page behind data/regular_nights.json and say which facts no longer stand.

Each night on /every-week/ says who goes, what it costs and when to show up only because a page says so. The file keeps the address
and the exact words. A page that opens without those words has changed: with --mark the fact gets a "gone" date and the page and the
pinned cards stop printing it at the next build, until a person reads the new page and writes the new words.

  python tools/check_regular_nights.py            what still stands, what is gone, what would not open (about half a minute)
  python tools/check_regular_nights.py --mark     the same, and write the "gone" dates (the weekly run does this)
  python tools/check_regular_nights.py --selftest

Instagram is read through Meta's API with the token the weekly run already has; without one those facts are listed as not read.
Exit 1 when a fact is gone and not marked yet.
"""
import concurrent.futures as cf
import datetime as dt
import html
import json
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scrapers")]
import town as T  # noqa: E402

FILE = os.path.join(ROOT, "data", "regular_nights.json")


def flat(s):
    """Letters and digits only, so a dash, a curly quote, an emoji or a line break between two words never decides."""
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s or "").replace("\\/", "/").replace("\\n", " ").replace('\\"', '"')
    s = "".join(c for c in unicodedata.normalize("NFKD", html.unescape(html.unescape(s))) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", s.lower().encode("utf-16", "replace").decode("utf-16")).strip()


def stands(words, page):
    """The page still has the words, in its source or in its text once the tags are taken out."""
    w = flat(words)
    return bool(w) and (w in flat(page) or w in flat(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(style|script)\b.*?</\1>", " ", page))))


def instagram(handles):
    """{address: caption, or bio for the profile's own address} for the last hundred posts of each account."""
    import burly as B
    if not os.environ.get("TULSAGAYS_PAGE_ACCESS_TOKEN") or not os.environ.get("IG_LOOKUP_ACCOUNT_ID"):
        print("  Instagram not read: no token in the environment")
        return {}
    out = {}

    def one(h):
        try:
            return h, B.graph("business_discovery.username(%s){biography,media.limit(100){caption,permalink}}" % h)["business_discovery"]
        except Exception as ex:  # noqa: BLE001
            print("  Instagram @%s not read: %s" % (h, re.sub(r"EAA\w+", "***", str(ex))[:90]))
            return h, {}
    with cf.ThreadPoolExecutor(4) as pool:
        for h, r in pool.map(one, handles):
            if r:
                out["https://www.instagram.com/%s/" % h] = r.get("biography") or ""
                out.update({m["permalink"]: m.get("caption") or "" for m in (r.get("media") or {}).get("data", [])})
    return {re.sub(r"/(?:reel|p)/", "/p/", k): v for k, v in out.items()}


def main():
    data = json.load(open(FILE, encoding="utf-8"))
    facts = [(n, f) for n in data["nights"] for f in n["facts"]]
    pages = sorted({f["url"] for _, f in facts if "instagram.com" not in f["url"]})
    with cf.ThreadPoolExecutor(8) as pool:
        got = dict(zip(pages, pool.map(T.get, pages)))
    ig = instagram(sorted(set(data.get("instagram", {}).values()))) if any("instagram.com" in f["url"] for _, f in facts) else {}
    ok, gone, shut = 0, [], {}
    for n, f in facts:
        if "instagram.com" in f["url"]:
            text = ig.get(re.sub(r"/(?:reel|p)/", "/p/", f["url"]))
        else:
            code, text = got[f["url"]]
            text = text if code == 200 else None
        if text is None:
            shut.setdefault(f["url"], []).append(n["title"])
        elif stands(f["words"], text):
            ok += 1
            f.pop("gone", None)
        else:
            gone.append((n, f))
    for n, f in gone:
        print("GONE  %s (%s), %s: %r is not on %s any more" % (n["title"], n["venue"], f["field"], f["words"][:70], f["url"]))
    for u, t in shut.items():
        print("NOT READ  %s  (%s)" % (u, ", ".join(sorted(set(t)))))
    new = [f for _, f in gone if not f.get("gone")]
    if "--mark" in sys.argv:
        for f in new:
            f["gone"] = dt.date.today().isoformat()
        data["checked"] = dt.date.today().isoformat()
        with open(FILE, "w", encoding="utf-8", newline="\n") as out:
            json.dump(data, out, ensure_ascii=False, indent=1)
    print("regular nights: %d facts for %d nights, %d stand, %d gone, %d not read%s"
          % (len(facts), len(data["nights"]), ok, len(gone), sum(map(len, shut.values())), ", marked" if "--mark" in sys.argv and new else ""))
    return 1 if new and "--mark" not in sys.argv else 0


def selftest():
    page = ('<script type="application/ld+json">{"lowPrice":"62.97","x":"Caf\\u00e9 5\\/9"}</script><p>Our go-go boys are around from <b>6:00&nbsp;p.m.</b>,\n mingling</p>'
            '<p>We’re a <i>small</i> bar</p>')
    tests = [("tags and line breaks", stands("go-go boys are around from 6:00 p.m., mingling", page)), ("a curly quote", stands("We're a small bar", page)),
             ("page data", stands('"lowPrice":"62.97', page)), ("escaped letters", stands("Café 5/9", page)),
             ("other words", not stands("from 7:00 p.m.", page)), ("empty never stands", not stands("❤️", page))]
    for name, good in tests:
        if not good:
            print("WRONG", name)
    print("regular nights selftest: %d of %d right" % (sum(g for _, g in tests), len(tests)))
    return 0 if all(g for _, g in tests) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(selftest() if "--selftest" in sys.argv else main())
