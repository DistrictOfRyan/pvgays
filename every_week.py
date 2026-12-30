"""The nights that are on every week, from our own past listings (2026-12-30).

data/week_history.json keeps who was listed where and on which weekday for the last eight weeks. A night is "every week"
when it was listed at the same venue on the same weekday in at least three of the last four weeks and is on this week.
topics.py makes the page from it (/every-week/ and /es/cada-semana/).

    python every_week.py --selftest
    python every_week.py --deck FOLDER     draw the pinned-post deck (both languages) from the built pages
"""
import json
import os
import sys
from datetime import date

import blocklist as BL
import happy as HH
import special as SP

HERE = os.path.dirname(os.path.abspath(__file__))
HISTORY = os.path.join(HERE, "data", "week_history.json")
NEED, OF, KEEP = 3, 4, 8
NOT_A_NIGHT = {"fitness", "classes", "food", "tour", "games", "community", "charity"}


def usable(e):
    """A night out someone could turn up to any week: no free services, happy hours, classes, or copied-forward rows."""
    return bool(not e.get("service") and not e.get("projected") and e.get("score", 0) >= 4 and e.get("category") not in NOT_A_NIGHT
                and e.get("venue") and e.get("start_time") and not HH.IS_HH.search(e.get("title") or ""))


def rows_of(events):
    return sorted({(date.fromisoformat(e["date"]).weekday(), e["venue"], e["title"]) for e in BL.keep(events) if usable(e)})


def record(week, events, path=HISTORY):
    """Write this week's listings into the history (replacing the same week), oldest weeks dropped. Returns the history."""
    try:
        h = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        h = {}
    h[week] = [list(r) for r in rows_of(events)]
    h = {k: h[k] for k in sorted(h)[-KEEP:]}
    text = "{\n" + ",\n".join(f'{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}' for k, v in h.items()) + "\n}\n"
    if not os.path.exists(path) or open(path, encoding="utf-8").read() != text:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    return h


def nights(history, week, events):
    """([this week's events that are on every week], weeks looked at, weeks needed)."""
    weeks = [k for k in sorted(history) if k <= week][-OF:]
    if len(weeks) < NEED:
        return [], len(weeks), NEED
    out, seen = [], []
    for e in sorted((e for e in events if usable(e)), key=lambda e: (e["date"], e["start_time"])):
        d, k = date.fromisoformat(e["date"]).weekday(), SP.key(e["title"], e["venue"])
        on = sum(any(r[0] == d and SP.same(k, SP.key(r[2], r[1])) for r in history[w]) for w in weeks)
        if on >= NEED and not any(a == d and SP.same(k, b) for a, b in seen):
            seen.append((d, k))
            out.append(e)
    return out, len(weeks), NEED


def selftest():
    import tempfile
    ev = lambda day, title, **kw: dict({"date": day, "venue": "The Bar", "title": title, "score": 5, "category": "drag", "start_time": "21:00"}, **kw)
    path = os.path.join(tempfile.mkdtemp(), "h.json")
    weeks = [("2026-12-07", ["2026-12-07", "2026-12-08"]), ("2026-12-14", ["2026-12-14", "2026-12-15"]), ("2026-12-21", ["2026-12-21", None]),
             ("2026-12-28", ["2026-12-28", "2026-12-29"])]
    h = {}
    for wk, (mon, tue) in weeks:
        h = record(wk, [ev(mon, "Queens Monday")] + ([ev(tue, "Twice Tuesday")] if tue else []) + [ev(mon, "Happy Hour"), ev(mon, "Meeting", service=True)], path)
    now = [ev("2026-12-28", "Queens Monday"), ev("2026-12-29", "Twice Tuesday"), ev("2026-12-30", "New Wednesday"),
           ev("2026-12-28", "Happy Hour"), ev("2026-12-29", "Queens Monday")]
    got, n, need = nights(h, "2026-12-28", now)
    names = [(e["date"], e["title"]) for e in got]
    want = [("four weeks are looked at", (n, need) == (4, 3)),
            ("a night in all four weeks is on", ("2026-12-28", "Queens Monday") in names),
            ("a night in three of four is on", ("2026-12-29", "Twice Tuesday") in names),
            ("a new night is not", all(t != "New Wednesday" for _, t in names)),
            ("another weekday does not count", ("2026-12-29", "Queens Monday") not in names),
            ("a happy hour is not a night", all(t != "Happy Hour" for _, t in names)),
            ("two weeks of history make no claim", nights({k: h[k] for k in sorted(h)[:2]}, "2026-12-14", now)[0] == [])]
    for name, ok in want:
        print("ok  " if ok else "FAIL", name)
    print("every-week selftest: %d of %d right" % (sum(ok for _, ok in want), len(want)))
    return 0 if all(ok for _, ok in want) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--deck" in sys.argv:
        import every_week_deck
        sys.exit(every_week_deck.draw(sys.argv[sys.argv.index("--deck") + 1]))
    print(__doc__)
