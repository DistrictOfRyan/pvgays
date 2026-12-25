"""Acceptance checks for round 3 (2026-12-11 owner ask: "build out the site with everything you've learned, make it
look highly professional and very PV, use the images you made yesterday"). Exit 0 = met.

  features  rendered page: papel picado across the hero, the seahorse mark in the top bar, the day's three picks,
            all nine of this week's cards in the gallery (each image file on disk), an apple-touch-icon
  agenda    every scraped event is in the agenda; nothing is folded (The owner 2026-12-11: "I don't think we should have
            the Show more and Show fewer on the site... it hides some events"), so the opening day shows every one of
            its events, All week shows the whole week, there is no fold button; search reaches across the whole week
  errors    no page errors or console errors at desktop (1440) or phone (390) width
  build     the last run_week.py build passed every stage and check, and ran after the last template/app/builder edit
  live      https://pvgays.com/ serves the new page (papel picado + gallery) and its card thumbnails and touch icon load
"""
import asyncio
import json
import os
import re
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
# Served over http, as the live site is: from file:// the page's root-relative image paths ("/img/...") cannot load,
# and those misses read as console errors the real site never has (2026-12-12, round 10).
def _serve():
    import functools, http.server, socketserver, threading
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    s = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(Q, directory=os.path.join(BASE, "docs")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_address[1]}/"
PAGE = _serve()
sys.path.insert(0, BASE)
import week as WK  # noqa: E402


async def run_page(js, width=1440, actions=None):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": width, "height": 900}, is_mobile=width < 600)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
        pg.on("console", lambda m: errs.append("console %s: %s" % (m.type, m.text)) if m.type == "error" else None)
        await pg.goto(PAGE, wait_until="networkidle")
        await pg.wait_for_timeout(900)
        out = await pg.evaluate(js) if js else None
        if actions:
            out = await actions(pg, out)
        await b.close()
        return out, errs


def mode_features():
    js = """() => {
      const papel = document.querySelector('.hero svg.papel');
      const imgs = [...document.querySelectorAll('#gallery img')].map(i => i.getAttribute('src'));
      return {
        flags: papel ? papel.querySelectorAll('g.flag').length : 0,
        mark: !!document.querySelector('.topbar .brand svg'),
        picks: document.querySelectorAll('#daypicks .dpick').length,
        imgs,
        touch: (document.querySelector('link[rel=apple-touch-icon]') || {}).getAttribute ? document.querySelector('link[rel=apple-touch-icon]').getAttribute('href') : null,
        eotw: !!document.querySelector('#eotw .eotw'),
      };
    }"""
    r, _ = asyncio.run(run_page(js))
    # the gallery adds a ?v= stamp so phones refetch new cards; the file on disk has no query (2026-12-11)
    missing = [s for s in r["imgs"] if not os.path.exists(os.path.join(BASE, "docs", s.split("?")[0]))]
    touch_ok = bool(r["touch"]) and os.path.exists(os.path.join(BASE, "docs", r["touch"]))
    print({k: v for k, v in r.items() if k != "imgs"}, "gallery", len(r["imgs"]), "missing files", missing, "touch file", touch_ok)
    return r["flags"] >= 10 and r["mark"] and r["picks"] == 3 and len(r["imgs"]) == 9 and not missing and touch_ok and r["eotw"]


def mode_agenda():
    n = len([e for e in json.load(open(os.path.join(BASE, "data", "week_events.json"), encoding="utf-8"))
             if WK.window()[0].isoformat() <= e["date"] <= WK.window()[-1].isoformat()])
    vis = "() => [...document.querySelectorAll('[data-week-event]')].filter(li => li.offsetParent !== null).length"

    async def act(pg, first):
        out = dict(first)
        out["day"] = await pg.evaluate("""() => { const d = document.querySelector('.day-tab[aria-selected=true]').dataset.d;
            const mine = [...document.querySelectorAll('[data-week-event]')].filter(li => li.dataset.d === d);
            return [mine.length, mine.filter(li => li.offsetParent !== null).length]; }""")
        # the agenda itself never hides rows behind a "show more"; the directory's per-section "Show all" buttons are by design
        out["fold_buttons"] = await pg.evaluate("""() => [...document.querySelectorAll('#week button')].filter(b => b.offsetParent !== null &&
            /show (more|fewer|all)|ver (m[aá]s|menos)/i.test(b.innerText)).length""")
        await pg.click('.day-tab[data-d=""]')
        await pg.wait_for_timeout(300)
        out["all_week"] = await pg.evaluate(vis)
        # A pick of this week from another day than the one the page opens on. It was the word "lenchas", a pick of the week
        # of December 14, so this check could not pass in any later week (2026-12-24).
        await pg.click('.day-tab[data-d]:not([data-d=""])')
        out["pick"] = await pg.evaluate("""() => { const d = document.querySelector('.day-tab[aria-selected=true]').dataset.d;
            const li = [...document.querySelectorAll('[data-week-event][data-pick]')].find(x => x.dataset.d !== d);
            const t = li && (li.querySelector('.title') || li); return t ? t.textContent.trim().split(/\\s+/).slice(0, 3).join(' ') : ''; }""")
        await pg.fill("#wq", out["pick"] or "no pick on another day")
        await pg.wait_for_timeout(300)
        out["pick_found"] = await pg.evaluate("() => [...document.querySelectorAll('[data-week-event][data-pick]')].filter(li => li.offsetParent !== null).length")
        return out
    r, _ = asyncio.run(run_page("() => ({total: document.querySelectorAll('[data-week-event]').length})", actions=act))
    print("events json", n, r)
    return (r["total"] == n and r["day"][0] >= 10 and r["day"][0] == r["day"][1] and r["fold_buttons"] == 0
            and r["all_week"] == n and r["pick_found"] >= 1)


def mode_errors():
    bad = []
    for w in (1440, 390):
        _, errs = asyncio.run(run_page("() => 0", width=w))
        errs = [e for e in errs if "fonts.g" not in e and "google-analytics" not in e]  # offline fonts and the analytics beacon are not page faults
        print(w, errs[:5])
        bad += errs
    return not bad


def mode_build():
    p = os.path.join(BASE, "logs", WK.week_start().isoformat(), "summary.json")
    if not os.path.exists(p):
        print("no build summary")
        return False
    s = json.load(open(p, encoding="utf-8"))
    built = time.mktime(time.strptime(s["at"], "%Y-%m-%d %H:%M")) + 60
    newest = max(os.path.getmtime(os.path.join(BASE, f)) for f in ("template.html", "app.js", "build_site.py", "site_files.py"))
    print({k: s.get(k) for k in ("at", "failed", "events")}, "built after last edit:", built >= newest)
    return not s["failed"] and built >= newest


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (pvgays check)", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read()


def mode_live():
    st, _, body = get("https://pvgays.com/?v=%d" % time.time())
    html = body.decode("utf-8", "replace")
    thumbs = re.findall(r'src="(cards/[^"?]+\.webp)(?:\?[^"]*)?"', html)
    touch = re.search(r'rel="apple-touch-icon" href="([^"]+)"', html)
    ok = st == 200 and 'class="papel' in html and 'id="gallery"' in html and len(thumbs) == 9 and touch
    print("page", st, "papel", 'class="papel' in html, "gallery", 'id="gallery"' in html, "thumbs", len(thumbs), "touch", bool(touch))
    if not ok:
        return False
    for u in thumbs + [touch.group(1)]:
        s, ct, b = get("https://pvgays.com/" + u)
        print(" ", u, s, ct, len(b))
        if s != 200 or not ct.startswith("image/") or len(b) < 2000:
            return False
    return True


if __name__ == "__main__":
    sys.exit(0 if globals()["mode_" + sys.argv[1]]() else 1)
