"""Which big-week posts coming up still need work before Meta can be given them. Reads only; changes nothing.

    python tools/event_ready.py [--days N] [--on 2027-01-23[T12:00]]     one line per row that needs work, with the reason
    python tools/event_ready.py --selftest                               made-up rows and dates, a temporary folder, no network

A row is looked at when it is ready, holds the owner's yes, posts within N days (2; 3 on Fridays and Saturdays, so Sunday to
Tuesday are covered) and has not already gone to Meta. It needs work when its facts must be read again (event_deck.stale, judged
on the row's date), its images were not drawn from that check, a regular night on the pinned guide changed since it was drawn, or
the images on pvgays.com are missing or not the ones here.

On Sundays from 11:00am and Mondays before 00:30am there is never anything to do: Sunday's build waits on the branch next-week,
and a push to main then would stop the site from switching to the new week at 11:10pm.

Exit codes are the task runner's precheck contract: 0 = there is work, 3 = nothing to do, anything else (1) = broken.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import event_deck as ED  # noqa: E402

FOLDER = os.path.join(HERE, "docs", "cards", "events")
LOG = os.path.join(HERE, "logs", "posted.json")
BASE = "https://pvgays.com/cards/events/"
WORK, NOTHING, BROKEN = 0, 3, 1


def quiet(now):
    """Sunday from 11am to Monday 00:30: the new week is waiting to go up, so nothing may be pushed."""
    return (now.weekday() == 6 and now.time() >= dt.time(11, 0)) or (now.weekday() == 0 and now.time() < dt.time(0, 30))


def reach(now):
    return 3 if now.weekday() in (4, 5) else 2


def with_meta(row, now, log):
    """Every post of this row is posted, or held by Meta with its time already past."""
    at = dt.datetime.fromisoformat(f"{row['date']}T{row['time']}")
    for group in (("en", "es") if row["kind"] in ED.TWO_POSTS else ("all",)):
        for channel in ("facebook", "instagram"):
            rec = log.get(f"{row['id']}:{group}:{channel}")
            if not rec or (rec.get("held") and not rec.get("url") and at > now):
                return False
    return True


def fetch(url):
    """(HTTP code, bytes). Raises OSError when the site can't be reached at all."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Cache-Control": "no-cache"}), timeout=15) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def nights_now():
    import every_week_deck
    return every_week_deck.made_from()


def not_drawn(row, folder, nights=nights_now):
    """(why the images here are not the row's, or "", [file names])."""
    d = os.path.join(folder, row["id"])
    try:
        with open(os.path.join(d, "cards.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return "not drawn yet", []
    if not os.path.exists(os.path.join(d, "caption.txt")):
        return "drawn without a caption", []
    if meta.get("id") != row["id"] or meta.get("date") != row["date"]:
        return "the images belong to another row or date", []
    if meta.get("checked") != row.get("checked"):
        return f"drawn from the check of {meta.get('checked')}, and 'checked' is {row.get('checked')} now", []
    if row.get("kind") == "week" and meta.get("from") != nights():
        return "a regular night changed since it was drawn", []
    names = [n for c in meta.get("cards", []) for n in (c["file"], c["file"][:-4] + ".jpg")]
    gone = [n for n in names if not os.path.exists(os.path.join(d, n))]
    if gone or not names:
        return f"images missing here: {', '.join(gone[:3]) or 'all'}", []
    return "", names


def not_public(row, names, folder, get):
    def one(name):
        code, raw = get(f"{BASE}{row['id']}/{name}")
        if code != 200:
            return f"{name} is not on pvgays.com (HTTP {code})"
        with open(os.path.join(folder, row["id"], name), "rb") as f:
            return "" if hashlib.sha1(raw).digest() == hashlib.sha1(f.read()).digest() else f"{name} on pvgays.com is not the file here"
    with ThreadPoolExecutor(8) as box:
        bad = [x for x in box.map(one, names) if x]
    return f"{bad[0]}" + (f" (and {len(bad) - 1} more)" if len(bad) > 1 else "") if bad else ""


def work(rows, now, days, folder, guide_of, get, log, nights=nights_now):
    """([lines], broken) for the rows that need work."""
    lines, broken = [], []
    today = now.date()
    for row in sorted(rows, key=lambda r: (r["date"], r["time"])):
        if row.get("status") != "ready" or not str(row.get("approved") or "").strip():
            continue
        when = dt.date.fromisoformat(row["date"])
        if not today <= when <= today + dt.timedelta(days=days) or with_meta(row, now, log):
            continue
        rid = row["id"]
        try:
            facts = ED.stale(row, guide_of(row.get("guide") or ""), when)
            if str(row.get("checked") or "") > str(today):
                facts.append(f"'checked' says {row['checked']}, which hasn't come yet")
            drawn, names = not_drawn(row, folder, nights)
            if facts:
                lines.append(f"{rid}: read the facts again: {'; '.join(facts)}" + (f" | images: {drawn}" if drawn else ""))
            elif drawn:
                lines.append(f"{rid}: draw it: {drawn}")
            else:
                web = not_public(row, names, folder, get)
                if web:
                    lines.append(f"{rid}: publish it: {web}")
        except Exception as ex:
            broken.append(f"{rid}: could not be checked: {type(ex).__name__} {ex}")
    return lines, broken


def run(now, days, rows, folder=FOLDER, guide_of=ED.load_guide, get=fetch, log=None, nights=nights_now):
    if quiet(now):
        print("NO WORK: Sunday from 11am to Monday 00:30, the new week is waiting to go up and nothing is pushed")
        return NOTHING
    if log is None:
        log = {}
        if os.path.exists(LOG):
            with open(LOG, encoding="utf-8") as f:
                log = json.load(f)
    days = reach(now) if days is None else days
    lines, broken = work(rows, now, days, folder, guide_of, get, log, nights)
    for line in lines + broken:
        print(line)
    if lines:
        return WORK
    if broken:
        return BROKEN
    print(f"NO WORK: nothing approved and ready in the next {days} days needs anything")
    return NOTHING


def selftest():
    import contextlib
    import io
    results = []
    tmp = tempfile.mkdtemp(prefix="pvready_")
    guide = {"changes": []}
    sat = dt.datetime(2027, 1, 23, 9, 0)

    def row(rid="r", date="2027-01-25", checked="2027-01-23", **more):
        return dict({"id": rid, "date": date, "time": "08:30", "kind": "today", "guide": "g", "status": "ready",
                     "approved": "yes, made up by the selftest", "checked": checked}, **more)

    def draw(r, checked=None):
        d = os.path.join(tmp, r["id"])
        os.makedirs(d, exist_ok=True)
        meta = {"id": r["id"], "date": r["date"], "checked": checked or r["checked"], "from": "these nights", "cards": [{"file": "en-01.png"}]}
        for name, text in (("cards.json", json.dumps(meta)), ("caption.txt", "x"), ("en-01.png", "p"), ("en-01.jpg", "j")):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        return r

    def web(url):
        with open(os.path.join(tmp, url[len(BASE):]), "rb") as f:
            return 200, f.read()

    def offline(url):
        raise OSError("no network")

    def ask(r, now=sat, get=web, days=None, log=None, g=guide, nights="these nights"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = run(now, days, [r], tmp, lambda name: g, get, log or {}, lambda: nights)
        return rc, out.getvalue().strip()

    def case(name, got, rc, want=""):
        ok = got[0] == rc and want in got[1]
        results.append(ok)
        print(f"{'ok  ' if ok else 'FAIL'} {name}: exit {got[0]} {got[1][:110]}")

    good = draw(row())
    case("fresh facts, drawn and public: nothing to do", ask(good), NOTHING, "NO WORK")
    case("facts checked too long before the post", ask(row(checked="2027-01-20")), WORK, "read the facts again")
    change = {"changes": [{"after": "2027-01-24", "what": "The price goes up.", "url": "https://example.com"}]}
    case("a change between the check and the post", ask(good, g=change), WORK, "this changes after 2027-01-24")
    case("a check date that hasn't come", ask(row(checked="2027-01-25")), WORK, "hasn't come yet")
    case("not drawn", ask(row("new")), WORK, "draw it: not drawn yet")
    case("drawn from another check", ask(draw(row("old"), "2027-01-10")), WORK, "drawn from the check of 2027-01-10")
    pinned = draw(row("pinned", kind="week"))
    case("the pinned guide, no night changed: nothing to do", ask(pinned), NOTHING, "NO WORK")
    case("a night on the pinned guide changed after it was drawn", ask(pinned, nights="other nights"), WORK, "draw it: a regular night changed")
    held = {f"pinned:{g}:{c}": {"held": "2027-01-25T08:30:00"} for g in ("en", "es") for c in ("facebook", "instagram")}
    case("the same when Meta already holds it", ask(pinned, nights="other nights", log=held), WORK, "draw it: a regular night changed")
    case("another kind of post never asks for the nights", ask(good, nights=None), NOTHING, "NO WORK")
    case("images missing on the site", ask(good, get=lambda u: (404, b"")), WORK, "is not on pvgays.com (HTTP 404)")
    case("images on the site differ", ask(good, get=lambda u: (200, b"other")), WORK, "is not the file here")
    case("the site can't be reached: broken", ask(good, get=offline), BROKEN, "could not be checked")
    case("no yes from the owner: not looked at", ask(row("new", approved="")), NOTHING)
    case("a planned row: not looked at", ask(row("new", status="planned")), NOTHING)
    done = {f"new:all:{c}": {"url": "u"} for c in ("facebook", "instagram")}
    case("already posted: not looked at", ask(row("new"), log=done), NOTHING)
    held = {f"new:all:{c}": {"held": "2027-01-25T08:30:00"} for c in ("facebook", "instagram")}
    case("held for later and no longer drawn here: still listed", ask(row("new"), log=held), WORK, "not drawn yet")
    far = row("new", date="2027-01-26", checked="2027-01-23")
    case("Saturday looks 3 days ahead, to Tuesday", ask(far), WORK, "new:")
    case("Wednesday looks only 2 days ahead", ask(row("new", date="2027-01-23"), now=dt.datetime(2027, 1, 20, 9, 0)), NOTHING, "next 2 days")
    monday = row("new", date="2027-01-25", checked="2027-01-23")
    case("Sunday 10:59am still works", ask(monday, now=dt.datetime(2027, 1, 24, 10, 59)), WORK)
    case("Sunday 11am: nothing", ask(monday, now=dt.datetime(2027, 1, 24, 11, 0)), NOTHING, "new week")
    case("Monday 00:29: nothing", ask(monday, now=dt.datetime(2027, 1, 25, 0, 29)), NOTHING, "new week")
    case("Monday 00:30 works again", ask(monday, now=dt.datetime(2027, 1, 25, 0, 30)), WORK)
    print(f"event_ready selftest: {sum(results)} of {len(results)} passed")
    return 0 if all(results) else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int)
    ap.add_argument("--on", help="a Vallarta date, with an optional time: 2027-01-23 or 2027-01-23T12:00 (8am when left out)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.selftest:
        return selftest()
    try:
        if not a.on:
            now = dt.datetime.now(ED.PV).replace(tzinfo=None)
        else:
            now = dt.datetime.fromisoformat(a.on if len(a.on) > 10 else a.on + "T08:00")
        return run(now, a.days, ED.rows())
    except Exception as ex:
        print(f"BROKEN: {type(ex).__name__}: {ex}")
        return BROKEN


if __name__ == "__main__":
    sys.exit(main())
