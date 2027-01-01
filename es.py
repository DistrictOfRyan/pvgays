"""The Spanish edition of PV Gays (pvgays.com/es/).

Every English string the Spanish page needs is translated once and kept in data/i18n/es.json, keyed by the English
text, so a weekly build only sends the strings it has not seen before. Names stay as the venue or the group wrote
them. Numbers, times, prices and phone numbers must come back unchanged and every name passed in `keep` must survive,
or the translation is refused and the English is kept (and listed in data/i18n/es_failed.json, which check_site reads).

The page chrome (headings, buttons, the section kickers) is written here by hand, not machine translated. To polish a
machine translation, edit its value in data/i18n/es.json: the key is the English, so the edit sticks until the English
changes.

  python es.py --stats      -> cache size and the strings that failed last run
"""
import concurrent.futures as cf
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "data", "i18n")
CACHE = os.path.join(DIR, "es.json")
FAILED = os.path.join(DIR, "es_failed.json")

DOW = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MON3 = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

SECTIONS = {
    "Bars & clubs": "Bares y antros", "Shows, cabaret & live music": "Shows, cabaret y música en vivo",
    "Beaches & pool parties": "Playas y pool parties", "Stays & day passes": "Hoteles y day passes",
    "On the water": "En el mar", "Outdoors & active": "Aire libre y deporte", "Arts & culture": "Arte y cultura",
    "Food & brunch": "Comida y brunch", "Wellness": "Bienestar", "Women, trans & nonbinary": "Mujeres, personas trans y no binarias",
    "Community, health & groups": "Comunidad, salud y grupos", "Charity & fundraisers": "Causas y recaudaciones",
    "Pride, festivals & big weekends": "Pride, festivales y fines de semana grandes", "Shops & makers": "Tiendas y creadores",
    "History": "Historia",
}
AREAS = {
    "Bay-wide & online": "Toda la bahía y en línea",
    "Zona Romantica": "Zona Romántica", "Zona Romántica": "Zona Romántica", "Centro": "Centro",
    "Amapas & Conchas Chinas": "Amapas y Conchas Chinas", "Versalles & 5 de Diciembre": "Versalles y 5 de Diciembre",
    "Hotel Zone": "Zona Hotelera", "Marina Vallarta": "Marina Vallarta", "Pitillal & east": "Pitillal y el oriente",
    "Nuevo Vallarta & Flamingos": "Nuevo Vallarta y Flamingos", "Bucerias": "Bucerías", "Bucerías": "Bucerías",
    "La Cruz de Huanacaxtle": "La Cruz de Huanacaxtle", "Punta Mita & Higuera Blanca": "Punta Mita e Higuera Blanca",
    "Sayulita": "Sayulita", "San Pancho & north": "San Pancho y el norte", "South Shore & Mismaloya": "Costa sur y Mismaloya",
    "Yelapa & boat-only beaches": "Yelapa y playas en lancha", "Mountains & day trips": "Sierra y paseos de un día",
}
CATS = {
    "drag": "Drag", "cabaret": "Cabaret y tributos", "music": "Música en vivo", "party": "Fiestas y baile", "bar": "Noches de bar y happy hours",
    "pool": "Alberca y playa", "tour": "Barcos y tours", "community": "Comunidad y salud", "classes": "Clases y talleres",
    "fitness": "Deporte", "arts": "Arte, cine y teatro", "food": "Comida y brunch", "women": "Mujeres y sáficas",
    "trans": "Trans y no binarias", "bear": "Osos y leather", "charity": "Recaudaciones", "games": "Juegos, trivia y karaoke",
    "holiday": "Fiestas decembrinas", "other": "Más",
}
TIER_LABELS = {5: "Totalmente gay", 4: "Mayoría queer", 3: "Amigable LGBT+", 2: "Público mixto", 1: "No es queer"}
TIERS = {
    5: "Un bar gay, un show de drag, un evento de Pride o un espacio hecho para la comunidad.",
    4: "De dueños queer, o con un público casi todo queer casi todas las noches.",
    3: "Amigable con la comunidad LGBTQ+ y con buena presencia queer.",
    2: "Abierto y mixto. Vas a estar bien, aunque quizá seas la única persona queer.",
    1: "Sin nada queer. Está aquí porque vale la pena conocerlo.",
}

SYSTEM = """You translate a weekly LGBTQ+ events guide for Puerto Vallarta, Mexico, from English into natural Mexican Spanish, the way a local queer friend would write it: warm, direct, informal (tú). The input is JSON {"items": [{"text": ..., "keep": [...]}, ...]}. Return JSON {"t": [...]} with exactly one translation per item, in the same order.

Rules:
1. Keep every proper name exactly as written: venues, bars, hotels, resorts, events, shows, parties, organizations, people, brands, streets, neighborhoods, social handles and URLs. An item's "keep" list names that appear in its text: copy each one unchanged. Never add a name, place or detail that is not in the text.
2. Keep every number, time, date number, price, currency code and phone number exactly as written (8pm stays 8pm, $150 MXN stays $150 MXN, 2x1 stays 2x1).
3. Month and weekday names go into Spanish, lowercase (Friday, Dec 18 -> viernes 18 de dic).
4. Never use an em dash or an en dash. Use commas, periods or parentheses.
5. Use the words people use in Mexico: alberca (not piscina), boletos, cover, antro, gratis, happy hour, show de drag, drag queen, go-go, osos, leather, LGBTQ+, queer, trans, sáfica, centro comunitario, pruebas de VIH.
6. Same meaning: add nothing, drop nothing, no explanations. Keep about the same length.
7. If the text is already in Spanish, return it unchanged."""

_DIG = re.compile(r"\d+")
_WORD = re.compile(r"[A-Za-z]{3,}")
_SKIP = re.compile(r"^(?:https?://\S+|[$\d.,:\s-]+(?:MXN|USD)?|[\d:]+\s*[ap]m(?:\s*-\s*[\d:]+\s*[ap]m)?|MXN|USD|TBA|LGBTQ\+?)$", re.I)


def _fold(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def _creds(name):
    """The local credentials file wins over the environment, which goes stale (an inherited old key answers 401)."""
    try:
        for line in open(os.path.join(os.path.expanduser("~"), ".credentials", "api_keys.env"), encoding="utf-8", errors="ignore"):
            line = line.strip()
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return os.environ.get(name, "")


def needs(s):
    s = (s or "").strip()
    return bool(s) and bool(_WORD.search(s)) and not _SKIP.match(s)


def problems(src, out, keep=()):
    """Why a translation can't be used, or [] when it can. A keep name written as-is in the source must survive; a keep
    name the source doesn't contain must not appear (the model likes to add the venue's name to a bare "Day Pass 9-5")."""
    bad = []
    flat = lambda s: _fold(re.sub(r"\s*[—–]\s*", ", ", s))   # run() writes a comma for a long dash, in names too
    if not out or not out.strip():
        return ["empty"]
    if sorted(_DIG.findall(src)) != sorted(_DIG.findall(out)):
        bad.append("numbers changed: %s -> %s" % (_DIG.findall(src), _DIG.findall(out)))
    for k in keep:
        if not k:
            continue
        if k in src and flat(k) not in flat(out):
            bad.append("name lost: " + k)
        elif _fold(k) not in _fold(src) and len(k) > 3 and k in out:  # exact case: "maíz azul" in prose is not the name "Maiz Azul"
            bad.append("name added: " + k)
    if not 0.45 <= len(out) / max(len(src), 1) <= 2.4 and len(src) > 25:
        bad.append("length %d -> %d" % (len(src), len(out)))
    # weekdays and months are facts like numbers: "Fri-Mon 12-8 pm" once came back "vie-sáb" (2026-12-11 review)
    lo = _fold(out)
    for pat, names in _DAY_MONTH:
        m = pat.search(src)
        if m and not any(re.search(r"\b" + n + r"s?\b", lo) for n in names) \
                and not re.search(r"\b" + re.escape(re.sub(r"\W+$", "", m.group(0)).strip()) + r"\b", out):  # a name kept as written: "Tummy Tuesday"
            bad.append("day or month lost: " + m.group(0))
    return bad


_DAYS_ES = [("lunes", "lun"), ("martes", "mar"), ("miercoles", "mie"), ("jueves", "jue"), ("viernes", "vie"), ("sabado", "sab", "sabatin[oa]"),
            ("domingo", "dom", "dominical(?:e)?")]
_MONTHS_ES = [("enero", "ene"), ("febrero", "feb"), ("marzo", "mar"), ("abril", "abr"), ("mayo", "may"), ("junio", "jun"),
              ("julio", "jul"), ("agosto", "ago"), ("septiembre", "sept", "sep"), ("octubre", "oct"), ("noviembre", "nov"),
              ("diciembre", "dic")]
_DAY_MONTH = ([(re.compile(r"\b(?i:%s)\b|\b%s\b" % (full, ab)), es) for (full, ab), es in zip(
                  [("monday", "Mon"), ("tuesday", "Tues?"), ("wednesday", "Wed"), ("thursday", "Thu(?:rs?)?"), ("friday", "Fri"),
                   ("saturday", "Sat"), ("sunday", "Sun")], _DAYS_ES)]
              # a month only counts next to a number ("March 31", "Dec 2025"), so a pride "march" doesn't
              + [(re.compile(r"\b(?:%s|%s)\.? \d|\d (?:%s|%s)\b" % (full, ab, full, ab)), es) for (full, ab), es in zip(
                  [("January", "Jan"), ("February", "Feb"), ("March", "Mar"), ("April", "Apr"), ("June", "Jun"), ("July", "Jul"),
                   ("August", "Aug"), ("September", "Sept?"), ("October", "Oct"), ("November", "Nov"), ("December", "Dec")],
                  [m for m in _MONTHS_ES if m[0] != "mayo"])])

_FULL = {ab: m[0] for m in _MONTHS_ES for ab in m[1:]}
_MON_RX = "|".join(sorted({ab for m in _MONTHS_ES for ab in m[1:]}, key=len, reverse=True))
_MONTH_NAMES = "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre"


def fix_es(t):
    """Spanish house style, applied to every translation on the way out (cached or new), so a fix lands everywhere at once.
    2026-12-11 review: abbreviated months in running text ("29 de ene", "22 de may", which reads as English), years
    without "de" ("mayo 2024"), English decades ("los 1980s"), "seahorses" in the score notes, and "Puntaje" next to
    "Puntuación"."""
    if not t:
        return t
    t = re.sub(r"\b(\d{1,2}) de (%s)\.?(?![\wáéíóú])" % _MON_RX, lambda m: f"{m.group(1)} de {_FULL[m.group(2)]}", t)
    t = re.sub(r"\b(%s)\.? ((?:19|20)\d\d)\b" % "|".join(x for x in _MON_RX.split("|") if x != "mar"),
               lambda m: f"{_FULL[m.group(1)]} de {m.group(2)}", t)
    t = re.sub(r"\b(%s),? ((?:19|20)\d\d)\b" % _MONTH_NAMES, r"\1 de \2", t)
    t = re.sub(r"\b(\d{1,2} de (?:%s)), ((?:19|20)\d\d)\b" % _MONTH_NAMES, r"\1 de \2", t)
    t = re.sub(r"\blos ((?:19|20)\d0)s\b", r"la década de \1", t)
    # "(as of July)" on a happy hour special means the price was last posted in July, not that it starts in July
    t = re.sub(r"\((?:a partir de|desde|vigente desde|a fecha de) (%s)\)" % _MONTH_NAMES, r"(publicado en \1)", t)
    t = re.sub(r"(^|\. )((?:19|20)\d0)s\b", lambda m: m.group(1) + "La década de " + m.group(2), t)
    t = re.sub(r"\b((?:19|20)\d0)s\b", r"la década de \1", t)
    t = re.sub(r"\bseahorses?\b", "caballitos de mar", t)
    t = re.sub(r"\b(el|del|un) puntaje\b", lambda m: {"el": "la", "del": "de la", "un": "una"}[m.group(1)] + " puntuación", t)
    t = t.replace("Puntaje", "Puntuación").replace("puntaje", "puntuación")
    t = re.sub(r"^Day pass:\s*", "Pase de día: ", t)
    # English that slipped into Spanish lines (round-7 review: "Las ladies ... con BOGO", "con lineup completo")
    t = re.sub(r"\bLas ladies\b", "Las chicas", t); t = re.sub(r"\blas ladies\b", "las chicas", t)
    t = re.sub(r"\bBOGO\b", "2x1", t); t = re.sub(r"\blineup completo\b", "cartel completo", t); t = re.sub(r"\blineup\b", "cartel", t)
    # round-9 review: "2x1 en drinks de la casa", "Ladies Special", and both "la happy hour" and "el happy hour" on one page
    t = re.sub(r"\bdrinks\b", "bebidas", t); t = re.sub(r"\b[Ll]adies [Ss]pecial\b", "especial para chicas", t)
    t = re.sub(r"\b(de|a) la happy hour\b", lambda m: {"de": "del", "a": "al"}[m.group(1)] + " happy hour", t)
    t = re.sub(r"\b([Ll])a happy hour\b", lambda m: ("E" if m.group(1) == "L" else "e") + "l happy hour", t)
    t = re.sub(r"\buna happy hour\b", "un happy hour", t)
    # round-10 review: titles said "Hora feliz" under lines that say "el happy hour"; the page uses happy hour, as Mexico does
    t = re.sub(r"\b(de|a) la hora feliz\b", lambda m: {"de": "del", "a": "al"}[m.group(1)] + " happy hour", t)
    t = re.sub(r"\b([Ll])a hora feliz\b", lambda m: ("E" if m.group(1) == "L" else "e") + "l happy hour", t)
    t = re.sub(r"\buna hora feliz\b", "un happy hour", t)
    t = re.sub(r"\bHora feliz extendida\b", "Happy hour extendido", t)
    t = re.sub(r"\bhora feliz extendida\b", "happy hour extendido", t)
    t = re.sub(r"\bHora feliz\b", "Happy hour", t)
    t = re.sub(r"\bhora feliz\b", "happy hour", t)
    t = re.sub(r"\bMeet the Artist Nights\b", "Noches para conocer al artista", t)  # the gallery card's "when" (round 10)
    t = re.sub(r"\bMeet the Artist Night\b", "Noche para conocer al artista", t)
    t = re.sub(r"\b[Cc]lothing optional\b", lambda m: "Ropa opcional" if m.group(0)[0] == "C" else "ropa opcional", t)
    return t


class Translator:
    def __init__(self):
        os.makedirs(DIR, exist_ok=True)
        self.cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
        self.keep = {}
        self.failed = {}

    def want(self, s, keep=()):
        s = (s or "").strip()
        if needs(s) and s not in self.cache:
            self.keep.setdefault(s, set()).update(k for k in keep if k)

    def get(self, s):
        if s is None:
            return s
        t = s.strip()
        if not needs(t):  # "9am to 6pm", "1972 to 1988": no word long enough to translate, but the "to" is English
            return re.sub(r"(?<=[\dm]) to (?=\d)", " a ", s)
        return fix_es(self.cache[t]) if t in self.cache else s

    def _call(self, client, model, items, strict=False):
        body = json.dumps({"items": [{"text": s, "keep": sorted(x for x in k if x in s)} for s, k in items]}, ensure_ascii=False)
        sysmsg = SYSTEM + ("\n\nYour last answer changed a number or dropped a name. Copy every number and every keep name exactly." if strict else "")
        r = client.chat.completions.create(model=model, temperature=0.2, response_format={"type": "json_object"},
                                           messages=[{"role": "system", "content": sysmsg}, {"role": "user", "content": body}])
        out = json.loads(r.choices[0].message.content).get("t") or []
        return out if len(out) == len(items) else None

    def run(self, batch=18, workers=8):
        todo = [(s, self.keep[s]) for s in sorted(self.keep)]
        self.keep = {}
        if not todo:
            self._save()   # so the list of strings left in English is this run's, not the last one's
            return 0
        key, base = _creds("WORKER_API_KEY"), _creds("WORKER_BASE_URL") or "https://api.deepseek.com"
        model = _creds("WORKER_MODEL") or "deepseek-chat"
        if not key:
            print("es: no WORKER_API_KEY, %d strings stay in English" % len(todo), file=sys.stderr)
            self.failed.update({s: "no translator key" for s, _ in todo})
            self._save()
            return 0
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url=base, timeout=120)
        try:  # one tiny call first: a rejected key stops here, not after thousands of retries
            self._call(client, model, [("Free", set())])
        except Exception as e:
            print("es: translator unavailable (%s); %d strings stay in English" % (str(e)[:160], len(todo)), file=sys.stderr)
            self.failed.update({s: "translator unavailable" for s, _ in todo})
            self._save()
            return 0
        retry = []

        def work(chunk):
            try:
                return chunk, self._call(client, model, chunk)
            except Exception as e:  # a bad batch is retried one string at a time
                print("es: batch failed (%s), retrying singly" % str(e)[:120], file=sys.stderr)
                return chunk, None

        chunks = [todo[i:i + batch] for i in range(0, len(todo), batch)]
        with cf.ThreadPoolExecutor(workers) as ex:
            for chunk, out in ex.map(work, chunks):
                if out is None:
                    retry += chunk
                    continue
                for (s, k), t in zip(chunk, out):
                    t = re.sub(r"\s*[—–]\s*", ", ", str(t)).strip()
                    if problems(s, t, k):
                        retry.append((s, k))
                    else:
                        self.cache[s] = t

        def one(item):
            s, k = item
            try:
                out = self._call(client, model, [item], strict=True)
            except Exception as e:
                return s, None, str(e)[:120]
            t = re.sub(r"\s*[—–]\s*", ", ", str(out[0])).strip() if out else ""
            why = problems(s, t, k)
            return s, (None if why else t), "; ".join(why)

        with cf.ThreadPoolExecutor(workers) as ex:
            for s, t, why in ex.map(one, retry):
                if t:
                    self.cache[s] = t
                    self.failed.pop(s, None)
                else:
                    self.failed[s] = why
        self._save()
        return len(todo)

    def _save(self):
        json.dump(dict(sorted(self.cache.items())), open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        json.dump(self.failed, open(FAILED, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def remember(pairs):
    """Spanish written together with its English (lines.py) is kept as written, not translated a second time."""
    c = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    c.update({en.strip(): es.strip() for en, es in pairs.items() if en and es})
    json.dump(dict(sorted(c.items())), open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


def md(d):
    """14 de diciembre"""
    return "%d de %s" % (d.day, MONTHS[d.month - 1])


def week_label(win):
    a, b = win[0], win[-1]
    if a.month == b.month:
        return "Del %d al %d de %s de %d" % (a.day, b.day, MONTHS[a.month - 1], b.year)
    return "Del %d de %s al %d de %s de %d" % (a.day, MONTHS[a.month - 1], b.day, MONTHS[b.month - 1], b.year)


# Static text in template.html, English -> Spanish. Every pair must be found or the build stops.
TEMPLATE = [
    ('<html lang="en">', '<html lang="es">'),
    ("<title>PV Gays · Puerto Vallarta's weekly queer guide</title>", "<title>PV Gays · La guía queer semanal de Puerto Vallarta</title>"),
    ('href="favicon.svg"', 'href="../favicon.svg"'),
    ('href="apple-touch-icon.png"', 'href="../apple-touch-icon.png"'),
    ('aria-label="PV Gays, back to the top"', 'aria-label="PV Gays, volver arriba"'),
    ('<a href="#week">This week</a>', '<a href="#week">Esta semana</a>'),
    ('<a href="#sources">Sources</a>', '<a href="#sources">Fuentes</a>'),
    ('<a href="every-week/">Every week</a>', '<a href="cada-semana/">Cada semana</a>'),
    ('<a href="guides/">Guides</a>', '<a href="guias/">Guías</a>'),
    ('<p class="eyebrow">Your queer week in Puerto Vallarta</p>', '<p class="eyebrow">Tu semana queer en Puerto Vallarta</p>'),
    ("events on Puerto Vallarta's queer calendar this week, read from %%WEEK_SOURCES%% event calendars.",
     "eventos en el calendario queer de Puerto Vallarta esta semana, sacados de %%WEEK_SOURCES%% calendarios."),
    (">See the week<", ">Ver la semana<"),
    (">Browse the directory<", ">Ver el directorio<"),
    ("<h2>Every night, <em>all week</em></h2>", "<h2>Cada noche, <em>toda la semana</em></h2>"),
    ('aria-label="Pick a day"', 'aria-label="Elige un día"'),
    ('placeholder="Search the whole week: shows, venues, parties..."', 'placeholder="Busca en toda la semana: shows, lugares, fiestas..."'),
    ("aria-label=\"Search this week's events\"", 'aria-label="Buscar en los eventos de la semana"'),
    ('aria-label="Pick a venue"><option value="">Every venue</option>', 'aria-label="Elige un lugar"><option value="">Todos los lugares</option>'),
    ('href="#wtools">Find a venue</a>', 'href="#wtools">Busca un lugar</a>'),
    ('aria-label="Minimum seahorse score"', 'aria-label="Mínimo de caballitos"'),
    ('<option value="0">Any score</option><option value="5">5 only</option><option value="4">4 and up</option><option value="3">3 and up</option>',
     '<option value="0">Cualquier puntaje</option><option value="5">Solo 5</option><option value="4">4 o más</option><option value="3">3 o más</option>'),
    (">Where these events come from, and what was left out<", ">De dónde salen estos eventos y qué dejamos fuera<"),
    ("<h2>This week, <em>in nine cards</em></h2>", "<h2>La semana, <em>en nueve tarjetas</em></h2>"),
    ("<h2>Happy hour <em>somewhere</em></h2>", "<h2>Siempre hay <em>happy hour</em></h2>"),
    ("<h2>Just <em>opened</em></h2>", "<h2>Recién <em>abiertos</em></h2>"),
    ("<h2>How <em>queer</em> is it?</h2>", "<h2>¿Qué tan <em>queer</em> es?</h2>"),
    ("<h2>Beyond <em>the bars</em></h2>", "<h2>Más allá <em>de los bares</em></h2>"),
    ('placeholder="Search beaches, boats, groups, bars, people..."', 'placeholder="Busca playas, barcos, grupos, bares, gente..."'),
    ('aria-label="Search the directory"', 'aria-label="Buscar en el directorio"'),
    ('aria-label="Area"', 'aria-label="Zona"'),
    ('<option value="">The whole bay</option>', '<option value="">Toda la bahía</option>'),
    ("> Deep cuts only</label>", "> Solo joyas escondidas</label>"),
    ("<h2>The ones <em>nobody lists</em></h2>", "<h2>Lo que <em>nadie anuncia</em></h2>"),
    ("<h2>Months <em>at a glance</em></h2>", "<h2>Los meses <em>de un vistazo</em></h2>"),
    ("<h2>Mark <em>the calendar</em></h2>", "<h2>Aparta <em>la fecha</em></h2>"),
    ("<h2>Gone, <em>not forgotten</em></h2>", "<h2>Se fueron, <em>no se olvidan</em></h2>"),
    ('<h3 class="colh">The story</h3>', '<h3 class="colh">La historia</h3>'),
    ('<h3 class="colh">Last call</h3>', '<h3 class="colh">Última llamada</h3>'),
    ("<h2>Where it <em>comes from</em></h2>", "<h2>De dónde <em>sale todo</em></h2>"),
    (">This week's events came from<", ">Los eventos de esta semana salieron de<"),
    (">The directory is built from<", ">El directorio se arma con<"),
    ('aria-label="More"', 'aria-label="Más"'),
    ('<a href="#directory">The directory</a>', '<a href="#directory">El directorio</a>'),
    ('<a href="PV_GAYS_MASTER_LIST.md">The whole list</a>', '<a href="../PV_GAYS_MASTER_LIST.md">La lista completa (en inglés)</a>'),
    ('<a href="pv_gays_master_list.csv">Spreadsheet (CSV)</a>', '<a href="../pv_gays_master_list.csv">Hoja de cálculo (CSV, en inglés)</a>'),
    (">Top ↑<", ">Arriba ↑<"),
]


def template(html):
    for en, es in TEMPLATE:
        if en not in html:
            raise SystemExit("es: template text not found, update es.TEMPLATE: %r" % en)
        html = html.replace(en, es)
    return html


def alternates(url):
    return (f'<link rel="alternate" hreflang="en" href="{url}">\n<link rel="alternate" hreflang="es" href="{url}es/">\n'
            f'<link rel="alternate" hreflang="x-default" href="{url}">')


def switch(es):
    """EN | ES, the current one filled in pink"""
    if es:
        return ('<nav class="lang" aria-label="Idioma"><a href="../" hreflang="en" lang="en">EN</a>'
                '<a href="./" hreflang="es" lang="es" aria-current="page">ES</a></nav>')
    return ('<nav class="lang" aria-label="Language"><a href="./" hreflang="en" lang="en" aria-current="page">EN</a>'
            '<a href="es/" hreflang="es" lang="es">ES</a></nav>')


# an address that carries English directions ("under the palapa behind Alberto's Tacos") gets translated; a plain one doesn't
_EN_ADDR = re.compile(r"\b(the|of|and|next to|behind|under|entrance|near|between|upstairs|floor|corner|across|inside|various|"
                      r"rotating|street|in front|by|venue|varies|see|location|downtown|north|south|beachfront|block|side|below|above|meets?|"
                      r"meeting|at|from|doors?|off|parking|lot|sent|after|booking|listed|point|just|departs?|returns?|pier)\b", re.I)
# The guide's own English inside a name ("Spartacus Spa (rooftop pool, men only)") is translated; the name itself is not.
# History entries are titles the guide wrote ("Zona Romantica named the city's first LGBTQ+ Friendly District"), so the
# whole title is translated there. A few names have a real Spanish name the English page glosses.
_NAME_PAREN = re.compile(r"^(.*\S)\s*\(([^()]+)\)\s*$")
_EN_WORDS = re.compile(r"\b(the|and|of|for|with|only|men|women|beach|party|pool|rooftop|league|run|week|on|in|its|before|years?|"
                       r"first|openly|bar|club|guide|print|online|pages?|brand|promoter|houses|including|nude|class|association|"
                       r"meetings?|other|benefit|council|city|prevention|awards?|local|pioneers|programming|dinner|eve|coffee|"
                       r"pastry|cove|boat|program|safety|police|now|fun|statue|liberty|distillery|magazine|directory|named|"
                       r"adopted|walk|crosswalk|march|office|directorate|visit|keynote|arrest|historic|disco|pop-up|weekend|"
                       r"circuit|soccer|clothing-optional|calendar|benefits)\b", re.I)
NAME_ES = {"Bearadise MX (bear event organizer)": "Bearadise MX (organizador de eventos bear)",
           "Municipal Office of Sexual Diversity (Oficina de Diversidad Sexual)": "Oficina de Diversidad Sexual (municipal)",
           "Jalisco Directorate of Sexual Diversity": "Dirección de Diversidad Sexual de Jalisco",
           # tour products named by what they are, not brand names (round-7 review: English titles on /es/)
           "Cuates LGBTQ+ Sunset Yacht Cruise": "Crucero LGBTQ+ al atardecer de Cuates",
           "Estigo Tours Sunset Yacht Cruise": "Crucero al atardecer de Estigo Tours",
           "Blue Chairs Cotton Candy Sunday Drag Brunch": "Brunch drag Cotton Candy del domingo en Blue Chairs"}


def name_parts(e):
    """What to translate in a directory name: ("whole", name), ("paren", inner) or (None, None)."""
    n = e.get("name") or ""
    if n in NAME_ES:
        return None, None
    if e.get("section") == "History" and _EN_WORDS.search(n):
        return "whole", n
    m = _NAME_PAREN.match(n)
    if m and _EN_WORDS.search(m.group(2)) and needs(m.group(2)):
        return "paren", m.group(2)
    return None, None
DATA_FIELDS = ("description", "when", "price", "day_pass", "score_reason", "unv_reason", "last_heard", "year_label")
WEEK_FIELDS = ("description", "price", "score_reason", "time_note")  # a row's note goes through the title translator
TITLES = os.path.join(DIR, "titles_es.json")  # English event title -> Spanish, shared by /es/ and /es/lesbianas/
TITLE_SYSTEM = """You translate event titles for a Spanish-language weekly events guide in Puerto Vallarta, Mexico. Input: JSON {"items": [{"text": title, "venue": venue}, ...]}. Return JSON {"t": [...]}, one Spanish title per item, same order.
Rules:
- Keep proper names exactly as written: show titles, performers, bands, DJs, venues, brands, organizations and named parties ("The Girls From Paco's Ranch", "Miss Conception: Scream Kweeen", "Boys on Fire: Villains", "STUDS", "Bearadise").
- Translate the generic words around them, in natural Mexican Spanish: "Karaoke Night" -> "Noche de karaoke", "Happy Hour" -> "Hora feliz", "Yoga" -> "Clase de yoga", "Drag Brunch at Blue Chairs" -> "Brunch drag en Blue Chairs", "Underwear Night" -> "Noche de ropa interior", "Michael Jackson Tribute" -> "Tributo a Michael Jackson", "Pool Party" -> "Fiesta en la alberca", "Industry Night" -> "Noche de la industria", "Free Wiener Fridays" -> "Viernes de salchichas gratis", "NFL Sundays" -> "Domingos de NFL", "Trivia" -> "Trivia".
- Keep every number exactly. Keep words like drag, show, brunch, DJ, daddies, bear, jockstrap, leather as they are; they are used in Mexican queer Spanish.
- Sentence case: capitalize only the first word and proper names. No em dashes.
- If the whole title is a proper name, return it unchanged.
- A party or a show has a name people look up: keep it in English even when its words could be translated ("80s Bash", "Her Night Out", "The Best of Broadway", "Rock at the Opera"). Translate only words that describe an activity.
- "Industry" is a nightclub in Vallarta, so "at Industry" is "en Industry", never "industria"."""


def titles_es(rows):
    """Spanish titles for [(title, venue)], from data/i18n/titles_es.json, asking the translator only for new ones."""
    cache = json.load(open(TITLES, encoding="utf-8")) if os.path.exists(TITLES) else {}
    dirty = False
    for t, v in rows:  # the model likes to add the venue the row already shows ("¡Díselo al drag! en La Catrina Cantina")
        if t in cache and v and _fold(v) not in _fold(t) and _fold(v) in _fold(cache[t]):
            fixed = re.sub(r"\s+(?:en|de|del)\s+" + re.escape(v) + r"\s*$", "", cache[t])
            if _fold(v) in _fold(fixed):
                cache.pop(t)
            else:
                cache[t] = fixed
            dirty = True
    todo = sorted({(t, v or "") for t, v in rows if t and t not in cache and needs(t)})
    key = _creds("WORKER_API_KEY")
    if todo and key:
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url=_creds("WORKER_BASE_URL") or "https://api.deepseek.com", timeout=120)
        model = _creds("WORKER_MODEL") or "deepseek-chat"

        def work(chunk):
            try:
                r = client.chat.completions.create(model=model, temperature=0.1, response_format={"type": "json_object"},
                                                   messages=[{"role": "system", "content": TITLE_SYSTEM}, {"role": "user", "content": json.dumps(
                                                       {"items": [{"text": t, "venue": v} for t, v in chunk]}, ensure_ascii=False)}])
                out = json.loads(r.choices[0].message.content).get("t") or []
                return chunk, out if len(out) == len(chunk) else None
            except Exception as e:
                print("es titles: batch failed (%s)" % str(e)[:120], file=sys.stderr)
                return chunk, None
        with cf.ThreadPoolExecutor(6) as ex:
            for chunk, out in ex.map(work, [todo[i:i + 25] for i in range(0, len(todo), 25)]):
                for (t, v), o in zip(chunk, out or []):
                    o = re.sub(r"\s*[—–]\s*", ", ", str(o)).strip()
                    o = re.sub(r"\s+(?:en|de|del)\s+" + re.escape(v) + r"\s*$", "", o) if v and _fold(v) not in _fold(t) else o
                    if not problems(t, o, [v] if v else []):
                        cache[t] = o
        dirty = True
    if dirty:
        json.dump(dict(sorted(cache.items())), open(TITLES, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=0)
    return cache


def title_es(t, cache):
    t = (t or "").strip()
    return gloss_es(fix_es(TITLE_ES.get(t)) or fix_es(cache.get(t)) or t)


# Recurring night types and other descriptive title words, phrase by phrase (round-7 review: "Underwear Night",
# "Sunday Worship", a pastorela left in English on /es/). Longest phrase first; proper names never appear here.
GLOSS_ES = [
    (r"The Night of the Great Miracle\s*-\s*A Traditional Mexican Nativity Play", "La Noche del Gran Milagro, pastorela tradicional mexicana"),
    (r"Trans Support Group \(Grupo de Apoyo para Personas Trans\)", "Grupo de apoyo para personas trans"),
    (r"Trans Support Group", "Grupo de apoyo para personas trans"),
    (r"LGBTQ\+ Sunset Yacht Cruise", "Crucero LGBTQ+ en yate al atardecer"), (r"Sunset Yacht Cruise", "Crucero en yate al atardecer"),
    (r"Ball ?Room Community Practices", "Prácticas de la comunidad ballroom"), (r"Meet the Artist Night", "Noche para conocer al artista"),
    (r"Live Salsa Fridays", "Viernes de salsa en vivo"), (r"Live DJ Nights", "Noches de DJ en vivo"), (r"Game Nights?", "Noche de juegos"),
    (r"Wednesday Underwear Night", "Noche de ropa interior del miércoles"), (r"Underwear Night", "Noche de ropa interior"),
    (r"Cuero / Leather Night", "Noche de cuero"), (r"Leather Night", "Noche de cuero"), (r"Vaqueros Night", "Noche de vaqueros"),
    (r"Jockstrap Night", "Noche de jockstrap"), (r"Fetish Sling Night", "Noche fetish de sling"),
    (r"Karaoke Night", "Noche de karaoke"), (r"Salsa Night", "Noche de salsa"), (r"Ladies'? Night", "Noche de chicas"),
    (r"Beer Bust", "Beer bust (cerveza sin límite)"), (r"Dark Room always open", "cuarto oscuro siempre abierto"),
    (r"Dark Room open (\d)", r"cuarto oscuro abierto de \1"), (r"Sunday Drag Brunch", "Brunch drag del domingo"),
    (r"Sunday Worship", "Culto dominical"), (r"Scrabble Club", "Club de Scrabble"), (r"Beard Group", "grupo de barbudos"),
    (r"Michael Jackson Tribute", "Tributo a Michael Jackson"), (r"8-Ball Pool Tournament", "Torneo de billar de bola 8"),
    (r"Left Right Center Game", "Juego de dados Left Right Center"), (r"2x1 Wings", "alitas 2x1"), (r"3x2 Beer", "cerveza 3x2"),
    (r"2x1 Signature Drinks", "tragos de la casa 2x1"), (r"Tuesday Sessions", "Sesiones del martes"),
]
_GLOSS_RX = [(re.compile(r"\b" + a + r"(?![\w])"), b) for a, b in GLOSS_ES]


def gloss_es(t, mid=False):
    """Descriptive English inside a title or a Spanish line, in Spanish. A title starting "Salsa Night!" gets its "¡"."""
    if not t:
        return t
    o = t
    for rx, b in _GLOSS_RX:
        t = rx.sub(lambda m: m.expand(b) if (m.start() == 0 or not mid) else m.expand(b)[0].lower() + m.expand(b)[1:], t)
    if t != o:
        t = re.sub(r"^(Noche de [a-záéíóú ]+)!", r"¡\1!", t)
        t = re.sub(r"\b(at|At)\b (?=[A-Z])", "en ", t)
        t = t[0].upper() + t[1:]
    return t


TITLE_ES = {
    "Drag Race season 19 premiere with Tella Novela": "Drag Race, temporada 19, con Tella Novela",
    "Miss Paco's Ranch XL 2027: first night": "Miss Paco's Ranch XL 2027: primera noche", "Miss Paco's Ranch XL 2027: second night": "Miss Paco's Ranch XL 2027: segunda noche",
    "Miss Paco's Ranch XL 2027: grand finale": "Miss Paco's Ranch XL 2027: gran final",
    "Yoga": "Clase de yoga", "Happy Hour": "Happy hour", "Four Hours of Happy": "Cuatro horas felices",
    "Rhythm on the Rocks Line Dance": "Baile en línea: Rhythm on the Rocks",
    "Monday Musical Mash-Up": "Monday Musical Mash-Up", "Monday Musical Mash-Up: Piano Bar & Open Mic": "Monday Musical Mash-Up: piano bar y micrófono abierto",
    "Jet's Public Naked Beach Tour": "Tour público a la playa nudista de Jet's",
    "Sports on Screen": "Deportes en pantalla", "Live Music": "Música en vivo", "Free Rapid Tests": "Pruebas rápidas gratis",
    "Psychological Support": "Apoyo psicológico", "Nutritional Consulting": "Asesoría nutricional", "Big Drag Show": "Gran show de drag",
    "Live DJ": "DJ en vivo", "Shoe Drive": "Colecta de zapatos", "Private Spanish Class": "Clase privada de español",
    "Half Price Wine": "Vino a mitad de precio", "Salsa Class": "Clase de salsa", "Free Slice of Pizza": "Rebanada de pizza gratis",
    "Dark Room Open": "Cuarto oscuro abierto", "Gay Men 50+ Group": "Grupo de hombres gay de 50+",
    "LGBTQ 12-Step Meeting": "Reunión LGBTQ de 12 pasos", "Weekend Talent Brunch": "Brunch de talentos del fin de semana",
    "Banderas Bay Wildlife & Birdwatching Tour": "Tour de fauna y aves en Bahía de Banderas",
    "Support Group Synchrodestiny Pride PV": "Grupo de apoyo Orgullo Sincrodestino PV",
    "Orgullo Sincrodestino PV support group": "Grupo de apoyo Orgullo Sincrodestino PV",
    # round 6: every title that names an activity, not a show
    "Spanish for Beginners": "Español para principiantes", "English for Beginners": "Inglés para principiantes",
    "Latin Music": "Música latina", "Support Group for Parents with LGBTQ+ Children": "Grupo de apoyo para madres y padres de hijes LGBTQ+",
    "Support Group for people living with HIV": "Grupo de apoyo para personas que viven con VIH",
    "Drawing for Beginners": "Dibujo para principiantes", "Drawing Class": "Clase de dibujo", "Yoga Class": "Clase de yoga",
    "Zumba Classes": "Clases de zumba", "Spanish Conversation Class": "Clase de conversación en español",
    "Bachata & Salsa Dance Lessons": "Clases de bachata y salsa", "Board Game Club": "Club de juegos de mesa",
    "Movie Nights": "Noches de cine", "Toy Drive": "Colecta de juguetes", "Vallarta Botanical Gardens Hike": "Caminata en el Jardín Botánico de Vallarta",
    "Free Tequila Shot (purchase req.)": "Shot de tequila gratis (con consumo)", "El Tuito Walk": "Caminata en El Tuito",
    # 2026-12-31: a party or show keeps the name on its poster, or nobody can look it up; "Industry" is the club, not an industry
    **{t: t for t in ("80s Bash 2027", "Her Night Out", "Musical Martes", "The Best Of Broadway", "Evita Loca: Songs From My Box", "Cecille: You Ask, She Delivers",
                      "Temptation Pool Party", "Naughty Press Party", "Kiss 2026 Goodbye", "Love in the New Year!", "Nick Rogers - Intimate Inspirations", "Hot Gogos",
                      "Garth: The Ultimate Concert Experience", "Soulful Mixer", "Blackout Night", "Lip-Sync Show-Off", "Crazy Señoritas: Surviving 2026", "Rock at the Opera")},
    "Rock at The Opera Starring Tonny Kenneth": "Rock at The Opera, con Tonny Kenneth", "Dueling Pianos! With David Maiocco and Alexis Macias": "Dueling Pianos! Con David Maiocco y Alexis Macias",
    "Freddie: A Legendary Tribute Starring Roy Cruz": "Freddie: A Legendary Tribute, con Roy Cruz", "Gaga: A Confession Starring Maru Prado": "Gaga: A Confession, con Maru Prado",
    "Purple: The Music of Prince Starring Joi Carter": "Purple: The Music of Prince, con Joi Carter", "The Red Bingo with Wendy Warhol": "The Red Bingo con Wendy Warhol",
    "Ariana Grande - Tribute Starring Patriz": "Ariana Grande: tributo con Patriz", "Pink - Tribute Starring Eva Jimenez": "P!nk: tributo con Eva Jiménez",
    "That\u2019s Amore - Starring Gloria Fiona & Live Band": "That\u2019s Amore, con Gloria Fiona y banda en vivo", "Soul Divas \u2013 Starring Diana Villamonte": "Soul Divas, con Diana Villamonte",
    "Come Blow Your Horn - Open Mic": "Come Blow Your Horn, micrófono abierto", "Come Blow Your Horn \u2013 Open Mic!": "Come Blow Your Horn, micrófono abierto",
    "Smart-Ass Trivia with AJ": "Smart-Ass Trivia con AJ", "Game On! With Christian! Wheel Of Fortune!": "Game On! con Christian: Wheel of Fortune",
    "Industry New Year\u2019s Celebration Festival Puerto Vallarta": "Festival de Año Nuevo de Industry", "Beard Group": "Grupo de barbudos", "Big A$$ Drink Night": "Noche de tragos enormes",
    "Movie Watch Party": "Tarde de películas", "Nightly local talent show": "Show de talento local, cada noche", "Bingo Domingo Drag Bingo with Wendy Warhol": "Bingo Domingo, bingo drag con Wendy Warhol",
    "Salsa Night! Trio De Tres": "¡Noche de salsa! Trio De Tres", "Jet's Sunset & Bioluminescence Plankton Tour": "Tour de atardecer y plancton bioluminiscente de Jet's",
    "Sunday T-dance Pool Party": "T-dance de domingo en la alberca", "Industry Staff Night": "Noche para quienes trabajan en bares y restaurantes",
}


def build_page(c):
    """The Spanish page from the English build's own data. Returns (html, one-line report)."""
    import copy as _cp
    import datetime as _dt
    import html as _h
    T = Translator()
    data, week, config, E = c["data"], c["week"], c["config"], c["EVERY"]
    for e in data:
        k = [e.get("name"), e.get("venue_label")]
        for f in DATA_FIELDS:
            T.want(e.get(f), k)
        how, part = name_parts(e)
        if how:
            T.want(part, [_NAME_PAREN.match(e["name"]).group(1)] if how == "paren" else [])
        if _EN_ADDR.search(e.get("address") or ""):
            T.want(e["address"], k)
    for e in week:
        k = [e.get("title"), e.get("venue")]
        if e.get("hh", {}).get("deal"):
            T.want(e["hh"]["deal"])
        for f in WEEK_FIELDS:
            T.want(e.get(f), k)
        if _EN_ADDR.search(e.get("address") or ""):
            T.want(e["address"], k)
    eo = config["eotw"] or {}
    for f in ("when", "description", "why"):  # "where" is the venue's own name
        T.want(eo.get(f), [eo.get("name"), eo.get("where")])
    eo = config.get("eotw_es") or {}
    for f in ("when", "description", "why"):
        T.want(eo.get(f), [eo.get("name"), eo.get("where")])
    for rows in [*(config.get("day_picks") or {}).values(), *(config.get("day_picks_es") or {}).values()]:
        for p in rows:
            if not p.get("pitch_es"):  # an edited day brings its own Spanish (picks.edited)
                T.want(p.get("pitch"), [p.get("title")])
    for p in config.get("deep_picks") or []:
        T.want(p.get("why"))
    for p in config.get("new_picks") or []:
        T.want(p.get("label"))
    if E:
        for r in E["hh"] + E["shows"] + E["know"]:
            T.want(E["detail"](r), r["venues"])
            T.want(E["time"](r))
            for t in E["tags"](r):
                T.want(t)
    sent = T.run()
    tr = T.get
    TT = titles_es([(e.get("title"), e.get("venue")) for e in week]
                   + [(e["note"], "") for e in week if e.get("note")]  # "BOGO until 9 & BurritoX Ladies Special" (round 9)
                   + [(p.get("title"), "") for k in ("day_picks", "day_picks_es") for rows in (config.get(k) or {}).values() for p in rows])

    data_es = _cp.deepcopy(data)
    for e in data_es:
        if e.get("status") in ("closed", "dormant"):
            e["description_en"] = e.get("description")  # the page reads the closing year from the English text
        if e.get("when"):
            e["when_en"] = e["when"]
        how, part = name_parts(e)
        if e.get("name") in NAME_ES:
            e["name"] = NAME_ES[e["name"]]
        elif how == "whole":
            e["name"] = tr(e["name"])
        elif how == "paren":
            e["name"] = f'{_NAME_PAREN.match(e["name"]).group(1)} ({tr(part)})'
        for f in DATA_FIELDS:
            if isinstance(e.get(f), str):
                e[f] = gloss_es(tr(e[f]), mid=True)  # "mar Underwear Night" inside a translated schedule
        if e.get("nights"):
            e["nights"] = [gloss_es(n) for n in e["nights"]]
        if _EN_ADDR.search(e.get("address") or ""):
            e["address"] = tr(e["address"])
        if e.get("neighborhood"):
            e["neighborhood"] = AREAS.get(e["neighborhood"], e["neighborhood"])
    week_es = _cp.deepcopy(week)
    for e in week_es:
        # a descriptive title reads in Spanish, a show's name stays (round 5: "Free Rapid Tests" next to a flyer reading
        # PRUEBAS RÁPIDAS GRATIS; round 8: 315 of 436 titles were still the English)
        e["title"] = title_es(e.get("title"), TT)
        if e.get("venue") in NAME_ES:  # the agenda's venue reads like its directory card
            e["venue"] = NAME_ES[e["venue"]]
        if e.get("hh"):  # happy hour window in the page's own style, the special translated
            e["hh"] = {"window": e["hh"].get("window_es") or e["hh"]["window"], "deal": tr(e["hh"].get("deal", ""))}
        if e.get("note"):
            e["note"] = fix_es(title_es(e["note"], TT))
        if e.get("why_es"):
            e["why"] = e.pop("why_es")
        e.pop("lg", None)   # "in Spanish" is for the English page; here it says "en inglés"
        if e.get("lg_es"):
            e["lg"] = e.pop("lg_es")
        e["w"] = e.pop("w_es", e.get("w"))
        e.pop("line", None)  # the Spanish row gets the line written in Spanish, never the English one
        if e.get("line_es"):
            e["line"] = fix_es(gloss_es(e.pop("line_es"), mid=True))
        for f in WEEK_FIELDS:
            if isinstance(e.get(f), str):
                e[f] = tr(e[f])
        if _EN_ADDR.search(e.get("address") or ""):
            e["address"] = tr(e["address"])
        if e.get("neighborhood"):
            e["neighborhood"] = AREAS.get(e["neighborhood"], e["neighborhood"])

    WK, TODAY = c["WK"], c["TODAY"]
    win = WK.window()
    dates = week_label(win)
    live = c["live"]
    nsec, narea = len({e["section"] for e in live}), len({e.get("area") for e in live if e.get("area") and e["area"] != "Bay-wide & online"})
    cf_ = _cp.deepcopy(config)
    cf_.update(lang="es", labels={**SECTIONS, **AREAS}, week_categories=CATS,
               tiers=[dict(t, label=TIER_LABELS[t["n"]], text=TIERS[t["n"]]) for t in config["tiers"]],
               dir_kicker=(f"{len(live)} lugares en {nsec} secciones y {narea} zonas de la bahía, de Sayulita a Yelapa: bares, "
                           f"day passes en resorts, clubes de playa, grupos de apoyo y ligas deportivas. Cada tarjeta enlaza a la "
                           f"página de donde salió. Sin confirmar quiere decir que no encontramos un anuncio de 2025 o 2026 que "
                           f"pruebe que sigue funcionando; toca la etiqueta para ver por qué."),
               src_kicker=(f"Los {len(week)} eventos de esta semana salieron de {len(c['whosts'])} calendarios. El número junto a "
                           f"cada uno es cuántos eventos de la semana publicó; {c['multi']} eventos aparecieron en dos o más, y así "
                           f"es como se detectan los duplicados. El directorio se basa en {len(c['sources'])} fuentes, desde las "
                           f"páginas de los propios lugares hasta las del centro comunitario."))
    for k in ("day_picks", "specials", "specials_next", "eotw"):   # the Spanish page's own three a day, five and event of the week (picks.for_lang)
        own = cf_.pop(k + "_es", None)
        if own:
            cf_[k] = own
    for e in week_es:
        e["pick"] = e["id"] == (cf_.get("eotw") or {}).get("id")
    if cf_.get("eotw"):
        for f in ("when", "description", "why"):
            if cf_["eotw"].get(f):
                cf_["eotw"][f] = tr(cf_["eotw"][f])
    for rows in (cf_.get("day_picks") or {}).values():
        for p in rows:
            if p.get("pitch"):
                p["pitch"] = p.pop("pitch_es", None) or tr(p["pitch"])
            if p.get("hook_es"):
                p["hook"] = p.pop("hook_es")
            # a pick named for its activity reads in Spanish too ("Toy Drive at Apaches" -> "Colecta de juguetes en Apaches")
            p["title"] = title_es(p.get("title"), TT)  # the same Spanish title as its row below
    for m in (cf_.get("ahead") or {}).get("months") or []:  # the months ahead, titles in Spanish where they describe
        for r in m["big"] + m["weekly"] + m["oneoff"]:
            for f in ("title", "name"):
                if r.get(f):
                    r[f] = gloss_es(TITLE_ES.get(r[f], r[f]))
            if r.get("venue") in NAME_ES:
                r["venue"] = NAME_ES[r["venue"]]
    for p in cf_.get("deep_picks") or []:
        p["why"] = tr(p.get("why"))
    for p in cf_.get("new_picks") or []:
        p["label_en"], p["label"] = p.get("label"), tr(p.get("label"))

    st = c["wstats"]
    every = '<p class="note">Todavía no leemos la lista fija de esta semana.</p>'
    if E:
        row = lambda r: E["row"](r, tr)
        every = ('<div class="every"><div><h3 class="colh">Happy hours</h3>' + "".join(row(r) for r in E["hh"]) + "</div>"
                 '<div class="side"><h3 class="colh">Shows y noches fijas</h3>' + "".join(row(r) for r in E["shows"])
                 + ('<h3 class="colh next">Bueno saberlo</h3>' + "".join(row(r) for r in E["know"]) if E["know"] else "")
                 + "</div></div>"
                 '<p class="credit">Happy hours: horarios y promociones de la publicación de cada bar, revisados el 11 de diciembre. '
                 'Si un bar no publica sus promociones, no aparece. '
                 f'Shows: de la lista semanal de <a href="{_h.escape(E["source"])}" target="_blank" rel="noopener">Burly '
                 f'Bottom Designs</a>. Es una tienda de regalos en Aquiles Serdán 265-D, en la Zona Romántica, y cada domingo '
                 f'<a href="{E["profile"]}" target="_blank" rel="noopener">su Instagram</a> publica los happy hours y shows de la '
                 "semana. Los bares cambian sus horarios, así que confirma con el bar antes de ir.</p>")
    labels = ["La portada"] + [DOW[d.weekday()].capitalize() for d in win] + ["Así va la semana"]
    gallery = "".join(
        f'<a class="gcard" href="cards/pv-gays-{i + 1:02d}-{f}.png?v={c["STAMP"]}" target="_blank" rel="noopener">'
        f'<img src="cards/pv-gays-{i + 1:02d}-{f}.webp?v={c["STAMP"]}" width="540" height="675" loading="lazy" decoding="async" '
        f'alt="Tarjeta de PV Gays, {_h.escape(dates.lower())}: {lab}"><span><b>{lab}</b>'
        f'{"" if i in (0, 8) else " · %d %s" % (win[i - 1].day, MON3[win[i - 1].month - 1])}</span></a>'
        for i, (f, lab) in enumerate(zip(c["CARD_FILES"], labels)))
    a, b = win[0], win[-1]
    url = c["URL"]
    byid = {e["id"]: e for e in week_es}
    graph = [{"@type": "WebSite", "@id": url + "es/#site", "name": "PV Gays", "url": url + "es/", "inLanguage": "es",
              "description": "La guía queer semanal de Puerto Vallarta: todos los eventos LGBTQ+ de la semana y un directorio de "
                             "bares, playas y grupos de la comunidad."},
             {"@type": "ItemList", "name": "Los mejores eventos queer en Puerto Vallarta, " + dates.lower(),
              "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": c["ld_event"](byid[x])}
                                  for i, x in enumerate([x for x in c["top_ids"] if x in byid])]}]
    n = len(week)
    cp = dict(c["copy"])
    cp.update({
        "TAGLINE": ("Cada show de drag, pool party y posada, cada semana." if c["posada"]
                    else "Cada show de drag, pool party y cuenta regresiva, toda la semana." if c["season"] == "new-year"
                    else "Cada show de drag, pool party y noche de osos, cada semana."),
        "DATES": dates, "DATES_SHORT": "%d al %d %s" % (a.day, b.day, MON3[b.month - 1]),
        "BUILD_DATE": md(TODAY) + " de %d" % TODAY.year, "GALLERY": gallery, "EVERYDAY": every,
        "CARDS_KICKER": ("La portada, una tarjeta por día con nuestros tres favoritos, y el cierre. Toca una para verla en "
                         "grande, guárdala y mándala al chat del grupo."),
        "WEEK_KICKER": (f"{c['wdrag']} shows de drag, {c['wcab']} noches de cabaret y tributos, {c['wcomm']} eventos de comunidad, salud y recaudación, y todo lo "
                        f"de en medio. Elige un día para ver nuestros tres favoritos y la lista completa por hora, o busca en toda la semana."),
        "WEEK_NOTE": (f"Lo sacamos el {md(c.get('PULLED') or TODAY)} de los {len(c['whosts'])} calendarios de arriba. Dejamos fuera "
                      f"{st['promo_or_not_queer']} anuncios porque eran promociones de hoteles, ventas, o tours y happy hours en lugares "
                      f"sin nada queer, y juntamos {st['merged_duplicates']} duplicados. Los caballitos parten del puntaje del lugar en "
                      f"el directorio. Los cinco son para drag, fiestas, noches de osos y de mujeres, y eventos que son queer desde el "
                      f"nombre; una noche normal en un bar gay lleva cuatro, igual que un servicio como pruebas o terapia. Un evento en "
                      f"un lugar que todavía no calificamos lleva dos cuando lo anuncia una guía gay."),
        "NEW_KICKER": "Lo más nuevo de la escena, cada uno con su fecha de apertura cuando alguien la publicó, y la página que lo anunció.",
        "SCORE_KICKER": ("Cada lugar o evento lleva de uno a cinco caballitos según qué tan queer es, no qué tan bueno es. El caballito "
                         "es El Caballito, el niño sobre un caballito de mar de Rafael Zamarripa en el Malecón. Toca cualquier calificación para ver por qué tiene ese número."),
        "SCORE_NOTE": "Una calificación baja no es una crítica. Muchos dos y tres valen la salida.",
        "DEEP_KICKER": ("Lo que la mayoría de las guías se salta: un cruce peatonal con la bandera trans que la ciudad repinta "
                        "cada 31 de marzo, un escenario drag basado en la tradición muxe zapoteca, un certamen dentro de las "
                        "fiestas patrias. Cada uno dice por qué está aquí."),
        "AHEAD_KICKER": (c["ahead_kicker"](c["config"]["ahead"], es=True) if c["config"].get("ahead") else ""),
        "GUIDES": __import__("guides").strip("es"),
        "BIGWEEKS": __import__("guides").big_weeks("es", __import__("week").week_start().isoformat()),
        "CAL_KICKER": ("Los fines de semana grandes y los eventos anuales con fecha confirmada, en orden. Lo que todavía no tiene "
                       "fecha publicada espera al final hasta que la tenga."),
        "HIST_KICKER": ("De Los Balcones en 1982 al centro comunitario que se queda con un espacio de antro que abrió en 1995, más "
                        "los bares que cerraron en el camino y los grupos y noches que se apagaron."),
        "WEEK_PROJ": (f" {sum(1 for e in c['week'] if e.get('projected'))} de ellos están copiados de los programas de las dos semanas "
                      "pasadas, porque la lista de esta semana aún no sale, y lo indican." if any(e.get("projected") for e in c["week"]) else ""),
        "EVERY_KICKER": ((f"{c['n_hh']} happy hours, " + (f"{c['n_every']} de ellos todos los días, " if c["n_every"] < c["n_hh"]
                                                   else "todos ellos a diario, ")
                          + f"y {c['n_shows']} shows y noches fijas, antes de llegar siquiera a la agenda de hoy.")
                         if E else "Los happy hours fijos y los shows de cada noche en los bares."),
        "FOOTER": ("Se actualiza cada semana. Cada lugar y evento enlaza a la página pública de donde salió, así que revisa ahí "
                   "antes de ir. ¿Tienes eventos? <a href=\"/es/enviar/\">Manda tu calendario una vez</a>. ¿Viste un error? <a href=\"mailto:events@pvgays.com\">events@pvgays.com</a> · <a href=\"/es/privacidad/\">Privacidad</a>"),
        "JSONLD": json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/"),
        "SITE_URL": url + "es/", "SITE_ROOT": url, "LOCALE": "es_MX", "LANGSW": switch(True),
        "TOPNAV": __import__("site_nav").links("es", "week"), "JUMP": __import__("site_nav").jump("es", __import__("site_nav").HOME["es"]), "NAVCSS": __import__("site_nav").CSS,
    })
    tpl = template(c["tpl"])
    tpl = re.sub(r'<meta name="description" content="[^"]*">',
                 f'<meta name="description" content="Todos los eventos queer de Puerto Vallarta esta semana, '
                 f'{dates.lower()}: {n} eventos, de shows de drag y pool parties a noches de osos y mixers, además de las playas, los grupos '
                 f'de la comunidad, la historia y las joyas escondidas.">', tpl)
    tpl = re.sub(r'<meta property="og:description" content="[^"]*">',
                 f'<meta property="og:description" content="{n} eventos queer en Puerto Vallarta esta semana, de '
                 f'{len(c["whosts"])} calendarios. Cada uno enlaza a su fuente.">', tpl)
    html = c["page"](tpl, cp, data_es, week_es, cf_)
    rep = "translated %d new, %d cached, %d kept in English" % (sent, len(T.cache), len(T.failed))
    return html, rep


if __name__ == "__main__":
    c = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    f = json.load(open(FAILED, encoding="utf-8")) if os.path.exists(FAILED) else {}
    print("cached %d, failed %d" % (len(c), len(f)))
    for s, why in list(f.items())[:40]:
        print(" -", why, "|", s[:120])
