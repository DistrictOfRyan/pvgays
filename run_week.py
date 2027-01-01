"""One command for the weekly PV Gays build. Nothing here posts or sends anything.

  python run_week.py              scrape all three lanes, merge, draft picks if none exist, build site + cards, run checks
  python run_week.py --no-scrape  rebuild from the data already on disk (after editing data/picks/<monday>.json)
  python run_week.py --publish    also commit docs/ and push it, only if every check passed. A week that has not started goes
                                  to the branch next-week, and .github/workflows/new-week.yml puts it up at 11:10pm on Sunday

Week: the Monday after today in Puerto Vallarta, or PV_WEEK_START=YYYY-MM-DD / --start YYYY-MM-DD.
Logs go to logs/<monday>/. Exit code 0 only when every check passed.
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import week as WK  # noqa: E402

START = WK.week_start().isoformat()
os.environ["PV_WEEK_START"] = START  # every child script builds the same week
os.environ["PYTHONIOENCODING"] = "utf-8"
LOG = os.path.join(HERE, "logs", START)
os.makedirs(LOG, exist_ok=True)
PY = sys.executable
SCRAPERS = ["ggv", "venues", "aggregators"]
MIN_EVENTS = 150  # a normal winter week has 350+; under 150 means a source broke, so nothing is published


def run(name, args, timeout=1800):
    t0 = time.time()
    with open(os.path.join(LOG, name + ".log"), "w", encoding="utf-8") as f:
        rc = subprocess.call([PY] + args, cwd=HERE, stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
    tail = open(os.path.join(LOG, name + ".log"), encoding="utf-8", errors="replace").read().strip().splitlines()[-1:]
    print(f"{'ok  ' if rc == 0 else 'FAIL'} {name:<14} {time.time() - t0:5.0f}s  {tail[0][:150] if tail else ''}")
    return rc


def scrape():
    procs = {}
    for s in SCRAPERS:
        f = open(os.path.join(LOG, "scrape_" + s + ".log"), "w", encoding="utf-8")
        procs[s] = (subprocess.Popen([PY, os.path.join("scrapers", s + ".py")], cwd=HERE, stdout=f, stderr=subprocess.STDOUT), f)
    bad = []
    for s, (p, f) in procs.items():
        rc = p.wait(timeout=2400)
        f.close()
        raw = os.path.join(HERE, "data", "week_raw", s + ".json")
        n = len(json.load(open(raw, encoding="utf-8")).get("events", [])) if os.path.exists(raw) else 0
        days = {e["date"] for e in json.load(open(raw, encoding="utf-8")).get("events", [])} if n else set()
        ok = rc == 0 and n > 0 and all(d >= START for d in days)
        print(f"{'ok  ' if ok else 'FAIL'} scrape {s:<11} rc={rc} rows={n} days={len(days)}")
        if not ok:
            bad.append(s)
    return bad


def refresh_runs():
    """A theatre that can't be read keeps its last good list and the build goes on, but says so out loud."""
    try:
        ok = run("runs", ["runs.py", "--refresh"], timeout=600) == 0
    except subprocess.TimeoutExpired:
        ok = False
    if not ok:
        print("!!! SHOW CALENDARS NOT RE-READ: opening and last-date labels come from the last good data/runs.json. See",
              os.path.join(LOG, "runs.log"))


def edit_days():
    """Which three lead each day, each with a headline that says why to go, in both languages (2026-12-31, the owner: "it looks like we're
    still just posting bar events. The posts ... are very dry and boring"). The editor lives outside this repo and writes
    data/daily/<date>.json, which the daily stories read too. Without it, or when it can't finish a day, the drafted three stay. Once a
    person has called the picks final nothing here touches them."""
    ed, p = os.path.join(HERE, "social", "editor.py"), os.path.join(HERE, "data", "picks", START + ".json")
    if not os.path.exists(ed) or not os.path.exists(p) or json.load(open(p, encoding="utf-8")).get("status") == "final":
        return {}
    try:
        run("editor", [ed, START], timeout=2400)
    except subprocess.TimeoutExpired:
        print("!!! THE EDITOR RAN OUT OF TIME: the days it did not reach keep the drafted three. See", os.path.join(LOG, "editor.log"))
    return {"edited": run("edited", ["picks.py", "--edited"])}


def main():
    print(f"PV Gays week {START} ({WK.label()})")
    results = {}
    if "--no-scrape" not in sys.argv:
        bad = scrape()
        if bad:
            print("a scraper failed (%s); fix it before building, logs in %s" % (", ".join(bad), LOG))
            return 2
    # Burly Bottom Designs' weekly list: his own transcription for this week if there is one,
    # otherwise only what his last two lists both show. Runs after the scrapers so it can leave
    # a venue to its own calendar.
    results["burly"] = run("burly", [os.path.join("scrapers", "burly.py"), "lane", "--week", START])
    # Teatro Vallarta and 60-odd venues' and party makers' public Facebook event pages, no login (2026-12-30). A Facebook that
    # answers less than usual fails this step, and the build goes on with what it had.
    results["town"] = run("town", [os.path.join("scrapers", "town.py"), "--week", START], timeout=600)
    # Venues whose own website posts a weekly schedule (the Eagle first). Light, so it runs every build.
    results["venue_sites"] = run("venue_sites", [os.path.join("scrapers", "venue_sites.py"), "--week", START])
    # Calendars people sent us, each read again every week so nobody sends one twice (data/community_sources.json, 2026-12-30)
    results["community"] = run("community", ["community_local.py", "--lane", START], timeout=900)
    # Months at a glance: what the venues' own calendars already have, from the day after this week to four months out (cached 3 days)
    results["ahead"] = run("ahead", ["ahead.py"])
    refresh_runs()  # the theatres' own run dates, before the merge drops wrong-night rows and the labels are written (2026-12-30)
    results["merge"] = run("merge", ["merge_week.py"])
    # what is special and what runs every week: Act2PV's show list, then remember this week for the next one (2026-12-25)
    results["special"] = run("special", ["special.py", "--refresh", "--save"])
    week = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
    inweek = [e for e in week if START <= e["date"] <= WK.window()[-1].isoformat()]
    print(f"     week has {len(inweek)} events in {START}..{WK.window()[-1]} (of {len(week)})")
    if len(inweek) < MIN_EVENTS:
        print(f"FAIL only {len(inweek)} events; a normal week has 350+. Not building.")
        return 3
    # what each show's own page says, before anybody chooses or writes (2027-01-01): the editor had only the calendar's two lines, because these pages
    # were read when the site was built, after him. A tribute whose page names Oye Como Va was sold with "no English required"
    results["own_pages"] = run("own_pages", ["own_page.py"], timeout=900)
    # which language each night is in (2027-01-01): each language's pages, slides and stories have their own picks. Two readers are asked, and only
    # what both say is known. The second one lives outside this repo; without him only what a listing says itself counts
    reader = os.path.join(HERE, "social", "second_reader.py")
    results["spoken"] = run("spoken", ["spoken.py"], timeout=600)
    if os.path.exists(reader):
        results["spoken_second"] = run("spoken_second", [reader], timeout=1500)
    if not os.path.exists(os.path.join(HERE, "data", "picks", START + ".json")):
        results["picks"] = run("picks", ["picks.py", "--draft"])
    results.update(edit_days())
    # who goes, the cost and when to show up on the regular nights: every source read again, and what it no longer says is taken off
    results["regular_nights"] = run("regular_nights", [os.path.join("tools", "check_regular_nights.py"), "--mark"])
    results["check_picks"] = run("check_picks", ["picks.py", "--check", "--start", START])  # no weekly show leads over a special
    results["site"] = run("site", ["build_site.py"])
    results["cards"] = run("cards", ["build_cards.py"])
    results["render"] = run("render", ["render_cards.py"], timeout=600)
    for mode in ("files", "data", "fit", "copy", "live"):
        results["check_" + mode] = run("check_" + mode, ["check_cards.py", mode], timeout=1200)
    # the Spanish set: same picks, same checks (the live check reads the same listing pages, so it runs once)
    os.environ["PV_LANG"] = "es"
    results["cards_es"] = run("cards_es", ["build_cards.py"])
    results["render_es"] = run("render_es", ["render_cards.py"], timeout=600)
    for mode in ("files", "data", "fit", "copy"):
        results["check_%s_es" % mode] = run("check_%s_es" % mode, ["check_cards.py", mode], timeout=600)
    os.environ.pop("PV_LANG")
    results["check_site"] = run("check_site", ["check_v2.py", "week"])
    results["check_topics"] = run("check_topics", ["topics.py", "--check"], timeout=300)  # tonight, bars, drag, beach, 2027, hotels in both languages (2026-12-24)
    results["check_privacy"] = run("check_privacy", ["privacy.py", "--check"])  # Facebook reads this page for the posting app (2027-01-01)
    results["check_submit"] = run("check_submit", ["submit.py", "--check"])  # how venues send us their calendar (2026-12-30)
    results["check_lost"] = run("check_lost", ["lost_page.py", "--check"])  # an old link leads to this week, not to an error page (2026-12-31)
    results["check_nights"] = run("check_nights", ["week.py", "--selftest"])  # which night a 4 AM party belongs to, and until when a party is on (2026-12-31)
    results["check_guide_lines"] = run("check_guide_lines", [os.path.join("scrapers", "burly.py"), "selftest"])  # "open bar until 1" is no event at 1pm (2026-12-31)
    results["check_months"] = run("check_months", ["ahead.py", "--selftest"])  # the week of January 4 keeps January 11 to 31 (2026-12-31)
    results["check_spoken"] = run("check_spoken", ["spoken.py", "--selftest"])  # "en inglés" only where two readers agree (2027-01-01)
    results["check_menu"] = run("check_menu", ["site_nav.py", "--check"])  # one menu, the same words on every page (2026-12-30)
    results["check_women"] = run("check_women", ["lesbian.py", "--check"])  # the women's page: its sections, sources and dates (2026-12-30)
    results["check_sticky"] = run("check_sticky", ["check_sticky.py"], timeout=600)  # tonight, saving, sharing, calendar feed (2026-12-23)
    results["check_venue"] = run("check_venue", ["check_venue.py"], timeout=300)  # everything at one venue, by picker, name, search and link (2026-12-29)
    results["check_season"] = run("check_season", [os.path.join("tools", "check_season.py")])  # no holiday look or word outlives its holiday (2026-12-28)
    results["check_posts"] = run("check_posts", [os.path.join("tools", "check_posts.py")])  # no event read by hand gets lost on its way to its own week (2026-12-30)
    results["check_anonymous"] = run("check_anonymous", [os.path.join("tools", "check_anonymous.py")])  # no public file names the owner (2026-12-24)
    picks = json.load(open(os.path.join(HERE, "data", "picks", START + ".json"), encoding="utf-8"))
    if picks.get("status") == "draft":
        print("NOTE picks are still the automatic draft: rewrite the pitches and set status to final before publishing")
    failed = [k for k, v in results.items() if v != 0]
    json.dump({"week_start": START, "results": results, "failed": failed, "picks_status": picks.get("status"),
               "events": len(inweek), "at": time.strftime("%Y-%m-%d %H:%M")},
              open(os.path.join(LOG, "summary.json"), "w"), indent=1)
    for line in subprocess.run([PY, os.path.join("tools", "magazine_watch.py")], cwd=HERE, capture_output=True, text=True, timeout=90).stdout.splitlines():
        print("MAGAZINES", line)  # NEW ISSUE = read it and compare every bar and event with the directory (2026-12-24)
    if failed:
        print("FAILED:", ", ".join(failed), "| logs:", LOG)
        return 1
    if "--publish" in sys.argv:
        if picks.get("status") != "final":
            print("not publishing: picks file is not final")
            return 4
        return publish()
    print("all checks passed; nothing published (pass --publish to push docs/)")
    return 0


def where(today=None):
    """main once the week has started, next-week before that: on 2026-12-27 a noon build took Sunday night off the site."""
    return "main" if START <= (today or WK.today_pv()).isoformat() else "next-week"


def wait_minutes(now=None):
    """How long GitHub should hold the waiting week: until 3 minutes before 11:10pm on the Sunday before it. new-week.yml
    waits out the rest to the second. GitHub allows 0 to 43,200 minutes."""
    up = dt.datetime.combine(dt.date.fromisoformat(START), dt.time(23, 10), WK.PV_TZ) - dt.timedelta(days=1)
    return min(43200, max(0, int((up - (now or dt.datetime.now(WK.PV_TZ))).total_seconds() // 60) - 3))


def clear_files(folder):
    """Last week's slides go, folders stay: cards/events/ holds the big events' own slideshows, and removing a folder as if it were a
    file would have stopped the publish of January 10, 2027 halfway (found in a rehearsal on 2026-12-30)."""
    for f in os.listdir(folder):
        if os.path.isfile(os.path.join(folder, f)):
            os.remove(os.path.join(folder, f))


def publish():
    # the cards live in docs/cards/ so the site can show this week's deck; PNGs only, the HTML stays local
    dst = os.path.join(HERE, "docs", "cards")
    os.makedirs(dst, exist_ok=True)
    clear_files(dst)
    for f in sorted(os.listdir(os.path.join(HERE, "cards"))):
        if f.startswith("pv-gays-0") and f.endswith(".png"):
            shutil.copy2(os.path.join(HERE, "cards", f), dst)
    dst_es = os.path.join(HERE, "docs", "es", "cards")  # the Spanish set, shown on /es/
    os.makedirs(dst_es, exist_ok=True)
    clear_files(dst_es)
    for f in sorted(os.listdir(os.path.join(HERE, "cards", "es"))):
        if f.startswith("pv-gays-0") and f.endswith(".png"):
            shutil.copy2(os.path.join(HERE, "cards", "es", f), dst_es)
    subprocess.check_call([PY, "site_files.py"], cwd=HERE)
    subprocess.check_call(["git", "add", "-A", "docs", "data/picks", "data/week_events.json", "data/week_stats.json", "data/i18n", "data/ahead.json",
                           "data/seen", "data/act2_season.json", "data/special_checks.json",
                           "data/runs.json", "data/event_notes.json", "data/week_history.json", "data/getting_there.json", "data/community_sources.json", "data/spoken.json"], cwd=HERE)
    if subprocess.call(["git", "diff", "--cached", "--quiet"], cwd=HERE) == 0:
        print("nothing changed since the last build")
    else:
        subprocess.check_call(["git", "commit", "-q", "-m", "Week of %s\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>" % WK.label()], cwd=HERE)
    branch = where()
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    if subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/" + branch], cwd=HERE, text=True).startswith(head):
        print("already on", branch)  # GitHub is holding this same build: a new timer could end that wait early
        return 0
    if branch == "next-week":  # the push below starts the run that puts it up, so the timer is set first
        subprocess.check_call(["gh", "api", "-X", "PUT", "repos/{owner}/{repo}/environments/new-week", "-F",
                               "wait_timer=%d" % wait_minutes(), "--silent"], cwd=HERE)
        print("GitHub holds it for", wait_minutes(), "minutes")
    subprocess.check_call(["git", "push", "-q", "origin", "HEAD:refs/heads/" + branch], cwd=HERE)
    print("published:" if branch == "main" else "waiting on next-week, goes up Sunday 11:10pm:",
          subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=HERE).decode().strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
