"""The bay's areas, in order from the Zona Romantica outward, and a mapper from a place's neighborhood and address."""
import re, unicodedata

AREAS = ["Zona Romantica", "Centro", "Amapas & Conchas Chinas", "Versalles & 5 de Diciembre", "Hotel Zone",
         "Marina Vallarta", "Pitillal & east", "Nuevo Vallarta & Flamingos", "Bucerias", "La Cruz de Huanacaxtle",
         "Punta Mita & Higuera Blanca", "Sayulita", "San Pancho & north", "South Shore & Mismaloya",
         "Yelapa & boat-only beaches", "Mountains & day trips"]

RULES = [  # first match wins; town names before the in-town neighborhoods
    (r"\byelapa|las animas|quimixto|majahuitas|pizota|boat access|by catamaran|boat-only|playa (el )?caballo", "Yelapa & boat-only beaches"),
    (r"boca de tomatlan|mismaloya|colomitos|garza blanca|gemelas|punta negra|south (coast|shore)|el nogalito|el eden", "South Shore & Mismaloya"),
    (r"san sebastian|mascota|talpa|el tuito|sierra madre|cabo corrientes", "Mountains & day trips"),
    (r"\bsayulita", "Sayulita"),
    (r"san pancho|san francisco, nay|lo de marcos|\bsan francisco\b", "San Pancho & north"),
    (r"punta (de )?mita|higuera blanca|litibu|destiladeras|el anclote", "Punta Mita & Higuera Blanca"),
    (r"la cruz( de huanacaxtle)?\b", "La Cruz de Huanacaxtle"),
    (r"bucerias", "Bucerias"),
    (r"nuevo vallarta|flamingos|riviera nayarit|jarretaderas|mezcales|san vicente|bahia de banderas", "Nuevo Vallarta & Flamingos"),
    (r"marina vallarta|\bmarina\b", "Marina Vallarta"),
    (r"hotel zone|zona hotelera|medina ascencio|fluvial|las glorias|\bdiaz ordaz\b", "Hotel Zone"),
    (r"pitillal|la vena|los sauces|ixtapa|aramara|coapinole|villas del real", "Pitillal & east"),
    (r"versalles|5 de diciembre|cinco de diciembre", "Versalles & 5 de Diciembre"),
    (r"^(zona romantica|emiliano zapata|los muertos|playa de los muertos|olas altas)", "Zona Romantica"),
    (r"conchas chinas|amapas", "Amapas & Conchas Chinas"),
    (r"zona romantica|emiliano zapata|los muertos|olas altas|pulpito|basilio badillo|lazaro cardenas", "Zona Romantica"),
    (r"centro|malecon|\bport\b|old town|rio cuale|downtown|juarez|camarones|el centro", "Centro"),
]


def fold(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def south_km(text):
    """Places on the south highway are addressed by kilometre: under 4 is the Conchas Chinas hillside, 4 to 18 the
    South Shore coast past Mismaloya to Boca and Le Kliff, past 18 the jungle inland (Chico's Paradise, the Botanical Garden)."""
    if not re.search(r"barra de navidad|zona hotelera sur|south zone|carr(etera)? a colima|\bsur\b", text):
        return ""
    m = re.search(r"\bkm\.?\s*(\d+(?:\.\d+)?)", text)
    if not m:
        return ""
    km = float(m.group(1))
    return "Amapas & Conchas Chinas" if km < 4 else "South Shore & Mismaloya" if km < 18 else "Mountains & day trips"


def area_for(neighborhood, address=""):
    k = south_km(fold(neighborhood) + " " + fold(address))
    if k:
        return k
    for text in (fold(neighborhood), fold(address)):
        if not text:
            continue
        for pat, area in RULES:
            if re.search(pat, text):
                return area
    return ""
