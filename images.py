"""Pictures for the week: a small thumbnail of each event's own flyer (2026-12-11).

The owner: "gaypv.com is another site ... lets also make sure our site is better than theirs. it has pictures and such."
Each event's first source page usually names a share image (og:image): the flyer the venue or organizer posted. We read
it, cut a 240px square thumbnail into docs/thumbs/, and the row links the picture back to that source page.

Not used: Instagram and Facebook (their image links expire within days), gaypv.com (a rival guide's uploads), and any
image that turns up on many different events from one site, which is that site's logo rather than a flyer.
Cache: data/event_images.json, keyed by source URL; a page is read again after 7 days.
"""
import hashlib
import io
import json
import os
import re
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data", "event_images.json")
THUMBS = os.path.join(HERE, "docs", "thumbs")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SKIP = ("instagram.com", "facebook.com", "fb.com", "gaypv.com", "cdninstagram", "fbcdn")
OG = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image(?::secure_url)?|twitter:image)["\'][^>]*content=["\']([^"\']+)'
                r'|<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\'](?:og:image|twitter:image)["\']', re.I)
SIZE = 240


def host(u):
    return re.sub(r"^www\.", "", u.split("/")[2]) if u.startswith("http") else ""


def source_for(e):
    return next((u for u in e.get("sources") or [] if u.startswith("http") and not any(s in u for s in SKIP)), "")


def get(u, limit=6_000_000):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "en-US"}), timeout=25)
    return r.headers.get("Content-Type", ""), r.read(limit)


def og_image(page):
    try:
        ctype, body = get(page, 1_500_000)
    except Exception:
        return ""
    text = body.decode("utf-8", "replace")
    m = OG.search(text)
    img = (m.group(1) or m.group(2)) if m else ""
    if not img:  # GayGuide Vallarta names no share image; its event flyer sits in the page under Calendar/Images
        m = re.search(r'<img src="(https?://admin\.gayguidevallarta\.com/Calendar/Images/[^"]+)"', text)
        img = m.group(1) if m else ""
    img = img.replace("&amp;", "&").strip()
    if img.startswith("//"):
        img = "https:" + img
    elif img.startswith("/"):
        img = "/".join(page.split("/")[:3]) + img
    return "" if (not img.startswith("http") or any(s in img for s in SKIP) or re.search(r"logo|favicon|placeholder|default", img, re.I)) else img


def thumb(img):
    """Cut the thumbnail; returns its site path, or "" when the file isn't a usable picture."""
    from PIL import Image
    name = hashlib.sha1(img.encode()).hexdigest()[:16] + ".webp"
    out = os.path.join(THUMBS, name)
    if os.path.exists(out):
        return "thumbs/" + name
    try:
        ctype, body = get(img)
        im = Image.open(io.BytesIO(body))
        if min(im.size) < 160:  # an icon, not a flyer
            return ""
        im = im.convert("RGB")
        w, h = im.size
        s = min(w, h)
        # flyers put the name up top: crop square from the top third rather than the dead center
        top = 0 if h > w else 0
        left = (w - s) // 2
        im = im.crop((left, top if h <= w else int((h - s) * 0.25), left + s, (top if h <= w else int((h - s) * 0.25)) + s))
        im = im.resize((SIZE, SIZE), Image.LANCZOS)
        os.makedirs(THUMBS, exist_ok=True)
        im.save(out, "WEBP", quality=72, method=6)
        return "thumbs/" + name
    except Exception:
        return ""


def attach(week, log=print):
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    today = date.today()
    fresh = lambda c: c and date.fromisoformat(c.get("checked", "2000-01-01")) > today - timedelta(days=7)
    srcs = sorted({source_for(e) for e in week} - {""})
    todo = [s for s in srcs if not fresh(cache.get(s))]
    with ThreadPoolExecutor(8) as ex:
        for s, img in zip(todo, ex.map(og_image, todo)):
            cache[s] = {"og": img, "checked": today.isoformat(), "thumb": (cache.get(s) or {}).get("thumb", "") if img == (cache.get(s) or {}).get("og") else ""}
    # one image on many different events from one site is the site's logo or banner, not a flyer
    per = Counter((host(s), cache[s]["og"]) for s in srcs if cache.get(s, {}).get("og"))
    titles = {}
    for e in week:
        s = source_for(e)
        if s and cache.get(s, {}).get("og"):
            titles.setdefault((host(s), cache[s]["og"]), set()).add(re.sub(r"\W+", " ", e["title"].lower())[:30])
    generic = {k for k, n in per.items() if len(titles.get(k, ())) >= 4}
    need = sorted({cache[s]["og"] for s in srcs if cache.get(s, {}).get("og") and (host(s), cache[s]["og"]) not in generic
                   and not cache[s].get("thumb")})
    with ThreadPoolExecutor(8) as ex:
        made = dict(zip(need, ex.map(thumb, need)))
    for s in srcs:
        c = cache.get(s) or {}
        if c.get("og") in made:
            c["thumb"] = made[c["og"]]
        if (host(s), c.get("og")) in generic:
            c["thumb"] = ""
    json.dump(dict(sorted(cache.items())), open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    n = 0
    for e in week:
        c = cache.get(source_for(e)) or {}
        if c.get("thumb") and os.path.exists(os.path.join(HERE, "docs", c["thumb"])):
            e["img"], e["img_src"] = c["thumb"], source_for(e)
            n += 1
        else:
            e.pop("img", None)
    return f"pictures {n}/{len(week)} (sources read {len(todo)}, logos skipped {len(generic)})"


if __name__ == "__main__":
    W = json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
    print(attach(W))
    print(Counter(host(e["img_src"]) for e in W if e.get("img")).most_common())
