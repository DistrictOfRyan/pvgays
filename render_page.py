import sys, asyncio
from playwright.async_api import async_playwright
SITE = sys.argv[1]; OUT = sys.argv[2]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        errs = []
        for name, vp in [("desktop", {"width": 1440, "height": 900}), ("mobile", {"width": 390, "height": 844})]:
            pg = await b.new_page(viewport=vp, device_scale_factor=1)
            pg.on("console", lambda m: errs.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
            pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
            await pg.goto("file:///" + SITE.replace("\\", "/"), wait_until="networkidle")
            await pg.add_style_tag(content="html{scroll-behavior:auto!important}")
            await pg.wait_for_timeout(3600)
            await pg.screenshot(path=f"{OUT}/preview-{name}.png")
            h = await pg.evaluate("document.body.scrollHeight")
            for i, sel in enumerate(["#week", "#agenda", "#new", "#score", "#directory", "#deep", "#calendar", "#history", "#sources"]):
                await pg.evaluate(f"window.scrollTo(0, document.querySelector('{sel}').getBoundingClientRect().top + window.scrollY - document.querySelector('.topbar').offsetHeight - 16)")
                await pg.wait_for_timeout(250)
                await pg.screenshot(path=f"{OUT}/{name}-{i}-{sel[1:]}.png")
            print(name, "height", h)
        print("console:", errs[:20] or "clean")
        await b.close()
asyncio.run(main())
