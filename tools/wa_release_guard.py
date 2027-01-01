import argparse
import csv
import html
import io
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.wa_site import build as B  # noqa: E402
from tools.wa_site import copy as C  # noqa: E402
from tools.wa_site import data as D  # noqa: E402

BASE = "a82910e2c0bbe55e13b349e886e64b451d4d0376"
SHARED = B.SHARED
JEKYLL_EXCLUDE = {"docs", "tests", "tools", "Gemfile", "Gemfile.lock", "node_modules", "vendor"}
DE_PATHS = re.compile(r"de/index\.html|de/de\.css|de/[a-z0-9-]+-(?:\d{7}|\d+-unmatched)/index\.html"
                      r"|api/v1/de/\d{7}\.json|api/v1/de/unmatched/[a-z0-9-]+-\d+\.json|api/v1/de/index\.json"
                      r"|api/v1/de/index\.html|data/de/de-superintendent-average-salary-2024-25\.csv")
WA_PATHS = re.compile(r"wa/index\.html|wa/wa\.css|wa/[a-z0-9-]+-(?:\d{7}|unmatched)/index\.html|api/v1/wa/\d{7}\.json"
                      r"|api/v1/wa/unmatched/[a-z0-9-]+\.json|api/v1/wa/index\.json|api/v1/wa/index\.html"
                      r"|data/wa/wa-superintendent-2025-26\.csv")
RAW_EXT = (".xlsx", ".xls", ".xlsm", ".xlsb", ".accdb", ".mdb")
DROPPED_HEADERS = ("Location Code", "Building Location Name", "Sex", "Hispanic", "Race", "Highest Degree", "Cert Yrs Exp",
                   "Last Name", "First Name")
NAME_COLS = (3, 17, 19, 20)
INDEX_KEYS = frozenset({"count", "files", "state", "coverage_notice", "wa_attribution", "license", "source_url"})
INDEX_FILE_KEYS = frozenset({"district", "nces_leaid", "page", "url"})
DISTRICT_KEYS = frozenset({"district", "nces_leaid", "state_district_id", "state", "page", "match_basis", "leaid_na_reason",
                           "rows", "coverage_notice", "wa_attribution", "license", "source_url"})
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


class GuardError(Exception):
    pass


def tokens(s):
    return re.findall(r"[^\W_]+", s.casefold())


def read(site, rel):
    with open(os.path.join(site, *rel.split("/")), "rb") as f:
        return f.read()


def published(site):
    out = []
    for dp, dns, fns in os.walk(site):
        rd = os.path.relpath(dp, site).replace(os.sep, "/")
        rd = "" if rd == "." else rd
        dns[:] = [d for d in dns if not d.startswith((".", "_")) and not (rd == "" and d in JEKYLL_EXCLUDE)]
        out += [(rd + "/" if rd else "") + f for f in fns if not f.startswith((".", "_")) and not (rd == "" and f in JEKYLL_EXCLUDE)]
    return sorted(out)


def all_files(site):
    out = []
    for dp, dns, fns in os.walk(site):
        dns[:] = [d for d in dns if d != ".git"]
        rd = os.path.relpath(dp, site).replace(os.sep, "/")
        out += [f if rd == "." else f"{rd}/{f}" for f in fns]
    return out


def git(repo, *args, data=None):
    p = subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True)
    if p.returncode != 0:
        raise GuardError(f"git {' '.join(args[:2])} failed")
    return p.stdout


def base_blobs(repo):
    ents = []
    for line in filter(None, git(repo, "ls-tree", "-r", "-z", BASE).decode().split("\0")):
        info, path = line.split("\t", 1)
        if info.split()[1] == "blob":
            ents.append((path, info.split()[2]))
    out = git(repo, "cat-file", "--batch", data="".join(s + "\n" for _, s in ents).encode())
    blobs, pos = {}, 0
    for path, sha in ents:
        nl = out.index(b"\n", pos)
        size = int(out[pos:nl].split()[2])
        blobs[path] = out[nl + 1:nl + 1 + size]
        pos = nl + 2 + size
    return blobs


def is_published(p):
    parts = p.split("/")
    return not (any(x.startswith((".", "_")) for x in parts) or parts[0] in JEKYLL_EXCLUDE)


def name_variants(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    sst = D.shared_strings(z)
    targets = D.sheet_targets(z)
    keys = set()
    n = 0
    for sheet in D.SHEETS:
        header = True
        with z.open(targets[sheet]) as f:
            for _, el in ET.iterparse(f):
                if el.tag != M + "row":
                    continue
                cells = {D.col_index(c.get("r")): D.cell_value(c, sst) for c in el.findall("m:c", NS)}
                el.clear()
                if header:
                    header = False
                    continue
                if cells.get(9) != D.TITLE:
                    continue
                n += 1
                vals = [("" if cells.get(i) is None else str(cells.get(i))) for i in NAME_COLS]
                full, last, initial, first = vals
                ft, lt, it, nt = tokens(full), tokens(last), tokens(initial), tokens(first)
                cands = [ft, nt + lt, nt + it + lt, lt + nt, lt + nt + it, lt + ft, ft + lt]
                for k in cands:
                    if len(k) >= 2:
                        keys.add(tuple(k))
    if not keys or not n:
        raise GuardError("no superintendent names loaded; refusing a vacuous name scan")
    return frozenset(keys), n


NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def name_hits(keys, text):
    t = tokens(text)
    mx = max(len(k) for k in keys)
    found = 0
    for i in range(len(t)):
        for j in range(i + 2, min(len(t), i + mx) + 1):
            if tuple(t[i:j]) in keys:
                found += 1
                break
    return found


def flat(h):
    return html.unescape(re.sub(r"<[^>]+>", "", h))


def visible(h):
    parts = re.findall(r"<script[^>]*>(.*?)<\/script>", h, re.S)
    h2 = re.sub(r"<script[^>]*>.*?<\/script>", " ", h, flags=re.S)
    parts += re.findall(r'=\s*"([^"]*)"', h2)
    parts.append(re.sub(r"<[^>]+>", " ", h2))
    return html.unescape("\n".join(parts))


def wa_sections(site):
    idx = read(site, "index.html").decode()
    terms = read(site, "terms/index.html").decode()
    llms = read(site, "llms.txt").decode()
    h = B.HOME_RE.search(idx)
    t = B.TERMS_RE.search(terms)
    l = None
    if C.LLMS_HEAD + "\n" in llms and C.LLMS_END in llms:
        a = llms.index(C.LLMS_HEAD + "\n")
        l = llms[a:llms.index(C.LLMS_END, a)]
    return {"index.html#washington": html.unescape(h.group(0)) if h else None,
            "terms/index.html#washington-data": html.unescape(t.group(0)) if t else None,
            "llms.txt (Washington block)": l}


def run(site, data_dir, repo=ROOT, log=print, manual_path=None):
    hits = []
    pin = D.load_pin()
    raw = D.read_inputs(pin, data_dir)
    log(f"pin: {len(raw)} inputs match pin.json")
    model = D.build_model(pin, raw, manual_path)
    out, shared = B.outputs(site, model)
    for rel, text in sorted({**out, **shared}.items()):
        p = os.path.join(site, *rel.split("/"))
        if not os.path.isfile(p) or read(site, rel) != text.encode("utf-8"):
            hits.append(f"{rel}: differs from a fresh build of the pinned inputs")
    for r in sorted(B.existing_owned(site) - set(out)):
        hits.append(f"{r}: stale Washington file the build does not produce")
    log(f"build: {len(out) + len(shared)} files compared")

    blobs = base_blobs(repo)
    base_pub = {p for p in blobs if is_published(p)}
    for p in all_files(site):
        if "raw" in p.split("/") or p.lower().endswith(RAW_EXT):
            hits.append(f"{p}: raw file or raw/ directory in the tree")
    pub = published(site)
    for p in pub:
        if p.startswith(("wa/", "wa", "api/v1/wa", "data/wa")) and p not in base_pub:
            if not WA_PATHS.fullmatch(p):
                hits.append(f"{p}: path not on the Washington allowlist")
        elif DE_PATHS.fullmatch(p):
            continue
        elif p not in base_pub:
            hits.append(f"{p}: unexpected published path (not in the base commit and not a Washington path)")
    wa_files = [p for p in pub if WA_PATHS.fullmatch(p)]
    hits += [f"{m}: Washington output missing" for m in sorted(set(out) - set(wa_files))]
    log(f"paths: {len(pub)} published files, {len(wa_files)} Washington files")

    for p in sorted(blobs):
        f = os.path.join(site, *p.split("/"))
        if not os.path.isfile(f):
            hits.append(f"{p}: base file missing")
            continue
        now = read(site, p)
        if p in SHARED:
            t = now.decode("utf-8")
            from tools.de_site import build as DEB
            now = B.strip_shared(p, DEB.strip_shared(p, t)).encode("utf-8")
        if p not in base_pub and p not in SHARED:
            continue
        if now != blobs[p]:
            hits.append(f"{p}: differs from base {BASE[:8]}" + (" outside the Washington and Illinois additions" if p in SHARED else ""))
    log(f"base: {len(blobs)} base files checked")

    for rel in wa_files:
        if not rel.endswith(".json"):
            continue
        try:
            doc = json.loads(read(site, rel))
        except ValueError:
            hits.append(f"{rel}: invalid JSON")
            continue
        if rel.endswith("index.json"):
            bad = set(doc) - INDEX_KEYS
            for e in doc.get("files", []):
                bad |= set(e) - INDEX_FILE_KEYS
        else:
            bad = set(doc) - DISTRICT_KEYS
            for r in doc.get("rows", []):
                bad |= set(r) - set(D.ROW_FIELDS)
        hits += [f"{rel}: JSON key {k!r} not on the allowlist" for k in sorted(bad)]

    rows = list(csv.reader(io.StringIO(read(site, B.CSV_REL).decode(), newline="")))
    if not rows or tuple(rows[0]) != D.CSV_FIELDS:
        hits.append(f"{B.CSV_REL}: header differs from the CSV allowlist")
    else:
        ai = D.CSV_FIELDS.index("wa_attribution")
        if len(rows) - 1 != len(model.rows):
            hits.append(f"{B.CSV_REL}: {len(rows) - 1} rows, expected {len(model.rows)}")
        for r in rows[1:]:
            if len(r) != len(D.CSV_FIELDS) or r[ai] != C.ATTRIBUTION:
                hits.append(f"{B.CSV_REL}: a row lacks the attribution line")
                break

    keys, n_rows = name_variants(raw[D.OSPI])
    districts = {d.name for d in model.districts.values()}
    overlaps = set()
    scan = [(rel, read(site, rel).decode("utf-8")) for rel in wa_files]
    for rel, text in scan:
        t = visible(text) if rel.endswith(".html") else text
        if name_hits(keys, t) or name_hits(keys, rel.replace("-", " ").replace("/", " ")):
            allowed = [d for d in districts if d in t or D.slugify(d) in rel]
            stripped = t
            for d in allowed:
                stripped = stripped.replace(d, " ")
            rel_ok = any(D.slugify(d) in rel for d in allowed)
            if name_hits(keys, stripped) or (name_hits(keys, rel.replace("-", " ").replace("/", " ")) and not rel_ok):
                hits.append(f"{rel}: superintendent person name in output")
            else:
                overlaps.update(allowed)
        for h in DROPPED_HEADERS:
            if h in text:
                hits.append(f"{rel}: dropped column header {h!r} in output")
    for rel, sec in wa_sections(site).items():
        if sec is None:
            hits.append(f"{rel}: Washington section missing")
        elif name_hits(keys, sec):
            hits.append(f"{rel}: superintendent person name in a shared file")
    log(f"names: {len(wa_files)} Washington files scanned against name variants from {n_rows} superintendent rows; "
        f"district-name overlaps: {sorted(overlaps)}")

    for rel in wa_files:
        if rel.endswith(".css"):
            continue
        text = read(site, rel).decode("utf-8")
        if rel.endswith(".csv"):
            continue
        body = flat(text)
        if C.ATTRIBUTION not in body:
            hits.append(f"{rel}: attribution line missing")
        if rel.endswith(".html") and (C.CC_URL not in text or C.OSPI_URL not in text):
            hits.append(f"{rel}: licence or source link missing")
        if rel.endswith(".html") and flat(B.R.credit_html(C.COVERAGE_NOTICE)) not in body:
            hits.append(f"{rel}: pay-and-benefits notice missing")
        if re.search(r'"@type":\s*"Person"', text):
            hits.append(f"{rel}: Person object in output")
    for rel, sec in wa_sections(site).items():
        if sec is not None and rel != "index.html#washington" and C.ATTRIBUTION not in flat(sec):
            hits.append(f"{rel}: attribution line missing")
    llms = wa_sections(site)["llms.txt (Washington block)"]
    if llms is not None and (C.CC_URL not in llms or C.OSPI_URL not in llms):
        hits.append("llms.txt (Washington block): licence or source URL missing")
    for rel in wa_files:
        text = read(site, rel).decode("utf-8", "replace")
        if re.search("/" + "workspace/|file:|/" + "home/" + "box", text):
            hits.append(f"{rel}: box path or file URL in published output")
        if re.search(r"(?i)ospi[^\"']*logo|logo[^\"']*ospi", text):
            hits.append(f"{rel}: OSPI logo reference")
    hits += host_hits(site, wa_files, blobs)
    return hits


def external_hosts(text):
    text = html.unescape(text).replace("\\/", "/")
    found = set()
    for m in re.finditer(r"""(?i)https?://([^\s/"'<>?#&\\]+)""", text):
        found.add(m.group(1).lower())
    for m in re.finditer(r"""(?i)(?:href|src|action)\s*=\s*["']//([^/"'<>?#]+)""", text):
        found.add(m.group(1).lower())
    return found


def host_hits(site, wa_files, blobs):
    pattern_files = [(p, read(site, p).decode("utf-8")) for p in wa_files]
    pattern_files += [(p, t) for p, t in wa_sections(site).items() if t is not None]
    sm = read(site, "sitemap.xml").decode("utf-8")
    pattern_files.append(("sitemap.xml (Washington)", "\n".join(u for u, _ in B.sitemap_entries(sm) if B.is_wa_url(u))))
    existing = set()
    for p, raw in blobs.items():
        if is_published(p):
            try:
                existing.update(external_hosts(raw.decode("utf-8")))
            except UnicodeDecodeError:
                continue
    allowed = existing - {"ospi.k12.wa.us"}
    hits = []
    for p, text in pattern_files:
        # K12-WA-SITE-001 amendment: OSPI is allowed only as the official CC BY 4.0 workbook or homepage link.
        text = text.replace(C.OSPI_URL, "")
        text = re.sub(
            r"(?<![^\s\"'<>()\[\],=])" + re.escape(C.OSPI_HOME_URL) + r"(?![^\s\"'<>()\[\],])",
            "", text)
        for h in sorted(external_hosts(text) - allowed):
            hits.append(f"{p}: external host {h} is not allowed")
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fail-closed release guard for the Washington pages (K12-WA-SITE-001). Never deploys.")
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--site", default=ROOT)
    ap.add_argument("--repo", default=ROOT)
    a = ap.parse_args(argv)
    try:
        hits = run(a.site, a.data_dir, a.repo)
    except (GuardError, D.BuildError, OSError, ValueError, KeyError) as e:
        print(f"WA GUARD ERROR: {type(e).__name__}: {e}")
        return 2
    for h in hits[:200]:
        print("HIT", h)
    print(f"wa_release_guard: {len(hits)} hit(s): " + ("FAIL" if hits else "PASS"))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
