"""One line per event: what it is and why you'd go, in English and Spanish (2026-12-11).

The owner, looking at the week list: "You don't think we should have one-liners or a couple sentences about each event that
explain what it is, are super sassy, and explain why you should go to it?" A row used to carry only a title and a venue,
and a title like "Sundays Fundays" tells a newcomer nothing.

Rules every line has to pass (a line that fails twice is dropped, never shipped):
  - only facts the listing or the venue's directory entry states. Every number in the line must appear in that source,
    so a price, a time, a year or a count can't be invented. Names and themes are held to the same rule in the prompt.
  - 40 to 125 characters in English, 40 to 140 in Spanish, the same numbers in both
  - no em or en dashes, none of the filler words in BANNED
  - La Catrina Cantina is never called a gay bar (its own hard rule: a live music bar, Mexican cantina and cabaret)
  - services (testing, counseling, legal help, donation drives) get a warm, plain line, no jokes

Cache: data/lines.json, keyed by title (dates stripped) + venue. A cached line is re-checked against this week's source
on every build, so if a price changes the old line is rewritten, not repeated. Run alone: python lines.py [--force]

2026-12-30: a line is written from the whole text of the show's own page (own_page.py), not from the calendar's two lines, and
a second reader has to find support on that page for every claim in it. A line written before that is replaced once. A sentence
a person wrote after reading the page goes in data/hand_lines.json: it comes first as long as it passes the same rules, and its
"short" is what the week's five say about that show.
"""
import concurrent.futures as cf
import hashlib
import json
import os
import re
import sys
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "data", "lines.json")

# One price format site-wide (round-6 review): MX$ for pesos, US$ for dollars, and fee-inclusive
# Eventbrite decimals stay in the labeled price tag, never in the line.
N = r"\d[\d,]*"
D = N + r"(?:\.\d\d)?"
FEE = re.compile(r"(?:,\s*|\s+|^)(?:for |por |de |desde |at |a )?\$?" + N + r"\.\d\d(?:\s*(?:to|a|-)\s*\$?" + N + r"\.\d\d)?\s*(?:USD|MXN)\b", re.I)
RANGE_MX = re.compile(r"\$?(" + D + r")\s*(to|a|-)\s*\$?(" + D + r")\s*(?:MXN|pesos)\b", re.I)
ONE_MX = re.compile(r"(?<![\w$.,])\$?(" + D + r")\s*(?:MXN|pesos)\b", re.I)
RANGE_US = re.compile(r"\$?(" + D + r")\s*(to|a|-)\s*\$?(" + D + r")\s*USD\b")
ONE_US = re.compile(r"(?<![\w$.,])\$?(" + D + r")\s*USD\b")
def price_norm(s, fee=False, default=None):
    """One price form: MX$ for pesos, US$ for dollars. Text with no price comes back untouched.
    fee=True drops fee-inclusive cents (event lines only; the labeled price tag keeps them).
    A bare $ takes the currency its own string names; with none named it takes `default` (or stays)."""
    if not s or not re.search(r"\d\s*(?:MXN|USD|pesos)\b|\$\d", s, re.I):
        return s
    usd = bool(re.search(r"\bUSD\b|\bdollars?\b|\bDlls\b", s, re.I)); mxn = bool(re.search(r"\bMXN\b|\bpesos\b", s, re.I))
    bare = "US$" if usd and not mxn else "MX$" if mxn and not usd else None if (usd or mxn) else {"US": "US$", "MX": "MX$"}.get(default)
    t = FEE.sub("", s) if fee else s
    cut = t != s
    t = RANGE_MX.sub(lambda m: f"MX${m[1]}{'-' if m[2] == '-' else ' ' + m[2] + ' '}MX${m[3]}", t)
    t = ONE_MX.sub(lambda m: f"MX${m[1]}", t)
    t = RANGE_US.sub(lambda m: f"US${m[1]}{'-' if m[2] == '-' else ' ' + m[2] + ' '}US${m[3]}", t)
    t = ONE_US.sub(lambda m: f"US${m[1]}", t)
    if bare:
        t = re.sub(r"(?<![A-Za-z$])\$(?=\d)", bare, t)
    if cut:  # tidy only where a fee clause came out
        t = re.sub(r"\s+([.,])", r"\1", t); t = re.sub(r",\s*\.", ".", t); t = re.sub(r"^[.,]\s*", "", t).strip()
    return t

sys.path.insert(0, BASE)

BANNED = re.compile(r"\b(vibes?|vibrant|unforgettable|don'?t miss|must[- ]see|elevate[sd]?|immerse|nestled|hidden gem|"
                    r"tapestry|journey|delight(ful)?|whether you'?re|look no further|get ready|ultimate|experience|"
                    r"embark|curated|seamless|bustling|indulge|treat yourself|gem|magic(al)?|unique)\b", re.I)
BANNED_ES = re.compile(r"\b(experiencia|vibra|inolvidable|imperdible|no te lo pierdas|único|única|mágic[oa]|"
                       r"sumérgete|joya)\b", re.I)
# A line is kept for months, so words that lean on the calendar go wrong by themselves: "opened this April", written in December,
# means the April to come once it is January (2026-12-31).
AGES = re.compile(r"\b(?:this|last|next) (?:january|february|march|april|may|june|july|august|september|october|november|december|spring|summer|fall|autumn|"
                  r"winter|year|month|week|weekend)\b|\b(?:tomorrow|yesterday)\b", re.I)
AGES_ES = re.compile(r"\b(?:este|esta|próxim[oa]) (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|primavera|verano|otoño|"
                     r"invierno|año|mes|semana|fin de semana)\b|\b(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|año|mes) pasado\b|\bayer\b", re.I)
RESEARCH = re.compile(r"\b(check (with|their|the|its|instagram|facebook)|confirm (with|first)|no (start )?time (posted|listed)|"
                      r"no cover mentioned|just show up|listings? (say|show)|one listing|per (the )?organizers|schedule confirmed)\b", re.I)
RESEARCH_ES = re.compile(r"\b(confirma con|horario confirmado|checa|revisa su|pregunta en el bar|sin hora publicada|sin cover mencionado)\b", re.I)
DASH = re.compile(r"[—–]")
DIG = re.compile(r"\d+")
# a deal written the Mexican way ("2x1", "3x2") is the same fact as "BOGO" or "two-for-one" in English, so its digits
# are not compared (round 10: the Opal line said "BOGO drinks until 9" and "2x1 hasta las 9")
DEAL_NUM = re.compile(r"\b\d\s*(?:x|por|for|-for-)\s*\d\b", re.I)
def nums(s):
    return sorted(DIG.findall(DEAL_NUM.sub(" ", s or "")))
# number words get the same rule as digits (2026-12-11: "Fourth season of chaos" for a bingo whose listing said only
# "4-6pm"). "one"/"uno" are left out: "one voice", "en un solo bocado" are idioms, not counts.
_NUMW = {2: "two second segund[oa] dos", 3: "three third tercer[oa]? tres", 4: "four fourth cuart[oa] cuatro",
         5: "five fifth quint[oa] cinco", 6: "six sixth sext[oa] seis", 7: "seven seventh s[eé]ptim[oa] siete",
         8: "eight eighth octav[oa] ocho", 9: "nine ninth noven[oa] nueve", 10: "ten tenth d[eé]cim[oa] diez",
         12: "twelve doce", 20: "twenty veinte", 30: "thirty treinta", 40: "forty cuarenta", 50: "fifty cincuenta",
         100: "hundred cien"}
_NUMRE = {n: re.compile(r"\b(" + "|".join(w.split()) + r")\b", re.I) for n, w in
          ((n, " ".join(v.split())) for n, v in _NUMW.items())}


_ORD = {2: r"second|segund[oa]|2nd|2[ºª°o]", 3: r"third|tercer[oa]?|3rd|3[ºª°o]", 4: r"fourth|cuart[oa]|4th|4[ºª°o]",
        5: r"fifth|quint[oa]|5th|5[ºª°o]", 6: r"sixth|sext[oa]|6th|6[ºª°o]", 7: r"seventh|s[eé]ptim[oa]|7th|7[ºª°o]",
        8: r"eighth|octav[oa]|8th|8[ºª°o]", 9: r"ninth|noven[oa]|9th|9[ºª°o]", 10: r"tenth|d[eé]cim[oa]|10th|10[ºª°o]"}
_ORDRE = {n: re.compile(r"(?<![\w])(" + v + r")(?![\w])", re.I) for n, v in _ORD.items()}


def ordinals(s):
    """A "fourth season" needs a fourth (or a 4th) in the source; a 4 in "4-6pm" doesn't count."""
    return {n for n, rx in _ORDRE.items() if rx.search(s or "")}


_PRICE_RX = re.compile(r"(?:mx\$|\$)\s?(\d+)|(\d+)\s*(?:pesos|mxn|usd)\b", re.I)


def _prices(s):
    return [a or b for a, b in _PRICE_RX.findall(s or "")]


def number_words(s):
    return {n for n, rx in _NUMRE.items() if rx.search(s or "")}

SYSTEM = """You write the one-line blurb under each event on PV Gays, the weekly queer events guide for Puerto Vallarta.
Readers are gay men, lesbians, trans and queer locals and visitors deciding where to go tonight. Many are a bit shy.

Voice: sassy, warm, funny, specific. A friend who has been everywhere telling you why this one is worth getting dressed
for. Think a drag mother's wit with a big heart. Lead with the single most concrete thing in the listing (the act, the
drink deal, the pool, the dress code, the view, the crowd it names), then one witty turn about why to go.

Hard rules:
0. If the item has own_page, that is the show's own page. Before writing, find the ONE fact in it that would make a local who
   sees this title every season sit up: a title won, what is new this time, who else is on stage, an odd instrument, a story
   they tell, a dog in the cast, how many shows get squeezed into one night. Lead with that. The page is an advert: take its
   facts and leave its adjectives. Don't spend the line on the time or the price, the row already shows both.
1. Use ONLY facts in the item (title, venue, when, price, description, own_page, about_venue). Never invent a performer, a price, a
   drink special, a time, a theme, a dress code, a crowd, a view or a history the item doesn't state. Never add a number
   that isn't in the item. If the listing is thin, be witty about what the thing plainly is, not about details you lack.
1b. The line is kept for months: never "this April", "last year", "next month", "this week", "tomorrow". Leave the date out.
2. One sentence, sometimes two short ones. English 40 to 125 characters. Spanish 40 to 140 characters.
3. No em dashes or en dashes. No hashtags, no emoji, no exclamation pile-ups (one "!" at most), no pet names
   (honey, darling, sugar), no "don't miss", "vibes", "experience", "unforgettable", "elevate", "immerse", "hidden gem",
   "whether you're", "ultimate", "unique", "magic".
4. Don't repeat the title word for word, and don't start with the venue's name.
5. Services (health testing, counseling, nutrition, legal help, support groups, donation drives, church services):
   warm and plain, say what you get and that it's free if the item says so. No jokes about them.
5b. If the item has happy_hour_checked, that is the verified window and special. Any price or time you mention must come
   from it, never from the description (descriptions mix in regular menu prices).
6. Don't tell people to bring, book, reserve, wear or RSVP anything, or to arrive at a set time, unless the item says so.
7. La Catrina Cantina is a live music bar, Mexican cantina and cabaret, LGBT+ friendly, everyone welcome. Never call it
   a gay bar.
8. Spanish: natural Mexican Spanish with the same wit (tú, not usted), not a word-for-word translation. Keep event and
   venue names as written. Same numbers as the English line.

Answer as JSON: {"lines": [{"i": <the item's i>, "en": "...", "es": "..."}]} with one entry per item, in order."""


CHECK = """You are a strict fact checker for an events guide. Each item has a SOURCE (everything we know about the event) and a LINE
in English and Spanish that someone wrote from it. A wrong fact embarrasses us in front of the venue, a joke does not.

Report a claim only when it is a FACT the source does not state or that it contradicts: who performs, what they won or did, what
they did before, how long since they last did it, how many, where, which street, a price, a quote and who said it, what is on
stage, who leads the band, what is new. Read quotes word by word: a joke somebody made is often written down backwards. Opinions,
jokes, invitations and general remarks ("no flight to New York needed", "pick something dangerous") are fine. The usual meaning
of the title is fine. If the Spanish says something different from the English, report it.

Answer as JSON: {"checks": [{"i": <item>, "wrong": "<the exact words that have no support, or empty when all is well>"}]}, one entry per
item, in order."""


def _fold(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def key(e):
    t = re.sub(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(st|nd|rd|th)?\b", " ", _fold(e["title"]))
    t = re.sub(r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b|\b20\d\d\b", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    # the start time is part of the key: one meeting at 8am and 7pm gets two lines, so neither names the wrong hour
    return f"{t}|{re.sub(r'[^a-z0-9]+', ' ', _fold(e.get('venue'))).strip()}|{e.get('start_time') or ''}"


def _hand():
    try:
        return json.load(open(os.path.join(BASE, "data", "hand_lines.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return []


def by_hand(e, rows=None):
    """The sentence a person wrote for this show after reading its own page (data/hand_lines.json), or None. "date" or "time" on
    a row keeps it to that night; "facts" is what the page said, so the same checks can read it; "name" is a shorter title for the
    cards; "short" and "short_es" (62 characters) are what the week's five say."""
    mine = lambda x: key(dict(x, start_time="")).rstrip("|")
    return next((h for h in (_hand() if rows is None else rows) if mine(h) == mine(e) and h.get("date") in (None, e.get("date"))
                 and h.get("time") in (None, e.get("start_time"))), None)


def keys(e):
    """Where this event's line may be saved, most specific first. A happy hour that ends at 7pm on Mondays and 9pm on other
    days needs two lines; under one key each build wrote one over the other and six rows lost theirs (2026-12-24)."""
    return ([key(e) + "|" + e["hh"]["window"]] if e.get("hh") else []) + [key(e)]


HAND = _hand()


def saved(e, cache, about, current=False):
    """The first saved line for this event that still passes every rule, a person's before the model's. `current` skips one
    written before we read this event's own page."""
    h = by_hand(e, HAND)
    if h:
        bad = problems(e, h.get("en"), h.get("es"), source_text(e, about) + " " + (h.get("facts") or ""))
        if not bad:
            return h
        print("lines: the sentence written for %r no longer fits (%s)" % (e["title"], "; ".join(bad)), file=sys.stderr)
    for k in keys(e):
        c = cache.get(k)
        if c and not problems(e, c.get("en"), c.get("es"), source_text(e, about)):
            if current and e.get("own_page") and not c.get("own"):
                continue
            return c


def source_text(e, about):
    return " ".join(str(x) for x in (e["title"], e.get("venue"), e.get("time_label"), e.get("price"), e.get("description"), e.get("own_page"),
                                    about.get(e.get("venue", ""), ""), e.get("date", "")[8:10]) if x)


def problems(e, en, es, src):
    bad = []
    for lang, s, lo, hi in (("en", en, 40, 125), ("es", es, 40, 140)):
        if not s or not isinstance(s, str):
            bad.append(f"{lang} empty")
            continue
        if not lo <= len(s) <= hi:
            bad.append(f"{lang} length {len(s)}")
        if DASH.search(s):
            bad.append(f"{lang} dash")
        hh_txt = f'{e["hh"]["window"]} {e["hh"]["deal"]}' if e.get("hh") else ""
        extra = set(DIG.findall(s)) - set(DIG.findall(src + " " + hh_txt))
        if hh_txt:  # a happy hour's PRICES come from its checked special, never the listing's regular menu prices
            extra |= {x + "(price not in the checked special)" for x in set(_prices(s)) - set(_prices(hh_txt) + DIG.findall(e["hh"]["deal"]))}
        srcn = {int(x) for x in DIG.findall(src + " " + hh_txt)} | number_words(src + " " + hh_txt)
        extra |= {str(n) + "(word)" for n in number_words(s) - srcn}
        extra |= {str(n) + "(ordinal)" for n in ordinals(s) - ordinals(src)}
        if extra:
            bad.append(f"{lang} numbers not in the listing: {sorted(extra)}")
        if "catrina" in _fold(e.get("venue") + " " + e["title"]) and re.search(r"gay bar|bar gay", s, re.I):
            bad.append(f"{lang} calls La Catrina a gay bar")
        if s.count("!") > 1 or "#" in s:
            bad.append(f"{lang} punctuation")
    if en and BANNED.search(en):
        bad.append(f"en filler: {BANNED.search(en).group(0)}")
    # a line describes the night; it never tells the reader to go check something (round-6 review, 2026-12-11:
    # "Check with the bar", "check Instagram", "no cover mentioned, just show up")
    if en and RESEARCH.search(en):
        bad.append(f"en research note: {RESEARCH.search(en).group(0)}")
    if es and isinstance(es, str) and RESEARCH_ES.search(es):
        bad.append(f"es research note: {RESEARCH_ES.search(es).group(0)}")
    if es and isinstance(es, str) and BANNED_ES.search(es):
        bad.append(f"es filler: {BANNED_ES.search(es).group(0)}")
    if en and AGES.search(en):
        bad.append(f"en goes stale: {AGES.search(en).group(0)}")
    if es and isinstance(es, str) and AGES_ES.search(es):
        bad.append(f"es goes stale: {AGES_ES.search(es).group(0)}")
    if en and es and isinstance(es, str) and nums(en) != nums(es):
        bad.append("en and es numbers differ")
    # an instruction the listing doesn't give is an invented fact ("Bring your paddle" for a pickleball night that never said so)
    for verb in re.findall(r"\b(bring|book|reserve|wear|rsvp|arrive)\b", en or "", re.I):
        if not re.search(r"\b" + verb[:4], src, re.I):
            bad.append(f"en instruction not in the listing: {verb}")
    if en and _fold(en).startswith(_fold(e.get("venue") or "~")[:12]):
        bad.append("starts with the venue")
    return bad


NAME = re.compile(r"(?<![.!?:\"“] )(?<!^)(?<![\w'’])([A-ZÁÉÍÓÚÑ][^\W\d_]{3,})")
KNOWN = set("""monday tuesday wednesday thursday friday saturday sunday lunes martes miercoles jueves viernes sabado domingo january february
march april may june july august september october november december puerto vallarta zona romantica mexican mexico spanish english
latin broadway""".split())


def strangers(en, src):
    """Names in a new line that its source never mentions (2026-12-30): with a whole page to write from, a wrong name is the
    easiest thing to invent and the worst thing to print."""
    src = _fold(src)
    out = [w for w in NAME.findall(en or "") if _fold(w) not in KNOWN and _fold(w).rstrip("s") not in src]
    return ["en names not in the listing: %s" % sorted(set(out))] if out else []


def _about():
    """What the directory says about each venue, so a thin listing still has a fact or two to stand on."""
    try:
        D = json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8"))
    except OSError:
        return {}
    out = {}
    for d in D:
        txt = (d.get("description") or "")[:260]
        for n in {d.get("name"), d.get("venue_label")} - {None, ""}:
            out[n] = txt
    return out


def _creds(name):
    import es as ES
    return ES._creds(name)


def attach(week, force=False, workers=8, batch=16, log=print):
    """Set e["line"] and e["line_es"] on every week event that can get a good one. Returns a one-line report."""
    try:
        cache = json.load(open(CACHE, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    about = _about()
    todo, kept = [], 0
    for e in week:
        c = None if force else saved(e, cache, about, current=True)
        if c:
            e["line"], e["line_es"] = (price_norm(c[k], True, "US" if "USD" in str(e.get("price") or "") else "MX") for k in ("en", "es"))
            kept += 1
        else:
            todo.append(e)
    seen, uniq = set(), []
    for e in todo:  # the same weekly night on seven dates is written once
        if keys(e)[0] not in seen:
            seen.add(keys(e)[0])
            uniq.append(e)
    wrote = dropped = 0
    reasons = {}
    if uniq:
        api, base = _creds("WORKER_API_KEY"), _creds("WORKER_BASE_URL") or "https://api.deepseek.com"
        model = _creds("WORKER_MODEL") or "deepseek-chat"
        if not api:
            log("lines: no WORKER_API_KEY, %d events keep no line" % len(uniq))
        else:
            from openai import OpenAI
            client = OpenAI(api_key=api, base_url=base, timeout=150)

            def item(i, e):
                return {"i": i, "title": e["title"], "venue": e.get("venue"), "when": e.get("time_label"),
                        "price": e.get("price") or "", "category": e.get("category"), "service": bool(e.get("service")),
                        "description": (e.get("description") or "")[:600], "about_venue": about.get(e.get("venue", ""), ""),
                        **({"own_page": e["own_page"]} if e.get("own_page") else {}),
                        **({"happy_hour_checked": f'{e["hh"]["window"]}: {e["hh"]["deal"]}'} if e.get("hh") else {})}

            def call(chunk, note=""):
                body = json.dumps({"items": [item(i, e) for i, e in chunk]}, ensure_ascii=False)
                r = client.chat.completions.create(model=model, temperature=0.7, response_format={"type": "json_object"},
                                                   messages=[{"role": "system", "content": SYSTEM + note},
                                                             {"role": "user", "content": body}])
                got = {x.get("i"): x for x in json.loads(r.choices[0].message.content).get("lines", []) if isinstance(x, dict)}
                return [(i, e, got.get(i, {})) for i, e in chunk]

            def unsupported(rows):
                """{i: the words a second reader found no support for} among new lines written from a whole page (2026-12-30: the
                first batch said two singers were back "after years apart" and put a theater on the wrong street)."""
                rows = [r for r in rows if r[1].get("own_page") and r[2].get("en")]
                found = {}

                def ask(chunk):
                    body = json.dumps({"items": [{"i": i, "SOURCE": source_text(e, about), "LINE": x["en"], "LINE_ES": x["es"]} for i, e, x in chunk]}, ensure_ascii=False)
                    r = client.chat.completions.create(model=model, temperature=0, response_format={"type": "json_object"},
                                                       messages=[{"role": "system", "content": CHECK}, {"role": "user", "content": body}])
                    return {c.get("i"): str(c.get("wrong") or "").strip() for c in json.loads(r.choices[0].message.content).get("checks", []) if isinstance(c, dict)}
                with cf.ThreadPoolExecutor(workers) as ex:
                    for chunk, fut in [(c, ex.submit(ask, c)) for c in (rows[n:n + 6] for n in range(0, len(rows), 6))]:
                        try:
                            said = fut.result()
                        except Exception as err:
                            log("lines: fact check failed (%s)" % str(err)[:120])
                            said = {}
                        for i, _, _ in chunk:  # a line nobody checked is not used
                            if said.get(i, "not checked"):
                                found[i] = said.get(i, "not checked")
                return found

            idx = list(enumerate(uniq))
            chunks = [idx[n:n + batch] for n in range(0, len(idx), batch)]
            results = []
            with cf.ThreadPoolExecutor(workers) as ex:
                for fut in cf.as_completed([ex.submit(call, c) for c in chunks]):
                    try:
                        results += fut.result()
                    except Exception as err:  # a failed batch just leaves those rows without a line this week
                        log("lines: batch failed (%s)" % str(err)[:120])
            retry, doubts = [], unsupported(results)
            for i, e, x in results:
                src = source_text(e, about)
                p = problems(e, x.get("en"), x.get("es"), src) + strangers(x.get("en"), src) + (["en not on the page: " + doubts[i]] if i in doubts else [])
                if p:
                    retry.append((i, e, p))
                else:
                    cache[keys(e)[0]] = {"en": x["en"].strip(), "es": x["es"].strip(), "src": hashlib.md5(src.encode()).hexdigest()[:10], **({"own": 1} if e.get("own_page") else {})}
                    wrote += 1
            if retry:
                note = ("\n\nSome of your last lines broke a rule (a number not in the listing, the wrong length, a banned "
                        "word, a dash, a claim the page doesn't make). Write them again and check every rule. Not supported last time: "
                        + "; ".join('item %d: "%s"' % (i, doubts[i][:120]) for i, _, _ in retry if i in doubts))
                fixes = [(i, e) for i, e, _ in retry]
                again = []
                with cf.ThreadPoolExecutor(workers) as ex:
                    for fut in cf.as_completed([ex.submit(call, fixes[n:n + batch], note) for n in range(0, len(fixes), batch)]):
                        try:
                            again += fut.result()
                        except Exception as err:
                            log("lines: retry batch failed (%s)" % str(err)[:120])
                doubts = unsupported(again)
                for i, e, x in again:
                    src = source_text(e, about)
                    p = problems(e, x.get("en"), x.get("es"), src) + strangers(x.get("en"), src) + (["en not on the page: " + doubts[i]] if i in doubts else [])
                    if p:
                        dropped += 1
                        for r_ in p:
                            reasons[r_.split(":")[0]] = reasons.get(r_.split(":")[0], 0) + 1
                    else:
                        cache[keys(e)[0]] = {"en": x["en"].strip(), "es": x["es"].strip(), "src": hashlib.md5(src.encode()).hexdigest()[:10], **({"own": 1} if e.get("own_page") else {})}
                        wrote += 1
            json.dump(dict(sorted(cache.items())), open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    for e in week:
        if "line" not in e:
            c = saved(e, cache, about)
            if c:
                e["line"], e["line_es"] = (price_norm(c[k], True, "US" if "USD" in str(e.get("price") or "") else "MX") for k in ("en", "es"))
    mine = {e["line"]: e["line_es"] for e in week if e.get("line") and by_hand(e, HAND)}
    if mine:  # a pick's sentence on the Spanish cards is the one written with it, not a translation of the English
        import es as ES
        ES.remember(mine)
    have = sum(1 for e in week if e.get("line"))
    return f"lines {have}/{len(week)} (cached {kept}, new {wrote}, dropped {dropped}{' ' + json.dumps(reasons) if reasons else ''})"


if __name__ == "__main__":
    W = json.load(open(os.path.join(BASE, "data", "week_events.json"), encoding="utf-8"))
    print(attach(W, force="--force" in sys.argv))
