#!/usr/bin/env python
"""Nothing public names who runs the site. Scans every tracked or about-to-be-tracked file, docs/ included.

The names to look for live in social/private_names.txt, which is never committed: one regular expression per line, and a
line starting with "code:" is looked for only in code and notes (a first name can also be a performer's). A missing list
fails, so the check can't pass by looking for nothing. Added 2026-12-24.

    python tools/check_anonymous.py      exit 0 = clean, 1 = a match, 2 = no list to check against
"""
import os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = (".py", ".js", ".md", ".css", ".txt", "template.html", "blocklist.json", ".toml", ".yml")


def main():
    p = os.path.join(ROOT, "social", "private_names.txt")
    if not os.path.exists(p):
        print("no social/private_names.txt, so there is nothing to check against")
        return 2
    lines = [x.strip() for x in open(p, encoding="utf-8") if x.strip() and not x.startswith("#")]
    every = re.compile("|".join(x for x in lines if not x.startswith("code:")), re.I)
    code = re.compile("|".join([x[5:].strip() for x in lines if x.startswith("code:")] or ["$^"]))
    files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True).stdout.decode("utf-8").split("\0")
    bad = n = 0
    for f in sorted({x for x in files if x}):
        try:
            s = open(os.path.join(ROOT, f), encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        n += 1
        in_code = f.endswith(CODE) and not f.startswith("docs/")
        for rx in (every, code) if in_code else (every,):
            m = rx.search(s)
            if m:
                bad += 1
                print("NAMED  %s line %d" % (f, s.count("\n", 0, m.start()) + 1))
                break
    print("anonymous check: %d files read, %d name the owner" % (n, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
