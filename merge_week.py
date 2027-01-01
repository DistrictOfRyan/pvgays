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
import zlib
import os
import datetime as dt
import re
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
# tools/add_late.py merges a few fresh lanes on their own to find what a running week lacks, so both ends can be moved
RAW = os.environ.get("PV_RAW_DIR") or os.path.join(BASE, "data", "week_raw")
MERGED = os.environ.get("PV_MERGED_OUT") or os.path.join(BASE, "data", "week_events.json")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import week as WK  # noqa: E402
import blocklist as BL  # noqa: E402  data/blocklist.json (2026-12-23: Spartacus)
WEEK = [d.isoformat() for d in WK.window()]

CATS = {
    "drag": "Drag", "cabaret": "Cabaret & tributes", "music": "Live music", "party": "Parties & dancing", "bar": "Bar nights & happy hours",
    "pool": "Pool & beach", "tour": "Boats & tours", "community": "Community & health", "classes": "Classes & workshops",
    "fitness": "Sports & fitness", "arts": "Arts, film & theater", "food": "Food & brunch", "women": "Women & sapphic",
    "trans": "Trans & nonbinary", "bear": "Bears & leather", "charity": "Fundraisers", "games": "Games, trivia & karaoke", "holiday": "Holiday", "other": "More",
}
HINT = {"drag-cabaret": "drag", "music": "music", "party-club": "party", "pool-beach": "pool", "boat": "tour",
        "community-support": "community", "sports-fitness": "fitness", "arts-film": "arts", "food-brunch": "food",
        "women-sapphic": "women", "trans": "trans", "bear-leather": "bear", "holiday": "holiday", "classes": "classes", "bar": "bar",
        "games": "games", "other": "other"}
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
                   r"homo\w*|twinks?|daddies|daddy|pride|vgcc|vallarta gay|diversidad|muxe)\b", re.I)
# A drag show is five seahorses wherever it plays. The listings for PV's cabaret rooms often never say "drag" (Shangela's
# says "a larger-than-life cabaret experience"), so the queens who headline them are named here. Add a name when a new
# headliner's own listing or the venue's page calls them a drag queen; never add one on a guess.
DRAG_TEXT = re.compile(r"\bdrag\b|drag race|rupaul|\bdrag queens?\b|\bthe hit show diva!|\bdiva! ?[-–]", re.I)  # DIVA! bills itself "the award-winning live-singing drag show"
# A show at a room the directory calls a drag venue ("drag dinner theater") is drag unless it's billed as a concert or tribute.
CONCERT = re.compile(r"tribut|concert|concier|\bsings?\b|\bjazz\b|\bblues\b|live music|in concert|starring|aerial|acrobat|burlesque|"
                     r"illusion|magician|\bmagic\b|vampire|\bdance\b|choreograph|multidisciplinary|cirque|circus|ballet", re.I)
GOGO = re.compile(r"\bgo-?go|\bgogos?\b", re.I)
# Men-only, by the event's own words, its venue's own words, or a source page read by hand (round-8 review, 2026-12-11).
MEN_ONLY_TEXT = re.compile(r"\bmen[- ]only\b|\bonly men\b|\bsolo (?:para )?hombres\b|\bexclusive afternoon for men\b|\bmen'?s only\b", re.I)
# STUDS' door rule, quoted on gaypv.com/puerto-vallarta-gay-bars/ (read 2026-12-12): "Men-only, except during happy hour
# (3-8 PM daily) and on Mondays and Tuesdays until 10 PM." A row that starts inside those hours is open to everyone
# (round-9 review: all 15 STUDS rows said men only, the Monday trivia pick and seven happy hours among them).
OPEN_DOORS = [(re.compile(r"\bSTUDS\b"), {0: "22:00", 1: "22:00"}, "20:00")]
# A men-only bar whose own page opens part of the building to everyone (round-10 review): eaglepuertovallarta.com, read
# 2026-12-12, says the bar is "a men-only space" and "Our rooftop, a women- and pet-friendly space" with 4 pickleball courts.
MEN_ONLY_EXCEPT = [(re.compile(r"\beagle\b", re.I), re.compile(r"\bpickleball\b", re.I))]
# A short caveat shown under a row's name when its own sources disagree or tell readers to confirm (round-10 review)
ROW_NOTES = [
    (re.compile(r"meet the artist", re.I), re.compile(r"galleria dante", re.I),
     "GayPV says to confirm the date on the gallery's own calendar"),  # GayPV FAQ, read 2026-12-12
    (re.compile(r"\bar[nb]eda quartet\b", re.I), re.compile(r""), "Burly's list spells the band both Arneda and Arbeda"),
    (re.compile(r"drag brunch", re.I), re.compile(r"blue chairs", re.I),
     "Blue Chairs' own page says 9am; GayPV and GayGuide say 10am"),  # bluechairs.com/events, gaypv.com, GayGuide 9042
    (re.compile(r"four hours of happy", re.I), re.compile(r"chachalaca", re.I),
     "December hours, per its Instagram; its website lists 5 to 7pm"),  # IG Dg0Ts0Augzp, chachalacabar.com
]
# A boat trip whose listing gives the cruise's own name as its venue shows the operator and boat instead (round 9)
VENUE_FIX = [(re.compile(r"LGBT\+? Luxury Sunset Cruise", re.I), re.compile(r"^LGBT\+? Luxury Sunset Cruise$", re.I),
              "Vallarta Yacht Rentals, the Escándalo"),
             (re.compile(r"."), re.compile(r"^Vallarta Yacht Rentals LGBT\+? Luxury Sunset Cruise$", re.I),
              "Vallarta Yacht Rentals, the Escándalo"),  # the same Thursday cruise, listed by its directory card
             (re.compile(r"\bCuates\b", re.I), re.compile(r"^Cuates LGBTQ\+? Sunset Yacht Cruise$", re.I),
              "Cuates yacht, Marina Vallarta")]
QUEER_WORD = re.compile(r"^(lgbt\w*|gay|queer|lesbian\w*)$", re.I)  # never stripped as "the venue's own name"
WEEKDAYS_PL = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
_MASTER = None


def master_by_name():
    global _MASTER
    if _MASTER is None:
        _MASTER = {e["name"]: e for e in json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8"))}
    return _MASTER


def lc1(s):
    """A venue's blurb inside a sentence: first letter lowered unless it opens an acronym ("LGBTQ+ friendly", "DJ bar")."""
    return s if s[1:2].isupper() else s[:1].lower() + s[1:]


MEN_ONLY_PAGES = {  # page -> its own words, read 2026-12-11
    "https://cheekypv.com/cheeky-events/bearadise-posada-pool-party/": "Men Only Clothing-Optional",
}
DRAG_STARS = re.compile(r"\b(shangela|sutton lee seymour|miss conception|tynomi banks|coco montrese|tina burner|alexis mateo|"
                        r"xunami muse|latina royale)\b", re.I)
SERVICE = re.compile(r"\b(rapid tests?|pruebas?|testing|vih|hiv|consult(?:ing|as?)|asesor[ií]a|legal|psycholog\w*|psicol\w*|"
                     r"nutri\w*|terap\w*|therap\w*|counsel\w*|clinic|cl[ií]nica|vacun\w*|vaccin\w*|support group|"
                     r"grupo de apoyo|shoe drive|food drive|donation drive|colecta|acopio|check-?ups?)\b", re.I)
# "Applications for Miss Paco's Ranch XL 2027 are now open!", listed all day, every day: a call for contestants, not a night
CALL = re.compile(r"(?i)\b(?:applications?|registrations?|entries|casting|auditions?|inscripci[o\u00f3]n(?:es)?|convocatoria|solicitudes)\b[^.!?]{0,80}\b(?:open|abiert[ao]s?)\b"
                  r"|\b(?:apply now|now accepting applications|call for (?:contestants|entries|performers|vendors|artists))\b")
NIGHT_OUT = re.compile(r"\b(bingo|party|show|fiesta|gala|brunch|dinner|cena|auction|subasta)\b", re.I)  # a fundraiser night is still a night out
SIGNATURE = {"drag", "bear", "party", "pool", "women", "trans"}  # categories that keep a gay venue's five seahorses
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


def stem(ws):
    """daddies -> daddy, nights -> night, paco's -> paco: enough to match one show listed two ways."""
    out = set()
    for w in ws:
        w = re.sub(r"'s$|’s$", "", w)
        w = re.sub(r"ies$", "y", w) if len(w) > 4 else w
        w = re.sub(r"(?<!s)s$", "", w) if len(w) > 3 else w
        out.add(w)
    return out


def price_fmt(p):
    """One price style on the page: "$700 MXN", "$40 USD", thousands with commas. USD keeps real cents ("$111.75 USD").
    MXN rounds to the whole peso: Eventbrite's fee math leaves centavos ("$756.77 MXN") that read like a currency
    converter, and no bar or box office in PV prices in centavos (2026-12-11 second design review)."""
    def money(n):
        v = float(n.replace(",", ""))
        return f"{v:,.2f}" if round(v, 2) != round(v) else f"{round(v):,}"
    num = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"  # starts with a digit and never swallows a trailing comma
    p = re.sub(r"\$\s?" + num + r"\s?pesos\b", lambda m: f"${money(m.group(1))} MXN", p, flags=re.I)
    p = re.sub(r"MX\$\s?" + num, lambda m: f"${money(m.group(1))} MXN", p)
    p = re.sub(r"\bMXN\s?" + num, lambda m: f"${money(m.group(1))} MXN", p)
    p = re.sub(r"US\$\s?" + num, lambda m: f"${money(m.group(1))} USD", p)
    p = re.sub(r"(?<![\$\d.,:])" + num + r" ?(MXN|USD|pesos)\b", lambda m: f"${money(m.group(1))} {'MXN' if m.group(2) == 'pesos' else m.group(2)}", p)
    p = re.sub(r"\$(\d[\d,]*\.\d+) ?(MXN|USD)", lambda m: f"${money(m.group(1))} {m.group(2)}", p)
    p = re.sub(r"^USD ?(\d[\d,.]*)", lambda m: f"${money(m.group(1))} USD", p)
    if "MXN" in p and "USD" not in p:
        p = re.sub(r"\$(\d[\d,]*\.\d+)", lambda m: f"${round(float(m.group(1).replace(',', ''))):,}", p)
    # one word for free entry, however the listing spells it
    if re.fullmatch(r"(?i)\s*(no cover( charge)?|no admission( fee)?|free( admission| entry| entrance| to play| to enter)?|gratis|"
                    r"entrada (libre|gratuita)|sin cover)\.?\s*", p):
        p = "Free"
    return p


def hood(raw, address=""):
    """Fold any neighborhood text into one of nine areas a visitor would recognize, or "" when it names none."""
    t = fold(raw + " " + address)
    for pat, name in [
        (r"bucerias|la cruz de huanacaxtle|sayulita|san pancho|punta (de )?mita|nuevo vallarta", "Riviera Nayarit"),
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


_RANGE = re.compile(r"(?i)\b(\d{1,2})(?::(\d\d))?\s*(?:([ap])\.?\s*m\.?)?\s*(?:-|\u2013|\u2014|to|until|till)\s*"
                    r"(\d{1,2})(?::(\d\d))?\s*([ap])\.?\s*m\b")
_ONE = re.compile(r"(?i)\b(\d{1,2})(?::(\d\d))?\s*([ap])\.?\s*m\b")
TITLE_TIME = re.compile(r"(?i)\s(\d{1,2})(?:(?::(\d\d))(?:\s*-\s*\d{1,2}(?::\d\d)?)?|\s*-\s*(\d{1,2})(?::\d\d)?)\s*(am|pm)?$")
ONLINE = re.compile(r"(?i)\b(facebook live|online|virtual|via zoom|on zoom|en l[ií]nea)\b")


def _h24(h, ap):
    return h % 12 + (12 if ap == "p" else 0)


def text_time(desc):
    """The one start time a listing's own text gives: the start of its only from-to span, or its only clock time.
    None when the text names no time or more than one (a happy hour and a show in one blurb)."""
    d = desc or ""
    # only a text that names exactly one time, and no happy hour (whose hours are not the event's): "midnight and 3 AM",
    # "noon until 8 PM" and "starts after the 5 to 8pm happy hour" all stay with the listing's own time
    n_times = (len(_RANGE.findall(d)) + len(_ONE.findall(_RANGE.sub(" ", d)))
               + len(re.findall(r"(?i)\b(noon|midnight|mediod[ií]a|medianoche)\b", d)))
    if n_times != 1 or re.search(r"(?i)happy.?hour|hora feliz", d):
        return None
    ranges = {(m.group(1), m.group(2), m.group(3), m.group(4), m.group(6)) for m in _RANGE.finditer(d)
              if 1 <= int(m.group(1)) <= 12 and 1 <= int(m.group(4)) <= 12}
    rest = _RANGE.sub(" ", d)
    if len(ranges) == 1 and not _ONE.search(rest):  # a second, separate time ("happy hour 4-7pm, show at 9pm") = unclear
        h, mi, ap, eh, eap = ranges.pop()
        h, eh, eap = int(h), int(eh), eap.lower()
        if ap:
            ap = ap.lower()
        elif h == 12:
            ap = "p"
        elif eap == "a" and h > eh:
            ap = "p"  # 10-2am starts at night
        elif eap == "p" and h > eh:
            ap = "a"  # 11-4pm starts in the morning
        else:
            ap = eap
        return f"{_h24(h, ap):02d}:{mi or '00'}"
    if ranges:
        return None
    # "our kitchen stays open until 2:00 a.m." names a closing hour: The Banana Factory's kitchen stood on every day at 2am (2026-12-31)
    ones = {(int(m.group(1)), m.group(2) or "00", m.group(3).lower()) for m in _ONE.finditer(d) if 1 <= int(m.group(1)) <= 12
            and not re.search(r"(?i)\b(?:until|till?|hasta|closes?|cierra)\s*(?:at|las?|a las)?\s*$", d[:m.start()])}
    if len(ones) == 1:
        h, mi, ap = ones.pop()
        return f"{_h24(h, ap):02d}:{mi}"
    return None


def MENU(p):
    """A price field that is really a drinks or food menu: two or more amounts next to drink and food words."""
    p = p or ""
    return len(re.findall(r"\d", p)) and len(re.findall(r"(?:\$|MXN)\s?\d|\d\s?(?:MXN|pesos)\b", p)) >= 2 and \
        bool(re.search(r"(?i)cocktail|margarita|beer|cerveza|wine|vino|shot|taco|burger|wings|martini|mezcal|tequila", p))


def circ(a, b):
    x = abs((int(a[:2]) * 60 + int(a[3:])) - (int(b[:2]) * 60 + int(b[3:])))
    return min(x, 1440 - x)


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


DEAL = re.compile(r"(?i)\b\d+x\d+\b|(?<![A-Za-z])\$\d|\bdark room\b|\bfree (?:shot|drink|tequila)|\bhappy hour\b|\bbogo\b")
DEAL_MID = re.compile(r"(?i)\b\d+x\d+\b|(?<![A-Za-z])\$\d|\bbogo\b|\bfree (?:shot|drink|tequila)")
KEEP_CAPS = {"BOGO", "STUDS", "LGBTQ", "LGBTQ+", "VGCC", "ABBA", "NKD", "UFC", "NFL", "HIV", "BBQ", "NYE", "VIP", "ATVS", "ODA", "DJ", "PV", "II", "III"}


def clean_title(title, venue):
    """A row's title is the event's name. Deal text, editorial notes and shouting move out of it (round-8 review:
    "Tuesday Sessions, 2x1 Signature Drinks. Dark Room open 6-2", "Four Hours of Happy (extended happy hour)",
    "LATINA ROYALE XMAS XTRAVAGANZA"). Returns (title, note); the note is shown under the name."""
    t, notes = (title or "").strip(), []
    t = t.replace("Connnections", "Connections")  # the listing's own typo (showmepv.com slug "spanish-connnections")
    m = re.search(r"\s*\(([^)]*[a-z][^)]*)\)\s*$", t)
    if m and not re.match(r"[A-Z][a-z]+ [A-Z]", m.group(1)):
        notes.append(m.group(1)); t = t[:m.start()].strip()
    for sep in (r"\.\s+", r",\s+", r"\s+\+\s+", r"\s+[-–]\s+"):
        parts = re.split(sep, t, maxsplit=1)
        if len(parts) == 2 and len(parts[0]) >= 6 and DEAL.search(parts[1]) and not DEAL.search(parts[0]):
            notes.insert(0, parts[1]); t = parts[0].strip()
    m = DEAL_MID.search(t)  # "Women's Wednesday BOGO until 9 & BurritoX Ladies Special"
    if m and m.start() > 0 and len(t[:m.start()].split()) >= 2:
        notes.insert(0, t[m.start():]); t = t[:m.start()].rstrip(" ,-")
    m = re.match(r"(?i)((?:\d+x\d+)(?:\s*&\s*\d+x\d+)?)\s+(.{6,})$", t)  # "2x1 Happy Hour" -> "Happy Hour", deal "2x1"
    if m:
        notes.insert(0, m.group(1)); t = m.group(2)
    t = " ".join(w.capitalize() if re.fullmatch(r"[A-Z]{4,}[!?.,:]*", w) and w.strip("!?.,:") not in KEEP_CAPS else w for w in t.split(" "))
    vw = (venue or "").split()
    for k in range(len(vw), 1, -1):  # "Sunday Pool Party The Tryst" at The Tryst Rooftop Bar
        tail = " ".join(vw[:k])
        head = t[:-len(tail)].rstrip(" -·") if t.lower().endswith(" " + tail.lower()) else ""
        if head and len(re.sub(r"\s+(?:at|@|en)$", "", head, flags=re.I).split()) >= 2 and not re.search(r"(?i)\b(from|of|de|del|the|and|&|with|y|con|for|to|in|meets?|loves?)$", head):
            t = re.sub(r"\s+(?:at|@|en)$", "", t[:-len(tail)].rstrip(" -·"), flags=re.I); break
    note = "; ".join(n.strip().rstrip(".") for n in notes if n.strip())
    note = re.sub(r"(?<![A-Za-z$])\$(\d)", r"MX$\1", note)  # PV bars price in pesos ("$60 Pink Drinks" at Cheeky)
    note = re.sub(r"(?i)^purchase req$", "with a drink purchase", note)
    return t, note


def tidy_title(s):
    s = re.sub(r"\s+", " ", (s or "").strip())
    letters = [c for c in s if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        keep = {"PV", "DJ", "LGBT", "LGBTQ", "LGBTQ+", "VGCC", "BBQ", "NYE", "XXL", "XL", "ATV", "ATVS", "II", "III", "MC", "HIV"}
        s = " ".join(w if w.strip("&!.,:()") in keep else w.capitalize() for w in s.split(" "))
    return s


def mend_cut(s):
    """A feed excerpt cut mid-clause ("a new private members club being developed in Amapas that is expected.", round 10)."""
    s = re.sub(r"\s+,", ",", s or "")  # "Villa Tita & Casitas , and hosted by"
    return re.sub(r",?\s+(?:that|which|who)\s+(?:is|are|was|were|will be)\s+expected\s*(?:\.{1,3}|…)\s*$", ".", s).strip()


def short_desc(s, cap=260):
    s = re.sub(r"\s+", " ", (s or "").strip())
    s = mend_cut(s)
    if len(s) <= cap:
        return s
    cut = s[:cap]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:end + 1] if end > 120 else cut.rsplit(" ", 1)[0] + "…"


PLACE_KINDS = {"venue", "business", "organization"}


AREA = {}  # directory name -> area, filled by master_index()


def master_index():
    """Places score a venue directly. A queer night held at a place ('Girls' Night at Whiskey Kitchen') only tells us
    the place hosts one, so it lends the venue a capped score of 3, never the night's own score."""
    data = json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8"))
    idx = []
    for e in data:
        if e.get("kind") == "history" or e.get("status") in ("closed", "merged"):
            continue
        AREA[e["name"]] = hood(e.get("neighborhood") or e.get("area") or "", e.get("address") or "")
        if e.get("kind") in PLACE_KINDS:
            # "Name (Other Name)": the name in brackets is the same room under its other name
            alts = [a for a in re.findall(r"\(([^()]+)\)", e["name"])  # a business's other name, never a place it sits in
                    if re.search(r"(?i)\b(cantina|bar|club|cabaret|lounge|caf[eé]|restaurante?|sauna|disco|antro)\b", a)]
            for nm in {e["name"], e.get("venue_label") or "", e.get("short_name") or "", *alts}:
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


_WHAT = None


_ACTS = []


def known_acts():
    """The acts who play the gay stages here (data/acts.json), read once."""
    if not _ACTS:
        import acts
        _ACTS.append(acts.Acts())
    return _ACTS[0]


def venue_what(name):
    """What the directory says a place is ("Gay bar", "LGBT+ owned venue open to everyone"), so a rating borrowed
    from the venue explains itself. 2026-12-11: 238 of 467 events said only "Venue score from the directory: X"."""
    global _WHAT
    if _WHAT is None:
        _WHAT = {e["name"]: (e.get("score_reason") or "").strip().rstrip(".")
                 for e in json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8"))}
    return _WHAT.get(name, "")


# plain words that begin the names of unrelated places: "Jardin Cafe Lounge" once rated a hotel garden's film night a four, and a
# library called Los Mangos rated the Mangos beach club (2026-12-30). A name that is only one of these has to match whole.
PLAIN_NAMES = {"jardin", "jardines", "mangos", "casa", "playa", "plaza", "mercado", "terraza", "teatro", "villa", "isla", "luna"}


def venue_match(venue, idx):
    k = vkey(venue)
    if len(k) < 4:
        return None
    best = None
    for mk, sc, nm, how in idx:
        exact = mk == k
        # containment only when the shorter name STARTS the longer one ("apaches" -> "apaches martini"),
        # so a generic "adventures" can't borrow "walking adventures"' score
        contained = len(k) >= 5 and len(mk) >= 5 and min(k, mk, key=len) not in PLAIN_NAMES and (mk.startswith(k + " ") or k.startswith(mk + " "))
        if exact or (contained and how == "place"):
            cand = {"score": sc, "name": nm, "how": how}
            if best is None or (cand["how"] == "place", sc) > (best["how"] == "place", best["score"]):
                best = cand
    return best


def is_drag(text, m=None):
    """Drag by the event's own listing, a named headliner, or a drag room's non-concert show."""
    if DRAG_TEXT.search(text) or DRAG_STARS.search(text):
        return True
    return bool(m and m.get("how") == "place" and re.search(r"\bdrag\b", venue_what(m["name"]), re.I) and not CONCERT.search(text))


_MO = None


def men_only_places():
    """Names of places that keep some or all nights men-only: the women's page list plus directory cards that say so."""
    global _MO
    if _MO is None:
        W = json.load(open(os.path.join(BASE, "data", "women_pv.json"), encoding="utf-8"))
        _MO = {vkey(x["name"]) for x in W.get("men_only", [])}
        for e in json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8")):
            if MEN_ONLY_TEXT.search(" ".join([e.get("name", ""), e.get("description", ""), e.get("score_reason", "")])):
                _MO.add(vkey(e["name"]))
    return _MO


FOR_QUEER_WOMEN = re.compile(r"queer women|mujeres queer|lesbian (?:night|mixer|party|social)|noche (?:de )?l[eé]sbic|sapphic|women[- ]loving[- ]women", re.I)


def queer_text(s):
    s2 = NOT_QUEER_EXCEPTION.sub("", s or "")
    return bool(QUEER.search(s2))


_WOMEN_RUN = None


def women_run_venues():
    """Venues run by queer women (data/women_pv.json): a night there is a women's night on every page (round 7:
    the women's page counted COSMOSIS at Elixir and the home page's women filter didn't)."""
    global _WOMEN_RUN
    if _WOMEN_RUN is None:
        W = json.load(open(os.path.join(BASE, "data", "women_pv.json"), encoding="utf-8"))
        _WOMEN_RUN = {n.lower() for x in W.get("spots", []) if x.get("women_focus") in ("lesbian_owned", "women_owned")
                      for n in [x["name"]] + x.get("aliases", [])}
    return _WOMEN_RUN


def category(e, text):
    t = text.lower()
    if re.search(r"lesbian|sapphic|s[aá]fica|lenchas|women'?s night|queer women|girls'? night", t):
        return "women"
    if (e.get("venue") or "").lower() in women_run_venues():
        return "women"
    if re.search(r"\btrans(gender)?\b|nonbinary|non-binary|muxe", t):
        return "trans"
    if re.search(r"\bbears?\b|leather|\bcubs?\b|beefdip", t):
        return "bear"
    if re.search(r"fundrais|benefit|toy drive|donat|charity", t):
        return "charity"
    if re.search(r"\bballets?\b|\bcirco|\bcirque\b|acrobat|\bopera\b|orquesta|orchestra|symphon", t):
        return "arts"  # round 8: Diaghilev's ballets and a family circus concert were filed as drag
    title = (e.get("title") or "").lower()
    # a concert that invites the room to sing along is still a concert (round 7: "Branden & James" filed under games)
    concert = e.get("site_category") in ("Live Music", "Concert") or (e.get("category_hint") or "") == "music"
    if re.search(r"game night|trivia|bingo|jeopardy|karaoke|tournament", t) or re.search(r"sing.?along|showtune", title) \
            or (re.search(r"sing.?along|showtunes?|music videos?", t) and "starring" not in t and not concert):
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
    if re.search(r"\b(voice|vocals|singer|sings|band|blues|jazz|live music|concert|musical|motown|piano|guitar|acoustic|"
                 r"open mic|open stage|trio|mariachi|unplugged|reimagined|r ?& ?b)\b", t):
        return "music"
    if re.search(r"brunch|dinner|lunch|breakfast", title) or (re.search(r"brunch|dinner|lunch|breakfast", t)
                                                                and not re.search(r"taking over|takeover|perform", t)):
        return "food"
    if re.search(r"hiv|testing|support group|\baa\b|recovery|meetup|mixer|game night|community", t):
        return "community"
    hinted = HINT.get(e.get("category_hint") or "")
    if hinted == "holiday" and re.search(r"act ?2|act ii|palm|coco|cabaret|black mirror|theat", fold(e.get("venue", ""))):
        return "drag"  # a holiday production in a cabaret room is a cabaret show
    if hinted and hinted != "other":
        return hinted
    # what used to fall into "Other" (36 rows in the 2026-12-11 review): name it by what the night is
    v = fold(e.get("venue", ""))
    if re.search(r"\bwomen'?s\b", t):
        return "women"
    if re.search(r"gamer|board games?|dungeons|\bd ?& ?d\b|scrabble|anime|tabletop", t + " " + v):
        return "games"
    if "black mirror" in v:
        return "drag"  # a cabaret room: its holiday and solo shows are cabaret
    if re.search(r"social club|quartet|\bthen\b.+\bat\b", t + " " + v):
        return "music"
    if re.search(r"\bmovies?\b|cinema|\bfilm\b", t):
        return "arts"
    if re.search(r"line danc|80'?s night|dance night", t):
        return "party"
    if re.search(r"martini|wine|beer|sliders?|pizza|wings|2x1|3x2|bogo|dark room|industry|cocktail|drinks?|\bshots?\b", t):
        return "bar"
    return "other"


GENERIC_NAMES = set("""join enjoy don't dont get the this that with your our you all every from at and for live music show night
party pool christmas holiday holidays navidad posada special starring featuring tribute concert experience band
monday tuesday wednesday thursday friday saturday sunday lunes martes miercoles jueves viernes sabado domingo
december january diciembre enero puerto vallarta zona romantica romantic zone mexico tickets ticket book free cold
cabaret theater theatre lounge club bar resort hotel""".split())


# gaypv's standing pages ("Drag Shows at La Noche Puerto Vallarta") and GayGuide's named show ("Queens Of The Night")
# are one show when they sit at the same venue and the same minute and the named one is the same kind of thing.
GEN_KIND = re.compile(r"^(?:nightly |daily |weekly )?(drag shows?|go-?go boys?|karaoke|live music) at ", re.I)
HHT = re.compile(r"happy\s*hour", re.I)
HH_ASIDE = re.compile(r"\w{3,}.*[,(+&/|]\s*(?:with\s+|then\s+)?happy\s*hour", re.I)  # "Bingo Bitch, Happy Hour 3-7" is the bingo


def one_place(a, b):
    """"Nacho Daddy's Stage" is Nacho Daddy (its open mic was listed twice for 2027-01-05); names the page keeps apart stay apart."""
    a, b = sorted((vkey(a), vkey(b)), key=len)
    return a == b or len(a) >= 5 and a not in NO_FOLD and b.startswith(a + " ")


def same_kind(q, r):
    """A happy hour and a party at the same bar at the same hour are two things (2026-12-11: Paco's Ranch's posada on
    Dec 14 was folded into its daily 10pm happy hour row because both started at 10pm). One only mentioned after the event's
    name is still the event (2026-12-31: Bar Frida's bingo carried the link of its happy hour)."""
    hh = lambda e: bool(HHT.search(e["title"])) and not HH_ASIDE.search(e["title"])
    return hh(q) == hh(r)
KIND_WORDS = {"drag": r"drag|queen|diva|show|girls|cabaret", "go": r"go-?go|boys|dancer", "kar": r"karaoke", "liv": r"music|band|live|sing"}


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
    for p in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        lanes[d.get("lane") or os.path.basename(p)[:-5]] = d["events"]
    if MERGED == os.path.join(BASE, "data", "week_events.json"):
        # A whole week is written only from that week's own calendars. On 2026-12-30 the live folder already held January's while December's week
        # was still running: one merge there would have written this week's page over with the few rows left inside its dates.
        for lane in ("ggv", "venues", "aggregators"):
            days = sorted({e.get("date") or "" for e in lanes.get(lane, [])} - {""})
            if not set(days) & set(WEEK):
                raise SystemExit("merge stopped, nothing written: data/week_raw/%s.json holds %s, not the week of %s. Read it again first: scrapers/%s.py" % (
                    lane, days[0] + " to " + days[-1] if days else "no nights", WEEK[0], lane))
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
            if lane != "ggv" and WK.night_of(e.get("date"), e.get("start_time")) != e.get("date"):   # GGV files every late show under its night
                e = dict(e, date=WK.night_of(e["date"], e["start_time"]))
            if e.get("date") not in WEEK:
                drops[f"{lane}: outside week"] += 1
                continue
            if re.match(r"(?i)(?:open late|late[- ]night)\s+kitchen\b|kitchen (?:is )?open\b", (e.get("title") or "").strip()):
                drops[f"{lane}: a kitchen's hours, not an event"] += 1
                continue
            # with no hour of its own, such a call took over the club's nightly drag show: its name and words stood on every night of
            # two weeks (2026-12-31). The contest's real nights have their own dates and hours, and those stay.
            if not e.get("start_time") and CALL.search((e.get("title") or "") + ". " + (e.get("description") or "")[:200]):
                drops[f"{lane}: a call for contestants, not an event"] += 1
                continue
            if not (e.get("title") and e.get("url", "").startswith("http")):
                drops[f"{lane}: no title or url"] += 1
                continue
            if re.search(r"/booking/", e.get("url", "")):
                drops[f"{lane}: booking page for a day pass, not an event"] += 1
                continue
            # a private lesson booked one to one is a service, not a night out (round 6: Monday opened on "Private Spanish Class")
            if re.match(r"(?i)private\s+\w+(\s+\w+)?\s+(class|lessons?)$", e["title"].strip()):
                drops[f"{lane}: private lesson, not an event"] += 1
                continue
            if e.get("site_category") in DROP_SITE:
                drops[f"{lane}: promo category {e['site_category']}"] += 1
                continue
            text = " ".join([e.get("title", ""), e.get("description", ""), e.get("venue", "")])
            # Somebody read this one on the host's own page and put it in data/venue_posts.json: the two word filters below are for
            # listings nobody has looked at. On 2026-12-30 they would have dropped 23 such events in their own week, unseen, most of
            # them at Black Mirror and one mixer because its room is called "Indian Kitchen & Catering".
            by_hand = e.get("venue_site_mode") == "venue post"
            if by_hand:
                pass
            elif PROMO.search(e.get("title", "")) or (e.get("site_category") == "Special Event" and PROMO.search(text)):
                drops[f"{lane}: promo wording"] += 1
                continue
            m = venue_match(e.get("venue", ""), idx)
            em = event_match(e.get("title", ""), eidx)
            vs = max(m["score"] if m else 0, em["score"] if em else 0)
            qt = queer_text(e.get("title", "")) or queer_text(e.get("description", ""))
            if e.get("site_category") in GATED_SITE and vs < 3 and not qt:
                drops[f"{lane}: {e['site_category']} at a non-queer venue"] += 1
                continue
            # A tour needs a queer angle of its own: a gay-owned operator (directory 4+), a researched queer
            # experience, or a queer title. An operator's 3 for running one LGBT trip is not a pass for its
            # dolphin swims and ATV rides (2026-12-11 review: 42 Vallarta Adventures rows got in that way).
            if e.get("site_category") == "Tour" and not qt and (em["score"] if em else 0) < 3 and (m["score"] if m else 0) < 4:
                drops[f"{lane}: non-queer tour (no queer non-venue-inherited basis)"] += 1
                continue
            if (re.search(r"\b(online|virtual|zoom|facebook live|en l[ií]nea)\b", e.get("title", ""), re.I)
                    or re.search(r"comfort of your (own )?home|\bonline (workshop|class|course|format|session)\b|\bvia zoom\b",
                                 e.get("description", ""), re.I)) and not qt:
                drops[f"{lane}: online only, not in Puerto Vallarta (no queer basis)"] += 1
                continue
            if lane != "ggv" and not by_hand and vs < 3 and not qt and "gay guide" not in (e.get("queer_basis") or "").lower() \
                    and not re.search(r"gaypv|gay guide|outandabout|out & about|out x out|outxout|gay stage act|own facebook page|^own calendar: |^sent to us, ", (e.get("queer_basis") or "") + e.get("source", ""), re.I):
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
            for trx, vrx, nv in VENUE_FIX:
                if trx.search(e.get("title", "")) and vrx.search((e.get("venue") or "").strip()):
                    e = dict(e, venue=nv)
            st = e.get("start_time") or None
            tc = e.get("time_check") or ""
            mt = re.search(r"(\d{1,2}):(\d{2})\s*([ap])\.?m", tc, re.I)
            if mt:  # the source's own text gives a different time than its listing; trust the text
                h = int(mt.group(1)) % 12 + (12 if mt.group(3).lower() == "p" else 0)
                st = f"{h:02d}:{mt.group(2)}"
            if st == "00:05" and re.search(r"(?i)\bmidnight\b", e.get("description") or ""):
                st = "00:00"  # GayPV writes 12:05am to keep a midnight show on its day; its text says midnight (2026-12-31)
            cat = category(e, text)
            # the venue's own name inside a title is not the event calling itself queer ("... at Daddy's" = Nacho Daddy)
            own_title = re.sub(r"\s+(?:at|@|en)\s+.+$", "", e.get("title", ""))
            for w in tokens(e.get("venue", "")):
                if QUEER_WORD.match(w):
                    continue  # "LGBT+ Luxury Sunset Cruise" listed with itself as the venue is still queer by name
                own_title = re.sub(rf"\b{re.escape(w)}\w*", "", own_title, flags=re.I)
            act = re.search(r"gay stage act: (.+?), who also plays (.+?), is in it", e.get("queer_basis") or "")
            own_page = re.search(r"own Facebook page: (.+?) \((.+?)\)$", e.get("queer_basis") or "")
            sent_in = re.match(r"(own calendar|sent to us, LGBTQ\+ or all welcome): (.+)$", e.get("queer_basis") or "")
            if act and e.get("category_hint") == "music" and not DRAG_TEXT.search(e.get("title", "")):
                # a concert a drag star hosts is a concert (2026-12-30: "Music of the Night" with Sutton Lee Seymour)
                cat, score, why = "music", 4, f"{act.group(1)} is in it, who also plays {act.group(2)}."
            elif is_drag(e.get("title", "") + " " + e.get("description", ""), m):
                score, why = 5, "A drag show. Drag gets five seahorses wherever it plays."
                cat = cat if cat in ("women", "trans", "bear", "charity", "games") else "drag"
            elif cat == "drag":
                cat = "party" if GOGO.search(e.get("title", "")) else "cabaret"
                if queer_text(own_title):
                    score, why = max(vs, 5), "The event itself is queer by its own title."
                elif m and m["how"] == "place":
                    what = venue_what(m["name"])
                    score, why = vs, (f"Rated by where it happens: {m['name']} ({lc1(what)})." if what else f"Rated by where it happens: {m['name']}.")
                else:
                    score, why = 2, "General listing with a queer angle in its text."
            elif queer_text(own_title):
                score, why = max(vs, 5), "The event itself is queer by its own title."
            elif FOR_QUEER_WOMEN.search(e.get("description", "")):
                # "Her Night Out" at a mixed lounge was a two of five, though its own listing says who it's for (2026-12-31)
                cat, score, why = "women", 5, "Its own listing says it's a night for queer women."
            elif em and em["score"] >= (m["score"] if m else 0):
                score, why = em["score"], f"Matches a researched event in the directory: {em['name']}."
            elif m and m["how"] == "place":
                what = venue_what(m["name"])
                score, why = vs, (f"Rated by where it happens: {m['name']} ({lc1(what)})."
                                  if what else f"Rated by where it happens: {m['name']}, a {vs} in our directory.")
            elif m:
                score, why = vs, f"The venue hosts a queer night in the directory: {m['name']}."
            elif own_page:
                score, why = max(vs, 4), f"On the Facebook page of {own_page.group(1)}, a {own_page.group(2)}."
            elif sent_in and sent_in.group(1) == "own calendar":
                score, why = max(vs, 4), f"On the calendar of {sent_in.group(2)}, an LGBTQ+ place or group."
            elif act:
                score, why = 4, f"{act.group(1)} is in it, who also plays {act.group(2)}."
            elif sent_in:
                score, why = max(vs, 3), f"Everyone is welcome, by the calendar of {sent_in.group(2)}."
            elif e.get("source", "").endswith(("gayguidevallarta.com", "gaypv.com", "outandaboutpv.com")):
                score, why = 2, "Listed on a gay guide's calendar; nothing in the listing itself is queer."
            elif by_hand and "not an LGBTQ" in (e.get("queer_basis") or ""):
                score, why = 2, "A town event where everyone is welcome, not an LGBTQ+ one."
            else:
                score, why = 2, "General listing with a queer angle in its text."
            # Who is on stage says more than the room (2026-12-30: Amy Armstrong's shows were a 3 because Nacho Daddy is, and
            # nothing under four can lead a day). A talk show two of them host is a show, not "other".
            who = act.group(1) if act else (known_acts().find(own_title) or {}).get("name")
            if who:
                if score < 4:
                    score, why = 4, (f"{who} is in it, who also plays {act.group(2)}." if act and fold(act.group(2)) not in fold(e.get("venue", ""))
                                     else f"{who} is in it, an act from the gay stages here.")
                cat = "cabaret" if cat == "other" else cat
            # Pink has to mean special (2026-12-11 design review: 276 of 550 events were Súper gay, clinic
            # hours and snorkel tours included, because every event inherited its venue's five).
            service = bool(SERVICE.search(e.get("title", ""))) and not NIGHT_OUT.search(e.get("title", ""))
            if service and score > 4:
                score, why = 4, "A service (testing, counseling, legal help, a donation drive) at a queer place, not a night out."
            elif score == 5 and why.startswith(("Rated by where it happens", "The venue hosts")) and cat not in SIGNATURE:
                score, why = 4, ("A regular night at a gay venue. Five seahorses are kept for drag, parties, bear and "
                                 "women's nights and events that are queer by name.")
            if e.get("site_category") == "Tour" and not queer_text(e.get("title", "")) and score > 3 \
                    and max(m["score"] if m else 0, em["score"] if em else 0) < 5:
                score, why = 3, "A tour from a gay-owned or gay-listed operator; the trip itself isn't a queer event."
            # La Catrina Cantina is a live music bar, Mexican cantina and cabaret, everyone welcome, and the site never
            # labels it a gay bar (hard rule). Its nights stay at four, "Very queer", never the "Super gay" top tier.
            if re.search(r"catrina", fold(e.get("venue", ""))) and score > 4 and not why.startswith("A drag show"):
                score, why = 4, "La Catrina Cantina: a live music bar, Mexican cantina and cabaret, LGBT+ friendly and everyone welcome."
            host = re.sub(r"^https?://(www\.)?", "", e.get("url") or "").split("/")[0]
            nb = (hood(e.get("neighborhood", ""), (e.get("address") or "") + " " + host + " " + (e.get("venue") or ""))
                  or (AREA.get(m["name"], "") if m else "") or (AREA.get(em["name"], "") if em else ""))
            desc = short_desc(e.get("description", ""))
            if re.search(r"catrina", fold(e.get("venue", "") + " " + e.get("title", ""))):
                if re.search(r"gay bar", desc, re.I):
                    raise SystemExit("La Catrina Cantina described as a gay bar in " + e["url"])
            rows.append({
                "title": tidy_title(seo_trim(e["title"].split(" | ")[0])), "date": e["date"], "start_time": st,
                "time_label": label(st) if st else ("All day" if re.search(r"all day", e.get("time_label", ""), re.I) else ""),
                "venue": tidy_title(e.get("venue", "")), "address": (e.get("address") or "").strip(), "neighborhood": nb,
                "price": "" if MENU(e.get("price")) else price_fmt(re.sub(r"\s*\((?:stated|per |listed)[^)]*\)", "", e.get("price") or "").strip()), "url": e["url"], "sources": [e["url"]], "lanes": [lane],
                "description": desc if not MENU(e.get("price")) else (desc + " Prices: " + price_fmt(e.get("price")).rstrip(".") + ".").strip(),
                "category": cat, "score": score, "score_reason": why, "service": service,
                # a row copied from an earlier week (the Eagle's last schedule, or a line Burly listed the past two weeks
                # before this week's list is out) says so (round-9 review: 51 Burly rows carried no label)
                "projected": e.get("venue_site_mode") == "projected" or e.get("burly_mode") == "projected",
                # its own page or schedule says it is on every week, so it is never news (special.py reads it)
                "regular": bool(e.get("recurring_from_schedule")),
                "_t0": st, "_title0": tidy_title(seo_trim(e["title"].split(" | ")[0])),
            })
    def generic(r):  # the title is just the venue's own name ("The Palm Cabaret", "Coco Cabaret Puerto Vallarta")
        tt = tokens(r["title"])
        return bool(tt) and tt <= (tokens(r["venue"]) | {"puerto", "vallarta", "pv", "shows", "show", "nightly", "daily", "live"})
    # cross-source dedupe
    rows.sort(key=lambda r: (r["date"], vkey(r["venue"]), r["start_time"] or "99"))
    merged = []
    for r in rows:
        hit = None
        for q in merged[-40:]:
            if q["date"] != r["date"]:
                continue
            # An empty key ("Puerto Vallarta" as the venue) sits inside every other one, so a citywide New Year's row used to
            # swallow CC Slaughter's party (2026-12-30). Only a real name can match part of another.
            kq, kr = vkey(q["venue"]), vkey(r["venue"])
            same_v = kq == kr or (min(len(kq), len(kr)) >= 5 and (kr in kq or kq in kr))
            a, b = stem(tokens(q["title"])), stem(tokens(r["title"]))
            sim = len(a & b) / max(1, min(len(a), len(b))) if a and b else 0
            near = q["start_time"] and r["start_time"] and abs(
                (int(q["start_time"][:2]) * 60 + int(q["start_time"][3:])) - (int(r["start_time"][:2]) * 60 + int(r["start_time"][3:]))) <= 15
            close = not q["start_time"] or not r["start_time"] or abs(
                (int(q["start_time"][:2]) * 60 + int(q["start_time"][3:])) - (int(r["start_time"][:2]) * 60 + int(r["start_time"][3:]))) <= 60
            exact = q["start_time"] and q["start_time"] == r["start_time"]
            # A shared name never folds two rows from the same listing page: that page lists them as two things.
            # (2026-12-15: the Eagle's schedule has the Christmas Market "alongside Sunday Funday", both Sunday at 4pm,
            # so Sunday Funday vanished and its cover, beer bust and tea dance were printed under the market's title.)
            same_page = q["url"] == r["url"]
            if same_v and same_kind(q, r) and (sim >= 0.6 and close or exact and names(q) & names(r) and not same_page
                                               or near and kind_twin(q, r)):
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
            if GEN_KIND.match(hit["title"]) and not GEN_KIND.match(r["title"]) or generic(hit) and not generic(r):
                # the show's own name beats "Drag Shows at <venue>" and beats the venue's profile page. A profile page used to
                # keep its title, and the pair was then dropped as "just a profile page" (2026-12-30: CC Slaughter's New
                # Year's party and Onyx's Sunday bingo were lost that way)
                hit["title"], hit["_title0"], hit["category"] = r["title"], r["_title0"], r["category"]
                hit["start_time"], hit["time_label"], hit["_t0"] = r["start_time"] or hit["start_time"], r["time_label"] or hit["time_label"], r["_t0"] or hit["_t0"]
            if len(r["description"]) > len(hit["description"]):
                hit["description"] = r["description"]
            if r["score"] > hit["score"]:  # the higher score keeps its own reason, or the tooltip explains a number it didn't give
                hit["score"], hit["score_reason"] = r["score"], r["score_reason"]
            if hit.get("category") in ("arts", "other") and r.get("category") not in ("arts", "other", None) or hit.get("category") == "food" and r.get("category") in ("drag", "cabaret"):
                # a dinner show is a show: "Evenings with Bea Arthur" was filed under food, so its first night could not lead anything (2026-12-31)
                hit["category"] = r["category"]  # the drag listing says what the named show is
            hit["service"] = bool(hit.get("service") or r.get("service"))
            hit["regular"] = bool(hit.get("regular") or r.get("regular"))
            hit["projected"] = bool(hit.get("projected") and r.get("projected"))  # a second, dated listing confirms it
            if "ggv" in r["lanes"] and "ggv" not in hit["lanes"][:1]:
                pass
            # prefer the venue's own page over an aggregator as the headline link
            if re.search(r"thepalmcabaret|coco-cabaret|act2pv", r["url"]) and not re.search(r"thepalmcabaret|coco-cabaret|act2pv", hit["url"]):
                hit["url"] = r["url"]
        else:
            merged.append(r)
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
    # A listing on a night the venue's own calendar leaves the show out, when that calendar was read for that night and
    # dates the same show on other nights: an aggregator's "every Sunday" copied onto a week the run hasn't reached.
    # 2026-12-15: GayGuide and showmepv put Tina Burner at Coco Cabaret on Sun Dec 20 at 7pm; Coco's own calendar has
    # only Adele (5pm) and Madonna (9pm) that night and dates Tina from Jan 3. Own calendars are the venues lane and the
    # Months-at-a-glance entries from the same sites (data/ahead.json).
    own, own_hosts = collections.defaultdict(list), collections.defaultdict(set)
    for e in lanes.get("venues", []):
        own[vkey(e.get("venue") or "")].append((e["date"], tokens(e.get("title") or "")))
        own_hosts[vkey(e.get("venue") or "")].add((e.get("url") or "").split("/")[2] if "//" in (e.get("url") or "") else "")
    apath = os.path.join(BASE, "data", "ahead.json")
    for month in (json.load(open(apath, encoding="utf-8")).get("months") or []) if os.path.exists(apath) else []:
        for x in [x for grp in ("big", "weekly", "oneoff") for x in month.get(grp) or [] if isinstance(x, dict)]:
            v = vkey(x.get("venue") or "")
            if "//" in (x.get("url") or "") and x["url"].split("/")[2] in own_hosts[v]:
                own[v] += [(d, tokens(x.get("title") or "")) for d in x.get("dates") or ([x["date"]] if x.get("date") else [])]

    def same_show(a, b):
        return bool(a and b) and len(a & b) / max(1, min(len(a), len(b))) >= 0.6

    keep = []
    for r in merged:
        o, a = own.get(vkey(r["venue"])) or [], tokens(r["title"])
        if ("venues" not in r["lanes"] and any(d == r["date"] for d, _ in o)
                and not any(d == r["date"] and same_show(a, t) for d, t in o) and any(d != r["date"] and same_show(a, t) for d, t in o)):
            drops["listing on a night the venue's own calendar leaves that show out"] += 1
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
    # A listing's own text beats its header time (2026-12-11 third design review: "Come Blow Your Horn" at 7 AM against
    # "7:30 PM" in its text, STUDS nights at 8 PM against "9 PM to 3 AM", Free Wiener Fridays at 11 AM against "12-4pm").
    for r in merged:
        t = text_time(r["description"])
        if t and t != r["start_time"] and (not r["start_time"] or circ(t, r["start_time"]) >= 30):
            r["start_time"], r["time_label"] = t, label(t)
            drops["(kept) start time taken from the listing's own text"] += 1
    # a time left in the title ("Scrabble Club 12:30", "Industry Staff Night 3-11") is the start time, not the name
    for r in merged:
        m = TITLE_TIME.search(r["title"])
        if m and not r["start_time"]:
            h = int(m.group(1))
            if 1 <= h <= 12:
                ap = (m.group(4) or "").lower()
                hh = h % 12 if ap == "am" else (h % 12 + 12 if ap == "pm" else (12 if h == 12 else h + 12))
                r["start_time"] = f"{hh:02d}:{m.group(2) or '00'}"
                r["time_label"] = label(r["start_time"])
                r["title"] = r["title"][:m.start()].rstrip(" -,:")
                drops["(kept) start time taken from the title"] += 1
    # online-only listings are not Puerto Vallarta events, whichever lane they came through
    before = len(merged)
    merged = [r for r in merged if not (ONLINE.search(r["title"] + " " + r["venue"]) and not queer_text(r["title"]))]
    drops["online only, not in Puerto Vallarta"] += before - len(merged)
    # One show listed twice: same venue, same night, starting within 15 minutes, same kind of night ("The Girls From
    # Paco's Ranch" at 12:00 and "Nightly Drag Shows at Paco's Ranch" at 12:05, scored 4 and 5, seven nights running;
    # two Sunday T-dance rows at Casa Cupula at 3 PM). Keep one title, the higher score and every source.
    merged.sort(key=lambda r: (r["date"], vkey(r["venue"]), r["start_time"] or "99"))
    keep = []
    for r in merged:
        tw = None
        if r["start_time"]:
            for q in keep[-30:]:
                vt = tokens(r["venue"]) | tokens(q["venue"])
                a, b = tokens(q["title"]) - vt, tokens(r["title"]) - vt
                sim = len(a & b) / max(1, min(len(a), len(b))) if a and b else 0
                if (q["date"] == r["date"] and q["start_time"] and one_place(q["venue"], r["venue"]) and same_kind(q, r)
                        and circ(q["start_time"], r["start_time"]) <= 15
                        and (sim >= 0.5 or GEN_KIND.match(q["title"]) or GEN_KIND.match(r["title"]))):
                    tw = q
                    break
        if not tw:
            keep.append(r)
            continue
        drops["merged duplicate: same venue and night within 15 minutes"] += 1
        if GEN_KIND.match(tw["title"]) and not GEN_KIND.match(r["title"]):
            tw["title"] = r["title"]
        for u in r["sources"]:
            if u not in tw["sources"]:
                tw["sources"].append(u)
        tw["lanes"] = sorted(set(tw["lanes"] + r["lanes"]))
        if len(r["description"]) > len(tw["description"]):
            tw["description"] = r["description"]
        if r["score"] > tw["score"]:
            tw["score"], tw["score_reason"] = r["score"], r["score_reason"]
        for f in ("address", "neighborhood", "price"):
            if not tw[f] and r[f]:
                tw[f] = r[f]
        tw["start_time"] = min(tw["start_time"], r["start_time"])
        tw["time_label"] = label(tw["start_time"])
    merged = keep
    # When the venue's own page states the time, it wins over every listing. Blue Chairs' events page (read 2026-12-11):
    # "Sunday Drag Brunch: Every Sunday from 9:00 AM to 2:00 PM"; GayPV lists 10 AM and Months at a glance said 9 (round-6 review).
    # Re-read 2026-12-11 for the round-7 review: still "Every Sunday from 9:00 AM to 2:00 PM with live drag shows".
    OWN_TIME = [(re.compile(r"blue chairs", re.I), re.compile(r"drag brunch", re.I), "09:00", "https://www.bluechairs.com/events/")]
    for r in merged:
        for vrx, trx, t, own in OWN_TIME:
            if vrx.search((r.get("venue") or "") + " " + r["title"]) and trx.search(r["title"]):
                if own not in r["sources"]:  # the reader can open the page the time came from
                    r["sources"] = [own] + r["sources"]
                if r["start_time"] != t:
                    r["start_time"], r["time_label"] = t, label(t)
                    drops["(kept) start time taken from the venue's own page"] += 1
    # A low-scored tour or class that runs every day ("Banderas Bay Wildlife & Birdwatching Tour" ALL DAY, "9 AM Private
    # Spanish Class") is listed once, on its first day, instead of opening all seven days (2026-12-11 third review).
    runs = collections.defaultdict(list)
    for r in merged:
        if r["score"] <= 3 and r["category"] in ("tour", "classes"):
            runs[(vkey(r["venue"]), r["title"].lower())].append(r)
    once = set()
    for k, rs in runs.items():
        if len({r["date"] for r in rs}) >= 5:
            rs.sort(key=lambda r: r["date"])
            first = rs[0]
            if "every day" not in first["description"].lower() and "daily" not in first["description"].lower():
                first["description"] = (first["description"] + " Runs every day this week.").strip()
            once |= {id(r) for r in rs[1:]}
    before = len(merged)
    merged = [r for r in merged if id(r) not in once]
    drops["daily low-scored tour or class listed once"] += before - len(merged)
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
    # Happy hours say when they start, when they end and what the specials are, or they don't run as happy hours
    # (The owner, 2026-12-11). happy.py reads both from the listing first, then data/happy_hours.json.
    import happy as HH
    hh_table = HH.load()
    before = len(merged)
    kept_rows = []
    for r in merged:
        x = HH.for_event(r, hh_table)
        if x and "drop" in x:
            drops["happy hour: " + x["drop"]] += 1
            continue
        if x:
            r["hh"] = {"window": x["window"], "window_es": x["window_es"], "deal": x["deal"]}
        kept_rows.append(r)
    merged = kept_rows
    events_at = collections.defaultdict(list)
    for r in merged:
        events_at[(vkey(r["venue"]), r["date"])].append(r)
    off = set()
    for r in merged:
        t = r.get("hh") and HH.find(r["venue"], hh_table)
        if t and "special event" in t.get("days", "") and any(o is not r and not o.get("hh") and o["score"] >= 4
                                                                 for o in events_at[(vkey(r["venue"]), r["date"])]):
            off.add(id(r))  # Paco's Ranch: "does not apply on holidays or special events", and the posada is one
    merged = [r for r in merged if id(r) not in off]
    drops["happy hour: off for the bar's special event that night"] += len(off)
    # The rules that must hold on the finished rows, after every merge (round-8 review): drag is five wherever it plays,
    # a cabaret show without drag in its billing is "Cabaret & tributes", men-only nights say so, and a venue's own page
    # is the first source shown when it supplied the time.
    for r in merged:
        m = venue_match(r["venue"], idx)
        txt = r["title"] + " " + (r.get("description") or "")
        if is_drag(txt, m) or r["score_reason"].startswith("A drag show"):
            if r["category"] not in ("women", "trans", "bear", "charity", "games"):
                r["category"] = "drag"
            if r["score"] < 5 or not r["score_reason"].startswith(("A drag show", "The event itself")):
                r["score"], r["score_reason"] = 5, "A drag show. Drag gets five seahorses wherever it plays."
        elif r["category"] == "drag":
            r["category"] = "party" if GOGO.search(r["title"]) else "cabaret"
        em = event_match(r["title"], eidx)
        mo = men_only_places()
        open_to_all = re.search(r"everyone welcome|all welcome|open to (?:everyone|all)|todos bienvenidos", txt, re.I)
        if (MEN_ONLY_TEXT.search(txt) or any(u.rstrip("/") + "/" in MEN_ONLY_PAGES for u in r["sources"])
                or not open_to_all and ((m and vkey(m["name"]) in mo) or (em and vkey(em["name"]) in mo) or vkey(r["venue"]) in mo)):
            r["men_only"] = True
        for drx, by_day, shut in OPEN_DOORS:
            st0 = r.get("start_time") or ""
            if r.get("men_only") and drx.search(r.get("venue") or "") and "12:00" <= st0 < by_day.get(dt.date.fromisoformat(r["date"]).weekday(), shut):
                r["men_only"] = False
        for vrx, trx in MEN_ONLY_EXCEPT:
            if r.get("men_only") and vrx.search(r.get("venue") or "") and trx.search(r.get("title") or ""):
                r["men_only"] = False
        if not r.get("start_time") and em:  # the listing has no time but the directory card for the same event does
            mt = re.search(WEEKDAYS_PL[dt.date.fromisoformat(r["date"]).weekday()] + r"[^;.]*?\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\b",
                           (master_by_name().get(em["name"]) or {}).get("when") or "", re.I)
            if mt:
                r["start_time"] = f"{int(mt.group(1)) % 12 + (12 if mt.group(3).lower() == 'p' else 0):02d}:{mt.group(2) or '00'}"
                r["time_label"] = label(r["start_time"])
        for vrx, trx, t, own in OWN_TIME:
            if vrx.search((r.get("venue") or "") + " " + r["title"]) and trx.search(r["title"]):
                r["sources"] = [own] + [u for u in r["sources"] if u != own]
                r["url"] = own
        # VGCC's own site: "Morelos #101 Local 7 Centro" (read 2026-12-11); listings still carry the old suite, 3B
        r["address"] = re.sub(r"(?i)Morelos\s*#?\s*101\s*[-,]?\s*Local 3B", "Morelos 101, Local 7", r.get("address") or "")
        r["title"], note = clean_title(r["title"], r["venue"])
        if note and not re.search(r"(?i)men only", note):
            r["note"] = note[0].upper() + note[1:]
        r["description"] = mend_cut(r.get("description") or "")
        for trx, vrx, extra in ROW_NOTES:
            if trx.search(r["title"]) and vrx.search(r.get("venue") or "") and extra not in (r.get("note") or ""):
                r["note"] = (r["note"] + "; " if r.get("note") else "") + extra
        if not r["start_time"] and not re.search(r"all day", r.get("time_label") or "", re.I):
            r["time_note"] = "Time not posted on its listing"
        if re.search(r"\d\.\d\d", r.get("price") or ""):  # Eventbrite's fee-inclusive cents read as false precision
            r["price"] = "about " + re.sub(r"\$([\d,]+)\.(\d\d)", lambda m: "$" + format(round(float(m.group(1).replace(",", "") + "." + m.group(2))), ","), r["price"])
            if any("eventbrite" in u for u in r["sources"]) and "fee" not in r["price"]:
                r["price"] += " with fees"
    # event of the week flag
    for r in merged:
        r["pick"] = False  # build_site.py marks the event of the week from data/picks/<monday>.json
        r["id"] = re.sub(r"[^a-z0-9]+", "-", fold(f"{r['date']} {r.pop('_t0', r['start_time']) or ''} {r['venue']} "
                                                  f"{r.pop('_title0', r['title'])}")).strip("-")[:90]
    seen = collections.Counter(r["id"] for r in merged)
    for r in merged:
        if seen[r["id"]] > 1:
            r["id"] += "-" + str(zlib.crc32(r["url"].encode()) % 997)   # the same on every run: hash() isn't, and a saved event is kept by its id
    merged.sort(key=lambda r: (r["date"], r["start_time"] or "99", -r["score"], r["title"]))
    # What we learned after the listing was written (sold out, moved, cancelled), so a rebuild cannot undo it (2026-12-24).
    npath = os.path.join(BASE, "data", "event_notes.json")
    for n in (json.load(open(npath, encoding="utf-8")) if os.path.exists(npath) else []):
        if n.get("drop"):  # canceled: the listing sites can keep showing it for weeks (2026-12-28, Sherry Vine)
            # with a "title" only that row goes: one Instagram guide feeds dozens of rows (2026-12-31)
            merged = [r for r in merged if not (n["date"] in (r["date"], WK.calendar_day(r)) and n["url"] in [r["url"], *r["sources"]] and n.get("title", "") in r["title"])]
            continue
        for r in merged:
            # "title" is part of its name, for a venue whose whole calendar is one address (Playroom, 2026-12-30)
            if r["url"] == n["url"] and n["date"] in (r["date"], WK.calendar_day(r)) and n.get("title", "") in r["title"]:
                r.update(n["set"])
    import runs as RUNS                            # a show its own theatre isn't staging that night, whatever another site says (2026-12-30)
    R = RUNS.Runs()
    off = [(r, R.off(r["title"], r["venue"], r["date"])) for r in merged]
    for r, ds in off:
        if ds:
            drops["not on its theatre's own calendar that night"] += 1
            print("NOT ON", r["date"], r["title"], "|", r["venue"], "| real dates:", ", ".join(ds[:6]))
    merged = [r for r, ds in off if not ds]
    n_before = len(merged)
    merged = BL.keep(merged)                       # blocked venues never reach the week (data/blocklist.json)
    if n_before != len(merged):
        print("blocklist dropped", n_before - len(merged), "event(s)")
    json.dump(merged, open(MERGED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    promo = sum(v for k, v in drops.items() if "promo" in k or "non-queer" in k or "no queer basis" in k)
    json.dump({"raw": sum(len(v) for v in lanes.values()), "kept": len(merged), "promo_or_not_queer": promo,
               "merged_duplicates": sum(v for k, v in drops.items() if k.startswith("merged duplicate")),
               "hh_incomplete": sum(v for k, v in drops.items() if k.startswith("happy hour:")),  # both kinds, so the card adds up "lanes": {k: len(v) for k, v in lanes.items()},
               "drops": dict(drops)}, open(os.path.join(BASE, "data", "week_stats.json") if "PV_MERGED_OUT" not in os.environ else os.devnull, "w", encoding="utf-8"), indent=1)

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
