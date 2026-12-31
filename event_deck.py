"""Cards and captions for the big-week posts in data/big_events_plan.json. Every fact on a card comes from the guide named by the
row (data/guides/<guide>.json), only shortened, and reads as it will on the day of the post: a sale that has ended by then is gone
(the guide's "changes", see guides.on_day). The cover line ("sub") and the Wednesday captions are written by hand in the plan, and
the chrome ("day 5 of 10", "Also today") is written here.

Two kinds have no guide ("guide": "own"). "week" is the post pinned to the top of the profile, the regular nights drawn by
every_week_deck.py. "town" is a post about one thing in town, mostly the Wednesday news (an opening, a closing, a move, a first or a
last): its cards and its sources are in the row itself, each source with the address, the day it was read and its own words.

    python event_deck.py 2027-01-28-bear-today --out FOLDER    one post
    python event_deck.py --ahead 14 [--today 2026-12-30]       every ready row in that window, into docs/cards/events/<id>/

Output: en-01.png, es-01.png ... (1080x1350), the same as .jpg, caption.txt and cards.json (the text on each card).
Exit 0 = drawn, 1 = something does not fit or could not be drawn, 2 = no such post, or a kind or status this does not draw.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guides as GD  # noqa: E402

PLAN = os.path.join(HERE, "data", "big_events_plan.json")
KINDS = ("today", "days", "choose", "who", "news", "week", "town")
TWO_POSTS = ("days", "week")  # ten English cards, then ten Spanish ones 5 minutes later; every other kind is one post
PV = dt.timezone(dt.timedelta(hours=-6))  # no daylight saving
SITE = "pvgays.com/"

MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
          "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]}
DOW = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
       "es": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]}
SHORT = {"en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "es": ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]}
# the places the guide names in its day lists, as each language spells them
VENUES = ["Blue Chairs beach", "playa de Blue Chairs", "Blue Chairs", "Hotel Delfin", "Hotel Delfín", "CC Slaughters", "Casa Cúpula", "Cheeky"]
TAGS = {"bear-week-2027": "#PuertoVallarta #GayPV #BearWeekVallarta #SemanaDelOso #VallartaGay",
        "pride-2027": "#PuertoVallarta #GayPV #VallartaPride #VallartaGay #OrgulloLGBT",
        "own": "#PuertoVallarta #GayPV #VallartaGay #GayPuertoVallarta"}
MOST_TAGS = 6
# the flags across the top: the bear flag's seven stripes with a paw print, the rainbow's six with the weekly slides' star
FLAGS = {"bear-week-2027": ("paw", ("#7b4a1f", "#dc6a0b", "#fbc83a", "#f1d8a8", "#ffffff", "#8a8790", "#16131b")),
         "pride-2027": ("star", ("#e63b3f", "#ff8c1a", "#ffd83a", "#1fa64a", "#2f6fe0", "#9445c4"))}
FLAGS_END = 118  # px; the longest flag ends at 104, and no text may start above this
HOLDS = {"today": 3}  # days a check of the facts holds for a festival day's post; every other kind 7


class Fit(Exception):
    pass


def rows():
    with open(PLAN, encoding="utf-8") as f:
        posts = json.load(f)["posts"]
    for r in posts:
        if r.get("kind") == "week":  # its facts are read again by every Sunday's build, so it goes by that day and is drawn again after it
            with open(os.path.join(HERE, "data", "regular_nights.json"), encoding="utf-8") as f:
                r["checked"] = json.load(f)["checked"]
    return posts


def load_guide(gid, day=None):
    """The guide, or with a day, the guide as it reads on that day. "own" = the row brings its own facts, so nothing is due to change."""
    if gid == "own":
        return {"changes": []}
    with open(os.path.join(HERE, "data", "guides", gid + ".json"), encoding="utf-8") as f:
        g = json.load(f)
    return GD.on_day(g, day) if day else g


def today_pv():
    return dt.datetime.now(PV).date()


def stale(row, guide, today):
    """Why the row's facts can't be trusted on the day it posts: never checked, checked too long before, or checked before
    something was due to change. 'checked' is the day a person or a run read the guide's sources again for this row."""
    try:
        checked = dt.date.fromisoformat(row.get("checked") or "")
    except ValueError:
        return ["its facts have no 'checked' date: read the guide's sources again and write that day in the row"]
    if checked > today:
        return [f"'checked' says {checked}, which hasn't come yet"]
    posts, out = dt.date.fromisoformat(row["date"]), []
    most = HOLDS.get(row.get("kind"), 7)
    if (posts - checked).days > most:
        out.append(f"its facts were checked {checked}, {(posts - checked).days} days before it posts, and a check holds {most}: read them again")
    for c in guide.get("changes", []):
        if checked <= dt.date.fromisoformat(c["after"]) < posts:
            out.append(f"its facts were checked {checked}, and this changes after {c['after']}: {c['what']} {c['url']}")
    return out


# ------------------------------------------------------------------ reading the guide

def plain(s):
    """Links and bold stripped to their words."""
    return re.sub(r"\*\*", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s or "")).strip()


def cap(s):
    return s[:1].upper() + s[1:]


def month_day(d, lang):
    return f"{MONTHS['en'][d.month - 1]} {d.day}" if lang == "en" else f"{d.day} de {MONTHS['es'][d.month - 1]}"


def block_date(text, lang, year):
    """The date in an h3 like 'Friday, January 22' or 'Viernes 22 de enero', else None."""
    for n, m in enumerate(MONTHS[lang], 1):
        hit = re.search(rf"\b{m} (\d{{1,2}})\b" if lang == "en" else rf"\b(\d{{1,2}}) de {m}\b", text, re.I)
        if hit:
            return dt.date(year, n, int(hit.group(1)))
    return None


def section(guide, lang, ids):
    """The blocks under the h2 whose id is one of ids, up to the next h2."""
    out, on = [], False
    for b in guide[lang]["blocks"]:
        if b["type"] == "h2":
            on = b.get("id") in ids
        elif on:
            out.append(b)
    if not out:
        raise Fit(f"guide has no section {ids} ({lang})")
    return out


def first(blocks, kind):
    return next(b for b in blocks if b["type"] == kind)


def day_lists(guide, lang):
    """({date: items}, the 'On every day' items) from the day-by-day section."""
    days, every, key = {}, [], None
    year = int(guide["dates"]["start"][:4])
    for b in section(guide, lang, ("days", "dias")):
        if b["type"] == "h3":
            key = block_date(b["text"], lang, year) or "every"
        elif b["type"] == "ul" and key == "every":
            every += b["items"]
        elif b["type"] == "ul" and key:
            days.setdefault(key, []).extend(b["items"])
    return days, every


def start_label(when, lang):
    """The start hour of '1 to 7pm', 'Noon to 5pm', 'From 10pm', '11am or 1pm', '9am check-in, 9:45am departure' ..."""
    low = when.lower()
    if low.startswith(("noon", "mediod")):
        return "Noon" if lang == "en" else "Mediodía"
    nums = re.findall(r"(\d{1,2}(?::\d\d)?)\s*(am|pm)?", low)
    if not nums:
        raise Fit(f"no hour in {when!r}")
    hour, half = nums[0]
    half = half or next((h for _, h in nums[1:] if h), "")
    if not half:
        raise Fit(f"no am or pm in {when!r}")
    return hour + half


def parse_item(raw, lang):
    """'1 to 7pm: Bears Gone Bare pool party, Cheeky, US$30, men only' -> left hour, heading, smaller line."""
    text = plain(raw)
    when, sep, rest = text.partition(": ")
    if not sep:
        raise Fit(f"no time in item {text!r}")
    head, _, tail = rest.partition(", ")
    if tail.startswith("ganadora del Grammy, "):
        head, tail = head + ", ganadora del Grammy", tail.split(", ", 1)[1]
    return {"left": start_label(when, lang), "head": cap(head), "sub": " · ".join(x for x in (cap(when), tail) if x), "raw": text}


def every_day(guide, lang, day):
    """Short entries for the foot of a day: the 'On every day' items that are on that date, then the shows in town."""
    _, every = day_lists(guide, lang)
    out = []
    for raw in every:
        text = plain(raw)
        name = re.match(r"\[([^\]]+)\]", raw)
        name = name.group(1) if name else text.split(":")[0].split(",")[0]
        nums = [int(x) for x in (re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)\b", text) if lang == "en" else
                                 re.findall(r"(?:lunes|martes|miércoles|jueves|viernes|sábado|domingo) (\d{1,2})\b", text))]
        if len(nums) < 2:
            raise Fit(f"no dates in every-day item {text!r}")
        if not nums[0] <= day.day <= nums[1]:
            continue
        hours = re.search(r"\d{1,2}pm (?:to|a) \d{1,2}am", text)
        bits = [name]
        djs = re.search(r"DJs (?:in order|en orden): (.+)$", text)
        if djs:
            bits.append(names(djs.group(1))[day.day - nums[0]])
        if hours:
            bits.append(hours.group(0))
        if "men only" in text or "solo hombres" in text:
            bits.append("men only" if lang == "en" else "solo hombres")
        if "pool party" in text:
            bits.append("pool party with pass" if lang == "en" else "pool party con pase")
        if "theme" in text or "tema" in text:
            bits.append("a theme night" if lang == "en" else "noche temática")
        out.append(", ".join(bits))
    return out + in_town(guide, lang, day)


def in_town(guide, lang, day):
    """'KEiiNO at Coco Cabaret, 5pm', from the 'Also in town' items that give a day, an hour and an address."""
    if not any(b.get("id") in ("town", "ciudad") for b in guide[lang]["blocks"]):
        return []
    out = []
    for raw in first(section(guide, lang, ("town", "ciudad")), "ul")["items"]:
        name, text = re.match(r"\[([^\]]+)\]", raw), plain(raw)
        hour = re.search(rf"\b{DOW[lang][day.weekday()]} (?:the )?{day.day}(?:st|nd|rd|th)? (?:at|a las|a la) (\d{{1,2}}(?::\d\d)?[ap]m)", text, re.I)
        place = re.search(r"([A-ZÁÉÍÓÚÑ][\w']+(?: [A-ZÁÉÍÓÚÑ][\w']+)*), [A-ZÁÉÍÓÚÑ][^,:;]* \d+", text)
        if name and hour and place:
            out.append(f"{name.group(1)} {L(lang, 'at', 'en')} {place.group(1)}, {hour.group(1)}")
    return out


def names(text):
    """'A, B and C' or 'A, B y C' -> [A, B, C]."""
    return [x.strip() for x in re.split(r", | and | y ", text.strip().rstrip(".")) if x.strip()]


def guide_url(guide, lang):
    return SITE + ("guides/" if lang == "en" else "es/guias/") + guide[lang]["slug"]


def link_of(row, guide, lang):
    """The address a row's caption must carry: its own, or its guide's."""
    return (row.get("link") or {}).get(lang) or guide_url(guide, lang)


# ------------------------------------------------------------------ the cards

def tie(s):
    """Hold hours, dates, street numbers, venues and 'A & B' names together, so a line never ends on '1 to' or '10 de'."""
    s = re.sub(r"\b(\d{1,2}(?::\d\d)?(?:am|pm)?|Noon|Mediodía) (to|a|al) (?=(?:\d{1,2}(?::\d\d)?(?:am|pm)?|midnight|medianoche)\b)", "\\1\u00a0\\2\u00a0", s)
    s = re.sub(r"\b([A-ZÁÉÍÓÚ][a-záéíóúñ]+) (?=\d)", "\\1\u00a0", s)  # January 22, Badillo 329c
    s = re.sub(r"\b(from|at|until|(?:(?:a|desde|hasta) )?las?) (?=\d{1,2}(?::\d\d)?(?:am|pm)\b)",
               lambda m: m.group(1).replace(" ", "\u00a0") + "\u00a0", s)  # at 6pm, a las 6pm
    s = re.sub(r"\b(\d+) (?=(?:men|hombres|pesos|DJs)\b)", "\\1\u00a0", s)
    s = re.sub(rf"\b(\d{{1,2}}) de (?=(?:{'|'.join(MONTHS['es'])})\b)", "\\1\u00a0de\u00a0", s)
    for v in VENUES:
        s = s.replace(v, v.replace(" ", "\u00a0"))
    return s.replace(" & ", "\u00a0&\u00a0")


DOT = '<span class="dot"> · </span>'  # TIDY turns it into a plain line break where a line ends


def esc(s):
    return html.escape(tie(s), quote=True).replace(" · ", DOT)


def L(lang, en, es):
    return en if lang == "en" else es


def li(left, head, sub="", cls=""):
    small = " word" if len(left) > 6 else ""
    return (f'<li class="{cls}"><i class="{small.strip()}">{esc(left)}</i><div><h3>{esc(head)}</h3>'
            + (f'<div class="where">{esc(sub)}</div>' if sub else "") + "</div></li>")


def block(head, text="", cls=""):
    return f'<li class="one {cls}"><div>' + (f"<h3>{esc(head)}</h3>" if head else "") + (f"<p>{esc(text)}</p>" if text else "") + "</div></li>"


def bold_lead(raw):
    """'**Heading:** the rest' -> (heading, rest)."""
    m = re.match(r"\*\*(.+?)\*\*\s*(.*)$", raw, re.S)
    return (plain(m.group(1)).rstrip(":.,"), cap(plain(m.group(2)))) if m else ("", plain(raw))


def card(eyebrow, title, items=(), date="", foot="", kind="list", cls="", html_extra=""):
    return {"kind": kind, "eyebrow": eyebrow, "title": title, "items": list(items), "date": date, "foot": foot, "cls": cls, "extra": html_extra}


def cover(row, guide, lang):
    g, title = guide[lang], L(lang, tie(row["title"]["en"]), row["title"]["es"])  # "May 24 to 30" on one line; the Spanish would be too long
    when = "" if re.search(r"\d", title) else g["eyebrow"].split(" · ", 1)[-1]  # a title with the dates in it needs no date line
    return card(f"PV Gays · {g['h1']} {g['h1em']}", title, date=when, kind="cover", foot=L(lang, "Swipe", "Desliza"), html_extra=row["sub"][lang])


def spanish_at(row, english):
    """What the English cover says about the Spanish cards. A day-by-day post goes up as two posts, so its Spanish is the next one."""
    return "Español en el siguiente post" if row["kind"] in TWO_POSTS else f"Español en la lámina {english + 1}"


def address(guide, lang, eyebrow, head, items=()):
    return card(eyebrow, head, items, kind="address", html_extra=guide_url(guide, lang))


def callout(guide, lang):
    """The guide's box of things to know before paying, as list rows."""
    return [block(*bold_lead(x)) for x in first(guide[lang]["blocks"], "callout")["paras"]]


def day_foot(guide, lang, day, label):
    also = DOT.join(f"<span>{esc(x)}</span>" for x in every_day(guide, lang, day))
    return (f'<p class="also"><b>{label}</b> {also}</p>' if also else "") + f'<p class="url">{esc(guide_url(guide, lang))}</p>'


def day_card(guide, lang, days, label):
    """One card for one date, or for the first two dates together. label = what the foot calls the rest of that day."""
    start, end = (dt.date.fromisoformat(guide["dates"][k]) for k in ("start", "end"))
    listed, _ = day_lists(guide, lang)
    total = (end - start).days + 1
    items = []
    for d in days:
        if not listed.get(d):
            raise Fit(f"guide has no list for {d} ({lang})")
        if len(days) > 1:
            items.append(f'<li class="sub"><h4>{esc(DOW[lang][d.weekday()])} {d.day}</h4></li>')
        for raw in listed[d]:
            x = parse_item(raw, lang)
            items.append(li(x["left"], x["head"], x["sub"]))
    n = [(d - start).days + 1 for d in days]
    g = guide[lang]
    if len(days) == 1:
        eyebrow = f"{g['h1']} · " + L(lang, f"day {n[0]} of {total}", f"día {n[0]} de {total}")
        title, date = DOW[lang][days[0].weekday()], month_day(days[0], lang)
    else:
        eyebrow = f"{g['h1']} · " + L(lang, f"days {n[0]} and {n[1]} of {total}", f"días {n[0]} y {n[1]} de {total}")
        title = " + ".join(SHORT[lang][d.weekday()] for d in days)
        date = L(lang, f"{MONTHS['en'][days[0].month - 1]} {days[0].day} and {days[1].day}",
                 f"{days[0].day} y {days[1].day} de {MONTHS['es'][days[0].month - 1]}")
    return card(eyebrow, title, items, date=date, foot=day_foot(guide, lang, days[-1], label), kind="day")


def cards_today(row, guide, lang, day):
    return [day_card(guide, lang, [day], L(lang, "Also today:", "También hoy:"))]


def cards_days(row, guide, lang, day):
    start, end = (dt.date.fromisoformat(guide["dates"][k]) for k in ("start", "end"))
    every = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    label = L(lang, "Also:", "También:")
    return ([cover(row, guide, lang)] + [day_card(guide, lang, every[:2], label)]
            + [day_card(guide, lang, [d], label) for d in every[2:]])


def cards_choose(row, guide, lang, day):
    g = guide[lang]
    eyebrow = f"{g['h1']} {g['h1em']}"
    foot = f'<p class="url">{esc(guide_url(guide, lang))}</p>'
    out, title = [cover(row, guide, lang)], ""
    for b in section(guide, lang, ("pick", "elige")):  # one card per subhead: for the whole week, party by party
        if b["type"] == "h3":
            title = b["text"]
        elif b["type"] == "ul":
            out.append(card(eyebrow, title, [block(*bold_lead(x)) for x in b["items"]], foot=foot))
    glance = section(guide, lang, ("glance", "vistazo"))
    title = next(b["text"] for b in g["blocks"] if b["type"] == "h2" and b.get("id") in ("glance", "vistazo"))
    table = [f'<li class="one row"><div><h3>{esc(plain(r[0]))}</h3><div class="when">{esc(plain(r[1]))}</div>'
             f'<p>{esc(plain(r[3]))}</p></div></li>' for r in first(glance, "table")["rows"]]
    out.append(card(eyebrow, title, table, cls="table", foot=foot))
    out.append(address(guide, lang, eyebrow, L(lang, "Before you buy", "Antes de comprar"), callout(guide, lang)))
    return out


def cards_who(row, guide, lang, day):
    g = guide[lang]
    mant = section(guide, lang, ("mantamar",))
    para = plain(first(mant, "p")["text"])
    m = re.search(r"(?:announced|anunció) 16 DJs: (.+?)\. (?:It hasn't|No ha)", para)
    if not m:
        raise Fit(f"cannot read the Mantamar DJ list ({lang})")
    djs = names(m.group(1))
    if len(djs) != 16:
        raise Fit(f"read {len(djs)} Mantamar DJs, the guide says 16 ({lang})")
    listed, every = day_lists(guide, lang)
    eagle_raw = next(plain(x) for x in every if "Eagle" in x)
    order = names(re.search(r"DJs (?:in order|en orden): (.+)$", eagle_raw).group(1))
    year = int(guide["dates"]["start"][:4])
    nights = [dt.date(year, 1, 25 + i) for i in range(7)]
    if len(order) != len(nights):
        raise Fit(f"the Eagle list has {len(order)} DJs for {len(nights)} nights")
    hours = re.search(r"\d{1,2}pm (?:to|a) \d{1,2}am", eagle_raw).group(0)

    parties = []
    for d in sorted(listed):
        for raw in listed[d]:
            x = parse_item(raw, lang)
            if x["head"].startswith(("Bearaoke",)):  # karaoke with a host, not a DJ
                continue
            hit = re.search(r"\b(?:with|con) (?:Grammy winner )?([A-ZÁÉÍÓÚÑ][^,]*)", x["raw"])
            if not hit:
                continue
            title = re.split(r" (?:with|con) (?=[A-ZÁÉÍÓÚÑ])", x["head"])[0]
            title = title.replace(" fundraiser for Vallarta Cares", "")
            place = next((v for v in VENUES if v in x["raw"].replace("by Hotel", "")), "")
            parties.append(f'<li class="cell"><div class="when">{esc(SHORT[lang][d.weekday()])} {d.day} · {esc(x["left"])}</div>'
                           f'<h3>{esc(hit.group(1))}</h3><p>{esc(" · ".join(z for z in (title, place) if z))}</p></li>')
    half = (len(parties) + 1) // 2  # two columns, read down and then across
    parties[half] = parties[half].replace('class="cell"', 'class="cell top"')
    eyebrow = f"{g['h1']} {g['h1em']}"
    foot = f'<p class="url">{esc(guide_url(guide, lang))}</p>'
    heading = next(b["text"] for b in g["blocks"] if b["type"] == "h2" and b.get("id") == "mantamar")
    note = re.search(r"((?:It hasn't|No ha)[^.]*\.)", para).group(1).replace("It hasn't", "Mantamar hasn't").replace("No ha", "Mantamar no ha")
    grid = "".join(f"<li>{esc(n)}</li>" for n in djs)
    mcard = card(eyebrow, heading, date=L(lang, "January 25 to 31", "25 al 31 de enero"),
                 foot=foot, kind="names", html_extra=f'<ul class="names">{grid}</ul><p class="note">{esc(note)}</p>')
    eagle = [li(f"{SHORT[lang][d.weekday()]} {d.day}", n) for d, n in zip(nights, order)]
    ecard = card(eyebrow, L(lang, "BeefDip at the Eagle", "BeefDip en el Eagle"), eagle, cls="eagle",
                 date=hours + " · " + L(lang, "men only, with the dog tag", "solo hombres, con el dog tag"), foot=foot)
    pcard = card(eyebrow, L(lang, "BeefDip's parties", "Las fiestas de BeefDip"), parties, cls="cells", foot=foot)
    return ([cover(row, guide, lang), mcard, ecard, pcard,
             address(guide, lang, eyebrow, L(lang, "How to get in", "Cómo entrar"), callout(guide, lang))])


def cards_news(row, guide, lang, day):
    g = guide[lang]
    heads = {b.get("id"): b["text"] for b in g["blocks"] if b["type"] == "h2"}
    eyebrow = f"{g['h1']} {g['h1em']}"
    foot = f'<p class="url">{esc(guide_url(guide, lang))}</p>'
    sets = section(guide, lang, ("set", "confirmado"))
    table = [f'<li class="one row"><div><h3>{esc(plain(r[0]))}</h3><div class="when">{esc(plain(r[1]))}</div>'
             f'<p>{esc(plain(r[2]))}</p></div></li>' for r in first(sets, "table")["rows"]]
    last = section(guide, lang, ("last-year", "2026"))
    prior = []
    for raw in first(last, "ul")["items"]:
        head, text = bold_lead(raw)
        prior.append(f'<li class="one past"><div><p><b>{esc(head)}:</b> {esc(text)}</p></div></li>')
    plan = []
    for raw in first(section(guide, lang, ("plan", "planear")), "ul")["items"]:
        head, text = bold_lead(raw)
        if not head:  # about the web page itself, not about the week
            continue
        text = re.sub(r":? (?:see the|mira la) .*$", ".", text)
        plan.append(block(head, text))
    title_set = heads.get("set") or heads.get("confirmado")
    return [cover(row, guide, lang),
            card(eyebrow, title_set, table, cls="table", foot=foot),
            card(L(lang, "Last year's program, not 2027's", "Programa del año pasado, no el de 2027"),
                 heads.get("last-year") or heads.get("2026"), prior, foot=foot, cls="lastyear"),
            card(eyebrow, heads.get("plan") or heads.get("planear"), plan, foot=foot),
            address(guide, lang, eyebrow, L(lang, "Which nights to book", "Qué noches apartar"), callout(guide, lang))]


# drawings a news cover can ask for by name ("art" in its row)
ART = {"two rooms": ("""<svg viewBox="0 0 950 330" aria-hidden="true"><rect x="91" y="6" width="6" height="66" rx="3" fill="#f6efe4"/><rect x="96" y="12" width="70" height="7.4" fill="#e40303"/><rect x="96" y="19" width="70" height="7.4" fill="#ff8c00"/><rect x="96" y="26" width="70" height="7.4" fill="#ffed00"/><rect x="96" y="33" width="70" height="7.4" fill="#008026"/><rect x="96" y="40" width="70" height="7.4" fill="#24408e"/><rect x="96" y="47" width="70" height="7.4" fill="#732982"/><rect x="60" y="86" width="452" height="196" fill="#FF2D6F"/><rect x="46" y="66" width="480" height="24" rx="8" fill="#a3164a"/><rect x="500" y="100" width="394" height="182" fill="#FF2D6F"/><rect x="512" y="80" width="396" height="24" rx="8" fill="#a3164a"/><rect x="86" y="112" width="400" height="170" fill="#ffd9a0"/><rect x="526" y="126" width="342" height="156" fill="#ffe9c7"/><path d="M470,282 v-84 a36,36 0 0 1 72,0 v84 Z" fill="#fff3dc"/><path d="M286,112 v24 M700,126 v8" stroke="#0b0a0f" stroke-width="5"/><path d="M262,150 a24,18 0 0 1 48,0 Z M674,150 a26,17 0 0 1 52,0 Z" fill="#a3164a"/><g stroke="#0b0a0f" stroke-width="6" stroke-linecap="round"><path d="M146,150 L120,270 M146,150 L172,270 M146,150 V262"/></g><rect x="116" y="150" width="60" height="70" rx="4" fill="#f6efe4" stroke="#0b0a0f" stroke-width="5"/><path d="M126,206 q12,-34 22,-10 q8,-22 18,10 Z" fill="#FF2D6F"/><g stroke="#0b0a0f" stroke-width="6" stroke-linecap="round"><path d="M366,150 L340,270 M366,150 L392,270 M366,150 V262"/></g><rect x="336" y="150" width="60" height="70" rx="4" fill="#f6efe4" stroke="#0b0a0f" stroke-width="5"/><path d="M346,206 q12,-34 22,-10 q8,-22 18,10 Z" fill="#FF2D6F"/><g fill="#0b0a0f" opacity=".92"><g transform="translate(222 206) scale(1.0)"><path d="M-22,44 v-22 a22,20 0 0 1 44,0 v22 Z"/><circle cx="0" cy="-16" r="16"/></g><g transform="translate(430 206) scale(1.0)"><path d="M-22,44 v-22 a22,20 0 0 1 44,0 v22 Z"/><circle cx="0" cy="-16" r="16"/></g><rect x="203" y="246" width="38" height="36"/><rect x="411" y="246" width="38" height="36"/><g transform="translate(592 204) scale(1.0)"><path d="M-22,44 v-22 a22,20 0 0 1 44,0 v22 Z"/><circle cx="0" cy="-16" r="16"/></g><g transform="translate(656 200) scale(1.0)"><path d="M-22,44 v-22 a22,20 0 0 1 44,0 v22 Z"/><circle cx="0" cy="-16" r="16"/></g><g transform="translate(744 202) scale(1.0)"><path d="M-22,44 v-22 a22,20 0 0 1 44,0 v22 Z"/><circle cx="0" cy="-16" r="16"/></g><g transform="translate(806 200) scale(1.0)"><path d="M-22,44 v-22 a22,20 0 0 1 44,0 v22 Z"/><circle cx="0" cy="-16" r="16"/></g><rect x="560" y="243" width="276" height="12" rx="6"/><rect x="584" y="246" width="10" height="36"/><rect x="802" y="246" width="10" height="36"/><g transform="translate(506 0)"><circle cx="0" cy="204" r="14"/><path d="M-17,282 v-40 a17,17 0 0 1 34,0 v40 Z"/></g></g><path d="M20,284 H930" stroke="#f6efe4" stroke-width="4"/><path d="M40,304 H910" stroke="#f6efe4" stroke-width="3" stroke-dasharray="46 30" opacity=".45"/></svg>"""),
       "night bus": ("""<svg viewBox="0 0 950 330" aria-hidden="true">
<defs>
<linearGradient id="beam" x1="0" x2="1">
<stop offset="0" stop-color="#f6efe4" stop-opacity=".55"/><stop offset="1" stop-color="#f6efe4" stop-opacity="0"/></linearGradient><clipPath id="glass"><rect x="92" y="68" width="104" height="74" rx="9"/><rect x="204" y="68" width="104" height="74" rx="9"/><rect x="316" y="68" width="70" height="74" rx="9"/><rect x="476" y="68" width="104" height="74" rx="9"/><rect x="588" y="68" width="104" height="74" rx="9"/></clipPath></defs><path d="M808,204 L950,168 V292 L808,232 Z" fill="url(#beam)"/><rect x="150" y="14" width="420" height="22" rx="9" fill="#a3164a"/><path d="M52,58 a26,26 0 0 1 26,-26 H756 a46,46 0 0 1 44,34 l18,74 v96 a18,18 0 0 1 -18,18 H70 a18,18 0 0 1 -18,-18 Z" fill="#FF2D6F"/><path d="M52,204 H818 v14 H52 Z" fill="#f6efe4" opacity=".92"/><rect x="92" y="68" width="104" height="74" rx="9" fill="#ffd9a0"/><rect x="204" y="68" width="104" height="74" rx="9" fill="#ffd9a0"/><rect x="316" y="68" width="70" height="74" rx="9" fill="#ffd9a0"/><rect x="476" y="68" width="104" height="74" rx="9" fill="#ffd9a0"/><rect x="588" y="68" width="104" height="74" rx="9" fill="#ffd9a0"/><g clip-path="url(#glass)" opacity=".86"><g transform="translate(118 0)"><path d="M-17,142 v-20 a17,15 0 0 1 34,0 v20 Z" fill="#0b0a0f"/><circle cx="0" cy="92" r="12.5" fill="#0b0a0f"/></g><g transform="translate(166 4)"><path d="M-17,142 v-20 a17,15 0 0 1 34,0 v20 Z" fill="#0b0a0f"/><circle cx="0" cy="92" r="12.5" fill="#0b0a0f"/></g><g transform="translate(232 -3)"><path d="M-17,142 v-20 a17,15 0 0 1 34,0 v20 Z" fill="#0b0a0f"/><circle cx="0" cy="92" r="12.5" fill="#0b0a0f"/></g><g transform="translate(504 2)"><path d="M-17,142 v-20 a17,15 0 0 1 34,0 v20 Z" fill="#0b0a0f"/><circle cx="0" cy="92" r="12.5" fill="#0b0a0f"/></g><g transform="translate(618 -2)"><path d="M-17,142 v-20 a17,15 0 0 1 34,0 v20 Z" fill="#0b0a0f"/><circle cx="0" cy="92" r="12.5" fill="#0b0a0f"/></g><g transform="translate(662 3)"><path d="M-17,142 v-20 a17,15 0 0 1 34,0 v20 Z" fill="#0b0a0f"/><circle cx="0" cy="92" r="12.5" fill="#0b0a0f"/></g></g><g fill="#0b0a0f"><rect x="398" y="62" width="66" height="180" rx="8"/></g><g fill="#ffd9a0" opacity=".9"><rect x="404" y="69" width="24" height="150" rx="5"/><rect x="434" y="69" width="24" height="150" rx="5"/></g><path d="M708,68 h40 a26,26 0 0 1 25,19 l14,55 h-79 Z" fill="#ffe9c7"/><path d="M738,142 v-14 a17,15 0 0 1 34,0 v14 Z" fill="#0b0a0f" opacity=".86"/><circle cx="755" cy="102" r="12.5" fill="#0b0a0f" opacity=".86"/><rect x="586" y="36" width="184" height="29" rx="6" fill="#0b0a0f"/><text x="679" y="58" text-anchor="middle" font-family="Hanken Grotesk" font-weight="800" font-size="22" letter-spacing="1.5" fill="#ffb13d">T02 IXTAPA</text><circle cx="803" cy="190" r="0" fill="none"/><rect x="796" y="176" width="22" height="18" rx="7" fill="#fff6e2"/><rect x="52" y="172" width="9" height="26" rx="4" fill="#7d0f36"/><path d="M124,254 a52,52 0 0 1 104,0 Z" fill="#0b0a0f"/><circle cx="176" cy="256" r="39" fill="#1d1a24" stroke="#f6efe4" stroke-width="5"/><circle cx="176" cy="256" r="13" fill="#f6efe4"/><path d="M612,254 a52,52 0 0 1 104,0 Z" fill="#0b0a0f"/><circle cx="664" cy="256" r="39" fill="#1d1a24" stroke="#f6efe4" stroke-width="5"/><circle cx="664" cy="256" r="13" fill="#f6efe4"/><path d="M0,299 H950" stroke="#f6efe4" stroke-width="3" opacity=".8"/><path d="M20,318 H930" stroke="#f6efe4" stroke-width="3" stroke-dasharray="54 38" opacity=".35"/></svg>""")}


def cards_town(row, guide, lang, day):
    """One thing in town: the cover, a card or two of facts from the row, and where to send the next piece of news."""
    label, url = row["label"][lang], f'<p class="url">{esc(link_of(row, guide, lang))}</p>'
    out = [card(f"PV Gays · {label}", row["title"][lang], date=(row.get("when") or {}).get(lang, ""), kind="cover", foot=L(lang, "Swipe", "Desliza"),
                html_extra=row["sub"][lang])]
    out[0]["art"] = ART[row["art"]] if row.get("art") else ""
    for c in row["cards"]:
        items = [li(x["left"][lang], x["head"][lang], (x.get("text") or {}).get(lang, "")) if x.get("left") else block(x["head"][lang], x["text"][lang])
                 for x in c["items"]]
        out.append(card(label, c["title"][lang], items, foot=url, kind="town"))
    tell = [block(L(lang, "Something opening, closing or moving?", "¿Algo abre, cierra o se muda?"),
                  L(lang, "Tell us and we'll check it: events@pvgays.com", "Cuéntanos y lo revisamos: events@pvgays.com"))]
    return out + [card(label, L(lang, "Heard some news?", "¿Supiste algo?"), tell, kind="address", cls="big", html_extra=link_of(row, guide, lang))]


def town_problems(row):
    """What a town-news row still lacks. Anything printed must stand on the people it is about, or on two outlets that don't quote
    each other, and each source keeps its own words."""
    out, src = [], row.get("sources") or []
    if not (row.get("label") or {}).get("en") or not (row.get("label") or {}).get("es"):
        out.append("no label in both languages (New in town, Closing, Last chance)")
    if not row.get("cards"):
        out.append("no fact cards")
    for x in (i for c in row.get("cards") or [] for i in c["items"]):
        if set(x) - {"left", "head", "text"} or any(not (v.get("en") and v.get("es")) for v in x.values()):
            out.append(f"a fact the cards would drop, or one missing a language: {(x.get('head') or {}).get('en')}")
    if row.get("art") and row["art"] not in ART:
        out.append(f"no drawing called {row['art']}")
    if any(not str(s.get(k) or "").strip() for s in src for k in ("url", "words", "read")):
        out.append("a source without its address, its words or the day it was read")
    if not any(s.get("own") for s in src) and len({re.sub(r"^https?://(www\.)?|/.*$", "", s.get("url") or "") for s in src}) < 2:
        out.append("needs the venue's or organizer's own page, or two different outlets")
    return out


BUILDERS = {"today": cards_today, "days": cards_days, "choose": cards_choose, "who": cards_who, "news": cards_news, "town": cards_town}


# ------------------------------------------------------------------ captions

def today_part(row, guide, lang, day):
    """A festival day's caption writes itself from that day's list."""
    items = [parse_item(x, lang) for x in day_lists(guide, lang)[0][day]]
    hook = f"{row['title'][lang]}: {DOW[lang][day.weekday()].lower() if lang == 'es' else DOW[lang][day.weekday()]}{L(lang, ',', '')} {month_day(day, lang)}."
    pick = items if len(items) <= 3 else [items[0], items[len(items) // 2], items[-1]]
    facts = [f"{x['left']}: {x['head']}." for x in pick]
    also = every_day(guide, lang, day)
    if len(pick) < 2 and also:
        facts.append(L(lang, "Also today: ", "También hoy: ") + " · ".join(also) + ".")
    return "\n".join([hook, "", "\n".join(facts), "", L(lang, "The whole week, day by day: ", "Toda la semana, día por día: ") + guide_url(guide, lang)])


def caption_problems(row, guide):
    """What is wrong with a caption written by hand: a real thing first, one short question second, no list in the opening, the
    guide's link, and few hashtags."""
    out = []
    for lang in ("en", "es"):
        text = ((row.get("caption") or {}).get(lang) or "").strip()
        lines = text.split("\n") + ["", ""]
        if not text:
            out.append(f"no caption in {lang}")
            continue
        if not re.search(r"\d", lines[0]) or not lines[0].endswith("."):
            out.append(f"the {lang} caption's first line must name one real event, with its day")
        if lines[1].count("?") != 1 or not lines[1].endswith("?") or len(lines[1]) > 70 or lines[2]:
            out.append(f"the {lang} caption's second line must be one short question, with a blank line after it")
        if re.search(r"(?m)^\s*(?:[-*•]|\d+[.)])\s", "\n".join(lines[:4])):
            out.append(f"the {lang} caption opens with a list")
        if link_of(row, guide, lang) not in text:
            out.append(f"the {lang} caption has no link to its page")
        if "#" in text:
            out.append(f"the {lang} caption has its own hashtags; they go in TAGS")
    tags = TAGS.get(row["guide"], "").count("#")
    if not tags or tags > MOST_TAGS:
        out.append(f"more than {MOST_TAGS} hashtags" if tags else f"no hashtags for {row['guide']}; add them to TAGS")
    return out


def caption(row, guide, day):
    if row["kind"] == "today":
        parts = [today_part(row, guide, lang, day) for lang in ("en", "es")]
    else:
        bad = caption_problems(row, guide)
        if bad:
            raise Fit("; ".join(bad))
        parts = [row["caption"][lang].strip() for lang in ("en", "es")]
    text = "\n\n·\n\n".join(parts) + "\n\n" + TAGS[row["guide"]]
    if len(text) >= 2000:
        raise Fit(f"caption is {len(text)} characters")
    if re.search("[–—]", text):
        raise Fit("caption has a long dash")
    return text


# ------------------------------------------------------------------ drawing

CSS = """<style>
.ed .eyebrow{font-size:24px;line-height:1.25;letter-spacing:.18em;margin-top:0;text-wrap:balance}
.ed header{margin-top:150px;display:block;width:100%}
.ed h2.t{font:400 calc(92px*var(--k))/1.08 var(--display);text-transform:uppercase;color:var(--cream);margin-top:18px;text-wrap:balance}
.ed h2.t.acc{margin-top:30px}
.ed.day h2.t{font-size:150px;line-height:1.02}
.ed.day h2.t.long{font-size:136px}
.ed.day h2.t.full{font-size:122px}
.ed.day h2.t.acc{margin-top:48px}
.ed.day header{display:grid;grid-template-columns:1fr auto;align-items:end}
.ed.day header .eyebrow{grid-column:1/-1}
.ed.day .d{margin:0 0 16px;white-space:nowrap}
html.es .ed.cover h2.t{line-height:1.18}
.ed .d{font:italic 600 46px/1.15 var(--serif);color:var(--pink);margin-top:6px;font-variant-numeric:lining-nums}
.ed .body{flex:1;min-height:0;width:100%;display:flex;flex-direction:column;justify-content:center;padding:30px 0 20px}
.ed ul{list-style:none;width:100%}
.ed .list li{display:grid;grid-template-columns:172px 1fr;column-gap:28px;align-items:center;padding:calc(17px*var(--k)) 0;border-top:1px solid var(--line-2)}
.ed .list li:first-child{border-top:0}
.ed .list li i{font:400 calc(48px*var(--k))/1.05 var(--display);font-style:normal;color:var(--pink);text-align:right;white-space:nowrap}
.ed .list li i.word{font-size:calc(38px*var(--k))}
.ed .list h3{font:700 calc(35px*var(--k))/1.16 var(--sans);color:var(--cream);text-wrap:balance}
.ed .list .where{margin-top:5px;font:500 max(22px,calc(25px*var(--k)))/1.28 var(--sans);color:var(--ink);text-wrap:balance}
.ed .list p{margin-top:6px;font:500 max(22px,calc(29px*var(--k)))/1.34 var(--sans);color:var(--ink);text-wrap:pretty}
.ed .dot,.ed footer .also .dot{white-space:normal}
.ed .dot.brk{display:block;height:0;visibility:hidden}
.ed .list li.one{grid-template-columns:1fr}
.ed .list li.one h3{color:var(--pink)}
.ed .list li.sub{grid-template-columns:1fr;border-top:0;padding:calc(14px*var(--k)) 0 0}
.ed .list h4{font:700 26px/1.2 var(--sans);letter-spacing:.2em;text-transform:uppercase;color:var(--cream)}
.ed .list li.sub+li{border-top:0}
.ed .list li.row{padding:calc(12px*var(--k)) 0}
.ed .list li.row h3{color:var(--cream);font-size:calc(32px*var(--k))}
.ed .list li.row .when{margin-top:3px;font:700 max(21px,calc(24px*var(--k)))/1.25 var(--sans);color:var(--pink)}
.ed .list li.row p{margin-top:3px;font-size:max(21px,calc(24px*var(--k)));line-height:1.28}
.ed .list li.past{padding:calc(12px*var(--k)) 0}
.ed .list li.past p{margin:0;font-size:max(22px,calc(27px*var(--k)))}
.ed .list li.past b{color:var(--pink)}
.ed .list.eagle li{padding:calc(20px*var(--k)) 0}
.ed .list.eagle h3{font-size:calc(46px*var(--k))}
.ed .list.cells{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:repeat(var(--rows),auto);grid-auto-flow:column;column-gap:36px}
.ed .list.cells li{display:block;padding:calc(11px*var(--k)) 0}
.ed .list.cells li.top{border-top:0}
.ed .cells .when{font:700 max(21px,calc(22px*var(--k)))/1.2 var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--pink)}
.ed .cells h3{margin-top:3px;font-size:calc(29px*var(--k))}
.ed .cells p{margin-top:2px;font-size:max(21px,calc(22px*var(--k)))}
.ed .names{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:repeat(8,auto);grid-auto-flow:column;column-gap:36px}
.ed .names li{font:700 calc(40px*var(--k))/1.2 var(--sans);color:var(--cream);padding:calc(19px*var(--k)) 0;border-top:1px solid var(--line-2);text-align:center}
.ed .names li:nth-child(1),.ed .names li:nth-child(9){border-top:0}
.ed .note{margin-top:34px;font:500 30px/1.3 var(--sans);color:var(--ink);text-align:center}
.ed footer{display:block;width:100%;border-top:1px solid var(--line-2);padding-top:18px;margin-bottom:44px;text-align:center}
.ed footer .also{font:500 23px/1.4 var(--sans);color:var(--ink);text-wrap:balance}
.ed footer .also span{font:inherit;letter-spacing:0;text-transform:none;color:inherit;white-space:nowrap}
.ed footer .also b{font:700 23px/1.4 var(--sans);color:var(--pink);margin:0}
.ed footer .url{font:700 26px/1.3 var(--sans);color:var(--cream);margin-top:8px;overflow-wrap:anywhere}
.ed.cover{text-align:center;align-items:center}
.ed.cover h2.t{font-size:calc(146px*var(--k));line-height:1.1;margin-top:44px}
.ed.cover .d{margin-top:34px}
.ed.cover .body{justify-content:flex-start;padding-top:36px}
.ed.cover .lede{margin:0 auto;font:500 calc(42px*var(--k))/1.34 var(--serif);color:var(--ink);max-width:33ch;font-variant-numeric:lining-nums}
.ed.cover .lede span{display:block;text-wrap:balance}
.ed.cover footer{border:0;margin-bottom:270px;font:700 24px/1 var(--sans);letter-spacing:.3em;text-transform:uppercase;color:var(--pink)}
.ed footer .es{font:600 24px/1.3 var(--sans);letter-spacing:.01em;text-transform:none;color:var(--ink);margin-top:20px}
.ed.day footer .es{margin-top:8px;font-size:22px}
.ed.cover .sky{height:300px;opacity:.55}
.ed.cover .art{margin:34px auto 0;width:100%}
.ed.cover .art svg{display:block;width:100%;height:auto}
.ed.town .body{justify-content:center;padding:20px 0 10px}
.ed.town .list li{display:block;padding:calc(30px*var(--k)) 0}
.ed.town .list li i,.ed.town .list li i.word{display:block;text-align:left;font-size:calc(52px*var(--k));line-height:1.1}
.ed.town .list h3{margin-top:calc(8px*var(--k));font-size:calc(56px*var(--k));line-height:1.12}
.ed.town .list .where{margin-top:calc(10px*var(--k));font-size:calc(37px*var(--k));line-height:1.32}
.ed.address .list.big h3{font-size:calc(58px*var(--k))}
.ed.address .list.big p{margin-top:14px;font-size:calc(38px*var(--k))}
.ed.address{text-align:center}
.ed.address .body{justify-content:center}
.ed.address .link{margin-top:44px;font:700 36px/1.35 var(--sans);color:var(--cream);border:2px solid var(--pink);border-radius:22px;padding:30px 34px;background:var(--night);overflow-wrap:anywhere}
.ed.address .list{text-align:left}
.ed.address .link span{white-space:nowrap}
.ed.address.bare header{margin-top:330px}
.ed.address.bare .body{justify-content:flex-start;padding-top:40px}
.ed.address footer{border:0;margin-bottom:210px}
.ed.address footer .url{font:400 74px/1 var(--display);margin:0}
.ed.address footer .url span{color:var(--pink)}
.ed.address .sky{height:250px;opacity:.5}
</style>"""

# a "·" between two lines says nothing, so it goes and the line break stays; the first pass can move the next one, hence the loop
TIDY = """c => { const dots = [...c.querySelectorAll('.dot')]; dots.forEach(d => d.classList.remove('brk'));
  const top = (n, last) => { const r = document.createRange(); r.selectNodeContents(n); const q = r.getClientRects(); return q.length ? q[last ? q.length - 1 : 0].top : NaN; };
  for (let again = true, n = 0; again && n < 9; n++) { again = false;
    for (const d of dots) if (!d.classList.contains('brk') && d.previousSibling && d.nextSibling
        && Math.abs(top(d.previousSibling, true) - top(d.nextSibling, false)) > 4) { d.classList.add('brk'); again = true; } } }"""

# what is wrong with a card: text under the flags, out of bounds or clipped, the body taller than its room, or type a phone cannot read
OVER = """c => { const k = c.getBoundingClientRect(), bad = [];
  const body = c.querySelector('.body'), b = body.getBoundingClientRect();
  for (const e of body.children) { const r = e.getBoundingClientRect(); if (r.top < b.top + 1 || r.bottom > b.bottom - 1) bad.push('too tall: ' + e.textContent.slice(0, 40)); }
  for (const e of c.querySelectorAll('header *, .body *, footer, footer *')) {
    const r = e.getBoundingClientRect(); if (!r.width) continue;
    if (r.top < k.top + %d) bad.push('under the flags: ' + e.textContent.slice(0, 40));
    if (r.left < k.left + 40 || r.right > k.right - 40 || r.bottom > k.bottom - 24) bad.push('outside: ' + e.textContent.slice(0, 40));
    else if (getComputedStyle(e).display !== 'inline' && e.scrollWidth > e.clientWidth + 1) bad.push('clipped: ' + e.textContent.slice(0, 40));
    if ([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < 20.9) bad.push('tiny: ' + e.textContent.slice(0, 40));
  }
  const l = c.querySelector('.lede'), f = c.querySelector('footer');
  if (l && l.getBoundingClientRect().bottom > f.getBoundingClientRect().top - 44) bad.push('crowded: ' + f.textContent.slice(0, 40));
  return bad; }""" % FLAGS_END

SCALES = {"town": [1.12, 1.06, 1.0, .94, .88, .82, .76, .7], "day": [1.3, 1.22, 1.14, 1.06, 1.0, .93, .87, .82], "cover": [1.0, .92, .84, .76, .68], "list": [1.18, 1.1, 1.03, .96, .9, .84, .8, .74],
          "names": [1.1, 1.0, .92, .84], "address": [1.0, .92, .84, .76, .7]}


def flags(gid):
    """The string of flags across the top, in the shape of the weekly slides' (build_cards.papel) but in the event's own colors.
    Whole sets of colors, so the string runs on from one slide to the next."""
    cut, colors = FLAGS[gid]
    n, W = 2 * len(colors), 1080
    sag = lambda x: 16 + 22 * (1 - ((x / W) * 2 - 1) ** 2)  # the string droops in the middle
    out = []
    for i in range(n):
        w = W / n
        x0, fw, fh = i * w + 7, w - 14, 66
        y0 = sag(x0 + fw / 2)
        cx, cy, col = x0 + fw / 2, y0 + 37, colors[i % len(colors)]
        dark = col == "#16131b"  # the black stripe needs an edge, and a light print
        zig = "".join(f'<path d="M{x0 + 6 + k * (fw - 12) / 5:.1f},{y0 + 7:.1f} l{(fw - 12) / 10:.1f},8 l{(fw - 12) / 10:.1f},-8 Z"/>' for k in range(5))
        if cut == "paw":
            toes = "".join(f'<ellipse cx="{x}" cy="{y}" rx="4" ry="5.6" transform="rotate({r} {x} {y})"/>'
                           for x, y, r in ((-14, -.5, -28), (-5.4, -8.6, -9), (5.4, -8.6, 9), (14, -.5, 28)))
            mark = (f'<g transform="translate({cx:.1f} {cy + 2:.1f})"><path d="M-10.5,11.5C-12.5,6 -5.5,-.2 0,-.2S12.5,6 10.5,11.5'
                    f'C8.8,16.2 4,13.6 0,13.6S-8.8,16.2 -10.5,11.5Z"/>{toes}</g>')
        else:
            sq = f'<rect x="{cx - 10:.1f}" y="{cy - 10:.1f}" width="20" height="20"'
            mark = (sq + "/>" + sq + f' transform="rotate(45 {cx:.1f} {cy:.1f})"/>'
                    + "".join(f'<circle cx="{cx + dx:.1f}" cy="{cy:.1f}" r="2.6"/>' for dx in (-fw * .38, fw * .38))
                    + f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{col}"/>')
        edge = " ".join(f"L{x0 + fw * k / 8:.1f},{y0 + fh - (6 if k % 2 else 0):.1f}" for k in range(8, -1, -1))
        line = ' stroke="var(--cream)" stroke-opacity=".6" stroke-width="1.6"' if dark else ""
        out.append(f'<g><path d="M{x0:.1f},{y0:.1f} L{x0 + fw:.1f},{y0:.1f} {edge} Z" fill="{col}" fill-opacity=".95"{line}/>'
                   f'<g fill="{"var(--cream)" if dark else "#0b0a0f"}">{zig}{mark}</g></g>')
    string = " ".join(f"L{k * W / 48:.1f},{sag(k * W / 48):.1f}" for k in range(49))
    return (f'<svg class="papel" viewBox="0 0 1080 130" aria-hidden="true"><path d="M{string[1:]}" fill="none" '
            f'stroke="var(--cream)" stroke-opacity=".45" stroke-width="1.6"/>{"".join(out)}</svg>')


def render_card(BC, i, c, string, note=""):
    """One card's HTML. string = the flags; note = where the Spanish is, on the first English card only."""
    cls = f"card ed {c['kind']}"
    if c["kind"] == "address" and not c["items"]:
        cls += " bare"
    sky = BC.SKY if c["kind"] in ("cover", "address") else ""
    day_ = c["kind"] == "day"
    long_ = (" long" if day_ and len(c["title"]) > 8 else "") + (" full" if day_ and len(c["items"]) > 6 else "") + (" acc" if re.search("[ÁÉÍÓÚ]", c["title"].upper()) else "")
    head = (f'<header><div class="eyebrow">{esc(c["eyebrow"])}</div><h2 class="t{long_}">{html.escape(c["title"])}</h2>'
            + (f'<div class="d">{esc(c["date"])}</div>' if c["date"] else "") + "</header>")
    rows_ = f' style="--rows:{(len(c["items"]) + 1) // 2}"' if c["cls"] == "cells" else ""
    ul = f'<ul class="list {c["cls"]}"{rows_}>{"".join(c["items"])}</ul>' if c["items"] else ""
    foot = c["foot"]
    if c["kind"] == "cover":
        lines = "".join(f"<span>{esc(x)}</span>" for x in re.split(r"(?<=[.?!]) ", c["extra"]))  # each sentence starts its own line
        body, foot = f'<p class="lede">{lines}</p>' + (f'<div class="art">{c["art"]}</div>' if c.get("art") else ""), esc(foot)
    elif c["kind"] == "names":
        body = c["extra"]
    elif c["kind"] == "address":
        link = c["extra"]
        body = ul + '<p class="link">' + "<wbr>".join(f"<span>{esc(x)}</span>" for x in re.findall(r"[^/]+/?", link)) + "</p>"
        foot = '<p class="url">PV <span>Gays</span></p>'
    else:
        body = ul
    foot += f'<p class="es">{esc(note)}</p>' if note else ""
    return f'<section class="{cls}" id="c{i}" style="--k:1">{string}{head}<div class="body">{body}</div><footer>{foot}</footer>{sky}</section>'


def draw_lang(row, guide, lang, out, work):
    """Draw one language into out; returns one record per card (file, text, type scale)."""
    picks = os.path.join(HERE, "data", "picks")  # build_cards stops without a picks file, so point it at the newest one
    os.environ.setdefault("PV_WEEK_START", max(f[:-5] for f in os.listdir(picks) if re.fullmatch(r"\d{4}-\d\d-\d\d\.json", f)))
    import build_cards as BC
    from playwright.sync_api import sync_playwright
    day = dt.date.fromisoformat(row["date"])
    if row["kind"] == "week":
        import every_week_deck
        done, bad = every_week_deck.build(lang, out, day)
        if bad:
            raise Fit(f"{row['id']} {lang}: {bad[:3]}")
        return done
    cards = BUILDERS[row["kind"]](row, guide, lang, day)
    most = 10 if row["kind"] == "days" else 5
    frame = open(os.path.join(HERE, "cards_template.html"), encoding="utf-8").read().replace("</head>", CSS + "</head>")
    if lang == "es":
        frame = frame.replace('<html lang="en">', '<html lang="es" class="es">')
    string = BC.papel(0, day) if row["guide"] == "own" else flags(row["guide"])
    src = os.path.join(work, f"deck-{lang}.html")
    os.makedirs(out, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1200, "height": 1400})
        # nothing leaves this machine but the template's own web fonts
        pg.route(re.compile(r"^https?://(?!fonts\.(googleapis|gstatic)\.com/)"), lambda r: r.abort())
        while True:
            if len(cards) > most:
                raise Fit(f"{row['id']} {lang} needs {len(cards)} cards, the most is {most}")
            note = spanish_at(row, len(cards)) if lang == "en" else ""
            with open(src, "w", encoding="utf-8") as f:
                f.write(frame.replace("%%CARDS%%", "\n".join(render_card(BC, i, c, string, "" if i else note) for i, c in enumerate(cards))))
            pg.goto("file:///" + os.path.abspath(src).replace("\\", "/"), wait_until="networkidle")
            pg.evaluate("document.fonts.ready")
            if not pg.evaluate("['Anton','Hanken Grotesk','Cormorant Garamond'].every(n => [...document.fonts].some(f => f.family.includes(n) && f.status === 'loaded'))"):
                raise Fit("the card fonts did not load, so nothing was drawn")
            split = None
            for i, el in enumerate(pg.query_selector_all(".card")):
                bad = []
                few = [1.6, 1.45] if cards[i]["kind"] == "day" and len(cards[i]["items"]) <= 2 else []  # a quiet day reads bigger
                for k in few + SCALES[cards[i]["kind"]]:  # type size gives way first
                    el.evaluate("(c, k) => c.style.setProperty('--k', k)", k)
                    el.evaluate(TIDY)
                    bad = el.evaluate(OVER)
                    if not bad:
                        break
                if bad:
                    if row["kind"] == "today" or len(cards[i]["items"]) < 2 or cards[i]["cls"] == "cells":
                        raise Fit(f"{row['id']} {lang} card {i + 1} does not fit: {bad[:4]}")
                    split = i
                    break
            if split is None:
                break
            c = cards[split]  # then the rows go on to a second card, never off the card
            half = (len(c["items"]) + 1) // 2
            cards[split:split + 1] = [dict(c, items=c["items"][:half]), dict(c, items=c["items"][half:])]
        done = []
        for i, el in enumerate(pg.query_selector_all(".card")):
            name = f"{lang}-{i + 1:02d}"
            el.screenshot(path=os.path.join(out, name + ".png"))
            el.screenshot(path=os.path.join(out, name + ".jpg"), type="jpeg", quality=88)
            text = [t.strip() for t in el.evaluate("e => e.innerText").replace("\u00a0", " ").split("\n") if t.strip()]
            if re.search(r"[–—\[\]]|\*\*", " ".join(text)):
                raise Fit(f"{name} has a long dash or leftover markup")
            done.append({"file": name + ".png", "lang": lang, "text": text, "scale": el.evaluate("e => e.style.getPropertyValue('--k')")})
        b.close()
    return done


def why_not(row):
    if row is None:
        return "no such post in data/big_events_plan.json"
    if row.get("status") != "ready":
        return f"{row['id']} is {row.get('status')!r}, not ready, so there is nothing to draw"
    if row.get("kind") not in KINDS:
        return f"{row['id']} is kind {row.get('kind')!r}; this draws {', '.join(KINDS)}"
    return ""


def draw(row, out):
    """Both languages (each in its own process, as the card module reads its language from the environment), caption, cards.json."""
    guide = load_guide(row["guide"], row["date"])
    text = caption(row, guide, dt.date.fromisoformat(row["date"]))
    os.makedirs(out, exist_ok=True)
    cards = []
    with tempfile.TemporaryDirectory(prefix="pvdeck-") as work:
        for lang in ("en", "es"):
            r = subprocess.run([sys.executable, os.path.abspath(__file__), row["id"], "--out", os.path.abspath(out), "--lang", lang,
                                "--work", work], env=dict(os.environ, PV_LANG="es" if lang == "es" else "", PYTHONIOENCODING="utf-8"))
            if r.returncode:
                return r.returncode
            with open(os.path.join(work, f"cards-{lang}.json"), encoding="utf-8") as f:
                cards += json.load(f)
    at = next(i for i, c in enumerate(cards) if c["lang"] == "es") + 1
    if spanish_at(row, at - 1) not in cards[0]["text"]:
        raise Fit(f"the first card does not say that the Spanish starts at slide {at}")
    with open(os.path.join(out, "caption.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")
    known = {"id": row["id"], "kind": row["kind"], "date": row["date"], "checked": row.get("checked")}
    if row["kind"] == "week":
        import every_week_deck
        known["from"] = every_week_deck.made_from()
    with open(os.path.join(out, "cards.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(known, cards=cards), f, ensure_ascii=False, indent=1)
    print(f"{row['id']}: {len(cards)} cards ({', '.join(c['file'][:-4] + ' x' + c['scale'] for c in cards)}), "
          f"caption {len(text)} characters -> {out}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("id", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--ahead", type=int)
    ap.add_argument("--today")
    ap.add_argument("--lang", choices=["en", "es"], help=argparse.SUPPRESS)
    ap.add_argument("--work", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if (a.id is None) == (a.ahead is None):
        ap.error("give a post id, or --ahead DAYS")
    events = os.path.join(HERE, "docs", "cards", "events")
    if a.ahead is not None:
        start = dt.date.fromisoformat(a.today) if a.today else today_pv()
        end = start + dt.timedelta(days=a.ahead)
        due = [r for r in rows() if r.get("status") == "ready" and start <= dt.date.fromisoformat(r["date"]) <= end]
        print(f"{len(due)} ready posts from {start} to {end}")
        rc = 0
        for r in due:
            if r.get("kind") not in KINDS:
                print(why_not(r))
                rc = max(rc, 2)
                continue
            try:
                rc = max(rc, draw(r, os.path.join(a.out or events, r["id"])))
            except Fit as ex:
                print(f"{r['id']}: FAILED {ex}")
                rc = max(rc, 1)
        return rc
    row = next((r for r in rows() if r["id"] == a.id), None)
    if why_not(row):
        print(why_not(row))
        return 2
    out = a.out or os.path.join(events, row["id"])
    try:
        if a.lang:
            done = draw_lang(row, load_guide(row["guide"], row["date"]), a.lang, out, a.work)
            with open(os.path.join(a.work, f"cards-{a.lang}.json"), "w", encoding="utf-8") as f:
                json.dump(done, f, ensure_ascii=False)
            return 0
        return draw(row, out)
    except Fit as ex:
        print(f"{row['id']}: FAILED {ex}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
