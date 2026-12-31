"""Open every source behind the women's page again and look for the sentence each fact rests on (2026-12-30).

The page called a bar lesbian-owned for five months after two men bought it, because nobody opened its sources again. This
reads each one in data/women_pv.json and prints:

    GONE      the page opened and the quote is not on it any more: read it, then fix the entry or drop it (exit 1)
    not read  the page would not open for a program (Instagram and Facebook often won't): no verdict
    ok        the quote is still there

    python tools/check_women.py            about half a minute; the weekly run does this and works the GONE lines
    python tools/check_women.py --stamp    also writes today's date as "checked" when nothing is gone
"""
import html
import json
import os
import re
import sys
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import week as WK  # noqa: E402
DATA = os.path.join(HERE, "data", "women_pv.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Safari/537.36"
KINDS = ("weekly", "monthly", "performers", "headliners", "coming", "season", "spots", "groups", "welcoming", "men_only")


def fold(s):
    s = unicodedata.normalize("NFKD", html.unescape(html.unescape(s or "")))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip()


def get(url, agent=UA):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": agent, "Accept-Language": "en-US,en;q=0.9,es;q=0.7"}), timeout=30)
        return r.read(4_000_000).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001  a page that will not open is "not read", never "gone"
        return ""


def drawn(urls):
    """Pages whose words are put there by a script, opened in a hidden browser: {url: text}."""
    out = {}
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            for u in urls:
                g = b.new_page(user_agent=UA)
                try:
                    g.goto(u, wait_until="domcontentloaded", timeout=25000)
                    g.wait_for_timeout(5000)
                    out[u] = g.content() + " " + g.inner_text("body")
                except Exception:  # noqa: BLE001
                    pass
                g.close()
            b.close()
    except Exception as ex:  # noqa: BLE001
        print("hidden browser not available:", str(ex)[:80])
    return out


def there(quote, text):
    """The quote as printed, or each of its pieces when it skips a bit of the sentence."""
    t = " " + fold(re.sub(r"(?is)<(?:style|noscript)\b.*?</(?:style|noscript)>|<(?!script)[^>]+>", " ", text)) + " "
    return all(" " + fold(p) + " " in t or fold(p) in t for p in re.split(r"\s*(?:\.\.\.|…)\s*", quote) if fold(p))


def main():
    W = json.load(open(DATA, encoding="utf-8"))
    want = {}
    for k in KINDS:
        for x in W.get(k, []):
            for s in (x.get("sources") or [])[:1 if k in ("season", "spots", "men_only") else 9]:
                if s.get("url") and s.get("quote"):
                    want.setdefault((s["url"], s["quote"]), []).append(f'{k}: {x.get("name") or x.get("title")}')
    urls = sorted({u for u, _ in want})
    with ThreadPoolExecutor(8) as ex:
        text = dict(zip(urls, ex.map(get, urls)))
    miss = [(u, q) for u, q in want if not there(q, text[u])]
    again = drawn(sorted({u for u, _ in miss if "instagram.com" not in u and "facebook.com" not in u}))
    gone = unread = 0
    for (u, q), who in sorted(want.items(), key=lambda i: i[1]):
        if (u, q) not in miss or there(q, again.get(u, "")):
            continue
        body = fold(re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<[^>]+>", " ", again.get(u) or text[u]))
        if "instagram.com" in u or "facebook.com" in u or len(body) < 400 or re.search(r"just a moment|access denied|verify you are human|enable javascript", body[:600]):
            unread += 1
            print("not read", " / ".join(who), u)
        else:
            gone += 1
            print("GONE    ", " / ".join(who), u, "|", q[:110])
    print(f"women's page sources: {len(want)} facts on {len(urls)} pages, {len(want) - gone - unread} still there, {unread} not read, {gone} gone")
    if "--stamp" in sys.argv and not gone:
        s = open(DATA, encoding="utf-8").read()
        open(DATA, "w", encoding="utf-8", newline="\n").write(re.sub(r'"checked": "[\d-]*"', f'"checked": "{WK.today_pv().isoformat()}"', s, count=1))
    return 1 if gone else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
