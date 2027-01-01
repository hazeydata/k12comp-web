import argparse
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from tools.wa_site import build as B, copy as C  # noqa: E402


def insert(text, anchor, block, label):
    if text.count(anchor) != 1 or block in text:
        raise ValueError(f"{label}: expected one insertion point and no existing Washington block")
    result = text.replace(anchor, block + anchor, 1)
    if result.replace(block + anchor, anchor, 1) != text:
        raise ValueError(f"{label}: existing content changed")
    return result


def add(site):
    for d in B.OWNED_DIRS:
        if not os.path.isdir(os.path.join(ROOT, d)):
            raise ValueError(f"{d}: Washington output missing")
        if os.path.lexists(os.path.join(site, d)):
            raise ValueError(f"{d}: already exists in the release artifact")

    home = B.HOME_RE.search(B.read(os.path.join(ROOT, "index.html"))).group(0)
    terms = B.TERMS_RE.search(B.read(os.path.join(ROOT, "terms", "index.html"))).group(0)
    llms = B.read(os.path.join(ROOT, "llms.txt"))
    start = llms.index(C.LLMS_HEAD + "\n")
    end = llms.index(C.LLMS_END + "\n", start) + len(C.LLMS_END + "\n")
    llms_block = llms[start:end] + "\n"
    urls = [u for u in B.sitemap_entries(B.read(os.path.join(ROOT, "sitemap.xml"))) if B.is_wa_url(u[0])]

    current = {p: B.read(os.path.join(site, p)) for p in B.SHARED}
    result = {}
    result["index.html"] = insert(current["index.html"], '<section class="section" aria-labelledby="how">', home, "index.html")
    result["terms/index.html"] = insert(current["terms/index.html"], "<h2>Shown as published</h2>", terms, "terms/index.html")
    old_llms = current["llms.txt"]
    lines = old_llms.splitlines(keepends=True)
    if llms_block in old_llms or len(lines) < 2:
        raise ValueError("llms.txt: unexpected content or existing Washington block")
    result["llms.txt"] = "".join(lines[:-1]) + "\n" + llms_block + lines[-1]

    old_sm = current["sitemap.xml"]
    entries = B.sitemap_entries(old_sm)
    if any(B.is_wa_url(u) for u, _ in entries):
        raise ValueError("sitemap.xml: Washington URLs already exist")
    history = [f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in entries if B.rel_of(u) == B.HISTORY_REL]
    if len(history) != 1:
        raise ValueError("sitemap.xml: expected one NJ history entry")
    result["sitemap.xml"] = insert(old_sm, history[0], "".join(
        f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls), "sitemap.xml")

    for d in B.OWNED_DIRS:
        dst = os.path.join(site, d)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copytree(os.path.join(ROOT, d), dst)
    for p, text in result.items():
        with open(os.path.join(site, p), "w", encoding="utf-8", newline="") as f:
            f.write(text)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Add checked Washington files to the release artifact without replacing existing content.")
    ap.add_argument("--site", required=True)
    args = ap.parse_args()
    try:
        add(args.site)
    except (OSError, ValueError, AttributeError) as e:
        print(f"Washington release artifact FAILED: {e}", file=sys.stderr)
        sys.exit(1)
