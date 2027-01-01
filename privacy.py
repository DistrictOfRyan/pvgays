"""What PV Gays keeps about people and how to have it deleted: /privacy/ and /es/privacidad/ (2027-01-01).

Facebook only lets a posting app go live with a public page like this one, and it reads the page again from time to time, so the address must
never change. Every sentence is something the site or a job really does. When one of them starts keeping something new, say it here first.
What the page promises: an email asking for deletion is put on the work list instead of being answered like an event, and an account that
asked not to be shared is never shared again (both in the jobs that read the mailbox and share mentions).

    python privacy.py            write both pages
    python privacy.py --check    write them, then fail on a missing address, a dash, a dead link or a page that isn't linked
"""
import os
import re
import sys
from urllib.parse import quote

import guides as G
import topics as TP
import site_nav as SN  # the one menu
from submit import ADDRESS

HERE = os.path.dirname(os.path.abspath(__file__))
PATHS = {"en": "privacy/", "es": "es/privacidad/"}
esc = G.esc

T = {
    "en": dict(
        title="Privacy at PV Gays",
        desc="What PV Gays keeps when you read the site, email us an event or mention us on Instagram, and how to have it deleted.",
        h1="Your privacy", em="in plain words", eyebrow="What we keep, and how to have it deleted",
        lede="No account, no sign-up, and we don't sell anything about you. This is everything we keep.",
        write="Write to us", subject="Please delete something of mine",
        parts=[("read", "When you read the site",
                ["We count visits with Google Analytics. It puts a cookie in your browser and shows us which pages people open, roughly which town they're in and what kind of device they use. It doesn't show us who you are.",
                 "The site's lettering comes from Google Fonts, so Google sees your device ask for it.",
                 "Events you save stay in your own browser. They never reach us."]),
               ("email", "When you email us",
                ["Our software reads your email, with the help of AI, to find your events. We put them up and answer you, and your email stays in our mailbox. Brevo sends our answers.",
                 "What goes on the site is the event: its name, date, place, price, link and flyer. Your own name and address don't."]),
               ("social", "On Facebook and Instagram",
                ["Our posts go out through a small app that only we use. You can't sign in to it, and it never posts as you.",
                 "Through it we see what every page owner sees: the likes, comments, shares and messages our own page gets. We count them. We don't keep lists of who liked what.",
                 "If you tag or mention @pvgayslife, we may share that photo or story to ours once, with your @name on it. A shared story is gone after 24 hours. We keep your @name, the caption and the date, so we don't share the same thing twice."]),
               ("use", "Using this site",
                ["It's free and you don't need an account. Dates, times and prices come from the venues' and organizers' own pages and from what people send us. They can change after we've read them, so look at the venue's page before you go.",
                 "Event names, flyers and photos belong to the people who made them. If something of yours shouldn't be here, write to us and we'll take it down."]),
               ("delete", "Have something deleted",
                ["Write to us and say what it is: an email you sent, a story or photo of yours, your @name. We delete it within 30 days. If you don't want to be shared again, say so and we won't.",
                 "Cookies you can delete yourself, in your browser's settings."])],
        changed="Last changed on January 1, 2027."),
    "es": dict(
        title="Privacidad en PV Gays",
        desc="Qué guarda PV Gays cuando lees el sitio, nos mandas un evento o nos mencionas en Instagram, y cómo pedir que lo borremos.",
        h1="Tu privacidad", em="sin letra chica", eyebrow="Qué guardamos y cómo pedir que lo borremos",
        lede="Sin cuenta, sin registro, y no vendemos nada sobre ti. Esto es todo lo que guardamos.",
        write="Escríbenos", subject="Por favor borren algo mío",
        parts=[("read", "Cuando lees el sitio",
                ["Contamos las visitas con Google Analytics. Pone una cookie en tu navegador y nos muestra qué páginas se abren, más o menos desde qué ciudad y con qué tipo de aparato. No nos dice quién eres.",
                 "La tipografía del sitio viene de Google Fonts, así que Google ve que tu aparato la pide.",
                 "Los eventos que guardas se quedan en tu propio navegador. Nunca nos llegan."]),
               ("email", "Cuando nos escribes",
                ["Nuestro programa lee tu correo, con ayuda de IA, para encontrar tus eventos. Los publicamos y te contestamos, y tu correo se queda en nuestro buzón. Brevo envía nuestras respuestas.",
                 "En el sitio sale el evento: nombre, fecha, lugar, precio, enlace y flyer. Tu nombre y tu correo no."]),
               ("social", "En Facebook e Instagram",
                ["Nuestras publicaciones salen con una pequeña app que solo usamos nosotros. No puedes entrar con tu cuenta y nunca publica en tu nombre.",
                 "Con ella vemos lo mismo que cualquier dueño de una página: los me gusta, comentarios, compartidos y mensajes que recibe la nuestra. Los contamos. No guardamos listas de a quién le gustó qué.",
                 "Si etiquetas o mencionas a @pvgayslife, podemos compartir esa foto o historia en la nuestra una vez, con tu @. Una historia compartida desaparece a las 24 horas. Guardamos tu @, el texto y la fecha para no compartir lo mismo dos veces."]),
               ("use", "Al usar el sitio",
                ["Es gratis y no necesitas cuenta. Las fechas, horas y precios salen de las páginas de los lugares y organizadores y de lo que nos manda la gente. Pueden cambiar después de que los leemos, así que revisa la página del lugar antes de ir.",
                 "Los nombres, flyers y fotos de los eventos son de quienes los hicieron. Si algo tuyo no debería estar aquí, escríbenos y lo quitamos."]),
               ("delete", "Pide que borremos algo",
                ["Escríbenos y dinos qué es: un correo que mandaste, una historia o foto tuya, tu @. Lo borramos en 30 días como máximo. Si no quieres que te volvamos a compartir, dilo y no lo hacemos.",
                 "Las cookies las puedes borrar tú, en los ajustes de tu navegador."])],
        changed="Último cambio: 1 de enero de 2027."),
}
CSS = TP.CSS + """
h1{max-width:16ch}html[lang="es"] h1{line-height:1.04;padding-top:.06em}
main section p{max-width:64ch;margin:10px 0}
.mail{background:var(--surface);border:1px solid var(--line-2);border-radius:16px;padding:22px;margin:18px 0 8px}
.mail .ad{display:block;font:400 clamp(26px,6.4vw,44px)/1.1 var(--display);color:var(--cream);text-decoration:none;overflow-wrap:anywhere}
.mail .go{display:inline-block;margin-top:14px;background:var(--pink);color:#fff;font:600 15px/1 var(--sans);text-decoration:none;border-radius:999px;padding:15px 22px}
.changed{margin-top:34px;color:var(--muted);font-size:14.5px}
"""


def page(lang):
    t = T[lang]
    url, alt = TP.SITE + PATHS[lang], {k: TP.SITE + p for k, p in PATHS.items()}
    home, cur = "/" if lang == "en" else "/es/", ' aria-current="page"'
    mail = "mailto:%s?subject=%s" % (ADDRESS, quote(t["subject"]))
    ld = [{"@context": "https://schema.org", "@type": "WebPage", "name": t["title"], "url": url, "inLanguage": lang, "description": t["desc"], "isPartOf": {"@type": "WebSite", "name": "PV Gays", "url": TP.SITE}}]
    head = G.head(lang, t["title"], t["desc"], url, alt["en"], alt["es"], ld, "website").replace("../" * G.L[lang]["root_rel"], "/").replace(f"<style>{G.CSS}</style>", f"<style>{CSS}</style>")
    box = f'<div class="mail"><a class="ad" href="{mail}">{ADDRESS}</a><a class="go" href="{mail}">{esc(t["write"])}</a></div>'
    parts = "".join(f'<section id="{i}"><h2>{esc(h)}</h2>{"".join(f"<p>{esc(p)}</p>" for p in ps)}{box if i == "delete" else ""}</section>' for i, h, ps in t["parts"])
    return (head + f'<body><header class="topbar"><div class="wrap"><a class="brand" href="{home}">PV <span class="g">GAYS</span></a>{SN.links(lang)}'
            f'<nav class="lang" aria-label="Language"><a href="/{PATHS["en"]}" hreflang="en" lang="en"{cur if lang == "en" else ""}>EN</a><a href="/{PATHS["es"]}" hreflang="es" lang="es"{cur if lang == "es" else ""}>ES</a></nav></div></header>'
            f'<section class="hero"><div class="wrap"><p class="eyebrow">{esc(t["eyebrow"])}</p><h1>{esc(t["h1"])} <em>{esc(t["em"])}</em></h1><p class="lede">{esc(t["lede"])}</p></div></section>'
            f'<main>{parts}<p class="changed">{esc(t["changed"])}</p></main>{G.footer(lang).replace("../" * G.L[lang]["root_rel"], "/")}</body></html>')


def pages():
    """(en_url, es_url, priority) for the sitemap."""
    return [(TP.SITE + PATHS["en"], TP.SITE + PATHS["es"], "0.1")]


def build():
    for lang in ("en", "es"):
        G.write(PATHS[lang], page(lang))
    return "privacy pages: 2"


def check():
    bad = []
    for lang in ("en", "es"):
        with open(os.path.join(HERE, "docs", *PATHS[lang].strip("/").split("/"), "index.html"), encoding="utf-8") as f:
            h = f.read()
        say = lambda m: bad.append("/%s: %s" % (PATHS[lang], m))  # noqa: E731,B023
        if "mailto:" + ADDRESS not in h or 'id="delete"' not in h or 'id="use"' not in h or "Google Analytics" not in h or "Brevo" not in h:
            say("the address, the part on deleting or on using the site, the visit counter or the mail service is missing")
        if "\u2014" in h or "\u2013" in h:
            say("a dash the house style leaves out")
        if not 70 <= len(T[lang]["desc"]) <= 165 or len(T[lang]["title"]) > 62:
            say("title %d, description %d characters" % (len(T[lang]["title"]), len(T[lang]["desc"])))
        if len(T[lang]["parts"]) != len(T["en"]["parts"]) or any(len(a[2]) != len(b[2]) for a, b in zip(T[lang]["parts"], T["en"]["parts"])):
            say("the two languages don't say the same")
        for u in set(re.findall(r'href="(/[^"#]*)', h)):
            q = os.path.join(HERE, "docs", *u.strip("/").split("/")) if u.strip("/") else os.path.join(HERE, "docs")
            if not os.path.exists(q if os.path.splitext(q)[1] else os.path.join(q, "index.html")):
                say("dead link " + u)
        for where in ((["es"] if lang == "es" else []), (["es", "enviar"] if lang == "es" else ["submit"]), (["es", "lesbianas"] if lang == "es" else ["lesbian"])):
            with open(os.path.join(HERE, "docs", *where, "index.html"), encoding="utf-8") as f:
                if not re.search(r'href="(?:\.\./)*/?%s"' % re.escape(PATHS[lang]), f.read()):
                    say("not linked from /%s" % "/".join(where))
    print("privacy check:", "OK, 2 pages" if not bad else "; ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(build())
    if "--check" in sys.argv:
        sys.exit(check())
