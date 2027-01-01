"""Checks on the directory's reach (data/pv_master.json).

  python tools/check_directory.py live-count N        at least N live entries (not closed, dormant or history)
  python tools/check_directory.py areas N              every area outside the Zona Romantica has at least N live entries
  python tools/check_directory.py daypasses N          at least N live entries that say how to get a day pass
  python tools/check_directory.py sources SINCE        every entry added on or after SINCE (YYYY-MM-DD) has a source that loads
  python tools/check_directory.py live URL N           the published page carries at least N live entries
  python tools/check_directory.py links                every website/instagram/facebook field is a URL of the right site
                                                       (2026-12-11: notes sat in Facebook fields and showed as broken links,
                                                       and '@handle' values never showed at all)
  python tools/check_directory.py over                 no live entry only names dates that have passed (2026-12-31: a December 30 concert, a
                                                       November resort week and an exhibition that ended in June were still listed).
                                                       Give it "until": its last day, or take the old date out of "when"
"""
import datetime as dt, json, os, re, sys, urllib.request, concurrent.futures as cf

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


DAY = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2})(?:\s*(?:-|to|and|&)\s*(?:[A-Z][a-z]+ )?(\d{1,2}))?,? (20\d\d)")
# a past date that says when something began, was announced or was last read is no expired event
FINE = re.compile(r"(?i)\b(since|like its|open(?:ed|s)?|first|last (?:held|run)|each|every|annual|edition|began|post(?:ed)?|as of|named|installed|went live|listed|debut|from|revived|instagram|"
                  r"set to start|(?:satur|sun|mon|tues|wednes|thurs|fri)days|closed|ran)\b")


def over(m, today=None):
    """The live entries whose "when" only names days that have passed."""
    today, out = today or dt.date.today(), []
    for e in live(m):
        days = [dt.date(int(y), "jan feb mar apr may jun jul aug sep oct nov dec".split().index(mo.lower()) + 1, int(b or a)) for mo, a, b, y in DAY.findall(e.get("when") or "")]
        if days and max(days) < today and not e.get("until") and not FINE.search(e["when"]):
            out.append(e)
    return out


MONTHS = "january february march april may june july august september october november december".split()
UNTIL = re.compile(r"(?i)\b(?:through|until|till|good to|next:)\s+(%s)[a-z]*\.?\s+(\d{1,2})(?!\d)(?:,?\s+(20\d\d))?" % "|".join(m[:3] for m in MONTHS))
HOURS_IN = re.compile(r"(?i)\d\s*(?:am|pm)\b[^.;]{0,12}\bin\s+(%s)\b(?!\s+20\d\d)" % "|".join(MONTHS))


def ended(m, today=None):
    """Prices, hours and a "Next:" that were only good until a day or a month that is over: "US$205 through Dec 31, 2026", "5 to 9pm in
    December" (both still up on January 1, 2027). [(name, field, words)]"""
    today, out = today or dt.date.today(), []
    num = lambda s: next(i for i, x in enumerate(MONTHS, 1) if x.startswith(s.lower()[:3]))
    for e in live(m):
        for k in ("when", "price", "description"):
            v = str(e.get(k) or "")
            for h in UNTIL.finditer(v):
                mo, d = num(h[1]), int(h[2])
                y = int(h[3]) if h[3] else today.year - (1 if mo > today.month + 3 else 0)
                if 1 <= d <= 28 + (mo != 2) * 2 + (mo in (1, 3, 5, 7, 8, 10, 12)) and today - dt.timedelta(days=200) < dt.date(y, mo, d) < today and not e.get("until"):
                    out.append((e["name"], k, h[0]))
            out += [(e["name"], k, h[0]) for h in HOURS_IN.finditer(v) if k == "when" and 1 <= (today.month - num(h[1])) % 12 <= 4]
    return out


def main():
    cmd = sys.argv[1]
    m = master()
    if cmd == "over":
        bad = over(m)
        for e in bad:
            print("  %-60s %s" % (e["name"][:60], e["when"][:110]))
        gone = ended(m)
        for name, field, words in gone:
            print("  %-60s %s: %s" % (name[:60], field, words))
        print("live entries whose dates have all passed:", len(bad), "| prices or hours that have ended:", len(gone)); return not bad and not gone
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
