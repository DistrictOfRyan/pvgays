"""Rebuild the running week from the lists on disk, both languages, and run every check. Reads no outside site, publishes nothing.

  python tools/republish.py --week 2026-12-28 [--guides]

run_week.py is for a new week: it reads every source again. This is for one change to the week that is already up. About 40 seconds.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def go(name, args, log, lang="", timeout=600):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PV_NO_REFRESH="1")
    env.pop("PV_LANG", None)
    if lang:
        env["PV_LANG"] = lang
    p = os.path.join(log, name + ".log")
    with open(p, "w", encoding="utf-8") as f:
        try:
            rc = subprocess.run([PY] + args, cwd=HERE, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            rc = 124
    last = [x for x in open(p, encoding="utf-8", errors="replace").read().splitlines() if x.strip()][-1:]
    return name, rc, (last or [""])[0][:140]


def rebuild(week, guides=False):
    """(ok, lines). Everything that can run side by side does."""
    os.environ["PV_WEEK_START"] = week
    log, out = tempfile.mkdtemp(prefix="republish_"), []
    first = go("site", ["build_site.py"], log)
    out.append(first)
    if first[1]:
        return False, out

    def cards(lang):
        a = go("cards_" + (lang or "en"), ["build_cards.py"], log, lang)
        return [a] + ([] if a[1] else [go("render_" + (lang or "en"), ["render_cards.py"], log, lang)])
    with ThreadPoolExecutor(6) as box:
        for got in box.map(cards, ("", "es")):
            out += got
        if any(r[1] for r in out):
            return False, out
        for src, dst in ((("cards",), ("docs", "cards")), (("cards", "es"), ("docs", "es", "cards"))):
            for f in os.listdir(os.path.join(HERE, *src)):
                if f.startswith("pv-gays-0") and f.endswith(".png"):
                    shutil.copy2(os.path.join(HERE, *src, f), os.path.join(HERE, *dst))
        out.append(go("files", ["site_files.py"], log))
        jobs = [("%s_%s" % (lang or "en", m), ["check_cards.py", m], lang) for m in ("files", "data", "fit", "copy") for lang in ("", "es")]
        jobs += [("picks", ["picks.py", "--check", "--start", week], ""), ("site_check", ["check_v2.py", "week"], ""), ("topics", ["topics.py", "--check"], ""), ("submit", ["submit.py", "--check"], ""), ("privacy", ["privacy.py", "--check"], ""),
                 ("season", [os.path.join("tools", "check_season.py")], ""), ("anonymous", [os.path.join("tools", "check_anonymous.py")], ""), ("posts", [os.path.join("tools", "check_posts.py")], ""),
                 ("sources", ["community_sources.py", "--check"], ""), ("spoken", ["spoken.py", "--selftest"], ""), ("menu", ["site_nav.py", "--check"], ""), ("women", ["lesbian.py", "--check"], ""), ("lost", ["lost_page.py", "--check"], ""), ("nights", ["week.py", "--selftest"], ""), ("guide_lines", ["scrapers/burly.py", "selftest"], ""), ("months", ["ahead.py", "--selftest"], ""), ("directory", ["tools/check_directory.py", "over"], ""), ("share", ["share_cards.py", "--check"], "")]
        if guides:
            jobs.append(("guides", ["guides.py", "--check"], ""))
        out += list(box.map(lambda j: go(j[0], j[1], log, j[2]), jobs))
    return not any(r[1] for r in out), out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ok, lines = rebuild(sys.argv[sys.argv.index("--week") + 1], "--guides" in sys.argv)
    for name, rc, last in lines:
        if rc or "-v" in sys.argv:
            print("%-5s %-14s %s" % ("FAIL" if rc else "ok", name, last))
    print("rebuilt, %d steps, %s" % (len(lines), "all passed" if ok else "NOT ready to publish"))
    sys.exit(0 if ok else 1)
