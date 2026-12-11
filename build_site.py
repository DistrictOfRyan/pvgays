"""Build the PV Gays site: one self-contained docs/index.html plus a CSV and markdown master list.

Inputs: template.html, app.js, site/skyline.svg, data/pv_master.json, data/pv_sources.json, data/deep_picks.json.
Every number in the copy below is computed from those files at build time, never typed in.
"""
import csv
import json
import sys
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(BASE, "docs")
sys.path.insert(0, BASE)
import week as WK  # noqa: E402
import picks as PK  # noqa: E402
import areas as AR  # noqa: E402
SECTIONS = ["Bars & clubs", "Shows, cabaret & live music", "Beaches & pool parties", "Stays & day passes", "On the water",
            "Outdoors & active", "Arts & culture", "Food & brunch", "Wellness", "Women, trans & nonbinary",
            "Community, health & groups", "Charity & fundraisers", "Pride, festivals & big weekends", "Shops & makers"]


def rd(*p):
    return open(os.path.join(BASE, *p), encoding="utf-8").read()


def js(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def main():
    data = json.loads(rd("data", "pv_master.json"))
    sources = json.loads(rd("data", "pv_sources.json"))
    if isinstance(sources, dict):
        sources = sources.get("sources") or sources.get("sources_found") or []
    picks = json.loads(rd("data", "deep_picks.json"))
    by = {e["id"]: e for e in data}
    import merge_week as _mw
    META = re.compile(r"[^.]*\b(?:[Ss]ources? (?:says?|said)|implied, not stated)\b[^.]*\.\s*")
    WHEN_META = re.compile(r"\s*\((?:year not stated|stated|per )[^)]*\)|;?\s*exact date not stated in source|\s*per an? older listing|^Date not stated; recurrence unknown$")
    MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    POSTED = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2})(?:/\d{1,2})?(?:\s*-\s*(\d{1,2}))?,? (20\d\d)")
    NOTE = re.compile(r"\s*\((?:older listing[^)]*|[A-Z][a-z]{2,8}\.? \d{4} run)\)")
    # Editor's working notes that read as a to-do list to a visitor, rewritten in the reader's voice.
    REWRITE = [
        (r";\s*check for December dates", "; December dates not posted yet"),
        (r";\s*no article confirms it is a rename", ""),
        (r";?\s*price conflicting in the source", "; prices vary by listing"),
        (r"One nightlife guide calls a PV bar the only lesbian-owned bar but the passage does not clearly name Lalo's, so ownership is unconfirmed\.", ""),
        (r"\s*Day of ballroom practice conflicts in the source, confirm\.", " Ballroom practice day varies by listing."),
        (r"Treat 2026 as likely similar but unconfirmed\.", "The 2026 lineup hasn't been announced."),
        (r", successor not named in the source", "; a successor hasn't been announced"),
        (r"Most evidence is 2014 to 2017, current activity unconfirmed\.", "Most of its public record is from 2014 to 2017."),
        (r"\bin the source\b", "in its listing"),
        (r"\s*\([^()]*\bconfirm(?! means)[^()]*\)", ""),          # "(listing says 11:30am ..., confirm)"
        (r"[;,]\s*confirm\b[^.;]*", ""),                              # "...; confirm with the center"
        (r"\s*\(unconfirmed\)", ""),
        (r",? no fetched page dated June 2025 or later\.", "; nothing newer turned up."),
        (r"\bfetched\s+", ""),
        (r", so verify\.", "."),
        (r"Hours conflict across listings, so confirm\.", "Listings give different hours."),
        (r", so confirm the 2027 date and route\.", "; the 2027 date and route aren't posted yet."),
        (r" per one guide\.", ", according to one guide."),
    ]
    def clean(v):
        for a, b in REWRITE:
            v = re.sub(a, b, v)
        return re.sub(r"\s{2,}", " ", v).strip()
    NAME_FIX = {"zotano-por-que-no-why-not-1990s-disco": "Zótano / ¿Por Qué No? Why Not? (1990s disco)"}
    for p in picks["deep"]:
        p["why"] = clean(p.get("why") or "")
    sources = [{"name": s.get("name", ""), "url": s.get("url", "")} for s in sources]  # the page shows name + host only
    for e in data:  # nine real areas instead of 27 labels; research notes never reach the page
        e["name"] = NAME_FIX.get(e["id"], e["name"])
        for f in ("description", "when", "price", "unv_reason"):
            if isinstance(e.get(f), str):
                e[f] = clean(e[f])
        if isinstance(e.get("price"), str):
            e["price"] = _mw.price_fmt(e["price"])
        e["neighborhood"] = _mw.hood(e.get("neighborhood") or "", e.get("address") or "")
        for f in ("address", "when", "description", "name", "price"):
            if isinstance(e.get(f), str):
                e[f] = NOTE.sub("", e[f]).strip()
        e["description"] = META.sub("", e.get("description") or "").strip()
        e["when"] = WHEN_META.sub("", e.get("when") or "").strip(" ;,")
        if not e.get("date_start") and e.get("kind") in ("annual_event", "dated_event"):
            m = POSTED.search(e.get("when") or "")
            if m:  # the listing posts a date range ("Jan 23/24-31, 2027"); the calendar should file it by that date
                mo = MONTHS.index(m.group(1)[:3].lower()) + 1
                e["date_start"] = f"{m.group(4)}-{mo:02d}-{int(m.group(2)):02d}"
                e["date_end"] = f"{m.group(4)}-{mo:02d}-{int(m.group(3) or m.group(2)):02d}"
    week = json.loads(rd("data", "week_events.json"))
    wstats = json.loads(rd("data", "week_stats.json"))
    import merge_week
    whosts = sorted({re.sub(r"^www\.", "", u.split("/")[2]) for e in week for u in e["sources"]})
    wvenues = len({e["venue"].lower() for e in week})
    multi = sum(1 for e in week if len({re.sub(r"^www\.", "", u.split("/")[2]) for u in e["sources"]}) >= 2)
    wdrag = sum(1 for e in week if e["category"] == "drag")
    wcomm = sum(1 for e in week if e["category"] in ("community", "charity"))

    live = [e for e in data if e["status"] not in ("closed", "dormant") and e["kind"] != "history"]
    bars = sum(1 for e in live if e["section"] == "Bars & clubs")

    PF = PK.load()
    if not PF or not PF.get("eotw"):
        raise SystemExit("no picks file with an event of the week for %s: run `python picks.py --draft`" % WK.week_start())
    E = PF["eotw"]
    wev = {e["id"]: e for e in week}
    if E["id"] not in wev:
        raise SystemExit("event of the week %s is not in this week's events" % E["id"])
    ev = wev[E["id"]]
    for e in week:
        e["pick"] = e["id"] == E["id"]
    if E.get("site"):  # a hand-written block (it can draw on the directory entry, not just the listing)
        eotw = dict(E["site"], why=E["why"])
    else:
        d_ = WK.dt.date.fromisoformat(ev["date"])
        eotw = {"name": E.get("title") or ev["title"],
                "when": "%s, %s %d · %s" % (d_.strftime("%A"), WK.MONTHS[d_.month - 1], d_.day, ev["time_label"]),
                "where": ev["venue"], "description": E.get("pitch") or ev["description"], "score": ev["score"],
                "sources": ev["sources"], "why": E.get("why") or ""}
    TODAY = WK.today_pv()
    TODAY_TXT = "%s %d, %d" % (WK.MONTHS[TODAY.month - 1], TODAY.day, TODAY.year)

    config = {
        "preview_date": TODAY.isoformat(),
        "week_start": WK.week_start().isoformat(),
        "eotw": eotw,
        "sections": SECTIONS,
        "areas": AR.AREAS,
        "deep_picks": picks["deep"],
        "new_picks": picks["new"],
        "week_categories": merge_week.CATS,
        "tiers": [
            {"n": 5, "label": "Súper gay", "text": "A gay bar, a drag show, a Pride event, or a space built for the community."},
            {"n": 4, "label": "Bien queer", "text": "Queer-owned, or a crowd that's mostly queer most nights."},
            {"n": 3, "label": "Amigable", "text": "LGBTQ+ friendly with a real queer turnout."},
            {"n": 2, "label": "Abierto", "text": "Welcoming and mixed. You'll be fine, and you might be the only one."},
            {"n": 1, "label": "General", "text": "No queer angle at all. It's here because it's worth knowing."},
        ],
        "dir_kicker": (f"{len(live)} places across {len({e['section'] for e in live})} sections and "
                       f"{len({e.get('area') for e in live if e.get('area')})} parts of the bay, from Sayulita to Yelapa: "
                       f"bars, resort day passes, beach clubs, support groups and sports leagues. Every card links the page it came from. Unconfirmed means "
                       f"we couldn't find a 2025 or 2026 listing that proves it's still going; hover the tag for why."),
        "src_kicker": (f"This week's {len(week)} events were read from {len(whosts)} event calendars. The number beside each "
                       f"is how many of the week's events it listed; {multi} events turned up on two or more, which is how "
                       f"duplicates get caught. The directory draws on {len(sources)} sources, from venue sites to the "
                       f"community center's own pages."),
        "today": TODAY.isoformat(),
        "feed_names": {"gayguidevallarta.com": "GayGuide Vallarta", "gaypv.com": "GayPV", "showmepv.com": "ShowMe PV",
                       "eventbrite.com": "Eventbrite", "eventbrite.com.mx": "Eventbrite México",
                       "thepalmcabaret.com": "The Palm Cabaret", "coco-cabaret.com": "Coco Cabaret",
                       "bluechairs.com": "Blue Chairs Resort", "act2pv.com": "Act2PV", "cheekypv.com": "Cheeky Pool Club",
                       "allevents.in": "AllEvents", "outandaboutpv.com": "Out & About PV", "meetup.com": "Meetup",
                       "almarresort.com": "Almar Resort", "mantamarvallarta.com": "Mantamar Beach Club",
                       "instagram.com": "Burly Bottom Designs (Instagram)"},
        "feed_urls": {"instagram.com": "https://www.instagram.com/burly_bottom_designs/"},
    }

    copy = {
        "SASS": "More than bars. Beaches, boats, the community center, the deep cuts, and yes, the bars.",
        "BUILD_DATE": TODAY_TXT,
        "DATES": WK.label(),
        "WEEK_COUNT": str(len(week)),
        "WEEK_SOURCES": str(len(whosts)),
        "WEEK_KICKER": (f"Monday's edition: {len(week)} events at {wvenues} venues, {wdrag} of them drag and cabaret and "
                        f"{wcomm} community, health and fundraising nights. Pick a day, a type, or search."),
        "WEEK_NOTE": (f"Pulled {WK.MONTHS[TODAY.month - 1]} {TODAY.day} from {len(whosts)} sources: {', '.join(whosts)}. "
                      f"{wstats['promo_or_not_queer']} listings were left out because they were hotel deals, sales, or tours "
                      f"and happy hours at places with no queer angle, and {wstats['merged_duplicates']} duplicates were merged. "
                      f"Seahorses come from the venue's score in the directory; an event at a venue not scored yet gets two "
                      f"when a gay guide lists it, and five when the event itself is queer by name."),
        "NEW_KICKER": "The newest names on the scene, each with the date it opened where anyone published one, and the page that announced it.",
        "SCORE_KICKER": ("Every listing gets one to five seahorses for how queer it is, not how good it is. The seahorse "
                         "is El Caballito, Rafael Zamarripa's boy on a seahorse on the Malecón."),
        "SCORE_NOTE": "A low score isn't a knock. Plenty of twos and threes are worth a night out.",
        "DEEP_KICKER": ("What most guides skip: a first gay bar opened by a young lesbian in 1982, a trans flag crosswalk "
                        "the city refreshes every March 31, a pageant inside Independence Day. Each pick says why it's here."),
        "CAL_KICKER": ("Big weekends and annual events with confirmed dates, in order. Anything without a posted date "
                       "waits at the bottom until it has one."),
        "HIST_KICKER": ("From Los Balcones in 1982 to the community center taking over a disco space that opened in "
                        "1995, plus the bars that closed along the way and the groups and nights that went quiet."),
        "FOOTER": "Updated every week. Every listing links to the public page it came from, so check there before you go.",
    }


    # Every single day: Burly Bottom Designs' standing list (happy hours, nightly shows, standing deals)
    import html as _h
    sys.path.insert(0, os.path.join(BASE, "scrapers"))
    import burly as BB
    START_ = WK.window()[0]
    st = BB.standing(START_.isoformat())
    lane_p = os.path.join(BASE, "data", "week_raw", "burly.json")
    lane = json.load(open(lane_p, encoding="utf-8")) if os.path.exists(lane_p) else {}
    fixtures = lane.get("nightly", []) if lane.get("week") == START_.isoformat() else []
    def tag_txt(t):
        return " ".join(w.capitalize() if re.fullmatch(r"[A-Z]{3,}", w) else w for w in re.split(r"(\s|-)", t))
    def hh_row(r):
        detail = re.sub(r"^happy hour(\s*\+\s*|[,.]\s*|$)", "", r["what"].strip(), flags=re.I).strip()
        tags = "".join(f'<span class="tag">{_h.escape(tag_txt(t))}</span>' for t in r.get("tags", []))
        return (f'<div class="hh"><span class="t">{_h.escape(r["time"].lower())}</span><div><b>'
                f'{_h.escape(" · ".join(r["venues"]))}</b>{tags}'
                + (f'<small>{_h.escape(detail)}</small>' if detail else "") + "</div></div>")
    every_html, n_hh, n_shows = "", 0, 0
    if st:
        def still_on(r):
            m = re.match(r"DEC (\d+)-(\d+)$", r["time"].strip(), re.I)
            return not m or int(m.group(2)) >= START_.day or START_.month != 12
        hh = sorted([r for r in st["rows"] if r["kind"] == "daily"], key=lambda r: BB.start_time(r["time"]) or "99")
        shows = [r for r in st["rows"] if r["kind"] == "nightly"]
        shows += [{"time": "nightly" if f["time"].upper() in ("TONIGHT", "TODAY") else f["time"], "venues": f["venues"], "what": f["what"], "tags": []} for f in fixtures]
        know = [r for r in st["rows"] if r["kind"] == "standing" and "burly" not in BB.norm(" ".join(r["venues"])) and still_on(r)]
        n_hh, n_shows = len(hh), len(shows)
        a = __import__("datetime").date.fromisoformat(st["listed_week"])
        b = a + __import__("datetime").timedelta(days=6)
        span = f"{WK.MONTHS[a.month - 1]} {a.day} to " + (f"{b.day}" if b.month == a.month else f"{WK.MONTHS[b.month - 1]} {b.day}")
        every_html = (
            '<div class="every"><div><h3 class="colh">Happy hours</h3>' + "".join(hh_row(r) for r in hh) + "</div>"
            '<div class="side"><h3 class="colh">Shows every night</h3>' + "".join(hh_row(r) for r in shows)
            + ('<h3 class="colh next">Good to know</h3>' + "".join(hh_row(r) for r in know) if know else "")
            + "</div></div>"
            f'<p class="credit">From the weekly list <a href="{_h.escape(st["source"])}" target="_blank" rel="noopener">Burly Bottom Designs</a> '
            f'posted for {span}. They\'re a gift shop at Aquiles Serdán 265-D in Zona Romántica, and every Sunday '
            f'<a href="{BB.PROFILE}" target="_blank" rel="noopener">their Instagram</a> lists the week\'s happy hours and shows. '
            "Bars change their hours, so check with the bar before you go.</p>")
    copy["EVERYDAY"] = every_html or '<p class="note">This week\'s standing list hasn\'t been read yet.</p>'
    copy["EVERY_KICKER"] = (f"{n_hh} happy hours and {n_shows} shows that run every day of the week, before you even "
                            f"get to tonight's agenda." if every_html else "The bars' standing happy hours and nightly shows.")

    SITE_CFG = json.loads(rd("site.json"))
    copy["SITE_URL"] = SITE_CFG["url"]
    # schema.org: the guide itself, plus the week's events (top three a day) so search engines can read the dates
    PFd = PK.load() or {}
    top_ids = [p["id"] for rows in (PFd.get("days") or {}).values() for p in rows]
    wev_ = {e["id"]: e for e in week}
    def ld_event(e):
        nd = lambda x: (x or "").replace("\u2014", ", ").replace("\u2013", "-")
        o = {"@type": "Event", "name": nd(e["title"]), "url": e["sources"][0],
             "startDate": e["date"] + ("T" + e["start_time"] + ":00-06:00" if e.get("start_time") else ""),
             "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
             "location": {"@type": "Place", "name": nd(e["venue"]) or "Puerto Vallarta",
                          "address": {"@type": "PostalAddress", "streetAddress": e.get("address") or "",
                                      "addressLocality": "Puerto Vallarta", "addressRegion": "Jalisco", "addressCountry": "MX"}}}
        if e.get("description"):
            o["description"] = nd(e["description"])[:300]
        return o
    graph = [{"@type": "WebSite", "@id": SITE_CFG["url"] + "#site", "name": "PV Gays", "url": SITE_CFG["url"],
              "description": "Puerto Vallarta's weekly queer guide: every LGBTQ+ event this week plus a directory of bars, beaches and community groups.",
              "inLanguage": "en"},
             {"@type": "ItemList", "name": "Top queer events in Puerto Vallarta, " + WK.label(),
              "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": ld_event(wev_[x])}
                                  for i, x in enumerate([x for x in top_ids if x in wev_])]}]
    copy["JSONLD"] = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
    svg = rd("docs", "skyline.svg")
    svg = re.sub(r"^<\?xml[^>]*>\s*", "", svg)
    html = rd("template.html")
    for k, v in copy.items():
        html = html.replace(f"%%{k}%%", v)
    html = (html.replace("%%SKYLINE%%", svg)
                .replace("%%DATA%%", js(data))
                .replace("%%WEEK%%", js(week))
                .replace("%%SOURCES%%", js(sources))
                .replace("%%CONFIG%%", js(config))
                .replace("%%APP_JS%%", rd("app.js")))
    left = re.findall(r"%%[A-Z_]+%%", html)
    if left:
        raise SystemExit(f"unfilled placeholders: {left}")
    if "—" in html.split("<script>")[0]:
        raise SystemExit("em dash in page copy")
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(html)

    # The master list, readable outside the page
    cols = ["name", "section", "score", "status", "kind", "area", "neighborhood", "address", "when", "day_pass", "description", "obscure",
            "website", "instagram", "sources"]
    with open(os.path.join(SITE, "pv_gays_master_list.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for e in data:
            w.writerow([" | ".join(e[c]) if c == "sources" else e.get(c, "") for c in cols])

    out = [f"# PV Gays master list ({len(data)} entries, built {TODAY.isoformat()})", ""]
    for sec in SECTIONS + ["History"]:
        rows = [e for e in data if e["section"] == sec]
        if not rows:
            continue
        out += [f"## {sec} ({len(rows)})", ""]
        for e in rows:
            tag = [f"{e['score']}/5"] + ([e["status"]] if e["status"] != "active" else []) + (["deep cut"] if e.get("obscure") else [])
            where = " · ".join(x for x in [e.get("address"), e.get("neighborhood")] if x)
            out.append(f"- **{e['name']}** ({', '.join(tag)}){' · ' + where if where else ''}")
            if e.get("when"):
                out.append(f"  - When: {e['when']}")
            if e.get("day_pass"):
                out.append(f"  - {e['day_pass']}")
            out.append(f"  - {e['description']}")
            own = " ".join(u for u in (e.get("website"), e.get("instagram")) if u)
            if own:
                out.append(f"  - Own pages: {own}")
            out.append(f"  - Sources: {' '.join(e['sources'])}")
        out.append("")
    open(os.path.join(SITE, "PV_GAYS_MASTER_LIST.md"), "w", encoding="utf-8").write("\n".join(out))
    print(f"index.html {len(html)//1024} KB; {len(data)} entries; {len(live)} live; bars {bars}; "
          f"week {len(week)} events from {len(whosts)} hosts")


if __name__ == "__main__":
    main()
