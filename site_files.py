"""Write the files around docs/index.html that a public site needs: robots.txt, sitemap.xml, llms.txt, favicon.svg,
og.png (the 1200x630 link-preview image), .nojekyll, and CNAME once a custom domain is set in site.json.

  python site_files.py
"""
import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import week as WK  # noqa: E402
import guides as GD  # noqa: E402
import privacy as PR  # noqa: E402
import submit as SU  # noqa: E402
import topics as TP  # noqa: E402

DOCS = os.path.join(HERE, "docs")
CFG = json.load(open(os.path.join(HERE, "site.json"), encoding="utf-8"))
URL = CFG["url"]


def w(name, text):
    open(os.path.join(DOCS, name), "w", encoding="utf-8", newline="\n").write(text)


def card_thumbs():
    """Small WebP copies of this week's cards for the page's gallery (the PNGs stay for full size), and the
    home-screen icon from the profile image."""
    from PIL import Image
    n = 0
    for d, f in [(d, f) for d in (os.path.join(DOCS, "cards"), os.path.join(DOCS, "es", "cards"))  # English and Spanish sets
                 for f in (sorted(os.listdir(d)) if os.path.isdir(d) else [])]:
        if f.startswith("pv-gays-") and f.endswith(".png"):
            im = Image.open(os.path.join(d, f)).convert("RGB")
            # Full-size JPEG for Instagram's API, which takes JPEG only;
            # Facebook posts the PNG. social/post_week.py reads these from the live site.
            im.save(os.path.join(d, f[:-4] + ".jpg"), "JPEG", quality=92, optimize=True, progressive=False)
            im.thumbnail((540, 675), Image.LANCZOS)
            im.save(os.path.join(d, f[:-4] + ".webp"), "WEBP", quality=84, method=6)
            n += 1
    src = os.path.join(HERE, "social", "pvgays-profile.png")
    if os.path.exists(src):
        Image.open(src).convert("RGB").resize((180, 180), Image.LANCZOS).save(os.path.join(DOCS, "apple-touch-icon.png"), optimize=True)
    return n


def main():
    week = [e for e in json.load(open(os.path.join(HERE, "data", "week_events.json"), encoding="utf-8"))
            if WK.window()[0].isoformat() <= e["date"] <= WK.window()[-1].isoformat()]
    hosts = sorted({u.split("/")[2].replace("www.", "") for e in week for u in e["sources"]})
    today = WK.today_pv().isoformat()
    w(".nojekyll", "")
    # Google Search Console ownership file for https://pvgays.com/ (verified 2026-12-11).
    # Removing it un-verifies the property, so every build writes it back.
    w("googlef8cc845c09552688.html", "google-site-verification: googlef8cc845c09552688.html")
    w("robots.txt", "User-agent: *\nAllow: /\n\n"
      + "".join(f"User-agent: {b}\nAllow: /\n\n" for b in ("GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "OAI-SearchBot"))
      + f"Sitemap: {URL}sitemap.xml\n")
    w("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
      + "".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>{pr}</priority>"
                f'<xhtml:link rel="alternate" hreflang="en" href="{en}"/><xhtml:link rel="alternate" hreflang="es" href="{es}"/></url>\n'
                for en, es, pr in ((URL, URL + "es/", "1.0"), (URL + "lesbian/", URL + "es/lesbianas/", "0.8"), *TP.pages(), *GD.pages(), *SU.pages(), *PR.pages()) for u in (en, es))
      + "</urlset>\n")
    w("llms.txt", f"# PV Gays\n\n> Puerto Vallarta's weekly queer guide. Every LGBTQ+ event in Puerto Vallarta, Jalisco, Mexico for "
      f"the week of {WK.label()} ({len(week)} events), plus a directory of gay bars, beach clubs, drag venues, community "
      f"groups, history and lesser-known spots. Rebuilt every Sunday.\n\n"
      f"- [This week's guide]({URL}): {len(week)} events read from {len(hosts)} calendars; every listing links to its source page.\n"
      f"- [Directory as a list]({URL}PV_GAYS_MASTER_LIST.md): every place in the directory with its seahorse score (1 to 5, how queer, not how good).\n"
      f"- [Directory as CSV]({URL}pv_gays_master_list.csv)\n"
      f"- [La guía en español]({URL}es/): the same week and directory in Spanish.\n"
      f"- [Lesbian Puerto Vallarta]({URL}lesbian/): where queer women go, this week's women's events, and the men-only places "
      f"to skip ([en español]({URL}es/lesbianas/)).\n"
      + "".join(f"- [{t}]({e}): {d} ([en español]({s}))\n" for t, e, s, d in TP.summary())
      + "".join(f"- [Guide: {g['en']['title']}]({GD.url_of(g, 'en')}): {g['en']['desc']} ([en español]({GD.url_of(g, 'es')}))\n" for g in GD.load())
      + f"- [Send us your events]({URL}submit/): one email with a calendar's link to {SU.ADDRESS}, and we read it every week ([en español]({URL}es/enviar/)).\n"
      + "\n"
      "## Notes\n\n- Event times are Puerto Vallarta local time (UTC-6, no daylight saving).\n"
      "- Seahorses rate how queer a place or event is: 5 is a gay bar, drag show or community space; 1 has no queer angle.\n"
      "- Check the linked source before you go; venues change plans.\n")
    if CFG.get("domain"):
        w("CNAME", CFG["domain"] + "\n")
    elif os.path.exists(os.path.join(DOCS, "CNAME")):
        os.remove(os.path.join(DOCS, "CNAME"))
    # favicon: the seahorse from the page, pink on night
    w("favicon.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#0b0a0f"/>'
      '<g transform="translate(4 0)"><path fill="#FF2D6F" fill-rule="evenodd" d="M9 3C11 1.2 14.2 1.4 15.4 3.6L20.6 4.6C21.4 4.8 21.4 5.9 20.6 6.1L15.6 7.2C15.4 8.6 14.6 9.8 13.6 10.6C16.4 12 17.6 14.8 17 17.8C16.4 20.6 14 22.6 11.4 23.4C10.2 23.8 9.6 24.8 10.2 25.8C10.8 26.8 12.4 26.8 13 25.8C13.4 25.2 14.4 25.4 14.4 26.2C14.4 28.4 12.2 29.8 10 29.4C7.4 29 6.2 26.4 7 24.2C7.6 22.6 8.8 21.6 9.8 20.6C11.2 19.2 11.4 17 10 15.6C8.6 14.2 7.4 12.4 7.6 10.4L6 9.2C5.4 8.8 5.8 7.8 6.6 8L7.8 8.2C7.6 6.2 7.8 4.2 9 3ZM12.2 4.2A1.1 1.1 0 1 0 12.21 4.2Z"/></g></svg>')
    print("card thumbnails:", card_thumbs())
    asyncio.run(og_image(len(week), len(hosts)))
    import share_cards
    share_cards.build()  # never stops the week's build; tools/republish.py has the check
    print("site files ->", DOCS, "| url", URL)


async def og_image(n, hosts):
    from playwright.async_api import async_playwright
    sky = open(os.path.join(DOCS, "skyline.svg"), encoding="utf-8").read()
    page_html = f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Hanken+Grotesk:wght@500;700&family=Cormorant+Garamond:ital,wght@1,500&display=swap" rel="stylesheet">
<style>
html,body{{margin:0}} .og{{width:1200px;height:630px;background:#0b0a0f;color:#f6efe4;position:relative;overflow:hidden;font-family:"Hanken Grotesk",sans-serif}}
.k{{position:absolute;left:72px;top:70px;font:700 18px/1 "Hanken Grotesk";letter-spacing:.24em;text-transform:uppercase;color:#FF2D6F}}
h1{{position:absolute;left:66px;top:104px;margin:0;font:400 196px/.9 Anton,sans-serif;letter-spacing:.01em}} h1 span{{color:#FF2D6F}}
.d{{position:absolute;left:72px;top:318px;font:500 italic 44px/1.1 "Cormorant Garamond",serif;color:#f6efe4}}
.n{{position:absolute;left:72px;top:392px;font:500 24px/1.4 "Hanken Grotesk";color:#d9d2c7;max-width:640px}} .n b{{font:400 30px Anton;color:#f6efe4;letter-spacing:.02em}}
.sky{{position:absolute;left:0;right:0;bottom:0;height:300px;opacity:.5}} .sky svg{{width:100%;height:100%}}
.sky .occlude path{{fill:#0b0a0f}} .sky .ink{{stroke:#f6efe4;stroke-opacity:.6}}
</style></head><body><div class="og"><div class="sky">{sky}</div>
<div class="k">Your queer week in Puerto Vallarta</div><h1>PV <span>GAYS</span></h1>
<div class="d">{WK.label()}</div>
<div class="n"><b>{n}</b> events this week from {hosts} calendars, plus the bars, beaches and community groups.</div></div></body></html>"""
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1200, "height": 630})
        await pg.set_content(page_html, wait_until="networkidle")
        await pg.evaluate("document.fonts.ready")
        await pg.locator(".og").screenshot(path=os.path.join(DOCS, "og.png"))
        await b.close()


if __name__ == "__main__":
    main()
