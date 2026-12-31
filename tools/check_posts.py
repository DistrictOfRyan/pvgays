"""Every dated event somebody put in data/venue_posts.json by hand reaches the site in its own week. (A weekly row there may give
way: Coco's Tuesday tribute is off the night its own calendar has another show.)

Those rows were read on the host's own page, so nothing may drop them on the way. On 2026-12-30 the weekly merge would have
dropped 23 of them, weeks later and without a word: its filters are for listings nobody has looked at.

  python tools/check_posts.py          every week that has such an event, from this one on (about two seconds)
"""
import collections
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scrapers")]
import venue_sites  # noqa: E402
import week as WK  # noqa: E402


def lost(monday):
    """The hand-read events of one week that the merge would leave out."""
    days = [monday + dt.timedelta(days=i) for i in range(7)]
    want = [e for e in venue_sites.posted(days) if e["date"] >= WK.today_pv().isoformat() and not e["recurring_from_schedule"]]
    if not want:
        return 0, []
    with tempfile.TemporaryDirectory() as tmp:
        raw, out = os.path.join(tmp, "raw"), os.path.join(tmp, "merged.json")
        os.makedirs(raw)
        json.dump({"lane": "venue_sites", "events": want}, open(os.path.join(raw, "venue_sites.json"), "w", encoding="utf-8"), ensure_ascii=False)
        r = subprocess.run([sys.executable, "merge_week.py"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, PV_WEEK_START=monday.isoformat(), PV_RAW_DIR=raw, PV_MERGED_OUT=out,
                                    PYTHONIOENCODING="utf-8", PV_NO_REFRESH="1"))
        if r.returncode:
            return len(want), ["merge_week.py failed for %s: %s" % (monday, (r.stderr or r.stdout)[-300:])]
        have = collections.defaultdict(set)
        for e in json.load(open(out, encoding="utf-8")):
            have[e["date"]] |= set(e["sources"]) | {e["url"]}
    return len(want), ["%s  %s at %s" % (e["date"], e["title"], e["venue"]) for e in want if e["url"] not in have[WK.night_of(e["date"], e.get("start_time"))]]   # a 4 AM party is filed under the night it ends


def main():
    rows = json.load(open(os.path.join(ROOT, "data", "venue_posts.json"), encoding="utf-8"))["rows"]
    dates = [dt.date.fromisoformat(x) for r in rows for x in r.get("dates", [])]
    weeks = sorted({d - dt.timedelta(days=d.weekday()) for d in dates if d >= WK.today_pv()})
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(lost, weeks))
    bad = [x for _, b in got for x in b]
    for x in bad:
        print("LOST", x)
    print("check_posts: %d hand-read events in %d weeks, %d would not reach the site" % (sum(n for n, _ in got), len(weeks), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
