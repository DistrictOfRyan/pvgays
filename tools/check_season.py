"""Does every seasonal thing on PV Gays match the date? Fails if a season outlives its holiday. No network.

  python tools/check_season.py

2026-12-28: "posada" was still the home page's tagline three days after Christmas, because one switch ran from December 1 to
January 6. This walks four winters day by day, draws the flags for a week on each side of every boundary, and reads the
source for a holiday word that is not behind the season switch."""
import datetime as dt
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import week as WK  # noqa: E402

D, bad = dt.date, []
for y in range(2026, 2030):
    d = D(y, 10, 1)
    while d < D(y + 1, 4, 1):
        want = "holidays" if d.month == 12 and d.day <= 25 else "new-year" if (d.month == 12 or (d.month == 1 and d.day <= 3)) else ""
        if WK.season(d) != want:
            bad.append(f"{d}: season is {WK.season(d)!r}, the calendar says {want!r}")
        d += dt.timedelta(days=1)
for mon, season, posada in ((D(2026, 11, 23), "", False), (D(2026, 12, 14), "holidays", True), (D(2026, 12, 21), "holidays", False),
                            (D(2026, 12, 28), "new-year", False), (D(2027, 1, 4), "", False), (D(2027, 2, 15), "", False)):
    win = [mon + dt.timedelta(days=i) for i in range(7)]
    got = (WK.week_season(win), WK.posada_week(win))
    if got != (season, posada):
        bad.append(f"week of {mon}: {got}, expected {(season, posada)}")
if (WK.new_year(D(2026, 12, 28)), WK.new_year(D(2027, 1, 2))) != (2027, 2027):
    bad.append("the flags would spell the wrong year")

DRAW = ("import sys,re;sys.argv=['x'];import datetime as dt,week as WK,build_cards as B,build_site as S;"
        "print('|'.join(re.search('data-season=\"([^\"]*)\"',B.papel(0,d)).group(1) or 'plain' for d in WK.window()));"
        "s=S.papel_svg('t',year='2027');print(re.findall('#tm([0-9b])',s))")
r = subprocess.run([sys.executable, "-X", "utf8", "-c", DRAW], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                   env=dict(os.environ, PV_WEEK_START="2026-12-28"))
out = r.stdout.strip().splitlines()
if r.returncode or out[0] != "|".join(["new-year"] * 7) or "".join(eval(out[1])).count("2027") < 2 or "".join(eval(out[1]))[6:10] != "2027":
    bad.append("the flags did not draw as New Year: " + (r.stdout + r.stderr)[-300:])

if os.path.exists(os.path.join(HERE, "social", "reel.py")):  # the Reel is kept on this computer only
    R = ("import sys,re,datetime as dt;sys.path[:0]=['.','social'];import reel as R;"
         "f=lambda m:re.sub('<[^>]*>','',R.page([],{'lines':['x']},1,dt.date.fromisoformat(m)).split('<svg class=\"fg\"')[1].split('</svg>')[0].split('>',1)[1]);"
         "print(f('2026-12-28'),f('2027-01-04') or 'plain')")
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", R], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    if r.stdout.split() != ["20272027", "plain"]:
        bad.append("the Reel's flags do not follow the season: " + (r.stdout + r.stderr)[-300:])

WORDS = re.compile(r"posada|navide|merry|santa claus|feliz navidad", re.I)
SRC = {"template.html": (), "cards_template.html": (), "social/make_social.py": (), "social/reel.py": (), "social/post_week.py": (),
       "build_cards.py": (), "build_site.py": ("if posada", "WK.posada_week", "posada=posada", "Noche de Lenchas", "Lenchas Night", "Bearadise"), "es.py": ('c["posada"]', "decembrinas")}
for f, ok in SRC.items():
    for n, line in enumerate(open(os.path.join(HERE, f), encoding="utf-8"), 1):
        if WORDS.search(line) and not any(k in line for k in ok):
            bad.append(f"{f}:{n} says a Christmas word with no date check: {line.strip()[:90]}")
for b in bad:
    print("SEASON", b)
print("season check: %d problems" % len(bad))
sys.exit(1 if bad else 0)
