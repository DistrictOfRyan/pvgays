"""Live check of every source URL cited in data/pv_master.json. Writes data/link_check.json.

ok    = the page answered 2xx/3xx, or (for Out & About PV, whose HTML sits behind a Cloudflare 403)
        its WordPress REST API confirms a post or page with that exact slug exists.
wall  = the host answered but refuses bots (401/403/429/999), so the link can't be confirmed either way.
dead  = 404/410, 5xx, DNS or connection failure.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def fetch(url, method="GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
                                                               "Accept-Language": "en-US,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            r.read(2048)
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return f"ERR {type(e).__name__}"


def oapv_slug_exists(url):
    path = urllib.parse.urlparse(url).path.strip("/")
    if not path:
        return True
    if "?" in url and "p=" in url:
        pid = re.search(r"[?&]p=(\d+)", url)
        if pid:
            return fetch(f"https://outandaboutpv.com/wp-json/wp/v2/posts/{pid.group(1)}?_fields=id") == 200
    slug = path.split("/")[-1]
    for kind in ("posts", "pages"):
        api = f"https://outandaboutpv.com/wp-json/wp/v2/{kind}?slug={urllib.parse.quote(slug)}&_fields=id"
        req = urllib.request.Request(api, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                if json.loads(r.read() or b"[]"):
                    return True
        except Exception:
            pass
    return False


def check(url):
    code = fetch(url)
    if isinstance(code, int) and code < 400:
        return url, code, "ok"
    host = urllib.parse.urlparse(url).hostname or ""
    if "outandaboutpv.com" in host and code in (403, 429, 503):
        if re.search(r"/(directory|category|tag)/", url):
            return url, code, "wall"   # not exposed by the REST API, so it can't be confirmed either way
        return url, code, "ok" if oapv_slug_exists(url) else "dead"
    if code in (401, 403, 429, 999):
        return url, code, "wall"
    return url, code, "dead"


def main():
    data = json.load(open(os.path.join(BASE, "data", "pv_master.json"), encoding="utf-8"))
    urls = sorted({u for e in data for u in e.get("sources", [])})
    with ThreadPoolExecutor(max_workers=16) as ex:
        res = list(ex.map(check, urls))
    out = {"total": len(res), "ok": sum(1 for r in res if r[2] == "ok"), "wall": sum(1 for r in res if r[2] == "wall"),
           "dead": sum(1 for r in res if r[2] == "dead"),
           "results": [{"url": u, "code": c, "verdict": v} for u, c, v in res]}
    json.dump(out, open(os.path.join(BASE, "data", "link_check.json"), "w", encoding="utf-8"), indent=1)
    print(f"total {out['total']}  ok {out['ok']}  wall {out['wall']}  dead {out['dead']}")
    return out


if __name__ == "__main__":
    main()
