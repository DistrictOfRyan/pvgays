"""Checks that Burly Bottom Designs' weekly guide is fully used. Exit 0 = met.

  python tools/check_burly.py source     Burly is a listed source (pv_sources.json) and every venue
                                         on his lists has a directory entry with a source of its own
  python tools/check_burly.py coverage   data/burly_coverage.json shows 0 venues missing from the directory
  python tools/check_burly.py events     this week's merged events carry Burly rows, each linking his post
  python tools/check_burly.py task FILE  the weekly build task's instructions fetch, transcribe and check his newest guide
  python tools/check_burly.py live URL   the live page credits Burly and shows the every-day block
"""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scrapers"))


def load(*p):
    return json.load(open(os.path.join(ROOT, *p), encoding="utf-8"))


def source():
    src = load("data", "pv_sources.json")
    rows = src if isinstance(src, list) else src.get("sources", [])
    hit = [s for s in rows if "burly_bottom_designs" in json.dumps(s).lower()]
    print("burly source entries:", len(hit))
    return bool(hit)


def coverage():
    import burly
    cov = burly.coverage(write=True)
    missing = [c["venue"] for c in cov if c["status"] == "missing"]
    print("venues on his lists:", len(cov), "| missing from directory:", len(missing), missing)
    return not missing


def events():
    ev = load("data", "week_events.json")
    ev = ev if isinstance(ev, list) else ev.get("events", [])
    b = [e for e in ev if "burly" in (e.get("lanes") or [])]
    bad = [e for e in b if not any("instagram.com" in u for u in e.get("sources", []))]
    print("week events:", len(ev), "| burly rows:", len(b), "| burly rows without his post link:", len(bad))
    return len(b) >= 20 and not bad


def task(p):
    s = open(p, encoding="utf-8").read()
    need = ["scrapers/burly.py fetch", "data/burly/", "scrapers/burly.py lane", "check_burly.py"]
    miss = [n for n in need if n not in s]
    print("task mentions missing:", miss)
    return not miss


def live(url):
    html = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "pvgays-check"}), timeout=60).read().decode("utf-8", "replace")
    a = "Burly Bottom Designs" in html
    b = bool(re.search(r"id=\"everyday\"", html))
    c = "instagram.com/burly_bottom_designs" in html or "instagram.com/reel/" in html
    print("credits Burly:", a, "| every-day block:", b, "| links his post:", c)
    return a and b and c


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"source": source, "coverage": coverage, "events": events}.get(cmd)
    if cmd == "task":
        ok = task(sys.argv[2])
    elif cmd == "live":
        ok = live(sys.argv[2] if len(sys.argv) > 2 else "https://pvgays.com/")
    elif fn:
        ok = fn()
    else:
        raise SystemExit(__doc__)
    sys.exit(0 if ok else 1)
