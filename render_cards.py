"""Render cards/cards.html to one PNG per card and record what the browser measured (cards/fit.json).
  python render_cards.py
"""
import json, os, pathlib, asyncio
from playwright.async_api import async_playwright
HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "cards"
NAMES = ["01-cover", "02-monday", "03-tuesday", "04-wednesday", "05-thursday", "06-friday", "07-saturday", "08-sunday", "09-closing"]
MEASURE = r"""() => {
  const out = [];
  for (const c of document.querySelectorAll('.card')) {
    const cr = c.getBoundingClientRect(), probs = [];
    const texts = c.querySelectorAll('h1,h2,h3,p,.where,.tm,.tag,.dates,.eyebrow,.dd,.dow,.meta,footer,.legend,.send,.fine');
    for (const el of texts) {
      const r = el.getBoundingClientRect();
      if (r.width === 0) continue;
      if (r.left < cr.left + 40 || r.right > cr.right - 40 || r.top < cr.top + 100 || r.bottom > cr.bottom - 30)
        probs.push(`outside safe area: ${el.className || el.tagName} "${el.textContent.trim().slice(0, 40)}"`);
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflow !== 'visible')
        probs.push(`clipped: ${el.textContent.trim().slice(0, 40)}`);
    }
    // blocks must not overlap each other, the header or the footer
    const blocks = [...c.querySelectorAll('header,.ev,footer,.eotw,.legend,.lede,.wm,.big,.fine,.send')].map(e => [e, e.getBoundingClientRect()]);
    for (let i = 0; i < blocks.length; i++) for (let j = i + 1; j < blocks.length; j++) {
      const [a, ra] = blocks[i], [b, rb] = blocks[j];
      if (a.contains(b) || b.contains(a)) continue;
      if (ra.top < rb.bottom - 1 && rb.top < ra.bottom - 1 && ra.left < rb.right && rb.left < ra.right)
        probs.push(`overlap: ${a.className || a.tagName} / ${b.className || b.tagName}`);
    }
    // everything inside an event block stays inside that block, clear of its border
    for (const ev of c.querySelectorAll('.ev,.eotw')) {
      const er = ev.getBoundingClientRect(), pad = ev.classList.contains('top') || ev.classList.contains('eotw') ? 12 : 0;
      for (const el of ev.querySelectorAll('.tm b,.tm small,h2,h3,.where,p,.meta,.sh,.src')) {
        const r = el.getBoundingClientRect();
        if (r.left < er.left + pad || r.right > er.right - pad || r.bottom > er.bottom - (pad ? 8 : 0))
          probs.push(`outside its block: ${el.className || el.tagName} "${el.textContent.trim().slice(0, 30)}"`);
      }
    }
    // the Top pick tag must sit on the border, clear of the text inside
    for (const t of c.querySelectorAll('.ev.top .tag,.eotw .tag')) {
      const tr = t.getBoundingClientRect(), box = t.parentElement.getBoundingClientRect();
      const first = t.parentElement.querySelector('h2,h3,.tm').getBoundingClientRect();
      if (!(tr.top < box.top + 2 && tr.bottom > box.top - 2)) probs.push('tag not on the border');
      if (tr.bottom > first.top - 4) probs.push('tag touches the title');
    }
    const evs = [...c.querySelectorAll('.ev')].map(e => ({id: e.dataset.id, top: e.classList.contains('top'), y: Math.round(e.getBoundingClientRect().top - cr.top)}));
    out.push({id: c.id, w: Math.round(cr.width), h: Math.round(cr.height), problems: probs, events: evs,
              text: c.innerText});
  }
  return out;
}"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1200, "height": 1400}, device_scale_factor=1)
        await pg.goto((OUT / "cards.html").as_uri())
        await pg.wait_for_load_state("networkidle")
        await pg.evaluate("document.fonts.ready.then(() => true)")
        fonts = await pg.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")
        fit = await pg.evaluate(MEASURE)
        for i, c in enumerate(await pg.query_selector_all(".card")):
            await c.screenshot(path=str(OUT / f"pv-gays-{NAMES[i]}.png"))
        await b.close()
    json.dump({"fonts": sorted(set(fonts)), "cards": fit}, open(OUT / "fit.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for c in fit:
        print(c["id"], c["w"], c["h"], len(c["problems"]), c["problems"][:4])
    print("fonts:", sorted(set(fonts)))

asyncio.run(main())
