"""What people send to our event address: calendars become ones we read every week, and their events go up the same day (2026-12-30).

  python tools/take_submissions.py --tips FOLDER              read the new links in FOLDER/inbox.json, publish what they bring
  python tools/take_submissions.py --tips FOLDER --dry-run    say what would happen, change nothing
  python tools/take_submissions.py --selftest                 no network

FOLDER is private and never in this repo. The work happens in its own copy of the live site (the folder beside this one that ends in
"-late"), so it can't trip over a half-finished edit, and nothing is pushed unless every check passes. A tip with no link (only words,
or a flyer) stays "pending_review" for the weekly review. Each link's answer is written back into the tip under "links", and
email_intake.py answers the sender from it.
"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]
LATE = os.environ.get("PV_LATE_DIR") or re.sub(r"[\\/]+$", "", HERE) + "-late"
# git-ignored files a build or a check reads; the private ones stay on this computer, in a folder git never sees
KEEP = ("data/source_ld.json", "data/ahead_cache.json", "data/ig_handle_checks.json", "social/private_names.txt", "social/*.py")
UP = ("source", "one")
PY = sys.executable


def links_of(tip):
    """The addresses a person sent, theirs only: no signatures of mail programs, no link back to us, three at most."""
    got = list((tip.get("source") or {}).get("links") or re.findall(r"https?://[^\s<>()\"']+", tip.get("body", "")))
    got += [w for w in re.findall(r"(?<![@\w./])((?:[a-z0-9-]+\.)+(?:com|org|net|mx|gay|bar|club|events?|io|co)(?:/[^\s<>()\"']*)?)", tip.get("body", "") or "", re.I)
            if not any(w.lower() in g.lower() for g in got)]
    out = []
    for u in got:
        u = u.rstrip(".,;:!?)")
        if not re.search(r"pvgays\.com|aka\.ms|google\.com/(?:maps|url)|apps\.apple|play\.google|wa\.me|get\.?outlook|mail\.|unsubscribe", u, re.I) and u not in out:
            out.append(u)
    return out[:3]


def todo(tips):
    """Tips whose links nobody has read yet, or whose events passed but couldn't go up last time."""
    return [t for t in tips if t.get("status") in ("pending_review", "accepted") and links_of(t) and t.get("tries", 0) < 3
            and not (t.get("links") and t["status"] == "pending_review")]


def git(*a, cwd=LATE, ok=True):
    r = subprocess.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if ok and r.returncode:
        raise RuntimeError("git %s: %s" % (a[0], (r.stderr or r.stdout).strip()[-300:]))
    return r.stdout.strip()


def fresh_copy():
    """Our own copy of the live site, exactly as it is on GitHub now."""
    git("fetch", "-q", "origin", "main", cwd=HERE)
    if not os.path.isdir(LATE):
        git("worktree", "add", "-q", "--detach", LATE, "origin/main", cwd=HERE)
    git("checkout", "-q", "--force", "--detach", "origin/main")
    git("clean", "-fdq", "--", "docs", "data", "cards")          # untracked files only; the ignored ones (caches) stay
    for a in [p for f in KEEP for p in glob.glob(os.path.join(HERE, *f.split("/")))]:
        b = os.path.join(LATE, os.path.relpath(a, HERE))
        if os.path.exists(a) and (not os.path.exists(b) or os.path.getmtime(a) > os.path.getmtime(b)):
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copy2(a, b)
    # The raw listings on GitHub are from an older week. The page's "Pulled <date>", its nightly shows and its end times come from
    # them, so a build here uses the ones on this computer (2026-12-30: a rebuild would have said "Pulled December 11").
    for a in glob.glob(os.path.join(HERE, "data", "week_raw", "*.json")):
        shutil.copy2(a, os.path.join(LATE, "data", "week_raw"))


def step(args, week, tips, timeout=600):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PV_WEEK_START=week, PV_TIPS=tips, PV_NO_REFRESH="1", PV_AHEAD_MAX_AGE="0.5")
    r = subprocess.run([PY] + args, cwd=LATE, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def monday():
    sys.path.insert(0, HERE)
    import week as WK
    d = WK.today_pv()
    return (d - dt.timedelta(days=d.weekday())).isoformat()


def live(titles, seconds=240):
    """Which of these titles the public page shows, once GitHub has put the push up."""
    end = time.time() + seconds
    import html
    while True:
        try:
            req = urllib.request.Request("https://pvgays.com/?t=%d" % time.time(), headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
            page = html.unescape(urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace"))
            there = [t for t in titles if t in page]
            if there or time.time() > end:
                return there
        except OSError:
            if time.time() > end:
                return []
        time.sleep(15)


def coming():
    """Every title on the months to come."""
    with open(os.path.join(LATE, "data", "ahead.json"), encoding="utf-8") as f:
        return {r["title"] for m in json.load(f)["months"] for r in m["weekly"] + m["oneoff"]}


def publish(week, tips, names):
    """Put the new calendars' events on the running week and the months to come. (ok, new titles, what happened)"""
    was = coming()
    rc, out, err = step(["community_local.py", "--lane", week], week, tips, 900)
    if rc:
        return False, [], "reading the calendars again failed: " + (err or out)[-200:]
    rc, out, err = step(["tools/add_late.py", "--week", week, "--lanes", "community", "--add", "all"], week, tips)
    if rc:
        return False, [], "adding to the week failed: " + (err or out)[-200:]
    added = [re.sub(r"\s+$", "", m.group(1)) for m in re.finditer(r"^\s*\d+\s+\d\d-\d\d \S*(?: [AP]M)?\s+(.{1,58}?)\s*\|", out, re.M)]
    print(out.splitlines()[-1] if out else "")
    step(["ahead.py"], week, tips, 900)
    added += sorted(coming() - was)
    ok, what = put_up(week, "Events people sent us: %s" % ", ".join(names)[:120], tips)
    return ok, added, what


def put_up(week, message, tips=""):
    """Rebuild the copy, run every check, push, and see the push land. (ok, what happened). tools/still_on.py uses it too."""
    rc, out, err = step(["tools/republish.py", "--week", week], week, tips, 900)
    if rc:
        return False, "a check failed: " + out[-300:]
    git("add", "-A", "docs", "data/community_sources.json", "data/week_events.json", "data/ahead.json", "data/i18n", "data/lines.json", "data/week_stats.json", "data/picks")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=LATE).returncode == 0:
        return True, "nothing changed"
    git("commit", "-q", "-m", message + "\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>")
    git("push", "-q", "origin", "HEAD:refs/heads/main")
    head = git("rev-parse", "HEAD")
    if not git("ls-remote", "origin", "refs/heads/main").startswith(head):
        return False, "the push didn't land"
    git("merge", "-q", "--ff-only", "origin/main", cwd=HERE, ok=False)      # the working copy follows when it can
    return True, "live at " + head[:7]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tips_dir = sys.argv[sys.argv.index("--tips") + 1]
    path, dry = os.path.join(tips_dir, "inbox.json"), "--dry-run" in sys.argv
    tips = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    work = todo(tips)
    if not work:
        print("submissions: 0 links to read")
        return 0
    week = monday()
    fresh_copy()
    took = []
    for t in work:
        if t["status"] == "accepted":              # passed last time but couldn't go up: the copy is new, so it goes in again
            for a in t.get("links", []):
                if a["result"] in UP:
                    step(["community_sources.py", "--add", a["url"], "--channel", "email", "--json"], week, tips_dir, 240)
                    took.append(a["name"])
            continue
        t["links"] = []
        for u in links_of(t):
            words = (t.get("subject", "") + " " + t.get("body", ""))[:600]
            rc, out, err = step(["community_sources.py", "--try" if dry else "--add", u, "--words", words, "--channel", "email", "--json"], week, tips_dir, 240)
            try:
                a = json.loads(out.splitlines()[-1])
            except (ValueError, IndexError):
                a = {"result": "held", "name": "", "url": u, "count": 0, "titles": [], "note": "reading it failed: " + (err or out)[-160:]}
            t["links"].append(a)
            print("%-7s %s | %s | %d events | %s" % (a["result"], a["name"][:50], a["url"], a["count"], a["note"]))
        if any(a["result"] in UP for a in t["links"]):
            t["status"] = "accepted"
            took += [a["name"] for a in t["links"] if a["result"] in UP]
        elif any(a["result"] == "known" for a in t["links"]):
            t["status"] = "known"
    if dry:
        return 0

    def save():
        now = {x.get("id"): x for x in json.load(open(path, encoding="utf-8"))}
        now.update({t["id"]: t for t in work})
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(json.dumps(list(now.values()), indent=2, ensure_ascii=False))
        os.replace(path + ".tmp", path)
    save()
    if not took:
        print("submissions: %d links read, nothing new to put up" % sum(len(t["links"]) for t in work))
        return 0
    ok, added, what = publish(week, tips_dir, took)
    for t in work:
        if t["status"] == "accepted":
            t["tries"] = t.get("tries", 0) + 1
            if ok:
                t.update(status="published", published_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), added=added, commit=what)
    save()
    if ok and added:
        there = live(added)
        print("on pvgays.com now: %s" % ("; ".join(there) or "NOT SEEN YET"))
    print("submissions: %s %s, %d titles the site didn't have, %s" % ("published" if ok else "NOT PUBLISHED", ", ".join(took), len(added), what))
    return 0 if ok else 1


def selftest():
    a = {"status": "pending_review", "body": "Hi! Our calendar is at www.cornerbar.com/events, thanks. Sent from https://aka.ms/ghei36", "source": {"links": ["https://aka.ms/ghei36"]}}
    b = {"status": "pending_review", "body": "Drag bingo Friday 8pm at the Eagle", "source": {"links": []}}
    ok = [("an address typed without https counts, a mail program's own link doesn't", links_of(a) == ["www.cornerbar.com/events"]),
          ("an email address is not a website", links_of({"body": "write me at maria@cornerbar.com", "source": {}}) == []),
          ("words alone wait for the weekly review", todo([a, b]) == [a]),
          ("a link that was read is not read again", todo([dict(a, links=[{"result": "held"}])]) == []),
          ("one that passed but couldn't go up is tried again, three times at most", len(todo([dict(a, status="accepted", links=[{"result": "source"}], tries=1), dict(a, status="accepted", links=[1], tries=3)])) == 1),
          ("three links at most", len(links_of({"body": " ".join("https://a%d.example.com/x" % i for i in range(9)), "source": {}})) == 3)]
    for n, g in ok:
        print("ok  " if g else "FAIL", n)
    print("take_submissions: %d of %d right" % (sum(g for _, g in ok), len(ok)))
    return 0 if all(g for _, g in ok) else 1


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
