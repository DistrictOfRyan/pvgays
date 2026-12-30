"""The city's own part of community_sources.py: its places, the calendars it reads already, its model, and the rows it hands over.

  python community_local.py --lane 2027-01-04     read every sent calendar again and write data/week_raw/community.json for that week
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "scrapers")]
FILE = os.path.join(HERE, "data", "community_sources.json")
PRIVATE = os.path.join(os.environ.get("PV_TIPS") or os.path.join(HERE, "social", "tips"), "held_sources.json")      # git-ignored: links nobody has checked yet
LANE = os.path.join(HERE, "data", "week_raw", "community.json")

# read every week already, by their own steps (scrapers/, ahead.py, runs.py). A Facebook page counts when it's in data/fb_pages.json.
READ = {"gayguidevallarta.com": "The Gay Guide Vallarta", "gaypv.com": "GayPV", "gaypv.mx": "GayPV", "outandaboutpv.com": "Out & About PV", "outxout.com": "Out x Out",
        "act2pv.com": "Act2PV", "thepalmcabaret.com": "The Palm Cabaret", "coco-cabaret.com": "Coco Cabaret", "casacupula.com": "Casa Cupula", "poolclubpv.com": "Pool Club PV",
        "blackmirrorpv.com": "Black Mirror PV", "cheekypv.com": "Cheeky", "bluechairs.com": "Blue Chairs", "mantamarvallarta.com": "Mantamar", "papipv.com": "Papi PV",
        "industryclubpv.com": "Industry Night Club PV", "teatrovallarta.com": "Teatro Vallarta", "eaglepuertovallarta.com": "Eagle Puerto Vallarta", "playroompv.com": "Playroom PV",
        "lunaloungebucerias.com": "Luna Lounge", "jetsnakedbeach.com": "Jet's Naked Beach", "showmepv.com": "Show Me PV", "visitpuertovallarta.com": "Visit Puerto Vallarta",
        "sailorgay.com": "Sailor Gay", "almarresort.com": "Almar Resort"}
READ_PATHS = {"meetup.com/puerto-vallarta-lgbtq-game-group": "the LGBTQ+ Game Night Group", "calendar.google.com/calendar/ical/playroompvinfo%40gmail.com": "Playroom PV",
              "eventbrite.com/d/mexico--puerto-vallarta": "Eventbrite in Vallarta"}


def already(url):
    """The name of a calendar the weekly run reads already, or ''."""
    from community_sources import key
    k = key(url)
    h = k.split("/")[0]
    if h in READ:
        return READ[h]
    for p, name in READ_PATHS.items():
        if k.startswith(p):
            return name
    if h == "facebook.com" and "/events/" not in k:
        page = re.sub(r"^facebook\.com/(?:profile\.php\?id=|people/[^/]+/|pages/[^/]+/)?", "", k).split("/")[0].split("&")[0]
        for p in json.load(open(os.path.join(HERE, "data", "fb_pages.json"), encoding="utf-8"))["pages"]:
            if p["page"].lower() == page:
                return p["venue"] or p["page"]
    return ""


_V = None


def place(*names):
    """The place in our directory that these names are, with ours=True for a gay bar, club or group and False for a friendly one."""
    global _V
    if _V is None:
        from aggregators import Venues
        _V = Venues()
    m = _V.match(*[n for n in names if n])
    if not m:
        return None
    return {"name": m["name"], "neighborhood": m["neighborhood"], "address": m["address"], "why": m["reason"],
            "ours": m["level"] >= 4 and not re.search(r"friendly|hosts|hosting|welcom", m["reason"], re.I)}


def refuse(name, url):
    """Why this one never goes up, or ''."""
    import blocklist
    return "a venue the owner keeps off the site" if blocklist.blocked({"name": name, "url": url}) else ""


def ask(system, user):
    """One question to the small model, answered in JSON."""
    import es as ES
    from openai import OpenAI
    client = OpenAI(api_key=ES._creds("WORKER_API_KEY"), base_url=ES._creds("WORKER_BASE_URL") or "https://api.deepseek.com", timeout=90)
    r = client.chat.completions.create(model=ES._creds("WORKER_MODEL") or "deepseek-chat", temperature=0, response_format={"type": "json_object"},
                                       messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    return json.loads(r.choices[0].message.content)


def lane(rows, days):
    """The rows for those days, in the shape merge_week.py reads."""
    from community_sources import by_day
    out = []
    for e in by_day(rows, set(days)):
        out.append({"title": e["title"], "date": e["date"], "start_time": e["start_time"], "end_time": e["end_time"], "time_label": None, "venue": e["venue"], "address": e["address"],
                    "neighborhood": e["neighborhood"], "price": e["price"] or None, "url": e["url"], "source": e["source"], "description": e["description"], "category_hint": "",
                    "queer_basis": e["basis"], "recurring_label": "", "multi_day": bool(e.get("last_day")), "site_schedule": True})
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import datetime as dt
    import community_sources as CS
    start = dt.date.fromisoformat(sys.argv[sys.argv.index("--lane") + 1])
    rows, report = CS.refresh()
    out = lane(rows, [(start + dt.timedelta(i)).isoformat() for i in range(7)])
    later = lane(rows, [(start + dt.timedelta(i)).isoformat() for i in range(7, 150)])      # ahead.py puts these on the months to come
    os.makedirs(os.path.dirname(LANE), exist_ok=True)
    CS.write(LANE, {"lane": "community", "run_at": dt.datetime.now().isoformat(timespec="seconds"), "week": start.isoformat(), "events": out, "later": later, "dropped": [], "sources_tried": report})
    print("\n".join(report + ["community: %d events this week and %d later, from %d calendars" % (len(out), len(later), len(report))]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
