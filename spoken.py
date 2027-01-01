"""Which language a night needs (2027-01-01).

The owner: "Some places ... mostly have English speaking events and we're posting those on the Spanish page. Do you think we should have
separate ones or are you not able to determine which ones are English and which ones are Spanish?" Of a week's 450 events six say it. Who is
on stage and what they do there settles most of the rest: a comedian from Chicago tells her jokes in English, and nobody has to talk at a pool
party. So two readers who never see each other's answer say who could follow the night, and only what both say counts as known. What a person
found out and wrote into data/spoken_hand.json comes first.

  of(event)["lang"]
    en    somebody who speaks only Spanish would miss the point: stand-up, a quiz, stories between the songs, a play, a talk
    es    the other way round
    both  it runs in both languages
    none  nothing to follow: a DJ, dancing, a pool, a market, a boat, an art walk. A concert counts as this, because a song can be enjoyed in
          any language; "songs" says which language they are in
    ?     the two readers disagree or can't tell. It stands behind everything known, and is never printed as a fact

The rule the owner said yes to the same day: the Spanish side leads with what is in Spanish or needs no language. A show in English only gets in
when it is really special, and then it says "en ingl\u00e9s". The English side works the same way, the other way round.

Cache: data/spoken.json, by show and venue, read again after 60 days. python spoken.py (this week) | --list | --selftest
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
DAYS, BATCH, WORKERS = 60, 12, 8
LABEL = {"es": ("en", "en ingl\u00e9s"), "en": ("es", "in Spanish")}  # for readers of this language: (the language they may not speak, how it is said)

READER = """You help a queer events guide for Puerto Vallarta, Mexico, that is published once in English and once in Spanish. Two people are thinking of
going out. ANA speaks only Spanish. BEN speaks only English. For each event say whether each of them could follow it and have a good time.

For each event give:
- "stage": the language spoken on stage or by the host: "en", "es", "both", "none" (nobody needs to talk: a DJ, dancers, a market, a pool, a boat ride,
  a gallery walk), or "?" when you can't tell.
- "songs": when it is about live singing, the language most of the songs are in: "en", "es", "mixed", "none" (instrumental), "?". Otherwise "".
- "ana": "yes" = she follows it, or there is nothing to follow. "songs" = a concert, tribute, piano bar or dance show she can enjoy although the songs
  are in English. "no" = she would miss the point, because it is talk she doesn't understand: stand-up, a show built on jokes and stories, a quiz or
  game show, a play, a talk, a workshop. "?" = you can't tell.
- "ben": the same for him, the other way round.
- "quote": the listing's own words that say which language it is in, copied exactly, or "".
- "why": at most 15 words.

What helps:
- The Palm Cabaret, Act2PV, Coco Cabaret and Nacho Daddy sell their shows on English websites, mostly to American and Canadian visitors and residents.
  Their comedians, drag stars and storytellers talk English on stage, unless the act is Mexican and sings or jokes in Spanish.
- A listing written in English proves nothing by itself: most listings in this town are, also for Mexican nights. A listing written only in Spanish is a
  good sign that the night is in Spanish.
- A drag night of lip-sync and dancing needs no language. A drag comedian's own show does.
- A class that teaches Spanish is for people who don't speak it: ana "no", ben "yes".
- Use what you know about the performers. Never guess: "?" is a good answer.

Answer with JSON only: {"rows": [{"i": 0, "stage": "en", "songs": "", "ana": "no", "ben": "yes", "quote": "", "why": "..."}]}, one per event, in order."""


def _load(name, root=HERE):
    try:
        return json.load(open(os.path.join(root, "data", name), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def key(title, venue) -> str:
    """One show at one place, whatever date or dash the listing puts into its name."""
    import lines as LN
    return LN.key({"title": title or "", "venue": venue or "", "start_time": ""}).rstrip("|")


def verdict(x) -> str:
    """What one reader's answer means: en, es, both, none or ?."""
    a, b = x.get("ana"), x.get("ben")
    if a == "no" and b in ("yes", "songs"):
        return "en"
    if b == "no" and a in ("yes", "songs"):
        return "es"
    if a in ("yes", "songs") and b in ("yes", "songs"):
        return "both" if x.get("stage") == "both" else "none"
    return "?"


def songs(rows) -> str:
    """The language of the songs when both readers name the same one. One of them alone also named the DJ's records at a dance party."""
    said = [r.get("songs") for r in rows]
    return said[0] if len(said) == 2 and said[0] == said[1] and said[0] not in (None, "", "?") else ""


def agreed(c) -> dict:
    """Both readers' answers as one. "both" and "none" are the same answer to the question who can go."""
    if c.get("lang"):   # a person's
        return dict(lang=c["lang"], songs=c.get("songs") or "", why=c.get("why") or "", by="hand", lean=c["lang"], stage=c.get("stage") or c["lang"])
    rows = [c[k] for k in ("first", "second") if c.get(k)]
    v = [verdict(r) for r in rows]
    said = next((r for r in rows if r.get("quote")), None)
    lean = next((x for x in v if x in ("en", "es")), next((x for x in v if x != "?"), "?"))
    if len(v) == 2 and (v[0] == v[1] or set(v) == {"both", "none"}):
        lang = "both" if set(v) == {"both"} else "none" if "none" in v else v[0]
    elif said is not None and verdict(said) in ("en", "es", "both") and all(x in (verdict(said), "?") for x in v):
        lang = verdict(said)   # the listing itself says it, and nobody reads it otherwise
    else:
        lang = "?"
    if lang == lean == "?" and len(rows) == 2 and all(r.get("songs") for r in rows):
        lean = "none"   # a concert whose songs nobody could place: a song can be enjoyed in any language
    return dict(lang=lang, songs=songs(rows), why=" / ".join(dict.fromkeys(r.get("why") or "" for r in rows)), by="page" if said else "readers" if len(v) == 2 else "one reader", lean=lean,
                stage=rows[0]["stage"] if rows and len({r.get("stage") for r in rows}) == 1 else "?")


KARAOKE = re.compile(r"(?i)karaok|karaog")
NOBODY = dict(lang="?", songs="", why="nobody has read it yet", by="", lean="?", stage="?")
_MEM = {}


def _book(root):
    """Both files as one, read again when either changes."""
    at = tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in (os.path.join(root, "data", n) for n in ("spoken_hand.json", "spoken.json")))
    if _MEM.get(root, (None,))[0] != at:
        hand = [dict(x, rx=re.compile(x["show"], re.I)) for x in _load("spoken_hand.json", root).get("rows") or []]
        _MEM[root] = (at, hand, _load("spoken.json", root))
    return _MEM[root][1:]


def of(title, venue, root=HERE) -> dict:
    """{"lang", "songs", "why", "by", "lean"} for one show. Takes an event's name as the listing has it."""
    hand, cache = _book(root)
    for h in hand:
        if h["rx"].search(title or "") and (not h.get("venue") or h["venue"].lower() in (venue or "").lower()):
            return agreed(h)
    c = cache.get(key(title, venue))
    return sung(title, c) if c else dict(NOBODY)


def sung(title, c) -> dict:
    """A karaoke nobody can place is for everybody: each sings in the language they like. One that a reader says is run in one language isn't."""
    s, rows = agreed(c), [c[x] for x in ("first", "second") if c.get(x)]
    if s["lang"] == "?" and KARAOKE.search(title or "") and not any("no" in (r.get("ana"), r.get("ben")) or r.get("stage") in ("en", "es") for r in rows):
        s.update(lang="none", lean="none", why="everybody sings in the language they like")
    return s


def rank(s, reader) -> int:
    """How well a show suits readers of "en" or "es": 0 theirs or nobody's; 1 the songs are in the other language or in one nobody could place, or one
    reader says there is nothing to follow and the other can't tell; 2 not known; 3 one reader says it isn't theirs; 4 both do."""
    other = LABEL[reader][0]
    if s["lang"] == other:
        return 4
    if s["lang"] == "?":
        return {other: 3, "?": 2}.get(s["lean"], 1)
    return 1 if s["lang"] == "none" and s["songs"] == other else 0


def words(s) -> str:
    """What is known, in a few words for the person or model who picks: "in English", "songs in Spanish", "nothing to follow"."""
    if s["lang"] == "none" and s["songs"] in ("en", "es"):
        return "a concert, songs in " + {"en": "English", "es": "Spanish"}[s["songs"]]
    if s["lang"] in ("en", "es") and s["stage"] != s["lang"]:
        return "for people who don't speak " + {"en": "Spanish", "es": "English"}[s["lang"]]
    if s["lang"] == "?" and s["lean"] == "none":
        return "probably fine for everybody"
    return {"en": "in English", "es": "in Spanish", "both": "in both languages", "none": "nothing to follow, good for everybody"}.get(s["lang"], "not known")


def label(s, reader) -> str:
    """"en ingl\u00e9s" or "in Spanish", only when it is known to be spoken there. A Spanish class is for people who speak English, and still not
    "en ingl\u00e9s" (the first draft of the Spanish page said so, 2027-01-01)."""
    return LABEL[reader][1] if s["lang"] == s["stage"] == LABEL[reader][0] else ""


# ---------------------------------------------------------------- reading
def facts(e, about) -> dict:
    return {"title": e["title"], "venue": e.get("venue"), "category": e.get("category"), "listing": " ".join(str(x) for x in (e.get("description"), e.get("own_page")) if x)[:1100],
            "about_the_venue": about.get(e.get("venue") or "", "")[:200]}


def with_pages(week) -> list:
    """Each event with the text of its own page, as far as own_page.py has read it."""
    import own_page as OP
    pages = _load("own_pages.json")
    for e in week:
        text = OP.best(e, pages)
        if len(text) > len(e.get("description") or "") + 60:
            e["own_page"] = text
    return week


def todo(week, cache, who, today) -> list:
    """One event for each show this reader hasn't read in the last 60 days."""
    out, seen = [], set()
    for e in week:
        k = key(e["title"], e.get("venue"))
        c = cache.get(k) or {}
        if k in seen or e.get("service") or c.get(who) and (today - dt.date.fromisoformat(c.get("at") or "2000-01-01")).days < DAYS:
            continue
        seen.add(k)
        out.append((k, e))
    return out


def clean(x, e, about) -> dict:
    """One answer, with a quote only if the listing really says it."""
    f = facts(e, about)
    flat = lambda s: re.sub(r"\W+", " ", s or "").lower().strip()  # noqa: E731
    q = str(x.get("quote") or "").strip()
    ok = q and flat(q) in flat(f["title"] + " " + f["listing"]) and re.search(r"(?i)engl|ingl|span|espa|biling", q)
    return {**{k: str(x.get(k) or "") for k in ("stage", "songs", "ana", "ben")}, "quote": q if ok else "", "why": str(x.get("why") or "")[:140]}


def read(rows, ask, about, log=print) -> dict:
    """{key: answer}. `ask(system, items)` returns the reader's rows; a batch that fails leaves its shows for the next run."""
    got = {}
    parts = [rows[n:n + BATCH] for n in range(0, len(rows), BATCH)]

    def one(part):
        said = {r.get("i"): r for r in ask(READER, [dict(facts(e, about), i=i) for i, (_, e) in enumerate(part)]) if isinstance(r, dict)}
        return {k: clean(said[i], e, about) for i, (k, e) in enumerate(part) if i in said}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for f in cf.as_completed([ex.submit(one, p) for p in parts]):
            try:
                got.update(f.result())
            except Exception as err:  # noqa: BLE001
                log("spoken: a batch failed (%s)" % str(err)[:120])
    return got


def worker():
    """The first reader: the model that already writes the site's one-liners."""
    import es as ES
    from openai import OpenAI
    api = ES._creds("WORKER_API_KEY")
    if not api:
        return None
    client = OpenAI(api_key=api, base_url=ES._creds("WORKER_BASE_URL") or "https://api.deepseek.com", timeout=150)

    def ask(system, items):
        r = client.chat.completions.create(model=ES._creds("WORKER_MODEL") or "deepseek-chat", temperature=0, response_format={"type": "json_object"},
                                           messages=[{"role": "system", "content": system}, {"role": "user", "content": json.dumps({"events": items}, ensure_ascii=False)}])
        return json.loads(r.choices[0].message.content).get("rows") or []
    return ask


def attach(week, ask=None, who="first", root=HERE, today=None, log=print) -> str:
    """Lets one reader read every show it hasn't read, and remembers it. Returns a one-line report."""
    import lines as LN
    today = today or dt.date.today()
    cache = _load("spoken.json", root)
    rows = todo(week, cache, who, today)
    ask = ask or (worker() if rows else None)
    if rows and not ask:
        return "spoken: no reader, %d shows not read" % len(rows)
    got = read(rows, ask, LN._about(), log) if rows else {}
    if got:
        for k, x in got.items():
            cache[k] = {**(cache.get(k) or {}), who: x, "at": today.isoformat()}
        json.dump(dict(sorted(cache.items())), open(os.path.join(root, "data", "spoken.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=0)
    return "spoken: %s reader read %d of %d new shows" % (who, len(got), len(rows))


def selftest() -> int:
    a = lambda stage, ana, ben, q="", s="": dict(stage=stage, ana=ana, ben=ben, quote=q, songs=s, why="")  # noqa: E731
    en, es, none, unsure = a("en", "no", "yes"), a("es", "yes", "no"), a("none", "yes", "yes"), a("?", "?", "yes")
    both, tribute = a("both", "yes", "yes"), a("en", "songs", "yes", s="en")
    v = lambda *r: agreed(dict(zip(("first", "second"), r)))  # noqa: E731
    t = [("two readers say English", v(en, en)["lang"] == "en" and label(v(en, en), "es") == "en ingl\u00e9s" and label(v(en, en), "en") == ""),
         ("two readers say Spanish", v(es, es)["lang"] == "es" and label(v(es, es), "en") == "in Spanish" and label(v(es, es), "es") == ""),
         ("a Spanish class isn't for Spanish speakers, and isn't in English either", [(rank(x, "es"), label(x, "es"), words(x)) for x in [v(a("es", "no", "yes"), a("?", "no", "yes"))]] == [(4, "", "for people who don't speak Spanish")]),
         ("they disagree: not known, nothing printed", v(en, none)["lang"] == "?" and label(v(en, none), "es") == "" and rank(v(en, none), "es") == 3),
         ("one reader alone is not enough", v(en)["lang"] == "?" and v(en)["lean"] == "en" and agreed({})["lang"] == "?"),
         ("one reader alone is enough when the listing says it", v(a("en", "no", "yes", "performed in English"))["lang"] == "en" and v(a("en", "no", "yes", "in English"), none)["lang"] == "?"),
         ("one can't tell and the listing doesn't say: not known", v(en, unsure)["lang"] == "?"),
         ("both languages and no language are the same answer", v(both, none)["lang"] == "none" and v(both, both)["lang"] == "both"),
         ("a tribute in English suits both, and the Spanish side a little less", v(tribute, tribute)["lang"] == "none" and rank(v(tribute, tribute), "es") == 1 and rank(v(tribute, tribute), "en") == 0),
         ("the order for Spanish readers", [rank(x, "es") for x in (v(es, es), v(none, none), v(tribute, tribute), v(none, unsure), v(unsure, unsure), v(en, unsure), v(en, en))] == [0, 0, 1, 1, 2, 3, 4]),
         ("a concert in a language nobody could place comes after the sure ones, a quiz like that last", [rank(x, "es") for x in (v(a("?", "?", "?", s="?"), a("?", "?", "?", s="?")), v(a("?", "?", "?"), a("?", "?", "?")))] == [1, 2]),
         ("karaoke is for everybody, unless a reader says it is run in one language", [sung(t_, dict(zip(("first", "second"), r)))["lang"] for t_, r in (
             ("Karaoke An\u00f3nimo", (unsure, a("?", "yes", "yes"))), ("Comedy Drag Karaoke", (a("en", "?", "yes"), a("songs", "yes", "yes"))), ("Trivia Night", (unsure, a("?", "yes", "yes"))))] == ["none", "?", "?"]),
         ("said in words", [words(x) for x in (v(en, en), v(tribute, tribute), v(none, none), v(en, none))] == ["in English", "a concert, songs in English", "nothing to follow, good for everybody", "not known"] and words(v(none, unsure)) == "probably fine for everybody"),
         ("the order for English readers", [rank(x, "en") for x in (v(en, en), v(none, none), v(es, unsure), v(es, es))] == [0, 0, 3, 4]),
         ("a quote the listing doesn't have is dropped", clean(dict(quote="in English"), dict(title="X", venue="Y", description="A show."), {})["quote"] == ""
          and clean(dict(quote="in English"), dict(title="X", venue="Y", description="A show, in English."), {})["quote"] == "in English"),
         ("a quote that names no language is dropped", clean(dict(quote="A show"), dict(title="X", venue="Y", description="A show."), {})["quote"] == ""),
         ("one show on two dates is read once", len(todo([dict(title="Raja", venue="Coco Cabaret")] * 2, {}, "first", dt.date(2027, 1, 1))) == 1),
         ("read again after 60 days", [len(todo([dict(title="Raja", venue="Coco Cabaret")], {key("Raja", "Coco Cabaret"): {"first": en, "at": d}}, "first", dt.date(2027, 3, 15))) for d in ("2027-03-01", "2027-01-01")] == [0, 1])]
    for name, ok in t:
        print("ok  " if ok else "FAIL", name)
    print("SPOKEN SELFTEST " + ("PASS" if all(ok for _, ok in t) else "FAIL"))
    return 0 if all(ok for _, ok in t) else 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in sys.argv:
        return selftest()
    week = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
    if "--list" not in sys.argv:
        print(attach(with_pages(week)))
    seen, count = set(), {}
    for e in sorted(week, key=lambda e: (e.get("venue") or "", e["title"])):
        k = key(e["title"], e.get("venue"))
        if k in seen or e.get("service"):
            continue
        seen.add(k)
        s = of(e["title"], e.get("venue"))
        count[s["lang"]] = count.get(s["lang"], 0) + 1
        if "--list" in sys.argv:
            print("%-4s %-5s %-10s %s | %s | %s" % (s["lang"], s["songs"], s["by"], e["title"][:60], (e.get("venue") or "")[:26], s["why"][:120]))
    print("spoken: %d shows: " % len(seen) + ", ".join("%s %d" % kv for kv in sorted(count.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
