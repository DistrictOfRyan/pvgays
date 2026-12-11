"""Acceptance checks for round 2 (2026-12-10 owner feedback: the week is too small, the page is basic and ugly,
the PV GAYS underline is off, no rainbows). Exit 0 = met.

  week      data/week_events.json: 300+ dated events Dec 14-20 2026, each with title/date/venue/url, from 6+ hosts
  live      outside check: 40 random event URLs fetched live right now, 90%+ answer 2xx/3xx
  onpage    rendered page shows every scraped event and the hero states the same number
  rainbow   no pride-stripe colors or rainbow bars anywhere in the built page
  wordmark  rendered wordmark: any rule under it is centered on the letters within 2px and spans 90%+ of them
  mobile    no sideways scroll at 390px wide
  review    an independent design reviewer (not the builder) scored the screenshots 8+/10 with verdict pass
"""
import asyncio
import json
import os
import random
import re
import sys
import urllib.parse

BASE = os.path.dirname(os.path.abspath(__file__))
PAGE = "file:///" + os.path.join(BASE, "docs", "index.html").replace("\\", "/")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import week as WK  # noqa: E402
WEEK = [d.isoformat() for d in WK.window()]


def events():
    return json.load(open(os.path.join(BASE, "data", "week_events.json"), encoding="utf-8"))


def mode_week():
    ev = events()
    good = [e for e in ev if e.get("date") in WEEK and e.get("title") and e.get("venue") and str(e.get("url", "")).startswith("http")]
    hosts = {urllib.parse.urlparse(e["url"]).hostname.replace("www.", "") for e in good}
    print(f"events {len(ev)} valid-in-week {len(good)} hosts {len(hosts)}: {sorted(hosts)}")
    return len(good) == len(ev) and len(good) >= 300 and len(hosts) >= 6


def mode_live():
    sys.path.insert(0, BASE)
    import linkcheck
    ev = events()
    urls = sorted({e["url"] for e in ev})
    random.seed()
    sample = random.sample(urls, min(40, len(urls)))
    res = [linkcheck.check(u) for u in sample]
    ok = sum(1 for r in res if r[2] == "ok")
    for r in res:
        if r[2] != "ok":
            print("  not ok:", r)
    print(f"live sample {ok}/{len(res)} ok")
    return ok / len(res) >= 0.9


async def page_eval(js, width=1440):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": width, "height": 900})
        await pg.goto(PAGE, wait_until="networkidle")
        await pg.wait_for_timeout(1200)
        out = await pg.evaluate(js)
        await b.close()
        return out


def mode_onpage():
    n = len(events())
    r = asyncio.run(page_eval("""() => ({rows: document.querySelectorAll('[data-week-event]').length,
        hero: (document.querySelector('[data-week-count]')||{}).textContent || ''})"""))
    hero_n = int(re.sub(r"\D", "", r["hero"]) or -1)
    print(f"json {n} rows {r['rows']} hero '{r['hero']}'")
    return r["rows"] == n and hero_n == n


def mode_rainbow():
    t = open(os.path.join(BASE, "docs", "index.html"), encoding="utf-8").read().lower()
    css = t.split("<script>")[0]
    hits = [c for c in ("#e40303", "#ff8c00", "#ffed00", "#008026", "#004dff", "#750787") if c in t]
    cls = re.findall(r'class="[^"]*rainbow', css)
    print("stripe colors:", hits, "rainbow classes:", len(cls))
    return not hits and not cls


def mode_wordmark():
    r = asyncio.run(page_eval("""() => {
        const wm = document.querySelector('.wordmark'); if (!wm) return {err: 'no .wordmark'};
        const spans = [...wm.querySelectorAll('span')];
        const range = document.createRange(); range.selectNodeContents(wm);
        const rects = [...range.getClientRects()].filter(r => r.width > 0);
        const left = Math.min(...rects.map(r => r.left)), right = Math.max(...rects.map(r => r.right));
        const rule = document.querySelector('.wordmark-rule');
        const ls = getComputedStyle(spans[spans.length-1] || wm).letterSpacing;
        if (!rule) return {left, right, rule: null, ls};
        const rr = rule.getBoundingClientRect();
        return {left, right, rule: [rr.left, rr.right], ls};
    }"""))
    print(r)
    if "err" in r:
        return False
    if r["rule"] is None:
        return True
    tc = (r["left"] + r["right"]) / 2
    rc = (r["rule"][0] + r["rule"][1]) / 2
    span = (r["rule"][1] - r["rule"][0]) / (r["right"] - r["left"])
    ls = r["ls"]
    trailing = 0.0 if ls in ("normal", "0px") else float(ls.replace("px", ""))
    ok = abs(tc - trailing / 2 - rc) <= 2 and span >= 0.9
    print(f"text center {tc:.1f} (trailing letter-spacing {trailing}) rule center {rc:.1f} span {span:.2f}")
    return ok


def mode_mobile():
    r = asyncio.run(page_eval("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})", 390))
    print(r)
    return r["sw"] <= r["cw"] + 1


def mode_review():
    p = os.path.join(BASE, "data", "design_review.json")
    if not os.path.exists(p):
        print("no review yet")
        return False
    r = json.load(open(p, encoding="utf-8"))
    print({k: r.get(k) for k in ("verdict", "score", "reviewer")})
    return r.get("verdict") == "pass" and float(r.get("score", 0)) >= 8 and r.get("reviewer") != "builder"


if __name__ == "__main__":
    ok = globals()["mode_" + sys.argv[1]]()
    sys.exit(0 if ok else 1)
