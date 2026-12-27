# PV Gays

Puerto Vallarta's weekly queer guide: every LGBTQ+ event in town for the coming week, plus a directory of bars,
beach clubs, drag venues, community groups and history. Every listing links to the public page it came from.

The site is `docs/index.html`, rebuilt every Sunday by `run_week.py`:

1. `scrapers/` read GayGuide Vallarta, the venues' own calendars and the event aggregators for the coming Monday to Sunday.
2. `merge_week.py` merges and dedupes them into `data/week_events.json` and scores each event with seahorses (1 to 5, how queer, not how good).
3. `data/picks/<monday>.json` holds the event of the week and three picks a day, each with a one-line pitch (`picks.py --draft` makes a starting point).
4. `build_site.py` and `build_cards.py` build the page and the nine social cards; `check_cards.py` re-reads every pick's own listing page before anything is published.

`python run_week.py` builds and checks without publishing. `python run_week.py --publish` pushes `docs/` only when every check passes and the picks are final.

Each new week is built on Sunday, waits on the branch `next-week`, and goes up at 11:10pm Puerto Vallarta time (.github/workflows/new-week.yml).
