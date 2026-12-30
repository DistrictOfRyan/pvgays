"""Can a visitor see everything at one venue? The picker, the tappable venue names, the search box and the venue link.

    python check_venue.py                 docs/ on this machine
    python check_venue.py https://pvgays.com/   the live site

Why: 2026-12-29, "if I want to look up just Palm Cabaret, I can't do that." The search box did find it, more than three
phone screens down, with no list of venues, and one typo returned nothing.
"""
import collections
import functools
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import unicodedata

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))


def key(x):  # the page's fz()
    x = "".join(c for c in unicodedata.normalize("NFKD", x or "") if not "\u0300" <= c <= "\u036f").lower()
    return re.sub(r"[^a-z0-9 ]", "", x).strip()


def serve():
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=os.path.join(HERE, "docs")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d/" % s.server_port


STATE = """() => { const vis = [...document.querySelectorAll('[data-week-event]')].filter((l) => !l.hidden && !l.closest('[hidden]'));
  return { n: vis.length, venues: [...new Set(vis.map((l) => l.dataset.v))], msg: document.querySelector('#wsearching').hidden ? '' : document.querySelector('#wsearching').textContent,
    picked: document.querySelector('#wven').value, url: location.search }; }"""


VISITS = (("en phone", "", (390, 844)), ("es phone", "es/", (390, 844)), ("en desktop", "", (1280, 900)))


def main():
    if "--only" not in sys.argv:  # three visitors side by side, so this stays under a minute
        runs = [subprocess.Popen([sys.executable, os.path.abspath(__file__), *sys.argv[1:], "--only", v[0]]) for v in VISITS]
        return max(r.wait() for r in runs)
    base = next((a for a in sys.argv[1:] if a.startswith("http")), None) or serve()
    base = base.rstrip("/") + "/"
    bad = []

    def ok(name, cond, got=""):
        print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  got %s" % (got,)))
        if not cond:
            bad.append(name)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for lang, path, vp in [v for v in VISITS if v[0] == sys.argv[sys.argv.index("--only") + 1]]:
            pg = b.new_context(viewport={"width": vp[0], "height": vp[1]}).new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)[:160]))
            pg.route(re.compile(r"google|gstatic"), lambda r: r.abort())
            pg.goto(base + path, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_selector("#wven option:nth-child(2)", state="attached")
            week = pg.evaluate("[...document.querySelectorAll('[data-week-event]')].map((l) => l.dataset.v)")
            cnt = collections.Counter(v for v in week if v)
            opts = pg.evaluate("[...document.querySelectorAll('#wven option')].slice(1).map((o) => [o.value, +o.textContent.match(/\\((\\d+)\\)$/)[1]])")
            ok(f"{lang}: the picker lists every venue with its count ({len(cnt)})", dict(map(tuple, opts)) == dict(cnt), (len(opts), len(cnt)))
            ok(f"{lang}: the list is A to Z", [re.sub(r"^(the|la|el|los|las) ", "", o[0]) for o in opts] == sorted(re.sub(r"^(the|la|el|los|las) ", "", o[0]) for o in opts))
            top, n = cnt.most_common(1)[0]
            pg.select_option("#wven", top)
            s = pg.evaluate(STATE)
            ok(f"{lang}: picking {top} shows its {n} events and nothing else", s["n"] == n and s["venues"] == [top], s)
            ok(f"{lang}: the page says so and offers the way back", str(n) in s["msg"] and pg.locator("#wvenclear").is_visible(), s["msg"])
            ok(f"{lang}: the link carries the venue", re.sub(r"\s+", "-", top) in s["url"], s["url"])  # "Palm Cabaret & Bar" leaves two spaces where the & was
            pg.locator(".day-tab:not(.zero)").nth(1).click()
            s2 = pg.evaluate(STATE)
            ok(f"{lang}: a day then narrows that venue", 0 < s2["n"] <= n and s2["venues"] == [top], s2)
            pg.locator("#wvenclear").click()
            s = pg.evaluate(STATE)
            ok(f"{lang}: every venue comes back", not s["picked"] and len(s["venues"]) > 5 and not s["url"], s)
            name = pg.locator("[data-week-event]:not([hidden]) .vnb").first
            k = name.get_attribute("data-ven")
            name.click()
            s = pg.evaluate(STATE)
            ok(f"{lang}: tapping a venue's name opens it", s["picked"] == k and s["n"] == cnt[k], (k, s))
            # the longest two-word venue name, typed backwards and with a slip
            two = max((v for v in cnt if len(v.split()) >= 2 and min(map(len, v.split()[:2])) > 5), key=len, default="")
            if two:
                a, c = two.split()[:2]
                pg.fill("#wq", c + " " + a)
                s = pg.evaluate(STATE)
                ok(f"{lang}: search finds \"{c} {a}\" in any order", two in s["venues"] and not s["picked"], s)
                pg.fill("#wq", a[:2] + a[3:] + " " + c)
                ok(f"{lang}: a typo (\"{a[:2] + a[3:]} {c}\") offers the venue", pg.evaluate(STATE)["n"] > 0 or pg.locator("#wsearching [data-ven]").count() == 1, pg.evaluate(STATE))
            pg.goto(base + path + "?venue=" + top.replace(" ", "-"), wait_until="load", timeout=60000)
            pg.wait_for_timeout(700)
            s = pg.evaluate(STATE)
            y = pg.evaluate("document.querySelector('#wtools').getBoundingClientRect().top")
            ok(f"{lang}: a venue's own link opens on it", s["picked"] == top and s["n"] == n and -5 <= y < vp[1] / 2, (s, y))
            ok(f"{lang}: nothing runs off the side", pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            ok(f"{lang}: no script errors", not errs, errs)
            if "--shots" in sys.argv:
                pg.screenshot(path=os.path.join(sys.argv[sys.argv.index("--shots") + 1], "venue-" + lang.replace(" ", "-") + ".png"))
            pg.context.close()
        b.close()
    print("PASS" if not bad else "FAILED: " + "; ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
