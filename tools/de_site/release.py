import argparse
import csv
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from tools.de_site import build as B, copy as C  # noqa: E402


def add(site):
    for d in B.OWNED_DIRS:
        if not os.path.isdir(os.path.join(ROOT, d)):
            raise ValueError(f"{d}: Delaware output missing")
        if os.path.lexists(os.path.join(site, d)):
            raise ValueError(f"{d}: already exists in the release artifact")
    home = B.HOME_RE.search(B.read(os.path.join(ROOT, "index.html"))).group(0)
    terms = B.TERMS_RE.search(B.read(os.path.join(ROOT, "terms", "index.html"))).group(0)
    llms = B.read(os.path.join(ROOT, "llms.txt"))
    start = llms.index(C.LLMS_HEAD + "\n")
    end = llms.index(C.LLMS_END + "\n", start) + len(C.LLMS_END + "\n")
    llms_block = llms[start:end] + "\n"
    urls = [u for u in B.sitemap_entries(B.read(os.path.join(ROOT, "sitemap.xml"))) if B.is_de_url(u[0])]

    current = {p: B.read(os.path.join(site, p)) for p in B.SHARED}
    result = {}
    if B.HOME_RE.search(current["index.html"]) or current["index.html"].count(B.HOME_ANCHOR) != 1:
        raise ValueError("index.html: expected one Washington section and no existing Delaware section")
    result["index.html"] = current["index.html"].replace(B.HOME_ANCHOR, home + B.HOME_ANCHOR, 1)
    if home not in result["index.html"]:
        raise ValueError("index.html: Delaware section differs")
    result["terms/index.html"] = B.edit_terms(current["terms/index.html"])
    if terms not in result["terms/index.html"]:
        raise ValueError("terms/index.html: Delaware section differs")
    committed_terms = B.read(os.path.join(ROOT, "terms", "index.html"))
    release_terms = result["terms/index.html"]
    if committed_terms.count(B.TERMS_PUBLISHED_NEW) != 1:
        raise ValueError("terms/index.html: committed zero-value sentence differs")
    if release_terms.count(B.TERMS_PUBLISHED_OLD) == 1 and B.TERMS_PUBLISHED_NEW not in release_terms:
        release_terms = release_terms.replace(B.TERMS_PUBLISHED_OLD, B.TERMS_PUBLISHED_NEW, 1)
    elif release_terms.count(B.TERMS_PUBLISHED_NEW) != 1 or B.TERMS_PUBLISHED_OLD in release_terms:
        raise ValueError("terms/index.html: release zero-value sentence differs")
    result["terms/index.html"] = release_terms
    with open(os.path.join(ROOT, B.CSV_REL), encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{B.CSV_REL}: no Delaware rows")
    districts = {r["de_districtcode"] for r in rows}
    result["llms.txt"] = B.edit_llms(current["llms.txt"], len(districts), len(rows))
    if llms_block not in result["llms.txt"]:
        raise ValueError("llms.txt: Delaware block differs")
    old_sm = current["sitemap.xml"]
    if any(B.is_de_url(u) for u, _ in B.sitemap_entries(old_sm)):
        raise ValueError("sitemap.xml: Delaware URLs already exist")
    result["sitemap.xml"] = B.edit_sitemap(old_sm, [u for u, _ in urls], urls[0][1])

    for d in B.OWNED_DIRS:
        dst = os.path.join(site, d)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copytree(os.path.join(ROOT, d), dst)
    for p, text in result.items():
        with open(os.path.join(site, p), "w", encoding="utf-8", newline="") as f:
            f.write(text)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Add checked Delaware files to the release artifact without replacing existing content.")
    ap.add_argument("--site", required=True)
    args = ap.parse_args()
    try:
        add(args.site)
    except (OSError, ValueError, AttributeError, IndexError) as e:
        print(f"Delaware release artifact FAILED: {e}", file=sys.stderr)
        sys.exit(1)
