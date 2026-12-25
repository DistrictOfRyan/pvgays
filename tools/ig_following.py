#!/usr/bin/env python
"""Read the full list of accounts one Instagram account follows, using the saved @pvgayslife session.

Built 2026-12-16. Out & About PV (@outandaboutpv) follows the businesses and community groups that run events in
Puerto Vallarta, and the owner asked for every one of them to be in the scrape. Instagram's JSON "friendships"
endpoints answer 404 to a web session now (see social/ig_grow.py), so this does what a person does: open the
profile, open its Following window and scroll it to the end. It only reads; it follows nobody.

    python tools/ig_following.py [--account outandaboutpv]
Writes data/ig_watch/following_<account>.json (gitignored) with the count Instagram shows and every handle read.
Exit 0 = read everything Instagram listed (or the list is under 28 days old), 1 = stopped short of the shown count,
3 = session ended (run social/ig_login.py), 4 = Instagram showed a limit or check page, or social/ig_grow.py is cooling
off (stop; the watch uses the list as last read). Runs at most once every 28 days unless --force.
"""
import datetime as dt, json, os, random, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(os.path.expanduser("~"), ".pvgays-social", "ig_state.json")
ME = "pvgayslife"
HANDLE_RE = re.compile(r"^/([A-Za-z0-9_.]{2,30})/$")
NOT_PROFILES = {"explore", "accounts", "reels", "direct", "p", "stories", "popular", "about", "legal", "web", "developer", ME}
BLOCK_WORDS = ("try again later", "we restrict certain activity", "action blocked", "we limit how often",
               "your account has been temporarily", "confirm it's you", "help us confirm")


class Stop(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


def check(pg):
    if "/accounts/login" in pg.url:
        raise Stop(3, "Instagram sent us to the login page")
    if "/challenge" in pg.url or "/auth_platform" in pg.url:
        raise Stop(4, "Instagram opened a check page: " + pg.url[:80])
    body = (pg.evaluate("() => document.body.innerText") or "").lower()
    for w in BLOCK_WORDS:
        if w in body:
            raise Stop(4, "Instagram says: " + w)
    return body


def count_of(text):
    """'1,234 following' / '1.2K following' -> int (approximate for K/M)."""
    m = re.search(r"([\d.,]+)\s*([KkMm]?)\s*following", text or "")
    if not m:
        return None
    n = float(m.group(1).replace(",", ""))
    return int(n * (1000 if m.group(2).lower() == "k" else 1000000 if m.group(2).lower() == "m" else 1))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    acct = sys.argv[sys.argv.index("--account") + 1].lstrip("@").lower() if "--account" in sys.argv else "outandaboutpv"
    # 2026-12-16: this scroll of @outandaboutpv's 4,118 follows finished at 08:01, and at 08:33 Instagram hid @pvgayslife
    # behind "Confirm you're human" (180 days to confirm). A two-day-old account scrolling thousands of rows reads as a bot.
    # So: never while social/ig_grow.py is cooling off, and at most once every 28 days (the list barely moves week to
    # week; ig_follow_sources.py works from the last list). --force overrides the 28 days, never the cool-off.
    ledger_path = os.path.join(os.path.dirname(STATE), "ig_follows.json")
    try:
        until = json.load(open(ledger_path, encoding="utf-8")).get("cooldown_until")
    except (OSError, ValueError):
        until = None
    if until and dt.datetime.now(dt.timezone.utc) < dt.datetime.fromisoformat(until):
        print("COOLING OFF until %s (see %s); not reading. The watch uses the list as last read." % (until, ledger_path))
        return 4
    out = os.path.join(ROOT, "data", "ig_watch", "following_%s.json" % acct)
    if os.path.exists(out) and "--force" not in sys.argv:
        age = (dt.datetime.now() - dt.datetime.fromtimestamp(os.path.getmtime(out))).days
        if age < 28:
            print("RECENT: following_%s.json is %d days old (refresh every 28 days at most; --force to override)." % (acct, age))
            return 0
    if not os.path.exists(STATE):
        print("SESSION ENDED: no saved @%s session. Run: python social/ig_login.py" % ME)
        return 3
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        ctx = b.new_context(storage_state=STATE, viewport={"width": 1280, "height": 900}, locale="en-US")
        pg = ctx.new_page()
        users = {}  # handle -> what Instagram's own Following responses say about it (name, private, verified, id)

        def grab(resp):
            if "friendships" not in resp.url and "graphql" not in resp.url:
                return
            try:
                data = resp.json()
            except Exception:
                return
            stack = [data]
            while stack:
                x = stack.pop()
                if isinstance(x, dict):
                    if isinstance(x.get("username"), str) and ("full_name" in x or "is_private" in x):
                        users[x["username"].lower()] = {"name": x.get("full_name") or "", "private": bool(x.get("is_private")),
                                                        "verified": bool(x.get("is_verified")), "id": str(x.get("pk") or x.get("id") or "")}
                    stack.extend(x.values())
                elif isinstance(x, list):
                    stack.extend(x)

        pg.on("response", grab)
        try:
            pg.goto("https://www.instagram.com/accounts/edit/", wait_until="domcontentloaded")
            pg.wait_for_timeout(3500)
            check(pg)
            if '"username":"%s"' % ME not in pg.content():
                raise Stop(3, "the saved session is not signed in as @" + ME)
            pg.goto("https://www.instagram.com/%s/" % acct, wait_until="domcontentloaded")
            pg.wait_for_timeout(4000)
            check(pg)
            header = pg.evaluate("() => (document.querySelector('header') || document.body).innerText")
            shown = count_of(header)
            link = pg.locator("a[href='/%s/following/']" % acct).first
            if link.count() == 0:
                link = pg.locator("header").get_by_text(re.compile(r"\bfollowing\b", re.I)).first
            if link.count() == 0:
                raise Stop(2, "no Following link on @%s's profile (private account?)" % acct)
            link.click()
            pg.wait_for_timeout(4000)
            dlg = pg.locator("div[role=dialog]").last
            if dlg.count() == 0:
                raise Stop(2, "the Following window did not open")
            found, stale = [], 0
            for i in range(1200):
                hrefs = dlg.evaluate("d => [...d.querySelectorAll('a[href^=\"/\"]')].map(a => a.getAttribute('href'))")
                before = len(found)
                for x in hrefs:
                    m = HANDLE_RE.match(x or "")
                    h = m.group(1).lower() if m else ""
                    if h and h not in NOT_PROFILES and h != acct and h not in found:
                        found.append(h)
                for h in users:
                    if h not in found and h != acct and h not in NOT_PROFILES:
                        found.append(h)
                if shown and len(found) >= shown:
                    break
                stale = stale + 1 if len(found) == before else 0
                if stale >= 6:
                    break
                dlg.evaluate("d => { const s = [...d.querySelectorAll('div')].find(e => e.scrollHeight > e.clientHeight + 20 "
                             "&& /(auto|scroll)/.test(getComputedStyle(e).overflowY)); if (s) s.scrollTop = s.scrollHeight; }")
                pg.wait_for_timeout(random.uniform(1400, 2400))
                if i % 10 == 9:
                    check(pg)
                    print("  read %d so far" % len(found), flush=True)
        except Stop as ex:
            print("STOPPED: %s" % ex)
            return ex.code
        finally:
            b.close()
    out = os.path.join(ROOT, "data", "ig_watch")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "following_%s.json" % acct)
    json.dump({"account": acct, "read_at": dt.datetime.now().isoformat(timespec="seconds"), "shown_count": shown,
               "read_count": len(found), "handles": found,
               "profiles": {h: users[h] for h in found if h in users}}, open(path, "w", encoding="utf-8"), indent=1)
    print("@%s: Instagram shows %s following, read %d (%d with name/private flags) -> %s"
          % (acct, shown, len(found), sum(1 for h in found if h in users), os.path.relpath(path, ROOT)))
    return 0 if shown is None or len(found) >= shown else 1


if __name__ == "__main__":
    sys.exit(main())
