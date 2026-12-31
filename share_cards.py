"""The picture a link shows when somebody shares it, one for each page, with the page's own title on it (2026-12-31).

Every inner page used to show the same picture, the week's, so a link to the women's page or to Bear Week looked like any other link.
The front pages keep docs/og.png, which carries the week. A card's name holds a fingerprint of its title, so a new title gets a new picture.

  url(site, lang, title)              the address a page's head uses (guides.head, lesbian.page)
  python share_cards.py               draw the missing ones, drop the unused ones (site_files.py runs this)
  python share_cards.py --check       every page names a picture that is there
"""
from __future__ import annotations

import glob
import hashlib
import html
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "docs")
FOLDER = os.path.join(DOCS, "share")
PLAIN = os.path.join(HERE, "data", "share_plain.json")
LOOK = "1"  # change it and every card is drawn again
PARTY = {"bear-week-2027": ("bear-week", "semana-del-oso"), "pride-2027": ("pride",)}  # these two fly their own flags
SAY = {"en": "Your queer guide to Vallarta", "es": "Tu guía queer de Vallarta"}
HORSE = ("M9 3C11 1.2 14.2 1.4 15.4 3.6L20.6 4.6C21.4 4.8 21.4 5.9 20.6 6.1L15.6 7.2C15.4 8.6 14.6 9.8 13.6 10.6C16.4 12 17.6 14.8 17 17.8C16.4 20.6 14 22.6 11.4 23.4"
         "C10.2 23.8 9.6 24.8 10.2 25.8C10.8 26.8 12.4 26.8 13 25.8C13.4 25.2 14.4 25.4 14.4 26.2C14.4 28.4 12.2 29.8 10 29.4C7.4 29 6.2 26.4 7 24.2C7.6 22.6 8.8 21.6 9.8 20.6"
         "C11.2 19.2 11.4 17 10 15.6C8.6 14.2 7.4 12.4 7.6 10.4L6 9.2C5.4 8.8 5.8 7.8 6.6 8L7.8 8.2C7.6 6.2 7.8 4.2 9 3ZM12.2 4.2A1.1 1.1 0 1 0 12.21 4.2Z")


def name(lang, title):
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    slug = "-".join(re.findall(r"[a-z0-9]+", plain)[:6])
    return f"{lang}-{slug}-{hashlib.sha1(f'{LOOK}|{lang}|{title}'.encode()).hexdigest()[:6]}.jpg"


def url(site, lang, title):
    return f"{site}share/{name(lang, title)}"


def named():
    """{file name: (language, title, page)} for every page that names a card."""
    out = {}
    for p in sorted(glob.glob(os.path.join(DOCS, "**", "index.html"), recursive=True)):
        head = open(p, encoding="utf-8").read().split("</head>")[0]
        m = re.search(r'property="og:image" content="[^"]*?/share/([^"]+)"', head)
        if m:
            title = re.search(r'property="og:title" content="([^"]*)"', head)
            lang = re.search(r'<html lang="(\w\w)', head)
            out[m.group(1)] = (lang.group(1), html.unescape(title.group(1)), os.path.relpath(p, DOCS).replace("\\", "/"))
    return out


def page(lang, title, flags, sky):
    css = """*{margin:0;box-sizing:border-box}:root{--cream:#f6efe4;--pink:#FF2D6F}
.og{width:1200px;height:630px;background:linear-gradient(180deg,#0b0a0f 55%,#2a0f2c 88%,#5a1f3c);color:var(--cream);position:relative;overflow:hidden;font-family:"Hanken Grotesk",sans-serif}
.papel{position:absolute;left:0;top:-6px;width:1200px;height:auto}.sky{position:absolute;left:0;right:0;bottom:0;height:300px;opacity:.55}.sky svg{width:100%;height:100%}
.sky .occlude path{fill:#14101c}.sky .ink{stroke:#f6efe4;stroke-opacity:.6}.horse{position:absolute;right:20px;top:96px;height:540px}
.k{position:absolute;left:64px;top:142px;font:700 26px/1.2 "Hanken Grotesk";letter-spacing:.15em;text-transform:uppercase;color:var(--pink)}
h1{position:absolute;left:62px;top:188px;width:790px;font:400 116px/1.12 Anton,sans-serif;text-transform:uppercase;text-wrap:balance}
.u{position:absolute;left:64px;bottom:38px;font:400 46px/1 Anton,sans-serif;color:var(--pink)}"""
    fit = ("window.fit=()=>{const t=document.querySelector('h1');let z=116;for(;(t.getBoundingClientRect().height>318||t.scrollWidth>t.clientWidth)&&z>40;){z-=3;"
           "t.style.fontSize=z+'px'}return [z,t.getBoundingClientRect().height,t.scrollWidth>t.clientWidth]}")
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=Anton&family=Hanken+Grotesk:wght@700&display=swap" rel="stylesheet">'
            f'<style>{css}</style></head><body><div class="og"><div class="sky">{sky}</div>{flags}<svg class="horse" viewBox="4 1 19 30" aria-hidden="true"><path fill="#FF2D6F" fill-rule="evenodd" d="{HORSE}"/></svg>'
            f'<div class="k">{html.escape(SAY[lang])}</div><h1>{html.escape(title)}</h1><div class="u">pvgays.com</div></div><script>{fit}</script></body></html>')


def draw(todo):
    """Draw each card. Anything that goes wrong is raised; build() then gives those pages the general picture."""
    if todo:
        import event_deck as ED
        from playwright.sync_api import sync_playwright
        sky = open(os.path.join(DOCS, "skyline.svg"), encoding="utf-8").read()
        ED.FLAGS["site"] = ("star", ("#FF2D6F", "#f6efe4") * 3)
        flags = lambda where: ED.flags(next((k for k, words in PARTY.items() if any(w in where for w in words)), "site"))
        with sync_playwright() as p:
            b = p.chromium.launch()
            g = b.new_page(viewport={"width": 1200, "height": 630})
            for k, (lang, title, where) in todo.items():
                g.set_content(page(lang, title, flags(where), sky), wait_until="load")
                g.evaluate("Promise.all(['400 40px Anton','700 40px \"Hanken Grotesk\"'].map(f=>document.fonts.load(f))).then(()=>document.fonts.ready)")
                if not g.evaluate("[...document.fonts].some(f=>f.family.includes('Anton')&&f.status=='loaded')"):
                    raise RuntimeError("the fonts did not load, so no share picture was drawn")
                size, high, wide = g.evaluate("window.fit()")
                if wide or high > 320:
                    raise RuntimeError(f"the title does not fit its share picture: {title}")
                g.screenshot(path=os.path.join(FOLDER, k), type="jpeg", quality=82)
            b.close()


def build():
    """A picture must never stop the week's build: a card that can't be drawn is the general picture under the card's name, and the
    next build tries it again (data/share_plain.json holds which)."""
    want = named()
    os.makedirs(FOLDER, exist_ok=True)
    have = set(os.listdir(FOLDER))
    again = set(json.load(open(PLAIN, encoding="utf-8"))) if os.path.exists(PLAIN) else set()
    todo = {k: v for k, v in want.items() if k not in have - again}
    try:
        draw(todo)
        again = set()
    except Exception as e:
        again = {k for k in todo if k in again or not os.path.exists(os.path.join(FOLDER, k))}
        print(f"share cards: {len(again)} not drawn, the general picture stands in until the next build ({str(e).splitlines()[0][:120]})")
        from PIL import Image
        for k in again:
            Image.open(os.path.join(DOCS, "og.png")).convert("RGB").save(os.path.join(FOLDER, k), quality=82)
    if again or os.path.exists(PLAIN):
        with open(PLAIN, "w", encoding="utf-8") as f:
            json.dump(sorted(again), f)
    gone = have - set(want)
    for k in gone:  # cards this file drew for a title that changed
        os.remove(os.path.join(FOLDER, k))
    print(f"share cards: {len(want)} pages, {len(todo) - len(again)} drawn, {len(gone)} old ones gone")
    return check()


def check():
    want = named()
    miss = [f"{v[2]}: {k}" for k, v in want.items() if not os.path.exists(os.path.join(FOLDER, k))]
    pages = [os.path.relpath(p, DOCS).replace("\\", "/") for p in glob.glob(os.path.join(DOCS, "**", "index.html"), recursive=True)]
    plain = [p for p in pages if p not in ("index.html", "es/index.html") and not p.startswith(("cards/", "es/cards/")) and p not in {v[2] for v in want.values()}]
    print(f"share cards: {len(want)} pages with their own picture; missing: {miss or 'none'}; still on the general one: {plain or 'none'}")
    return 1 if miss or plain else 0


if __name__ == "__main__":
    sys.exit(check() if "--check" in sys.argv else build())
