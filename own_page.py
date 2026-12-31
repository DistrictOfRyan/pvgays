"""What a show's own page says about it, in full (2026-12-30).

A calendar hands us a line or two ("Experience the legendary Raja live on stage"), and the sentence under her night was
written from that. Her ticket page says she won Drag Race season 3. The owner, the same day: "Let's really focus on the
content here and try to make it great content that's useful." So this reads the whole text of each listing's own page once
a week, and lines.py writes from it and checks every number and name against it. The text itself is never shown.

Two places carry it: Eventbrite keeps the full description in its page data (its schema.org entry has only the summary),
and most other sites put it in their schema.org Event entry, which has to match our event's day, time and name.
Cache: data/own_pages.json, keyed by address, re-read after 7 days (after 1 when the read failed). Not in the repository.
"""
import concurrent.futures as cf
import html
import json
import os
import re
import sys
from datetime import date
from urllib.parse import quote

import event_ld as EL

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "own_pages.json")
NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
LONGEST, SHORTEST = 1400, 90
# Lines a ticket page adds for the sale, not about the show.
SALES = re.compile(r"(?i)[^.!?]*\b(refunds?|non-?refundable|box office|tickets? (are |is )?(limited|required|at the door|available)|reserve your (seats?|spot)|"
                   r"seating (is|cannot)|doors open|late (arrivals|seating)|follow us|sign up|newsletter|qr code|all sales)\b[^.!?]*[.!?]+")


def plain(s):
    s = re.sub(r"(?i)</(p|li|h\d|div)>|<br\s*/?>", ". ", s or "")
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))
    s = re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D*_]+", " ", s.replace("\\n", " "))
    return re.sub(r"\s+", " ", re.sub(r"\s+([.,!?;:])", r"\1", re.sub(r"([.!?:;,])(?:\s*\.)+", r"\1", s))).strip(" .") + "."


def cut(s, n=LONGEST):
    """The first n characters, ending where a sentence does."""
    if len(s) <= n:
        return s
    t = s[:n]
    end = max(t.rfind(x) for x in (". ", "! ", "? "))
    return t[:end + 1] if end > n // 2 else t.rsplit(" ", 1)[0]


def entries(body):
    """The Event entries on a page, each with its longest description."""
    out = []
    for blob in EL.LD.findall(body):
        try:
            out += [{k: x.get(k) for k in ("name", "startDate", "description")} for x in EL._events_in(json.loads(blob.strip(), strict=False))]
        except Exception:
            continue
    m = NEXT.search(body)
    if m:  # Eventbrite
        try:
            c = json.loads(m[1])["props"]["pageProps"]["context"]
            text = " ".join(x.get("text") or "" for x in (c.get("structuredContent") or {}).get("modules") or [] if x.get("type") == "text")
            whole = "%s. %s" % ((c.get("basicInfo") or {}).get("summary") or "", text)
            name = (c.get("basicInfo") or {}).get("name")
            out = [dict(x, description=whole) for x in out] or [{"name": name, "startDate": None, "description": whole}]
        except (KeyError, TypeError, ValueError):
            pass
    for x in out:
        x["description"] = cut(SALES.sub(" ", plain(x.get("description") or "")).strip())
    return [x for x in out if len(x["description"]) >= SHORTEST]


def read(u):
    import images as IM  # same browser headers and size cap as the flyer reader
    try:
        _, body = IM.get(quote(u, safe=":/?&=%#+,;@!$'()*~"), 2_500_000)
    except Exception:
        return None
    return entries(body.decode("utf-8", "replace"))


def best(e, cache):
    """The longest text among this event's own pages, or ''."""
    found = []
    for u in e.get("sources") or []:
        got = (cache.get(u) or {}).get("entries") or []
        x = EL.match(e, [y for y in got if y.get("startDate")]) if got else None
        if not x and len(got) == 1 and not got[0].get("startDate") and EL._words(got[0].get("name")) & EL._words(e.get("title")):
            x = got[0]
        if x:
            found.append(x["description"])
    return max(found, key=len, default="")


def attach(week, log=print, workers=8):
    """Set e["own_page"] on every event whose own page says more than the calendar's line. Returns a one-line report."""
    try:
        cache = json.load(open(CACHE, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    today = date.today()

    def fresh(c):
        return c and (today - date.fromisoformat(c.get("checked", "2000-01-01"))).days < (1 if c.get("error") else 7)
    todo = sorted({u for e in week for u in e.get("sources") or [] if EL.readable(u)} - {u for u in cache if fresh(cache[u])})
    with cf.ThreadPoolExecutor(workers) as ex:
        for u, got in zip(todo, ex.map(read, todo)):
            if got is None and (cache.get(u) or {}).get("entries"):
                continue  # a page that won't load today keeps what it said last week
            cache[u] = dict({"checked": today.isoformat(), "entries": got or []}, **({"error": True} if got is None else {}))
    if todo:
        json.dump(dict(sorted(cache.items())), open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    n = 0
    for e in week:
        t = best(e, cache)
        if len(t) > len(e.get("description") or "") + 60:
            e["own_page"] = t
            n += 1
    return "own pages %d/%d events (read %d)" % (n, len(week), len(todo))


def selftest():
    eb = ('<script type="application/ld+json">{"@type":"Event","name":"Raja","startDate":"2027-01-06T19:00:00-06:00","description":"Short."}</script>'
          '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"pageProps": {"context": {
              "basicInfo": {"name": "Raja", "summary": "Live on stage"},
              "structuredContent": {"modules": [{"type": "text", "text": "<p>Winner of <em>Drag Race</em> Season 3.</p><p>She brings her own cabaret show to the room, with sharp humor and stories.</p>"
                                                                      "<p>Refunds up to 7 days before the event.</p>"}]}}}}}) + "</script>")
    ld = '<script type="application/ld+json">%s</script>' % json.dumps([
        {"@type": "Event", "name": "Gabriela Heart - Mystic Women", "startDate": "2027-01-07T18:00:00-06:00", "description": "\U0001F399 Songs of the women who changed music, sung close up. " * 3},
        {"@type": "Event", "name": "Jazz Trio", "startDate": "2027-01-08T18:00:00-06:00", "description": "A trio plays standards in a small lounge until late. " * 3}])
    ev = lambda t, d, h, u: {"title": t, "date": d, "start_time": h, "sources": [u], "description": ""}
    C = {"e": {"entries": entries(eb)}, "l": {"entries": entries(ld)}, "n": {"entries": [{"name": "Bobby Darin", "startDate": None, "description": "x" * 200}]}}
    tests = [("the ticket page's full text", "Drag Race Season 3" in best(ev("Raja", "2027-01-06", "19:00", "e"), C)),
             ("without its refund line", "efund" not in best(ev("Raja", "2027-01-06", "19:00", "e"), C)),
             ("nothing for another day", best(ev("Raja", "2027-01-13", "19:00", "e"), C) == ""),
             ("the right one of two", best(ev("Gabriela Heart - Mystic Women", "2027-01-07", "18:00", "l"), C).startswith("Songs of the women")),
             ("no emoji", "\U0001F399" not in best(ev("Gabriela Heart - Mystic Women", "2027-01-07", "18:00", "l"), C)),
             ("a page with no date needs our name", best(ev("Beyond the Sea", "2027-01-09", "19:30", "n"), C) == "" and best(ev("Bobby Darin Night", "2027-01-09", "19:30", "n"), C) != ""),
             ("cut at a sentence", cut("One two three. Four five six seven.", 20) == "One two three.")]
    for name, ok in tests:
        if not ok:
            print("WRONG", name)
    print("own_page selftest: %d of %d right" % (sum(ok for _, ok in tests), len(tests)))
    return 0 if all(ok for _, ok in tests) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    W = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
    print(attach(W))
    if "--show" in sys.argv:
        for e in W:
            if e.get("own_page"):
                print("\n%s %s | %s\n  %s\n  >> %s" % (e["date"], e["title"], e["venue"], (e.get("description") or "")[:160], e["own_page"][:500]))
