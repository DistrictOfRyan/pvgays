"""The nights that are on every week, from our own past listings (2026-12-30).

data/week_history.json keeps who was listed where and on which weekday for the last eight weeks. A night is "every week"
when it was listed at the same venue on the same weekday in at least three of the last four weeks and is on this week.
topics.py makes the page from it (/every-week/ and /es/cada-semana/).

What is on almost every night is told once, at the top. After that each weekday shows only the nights that belong to it, and theatre
runs get their own list, because they end. The first version printed the same go-go show under all seven days (2026-12-30).

    python every_week.py --selftest
    python every_week.py --deck FOLDER [2027-01-05]     draw the pinned-post deck (both languages) from the built pages, as of that day
"""
import json
import os
import re
import sys
from datetime import date

import blocklist as BL
import happy as HH
import special as SP

HERE = os.path.dirname(os.path.abspath(__file__))
HISTORY = os.path.join(HERE, "data", "week_history.json")
NEED, OF, KEEP = 3, 4, 8
# "New Year's Eve dinner and drag at The Top" stood in for the bar's Thursday drag show and came out as an "every Thursday" thing (2026-12-30)
HOLIDAY = re.compile(r"(?i)new year|\bnye\b|a\u00f1o nuevo|fin de a\u00f1o|christmas|x-?mas|navid|posada|halloween|muertos|thanksgiving|bearsgiving|valentin|easter|pascua")
NOT_A_NIGHT = {"fitness", "classes", "food", "tour", "games", "community", "charity"}


def usable(e):
    """A night out someone could turn up to any week: no free services, happy hours, classes, or copied-forward rows."""
    return bool(not e.get("service") and not e.get("projected") and e.get("score", 0) >= 4 and e.get("category") not in NOT_A_NIGHT
                and e.get("venue") and e.get("start_time") and not HH.IS_HH.search(e.get("title") or ""))


def rows_of(events):
    return sorted({(date.fromisoformat(e["date"]).weekday(), e["venue"], e["title"]) for e in BL.keep(events) if usable(e)})


def with_week(week, events, path=HISTORY):
    """The history with this week's listings in it (replacing the same week), oldest weeks dropped. Writes nothing."""
    try:
        h = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        h = {}
    h[week] = [list(r) for r in rows_of(events)]
    return {k: h[k] for k in sorted(h)[-KEEP:]}


def record(week, events, path=HISTORY):
    """Write this week's listings into the history (see with_week). Returns the history."""
    h = with_week(week, events, path)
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
    for e in sorted((e for e in events if usable(e) and not HOLIDAY.search(e["title"])), key=lambda e: (e["date"], e["start_time"])):
        d, k = date.fromisoformat(e["date"]).weekday(), SP.key(e["title"], e["venue"])
        on = sum(any(r[0] == d and SP.same(k, SP.key(r[2], r[1])) for r in history[w]) for w in weeks)
        if on >= NEED and not any(a == d and SP.same(k, b) for a, b in seen):
            seen.append((d, k))
            out.append(e)
    return out, len(weeks), NEED




FACTS = os.path.join(HERE, "data", "regular_nights.json")


def facts(lang="en", path=FACTS):
    """{night: (who goes, what it costs, when to show up, short name, line)}. The first three only while a source says so: each row
    keeps the address and the exact words, tools/check_regular_nights.py reads them again every week, and what is gone is not printed."""
    try:
        rows = json.load(open(path, encoding="utf-8"))["nights"]
    except (OSError, ValueError, KeyError):
        rows = []
    out = {}
    for r in rows:
        lapsed = {f["field"] for f in r.get("facts") or [] if f.get("gone")}
        out[name_key(r["title"], r["venue"])] = tuple("" if k in lapsed else r[lang].get(k) or "" for k in ("who", "cost", "arrive", "name", "line"))
    return out


def left_out(path=FACTS):
    """Listed every week and still not a night to walk into: a private booking, or one the bar's own schedule doesn't have. Each says why."""
    try:
        return {name_key(r["title"], r["venue"]) for r in json.load(open(path, encoding="utf-8")).get("skip", [])}
    except (OSError, ValueError):
        return set()


MOST = 4  # on this many weekdays or more it is an almost-every-night thing
DAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "es": ["lunes", "martes", "mi\u00e9rcoles", "jueves", "viernes", "s\u00e1bado", "domingo"]}


def name_key(title, venue):
    """One night by its exact name, however it is hyphenated. A looser match made one party of a bar's three pool parties."""
    return re.sub(r"[^a-z0-9]", "", SP.fold(title)), SP.key(title, venue)[1]


def weekdays(history, week, title, venue):
    """The weekdays a regular night was listed on in at least two of the last four weeks. Two, because a holiday week gives a
    nightly show another name: New Year's 2027 had Paco's Ranch down as "Monday to Thursday" when it plays every night."""
    weeks, k = [w for w in sorted(history) if w <= week][-OF:], name_key(title, venue)
    return [d for d in range(7) if sum(any(r[0] == d and name_key(r[2], r[1]) == k for r in history[w]) for w in weeks) >= 2]


def split(rows, history, week, on_stage, skip=None):
    """rows from nights() as (almost every night, {weekday: that day's own nights}). Theatre runs are left out: on_stage(e) says so."""
    most, own, seen, skip = [], {d: [] for d in range(7)}, set(), left_out() if skip is None else skip
    for e in rows:
        if on_stage(e) or name_key(e["title"], e["venue"]) in skip:
            continue
        d, k = date.fromisoformat(e["date"]).weekday(), name_key(e["title"], e["venue"])
        days = sorted(set(weekdays(history, week, e["title"], e["venue"])) | {d})
        if len(days) < MOST:
            own[d].append(dict(e, days=days))
        elif k not in seen:
            seen.add(k)
            most.append(dict(e, days=days))
    most.sort(key=lambda e: ("24" + e["start_time"][2:]) if e["start_time"] < "05:00" else e["start_time"])
    return most, own


def day_words(days, lang="en", evening=True):
    """[3, 4, 5, 6, 0] -> 'Thursday to Monday'; six days -> 'Every night but Tuesday'; seven -> 'Every night'."""
    N, days = DAYS[lang], sorted(set(days))
    every = ("Every night" if evening else "Every day") if lang == "en" else ("Todas las noches" if evening else "Todos los d\u00edas")
    if len(days) == 7:
        return every
    if len(days) == 6:
        out = N[next(d for d in range(7) if d not in days)]
        return f"{every} but {out}" if lang == "en" else f"{every} menos el {out}"
    first = [d for d in days if (d - 1) % 7 not in days]
    if len(first) == 1 and len(days) >= 3:
        a, b = N[first[0]], N[(first[0] + len(days) - 1) % 7]
        return f"{a} to {b}" if lang == "en" else f"De {a} a {b}"
    names = [N[d] for d in days]
    text = names[0] if len(names) == 1 else ", ".join(names[:-1]) + (" and " if lang == "en" else " y ") + names[-1]
    return text[0].upper() + text[1:]


def selftest():
    import tempfile
    ev = lambda day, title, **kw: dict({"date": day, "venue": "The Bar", "title": title, "score": 5, "category": "drag", "start_time": "21:00"}, **kw)
    path = os.path.join(tempfile.mkdtemp(), "h.json")
    weeks = [("2026-12-07", ["2026-12-07", "2026-12-08"]), ("2026-12-14", ["2026-12-14", "2026-12-15"]), ("2026-12-21", ["2026-12-21", None]),
             ("2026-12-28", ["2026-12-28", "2026-12-29"])]
    h = {}
    for wk, (mon, tue) in weeks:
        h = record(wk, [ev(mon, "Queens Monday")] + ([ev(tue, "Twice Tuesday")] if tue else []) + [ev(mon, "Happy Hour"), ev(mon, "Meeting", service=True)], path)
    now = [ev("2026-12-28", "Queens Monday New Year's Eve Party", start_time="20:00"), ev("2026-12-28", "Queens Monday"), ev("2026-12-29", "Twice Tuesday"), ev("2026-12-30", "New Wednesday"),
           ev("2026-12-28", "Happy Hour"), ev("2026-12-29", "Queens Monday")]
    got, n, need = nights(h, "2026-12-28", now)
    names = [(e["date"], e["title"]) for e in got]
    want = [("four weeks are looked at", (n, need) == (4, 3)),
            ("a night in all four weeks is on", ("2026-12-28", "Queens Monday") in names),
            ("a night in three of four is on", ("2026-12-29", "Twice Tuesday") in names),
            ("a holiday party standing in for it is not", all("New Year" not in t for _, t in names)),
            ("a new night is not", all(t != "New Wednesday" for _, t in names)),
            ("another weekday does not count", ("2026-12-29", "Queens Monday") not in names),
            ("a happy hour is not a night", all(t != "Happy Hour" for _, t in names)),
            ("two weeks of history make no claim", nights({k: h[k] for k in sorted(h)[:2]}, "2026-12-14", now)[0] == [])]
    wk = lambda title, days, venue="The Bar", t="21:00": [ev("2026-12-%02d" % (28 + d) if d < 4 else "2027-01-%02d" % (d - 3), title, venue=venue, start_time=t) for d in days]
    rows = wk("Hot Go-gos", range(7), t="18:00") + wk("Drag Show", [0, 3, 4, 5, 6]) + wk("Foam Pool Party", [4]) + wk("Naked Pool Party", [5]) + wk("A Tribute", [1], "The Stage")
    hist = {w: [[date.fromisoformat(e["date"]).weekday(), e["venue"], e["title"].replace("Go-gos", "Gogos")] for e in rows] for w in ("2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28")}
    hist["2026-12-28"] = [r for r in hist["2026-12-28"] if not (r[2] == "Hot Gogos" and r[0] > 3)]  # a holiday weekend under another name
    most, own = split(rows, hist, "2026-12-28", lambda e: e["venue"] == "The Stage")
    want += [("a nightly show is told once", [(e["title"], len(e["days"])) for e in most] == [("Hot Go-gos", 7), ("Drag Show", 5)]),
             ("two pool parties stay two", [e["title"] for d in (4, 5) for e in own[d]] == ["Foam Pool Party", "Naked Pool Party"]),
             ("a theatre run is not a regular night", not own[1]),
             ("day words", [day_words(x) for x in ([0, 3, 4, 5, 6], range(7), [0, 1, 2, 3, 5, 6], [1, 4], [2])]
              == ["Thursday to Monday", "Every night", "Every night but Friday", "Tuesday and Friday", "Wednesday"]),
             ("day words in Spanish", [day_words(x, "es") for x in ([0, 1, 2, 3], range(7), [1, 4])] == ["De lunes a jueves", "Todas las noches", "Martes y viernes"])]
    f = os.path.join(os.path.dirname(path), "f.json")
    say = {"who": "Everyone", "cost": "Free", "arrive": "At nine", "name": "Drag"}
    json.dump({"nights": [{"title": "Drag Show", "venue": "The Bar", "en": say, "es": say, "facts": [{"field": "cost", "gone": "2027-01-10"}, {"field": "who"}]}],
               "skip": [{"title": "Drag Show", "venue": "The Bar"}]}, open(f, "w", encoding="utf-8"))
    left = split(rows, hist, "2026-12-28", lambda e: False, left_out(f))[0]
    want += [("a price its page no longer has is not printed", facts("en", f)[name_key("Drag Show", "The Bar")] == ("Everyone", "", "At nine", "Drag", "")),
             ("what is not a night to walk into is left out", [e["title"] for e in left] == ["Hot Go-gos"])]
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
        sys.exit(every_week_deck.draw(*sys.argv[sys.argv.index("--deck") + 1:][:2]))
    print(__doc__)
