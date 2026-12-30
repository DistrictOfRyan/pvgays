"""The page that tells venues, groups and promoters how to get their events on the site: /submit/ and /es/enviar/ (2026-12-30).

One email with a calendar's link is enough. social/email_intake.py reads the mailbox twice a day, tools/take_submissions.py puts the calendar in
data/community_sources.json and its events on the site, and run_week.py reads it again every week. The list of calendars on the page is made
from what the weekly run really reads, so a bar can see whether it is on it, and one that just sent its calendar sees its own name.

    python submit.py            write both pages
    python submit.py --check    write them, then fail on a missing address, a thin list, an em dash or a dead link
"""
import json
import os
import re
import sys
from urllib.parse import quote

import guides as G
import topics as TP

HERE = os.path.dirname(os.path.abspath(__file__))
ADDRESS = "events@pvgays.com"
PATHS = {"en": "submit/", "es": "es/enviar/"}
esc = G.esc

T = {
    "en": dict(
        title="Send your events to PV Gays", nav="Send us your events",
        desc="Send your calendar once and PV Gays reads it every week. Free for gay bars, groups, promoters and any place with an LGBTQ+ night in Puerto Vallarta.",
        h1="Send us your events", em="just once", eyebrow="For venues, groups and promoters",
        lede="Send your calendar one time. We read it again every week, so your new dates come in on their own. It's free.",
        write="Write the email", subject="Our events calendar", body="Name of your place or group: \nLink to your calendar: \n",
        send="What to send", up="What goes up", when="When", have="We already read {n} calendars. Is yours here?", have2="If it is, you don't have to send anything.", wrong="Something wrong with your event?",
        items=[("Your calendar's link.", "Your website's events page, your ticket page, Eventbrite, a public Google calendar or your Facebook page. One email is all it takes."),
               ("One event's link.", "If there's a calendar behind it, we'll find it and read that too."),
               ("Only on Instagram?", "Send us your @name. We go through those posts once a week."),
               ("No page at all?", "Send the name, date, start time, venue and price, and the flyer if you have one. We go through those once a week too.")],
        up_p=["Gay bars, LGBTQ+ groups and promoters: everything on your calendar. Any other place: your LGBTQ+ nights, and the ones that say everyone's welcome.",
              "Nobody pays to be listed, and nobody pays to be picked."],
        when_p=["We read new links every day at 7am and 5pm. If we can read yours, it's up within the hour, months ahead included. After that we read it again every week."],
        wrong_p="Write to the same address with the link and tell us what to fix. If it's wrong on your own page, fix it there and we'll pick it up on the next read."),
    "es": dict(
        title="Manda tus eventos a PV Gays", nav="Mándanos tus eventos",
        desc="Manda tu calendario una sola vez y PV Gays lo lee cada semana. Gratis para bares gay, grupos, promotores y cualquier lugar con noches LGBTQ+ en Vallarta.",
        h1="Mándanos tus eventos", em="una sola vez", eyebrow="Para lugares, grupos y promotores",
        lede="Manda tu calendario una vez. Lo volvemos a leer cada semana, así que tus fechas nuevas entran solas. Es gratis.",
        write="Escribir el correo", subject="Nuestro calendario de eventos", body="Nombre de tu lugar o grupo: \nEnlace a tu calendario: \n",
        send="Qué mandar", up="Qué se publica", when="Cuándo", have="Ya leemos {n} calendarios. ¿Está el tuyo?", have2="Si está, no tienes que mandar nada.", wrong="¿Algo de tu evento está mal?",
        items=[("El enlace de tu calendario.", "La página de eventos de tu sitio, tu boletera, Eventbrite, un calendario público de Google o tu página de Facebook. Con un solo correo basta."),
               ("El enlace de un evento.", "Si detrás hay un calendario, lo encontramos y también lo leemos."),
               ("¿Solo tienes Instagram?", "Mándanos tu @. Revisamos esas publicaciones una vez por semana."),
               ("¿No tienes página?", "Manda el nombre, la fecha, la hora de inicio, el lugar y el precio, y el flyer si lo tienes. Esos también los revisamos una vez por semana.")],
        up_p=["Bares gay, grupos LGBTQ+ y promotores: todo lo que haya en tu calendario. Cualquier otro lugar: tus noches LGBTQ+ y las que dicen que todas las personas son bienvenidas.",
              "Nadie paga por aparecer, ni por salir entre los elegidos."],
        when_p=["Leemos los enlaces nuevos todos los días a las 7am y a las 5pm. Si podemos leer el tuyo, queda publicado en menos de una hora, con los meses que vienen. Después lo volvemos a leer cada semana."],
        wrong_p="Escribe al mismo correo con el enlace y dinos qué corregir. Si está mal en tu propia página, corrígelo ahí y lo tomamos en la siguiente lectura."),
}
CSS = TP.CSS + """
h1{max-width:16ch}html[lang="es"] h1{line-height:1.04;padding-top:.06em}
.mail{background:var(--surface);border:1px solid var(--line-2);border-radius:16px;padding:22px;margin:22px 0 8px}
.mail .ad{display:block;font:400 clamp(26px,6.4vw,44px)/1.1 var(--display);color:var(--cream);text-decoration:none;overflow-wrap:anywhere}
.mail .go{display:inline-block;margin-top:14px;background:var(--pink);color:#fff;font:600 15px/1 var(--sans);text-decoration:none;border-radius:999px;padding:15px 22px}
.ways{list-style:none}.ways li{padding:14px 0;border-bottom:1px solid var(--line);max-width:64ch}.ways b{color:var(--cream);font-weight:600}
main section p{max-width:64ch;margin:8px 0}
details.have{margin:34px 0 0;border:1px solid var(--line-2);border-radius:14px;padding:4px 18px}details.have summary{cursor:pointer;color:var(--cream);font-weight:600;padding:14px 0}
details.have ul{list-style:none;columns:2;column-gap:28px;padding:4px 0 14px}details.have li{break-inside:avoid;padding:6px 0;font-size:15.5px;line-height:1.4}details.have a{color:var(--cream);text-decoration-color:var(--line-2);text-underline-offset:3px}
@media (max-width:560px){details.have ul{columns:1}}
"""


def reads():
    """[(name, link)] of every calendar the weekly run reads, once each: the sites it opens, the Facebook pages that let anyone in, and the ones people sent."""
    import community_local as LOCAL
    import community_sources as CS
    out = {}

    def add(name, url):  # "Black Mirror" and "Black Mirror PV", "The Palm Cabaret" and "The Palm Cabaret and Bar" are one place each
        same = re.sub(r"\b(the|pv|puerto vallarta|beach club|and bar)\b", " ", name.lower())
        out.setdefault(re.sub(r"\W+", "", same) or name.lower(), (re.sub(r"^the ", "", name), url))
    for host, name in LOCAL.READ.items():
        add(name, "https://%s/" % ("www." + host if host.count(".") == 1 else host))
    add("LGBTQ+ Game Night Group", "https://www.meetup.com/puerto-vallarta-lgbtq-game-group/")
    for s in CS.load()["sources"]:
        if s["status"] == "active":
            add(CS.short(s["name"]), s["url"])
    with open(os.path.join(HERE, "data", "fb_hidden.json"), encoding="utf-8") as f:
        hidden = {p["page"] for p in json.load(f)["pages"]}
    with open(os.path.join(HERE, "data", "fb_pages.json"), encoding="utf-8") as f:
        for p in json.load(f)["pages"]:
            if p["page"] not in hidden and p.get("venue"):
                add(p["venue"], "https://www.facebook.com/" + ("profile.php?id=" if p["page"].isdigit() else "") + p["page"])
    import blocklist
    return sorted((r for r in out.values() if not blocklist.blocked({"name": r[0], "url": r[1]})), key=lambda r: r[0].lower())


def page(lang):
    t, rows = T[lang], reads()
    url, alt = TP.SITE + PATHS[lang], {k: TP.SITE + p for k, p in PATHS.items()}
    home, cur = "/" if lang == "en" else "/es/", ' aria-current="page"'
    mail = "mailto:%s?subject=%s&amp;body=%s" % (ADDRESS, quote(t["subject"]), quote(t["body"]))
    nav = "".join(f'<a href="/{x[lang]}">{x["door_" + lang]}</a>' for x in TP.TOPICS.values())
    ld = [{"@context": "https://schema.org", "@type": "WebPage", "name": t["title"], "url": url, "inLanguage": lang, "description": t["desc"], "isPartOf": {"@type": "WebSite", "name": "PV Gays", "url": TP.SITE}},
          {"@context": "https://schema.org", "@type": "Organization", "name": "PV Gays", "url": TP.SITE, "contactPoint": {"@type": "ContactPoint", "contactType": "event submissions", "email": ADDRESS, "availableLanguage": ["en", "es"]}}]
    head = G.head(lang, t["title"], t["desc"], url, alt["en"], alt["es"], ld, "website").replace("../" * G.L[lang]["root_rel"], "/").replace(f"<style>{G.CSS}</style>", f"<style>{CSS}</style>")
    ways = "".join(f"<li><b>{esc(a)}</b> {esc(b)}</li>" for a, b in t["items"])
    have = "".join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{esc(n)}</a></li>' for n, u in rows)
    para = lambda ps: "".join(f"<p>{esc(p)}</p>" for p in ps)  # noqa: E731
    return (head + f'<body><header class="topbar"><div class="wrap"><a class="brand" href="{home}">PV <span class="g">GAYS</span></a><nav class="topnav" aria-label="{TP.W[lang]["more"]}">{nav}</nav>'
            f'<nav class="lang" aria-label="Language"><a href="/{PATHS["en"]}" hreflang="en" lang="en"{cur if lang == "en" else ""}>EN</a><a href="/{PATHS["es"]}" hreflang="es" lang="es"{cur if lang == "es" else ""}>ES</a></nav></div></header>'
            f'<section class="hero"><div class="wrap"><p class="eyebrow">{esc(t["eyebrow"])}</p><h1>{esc(t["h1"])} <em>{esc(t["em"])}</em></h1><p class="lede">{esc(t["lede"])}</p></div></section>'
            f'<main><div class="mail"><a class="ad" href="{mail}">{ADDRESS}</a><a class="go" href="{mail}">{esc(t["write"])}</a></div>'
            f'<section><h2>{esc(t["send"])}</h2><ul class="ways">{ways}</ul></section><section><h2>{esc(t["up"])}</h2>{para(t["up_p"])}</section><section><h2>{esc(t["when"])}</h2>{para(t["when_p"])}</section>'
            f'<details class="have"><summary>{esc(t["have"].format(n=len(rows)))}</summary><p>{esc(t["have2"])}</p><ul>{have}</ul></details>'
            f'<section><h2>{esc(t["wrong"])}</h2>{para([t["wrong_p"]])}</section></main>{G.footer(lang).replace("../" * G.L[lang]["root_rel"], "/")}</body></html>')


def pages():
    """(en_url, es_url, priority) for the sitemap."""
    return [(TP.SITE + PATHS["en"], TP.SITE + PATHS["es"], "0.6")]


def build():
    for lang in ("en", "es"):
        G.write(PATHS[lang], page(lang))
    return "submit pages: %d calendars listed" % len(reads())


def check():
    bad = []
    for lang, word in (("en", "calendar"), ("es", "calendario")):
        with open(os.path.join(HERE, "docs", *PATHS[lang].strip("/").split("/"), "index.html"), encoding="utf-8") as f:
            h = f.read()
        body = re.sub(r"<(script|style).*?</\1>", " ", h, flags=re.S)
        say = lambda m: bad.append("/%s: %s" % (PATHS[lang], m))  # noqa: E731,B023
        if "mailto:" + ADDRESS not in h or word not in body:
            say("the address or the word %s is missing" % word)
        if h.count('rel="noopener">') < 25:
            say("only %d calendars listed" % h.count('rel="noopener">'))
        if "\u2014" in h or "\u2013" in h:
            say("a dash the house style leaves out")
        if not 70 <= len(T[lang]["desc"]) <= 165 or len(T[lang]["title"]) > 62:
            say("title %d, description %d characters" % (len(T[lang]["title"]), len(T[lang]["desc"])))
        for u in set(re.findall(r'href="(/[^"#]*)', h)):
            q = os.path.join(HERE, "docs", *u.strip("/").split("/")) if u.strip("/") else os.path.join(HERE, "docs")
            if not os.path.exists(q if os.path.splitext(q)[1] else os.path.join(q, "index.html")):
                say("dead link " + u)
        with open(os.path.join(HERE, "docs", *(["es"] if lang == "es" else []), "index.html"), encoding="utf-8") as f:
            if 'href="/%s"' % PATHS[lang] not in f.read():
                say("not linked from the home page")
    print("submit check:", "OK, 2 pages" if not bad else "; ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(build())
    if "--check" in sys.argv:
        sys.exit(check())
