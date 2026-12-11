"""Move the site to its own domain once DNS points at GitHub Pages.

  python tools/switch_domain.py check      exit 0 when the apex and www both resolve to GitHub Pages
  python tools/switch_domain.py switch     check, then set site.json, rebuild, push, and set the Pages custom domain
  python tools/switch_domain.py https      turn on Enforce HTTPS once GitHub has issued the certificate
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOMAIN = "pvgays.com"
REPO = "DistrictOfRyan/pvgays"
GH_IPS = {"185.199.108.153", "185.199.109.153", "185.199.110.153", "185.199.111.153"}


PUBLIC_DNS = ("8.8.8.8", "1.1.1.1")


def _lookup(name, server):
    """IPv4 answers for name from one public resolver (the local ISP resolver can hold the
    registrar's parking page for hours after the records change)."""
    try:
        out = subprocess.run(["nslookup", name, server], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return set()
    _, _, answer = out.partition("Name:")
    return set(re.findall(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", answer))


def resolves():
    ok = True
    for server in PUBLIC_DNS:
        apex, www = _lookup(DOMAIN, server), _lookup("www." + DOMAIN, server)
        good = bool(apex) and apex <= GH_IPS and bool(www) and www <= GH_IPS
        ok = ok and good
        print(server, "apex", sorted(apex), "| www", sorted(www), "| ok" if good else "| not yet")
    return ok


def run(*cmd):
    print("$", " ".join(cmd))
    subprocess.check_call(list(cmd), cwd=HERE)


def switch():
    if not resolves():
        raise SystemExit(1)
    cfg_p = os.path.join(HERE, "site.json")
    cfg = json.load(open(cfg_p, encoding="utf-8"))
    cfg.update(url="https://%s/" % DOMAIN, domain=DOMAIN)
    json.dump(cfg, open(cfg_p, "w", encoding="utf-8"), indent=1)
    run(sys.executable, "build_site.py")
    run(sys.executable, "site_files.py")
    run("git", "add", "site.json", "docs", "tools/switch_domain.py")
    run("git", "commit", "-q", "-m", "Serve the site at %s" % DOMAIN)
    run("git", "push", "origin", "HEAD:main")
    run("gh", "api", "-X", "PUT", "repos/%s/pages" % REPO, "-f", "cname=%s" % DOMAIN)


def https():
    d = json.loads(subprocess.check_output(["gh", "api", "repos/%s/pages" % REPO], cwd=HERE))
    print("cname", d.get("cname"), "| cert", (d.get("https_certificate") or {}).get("state"), "| enforced", d.get("https_enforced"))
    if (d.get("https_certificate") or {}).get("state") != "approved":
        raise SystemExit(1)
    run("gh", "api", "-X", "PUT", "repos/%s/pages" % REPO, "-F", "https_enforced=true")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "check":
        sys.exit(0 if resolves() else 1)
    {"switch": switch, "https": https}[cmd]()
