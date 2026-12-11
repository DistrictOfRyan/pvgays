# Pointing pvgays.com at the site

pvgays.com had no registration record at Verisign (the .com registry) on 2026-12-11, so it was free to buy that day.

## 1. Buy it

Namecheap: https://www.namecheap.com/domains/registration/results/?domain=pvgays.com
Skip the add-ons (hosting, email, site builder). WHOIS privacy is free at Namecheap, so leave it on.

## 2. DNS records (Namecheap: Domain List, Manage, Advanced DNS)

Delete the parking records Namecheap adds by default, then add:

| Type  | Host | Value                    |
|-------|------|--------------------------|
| A     | @    | 185.199.108.153          |
| A     | @    | 185.199.109.153          |
| A     | @    | 185.199.110.153          |
| A     | @    | 185.199.111.153          |
| CNAME | www  | districtofryan.github.io. |

These are GitHub Pages' published addresses (docs.github.com, "Managing a custom domain for your GitHub Pages site").

## 3. Switch the site over (the fleet does this once the records resolve)

1. In site.json set "url" to "https://pvgays.com/" and "domain" to "pvgays.com".
2. python site_files.py (writes docs/CNAME and rebuilds the sitemap and robots.txt), then python build_site.py.
3. Commit and push, then: gh api -X PUT repos/DistrictOfRyan/pvgays/pages -f cname=pvgays.com
4. When GitHub reports the certificate is ready: gh api -X PUT repos/DistrictOfRyan/pvgays/pages -F https_enforced=true
5. Update the Instagram and Facebook links to https://pvgays.com.
