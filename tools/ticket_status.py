"""Are the tickets we list still on sale? Reads each Eventbrite page this week's list links to (2026-12-30: The Top's New
Year's Eve dinner sold out while we still printed its price).

    python tools/ticket_status.py [--from 2026-12-30]          say what changed
    python tools/ticket_status.py --save                       write "Sold out" over the price of what is gone
    python tools/ticket_status.py --selftest

Eventbrite's own page says it in one place: "salesStatus":{"salesStatus":"sold_out"...}. The schema.org block still said
InStock for a sold-out dinner, so it is not read. A page that can't be read changes nothing.
"""
from __future__ import annotations
import argparse, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEEK = ROOT / "data" / "week_events.json"
STATUS = re.compile(r'"salesStatus"\s*:\s*\{\s*"salesStatus"\s*:\s*"([a-z_]+)"')
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36", "Accept-Language": "en-US,en"}


def read(url: str) -> str:
    """'sold_out', 'on_sale', 'sales_ended'... or '' when the page doesn't say."""
    import requests
    try:
        r = requests.get(url, headers=UA, timeout=25)
    except requests.RequestException:
        return ""
    return status_in(r.text) if r.ok else ""


def status_in(text: str) -> str:
    m = STATUS.search(text or "")
    return m.group(1) if m else ""


def links(e) -> list:
    return [u for u in dict.fromkeys([e.get("url") or "", *(e.get("sources") or [])]) if re.search(r"//(?:www\.)?eventbrite\.[a-z.]+/e/", u)]


def check(events: list, first: str) -> list:
    """[(row, url, status)] for every dated row from `first` on that links to an Eventbrite event page of its own."""
    rows = [(e, u) for e in events if (e.get("date") or "") >= first for u in links(e)[:1]]
    seen = {u for _, u in rows}
    with ThreadPoolExecutor(8) as ex:
        got = dict(zip(sorted(seen), ex.map(read, sorted(seen))))
    return [(e, u, got[u]) for e, u in rows]


def selftest() -> int:
    assert status_in('x "salesStatus":{"salesStatus":"sold_out","startSalesDate":null} y') == "sold_out"
    assert status_in('"availability": "InStock"') == ""
    assert links({"url": "https://gaypv.com/x", "sources": ["https://www.eventbrite.com.mx/e/a-1", "https://www.eventbrite.com/o/b"]}) == ["https://www.eventbrite.com.mx/e/a-1"]
    print("ticket status selftest OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="first", default=date.today().isoformat())
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    o = ap.parse_args()
    if o.selftest:
        return selftest()
    raw = WEEK.read_bytes().decode("utf-8")
    week = json.loads(raw)
    events = week if isinstance(week, list) else week["events"]
    found = check(events, o.first)
    gone = [(e, u) for e, u, s in found if s == "sold_out"]
    new = [(e, u) for e, u in gone if "sold out" not in (e.get("price") or "").lower()]
    back = [(e, u) for e, u, s in found if s == "on_sale" and "sold out" in (e.get("price") or "").lower()]
    unread = [(e, u) for e, u, s in found if not s]
    print(f"{len(found)} rows with a ticket page, {len(gone)} sold out, {len(new)} of them new, {len(unread)} pages say nothing")
    for e, u in new:
        print("  SOLD OUT", e["date"], e["title"], "|", e["venue"], "|", e.get("price"), "|", u)
    for e, u in back:
        print("  ON SALE AGAIN", e["date"], e["title"], "|", u)
    for e, u in unread:
        print("  no answer", e["date"], e["title"][:60], u)
    if o.save and new:
        for e, _ in new:
            e["price"] = "Sold out"
        s = json.dumps(week, ensure_ascii=False, indent=1)
        WEEK.write_bytes((s.replace("\n", "\r\n") if "\r\n" in raw else s).encode("utf-8"))
        print("saved")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
