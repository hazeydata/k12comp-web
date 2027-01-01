import argparse
import json
import os
import re
import sys

from . import copy as C
from . import data as D
from . import render as R

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OWNED_DIRS = ("wa", "api/v1/wa", "data/wa")
CSV_REL = "data/wa/wa-superintendent-2025-26.csv"
SHARED = ("index.html", "terms/index.html", "llms.txt", "sitemap.xml")
HOME_ANCHOR = '<section class="section" aria-labelledby="illinois">'
HOME_RE = re.compile(r'<section class="section" aria-labelledby="washington">.*?</section>\n', re.S)
TERMS_ANCHOR_RE = re.compile(r'<section class="il-terms" aria-labelledby="illinois-data">.*?</section>', re.S)
TERMS_RE = re.compile(r'<section class="wa-terms" aria-labelledby="washington-data">.*?</section>', re.S)
IL_LLMS_END = "(End of Illinois section.)\n\n"
SM_HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
SM_URL = re.compile(r"<url><loc>([^<]+)</loc><lastmod>(\d{4}-\d\d-\d\d)</lastmod></url>\n")
HISTORY_REL = "nj/history/index.html"


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def home_section(n):
    return (f'<section class="section" aria-labelledby="washington"><h2 id="washington">{R.esc(C.HOME_H2)}</h2>'
            f'<p>{R.credit_html(C.HOME_TEXT)}<a href="/wa/">{R.esc(C.HOME_LINK)}</a></p></section>\n')


def strip_home(t):
    return HOME_RE.sub("", t)


def edit_home(t, n):
    t = strip_home(t)
    if t.count(HOME_ANCHOR) != 1:
        raise D.BuildError("/: no single Illinois section to anchor the Washington link")
    return t.replace(HOME_ANCHOR, home_section(n) + HOME_ANCHOR, 1)


def terms_section():
    lic = f'<a href="{C.CC_URL}">Creative Commons Attribution License (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/)</a>'
    attr = R.attribution_html().replace('<p class="note wa-attribution">', "<p>", 1)
    return (f'<section class="wa-terms" aria-labelledby="{C.TERMS_ANCHOR}"><h2 id="{C.TERMS_ANCHOR}">{R.esc(C.TERMS_H2)}</h2>'
            + attr + f"<p>{R.credit_html(C.COVERAGE_NOTICE)}</p></section>")


def strip_terms(t):
    return TERMS_RE.sub("", t)


def edit_terms(t):
    t = strip_terms(t)
    m = TERMS_ANCHOR_RE.search(t)
    if not m or len(TERMS_ANCHOR_RE.findall(t)) != 1:
        raise D.BuildError("/terms/: no single Illinois data section to anchor the Washington section")
    return t[:m.end()] + terms_section() + t[m.end():]


def llms_block(n, rows):
    return C.LLMS_HEAD + "\n" + "".join(line.format(n=n, rows=rows) + "\n" for line in C.LLMS_LINES) + C.LLMS_END + "\n\n"


def strip_llms(t):
    if IL_LLMS_END not in t:
        raise D.BuildError("llms.txt: Illinois section end marker not found")
    i = t.index(IL_LLMS_END) + len(IL_LLMS_END)
    rest = t[i:]
    if rest.startswith(C.LLMS_HEAD + "\n"):
        end = rest.index(C.LLMS_END + "\n\n") + len(C.LLMS_END) + 2
        rest = rest[end:]
    return t[:i] + rest


def edit_llms(t, n, rows):
    t = strip_llms(t)
    i = t.index(IL_LLMS_END) + len(IL_LLMS_END)
    return t[:i] + llms_block(n, rows) + t[i:]


def rel_of(url):
    p = url[len(C.SITE):].lstrip("/")
    return p + "index.html" if p == "" or p.endswith("/") else p


def is_wa_url(url):
    return url.startswith(C.SITE + "/wa/")


def sitemap_entries(t):
    if not t.startswith(SM_HEAD) or not t.endswith("</urlset>\n"):
        raise D.BuildError("sitemap.xml is not in the expected format")
    body = t[len(SM_HEAD):-len("</urlset>\n")]
    entries = SM_URL.findall(body)
    if "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in entries) != body:
        raise D.BuildError("sitemap.xml has an entry in an unexpected format")
    return entries


def render_sitemap(entries):
    return SM_HEAD + "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in entries) + "</urlset>\n"


def strip_sitemap(t):
    return [(u, d) for u, d in sitemap_entries(t) if not is_wa_url(u)]


def edit_sitemap(t, wa_urls, lastmod):
    keep = strip_sitemap(t)
    out = sorted(keep + [(u, lastmod) for u in wa_urls], key=lambda e: (rel_of(e[0]) == HISTORY_REL, rel_of(e[0])))
    if [e for e in out if not is_wa_url(e[0])] != keep:
        raise D.BuildError("existing sitemap entries would be reordered; refusing")
    return render_sitemap(out)


def strip_shared(rel, t):
    if rel == "index.html":
        return strip_home(t)
    if rel == "terms/index.html":
        return strip_terms(t)
    if rel == "llms.txt":
        return strip_llms(t)
    if rel == "sitemap.xml":
        return render_sitemap(strip_sitemap(t))
    return t


def outputs(site_root, model):
    chrome = R.Chrome(site_root)
    out = {"wa/index.html": R.hub_page(chrome, model), "wa/wa.css": R.WA_CSS}
    for d in model.order:
        out[d.rel] = R.district_page(chrome, d)
        out[d.json_rel] = R.district_json(d, model.pin)
    out["api/v1/wa/index.json"] = R.api_index_json(model)
    out["api/v1/wa/index.html"] = R.api_index_page(chrome, model)
    out[CSV_REL] = R.csv_text(model.rows)
    n = len(model.districts)
    shared = {
        "index.html": edit_home(read(os.path.join(site_root, "index.html")), n),
        "terms/index.html": edit_terms(read(os.path.join(site_root, "terms", "index.html"))),
        "llms.txt": edit_llms(read(os.path.join(site_root, "llms.txt")), n, len(model.rows)),
        "sitemap.xml": edit_sitemap(read(os.path.join(site_root, "sitemap.xml")),
                                    [C.SITE + C.HUB_PATH] + [C.SITE + d.path for d in model.order], model.pin["build_date"]),
    }
    return out, shared


def existing_owned(site_root):
    found = set()
    for d in OWNED_DIRS:
        for dp, _, fns in os.walk(os.path.join(site_root, *d.split("/"))):
            for f in fns:
                found.add(os.path.relpath(os.path.join(dp, f), site_root).replace(os.sep, "/"))
    return found


def run(site_root=ROOT, data_dir=None, check=False, pin_path=None, manual_path=None):
    model, _ = D.load(data_dir, pin_path, manual_path)
    out, shared = outputs(site_root, model)
    want = {**out, **shared}
    stale = []
    for rel, text in sorted(want.items()):
        p = os.path.join(site_root, *rel.split("/"))
        cur = read(p) if os.path.exists(p) else None
        if cur != text:
            stale.append(rel)
            if not check:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
    extra = sorted(existing_owned(site_root) - set(out))
    stale += [f"(remove) {r}" for r in extra]
    if not check:
        for r in extra:
            os.remove(os.path.join(site_root, *r.split("/")))
        for d in OWNED_DIRS:
            base = os.path.join(site_root, *d.split("/"))
            for dp, dns, fns in sorted(os.walk(base), reverse=True):
                if not dns and not fns and os.path.isdir(dp):
                    os.rmdir(dp)
    rep = {**model.counts(), "owned_files": len(out), "sitemap_urls": shared["sitemap.xml"].count("<url>"), "stale": len(stale)}
    return rep, stale


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the K12Comp Washington pages (K12-WA-SITE-001). See docs/wa-site.md.")
    ap.add_argument("--data-dir", required=True, help="directory holding the pinned OSPI workbook and CCD zip")
    ap.add_argument("--site", default=ROOT)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if any Washington output is missing or stale")
    a = ap.parse_args(argv)
    try:
        rep, stale = run(a.site, a.data_dir, a.check)
    except D.BuildError as e:
        print(f"wa_site build FAILED: {e}", file=sys.stderr)
        return 2
    print(json.dumps(rep, indent=1, sort_keys=True))
    for s in stale:
        print(("stale: " if a.check else "written: ") + s)
    return 1 if a.check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
