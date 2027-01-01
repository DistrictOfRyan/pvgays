"""Happy hours: when they start, when they end, and what the specials are (2026-12-11).

The owner: "If you're going to have happy hours on the list, then you should say when they start, when they end, and what
the specials are." Before this, 17 of the 20 every-day happy hours said only "Happy Hour" and the week list showed a start
time and nothing else.

Two sources, in order:
  1. the listing's own text ("Diablitos Cantina, 2-6pm: ... 2x1 Happy Hour", "4:00 PM - 6:00 PM with beers for $25")
  2. data/happy_hours.json, one record per bar: days, start, end, specials, and the source URL + quote for each fact

A happy hour with no end time or no special after both is not shown as a happy hour: the week list drops the row and the
every-day list leaves the bar out. Nothing is guessed; a special must be quoted from a source.
"""
import json
import os
import re
import unicodedata
from datetime import date

BASE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(BASE, "data", "happy_hours.json")

IS_HH = re.compile(r"happy\s*hour|\bhh\b|2\s*x\s*1|3\s*x\s*2|two[- ]for[- ]one|2[- ]for[- ]1", re.I)
_T = r"(\d{1,2})(?::(\d\d))?\s*(a\.?m\.?|p\.?m\.?)?"
WINDOW = re.compile(r"(?:from\s+)?" + _T + r"\s*(?:-|–|—|to|until|till|a)\s*" + _T, re.I)
# what counts as a special, each pattern cut cleanly: "2x1 wings", "3x2 beer", "beers for $25", "$60 margaritas",
# "2-for-1 on all drinks", "half-price wine"
_ITEM = (r"(?:beers?|cervezas?|margaritas?|cocktails?|drinks?|shots?|wines?|tequila|vodka|mezcal|wings|tacos|sliders|"
         r"well drinks?|house drinks?|national drinks?|signature drinks?|martinis?|cosmos?|mojitos?|micheladas?|"
         r"house vodka|house wine|appetizers?|food)")
_PRICE = r"(?:mx\$|\$)\s?\d+(?:\s*(?:mxn|pesos|usd))?"
DEAL = re.compile(
    r"\b[23]\s*x\s*[12]\b(?:\s+(?:on\s+)?(?:all\s+)?(?:" + _ITEM + r"))?(?:\s+(?:" + _ITEM + r"))?"
    r"|\b(?:2|two)[- ]for[- ](?:1|one)\b(?:\s+(?:promotion\s+)?(?:on\s+)?(?:all\s+)?(?:" + _ITEM + r"))?"
    r"|\b" + _ITEM + r"\s+(?:for|at|from)\s+" + _PRICE +
    r"|" + _PRICE + r"\s+(?:" + _ITEM + r")"
    r"|\bhalf[- ]price\s+(?:" + _ITEM + r")"
    r"|\b\d{2}\s*%\s*off\s+(?:all\s+)?(?:" + _ITEM + r")", re.I)


def _fold(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def norm(v):
    v = re.sub(r"\b(the|bar|pv|puerto vallarta|restaurante?|club|lounge|cantina|la|el|los|las)\b", " ", _fold(v))
    return re.sub(r"[^a-z0-9]+", " ", v).strip()


def _mins(h, m, ap, other_ap=None):
    h, m = int(h), int(m or 0)
    ap = (ap or other_ap or "").lower().replace(".", "")
    if ap.startswith("p") and h != 12:
        h += 12
    elif ap.startswith("a") and h == 12:
        h = 0
    elif not ap and 1 <= h <= 11:  # a bare "4-7" in a bar listing is afternoon/evening
        h += 12
    return h * 60 + m


def window(text):
    """(start_min, end_min) from the first time range in the text, or None. "2-6pm" -> 14:00 to 18:00."""
    for m in WINDOW.finditer(text or ""):
        h1, m1, a1, h2, m2, a2 = m.groups()
        if not (a1 or a2 or m1 or m2) and not re.search(r"happy|hour|daily|every|\d\s*[ap]\.?m\b", text, re.I):
            continue
        if int(h1) > 12 or int(h2) > 12:
            continue
        s, e = _mins(h1, m1, a1, a2 if not a1 else None), _mins(h2, m2, a2, a1 if not a2 else None)
        if a2 and not a1 and s > e and int(h1) <= 12:  # "11-2am" style or "8-9pm": an unmarked start shares the end's half
            s = _mins(h1, m1, a2)
        if e <= s:
            e += 24 * 60 if e + 24 * 60 - s <= 10 * 60 else 0
        if 0 < e - s <= 12 * 60:
            return s, e
    return None


def fmt(mins, lang="en"):
    mins %= 24 * 60
    h, m = divmod(mins, 60)
    ap = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d}{ap}" if m else f"{h12}{ap}"


def span(s, e, lang="en"):
    a, b = fmt(s), fmt(e)
    if a[-2:] == b[-2:]:  # "4 to 7pm", not "4pm to 7pm"
        a = a[:-2]
    return f"{a} {'a' if lang == 'es' else 'to'} {b}"  # the Spanish page keeps the site's 9pm style


def deals(text):
    out = []
    for m in DEAL.finditer(text or ""):
        d = re.sub(r"\s+", " ", m.group(0)).strip(" .,:;-")
        d = re.sub(r"(?i)\b(two|2)[- ]for[- ](one|1)\b", "2x1", d)
        d = re.sub(r"(?i)\bpromotion on\s+", "", d)
        d = re.sub(r"(?i)\b(mxn|usd)\b", lambda m: m.group(0).upper(), d.lower())
        if d and not any(d.lower() in x.lower() or x.lower() in d.lower() for x in out):
            out.append(d)
    return out


def as_of(r, day=None):
    """The row as it is on that day. Hours that held until a date ("until": La Chachalaca poured until 9 in December) are the usual ones
    ("then") from the day after, or nothing. On January 1, 2027 the page still said "daily in December"."""
    if not r or not r.get("until") or str(day or date.today()) <= r["until"]:
        return r
    return {**r, **r["then"]} if r.get("then") else None


def load(day=None):
    """Every bar's row. With a day, as it is on that day."""
    try:
        rows = json.load(open(TABLE, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in (as_of(r, day) for r in rows) if x] if day else rows


def find(venue, table=None):
    table = load() if table is None else table
    k = norm(venue)
    if not k:
        return None
    for r in table:
        names = [r["venue"]] + r.get("aliases", [])
        if any(norm(n) == k or (len(k) >= 5 and (norm(n).startswith(k) or k.startswith(norm(n)))) for n in names):
            return r
    return None


def hm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def deal_text(r, n=3):
    """The specials as one line. Specials last seen in a past season's article (specials_as_of set) are left off:
    the hours are re-checked, but a June price list is not this week's, and round 5 read "(as of July)" as a research note."""
    if r.get("specials_as_of"):
        return ""
    return "; ".join(r["specials"][:n])


def complete(r):
    return bool(r and r.get("start") and r.get("end") and r.get("specials"))


def for_event(e, table=None):
    """{"window": "2 to 6pm", "deal": "2x1 ...", "from": "listing|table"} for a happy hour row, None if it isn't one,
    or {"drop": reason} when it is one but we can't say both when it ends and what the special is."""
    text = " ".join(str(e.get(f) or "") for f in ("title", "description"))
    if not IS_HH.search(e.get("title", "")) and not re.search(r"happy\s*hour", text, re.I):
        return None
    if not re.search(r"happy\s*hour|2\s*x\s*1|3\s*x\s*2|2[- ]for[- ]1|two[- ]for[- ]one", e.get("title", ""), re.I):
        return None  # a show that mentions a happy hour in passing is still a show
    r = as_of(find(e.get("venue", ""), table), e.get("date"))
    if complete(r):  # the checked table wins: a listing's text can carry the all-day prices too (Nacho Daddy's $80 margarita)
        w, d, src = (hm(r["start"]), hm(r["end"]) or 24 * 60), r["specials"], "table"
        ebd = (r.get("end_by_day") or {}).get(str(date.fromisoformat(e["date"]).weekday())) if e.get("date") else None
        if ebd:  # "2-9PM Happy Hour MON 2-7" (Mr. Flamingo, Dec 7): one weekday ends early
            w = (w[0], hm(ebd))
    else:
        w, d, src = window(text), deals(text), "listing"
    if not w:
        return {"drop": "happy hour with no end time"}
    if not d:
        return {"drop": "happy hour with no special named"}
    deal = deal_text(r) if src == "table" else "; ".join(d[:3])
    return {"window": span(*w), "window_es": span(*w, "es"), "deal": deal, "from": src}


if __name__ == "__main__":
    import sys
    W = json.load(open(os.path.join(BASE, "data", "week_events.json"), encoding="utf-8"))
    seen, keep, drop = set(), 0, {}
    for e in W:
        x = for_event(e)
        if x is None:
            continue
        if "drop" in x:
            drop[x["drop"]] = drop.get(x["drop"], 0) + 1
        else:
            keep += 1
        k = (e["title"], e["venue"])
        if k not in seen and "-v" in sys.argv:
            seen.add(k)
            print(f"{e['time_label']:>6} {e['title'][:44]:44} | {e['venue'][:22]:22} | {x}")
    print("keep", keep, "drop", drop)
