"""Merge every lane in data/week_raw/*.json into data/week_events.json for the week in week.py.

What it does, in order:
  1. Drops promos that are not events (hotel deals, sales, laundry pickup, generic tourist excursions).
  2. Scores each event with seahorses: the venue's score from the researched master list when the venue matches,
     5 when the title itself is queer (drag, gay, lesbian, bear...), else 3 for gay-guide listings, 2 otherwise.
  3. Dedupes across sources (same date, same venue, overlapping title, start within an hour) and unions their links.
  4. Normalizes times, neighborhoods and shouty titles. Never invents a field: unknown stays empty.
Prints a per-lane, per-day and per-category report plus every drop reason with a count.
"""
import collections
import glob
import json
import sys
import os
import datetime as dt
import re
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import week as WK  # noqa: E402
WEEK = [d.isoformat() for d in WK.window()]

CATS = {
    "drag": "Drag & cabaret", "music": "Live music", "party": "Parties & dancing", "bar": "Bar nights & happy hours",
    "pool": "Pool & beach", "tour": "Boats & tours", "community": "Community & health", "classes": "Classes & workshops",
    "fitness": "Sports & fitness", "arts": "Arts, film & theater", "food": "Food & brunch", "women": "Women & sapphic",
    "trans": "Trans & nonbinary", "bear": "Bears & leather", "charity": "Fundraisers", "games": "Games, trivia & karaoke", "holiday": "Holiday", "other": "More",
}
HINT = {"drag-cabaret": "drag", "music": "music", "party-club": "party", "pool-beach": "pool", "boat": "tour",
        "community-support": "community", "sports-fitness": "fitness", "arts-film": "arts", "food-brunch": "food",
        "women-sapphic": "women", "trans": "trans", "bear-leather": "bear", "holiday": "holiday", "classes": "classes", "other": "other"}
SITE_CAT = {"Show": "drag", "Live Music": "music", "Party Event": "party", "Happy Hour": "bar", "Bar Special": "bar",
            "Tour": "tour", "Class": "classes", "Fundraising": "charity", "Film Screening": "arts", "Theater": "arts",
            "Art Gallery Showing": "arts", "12 Step Group": "community", "Contest": "party"}
DROP_SITE = {"Sale!", "Hotel Special", "Restaurant Special"}
GATED_SITE = {"Tour", "Class", "Happy Hour", "Bar Special", "Special Event"}  # kept only when queer venue or queer text
PROMO = re.compile(r"\b(deals?|discounts?|promotions?|day pass(es)?|delivery|pick ?up service|gift cards?|last.minute|"
                   r"nights?,? pay|season hours|host(ing)? your|your christmas|book now and|reservations? (are )?open|"
                   r"christmas in bloom|flowers?|catering|private events?|private parties|for rent|rentals?|gift certificates?|"
                   r"birthday special|appreciation days?|try .{0,40}cocktail)\b", re.I)
QUEER = re.compile(r"\b(drag|gay|gays|lgbt\w*|queer|lesbian\w*|sapphic|s[aá]fica|lenchas|bears?|leather|trans|"
                   r"homo\w*|twinks?|daddies|daddy|pride|vgcc|vallarta gay|diversidad|muxe|cabaret|queens?|divas?)\b", re.I)
NOT_QUEER_EXCEPTION = re.compile(r"\btrans(port|fer|portation)\b", re.I)


def fold(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s.replace("&", " and "))


STOP = {"the", "and", "bar", "club", "restaurante", "restaurant", "pv", "puerto", "vallarta", "cafe", "de", "la", "el",
        "los", "las", "y", "at", "en", "pool", "nightclub", "lounge", "resort", "hotel", "beach", "s"}


# Two different places that share a brand: the type word is what tells them apart, so it stays.
# A one-word venue key that must never absorb longer names: "jardin" is Jardin Cafe Lounge (Lazaro Cardenas 326), and
# "Jardin Hotel Puerto de Luna" (Blvd. Medina Ascencio 2500, Fluvial) is a different place, 2026-12-11
NO_FOLD = {"jardin"}
KEEP_TYPE = {"cheeky"}  # Cheeky Lounge (Lazaro Cardenas 311C) and Cheeky Pool Club (Venustiano Carranza 527) are separate venues


def vkey(s):
    ws = fold(s).split()
    keep = {"pool", "lounge"} if KEEP_TYPE & set(ws) else set()
    return " ".join(w for w in ws if w not in STOP or w in keep)


def tokens(s):
    s = re.sub(r"(?<=\w)-(?=\w)", "", s or "")           # go-gos -> gogos
    t = fold(s)
    t = re.sub(r"\b(\w) (\w) (\w)\b", r"\1\2\3", t)        # n k d -> nkd
    t = re.sub(r"\bnkd\b", "naked", t)
    return {w for w in t.split() if len(w) > 2 and w not in STOP}


def price_fmt(p):
    """One price style on the page: "$700 MXN", "$40 USD", thousands with commas. Real cents stay ("$111.75 USD");
    only .00 is dropped, because rounding a published price changes it (2026-12-11)."""
    def money(n):
        v = float(n.replace(",", ""))
        return f"{v:,.2f}" if round(v, 2) != round(v) else f"{round(v):,}"
    num = r"(\d[\d,]*(?:\.\d+)?)"  # must start with a digit: a bare "," once crashed the build
    p = re.sub(r"MX\$\s?" + num, lambda m: f"${money(m.group(1))} MXN", p)
    p = re.sub(r"US\$\s?" + num, lambda m: f"${money(m.group(1))} USD", p)
    p = re.sub(r"(?<![\$\d.,])" + num + r" ?(MXN|USD|pesos)\b", lambda m: f"${money(m.group(1))} {'MXN' if m.group(2) == 'pesos' else m.group(2)}", p)
    p = re.sub(r"\$(\d[\d,]*\.\d+) ?(MXN|USD)", lambda m: f"${money(m.group(1))} {m.group(2)}", p)
    return p


def hood(raw, address=""):
    """Fold any neighborhood text into one of nine areas a visitor would recognize, or "" when it names none."""
    t = fold(raw + " " + address)
    for pat, name in [
        (r"romant|emiliano zapata|olas altas|los muertos|old town|basilio badillo", "Zona Romántica"),
        (r"\bcentro\b|downtown|malecon|5 de diciembre|cinco de diciembre", "Centro"),
        (r"amapas|conchas chinas", "Amapas & Conchas Chinas"),
        (r"mismaloya|boca de tomatlan|las animas|yelapa|caletas|quimixto|majahuitas|south (coast|shore|of the bay)|secluded beach|playa camarones", "South Shore"),
        (r"marina|\bport\b|cruise (port|terminal)", "Marina Vallarta"),
        (r"hotel zone|zona hotelera|las glorias|camarones", "Hotel Zone"),
        (r"versalles|la vena|pitillal|fluvial|coapinole|los sauces|aramara|villas del real|ixtapa|cucosta", "Versalles & inland"),
        (r"nuevo vallarta|bucerias|sayulita|san pancho|san francisco|punta (de )?mita|la cruz|san vicente|bahia de banderas municipality|nayarit|vidanta", "Riviera Nayarit"),
        (r"banderas bay|bahia de banderas|marietas|sierra madre|catamaran", "Around the bay"),
    ]:
        if re.search(pat, t):
            return name
    return ""


def label(t):
    if not t:
        return ""
    h, m = map(int, t.split(":"))
    if h == 0 and m == 0:
        return "Midnight"
    if h == 12 and m == 0:
        return "Noon"
    ap = "am" if h < 12 else "pm"
    h12 = h % 12 or 12
    return f"{h12}{':%02d' % m if m else ''}{ap}"


def seo_trim(s):
    """Listing-site SEO tails: 'X — Nightly Shows in Zona Romantica', 'X Tickets and Show Dates, Nuevo Vallarta'."""
    s = re.split(r"\s+—\s+", s or "")[0]
    return re.sub(r"\s+Tickets( and Show Dates)?\b.*$", "", s).strip()


def tidy_title(s):
    s = re.sub(r"\s+", " ", (s or "").strip())
    letters = [c for c in s if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        keep = {"PV", "DJ", "LGBT", "LGBTQ", "LGBTQ+", "VGCC", "BBQ", "NYE", "XXL", "XL", "ATV", "ATVS", "II", "III", "MC", "HIV"}
        s = " ".join(w if w.strip("&!.,:()") in keep else w.capitalize() for w in s.split(" "))
    return s


def short_desc(s, cap=260):
    s = re.sub(r"\s+", " ", (s or "").strip())
    if len(s) <= cap:
        return s
    cut = s[:cap]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:end + 1] if end > 120 else cut.rsplit(" ", 1)[0] + "…"


PLACE_KINDS = {"venue", "business", "organization"}


def master_index():
    """Places score a venue directly. A queer night held at a place ('Girls' Night at Whiskey Kitchen') only tells us
    the place hosts one, so it lends the venue a capped score of 3, never the night's own score."""
    data = json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8"))
    idx = []
    for e in data:
        if e.get("kind") == "history" or e.get("status") == "closed":
            continue
        if e.get("kind") in PLACE_KINDS:
            for nm in {e["name"], e.get("venue_label") or "", e.get("short_name") or ""}:
                k = vkey(re.sub(r"\(.*?\)", "", nm))
                if len(k) >= 4:
                    idx.append((k, e["score"], e["name"], "place"))
        elif e.get("kind") == "recurring_event":
            m = re.search(r"\bat (.+?)(\(|$)", e["name"])
            if m:
                k = vkey(m.group(1))
                if len(k) >= 4:
                    idx.append((k, min(e["score"], 3), e["name"], "host"))
    return idx


EVENT_KINDS = {"recurring_event", "annual_event", "dated_event", "experience"}


def event_index():
    """The directory's own researched events, keyed by name without its parenthetical: 'Papi Beach'."""
    data = json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8"))
    out = []
    for e in data:
        if e.get("kind") in EVENT_KINDS and e.get("status") != "closed":
            k = tkey(e["name"])
            if len(k) >= 5:
                out.append((k, e["score"], e["name"]))
    return out


def tkey(s):
    """Title key: no parenthetical, accents and punctuation folded, but words kept ('papi beach')."""
    return " ".join(fold(re.sub(r"\(.*?\)", "", s or "")).split())


def event_match(title, eidx):
    k = tkey(title)
    if len(k) < 5:
        return None
    for mk, sc, nm in eidx:
        if mk == k:
            return {"score": sc, "name": nm}
    return None


def venue_match(venue, idx):
    k = vkey(venue)
    if len(k) < 4:
        return None
    best = None
    for mk, sc, nm, how in idx:
        exact = mk == k
        # containment only when the shorter name STARTS the longer one ("apaches" -> "apaches martini"),
        # so a generic "adventures" can't borrow "walking adventures"' score
        contained = len(k) >= 5 and len(mk) >= 5 and (mk.startswith(k + " ") or k.startswith(mk + " "))
        if exact or (contained and how == "place"):
            cand = {"score": sc, "name": nm, "how": how}
            if best is None or (cand["how"] == "place", sc) > (best["how"] == "place", best["score"]):
                best = cand
    return best


def queer_text(s):
    s2 = NOT_QUEER_EXCEPTION.sub("", s or "")
    return bool(QUEER.search(s2))


def category(e, text):
    t = text.lower()
    if re.search(r"lesbian|sapphic|s[aá]fica|lenchas|women'?s night|queer women|girls'? night", t):
        return "women"
    if re.search(r"\btrans(gender)?\b|nonbinary|non-binary|muxe", t):
        return "trans"
    if re.search(r"\bbears?\b|leather|\bcubs?\b|beefdip", t):
        return "bear"
    if re.search(r"fundrais|benefit|toy drive|donat|charity", t):
        return "charity"
    title = (e.get("title") or "").lower()
    if re.search(r"game night|trivia|bingo|jeopardy|karaoke|tournament", t) or re.search(r"sing.?along|showtune", title) \
            or (re.search(r"sing.?along|showtunes?|music videos?", t) and "starring" not in t):
        return "games"
    if re.search(r"\bnfl\b|sports on screen|football|game day|\bufc\b", t):
        return "bar"
    sc = e.get("site_category")
    if sc == "Show" and not re.search(r"drag|queen|diva|cabaret|revue|impersonat|comedy|tribute|starring|gogo|go-go", t):
        return "arts"
    if sc in SITE_CAT:
        c = SITE_CAT[sc]
        if c == "classes" and re.search(r"yoga|pilates|fitness|zumba|workout|gym|spin|crossfit|run\b|volleyball|soccer", t):
            return "fitness"
        return c
    if re.search(r"\bdrag\b|queens?\b|\bdivas?\b|cabaret|revue|impersonat|\bgo-?gos?\b", t):
        return "drag"
    if re.search(r"tribute|starring", t):  # a tribute at a cabaret is a cabaret show; at a theater or lounge, a concert
        return "drag" if "cabaret" in fold(e.get("venue", "")) else "music"
    if re.search(r"pool party|beach club|pool club|\bbeach\b|\bpool\b", t):
        return "pool"
    if re.search(r"cruise|yacht|boat|sail|catamaran", t):
        return "tour"
    if re.search(r"cirque|spectacle|theat(er|re)\b|galler(y|ies)|art walk|museum|exhibit|\bfilm\b|screening of", t):
        return "arts"
    if re.search(r"conversation club|language exchange|lessons?\b|workshop|\bclass(es)?\b", t):
        return "classes"
    if re.search(r"\b(voice|singer|sings|band|blues|jazz|live music|concert|musical|motown|piano|guitar|acoustic|"
                 r"open mic|open stage|trio|mariachi|unplugged|reimagined)\b", t):
        return "music"
    if re.search(r"brunch|dinner|lunch|breakfast", t):
        return "food"
    if re.search(r"hiv|testing|support group|\baa\b|recovery|meetup|mixer|game night|community", t):
        return "community"
    return HINT.get(e.get("category_hint") or "", "other")


GENERIC_NAMES = set("""join enjoy don't dont get the this that with your our you all every from at and for live music show night
party pool christmas holiday holidays navidad posada special starring featuring tribute concert experience band
monday tuesday wednesday thursday friday saturday sunday lunes martes miercoles jueves viernes sabado domingo
december january diciembre enero puerto vallarta zona romantica romantic zone mexico tickets ticket book free cold
cabaret theater theatre lounge club bar resort hotel""".split())


# gaypv's standing pages ("Drag Shows at La Noche Puerto Vallarta") and GayGuide's named show ("Queens Of The Night")
# are one show when they sit at the same venue and the same minute and the named one is the same kind of thing.
GEN_KIND = re.compile(r"^(drag shows?|go-?go boys?|karaoke|live music) at ", re.I)
KIND_WORDS = {"drag": r"drag|queen|diva|show", "go": r"go-?go|boys|dancer", "kar": r"karaoke", "liv": r"music|band|live|sing"}


def kind_twin(q, r):
    g = [x for x in (q, r) if GEN_KIND.match(x["title"])]
    if len(g) != 1:
        return False
    other = r if g[0] is q else q
    k = GEN_KIND.match(g[0]["title"]).group(1).lower()
    pat = KIND_WORDS["drag" if k.startswith("drag") else "go" if k.startswith("go") else "kar" if k.startswith("kar") else "liv"]
    return re.search(pat, other["title"] + " " + (other.get("description") or ""), re.I) is not None


def names(r):
    """Proper names in a listing (performers, hosts, brands): capitalized words of 4+ letters that are not the venue's own
    words or generic event vocabulary. Two listings at one venue, one start time, sharing a name are one event."""
    vt = set(tokens(r["venue"]))
    out = set()
    for w in re.findall(r"\b[A-ZÁÉÍÓÚÑ][\w'’-]{3,}", r["title"] + " " + r["description"]):
        k = fold(w).strip("'’-")
        if k and k not in GENERIC_NAMES and k not in vt:
            out.add(k)
    return out


def main():
    idx = master_index()
    eidx = event_index()
    lanes = {}
    for p in sorted(glob.glob(os.path.join(BASE, "data", "week_raw", "*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        lanes[d.get("lane") or os.path.basename(p)[:-5]] = d["events"]
    drops = collections.Counter()
    rows = []
    for lane, evs in lanes.items():
        # A listing site that shows a run's date span ("Dec 1 to Jan 5") can come out as one row per night.
        # Same url and title on 4+ nights, no showtime, and no stated weekly schedule = a stretched span,
        # not a night-by-night listing. Those nights are not real dates, so they are dropped.
        span = collections.defaultdict(set)
        for e in evs:
            if not e.get("start_time") and not e.get("recurring_from_schedule") and not e.get("site_schedule"):
                span[(e.get("url"), (e.get("title") or "").lower())].add(e.get("date"))
        stretched = {k for k, ds in span.items() if len(ds) >= 4}
        for e in evs:
            if (e.get("url"), (e.get("title") or "").lower()) in stretched:
                drops[f"{lane}: date span stretched into nightly rows"] += 1
                continue
            if e.get("date") not in WEEK:
                drops[f"{lane}: outside week"] += 1
                continue
            if not (e.get("title") and e.get("url", "").startswith("http")):
                drops[f"{lane}: no title or url"] += 1
                continue
            if re.search(r"/booking/", e.get("url", "")):
                drops[f"{lane}: booking page for a day pass, not an event"] += 1
                continue
            if e.get("site_category") in DROP_SITE:
                drops[f"{lane}: promo category {e['site_category']}"] += 1
                continue
            text = " ".join([e.get("title", ""), e.get("description", ""), e.get("venue", "")])
            if PROMO.search(e.get("title", "")) or (e.get("site_category") == "Special Event" and PROMO.search(text)):
                drops[f"{lane}: promo wording"] += 1
                continue
            m = venue_match(e.get("venue", ""), idx)
            em = event_match(e.get("title", ""), eidx)
            vs = max(m["score"] if m else 0, em["score"] if em else 0)
            qt = queer_text(e.get("title", "")) or queer_text(e.get("description", ""))
            if e.get("site_category") in GATED_SITE and vs < 3 and not qt:
                drops[f"{lane}: {e['site_category']} at a non-queer venue"] += 1
                continue
            if lane != "ggv" and vs < 3 and not qt and "gay guide" not in (e.get("queer_basis") or "").lower() \
                    and not re.search(r"gaypv|gay guide|outandabout|out & about|out x out|outxout", (e.get("queer_basis") or "") + e.get("source", ""), re.I):
                drops[f"{lane}: no queer basis"] += 1
                continue
            if not (e.get("venue") or "").strip():
                mv = (re.search(r"\bat ([A-Z][\w’'.&-]+(?: [A-Z][\w’'.&-]+)*)", e.get("description", ""))
                      or re.search(r"\bin ((?:Centro|Zona|Olas|Old|Playa|Colonia|Marina|Nuevo|Bucer)[\w ÁÉÍÓÚáéíóú]+?)$", e["title"])
                      or re.search(r"in Puerto Vallarta[’']s ([A-ZÁÉÍÓÚ][\w ]+?)(?: /|,| neighborhood)", e.get("description", "")))
                e = dict(e, venue=mv.group(1).strip() if mv else (e.get("address") or "").strip())
                if not e["venue"]:
                    drops[f"{lane}: no venue named anywhere in the listing"] += 1
                    continue
            wd = re.search(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", e["title"], re.I)
            if wd:
                want = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"].index(wd.group(1).lower())
                have = dt.date.fromisoformat(e["date"]).weekday()
                if want != have:
                    if re.search(r"weekly|every " + wd.group(1), e.get("description", "") + " " + e["title"], re.I):
                        e = dict(e, date=(dt.date.fromisoformat(e["date"]) + dt.timedelta(days=want - have)).isoformat())
                        drops[f"{lane}: moved to the weekday its own title names (kept)"] += 1
                    else:
                        drops[f"{lane}: title names a different weekday than its date"] += 1
                        continue
            st = e.get("start_time") or None
            tc = e.get("time_check") or ""
            mt = re.search(r"(\d{1,2}):(\d{2})\s*([ap])\.?m", tc, re.I)
            if mt:  # the source's own text gives a different time than its listing; trust the text
                h = int(mt.group(1)) % 12 + (12 if mt.group(3).lower() == "p" else 0)
                st = f"{h:02d}:{mt.group(2)}"
            if queer_text(e.get("title", "")):
                score, why = max(vs, 5), "The event itself is queer by its own title."
            elif em and em["score"] >= (m["score"] if m else 0):
                score, why = em["score"], f"Matches a researched event in the directory: {em['name']}."
            elif m and m["how"] == "place":
                score, why = vs, f"Venue score from the directory: {m['name']}."
            elif m:
                score, why = vs, f"The venue hosts a queer night in the directory: {m['name']}."
            elif e.get("source", "").endswith(("gayguidevallarta.com", "gaypv.com", "outandaboutpv.com")):
                score, why = 2, "Listed on a gay guide's calendar; nothing in the listing itself is queer."
            else:
                score, why = 2, "General listing with a queer angle in its text."
            cat = category(e, text)
            nb = hood(e.get("neighborhood", ""), e.get("address", "")) or (hood(m.get("neighborhood", "")) if m else "")
            desc = short_desc(e.get("description", ""))
            if re.search(r"catrina", fold(e.get("venue", "") + " " + e.get("title", ""))):
                if re.search(r"gay bar", desc, re.I):
                    raise SystemExit("La Catrina Cantina described as a gay bar in " + e["url"])
            rows.append({
                "title": tidy_title(seo_trim(e["title"].split(" | ")[0])), "date": e["date"], "start_time": st,
                "time_label": label(st) if st else ("All day" if re.search(r"all day", e.get("time_label", ""), re.I) else ""),
                "venue": tidy_title(e.get("venue", "")), "address": (e.get("address") or "").strip(), "neighborhood": nb,
                "price": price_fmt(re.sub(r"\s*\((?:stated|per |listed)[^)]*\)", "", e.get("price") or "").strip()), "url": e["url"], "sources": [e["url"]], "lanes": [lane],
                "description": desc, "category": cat, "score": score, "score_reason": why,
            })
    # cross-source dedupe
    rows.sort(key=lambda r: (r["date"], vkey(r["venue"]), r["start_time"] or "99"))
    merged = []
    for r in rows:
        hit = None
        for q in merged[-40:]:
            if q["date"] != r["date"]:
                continue
            same_v = vkey(q["venue"]) == vkey(r["venue"]) or (len(vkey(r["venue"])) >= 5 and (vkey(r["venue"]) in vkey(q["venue"]) or vkey(q["venue"]) in vkey(r["venue"])))
            a, b = tokens(q["title"]), tokens(r["title"])
            sim = len(a & b) / max(1, min(len(a), len(b))) if a and b else 0
            close = not q["start_time"] or not r["start_time"] or abs(
                (int(q["start_time"][:2]) * 60 + int(q["start_time"][3:])) - (int(r["start_time"][:2]) * 60 + int(r["start_time"][3:]))) <= 60
            exact = q["start_time"] and q["start_time"] == r["start_time"]
            if same_v and (sim >= 0.6 and close or exact and names(q) & names(r) or exact and kind_twin(q, r)):
                hit = q
                break
        if hit:
            drops["merged duplicate across sources"] += 1
            for u in r["sources"]:
                if u not in hit["sources"]:
                    hit["sources"].append(u)
            hit["lanes"] = sorted(set(hit["lanes"] + r["lanes"]))
            for f in ("address", "neighborhood", "price", "start_time"):
                if not hit[f] and r[f]:
                    hit[f] = r[f]
            if not hit["time_label"] and r["time_label"]:
                hit["time_label"] = r["time_label"]
            if GEN_KIND.match(hit["title"]) and not GEN_KIND.match(r["title"]):
                hit["title"] = r["title"]  # the show's own name beats "Drag Shows at <venue>"
            if len(r["description"]) > len(hit["description"]):
                hit["description"] = r["description"]
            hit["score"] = max(hit["score"], r["score"])
            if "ggv" in r["lanes"] and "ggv" not in hit["lanes"][:1]:
                pass
            # prefer the venue's own page over an aggregator as the headline link
            if re.search(r"thepalmcabaret|coco-cabaret|act2pv", r["url"]) and not re.search(r"thepalmcabaret|coco-cabaret|act2pv", hit["url"]):
                hit["url"] = r["url"]
        else:
            merged.append(r)
    def generic(r):  # the title is just the venue's own name ("The Palm Cabaret", "Coco Cabaret Puerto Vallarta")
        tt = tokens(r["title"])
        return bool(tt) and tt <= (tokens(r["venue"]) | {"puerto", "vallarta", "pv", "shows", "show", "nightly", "daily", "live"})
    specific = {(vkey(r["venue"]), r["date"]) for r in merged if not generic(r)}
    before = len(merged)
    merged = [r for r in merged if not (generic(r) and (vkey(r["venue"]), r["date"]) in specific)]
    drops["venue profile page on a night its real shows are listed"] += before - len(merged)
    timed = collections.defaultdict(list)
    for r in merged:
        if r["start_time"]:
            timed[vkey(r["venue"])].append(r)
    keep = []
    for r in merged:
        if not r["start_time"]:
            a = tokens(r["title"])
            twin = [q for q in timed[vkey(r["venue"])] if q["date"] != r["date"] and a and
                    len(a & tokens(q["title"])) / max(1, min(len(a), len(tokens(q["title"])))) >= 0.6]
            if twin and not re.search(r"thepalmcabaret|coco-cabaret|act2pv", r["url"]):
                drops["untimed listing of a show the venue dates on another night"] += 1
                continue
        keep.append(r)
    merged = keep
    # GayGuide's header time is the venue's generic slot ("2:00 pm every Friday") even when the listing's own text says
    # "from 3:00 p.m. to 8:00 p.m." (Temptation Pool Party, checked against Casa Cupula's Eventbrite and gaypv.com on
    # 2026-12-10). When the listing names exactly one "from X to Y" span, its start wins.
    for r in merged:
        if "gayguidevallarta" not in r["url"]:
            continue
        spans = re.findall(r"(?i)\bfrom (\d{1,2})(?::(\d\d))?\s*([ap])\.?\s?m\.?\s*(?:to|until|-)\s*\d", r["description"] or "")
        if len(spans) == 1:
            h, m, ap = spans[0]
            hh = int(h) % 12 + (12 if ap.lower() == "p" else 0)
            t = f"{hh:02d}:{m or '00'}"
            if r["start_time"] and t != r["start_time"]:
                r["start_time"] = t
                r["time_label"] = f"{int(h)}{(':' + m) if m and m != '00' else ''}{ap.lower()}m"
                drops["(kept) start time taken from the listing's own from-to text"] += 1
    # one display name per venue: the most common spelling, and a long variant ("Blue Chairs Resort (Rooftop / Cotton
    # Candy terrace)") folds into the shorter name it starts with ("Blue Chairs Rooftop Bar")
    spell = collections.defaultdict(collections.Counter)
    for r in merged:
        spell[vkey(r["venue"])][r["venue"]] += 1
    canon = {k: c.most_common(1)[0][0] for k, c in spell.items()}
    for k in list(canon):
        base = [k2 for k2 in canon if k2 != k and k.startswith(k2 + " ") and len(k2) >= 5 and k2 not in NO_FOLD]
        if base:
            canon[k] = canon[max(base, key=len)]
    for r in merged:
        r["venue"] = canon.get(vkey(r["venue"]), r["venue"])
    # event of the week flag
    for r in merged:
        r["pick"] = False  # build_site.py marks the event of the week from data/picks/<monday>.json
        r["id"] = re.sub(r"[^a-z0-9]+", "-", fold(f"{r['date']} {r['start_time'] or ''} {r['venue']} {r['title']}")).strip("-")[:90]
    seen = collections.Counter(r["id"] for r in merged)
    for r in merged:
        if seen[r["id"]] > 1:
            r["id"] += "-" + str(abs(hash(r["url"])) % 997)
    merged.sort(key=lambda r: (r["date"], r["start_time"] or "99", -r["score"], r["title"]))
    json.dump(merged, open(os.path.join(BASE, "data", "week_events.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    promo = sum(v for k, v in drops.items() if "promo" in k or "non-queer" in k or "no queer basis" in k)
    json.dump({"raw": sum(len(v) for v in lanes.values()), "kept": len(merged), "promo_or_not_queer": promo,
               "merged_duplicates": drops["merged duplicate across sources"], "lanes": {k: len(v) for k, v in lanes.items()},
               "drops": dict(drops)}, open(os.path.join(BASE, "data", "week_stats.json"), "w", encoding="utf-8"), indent=1)

    print(f"raw {sum(len(v) for v in lanes.values())} from lanes {[(k, len(v)) for k, v in lanes.items()]}")
    print(f"KEPT {len(merged)} events")
    print("per day", dict(sorted(collections.Counter(r['date'] for r in merged).items())))
    print("per category", collections.Counter(CATS[r['category']] for r in merged).most_common())
    print("per score", dict(sorted(collections.Counter(r['score'] for r in merged).items())))
    print("hosts", collections.Counter(re.sub(r'^www\.', '', u.split('/')[2]) for r in merged for u in r['sources']).most_common())
    print("picks", [r["title"] for r in merged if r["pick"]])
    print("drops:")
    for k, v in drops.most_common():
        print(f"  {v:4}  {k}")


if __name__ == "__main__":
    main()
