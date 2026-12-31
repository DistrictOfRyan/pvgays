"""Check data/big_events_plan.json, so a big-week post is never wrong or forgotten.

    python tools/big_events.py --check              print problems and exit 1, or one summary line and exit 0; then, for the posts
                                                    of the next 7 days, what has to be read again before social/event_post.py posts them
    python tools/big_events.py --due [--on DATE]    ids posting that day, and ids whose write_by falls within 7 days
    python tools/big_events.py --selftest           prove each check fails on a made-up bad row, and that the poster refuses facts
                                                    checked too long ago or before a known change (writes only to a temp folder)
"""
import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import sys
import tempfile
import types
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import event_deck as ED  # noqa: E402


def date_of(row, key):
    try:
        return dt.date.fromisoformat(row.get(key) or "")
    except (TypeError, ValueError):
        return None


def problems(posts, today, guide_of):
    """Every problem, in plain words. guide_of(name) returns the guide, or None when there is no such file."""
    out, slots = [], {}
    guides = {r["guide"]: guide_of(r["guide"]) for r in posts if r.get("guide")}
    for where, thing in [(r.get("id", "(no id)"), r) for r in posts] + [(f"guide {n}", g) for n, g in guides.items() if g]:
        for name in re.findall(r"\w+ Spinnin\b['’]?(?: \w+)?", json.dumps(thing, ensure_ascii=False)):
            if name != "Jose Spinnin Cortes":
                out.append(f"{where}: writes the DJ's name as {name!r}; it is Jose Spinnin Cortes everywhere")
    for r in posts:
        rid = r.get("id", "(no id)")
        if re_dash(json.dumps(r, ensure_ascii=False)):
            out.append(f"{rid}: has an em or en dash")
        day = date_of(r, "date")
        if not day:
            out.append(f"{rid}: date missing or not a date")
        slot = (r.get("date"), r.get("time"))
        if slot in slots:
            out.append(f"{rid}: same date and time as {slots[slot]} ({slot[0]} {slot[1]})")
        slots.setdefault(slot, rid)
        for lang in ("en", "es"):
            if not (r.get("title") or {}).get(lang, "").strip():
                out.append(f"{rid}: title missing in {lang}")
        if r.get("status") == "ready":
            guide, checked = guides.get(r.get("guide")), date_of(r, "checked")
            if not checked or checked > today:
                out.append(f"{rid}: ready, but 'checked' is {r.get('checked')!r}; it must be the day its facts were last read at the source")
            if r.get("kind") != "today":  # a festival day has no cover, and its caption writes itself
                out += [f"{rid}: no cover line ('sub') in {lang}" for lang in ("en", "es") if not (r.get("sub") or {}).get(lang, "").strip()]
                out += [f"{rid}: {p}" for p in (ED.caption_problems(r, guide) if guide else [])]
            if (r.get("guide") == "own") != (r.get("kind") in ("week", "town")):
                out.append(f"{rid}: only the kinds week and town bring their own facts (guide 'own')")
            if r.get("kind") == "town":
                out += [f"{rid}: {p}" for p in ED.town_problems(r)]
            if guide is None:
                out.append(f"{rid}: ready, but its guide {r.get('guide')!r} does not exist")
            elif r.get("kind") == "today" and day:
                for lang in ("en", "es"):
                    try:
                        listed = ED.day_lists(guide, lang)[0].get(day)
                    except ED.Fit:
                        listed = None
                    if not listed:
                        out.append(f"{rid}: the guide has no list for {day} ({lang})")
        elif r.get("status") == "planned":
            by = date_of(r, "write_by")
            if not by:
                out.append(f"{rid}: planned, but has no write_by date")
            if not (r.get("needs") or "").strip():
                out.append(f"{rid}: planned, but does not say what it needs")
            if by and day and by > day:
                out.append(f"{rid}: write_by {by} is after the post date {day}")
            if by and by < today:
                out.append(f"{rid}: still planned, and its write_by date {by} has passed")
    return out


def re_dash(s):
    return "\u2014" in s or "\u2013" in s


def due(posts, on):
    out = []
    for r in posts:
        by = date_of(r, "write_by")
        if date_of(r, "date") == on or (r.get("status") == "planned" and by and on <= by <= on + dt.timedelta(days=7)):
            out.append(r["id"])
    return out


def real_guide(name):
    try:
        return ED.load_guide(name)
    except FileNotFoundError:
        return None


def poster():
    """social/event_post.py with a stand-in for post_week, so it can neither post nor reach the network. None when it is not here
    (social/ is git-ignored)."""
    path = os.path.join(HERE, "social", "event_post.py")
    if not os.path.exists(path):
        print("skip the poster itself: social/event_post.py is not here (git-ignored), so only event_deck.stale is tried")
        return None
    fake = types.ModuleType("post_week")
    fake.SITE, fake.PV, fake.http = "https://pvgays.com/", ED.PV, lambda url: (200, b"x")
    spec = importlib.util.spec_from_file_location("event_post_selftest", path)
    mod = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {"post_week": fake}):
        spec.loader.exec_module(mod)
    return mod


def poster_cases(rows, guide_of):
    """[(name, passed, what came back)]. Every row: the first check date that may post passes, and the day before it is refused. The
    first row also: no check date, one that hasn't come yet, images drawn from another check, and no yes from the owner."""
    EP, out, one, D = poster(), [], dt.timedelta(days=1), dt.date.fromisoformat
    with tempfile.TemporaryDirectory(prefix="pvposter-") as tmp:
        def ask(r, checked, drawn=None, approved="made up by the selftest, never saved"):
            row, guide = dict(r, checked=str(checked), approved=approved), guide_of(r["guide"])
            if EP is None:
                return ED.stale(row, guide, D(row["date"]))
            folder = os.path.join(tmp, row["id"])
            os.makedirs(folder, exist_ok=True)
            names = [f"{lang}-0{i}.png" for lang in ("en", "es") for i in (1, 2)]
            meta = {"id": row["id"], "date": row["date"], "checked": drawn or row["checked"], "cards": [{"file": n} for n in names]}
            files = {n: "x" for n in names + [n[:-4] + ".jpg" for n in names]}
            for name, text in dict(files, **{"cards.json": json.dumps(meta), "caption.txt": "English\n\n·\n\nEspañol\n\n#tag"}).items():
                with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                    f.write(text)
            with mock.patch.object(ED, "load_guide", lambda gid, day=None: guide):
                return EP.checks(row, D(row["date"]), tmp)[0]

        for r in rows:
            day = D(r["date"])
            changes = [D(c["after"]) + one for c in guide_of(r["guide"]).get("changes", []) if D(c["after"]) < day]
            first = max([day - dt.timedelta(days=ED.HOLDS.get(r["kind"], 7))] + changes)
            late, good = ask(r, first - one), ask(r, first)
            hit = bool(late) and all(p.startswith("its facts were checked") for p in late) and not good
            out.append((f"{r['id']} posts with a check of {first} and not with one of {first - one}", hit, (good + late + ["nothing refused"])[0]))
        r = rows[0]
        ones = [("no check date", ask(r, ""), "no 'checked' date"), ("a check date after the post", ask(r, D(r["date"]) + one), "hasn't come yet")]
        if EP:
            ones += [("images drawn from another check", ask(r, r["date"], drawn="2026-12-01"), "draw them again"),
                     ("a good check and no yes from the owner", ask(r, r["date"], approved=""), "not approved")]
        out += [(f"refuses {name}", any(want in p for p in got), (got + ["nothing refused"])[0]) for name, got, want in ones]
    return out


def selftest():
    today = dt.date(2027, 1, 1)
    guide = {"dates": {"start": "2027-01-22", "end": "2027-01-31"},
             "changes": [{"after": "2027-01-20", "what": "The price goes up.", "url": "https://example.com/tickets"}],
             "en": {"slug": "bears", "blocks": [{"type": "h2", "id": "days", "text": "Day by day"}, {"type": "h3", "text": "Friday, January 22"},
                               {"type": "ul", "items": ["1pm: a party"]}]},
             "es": {"slug": "osos", "blocks": [{"type": "h2", "id": "dias", "text": "Día por día"}, {"type": "h3", "text": "Viernes 22 de enero"},
                               {"type": "ul", "items": ["1pm: una fiesta"]}]}}
    ready = {"id": "a", "date": "2027-01-22", "time": "08:30", "kind": "today", "guide": "g", "status": "ready", "title": {"en": "A", "es": "A"},
             "checked": "2027-01-01"}
    words = {"en": "The first party is January 22 at 1pm.\nAre you coming?\n\nDay by day: pvgays.com/guides/bears",
             "es": "La primera fiesta es el 22 de enero.\n¿Vienes?\n\nDía por día: pvgays.com/es/guias/osos"}
    wed = dict(ready, id="w", date="2027-01-20", kind="days", sub={"en": "S", "es": "S"}, caption=words)
    own, said = {"en": "pvgays.com/guides/bears", "es": "pvgays.com/es/guias/osos"}, {"url": "https://a.example/", "words": "We open", "read": "2027-01-01", "own": True}
    two = lambda s: {"en": s, "es": s}
    town = dict(wed, id="t", kind="town", guide="own", time="10:00", link=own, label=two("New in town"), sources=[said],
                cards=[{"title": two("A bar"), "items": [{"head": two("Where"), "text": two("Here")}]}])
    planned = {"id": "p", "date": "2027-02-10", "time": "09:00", "kind": "town", "status": "planned", "title": {"en": "P", "es": "P"},
               "write_by": "2027-02-01", "needs": "the program"}
    cases = [("two rows at one date and time", [ready, dict(ready, id="b")], "same date and time"),
             ("no English title", [dict(ready, title={"es": "A"})], "title missing in en"),
             ("no Spanish title", [dict(ready, title={"en": "A", "es": " "})], "title missing in es"),
             ("ready with no guide file", [dict(ready, guide="nope")], "does not exist"),
             ("today with no block for its date", [dict(ready, date="2027-01-23")], "no list for 2027-01-23"),
             ("planned with no write_by", [dict(planned, write_by="")], "no write_by"),
             ("planned with no needs", [dict(planned, needs="")], "what it needs"),
             ("write_by after the post", [dict(planned, write_by="2027-02-11")], "is after the post date"),
             ("em dash", [dict(planned, needs="a \u2014 b")], "em or en dash"),
             ("en dash", [dict(planned, title={"en": "1\u20132", "es": "P"})], "em or en dash"),
             ("write_by has passed", [dict(planned, write_by="2026-12-31")], "has passed"),
             ("no check date", [dict(ready, checked="")], "'checked' is ''"),
             ("a check date in the future", [dict(ready, checked="2027-01-02")], "'checked' is '2027-01-02'"),
             ("no cover line in Spanish", [dict(wed, sub={"en": "S"})], "no cover line ('sub') in es"),
             ("no caption", [dict(wed, caption={})], "no caption in en"),
             ("caption opens with no event", [dict(wed, caption=dict(words, en=words["en"].replace("January 22 at 1pm", "soon")))], "must name one real event"),
             ("caption opens with no question", [dict(wed, caption=dict(words, en=words["en"].replace("?", ".")))], "one short question"),
             ("caption opens with a list", [dict(wed, caption=dict(words, es="- 22 de enero.\n¿Vienes?\n\npvgays.com/es/guias/osos"))], "opens with a list"),
             ("caption with no link", [dict(wed, caption=dict(words, es=words["es"].replace("osos", "")))], "no link to its page"),
             ("town news with no source", [dict(town, sources=[])], "own page, or two different outlets"),
             ("town news on one outlet's word", [dict(town, sources=[dict(said, own=False)])], "own page, or two different outlets"),
             ("town news with a source that has no words", [dict(town, sources=[dict(said, words="")])], "without its address, its words"),
             ("town news with no cards", [dict(town, cards=[])], "no fact cards"),
             ("a festival post with its own facts", [dict(wed, guide="own", link=own)], "only the kinds week and town"),
             ("seven hashtags", [dict(wed, guide="seven")], "more than 6 hashtags"),
             ("no hashtags", [dict(wed, guide="none")], "no hashtags"),
             ("the DJ's name cut short", [dict(ready, title={"en": "Jose Spinnin", "es": "A"})], "Jose Spinnin Cortes everywhere"),
             ("the DJ's name with an accent", [dict(ready, title={"en": "José Spinnin Cortes", "es": "A"})], "Jose Spinnin Cortes everywhere")]
    of = lambda n: guide if n in ("g", "seven", "none") else {"changes": []} if n == "own" else None
    ED.TAGS.update(g="#one #two", seven="#1 #2 #3 #4 #5 #6 #7")
    failed = 0
    clean = problems([ready, wed, planned, town, dict(town, id="u", time="11:00", sources=[dict(said, own=False), dict(said, own=False, url="https://b.example/")])], today, of)
    print(f"{'ok  ' if not clean else 'FAIL'} good rows pass {clean or ''}")
    failed += bool(clean)
    for name, posts, want in cases:
        got = problems(posts, today, of)
        hit = any(want in p for p in got)
        failed += not hit
        print(f"{'ok  ' if hit else 'FAIL'} {name}: {got[0] if got else 'nothing reported'}")
    d = due([ready, planned], dt.date(2027, 1, 25)), due([ready, planned], dt.date(2027, 1, 22)), due([ready, planned], dt.date(2027, 1, 24))
    hit = d == (["p"], ["a"], [])
    failed += not hit
    print(f"{'ok  ' if hit else 'FAIL'} due: the day's rows, and write_by within 7 days {d}")
    ahead = [r for r in ED.rows() if r.get("status") == "ready" and date_of(r, "date") >= ED.today_pv()]
    posts = poster_cases([ready, wed] + ahead, lambda n: guide if n == "g" else real_guide(n))
    for name, hit, got in posts:
        failed += not hit
        print(f"{'ok  ' if hit else 'FAIL'} {name}: {got}")
    total = len(cases) + 2 + len(posts)
    print(f"selftest: {total - failed} of {total} passed")
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--due", action="store_true")
    mode.add_argument("--selftest", action="store_true")
    ap.add_argument("--on")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    posts = ED.rows()
    on = dt.date.fromisoformat(a.on) if a.on else ED.today_pv()
    if a.due:
        for rid in due(posts, on):
            print(rid)
        return 0
    found = problems(posts, on, real_guide)
    if found:
        print("\n".join(found))
        return 1
    nxt = min((r for r in posts if date_of(r, "date") >= on), key=lambda r: (r["date"], r["time"]), default=None)
    print(f"big events: {len(posts)} posts, {len({r['event'] for r in posts})} events, next "
          + (f"{nxt['date']} {nxt['title']['en']}" if nxt else "none"))
    for r in posts:
        if r.get("status") == "ready" and on <= date_of(r, "date") <= on + dt.timedelta(days=7):
            for why in ED.stale(r, real_guide(r["guide"]), on):
                print(f"before {r['id']} can post: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
