"""Build the Illinois pages into the site tree (K12-IL-SITE-001). See docs/il-site.md.

    python3 -m tools.il_site.build --data-dir .il-inputs              # the two pinned CSVs in a directory
    python3 -m tools.il_site.build --k12comp-repo <k12comp-clone>   # git show <pinned commit>:data/<file>
    add --check to write nothing and exit 1 if any IL output or shared-file edit is missing or stale.

Writes (and owns) every file under il/ (including the IL-only stylesheet il/il.css), api/v1/il/ and data/il/; files there that the build no longer produces are removed. In the shared
files it adds only: an Illinois link section on / (before "How it works"), an "Illinois data" section on /terms/ (after "Use of the
data"), an Illinois block at the top of llms.txt, and the IL URLs in sitemap.xml. Each shared edit is stripped and re-inserted, so a
second run changes no byte and the NJ text around it is never touched (AC 11). Nothing under nj/ is read except /nj/'s page chrome.

Placement notes: the llms.txt block goes first, not last, because tools/nj_fte_marks.py keeps its NJ "Partial FTE" line as the file's
last line (an appended IL block would make `nj_fte_marks.py --check` stale and its --write duplicate the line). The sitemap keeps the
order tools/nj_indexing.py writes (by file path, /nj/history/ last), so `nj_indexing.py --check` stays clean.
"""
import argparse
import json
import os
import re
import sys

from . import copy as C
from . import data as D
from . import render as R

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OWNED_DIRS = ("il", "api/v1/il", "data/il")
SUP_CSV = "data/il/il-superintendent-contract.csv"
TSS_CSV = "data/il/il-teacher-salary-study.csv"
CSS_REL = "il/il.css"  # the IL-only stylesheet (render.il_css); owned and checked like every other IL output, so stale removal keeps it
HOME_ANCHOR = '<section class="section" aria-labelledby="how">'
HOME_RE = re.compile(r'<section class="section" aria-labelledby="illinois">.*?</section>\n', re.S)
TERMS_ANCHOR_RE = re.compile(r"<h2>Use of the data</h2><p>.*?</p>", re.S)
TERMS_RE = re.compile(r'<section class="il-terms" aria-labelledby="illinois-data">.*?</section>', re.S)
SM_HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
SM_URL = re.compile(r"<url><loc>([^<]+)</loc><lastmod>(\d{4}-\d\d-\d\d)</lastmod></url>\n")
HISTORY_REL = "nj/history/index.html"


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


# ---------- shared files: strip (undo) and add ----------
def strip_home(t):
    return HOME_RE.sub("", t)


def edit_home(t, n):
    t = strip_home(t)
    if t.count(HOME_ANCHOR) != 1:
        raise D.BuildError("/: no single 'How it works' section to anchor the Illinois link")
    return t.replace(HOME_ANCHOR, C.HOME_SECTION.format(n=n) + HOME_ANCHOR, 1)


def terms_section():
    return (f'<section class="il-terms" aria-labelledby="{C.TERMS_ANCHOR}"><h2 id="{C.TERMS_ANCHOR}">{R.esc(C.TERMS_SECTION_H2)}</h2>'
            + "".join(f"<p>{R.esc(p)}</p>" for p in C.TERMS_SECTION_PS) + "</section>")


def strip_terms(t):
    return TERMS_RE.sub("", t)


def edit_terms(t):
    t = strip_terms(t)
    m = TERMS_ANCHOR_RE.search(t)
    if not m or len(TERMS_ANCHOR_RE.findall(t)) != 1:
        raise D.BuildError("/terms/: no single 'Use of the data' paragraph")
    return t[:m.end()] + terms_section() + t[m.end():]


def llms_block(n):
    return C.LLMS_HEAD + "\n" + "".join(line.format(n=n) + "\n" for line in C.LLMS_LINES) + C.LLMS_END + "\n\n"


def strip_llms(t):
    if t.startswith(C.LLMS_HEAD + "\n"):
        end = t.index(C.LLMS_END + "\n\n") + len(C.LLMS_END) + 2
        return t[end:]
    return t


def edit_llms(t, n):
    return llms_block(n) + strip_llms(t)


def rel_of(url):
    p = url[len(C.SITE):].lstrip("/")
    return p + "index.html" if p == "" or p.endswith("/") else p


def is_il_url(url):
    return url.startswith(C.SITE + "/il/")


def strip_sitemap(t):
    if not t.startswith(SM_HEAD) or not t.endswith("</urlset>\n"):
        raise D.BuildError("sitemap.xml is not in the expected format")
    body = t[len(SM_HEAD):-len("</urlset>\n")]
    entries = SM_URL.findall(body)
    if "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in entries) != body:
        raise D.BuildError("sitemap.xml has an entry in an unexpected format")
    return [(u, d) for u, d in entries if not is_il_url(u)]


def edit_sitemap(t, il_urls, lastmod):
    keep = strip_sitemap(t)
    allx = keep + [(u, lastmod) for u in il_urls]
    key = lambda e: (rel_of(e[0]) == HISTORY_REL, rel_of(e[0]))  # noqa: E731  (tools/nj_indexing.py sitemap order)
    out = sorted(allx, key=key)
    if [e for e in out if not is_il_url(e[0])] != keep:
        raise D.BuildError("existing sitemap entries are not in tools/nj_indexing.py order; refusing to reorder NJ entries")
    return SM_HEAD + "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in out) + "</urlset>\n"


# ---------- the build ----------
def outputs(site_root, model, pin):
    """{rel: text} of every IL-owned file plus the four shared files in their final form."""
    chrome = R.Chrome(site_root)
    n = len(model.districts)
    names = [d.name for d in model.districts.values()]
    dups = {x for x in names if names.count(x) > 1}
    out = {"il/index.html": R.hub_page(chrome, model), CSS_REL: R.il_css()}
    for d in model.order:
        out[d.rel] = R.district_page(chrome, d, dups)
        out[f"api/v1/il/{d.leaid}.json"] = R.district_json(d)
    out["api/v1/il/index.json"] = R.api_index_json(model)
    out["api/v1/il/index.html"] = R.api_index_page(chrome, model)
    out[SUP_CSV] = R.csv_text(D.SUP_CSV_COLS, model.sup_rows)
    out[TSS_CSV] = R.csv_text(D.TSS_CSV_COLS, model.tss_rows)
    shared = {}
    shared["index.html"] = edit_home(read(os.path.join(site_root, "index.html")), n)
    shared["terms/index.html"] = edit_terms(read(os.path.join(site_root, "terms", "index.html")))
    shared["llms.txt"] = edit_llms(read(os.path.join(site_root, "llms.txt")), n)
    il_urls = [C.SITE + C.HUB_PATH] + [C.SITE + d.path for d in model.order]
    shared["sitemap.xml"] = edit_sitemap(read(os.path.join(site_root, "sitemap.xml")), il_urls, pin["build_date"])
    return out, shared


def existing_owned(site_root):
    found = set()
    for d in OWNED_DIRS:
        base = os.path.join(site_root, *d.split("/"))
        for dp, _, fns in os.walk(base):
            for f in fns:
                found.add(os.path.relpath(os.path.join(dp, f), site_root).replace(os.sep, "/"))
    # api/v1/il is inside api/v1, never inside il/; il/ walk above also would not reach it
    return found


def run(site_root=ROOT, data_dir=None, k12comp_repo=None, pin_path=None, check=False):
    pin = D.load_pin(pin_path)
    model, _raw = D.load(pin, data_dir=data_dir, k12comp_repo=k12comp_repo)  # sha256 verified before parsing
    out, shared = outputs(site_root, model, pin)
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
            for dp, dns, fns in sorted(os.walk(os.path.join(site_root, *d.split("/"))), reverse=True):
                if not dns and not fns and os.path.isdir(dp):
                    os.rmdir(dp)
    c = model.counts()
    rep = {"pin_commit": pin["k12comp_commit"], "inputs_sha256": pin["files"], **c,
           "district_pages": sum(1 for r in out if re.fullmatch(r"il/[a-z0-9-]+-\d{7}/index\.html", r)),
           "api_files": sum(1 for r in out if re.fullmatch(r"api/v1/il/\d{7}\.json", r)),
           "sitemap_urls": shared["sitemap.xml"].count("<url>"), "stale": len(stale)}
    return rep, stale


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--data-dir", help="directory holding il-superintendent_contract.csv and il-teacher_salary_study.csv")
    src.add_argument("--k12comp-repo", help="clone of hazeydata/k12comp holding the pinned commit (read with git show)")
    ap.add_argument("--site", default=ROOT, help="site tree to write (default: this repo)")
    ap.add_argument("--pin", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if any IL output is missing or stale")
    a = ap.parse_args(argv)
    try:
        rep, stale = run(a.site, a.data_dir, a.k12comp_repo, a.pin, a.check)
    except D.BuildError as e:
        print(f"il_site build FAILED: {e}", file=sys.stderr)
        return 2
    print(json.dumps(rep, indent=1, sort_keys=True))
    verb = "stale" if a.check else "written"
    print(f"{len(stale)} files {verb}" + "".join(f"\n  {s}" for s in stale[:20]) + (f"\n  ... and {len(stale) - 20} more" if len(stale) > 20 else ""))
    return 1 if a.check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
