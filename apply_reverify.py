"""Apply the re-verification of "unconfirmed" directory entries, trusting nothing unchecked.

Reads data/reverify/out_*.json (one verdict per entry from the research agents). A verdict of active or closed
is applied ONLY when this script itself fetches evidence_url and finds evidence_quote on the page (whitespace,
case and punctuation folded), and for active, evidence_date is 2025-06 or later. A plain HTTP fetch is tried
first, then headless Chromium for pages that need JavaScript or refuse plain clients. Anything not proven stays
unconfirmed, with the agent's one-line reason shown to readers. Writes data/pv_master.json and
data/reverify/applied.json (the audit trail).
"""
import asyncio, glob, html, json, re, sys, unicodedata, urllib.request

MASTER = "data/pv_master.json"
QUOTE_FIX = {  # the researcher paraphrased; these are the page's own words, re-read 2026-12-10 (still checked below)
    "lgbtq-game-night-group-meetup": ("Jeopardy Live! Fri, Dec 18 4:30 PM CST La Catrina Cantina", "2026-12-18"),
}
FORCE_UNCLEAR = {"industry-circuit-nights-at-industry-night-club": "Its listing gives hours but carries no date.",
                 "delice-pv-party-cruise": "Its own site lists 2027 departures, but listings give different days and times."}


def fold(s):
    s = unicodedata.normalize("NFKD", html.unescape(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def page_text(raw):
    raw = re.sub(r"(?s)<(script|style|noscript).*?</\1>", " ", raw)
    return fold(re.sub(r"<[^>]+>", " ", raw))


def fetch_wp(url):
    """Out & About PV sits behind Cloudflare for HTML but serves its own WordPress REST API; read the post there.
    Returns (folded text, publish date) or ("", "")."""
    m = re.match(r"https?://(?:www\.)?outandaboutpv\.com/(?:\?p=(\d+)|([^/?#]+))", url)
    if not m:
        return "", ""
    api = (f"https://outandaboutpv.com/wp-json/wp/v2/posts/{m.group(1)}" if m.group(1)
           else f"https://outandaboutpv.com/wp-json/wp/v2/posts?slug={m.group(2)}")
    try:
        req = urllib.request.Request(api, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124 Safari/537.36"})
        j = json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore"))
        j = j[0] if isinstance(j, list) and j else j
        if not isinstance(j, dict) or "content" not in j:
            return "", ""
        return page_text(j["title"]["rendered"] + " " + j["content"]["rendered"]), j.get("date", "")[:10]
    except Exception:
        return "", ""


def fetch_plain(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124 Safari/537.36",
                                                   "Accept-Language": "en-US,en;q=0.9"})
        return page_text(urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore"))
    except Exception:
        return ""


async def fetch_rendered(urls):
    from playwright.async_api import async_playwright
    out = {}
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36")
        for u in urls:
            try:
                pg = await ctx.new_page()
                await pg.goto(u, timeout=40000, wait_until="domcontentloaded")
                await pg.wait_for_timeout(3500)
                out[u] = fold(await pg.evaluate("document.body ? document.body.innerText : ''"))
                await pg.close()
            except Exception:
                out[u] = ""
        await b.close()
    return out


def quote_on(q, text):
    q = fold(q)
    if not q or not text:
        return False
    if q in text:
        return True
    words = q.split()  # allow a quote that was trimmed mid-way: 8 consecutive words is plenty to pin it to the page
    return len(words) >= 8 and any(" ".join(words[i:i + 8]) in text for i in range(len(words) - 7))


def main():
    verdicts = [v for f in sorted(glob.glob("data/reverify/out_*.json")) for v in json.load(open(f, encoding="utf-8"))]
    verdicts = [dict(v, evidence_quote=QUOTE_FIX[v["id"]][0], evidence_date=QUOTE_FIX[v["id"]][1]) if v.get("id") in QUOTE_FIX else v
                for v in verdicts]
    data = json.load(open(MASTER, encoding="utf-8"))
    by = {e["id"]: e for e in data}
    want = [v for v in verdicts if v.get("verdict") in ("active", "closed") and v.get("evidence_url")]
    texts, wp_dates = {}, {}
    for v in want:
        u = v["evidence_url"]
        if u in texts:
            continue
        t, d = fetch_wp(u)
        if t:
            texts[u], wp_dates[u] = t, d
        else:
            texts[u] = fetch_plain(u)
    retry = [u for u in texts if not any(quote_on(v.get("evidence_quote"), texts[u]) for v in want if v["evidence_url"] == u)]
    if retry:
        for u, t in asyncio.run(fetch_rendered(retry)).items():
            texts[u] = t or texts[u]
    audit, counts = [], {"active": 0, "closed": 0, "kept_unconfirmed": 0, "rejected_claims": 0, "missing": 0}
    seen = set()
    for v in verdicts:
        e = by.get(v.get("id"))
        if not e or e["status"] != "unverified":
            continue
        seen.add(e["id"])
        ok = False
        if e["id"] in FORCE_UNCLEAR:  # the researcher's own report flagged the evidence as undated
            v = dict(v, verdict="unclear", reason=FORCE_UNCLEAR[e["id"]])
        if v.get("verdict") in ("active", "closed") and v.get("evidence_url"):
            ok = quote_on(v.get("evidence_quote"), texts.get(v["evidence_url"], ""))
            if v["evidence_url"] in wp_dates:  # the post's own publish date beats the researcher's reading of it
                v = dict(v, evidence_date=wp_dates[v["evidence_url"]] or v.get("evidence_date"))
            if v["verdict"] == "active":
                ok = ok and str(v.get("evidence_date") or "") >= "2025-06"
        if ok:
            e["status"] = v["verdict"]
            e["last_seen"] = (v.get("evidence_date") or e.get("last_seen") or "")[:10]
            e["sources"] = [v["evidence_url"]] + [s for s in e.get("sources", []) if s != v["evidence_url"]]
            if (v.get("when_fix") or "").strip():
                e["when"] = v["when_fix"].strip()
            e.pop("unv_reason", None)
            counts[v["verdict"]] += 1
        else:
            if v.get("verdict") in ("active", "closed"):
                counts["rejected_claims"] += 1
            reason = (v.get("reason") or "").strip()
            e["unv_reason"] = reason if reason and not re.search(r"(?i)\bconfirm\b|per source|the agent|I (did|could)", reason) else "Listings are thin or out of date."
            counts["kept_unconfirmed"] += 1
        audit.append({"id": e["id"], "claimed": v.get("verdict"), "applied": e["status"], "quote_found": ok,
                      "evidence_url": v.get("evidence_url"), "evidence_date": v.get("evidence_date"), "reason": v.get("reason")})
    for e in data:
        if e["status"] == "unverified" and e["id"] not in seen:
            counts["missing"] += 1
            e.setdefault("unv_reason", "Listings are thin or out of date.")
    # Still unproven AND nothing newer than 2023 anywhere: the honest place for it is "last heard of", not the live
    # directory. Undated listings stay unconfirmed (they may well be running); history entries are already history.
    vby = {v.get("id"): v for v in verdicts}
    for e in data:
        if e["status"] != "unverified" or e["kind"] == "history":
            continue
        years = [str(x)[:4] for x in (e.get("last_seen"), vby.get(e["id"], {}).get("evidence_date")) if x and str(x)[:4].isdigit()]
        if years and max(years) < "2024":
            e["status"], e["last_heard"] = "dormant", max(years)
            counts["dormant"] = counts.get("dormant", 0) + 1
    json.dump(data, open(MASTER, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(audit, open("data/reverify/applied.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(counts, "| still unconfirmed:", sum(1 for e in data if e["status"] == "unverified"))


if __name__ == "__main__":
    main()
