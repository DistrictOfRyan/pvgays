"""picks.ics and es/picks.ics: the three picks a day as a calendar people subscribe to once (2026-12-23).

Read back out of the finished pages, so the calendar can never say something the page does not. Start times are the
listings' own, in UTC (Vallarta is UTC-6 all year); no end time is given because listings rarely have one. A start
before 6am belongs to the night before, the way the agenda lists it ("12am Friday" is the end of Friday night).
"""
import datetime as dt
import json
import os
import re


def read_page(html):
    out = {}
    for name in ("WEEK", "CONFIG"):
        m = re.search(r"\b(?:const|var|let)\s+%s\s*=\s*" % name, html)
        out[name] = json.JSONDecoder().raw_decode(html[m.end():])[0]
    return out


def code(s):
    """The short code app.js puts in a shared link."""
    h = 5381
    for ch in s:
        h = ((h * 33) ^ ord(ch)) & 0xFFFFFFFF
    d, n = "", h
    while n:
        d, n = "0123456789abcdefghijklmnopqrstuvwxyz"[n % 36] + d, n // 36
    return d or "0"


def esc(s):
    return re.sub(r"([\\;,])", r"\\\1", str(s or "")).replace("\n", "\\n")


def fold(line):
    """RFC 5545: at most 75 bytes a line, never cutting a character in half."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > (75 if not out else 74):
            out.append(cur)
            cur = ""
        cur += ch
    return "\r\n ".join(out + [cur])


def feed(html, url, es=False):
    pg = read_page(html)
    by_id = {e["id"]: e for e in pg["WEEK"]}
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    name = "PV Gays: tres planes al día" if es else "PV Gays: three picks a day"
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//PV Gays//pvgays.com//" + ("ES" if es else "EN"), "CALSCALE:GREGORIAN",
         "METHOD:PUBLISH", "X-WR-CALNAME:" + esc(name), "NAME:" + esc(name), "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H"]
    n = 0
    for day, rows in sorted(pg["CONFIG"]["day_picks"].items()):
        for p in rows:
            e = by_id.get(p["id"])
            if not e:
                continue
            d = dt.datetime.fromisoformat(e["date"])
            if e.get("start_time"):
                h, m = map(int, e["start_time"].split(":"))
                d += dt.timedelta(days=1 if h < 6 else 0, hours=h + 6, minutes=m)
                start = "DTSTART:" + d.strftime("%Y%m%dT%H%M%SZ")
            else:
                start = "DTSTART;VALUE=DATE:" + d.strftime("%Y%m%d")
            link = "%s%s?e=%s&utm_source=calendar&utm_medium=feed" % (url, "es/" if es else "", code(e["id"]))
            top = ("Nuestro favorito del día. " if es else "Our top pick of the day. ") if p.get("top") else ""
            L += ["BEGIN:VEVENT", "UID:%s@pvgays.com" % e["id"], "DTSTAMP:" + stamp, start, "SUMMARY:" + esc(p.get("title") or e["title"]),
                  "LOCATION:" + esc(", ".join(x for x in (e.get("venue"), e.get("address"), "Puerto Vallarta") if x)),
                  "DESCRIPTION:" + esc(top + (p.get("pitch") or "") + "\n" + link), "URL:" + link, "TRANSP:TRANSPARENT", "END:VEVENT"]
            n += 1
    return "\r\n".join(fold(x) for x in L + ["END:VCALENDAR"]) + "\r\n", n


def build(html_en, html_es, docs, url):
    counts = []
    for html, path, es in ((html_en, "picks.ics", False), (html_es, os.path.join("es", "picks.ics"), True)):
        text, n = feed(html, url, es)
        open(os.path.join(docs, path), "w", encoding="utf-8", newline="").write(text)
        counts.append(n)
    return "calendar feeds %d EN, %d ES" % tuple(counts)
