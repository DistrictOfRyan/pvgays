"""The parts that bring people back must work for a visitor on any day, on a phone, in both languages (2026-12-23).

  python check_sticky.py            every check
  python check_sticky.py day        the page shows the visitor's own day, not the build day
  python check_sticky.py tonight|save|share|calendar|spanish
  python check_sticky.py lists      the drag and tonight pages open with what is special and drop what is over

Opens docs/ from a local server in a phone-sized Chromium with the clock set to a given Vallarta time. Exit 1 on any miss.
"""
import datetime as dt
import functools
import http.server
import json
import os
import re
import sys
import threading

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import calendar_feed as CF  # noqa: E402
import week as WK  # noqa: E402

DOCS = os.path.join(HERE, "docs")
PAGES = {"en": "/", "es": "/es/"}
bad = []


def ok(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        bad.append(what)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=DOCS))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % s.server_port


def page_data(lang):
    return CF.read_page(open(os.path.join(DOCS, "index.html" if lang == "en" else "es/index.html"), encoding="utf-8").read())


class Visitor:
    """One phone. Reopening keeps its storage, like a person coming back."""

    def __init__(self, browser, base):
        self.ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, timezone_id="America/New_York")
        self.ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1)"), lambda r: r.abort())
        self.ctx.route(re.compile(r"\.(webp|png|jpe?g)$"), lambda r: r.abort())
        self.base, self.errors = base, []

    def open(self, when, path):
        p = self.ctx.new_page()
        p.on("pageerror", lambda e: self.errors.append(str(e)[:200]))
        p.clock.set_fixed_time(dt.datetime.fromisoformat(when + ":00-06:00"))
        p.goto(self.base + path, wait_until="domcontentloaded")
        p.wait_for_selector("#agenda li.ev", state="attached")
        return p


SEL = "() => (document.querySelector('.day-tab[aria-selected=true]')||{dataset:{}}).dataset.d"


def t_day(b, base):
    for lang, path in PAGES.items():
        ws = dt.date.fromisoformat(page_data(lang)["CONFIG"]["week_start"])
        v = Visitor(b, base)
        for i in range(7):
            d = ws + dt.timedelta(days=i)
            p = v.open("%sT20:00" % d, path)
            hoy = p.evaluate("() => { const h = document.querySelector('.hoy'); return h && h.closest('.day-tab').dataset.d }")
            ok(p.evaluate(SEL) == d.isoformat() == hoy, "%s %s 8pm opens on that day" % (lang, d))
            p.close()
        d = ws + dt.timedelta(days=5)
        p = v.open("%sT02:30" % d, path)
        ok(p.evaluate(SEL) == (d - dt.timedelta(days=1)).isoformat(), "%s 2:30am still counts as the night before" % lang)
        p.close()
        p = v.open("%sT20:00" % (ws - dt.timedelta(days=1)), path)
        ok(p.evaluate(SEL) == ws.isoformat() and p.locator("#tonight .tn").get_attribute("data-day") == ws.isoformat(), "%s Sunday evening before the week points to Monday" % lang)
        p.close()
        v.ctx.close()


def t_tonight(b, base):
    for lang, path in PAGES.items():
        pg = page_data(lang)
        ws = dt.date.fromisoformat(pg["CONFIG"]["week_start"])
        by = {e["id"]: e for e in pg["WEEK"]}
        v = Visitor(b, base)
        for i in range(7):
            d = (ws + dt.timedelta(days=i)).isoformat()
            for hh in ("11:00", "19:30", "22:15", "24:30", "26:15"):   # the last two are the small hours of the next morning, still this night
                p = v.open((ws + dt.timedelta(days=i + int(hh[:2]) // 24)).isoformat() + "T%02d" % (int(hh[:2]) % 24) + hh[2:], path)
                ids = p.evaluate("() => [...document.querySelectorAll('#tonight [data-sv]')].map(x => x.dataset.sv)")
                now = int(hh[:2]) * 60 + int(hh[3:])
                late = [x for x in ids if by[x]["date"] == d and (by[x].get("till") or WK.start_min(by[x]["start_time"]) + 45) < now]
                # after the week's last night there is no tomorrow on the page: at 2:15am the box may be empty, but only when nothing is on
                # (the rehearsal of January 10 stopped the whole build here, 2026-12-31)
                left = [e for e in by.values() if e["date"] == d and e.get("start_time") and not e.get("service") and not e.get("mid")
                        and (e.get("till") or WK.start_min(e["start_time"]) + 45) >= now]
                ok((len(ids) >= 1 or (i == 6 and not left)) and not late and all(by[x]["date"] >= d for x in ids),
                   "%s %s %s: %d things still to come, none already over" % (lang, d, hh, len(ids)))
                # one bar night or party at most while anything else is left (2027-01-01: the box had three, with a free game night to come)
                bars = [x for x in ids if by[x].get("b") and by[x]["date"] == d]
                rest = [e["title"] for e in left if not e.get("b") and e["venue"].lower() not in {by[x]["venue"].lower() for x in ids} and e["show"] not in {by[x]["show"] for x in ids}]
                ok(len(bars) < 2 or not rest, "%s %s %s: %d bar nights or parties in the box%s" % (lang, d, hh, len(bars), ", and there was " + rest[0] if len(bars) > 1 and rest else ""))
                # the day's three, while they are ahead, are in the box with the same words as on the slides and in the stories (2027-01-01)
                three = {x["id"]: x.get("hook") or "" for x in pg["CONFIG"]["day_picks"].get(d, [])}
                due = [x for x in three if x in by and by[x].get("start_time") and not by[x].get("service") and (by[x].get("till") or WK.start_min(by[x]["start_time"]) + 45) >= now]
                said = p.evaluate("() => Object.fromEntries([...document.querySelectorAll('#tonight li')].map(l => [l.querySelector('[data-sv]').dataset.sv, (l.querySelector('.hk') || {}).textContent || '']))")
                nights = [x for x in due if by[x].get("b")]   # a day from before the rule can have two: then one of them is enough
                ok(all(said.get(x) == three[x] for x in due if x not in nights) and (not nights or any(said.get(x) == three[x] for x in nights)),
                   "%s %s %s: the %d of the day's three still ahead are in the box, each with its headline" % (lang, d, hh, len(due)))
                five = {x["id"] for x in pg["CONFIG"]["specials"]}
                sp = p.evaluate("() => [...document.querySelectorAll('#specials [data-sv]')].map(x => x.dataset.sv)")
                twice = [by[x]["title"] for x in sp if by[x].get("b") and x not in five and any(y != x and by[y].get("b") and by[y]["date"] == by[x]["date"] for y in sp)]
                ok(not twice, "%s %s %s: no stand-in is a day's second party%s" % (lang, d, hh, ": " + "; ".join(twice) if twice else ""))
                if hh == "11:00":
                    # the week's specials come first since 2026-12-30, so the first screen must show one of them AND where tonight starts
                    first, head = p.evaluate("() => ['#specials .el li,#tonight .el li', '#tonight .tn-h'].map(s => document.querySelector(s).getBoundingClientRect().bottom)")
                    ok(first <= 844 and head <= 844, "%s %s an event and the Tonight heading are on the first phone screen (they end at %d and %d of 844px)" % (lang, d, first, head))
                p.close()
        v.ctx.close()


def t_save(b, base):
    pg = page_data("en")
    ws = dt.date.fromisoformat(pg["CONFIG"]["week_start"])
    d2 = (ws + dt.timedelta(days=2)).isoformat()
    v = Visitor(b, base)
    p = v.open("%sT12:00" % ws, "/")
    p.locator('.day-tab[data-d="%s"]' % d2).click()
    hearts = p.locator('#agenda li.ev[data-d="%s"] [data-sv]' % d2)
    # the last evening event of the day, so it is still to come when they return at 5pm
    ids = [x["id"] for x in pg["WEEK"] if x["date"] == d2 and (x.get("start_time") or "") >= "19:00"]
    p.locator('#agenda [data-sv="%s"]' % ids[0]).click()
    ok(p.locator("#toast.on").count() == 1 and p.locator("#mypill").is_visible(), "saving shows a note and the Your week button")
    ok(hearts.count() > 10, "every listed event has a heart")
    p.close()
    p = v.open("%sT17:00" % d2, "/es/")
    ok(p.locator('#myweek [data-sv="%s"]' % ids[0]).count() == 1, "two days later, reopened in Spanish, the event is still saved")
    ok(p.locator('#tonight [data-sv="%s"].on' % ids[0]).count() == 1, "and it is in tonight's box at the top")
    p.locator('#myweek [data-sv="%s"]' % ids[0]).click()
    ok(p.locator("#myweek").is_hidden() and p.locator("#mypill").is_hidden(), "taking it off empties the week")
    p.locator('#tonight [data-sv]').first.click()
    p.close()
    p = v.open("%sT12:00" % (ws + dt.timedelta(days=4)), "/")
    ok(p.locator("#mypill").is_hidden(), "a night that has passed drops off by itself")
    ok(not v.errors, "no script errors %s" % v.errors[:2])
    v.ctx.close()


def t_share(b, base):
    for lang, path in PAGES.items():
        pg = page_data(lang)
        ws = dt.date.fromisoformat(pg["CONFIG"]["week_start"])
        codes = [CF.code(e["id"]) for e in pg["WEEK"]]
        ok(len(set(codes)) == len(codes), "%s %d events, %d different link codes" % (lang, len(codes), len(set(codes))))
        e = [x for x in pg["WEEK"] if x["date"] == (ws + dt.timedelta(days=4)).isoformat()][3]
        v = Visitor(b, base)
        v.ctx.add_init_script("navigator.share = (x) => { window.__shared = x; return Promise.resolve(); }")
        p = v.open("%sT12:00" % ws, path)
        p.locator('.day-tab[data-d="%s"]' % (ws + dt.timedelta(days=4)).isoformat()).click()
        p.locator("#daypicks [data-sh]").first.click()
        sh = p.evaluate("() => window.__shared")
        pid = p.locator("#daypicks [data-sh]").first.get_attribute("data-sh")
        ok(bool(sh) and CF.code(pid) in sh["url"] and path in sh["url"], "%s Send to a friend passes a link to that event" % lang)
        p.close()
        p = v.open("%sT12:00" % ws, path + "?e=" + CF.code(e["id"]))
        ok(p.locator('#fromfriend [data-sv="%s"]' % e["id"]).count() == 1 and p.evaluate(SEL) == e["date"], "%s a friend's link opens on that event and its day" % lang)
        p.locator("#fromfriend [data-saveall]").click()
        ok(p.locator('#myweek [data-sv="%s"]' % e["id"]).count() == 1, "%s and one tap saves it" % lang)
        p.close()
        p = v.open("%sT12:00" % (ws + dt.timedelta(days=6)), path + "?e=" + CF.code(e["id"]))
        ok(p.locator("#fromfriend .tn-m").count() == 1 and p.locator("#tonight .el li").count() > 0, "%s an expired link says so and shows what's on" % lang)
        p.close()
        v.ctx.close()


def t_calendar(b, base):
    for lang in PAGES:
        pg = page_data(lang)
        by = {e["id"]: e for e in pg["WEEK"]}
        raw = open(os.path.join(DOCS, "picks.ics" if lang == "en" else "es/picks.ics"), "rb").read()
        ok(all(len(x) <= 75 for x in raw.split(b"\r\n")) and b"\n" not in raw.replace(b"\r\n", b""), "%s feed lines are legal length" % lang)
        txt = raw.decode("utf-8").replace("\r\n ", "")
        evs = txt.split("BEGIN:VEVENT")[1:]
        want = sum(len(x) for x in pg["CONFIG"]["day_picks"].values())
        ok(len(evs) == want == 21, "%s %d picks in the feed, %d on the page" % (lang, len(evs), want))
        wrong = []
        for x in evs:
            e = by[re.search(r"UID:(.+)@pvgays", x).group(1)]
            m = re.search(r"DTSTART:(\d{8}T\d{6})Z", x)
            local = dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%S") - dt.timedelta(hours=6) if m else None
            if not local or local.strftime("%H:%M") != e["start_time"] or (local - dt.timedelta(hours=6)).date().isoformat() != e["date"]:
                wrong.append(e["title"])
        ok(not wrong, "%s every start time matches the listing %s" % (lang, wrong[:3]))
    v = Visitor(b, base)
    ws = page_data("en")["CONFIG"]["week_start"]
    v.ctx.add_init_script("window.open = (u) => { window.__open = u; }")
    p = v.open("%sT12:00" % ws, "/")
    p.locator("#daypicks [data-cal]").first.click()
    pid = p.locator("#daypicks [data-cal]").first.get_attribute("data-cal")
    e = {x["id"]: x for x in page_data("en")["WEEK"]}[pid]
    u = p.evaluate("() => window.__open") or ""
    s = dt.datetime.fromisoformat(e["date"] + "T" + e["start_time"]) + dt.timedelta(hours=6)
    ok("dates=" + s.strftime("%Y%m%dT%H%M%SZ") in u, "Calendar button carries the listing's start time")
    ok(p.locator('#feedcta a[href^="webcal://"]').count() == 1 and p.locator('#feedcta a[href*="calendar.google.com"]').count() == 1, "both subscribe buttons are there")
    v.ctx.close()


ENGLISH = re.compile(r"\b(tonight|tomorrow|your week|save|saved|send|friend|calendar|subscribe|see all|just started|still to come|first up)\b", re.I)


def t_spanish(b, base):
    ws = page_data("es")["CONFIG"]["week_start"]
    e = next(x for x in page_data("es")["WEEK"] if x["date"] > ws)
    v = Visitor(b, base)
    for path in ("/es/", "/es/?e=" + CF.code(e["id"]), "/es/?e=gone"):
        p = v.open("%sT19:00" % ws, path)
        p.locator("#tonight [data-sv]").first.click()
        # our own words only: event names stay as the venue wrote them
        txt = p.evaluate("""() => ['#tonight','#fromfriend','#myweek','#feedcta','#toast','#mypill','#daypicks .axs'].map(s => [...document.querySelectorAll(s)].map(n => {
            const c = n.cloneNode(true); c.querySelectorAll('.tt,.tv').forEach(x => x.remove()); return c.textContent; }).join(' ')).join(' ')""")
        hit = [m for m in ENGLISH.findall(txt.replace("Google Calendar", "")) ]
        ok(not hit, "%s new text is Spanish %s" % (path, hit[:4]))
        p.close()
    for path in ("/", "/es/"):
        p = v.open("%sT19:00" % ws, path)
        wide = p.evaluate("() => document.documentElement.scrollWidth - innerWidth")
        ok(wide <= 0, "%s nothing runs off the side of a phone (%d px over)" % (path, wide))
        small = p.evaluate("() => [...document.querySelectorAll('#tonight button,#daypicks button,#feedcta a,#tonight .tn-a')].filter(x => x.getBoundingClientRect().height < 40).length")
        ok(small == 0, "%s every new button is big enough to tap (%d too small)" % (path, small))
        p.close()
    ok(not v.errors, "no script errors on either page %s" % v.errors[:2])
    v.ctx.close()


def t_lists(b, base):
    """The drag page opens with the week's specials, once per show, and neither page keeps a night that is over (2026-12-31: Raja's opening
    looked like every other night, and at 11:30 on a Sunday night the list still began with the morning's brunches)."""
    def left(e, grace):   # the minute of its own night a row goes, as in topics.py till()
        m = re.match(r"(\d\d):(\d\d)$", e.get("start_time") or "")
        return 9999 if not m else e["till"] if e.get("till") is not None else int(m[1]) * 60 + int(m[2]) + (1440 if int(m[1]) < 6 else 0) + grace
    SEEN = """() => ({top: [...document.querySelectorAll('section.first li')].filter(x => x.offsetParent).length, tonight: (() => {
        const s = [...document.querySelectorAll('section[data-d]')].find(x => x.offsetParent);
        return s ? [s.dataset.d, [...s.querySelectorAll('li.ev')].filter(x => !x.hidden).length] : ['', 0]; })(), wide: document.documentElement.scrollWidth - innerWidth})"""
    for lang, drag, night in (("en", "/drag-shows/", "/tonight/"), ("es", "/es/shows-drag/", "/es/esta-noche/")):
        d = page_data(lang)
        rows = [e for e in d["WEEK"] if not e.get("service")]
        shows = [e for e in rows if e["category"] in ("drag", "cabaret")]
        hot = [e for e in shows if e.get("tier") == 2 and e.get("why") and not re.search(r"(?i)sold out|agotad", e.get("price") or "")]
        mon = dt.date.fromisoformat(d["CONFIG"]["week_start"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, timezone_id="America/New_York")
        ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1)"), lambda r: r.abort())
        errors = []
        for off, clock in ((0, "12:00"), (2, "18:30"), (4, "23:30"), (5, "01:30"), (6, "23:30")):
            day = mon + dt.timedelta(off)
            iso, m = (day.isoformat(), int(clock[:2]) * 60 + int(clock[3:])) if clock >= "05:00" else ((day - dt.timedelta(1)).isoformat(), 1440 + int(clock[:2]) * 60 + int(clock[3:]))
            still = lambda e, g: e["date"] > iso or (e["date"] == iso and left(e, g) >= m)
            top = len({(e["title"].lower(), e["venue"].lower()) for e in hot if still(e, 45)})
            for path, these in ((drag, shows), (night, None)):
                p = ctx.new_page()
                p.on("pageerror", lambda e: errors.append(str(e)[:200]))
                p.clock.set_fixed_time(dt.datetime.fromisoformat("%sT%s:00-06:00" % (day, clock)))
                p.goto(base + path, wait_until="domcontentloaded")
                got = p.evaluate(SEEN)
                if these is not None:
                    ok(got["top"] == top, "%s %s %s the block on top names %d special shows (%d)" % (path, day, clock, top, got["top"]))
                    want = sum(e["date"] == iso and still(e, 45) for e in these)   # a show can be joined for 45 minutes (2027-01-01)
                    ok(got["tonight"][1] == want if want else got["tonight"][0] != iso, "%s %s %s tonight lists the %d shows not over (%s)" % (path, day, clock, want, got["tonight"]))
                else:
                    over = p.evaluate("([n, m]) => [...document.querySelectorAll('li.ev[data-till]')].filter(x => x.offsetParent && (x.dataset.d < n || (x.dataset.d === n && +x.dataset.till < m))).length", [iso, m])
                    ok(over == 0, "%s %s %s nothing over is still listed (%d)" % (path, day, clock, over))
                    late = [e["title"] for e in rows if e["date"] == iso and e["category"] in ("drag", "cabaret", "music", "arts") and not still(e, 45)]
                    here = p.evaluate("() => [...document.querySelectorAll('li.ev')].filter(x => x.offsetParent && !x.closest('[hidden]')).map(x => x.closest('section').dataset.d + '|' + x.querySelector('b a').textContent)")
                    ok(not [t for t in late if iso + "|" + t in here], "%s %s %s no show that began long ago (%s)" % (path, day, clock, [t for t in late if iso + "|" + t in here][:2]))
                    want = {x["hook"] for x in d["CONFIG"]["day_picks"].get(iso, []) if x.get("hook")}
                    said = p.evaluate("n => [...document.querySelectorAll('section[data-d=\"' + n + '\"] li.pick')].filter(x => x.offsetParent).map(x => (x.querySelector('.hk') || {}).textContent || '')", iso)
                    ok(not want or all(x in want for x in said), "%s %s %s our picks say why to go (%d)" % (path, day, clock, len(said)))
                ok(got["wide"] <= 0, "%s nothing runs off the side of a phone (%d)" % (path, got["wide"]))
                p.close()
        ok(not errors, "%s no script errors %s" % (lang, errors[:2]))
        ctx.close()


def t_guides(b, base):
    """A big week that is over leaves the home page's "Big weeks ahead", and its guide says so first (2027-01-01: New Year's Eve did neither)."""
    import guides as G
    ctx = b.new_context(viewport={"width": 390, "height": 844}, timezone_id="America/Chicago")
    home = {lang: page_data(lang)["CONFIG"]["week_start"] for lang in PAGES}
    for g in G.load():
        end = dt.date.fromisoformat(G.span(g)[1])
        for lang, path in PAGES.items():
            at = lambda day, hh, where: (p := ctx.new_page(), p.clock.set_fixed_time(dt.datetime.fromisoformat("%sT%s:00-06:00" % (day, hh))), p.goto(base + where, wait_until="domcontentloaded"))[0]  # noqa: E731
            for day, hh, want in ((end, "23:00", False), (end + dt.timedelta(days=1), "03:00", False), (end + dt.timedelta(days=1), "10:00", True)):
                p = at(day, hh, "/" + G.L[lang]["base"] + g[lang]["slug"] + "/")
                ok(p.locator("#over").is_visible() == want, "%s %s %s %s: the guide %s that it is over" % (lang, g["id"], day, hh, "says" if want else "doesn't say"))
                p.close()
            if home[lang] <= end.isoformat() and (end - dt.date.fromisoformat(home[lang])).days < 6:
                for day, hh, n in ((end, "23:00", 1), (end + dt.timedelta(days=1), "10:00", 0)):
                    p = at(day, hh, path)
                    ok(p.locator('#bigweeks a[href*="%s"]' % g[lang]["slug"]).count() == n, "%s %s %s %s: %s on the home page's big weeks" % (lang, g["id"], day, hh, "still" if n else "no longer"))
                    p.close()
    ctx.close()


TESTS = {"guides": t_guides, "lists": t_lists, "day": t_day, "tonight": t_tonight, "save": t_save, "share": t_share, "calendar": t_calendar, "spanish": t_spanish}

if __name__ == "__main__":
    pick = [a for a in sys.argv[1:] if a in TESTS] or list(TESTS)
    base = serve()
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        for name in pick:
            TESTS[name](br, base)
        br.close()
    print(json.dumps({"checks": pick, "failed": len(bad)}))
    sys.exit(1 if bad else 0)
