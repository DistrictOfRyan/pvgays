"""Checks on the directory's reach (data/pv_master.json).

  python tools/check_directory.py live-count N        at least N live entries (not closed, dormant or history)
  python tools/check_directory.py areas N              every area outside the Zona Romantica has at least N live entries
  python tools/check_directory.py daypasses N          at least N live entries that say how to get a day pass
  python tools/check_directory.py sources SINCE        every entry added on or after SINCE (YYYY-MM-DD) has a source that loads
  python tools/check_directory.py live URL N           the published page carries at least N live entries
  python tools/check_directory.py links                every website/instagram/facebook field is a URL of the right site
                                                       (2026-12-11: notes sat in Facebook fields and showed as broken links,
                                                       and '@handle' values never showed at all)
"""
import json, os, re, sys, urllib.request, concurrent.futures as cf

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
from areas import AREAS  # noqa: E402
# sites that refuse scripts but load in a browser; a source there counts when another check confirms the place
BOT_WALLS = ("instagram.com", "facebook.com", "outandaboutpv.com", "tripadvisor.", "opentable.", "expedia.", "booking.com")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}


def master():
    return json.load(open(os.path.join(ROOT, "data", "pv_master.json"), encoding="utf-8"))


def live(m):
    return [e for e in m if e["status"] not in ("closed", "dormant") and e["kind"] != "history"]


def loads(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=25)
        return u, r.status < 400
    except Exception as ex:
        return u, False


def main():
    cmd = sys.argv[1]
    m = master()
    if cmd == "live-count":
        n = len(live(m)); need = int(sys.argv[2])
        print("live entries:", n, "need", need); return n >= need
    if cmd == "areas":
        need = int(sys.argv[2]); c = {a: 0 for a in AREAS}
        for e in live(m):
            if e.get("area") in c:
                c[e["area"]] += 1
        short = {a: n for a, n in c.items() if a != "Zona Romantica" and n < need}
        print(json.dumps(c, ensure_ascii=False)); print("areas under", need, ":", short); return not short
    if cmd == "daypasses":
        need = int(sys.argv[2])
        dp = [e for e in live(m) if re.search(r"day pass|day-pass|daypass|pase de dia", (e.get("day_pass") or "") + " " + e.get("when", "") + " " + e.get("price", ""), re.I)]
        print("live entries with day-pass details:", len(dp), "need", need); return len(dp) >= need
    if cmd == "sources":
        since = sys.argv[2]
        new = [e for e in m if (e.get("added") or "") >= since]
        urls = {u for e in new for u in e["sources"] if not any(w in u for w in BOT_WALLS)}
        with cf.ThreadPoolExecutor(16) as ex:
            ok = dict(ex.map(loads, urls))
        browser = json.load(open(os.path.join(ROOT, "data", "source_checks.json"), encoding="utf-8")) if os.path.exists(os.path.join(ROOT, "data", "source_checks.json")) else {}
        bad = [e["name"] for e in new if not any(ok.get(u) or u in browser for u in e["sources"])]
        print("entries added since", since, ":", len(new), "| with no source that loads:", len(bad), bad[:20]); return not bad
    if cmd == "links":
        rules = {"website": r"^https?://", "instagram": r"^https?://(www\.)?instagram\.com/[A-Za-z0-9_.]+/?$",
                 "facebook": r"^https?://([a-z]+\.)?(facebook|fb)\.com/"}
        bad = [(e["name"], k, str(e[k])[:60]) for e in m for k, rx in rules.items() if e.get(k) and not re.match(rx, str(e[k]), re.I)]
        for b in bad:
            print("  %-40s %-9s %s" % b)
        print("link fields checked on", len(m), "entries | malformed:", len(bad)); return not bad
    if cmd == "live":
        url, need = sys.argv[2], int(sys.argv[3])
        html = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read().decode("utf-8", "replace")
        data, _ = json.JSONDecoder().raw_decode(html.split("const DATA = ", 1)[1])
        n = len([e for e in data if e["status"] not in ("closed", "dormant") and e["kind"] != "history"])
        print("live page entries:", len(data), "| live:", n, "need", need); return n >= need
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
