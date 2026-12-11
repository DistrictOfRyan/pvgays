import json, sys, os, re
base = os.path.dirname(os.path.abspath(__file__))
def load(p):
    with open(os.path.join(base, p), encoding="utf-8") as f: return json.load(f)
mode = sys.argv[1]
if mode == "master":
    d = load("data/pv_master.json"); ok = [e for e in d if e.get("sources")]
    print(len(d), len(ok)); sys.exit(0 if len(ok) >= 150 and len(ok) == len(d) else 1)
if mode == "named":
    d = load("data/pv_master.json"); names = " | ".join(e["name"].lower() for e in d)
    need = ["diablo", "dadd", "catrina", "community"]
    miss = [n for n in need if n not in names]; print("missing:", miss); sys.exit(1 if miss else 0)
if mode == "sources":
    s = load("data/pv_sources.json"); ok = [x for x in s if x.get("url") and x.get("method")]
    print(len(ok)); sys.exit(0 if len(ok) >= 30 else 1)
if mode == "breadth":
    d = load("data/pv_master.json"); cats = {e["category"] for e in d}
    bars = [e for e in d if e["category"].lower() in ("gay bars", "bars", "bars & clubs", "bars and clubs", "nightlife")]
    print(len(cats), len(bars), len(d)); sys.exit(0 if len(cats) >= 8 and len(bars) < 0.4 * len(d) else 1)
if mode == "obscure":
    d = load("data/pv_master.json"); ob = [e for e in d if e.get("obscure") and e.get("sources")]
    print(len(ob)); sys.exit(0 if len(ob) >= 25 else 1)
if mode == "catrina":
    # Client hard rule: La Catrina Cantina is never labeled a gay bar. Check its own record, its section,
    # every hand-written copy file, and its row in the exported list. Neighbors' text doesn't count against it.
    bad = []
    d = load("data/pv_master.json")
    cat = [e for e in d if "catrina" in e["name"].lower()]
    if not cat: bad.append("missing")
    for e in cat:
        txt = " ".join(str(e.get(k) or "") for k in ("name", "description", "when", "score_reason", "queer_level_reason", "category", "section", "subcategory", "orig_category")).lower()
        if re.search(r"gay bar", txt): bad.append("record text")
        if e["section"].lower() in ("gay bars", "bars", "bars & clubs", "nightlife"): bad.append("section")
    for p in ["template.html", "app.js", "build_site.py", "data/deep_picks.json"]:
        t = open(os.path.join(base, p), encoding="utf-8").read().lower()
        if "catrina" in t: bad.append(p + " mentions catrina")
    for line in open(os.path.join(base, "docs/PV_GAYS_MASTER_LIST.md"), encoding="utf-8").read().lower().split("\n- **"):
        if "catrina" in line.split("\n")[0] and re.search(r"gay bar", line.split("sources:")[0]): bad.append("md export")
    print("catrina records:", len(cat), "bad:", bad); sys.exit(1 if bad else 0)
if mode == "mockup":
    t = open(os.path.join(base, "docs/index.html"), encoding="utf-8").read()
    ok = "<svg" in t and "seahorse" in t.lower() and os.path.exists(os.path.join(base, "site/preview-desktop.png"))
    print(ok); sys.exit(0 if ok else 1)
if mode == "links":
    # Outside check: fetch every cited URL live right now (not a cached file).
    sys.path.insert(0, base)
    import linkcheck
    r = linkcheck.main()
    ok = r["total"] >= 150 and r["dead"] == 0 and r["ok"] / r["total"] >= 0.9
    sys.exit(0 if ok else 1)
