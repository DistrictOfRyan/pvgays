"""Acceptance checks for the PV Gays weekly cards (cards/). Exit 0 = met.
  files : cover + 7 day cards + closing exist as 1080x1350 PNGs, newer than the HTML they came from
  data  : every card event is a real record for that card's date; 3 distinct venues a day; one top pick; time order
  fit   : the browser measured no clipped, overlapping or out-of-bounds text (cards/fit.json from render_cards.py)
  copy  : no em dashes, no "gay bar", no editor notes, no domain or handle we don't own
  live  : each pick's own listing page, fetched now, shows its title and its date or its weekly day
"""
import glob, json, os, re, sys, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
mode = sys.argv[1]
ES = os.environ.get("PV_LANG") == "es"  # PV_LANG=es checks the Spanish set in cards/es/
CD = "cards/es" if ES else "cards"
sys.path.insert(0, HERE)
import es as ESL  # noqa: E402
import week as WK  # noqa: E402
tr = ESL.Translator().get if ES else (lambda s: s)
M = json.load(open(CD + "/cards.json", encoding="utf-8"))
W = {e["id"]: e for e in json.load(open("data/week_events.json", encoding="utf-8"))}
DAYS = [c for c in M if c.get("date")]


def fold(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())


if mode == "files":
    from PIL import Image
    fs = sorted(glob.glob(CD + "/pv-gays-0*.png"))
    sizes = {os.path.basename(f): Image.open(f).size for f in fs}
    html_t = os.path.getmtime(CD + "/cards.html")
    stale = [f for f in fs if os.path.getmtime(f) < html_t]
    ok = len(fs) == 9 and all(s == (1080, 1350) for s in sizes.values()) and not stale
    print(f"cards {len(fs)} sizes {set(sizes.values())} stale {len(stale)}"); sys.exit(0 if ok else 1)

if mode == "data":
    fit = {c["id"]: c for c in json.load(open(CD + "/fit.json", encoding="utf-8"))["cards"]}
    bad = []
    for i, c in enumerate(DAYS):
        evs = [W.get(x) for x in c["events"]]
        if len(evs) != 3 or None in evs: bad.append(f"{c['card']}: missing record"); continue
        if any(e["date"] != c["date"] for e in evs): bad.append(f"{c['card']}: wrong date")
        if len({e["venue"] for e in evs}) != 3: bad.append(f"{c['card']}: venue repeated")
        drawn = fit[f"c{i + 1}"]["events"]
        if [d["id"] for d in drawn] != c["events"]: bad.append(f"{c['card']}: drawn order differs from manifest")
        if [WK.night_key(e["start_time"]) for e in evs] != sorted(WK.night_key(e["start_time"]) for e in evs): bad.append(f"{c['card']}: not in time order")
        tops = [d["id"] for d in drawn if d["top"]]
        if tops != [c["top"]]: bad.append(f"{c['card']}: top pick {tops}")
        txt = fit[f"c{i + 1}"]["text"].replace("\n", " ")
        for e in evs:  # the time and price on the card are the record's own
            tm = WK.clock(e["time_label"])
            if not tm or tm[0] not in txt: bad.append(f"{c['card']}: time of {e['id']} not shown")
            if e["price"] and tr(e["price"]).upper() not in txt.upper(): bad.append(f"{c['card']}: price of {e['id']} not shown")
        more = sum(1 for e in W.values() if e["date"] == c["date"]) - 3
        if f"+{more}" not in txt: bad.append(f"{c['card']}: 'more today' count")
    for i, c in enumerate(M):  # the reason printed with an event is the one the calendar proves (2026-12-30)
        drawn = fold(fit.get("c%d" % i, {}).get("text", ""))
        for why in c.get("why") or []:
            if why and fold(why) not in drawn:
                bad.append(f"{c['card']}: reason {why!r} not shown")
    rows = [d["top"] for d in DAYS]
    print(f"day cards {len(DAYS)} problems {len(bad)} {bad[:6]}"); sys.exit(0 if len(DAYS) == 7 and not bad else 1)

if mode == "fit":
    F = json.load(open(CD + "/fit.json", encoding="utf-8"))
    probs = [(c["id"], p) for c in F["cards"] for p in c["problems"]]
    fonts_ok = {"Anton", "Hanken Grotesk", "Cormorant Garamond"} <= set(F["fonts"])
    print(f"cards {len(F['cards'])} layout problems {len(probs)} {probs[:5]} fonts {F['fonts']}")
    sys.exit(0 if len(F["cards"]) == 9 and not probs and fonts_ok else 1)

if mode == "copy":
    F = json.load(open(CD + "/fit.json", encoding="utf-8"))
    text = "\n".join(c["text"] for c in F["cards"])
    if os.path.exists(CD + "/caption.txt"):  # the post caption is held to the same rules
        cap = open(CD + "/caption.txt", encoding="utf-8").read().strip()
        text += "\n" + cap
    rules = {"em dash": "—", "gay bar": r"(?i)gay bar", "editor note": r"(?i)\b(confirm|verify|tbd|%sunconfirmed|per (the )?source|placeholder|lorem)\b" % ("" if ES else "todo|"),  # "todo" is Spanish for "all"
             "unowned domain or handle": r"(?i)pvgays\.(?!com\b)|@pvgays|pv-gays\.",  # pvgays.com is ours (docs/CNAME); the handle isn't confirmed yet "unsourced franchise claim": r"(?i)drag race m[eé]xico",
             "bar gay": r"(?i)\bbar gay\b", "nota de edición": r"(?i)\b(sin confirmar|por confirmar|verificar|pendiente)\b",
             }
    hits = {k: re.findall(v, text) for k, v in rules.items()}
    if ES:  # names stay as the venue wrote them, so only the pitches are held to Spanish
        # a show's own name in quotes stays as it is ("From the Smokies to the Tonys", 2026-12-30)
        pitches = " ".join(re.sub(r'"[^"]{3,80}"|\u201c[^\u201d]{3,80}\u201d|\u00ab[^\u00bb]{3,80}\u00bb', " ", x["pitch"]) for c in M for x in c.get("copy", []))
        hits["pitch left in English"] = re.findall(r"\b(?:the|and|with|tickets|free|night|you|your)\b", pitches)  # lowercase: names keep their capitals
    # from the week of January 4, 2027 a caption opens with one event and one question, never a list (the owner's yes, 2026-12-30)
    import datetime as _dt
    import build_cards as _B
    import week as _WK
    top = cap.split("\n")[0] if os.path.exists(CD + "/caption.txt") else ""
    if _WK.window()[0] >= _dt.date(2027, 1, 4) and top.count("?") != 1 and not _B.SOLEMN.search(top):
        hits["opening without its one question"] = [top[:80] or "no caption"]
    hits = {k: v for k, v in hits.items() if v}
    print(f"chars {len(text)} rule hits {hits}"); sys.exit(1 if hits or not text else 0)

if mode == "live":
    sys.path.insert(0, HERE)
    import apply_reverify as R
    MON = {12: ("december", "dec", "diciembre", "dic")}
    DOW = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    DOW_ES = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    STOP = set("the a an at in of and with de la el los las y en del for to on pv puerto vallarta night show live tribute starring".split())
    from datetime import date, datetime, timedelta
    import urllib.request
    def raw(u):
        try:
            rq = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"})
            return urllib.request.urlopen(rq, timeout=40).read().decode("utf-8", "ignore")
        except Exception:
            return ""
    def own_times(h, day, words):
        """The start times a page's own data gives for that day, on Vallarta's clock: Playroom writes 9pm on January 8 as 03:00Z on
        the 9th (2026-12-30). A calendar page holds many events, so there a time counts only next to the title's own words."""
        found = list(re.finditer(r'"startDate"\s*:\s*"(\d{4}-\d\d-\d\d)T(\d\d:\d\d)(?::\d\d(?:\.\d+)?)?(?:([+-])(\d\d):?(\d\d)|(Z))?"', h))
        many, out = len({m.group(0) for m in found}) > 1, {}
        for m in found:
            t = datetime.fromisoformat(m.group(1) + "T" + m.group(2))
            if m.group(3) or m.group(6):
                off = 0 if m.group(6) else int(m.group(3) + "1") * (int(m.group(4)) * 60 + int(m.group(5)))
                t -= timedelta(minutes=off + 360)
            if t.date().isoformat() != day:
                continue
            if many and words and sum(w in fold(h[max(0, m.start() - 2500):m.end() + 2500]) for w in words) < min(2, len(words)):
                continue
            out[t.strftime("%H:%M")] = m.group(0).split('"')[3]
        return out
    def on_feed(sources, e, words):
        """A venue whose page only frames its public calendar: the page's text never names the night, the calendar does (Playroom, 2026-12-31)."""
        import calendar_reader as CR
        from scrapers.venue_sites import PLAYROOM_ICS
        for u in sources:
            if "playroompv.com" in u:
                for x in CR.read(PLAYROOM_ICS)["events"]:
                    if x["start"].strftime("%Y-%m-%d %H:%M") == f"{e['date']} {e['start_time']}" and sum(w in fold(x["title"]) for w in words) >= min(2, len(words)):
                        return PLAYROOM_ICS
        return ""
    fails, report = [], []
    for c in DAYS:
        for pid in c["events"]:
            e = W[pid]; d = date.fromisoformat(e["date"]); dn = d.day; wd = d.weekday()
            words = [w for w in re.findall(r"[a-z0-9']{4,}", fold(e["title"])) if w not in STOP][:4]
            EN = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
            ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
            mo, y = d.month, d.year
            men, mes = EN[mo - 1], ES[mo - 1]
            date_pats = [rf"\b({men}|{men[:3]}\.?)\s+0?{dn}\b", rf"\b0?{dn}\s+(de\s+)?({men}|{mes}|{mes[:3]})\b", rf"{y}-{mo:02d}-{dn:02d}",
                         rf"\b0?{mo}/0?{dn}/({y}|{y % 100})\b", rf"\b{DOW[wd]},?\s+({men}|{men[:3]}\.?)\s+0?{dn}\b"]  # Playroom: "vie 08 de ene"
            week_pats = [rf"\bevery\s+{DOW[wd]}\b", rf"\b{DOW[wd]}s\b", rf"\btodos los {DOW_ES[wd]}\b", rf"\bcada {DOW_ES[wd]}\b",
                         r"\bevery ?day\b|\bdaily\b|\bnightly\b"]
            pages = {}
            for u in e["sources"]:
                try:
                    pages[u] = fold((R.fetch_wp(u)[0] if "outandaboutpv" in u else "") or R.fetch_plain(u) or "")
                except Exception:
                    pages[u] = ""
            # structured data beats page text: a startDate for this day must carry this time, in Vallarta's zone
            conflict, ld_ok = None, []
            for u in e["sources"]:
                own = own_times(raw(u), e["date"], words)
                if e["start_time"] in own:
                    ld_ok.append(u)
                elif own:
                    conflict = f"{u} says {' and '.join(own.values())}"
            thin = [u for u, t in pages.items() if len(t) < 800]
            if thin:  # JS pages: read them in a real browser
                import asyncio
                for u, t in asyncio.run(R.fetch_rendered(thin)).items():
                    pages[u] = fold(t or "")
            got = None
            for kind, pats in (("date", date_pats), ("weekly", week_pats)):  # a dated page beats a weekly one
                for u, t in pages.items():
                    if sum(w in t for w in words) >= min(2, len(words)) and any(re.search(p, t) for p in pats):
                        got = (u, kind); break
                if got: break
            if not got and ld_ok:
                got = (ld_ok[0], "date (structured data)")
            if not got and len(words) >= 2:  # a festival's agenda sits behind "Show all agenda": the page's own data names the day beside the title
                for u in e["sources"]:
                    t = fold(raw(u))
                    near = [t[max(0, m.start() - 20):m.end() + 90] for p in date_pats for m in re.finditer(p, t)]
                    if any(sum(w in x for w in words) >= 2 for x in near):
                        got = (u, "date (the page's own agenda)"); break
            if not got and words and on_feed(e["sources"], e, words):
                got = (on_feed(e["sources"], e, words), "date (the venue's own calendar)")
            if conflict:  # hidden data disagrees; only the page's visible date AND time can overrule it
                h12, mm = int(e["start_time"][:2]) % 12 or 12, e["start_time"][3:]
                ap = "p ?m" if int(e["start_time"][:2]) >= 12 else "a ?m"
                tpat = rf"\b{h12}([: ]{mm})?\s*{ap}\b|\b{e['start_time'][:2]}[: ]{mm}\b"  # page text may lose the colon
                # a visible weekly statement with the time counts too: Blue Chairs' own page, "Every Sunday from 9:00 AM" (2026-12-11)
                vis = [u for u, t in pages.items() if any(re.search(p, t) for p in date_pats + week_pats[:4]) and re.search(tpat, t.replace(".", ""))]
                print("   hidden-data conflict:", conflict, "| visible page states the time:" if vis else "| NOT overruled", vis[:1])
                if not vis: got = None
            report.append({"id": pid, "ok": bool(got), "how": got})
            print(("ok  " if got else "MISS"), e["date"], e["title"][:44], "|", got[1] + " " + got[0][:60] if got else e["sources"])
            if not got: fails.append(pid)
    json.dump(report, open("cards/live_check.json", "w", encoding="utf-8"), indent=1)
    print(f"live {len(report) - len(fails)}/{len(report)}"); sys.exit(0 if not fails else 1)
