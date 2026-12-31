"""Burly Bottom Designs: the weekly "where to be" guide for Zona Romantica.

Burly Bottom Designs (a gift shop at Aquiles Serdan 265-D) posts a Reel every Sunday
with that week's happy hours, nightly shows and a day-by-day list, plus holiday
guides. It is the most complete single list of queer nightlife in Puerto Vallarta,
and it is built from the bars' own posts, so it also tells us which venues we must
cover ourselves.

  python scrapers/burly.py fetch [--week YYYY-MM-DD]   pull his recent posts through Meta's
        business_discovery API, download the newest guide Reels, cut them into slides under
        data/week_raw/burly/<posted-date>_<code>/ and write manifest.json
  python scrapers/burly.py parse FILE                  print the rows of a transcription
  python scrapers/burly.py coverage                    every venue he names vs our directory,
        our calendar sources and this week's events -> data/burly_coverage.json
  python scrapers/burly.py rows --week YYYY-MM-DD      the rows that fall in that week, as
        week events (used by merge_week.py)

The slides are images, so the step between fetch and parse is a person or the weekly
build agent reading each slide and writing data/burly/<monday>.txt in the format the
existing files use. Nothing here invents a row: a week without a transcription simply
adds nothing.

Credentials: this page's own key from the git-ignored .env (social/set_page_token.py writes it), looked for in this
folder and in the main one a worktree belongs to. Without that file the environment is used: TULSAGAYS_PAGE_ACCESS_TOKEN (a
page token that can call business_discovery) and IG_LOOKUP_ACCOUNT_ID (the Instagram business account that makes the call).
"""
import datetime as dt
import glob
import io
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "data")
BURLY_DIR = os.path.join(DATA, "burly")
HANDLE = "burly_bottom_designs"
PROFILE = "https://www.instagram.com/burly_bottom_designs/"
DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
DAY_NAMES = {"MONDAY": 0, "TUESDAY": 1, "WEDNESDAY": 2, "THURSDAY": 3, "FRIDAY": 4,
             "SATURDAY": 5, "SUNDAY": 6}
DAY_NAMES.update({d: i for i, d in enumerate(DAYS)})


# ---------------------------------------------------------------- transcription parser

def parse(path):
    """Rows of one transcription file. Each row: kind, dates (list of ISO days or
    None for standing rows), time, venues, what, tags, section, source, posted."""
    meta, rows, sec = {}, [], None
    for raw in open(path, encoding="utf-8"):
        line = raw.rstrip("\n")
        if line.startswith("#"):
            m = re.match(r"#\s*(source|posted|week|note):\s*(.+)", line)
            if m and m.group(1) != "note":
                meta[m.group(1)] = m.group(2).strip()
            continue
        if not line.strip():
            continue
        h = re.match(r"\[(.+)\]\s*$", line.strip())
        if h:
            sec = _section(h.group(1), meta)
            continue
        if sec is None or "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3:
            continue
        time_s, venues_s, what = parts[0], parts[1], " | ".join(parts[2:])
        tags = re.findall(r"\{([^}]+)\}", what)
        what = re.sub(r"\s*\{[^}]+\}", "", what).strip()
        venues = [v.strip() for v in venues_s.split(" / ") if v.strip()]
        dates = sec["dates"]
        if sec["kind"] == "weekly":
            dates = _weekday_dates(time_s, meta)
        rows.append({"kind": sec["kind"], "section": sec["title"], "dates": dates,
                     "time": time_s, "venues": venues, "what": what, "tags": tags,
                     "source": meta.get("source", PROFILE), "posted": meta.get("posted", "")})
    return rows


def _section(text, meta):
    t = text.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
        return {"kind": "dated", "title": t, "dates": [t]}
    m = re.fullmatch(r"range (\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2}):\s*(.+)", t)
    if m:
        a, b = (dt.date.fromisoformat(x) for x in m.group(1, 2))
        return {"kind": "range", "title": m.group(3),
                "dates": [(a + dt.timedelta(d)).isoformat() for d in range((b - a).days + 1)]}
    kind, _, title = t.partition(":")
    kind = kind.strip().lower()
    week = meta.get("week")
    if kind in ("daily", "nightly") and week:
        w0 = dt.date.fromisoformat(week)
        return {"kind": kind, "title": title.strip(),
                "dates": [(w0 + dt.timedelta(d)).isoformat() for d in range(7)]}
    return {"kind": kind, "title": title.strip(), "dates": None}


def _weekday_dates(spec, meta):
    week = meta.get("week")
    if not week:
        return None
    i = DAY_NAMES.get(spec.strip().upper())
    if i is None:
        return None
    return [(dt.date.fromisoformat(week) + dt.timedelta(i)).isoformat()]


# ---------------------------------------------------------------- venue matching

ALIASES = {
    # his spelling -> a name our directory or events use
    "act2 theatre": "act2pv",
    "boys pv": "boys pv cruising bar",
    "reinas": "reinas bar",
    "blondies loft and slush bar": "blondies loft + slushbar",
    "awaysis": "awaysis bar",
    "cocos cabaret": "coco cabaret",
    "club sauna spartacus": "spartacus",
    "vallarta gay community center": "vallarta gay+ community center",
    "vallarta gay+ center": "vallarta gay+ community center",
    "vallarta gay center": "vallarta gay+ community center",
    "pool club (casa cupula)": "casa cupula",
    "pool club pv (casa cupula)": "casa cupula",
    "studs bear & leather bar": "studs",
    "tryst rooftop bar": "tryst",
    "the tryst courtyard": "tryst",
    "the top sky bar (alamar)": "top sky bar",
    "industry night club pv": "industry",
    "mantamar beach club": "mantamar",
    "apaches": "los amigos de apaches",
    "olas altas / tile park farmers market": "olas altas farmers market",
    "olas altas": "olas altas farmers market",
    "olas atlas / tile park farmers market": "olas altas farmers market",
    "olas atlas": "olas altas farmers market",
    "players bar and food": "players sports bar",
    "tile park farmers market": "olas altas farmers market",
    "papi pv": "papi pv afterhours nye weekend 2026",
    "signature lounge at pinnacle": "womens happy hour meetup at signature lounge",
    # Diablitos Cantina (Madero 235 since October 2026) is NOT Diablos & Daddies (Basilio Badillo 329c): the cantina's own posts say so.
    # Joined here until 2026-12-30, they sent people to the wrong bar and hid the cantina's Monday happy hour.
    "diablos and daddies": "diablos & daddies",
}
STOP = {"the", "bar", "pv", "cafe", "restaurante", "y", "and", "de", "la", "el", "los", "lounge",
        "club", "&", "puerto", "vallarta", "mexico"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9+&() ]+", " ", s).strip()


def key(s):
    n = norm(s)
    n = ALIASES.get(n, n)
    toks = [t for t in re.split(r"[\s()]+", n) if t and t not in STOP]
    return " ".join(toks)


def matches(a, b):
    ka, kb = key(a), key(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    short, long_ = sorted((ka, kb), key=len)
    return len(short) >= 5 and re.search(r"(^| )" + re.escape(short) + r"( |$)", long_) is not None


# ---------------------------------------------------------------- coverage report

def all_rows():
    rows = []
    for f in sorted(glob.glob(os.path.join(BURLY_DIR, "*.txt"))):
        for r in parse(f):
            r["file"] = os.path.basename(f)
            rows.append(r)
    return rows


NOT_VENUES = {"fiestas guadalupanas", "faith frequency", "plaza de armas", "malecon",
              "sapphire social", "burly bottom designs"}


def coverage(write=True):
    rows = all_rows()
    venues = {}
    for r in rows:
        for v in r["venues"]:
            if norm(v) in NOT_VENUES:
                continue
            venues.setdefault(v, {"rows": 0, "files": set()})
            venues[v]["rows"] += 1
            venues[v]["files"].add(r["file"])
    master = json.load(open(os.path.join(DATA, "pv_master.json"), encoding="utf-8"))
    sources = json.load(open(os.path.join(DATA, "pv_sources.json"), encoding="utf-8"))
    events = json.load(open(os.path.join(DATA, "week_events.json"), encoding="utf-8"))
    out = []
    for v, info in sorted(venues.items(), key=lambda kv: kv[0].lower()):
        dir_hits = [m["name"] for m in master if matches(v, m.get("name", ""))]
        src_hits = [s["name"] for s in sources if matches(v, s.get("name", ""))]
        ev_hits = [e for e in events
                   if matches(v, e.get("venue", "")) and "burly" not in json.dumps(e.get("lanes", []))]
        out.append({"venue": v, "burly_rows": info["rows"], "burly_files": sorted(info["files"]),
                    "in_directory": dir_hits, "in_sources": src_hits,
                    "events_this_week": len(ev_hits),
                    "status": "covered" if (dir_hits and ev_hits) else
                              "directory only" if dir_hits else "missing"})
    if write:
        json.dump({"built": dt.datetime.now().isoformat(timespec="seconds"), "venues": out},
                  open(os.path.join(DATA, "burly_coverage.json"), "w", encoding="utf-8"),
                  indent=1, ensure_ascii=False)
    return out


# ---------------------------------------------------------------- Instagram fetch

class RateLimited(Exception):
    """Meta's app-level request limit. It is a rolling hour shared with Tulsa Gays (same app), so callers stop, not retry."""


APP_USAGE = {}       # the last x-app-usage header Meta sent: call_count etc. as % of the hourly allowance
USAGE_CEILING = 90   # stop at 90% so Tulsa Gays' own runs on the same app keep some headroom


def _note_usage(headers):
    try:
        APP_USAGE.update(json.loads(headers.get("x-app-usage") or "{}"))
    except ValueError:
        pass


_CREDS = []


def own_key(root=ROOT):
    """The page's own key from the .env of this folder, or of the main folder this one is a worktree of. "" when there is none."""
    main = [os.path.dirname(open(os.path.join(root, ".git"), encoding="utf-8").read().split("gitdir:", 1)[1].strip().split("/worktrees/")[0])
            ] if os.path.isfile(os.path.join(root, ".git")) else []
    for folder in [root] + main:
        p = os.path.join(folder, ".env")
        if os.path.exists(p):
            m = re.search(r"(?m)^PVGAYS_PAGE_ACCESS_TOKEN=[\"']?([^\s\"']+)", open(p, encoding="utf-8").read())
            if m:
                return m.group(1)
    return ""


def creds():
    """(key, Instagram account that asks). The file comes before the environment: it holds the newest key, while a program that has been
    open for days still carries the one it started with (2026-12-31: a dead key in the environment, the new one in the file)."""
    if not _CREDS:
        tok, ig = own_key(), ""
        if tok:
            try:
                u = "https://graph.facebook.com/v21.0/me?fields=instagram_business_account&access_token=" + tok
                ig = json.loads(urllib.request.urlopen(u, timeout=30).read())["instagram_business_account"]["id"]
            except Exception as ex:  # noqa: BLE001
                print("  the page's own key does not answer (%s), trying the environment" % type(ex).__name__)
                tok = ""
        _CREDS.append((tok, ig) if tok else (os.environ.get("TULSAGAYS_PAGE_ACCESS_TOKEN", ""), os.environ.get("IG_LOOKUP_ACCOUNT_ID", "")))
    return _CREDS[0]


def graph(fields, ident=None):
    tok, ig = creds()
    ig = ident or ig
    if not tok or not ig:
        raise SystemExit("no Instagram key: run social/set_page_token.py, or set TULSAGAYS_PAGE_ACCESS_TOKEN and IG_LOOKUP_ACCOUNT_ID")
    # Meta throttles on whichever meter fills first. Calls that read several accounts at once (field aliases) fill
    # total_time long before call_count: on 2026-12-16 a run stopped at call_count 33% with total_time at 100%.
    used = max(int(APP_USAGE.get(k) or 0) for k in ("call_count", "total_time", "total_cputime"))
    if used >= USAGE_CEILING:
        raise RateLimited("Meta app usage at %s%% of the hourly allowance (%s); stopping before the limit" % (used, APP_USAGE))
    url = "https://graph.facebook.com/v21.0/%s?fields=%s&access_token=%s" % (
        ig, urllib.parse.quote(fields, safe="(){},."), tok)
    try:
        r = urllib.request.urlopen(url, timeout=60)
    except urllib.error.HTTPError as ex:
        body = ex.read()
        _note_usage(ex.headers)
        if re.search(rb'"code":\s*(4|17|32|613)\b', body):
            raise RateLimited("Meta app request limit reached (usage %s); it clears over a rolling hour" % APP_USAGE)
        raise urllib.error.HTTPError(ex.url, ex.code, ex.msg, ex.headers, io.BytesIO(body))
    _note_usage(r.headers)
    return json.loads(r.read())


def recent_posts(handle=HANDLE, n=25):
    f = ("business_discovery.username(%s){media.limit(%d){caption,timestamp,permalink,"
         "media_type,media_url,children{media_url,media_type}}}" % (handle, n))
    return graph(f)["business_discovery"]["media"]["data"]


GUIDE_WORDS = re.compile(r"(list|week|happy hour|shows|parties|dinners|where to be|busy|"
                         r"something to do|events)", re.I)


def fetch(week=None, keep=3):
    """Download the newest guide-like Reels and cut them into slides."""
    import week as WK
    w0 = dt.date.fromisoformat(week) if week else WK.window()[0]
    posts = recent_posts()
    picked = []
    for p in posts:
        if p.get("media_type") != "VIDEO" or not GUIDE_WORDS.search(p.get("caption") or ""):
            continue
        posted = dt.date.fromisoformat(p["timestamp"][:10])
        if (w0 - posted).days > 14:
            continue
        picked.append(p)
        if len(picked) >= keep:
            break
    out_root = os.path.join(DATA, "week_raw", "burly")
    os.makedirs(out_root, exist_ok=True)
    manifest = []
    for p in picked:
        code = p["permalink"].rstrip("/").split("/")[-1]
        d = os.path.join(out_root, "%s_%s" % (p["timestamp"][:10], code))
        os.makedirs(d, exist_ok=True)
        mp4 = os.path.join(d, "reel.mp4")
        if not os.path.exists(mp4):
            open(mp4, "wb").write(urllib.request.urlopen(p["media_url"], timeout=180).read())
        n = slides(mp4, d)
        if n < 5:  # a promo clip, not a list
            print(p["timestamp"][:16], p["permalink"], n, "slides: not a list, skipped")
            continue
        manifest.append({"permalink": p["permalink"], "posted": p["timestamp"], "dir": os.path.relpath(d, ROOT).replace(os.sep, "/"),
                         "slides": n, "caption": (p.get("caption") or "")[:400]})
        print(p["timestamp"][:16], p["permalink"], n, "slides ->", d)
    json.dump({"week": w0.isoformat(), "reels": manifest},
              open(os.path.join(out_root, "manifest.json"), "w", encoding="utf-8"), indent=1)
    return manifest


def slides(mp4, out_dir, every=4.0):
    """His Reels hold each slide for 4 seconds. Take one frame from the middle of each
    4-second window and drop exact repeats, so same-colour slides are never merged."""
    from PIL import Image, ImageChops, ImageStat
    os.makedirs(out_dir, exist_ok=True)
    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4]).strip())
    kept, prev = 0, None
    for i in range(int(dur // every)):
        t = i * every + every / 2
        tmp = os.path.join(out_dir, "_tmp.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", mp4,
                        "-frames:v", "1", "-vf", "scale=720:-2", tmp], check=True)
        im = Image.open(tmp).convert("RGB")
        small = im.convert("L").resize((180, 320))
        if prev is not None and ImageStat.Stat(ImageChops.difference(small, prev)).mean[0] < 1.5:
            continue
        prev = small
        kept += 1
        im.save(os.path.join(out_dir, "slide_%02d.jpg" % kept), quality=90)
    if os.path.exists(os.path.join(out_dir, "_tmp.jpg")):
        os.remove(os.path.join(out_dir, "_tmp.jpg"))
    return kept


# ---------------------------------------------------------------- rows -> week events

def _clock(s):
    m = re.match(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?", s.strip(), re.I)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").upper()
    return h, mi, ap


def start_time(time_s):
    """'4-7PM' -> '16:00', '10PM-12AM' -> '22:00', 'ALL DAY'/'TONIGHT' -> ''."""
    t = time_s.upper().replace(" ", "")
    if not re.match(r"\d", t):
        return ""
    first, _, rest = t.partition("-")
    a = _clock(first)
    if not a:
        return ""
    h, mi, ap = a
    if not ap:
        b = re.search(r"(AM|PM)", rest or t)
        ap = b.group(1) if b else "PM"
        if ap == "PM" and rest:
            bh = _clock(rest)
            if bh and h != 12 and bh[0] != 12 and h > bh[0]:
                ap = "AM"  # 11-2PM style: starts in the morning
    if ap == "PM" and h != 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    return "%02d:%02d" % (h, mi)


def week_rows(week):
    """Dated rows (and range rows) that fall inside the Mon-Sun week, as events."""
    w0 = dt.date.fromisoformat(week)
    days = {(w0 + dt.timedelta(i)).isoformat() for i in range(7)}
    out = []
    for r in all_rows():
        if r["kind"] not in ("dated", "range") or not r["dates"]:
            continue
        if r["time"].upper() == "CLOSED":
            continue
        for d in r["dates"]:
            if d not in days:
                continue
            venue = " / ".join(r["venues"])
            out.append({"title": r["what"], "date": d, "start_time": start_time(r["time"]),
                        "time_label": r["time"], "venue": venue, "url": r["source"],
                        "sources": [r["source"]], "lanes": ["burly"],
                        "source_name": "Burly Bottom Designs (Instagram)",
                        "tags": r["tags"], "section": r["section"]})
    return out


def standing(week=None):
    """The 'every single day' happy hours and nightly shows from the newest weekly file
    at or before the week, with the week they were listed for."""
    files = sorted(f for f in glob.glob(os.path.join(BURLY_DIR, "20*.txt")))
    if week:
        files = [f for f in files if os.path.basename(f)[:10] <= week]
    if not files:
        return None
    f = files[-1]
    rows = [r for r in parse(f) if r["kind"] in ("daily", "nightly", "standing")]
    return {"listed_week": os.path.basename(f)[:10], "source": rows[0]["source"] if rows else PROFILE,
            "rows": rows}


# ---------------------------------------------------------------- the burly lane

def _toks(s):
    return {t for t in re.findall(r"[a-z0-9$]+", norm(s)) if len(t) > 2 and t not in STOP}


def _sim(a, b):
    ta, tb = _toks(a), _toks(b)
    return len(ta & tb) / min(len(ta), len(tb)) if ta and tb else 0.0


def _sim_both(a, b):
    """Overlap against the LONGER text, so 'Tummy Tuesday (Happy Hour 4-7)' is not 'already' a plain 'Happy Hour'
    (2026-12-20: _sim divides by the shorter text, which dropped every event that merely mentioned its happy hour)."""
    ta, tb = _toks(a), _toks(b)
    return len(ta & tb) / max(len(ta), len(tb)) if ta and tb else 0.0


def _clauses(text):
    """'Happy Hour, Bingo Bitch 7. Dark Room open' -> [('Happy Hour', ', '), ('Bingo Bitch 7', '. '), ...]"""
    parts = re.split(r"(,\s+|\.\s+)", text.strip())
    out = []
    for i in range(0, len(parts), 2):
        c = parts[i].strip().rstrip(".")
        if c:
            out.append((c, parts[i + 1] if i + 1 < len(parts) else ""))
    return out


def _join(clauses):
    s = "".join(c + sep for c, sep in clauses).strip()
    return s.rstrip(",").strip()


def _venue_named(clause, venues):
    """The venue a clause names with 'at X', if any."""
    m = re.search(r"\bat ([A-Z][\w'&.-]*(?: [A-Z][\w'&.-]*)?)", clause)
    if not m:
        return None
    w = norm(m.group(1)).split()
    for v in venues:
        vw = set(norm(v).split()) | set(key(v).split())
        if w and w[0] in vw:
            return v
    return None


def per_venue(row):
    """What each venue on a shared row is doing. 'A / B | x / y' pairs up; 'x at A, y at B'
    is split by the venue each clause names; a clause after a named one that names no
    venue is dropped, because the card does not say whose it is."""
    vs, what = row["venues"], row["what"]
    if len(vs) == 1:
        return {vs[0]: what}
    halves = [h.strip() for h in what.split(" / ")]
    if len(halves) == len(vs):
        return dict(zip(vs, halves))
    cl = _clauses(what)
    named = {_venue_named(c, vs) for c, _ in cl} - {None}
    unnamed = [v for v in vs if v not in named]
    shared, own, last = [], {v: [] for v in vs}, None
    for c, sep in cl:
        v = _venue_named(c, vs)
        if v:
            tail = c[c.lower().rfind(" at ") + 4:].split()[0]
            own[v].append((re.sub(r"\s+at " + re.escape(tail) + r"\b[\w' ]*?(?=\s\d|$)", "", c).strip() or c, sep))
            last = v
        elif last is None:
            if _is_pure_happy_hour(c) or not named:
                shared.append((c, sep))
            elif len(unnamed) == 1:
                own[unnamed[0]].append((c, sep))
    return {v: _join(shared + own[v]) for v in vs}


def _is_pure_happy_hour(text):
    t = re.sub(r"\([^)]*\)", "", text)
    t = re.sub(r"\b(happy hour|2x1|bogo)\b", "", t, flags=re.I)
    return not re.sub(r"[\s,.+&-]+", "", t)


def _same_row(a, b):
    va = {key(v) for v in a["venues"]}
    vb = {key(v) for v in b["venues"]}
    if not (va & vb) or a["time"].replace(" ", "").upper() != b["time"].replace(" ", "").upper():
        return False
    return _sim(a["what"], b["what"]) >= 0.6


def weekly_files():
    return sorted(f for f in glob.glob(os.path.join(BURLY_DIR, "20*.txt")))


def recurring_rows(target_week):
    """Rows of the two newest weekly guides before the target week that appear in BOTH,
    on the same weekday, at the same venue and time, moved onto the target week. Only the
    venues and the parts of the text both weeks share are kept, so a one-off act listed
    beside a weekly night does not get repeated."""
    files = [f for f in weekly_files() if os.path.basename(f)[:10] < target_week]
    if len(files) < 2:
        return []
    new, old = parse(files[-1]), parse(files[-2])
    old_by_wd = {}
    for r in old:
        if r["kind"] == "dated" and r["dates"]:
            old_by_wd.setdefault(dt.date.fromisoformat(r["dates"][0]).weekday(), []).append(r)
    t0 = dt.date.fromisoformat(target_week)
    out = []
    for r in new:
        if r["kind"] != "dated" or not r["dates"] or r["time"].upper() == "CLOSED":
            continue
        wd = dt.date.fromisoformat(r["dates"][0]).weekday()
        twin = next((o for o in old_by_wd.get(wd, []) if _same_row(r, o)), None)
        if not twin:
            continue
        pn, po = per_venue(r), per_venue(twin)
        okeys = {key(v): v for v in po}
        texts = {}
        for v, txt in pn.items():
            ov = okeys.get(key(v))
            if not ov:
                continue
            keep = [(c, s) for c, s in _clauses(txt) if any(_sim(c, oc) >= 0.6 for oc, _ in _clauses(po[ov]))]
            if keep:
                texts[v] = _join(keep)
        if texts:
            out.append(dict(r, dates=[(t0 + dt.timedelta(wd)).isoformat()], projected=True, texts=texts,
                            venues=list(texts), seen=[twin["dates"][0], r["dates"][0]]))
    return out


def _other_lane_venues(week_days):
    by_day = {d: [] for d in week_days}
    for p in glob.glob(os.path.join(DATA, "week_raw", "*.json")):
        if os.path.basename(p) == "burly.json":
            continue
        try:
            for e in json.load(open(p, encoding="utf-8")).get("events", []):
                if e.get("date") in by_day and e.get("venue"):
                    by_day[e["date"]].append((e["venue"], e.get("title", "") + " " + (e.get("description") or "")[:200]))
        except Exception:
            continue
    return by_day


def own_calendar_has(venue, text, listed):
    """Is this item already on the venue's own calendar that day? Until 2026-12-30 any row at the venue was enough, "Happy
    Hour" included, so CC Slaughter's New Year's party, Amy Armstrong's early show at Nacho Daddy and two pool parties never
    reached the site. Now the item itself has to be there: half of its own words, holiday words counted only when nothing
    else is left."""
    own = _toks(re.sub(r"\([^)]*\)", " ", text)) - _toks(venue)
    a = (own - HOLIDAY_WORDS) or own
    for v, t in listed:
        if matches(venue, v) and a and len(a & _toks(t)) / len(a) >= 0.5:
            return True
    return False


HOLIDAY_WORDS = set("new year years eve nye day party 2026 2027 christmas happy hour live music cover minimum spend free".split())
_TIMED = re.compile(r"^(?P<what>.*?\S)\s+(?:at\s+)?(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)?$", re.I)
_ENDS = re.compile(r"(?i)\s*\b(?:until|till|'?til|before|by|to|hasta|antes de)$")     # "Open bar until 1" closes at 1, nothing starts then
_BEGINS = re.compile(r"(?i)\s*\b(?:from|after|starting|starts|desde|a partir de)$")  # "Dancing after 11" is the dancing, at 11


def _timed_parts(text, row_time):
    """Split a Burly line into items, giving an item its own hour when it ends with one.

    'Rocking Party with Velvet Storm 3, Bingo Bitch 7' is two acts at 3pm and 7pm, not acts named
    'Velvet Storm 3' and 'Bingo Bitch 7' (round-6 review). 'Smart-Ass Trivia with AJ at 7' is a 7pm
    item even on a 2-5PM happy-hour row. A range ('Happy Hour 3-7') is a window, never an hour.
    Returns [(text, time_label, start_time)], untimed items joined at the row's own time."""
    untimed, timed = [], []
    for c, sep in _clauses(text):
        m = _TIMED.match(c)
        is_range = re.search(r"\d\s*[-\u2013]\s*\d{1,2}(?::\d{2})?\s*(am|pm)?$", c, re.I)
        numbered = m and re.search(r"\b(vol|volume|part|round|season|no|top|ep|episode|chapter)\.?$|#$", m.group("what"), re.I)
        closes = m and _ENDS.search(m.group("what"))  # stood on the site as an event of its own, "Open bar until" at 1pm (2026-12-31)
        if m and not is_range and not numbered and not closes and 1 <= int(m.group("h")) <= 12:
            h, mi, ap = int(m.group("h")), int(m.group("m") or 0), (m.group("ap") or "pm").lower()
            evening = (start_time(row_time) or "") >= "17:00"
            if h == 12 and not m.group("ap") and evening:
                ap = "am"   # "10PM: Drag Show 10, Go-Go's at 12" is midnight; it stood on the site as noon (2026-12-30)
            hh = h + 12 if ap == "pm" and h != 12 else (0 if ap == "am" and h == 12 else h)
            lab = f"{h}{':%02d' % mi if mi else ''}{ap.upper()}"
            timed.append((_BEGINS.sub("", m.group("what")).strip() or m.group("what").strip(), lab, "%02d:%02d" % (hh, mi)))
        else:
            untimed.append((c, sep))
    out = []
    rest = _join(untimed)
    if rest and not _is_pure_happy_hour(rest):
        out.append((rest, row_time, start_time(row_time)))
    return out + timed


def _title(venue, text):
    t = re.sub(r"^happy hour(\s*\+\s*|[,.]\s*)", "", text.strip(), flags=re.I).strip()
    # "Bingo Bitch, Karaoke + Retro DJ Night (Happy Hour 6-9)": the bar's hours aren't the event's name, and with them in the
    # title happy.py threw the night out as a happy hour with no special (2026-12-30). They stay in the description.
    t = re.sub(r"\s*\((?:all day )?happy hour[^)]*\)", "", t, flags=re.I).strip() or t
    t = t.rstrip(".") if not re.search(r"\b(?:[A-Z]\.){2,}$|\.\.\.$", t) else t
    # "The Bourbon Affair, then Arbeda Quartet at 10" splits in two; the second act's title drops the connective
    t = re.sub(r"^(?:and\s+)?(?:then|followed by|after that)\s+", "", t, flags=re.I).strip()
    t = t[:1].upper() + t[1:] if t[:1].islower() and not re.match(r"[a-z]+[A-Z]", t) else t
    if re.match(r"with\b", t, re.I):
        t = venue + " " + t
    return t


def _md(iso):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%b ") + str(d.day)


def lane(target_week, write=True):
    """Build data/week_raw/burly.json for the target week. Uses his guide for that week when
    it has been transcribed; otherwise only the rows his last two guides both list.
    A row the venue's own calendar already has that day is left to that calendar (own_calendar_has).
    Something he lists at the same venue on 5+ days of the week is an every-night fixture,
    not an agenda item, and goes to the every-day block instead."""
    t0 = dt.date.fromisoformat(target_week)
    days = [(t0 + dt.timedelta(i)).isoformat() for i in range(7)]
    own = os.path.join(BURLY_DIR, target_week + ".txt")
    rows = parse(own) if os.path.exists(own) else recurring_rows(target_week)
    mode = "listed" if os.path.exists(own) else "projected"
    for f in glob.glob(os.path.join(BURLY_DIR, "holidays-*.txt")):
        rows += parse(f)
    others = _other_lane_venues(days)
    st = standing(target_week)
    every = [r for r in (st["rows"] if st else []) if r["kind"] in ("daily", "nightly")]
    skipped = {"pure happy hour": 0, "venue has its own calendar": 0, "outside week": 0,
               "every-night fixture": 0, "already in his every-day list": 0, "his CLOSED row names the venue that day": 0}
    # A day's CLOSED row wins over a row at the same venue that day (round-7 review: Monday listed Diablos & Daddies
    # as closed AND a happy hour there; the directory card says closed Mondays too)
    # Keyed by weekday, read from his transcribed guides of the last three weeks, so a projected week (no guide of its
    # own yet) still knows Diablos & Daddies is shut on Mondays.
    closed = {}
    for f in sorted(glob.glob(os.path.join(BURLY_DIR, "20??-??-??.txt"))):
        if not (0 <= (t0 - dt.date.fromisoformat(os.path.basename(f)[:10])).days <= 21):
            continue
        for r in parse(f):
            if r["time"].upper() == "CLOSED" and r.get("dates"):
                for d in r["dates"]:
                    closed.setdefault(dt.date.fromisoformat(d).weekday(), set()).update(r["venues"])
    cand = []
    for r in rows:
        if r["kind"] not in ("dated", "range") or not r["dates"] or r["time"].upper() == "CLOSED":
            continue
        texts = r.get("texts") or per_venue(r)
        for d in r["dates"]:
            if d not in days:
                skipped["outside week"] += 1
                continue
            for v, txt0 in texts.items():
              for txt, tlabel, tstart in (_timed_parts(txt0, r["time"]) if txt0 else [("", r["time"], "")]):
                if not txt or _is_pure_happy_hour(txt):
                    skipped["pure happy hour"] += 1
                    continue
                if any(matches(v, cv) for cv in closed.get(dt.date.fromisoformat(d).weekday(), ())):
                    skipped["his CLOSED row names the venue that day"] += 1
                    continue
                if own_calendar_has(v, txt, others[d]):
                    skipped["venue has its own calendar"] += 1
                    continue
                if any(any(matches(v, ev) for ev in x["venues"]) and _sim_both(txt, x["what"]) >= 0.6 for x in every):
                    skipped["already in his every-day list"] += 1
                    continue
                if r.get("projected"):
                    basis = ("Listed the same way in Burly Bottom Designs' gay guides for the weeks of %s and %s." % (_md(r["seen"][0]), _md(r["seen"][1])))
                else:
                    basis = "From Burly Bottom Designs' gay guide for this week."
                cand.append({
                    "title": _title(v, txt), "date": d,
                    **({"venue_note": "online"} if re.search(r"facebook live|zoom|online", txt, re.I) else {}), "start_time": tstart or None,
                    "time_label": tlabel, "venue": v, "address": "", "neighborhood": "",
                    "price": "", "url": r["source"], "source": "instagram.com/" + HANDLE,
                    "description": "%s, %s: %s. %s" % (v, tlabel.lower(), txt.rstrip("."), basis),
                    "queer_basis": "Burly Bottom Designs weekly gay guide", "site_schedule": True,
                    "burly_mode": mode if r["kind"] == "dated" else "holiday",
                })
    fixture_days = {}
    for e in cand:
        fixture_days.setdefault((key(e["venue"]), norm(e["title"])), set()).add(e["date"])
    fixtures = {k for k, ds in fixture_days.items() if len(ds) >= 5}
    events, nightly = [], {}
    for e in cand:
        k = (key(e["venue"]), norm(e["title"]))
        if k in fixtures:
            skipped["every-night fixture"] += 1
            fx = nightly.setdefault(k, {"time": e["time_label"], "venues": [e["venue"]], "what": e["title"],
                                        "days": 0, "dates": [], "source": e["url"]})
            fx["days"] += 1
            fx["dates"] = sorted(set(fx["dates"]) | {e["date"]})
            continue
        events.append(e)
    if write:
        json.dump({"lane": "burly", "mode": mode, "week": target_week, "skipped": skipped,
                   "nightly": list(nightly.values()), "events": events},
                  open(os.path.join(DATA, "week_raw", "burly.json"), "w", encoding="utf-8"),
                  indent=1, ensure_ascii=False)
    return events, mode, skipped


def selftest():
    """Lines he really wrote, and the events they are."""
    want = [("New Year's Eve reception, $1,990. Open bar until 1. Hilltop bay views", "9PM-2AM", [("New Year's Eve reception, $1,990. Open bar until 1. Hilltop bay views", "21:00")]),
            ("14th Anniversary Party. Men only. Free entry for all until 10PM", "8PM", [("14th Anniversary Party. Men only. Free entry for all until 10PM", "20:00")]),
            ("Rocking Party with Velvet Storm 3, Bingo Bitch 7", "3PM", [("Rocking Party with Velvet Storm", "15:00"), ("Bingo Bitch", "19:00")]),
            ("Smart-Ass Trivia with AJ at 7", "2-5PM", [("Smart-Ass Trivia with AJ", "19:00")]),
            ("Drag Show 10, Go-Go's at 12", "10PM", [("Drag Show", "22:00"), ("Go-Go's", "00:00")]),
            ("Dancing after 11", "8PM", [("Dancing", "23:00")])]
    bad = [(w, got) for w, t, right in want for got in [[(x[0], x[2]) for x in _timed_parts(w, t)]] if got != right]
    for w, got in bad:
        print("WRONG", w, "->", got)
    print("guide lines: %d, %s" % (len(want), "OK" if not bad else "%d WRONG" % len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "coverage"
    if cmd == "selftest":
        sys.exit(selftest())
    if cmd == "parse":
        for r in parse(sys.argv[2]):
            print(r["kind"], r["dates"][0] if r["dates"] else "-", r["time"], "|",
                  " / ".join(r["venues"]), "|", r["what"][:70])
    elif cmd == "coverage":
        rep = coverage()
        for s in ("missing", "directory only", "covered"):
            vs = [x for x in rep if x["status"] == s]
            print("\n== %s (%d)" % (s, len(vs)))
            for x in vs:
                print("  %-44s rows %-3d dir:%s events:%d" % (
                    x["venue"][:44], x["burly_rows"], (x["in_directory"] or ["-"])[0][:30],
                    x["events_this_week"]))
    elif cmd == "fetch":
        wk = sys.argv[sys.argv.index("--week") + 1] if "--week" in sys.argv else None
        fetch(wk)
    elif cmd == "lane":
        import week as WK
        wk = sys.argv[sys.argv.index("--week") + 1] if "--week" in sys.argv else WK.window()[0].isoformat()
        evs, mode, skipped = lane(wk)
        print("burly lane for %s: %d events (%s); skipped %s" % (wk, len(evs), mode, skipped))
    elif cmd == "rows":
        wk = sys.argv[sys.argv.index("--week") + 1]
        rs = week_rows(wk)
        print(len(rs), "rows in", wk)
        for r in rs[:20]:
            print(r["date"], r["start_time"], r["venue"], "|", r["title"][:60])
    else:
        print(__doc__)
