"""Fail-closed release guard for the Delaware pages (K12-DE-SITE-001). It never deploys.

    python3 tools/de_release_guard.py --data-dir <dir> [--site .]

Exit 0 only when every check ran and found nothing; 1 on any hit; 2 when a check could not run.
"""
import argparse
import csv
import html
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from tools.de_site import build as B  # noqa: E402
from tools.de_site import copy as C  # noqa: E402
from tools.de_site import data as D  # noqa: E402

BASE = "a2629b6570331f4cf21ddeff84f5d50438548098"
SHARED = B.SHARED
JEKYLL_EXCLUDE = {"docs", "tests", "tools", "Gemfile", "Gemfile.lock", "node_modules", "vendor"}
DE_PATHS = re.compile(r"de/index\.html|de/de\.css|de/[a-z0-9-]+-(?:\d{7}|\d+-unmatched)/index\.html"
                      r"|api/v1/de/\d{7}\.json|api/v1/de/unmatched/[a-z0-9-]+-\d+\.json|api/v1/de/index\.json"
                      r"|api/v1/de/index\.html|data/de/de-superintendent-average-salary-2024-25\.csv")
RAW_EXT = (".xlsx", ".xls", ".xlsm", ".xlsb", ".accdb", ".mdb")
INPUT_NAMES = set(D.INPUTS)
COMMON_KEYS = frozenset({"measure_type", "notice", "de_attribution", "license", "dataset_url", "portal_terms_url", "source_url"})
DISTRICT_KEYS = COMMON_KEYS | {"district", "de_districtcode", "nces_leaid", "state_district_id", "state", "page",
                               "match_basis", "leaid_na_reason", "rows"}
INDEX_KEYS = COMMON_KEYS | {"count", "files", "state"}
INDEX_FILE_KEYS = frozenset({"district", "de_districtcode", "nces_leaid", "page", "url"})
DROPPED = D.NEVER + ("schoolcode", "organization", "staff_type", "staff_category", "subgroup")
CUR_URL = None
ALLOWED_DE_URLS = None
PROHIBITED = (
    re.compile(r"superintendent contracts?", re.I),
    re.compile(r"\bcontracts? file\b", re.I),
    re.compile(r"\b(current|latest) (school )?year\b", re.I),
    re.compile(r"(?<!CCD )2025-26|2026-27"),
    re.compile(r"\b(rank|ranked|ranking|median)\b", re.I),
    re.compile(r"\bsuppress", re.I),
    re.compile(r"\bheadcount\b", re.I),
    re.compile(r"CC[\s -]*BY|creativecommons\.org/licenses/by", re.I),
    re.compile(r'"@type":\s*"Person"'),
    re.compile(r"(?i)(delaware|ddoe)[^\"'<>]{0,20}logo|logo[^\"'<>]{0,20}(delaware|ddoe)"),
)
INDIVIDUAL = re.compile(r"\bindividual (person'?s )?(salary|salaries|pay|compensation|contract)", re.I)


class GuardError(Exception):
    pass


def read(site, rel):
    with open(os.path.join(site, *rel.split("/")), "rb") as f:
        return f.read()


def all_files(site):
    out = []
    for dp, dns, fns in os.walk(site):
        dns[:] = [d for d in dns if d != ".git"]
        for f in fns:
            out.append(os.path.relpath(os.path.join(dp, f), site).replace(os.sep, "/"))
    return sorted(out)


def is_published(p):
    parts = p.split("/")
    return not (any(x.startswith((".", "_")) for x in parts) or parts[0] in JEKYLL_EXCLUDE)


def published(site):
    return [p for p in all_files(site) if is_published(p)]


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


def flat(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h))).strip()


def visible(h):
    h = re.sub(r"<script[^>]*>.*?</script>", " ", h, flags=re.S)
    return flat(h)


def de_sections(site):
    idx = read(site, "index.html").decode()
    terms = read(site, "terms/index.html").decode()
    llms = read(site, "llms.txt").decode()
    h = B.HOME_RE.search(idx)
    t = B.TERMS_RE.search(terms)
    l = None
    if C.LLMS_HEAD + "\n" in llms and C.LLMS_END in llms:
        a = llms.index(C.LLMS_HEAD + "\n")
        l = llms[a:llms.index(C.LLMS_END, a) + len(C.LLMS_END)]
    return {"index.html#delaware": h.group(0) if h else None,
            "terms/index.html#delaware-data": t.group(0) if t else None,
            "llms.txt (Delaware block)": l}


def urls_in(text):
    text = html.unescape(text).replace("\\/", "/")
    return set(m.group(0).rstrip(".,;)") for m in re.finditer(r"""(?i)https?://[^\s"'<>]+""", text))


def hosts_in(text):
    return set(re.sub(r"(?i)^https?://", "", u).split("/")[0].lower() for u in urls_in(text))


def claim_hits(rel, text):
    hits = []
    stripped = text.replace(C.NOTICE, " ").replace(html.escape(C.NOTICE), " ").replace(json.dumps(C.NOTICE)[1:-1], " ")
    for m in INDIVIDUAL.finditer(stripped):
        hits.append(f"{rel}: individual-salary claim outside the required notice: {m.group(0)!r}")
    for p in PROHIBITED:
        for m in p.finditer(text):
            hits.append(f"{rel}: prohibited claim or content {m.group(0)!r}")
    return hits


def run(site, data_dir, repo=ROOT, log=print):
    hits = []
    pin = D.load_pin()
    raw = D.read_inputs(pin, data_dir)
    log(f"pin: {len(raw)} inputs match pin.json")
    model = D.build_model(pin, raw)
    out, shared = B.outputs(site, model)
    for rel, text in sorted({**out, **shared}.items()):
        p = os.path.join(site, *rel.split("/"))
        if not os.path.isfile(p) or read(site, rel) != text.encode("utf-8"):
            hits.append(f"{rel}: differs from a fresh build of the pinned inputs")
    for r in sorted(B.existing_owned(site) - set(out)):
        hits.append(f"{r}: stale Delaware file the build does not produce")
    log(f"build: {len(out) + len(shared)} files compared")

    blobs = base_blobs(repo)
    base_pub = {p for p in blobs if is_published(p)}
    for p in all_files(site):
        if "raw" in p.split("/") or p.lower().endswith(RAW_EXT) or os.path.basename(p) in INPUT_NAMES:
            hits.append(f"{p}: raw input file or raw/ directory in the tree")
        if p not in blobs and os.path.getsize(os.path.join(site, p)) > 1024 * 1024:
            hits.append(f"{p}: new file over 1 MB")
    pub = published(site)
    for p in pub:
        if p.startswith(("de/", "de", "api/v1/de", "data/de")) and p not in base_pub:
            if not DE_PATHS.fullmatch(p):
                hits.append(f"{p}: path not on the Delaware allowlist")
        elif p not in base_pub:
            hits.append(f"{p}: unexpected published path (not in the base commit and not a Delaware path)")
    de_files = [p for p in pub if DE_PATHS.fullmatch(p)]
    hits += [f"{m}: Delaware output missing" for m in sorted(set(out) - set(de_files))]
    log(f"paths: {len(pub)} published files, {len(de_files)} Delaware files")

    same = 0
    for p in sorted(blobs):
        f = os.path.join(site, *p.split("/"))
        if not os.path.isfile(f):
            hits.append(f"{p}: base file missing")
            continue
        now = read(site, p)
        if p in SHARED:
            now = B.strip_shared(p, now.decode("utf-8")).encode("utf-8")
        elif p not in base_pub:
            if p.startswith(("tools/", "tests/", "docs/", ".github/")):
                continue
        if now != blobs[p]:
            hits.append(f"{p}: differs from base {BASE[:8]}" + (" outside the Delaware additions" if p in SHARED else ""))
        else:
            same += 1
    log(f"base: {len(blobs)} base files checked, {same} identical after removing the Delaware additions")

    src = {str(r["districtcode"]): r for r in D.read_rows(raw[D.DE])}
    for rel in de_files:
        if not rel.endswith(".json"):
            continue
        try:
            doc = json.loads(read(site, rel))
        except ValueError:
            hits.append(f"{rel}: invalid JSON")
            continue
        if doc.get("measure_type") != D.MEASURE or doc.get("notice") != C.NOTICE:
            hits.append(f"{rel}: measure_type or notice missing")
        if doc.get("de_attribution") != C.ATTRIBUTION:
            hits.append(f"{rel}: attribution line missing")
        if rel.endswith("index.json"):
            bad = set(doc) - INDEX_KEYS
            for e in doc.get("files", []):
                bad |= set(e) - INDEX_FILE_KEYS
        else:
            bad = set(doc) - DISTRICT_KEYS
            for r in doc.get("rows", []):
                bad |= set(r) - set(D.ROW_FIELDS)
                s = src.get(r.get("de_districtcode"))
                if s is None:
                    hits.append(f"{rel}: row is not a selected source row")
                    continue
                for k, f in D.NUMERIC.items():
                    want = s.get(f) if s.get(f) not in (None, "") else None
                    if r.get(k) != want:
                        hits.append(f"{rel}: {k} differs from the DDOE source")
                if r.get("district") != s["district"] or r.get("school_year") != "2024-25":
                    hits.append(f"{rel}: district or school_year differs from the source")
        hits += [f"{rel}: JSON key {k!r} not on the allowlist" for k in sorted(bad)]

    rows = list(csv.reader(io.StringIO(read(site, B.CSV_REL).decode(), newline="")))
    if not rows or tuple(rows[0]) != D.CSV_FIELDS:
        hits.append(f"{B.CSV_REL}: header differs from the CSV allowlist")
    else:
        if len(rows) - 1 != len(model.rows):
            hits.append(f"{B.CSV_REL}: {len(rows) - 1} rows, expected {len(model.rows)}")
        idx = {c: i for i, c in enumerate(D.CSV_FIELDS)}
        for row in rows[1:]:
            if row[idx["de_attribution"]] != C.ATTRIBUTION or row[idx["measure_type"]] != D.MEASURE:
                hits.append(f"{B.CSV_REL}: attribution or measure_type missing on a row")
            s = src.get(row[idx["de_districtcode"]])
            if s is None:
                hits.append(f"{B.CSV_REL}: row is not a selected source row")
                continue
            for k, f in D.NUMERIC.items():
                if row[idx[k]] != (s.get(f) or ""):
                    hits.append(f"{B.CSV_REL}: {k} differs from the DDOE source")

    for rel in de_files:
        if rel.endswith(".css"):
            continue
        text = read(site, rel).decode("utf-8")
        body = flat(text) if rel.endswith(".html") else text
        if C.ATTRIBUTION not in body and C.ATTRIBUTION not in text:
            hits.append(f"{rel}: attribution line missing")
        if rel.endswith(".html"):
            if C.NOTICE not in visible(text):
                hits.append(f"{rel}: average-pay notice missing from visible text")
            if C.DATASET_URL not in text or C.TERMS_URL not in text:
                hits.append(f"{rel}: dataset or portal terms URL missing")
            if "average" not in visible(text).lower():
                hits.append(f"{rel}: page does not label the data as average")
        if rel.endswith(".json") and (C.DATASET_URL not in text or C.TERMS_URL not in text):
            hits.append(f"{rel}: dataset or portal terms URL missing")
        hits += claim_hits(rel, text)
        for fld in D.NEVER:
            if re.search(r'\b' + fld + r'\b', text):
                hits.append(f"{rel}: dropped field {fld} appears")
        if re.search("/" + "workspace/|file:|/" + "home/" + "box", text):
            hits.append(f"{rel}: box path or file URL in published output")

    secs = de_sections(site)
    for rel, sec in secs.items():
        if sec is None:
            hits.append(f"{rel}: Delaware section missing")
            continue
        if rel != "index.html#delaware" and C.ATTRIBUTION not in flat(sec):
            hits.append(f"{rel}: attribution line missing")
        if rel != "index.html#delaware" and C.NOTICE not in flat(sec):
            hits.append(f"{rel}: average-pay notice missing")
        hits += claim_hits(rel, sec)
    if secs["index.html#delaware"] and "average" not in secs["index.html#delaware"].lower():
        hits.append("index.html#delaware: home-page link does not say average")
    if secs["terms/index.html#delaware-data"] and C.TERMS_AS_IS not in flat(secs["terms/index.html#delaware-data"]):
        hits.append("terms/index.html#delaware-data: as-is statement missing")
    llms = read(site, "llms.txt").decode()
    if not llms.rstrip("\n").splitlines()[-1].startswith("Partial FTE:"):
        hits.append("llms.txt: the NJ Partial FTE line is not last")

    existing_hosts = set()
    for p, b in blobs.items():
        if is_published(p):
            try:
                existing_hosts.update(hosts_in(b.decode("utf-8")))
            except UnicodeDecodeError:
                continue
    allowed_urls = {pin["sources"][D.DE], C.DATASET_URL, C.TERMS_URL}
    scan = [(p, read(site, p).decode("utf-8")) for p in de_files]
    scan += [(k, v) for k, v in secs.items() if v is not None]
    sm = read(site, "sitemap.xml").decode()
    scan.append(("sitemap.xml (Delaware)", "\n".join(u for u, _ in B.sitemap_entries(sm) if B.is_de_url(u))))
    for p, text in scan:
        for u in sorted(urls_in(text.replace(",", " "))):
            host = re.sub(r"(?i)^https?://", "", u).split("/")[0].lower()
            if host in existing_hosts or host == "k12comp.com":
                continue
            if u in allowed_urls or u.rstrip("/") in {a.rstrip("/") for a in allowed_urls}:
                continue
            if host == "nces.ed.gov" and u == C.CCD_URL:
                continue
            hits.append(f"{p}: external URL {u} is not allowed")
    log(f"content: {len(de_files)} Delaware files and {len(secs)} shared sections scanned")
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fail-closed release guard for the Delaware pages (K12-DE-SITE-001). Never deploys.")
    ap.add_argument("--data-dir", default=os.environ.get("K12_DE_DATA_DIR"), required=False)
    ap.add_argument("--site", default=ROOT)
    ap.add_argument("--repo", default=ROOT)
    a = ap.parse_args(argv)
    try:
        hits = run(a.site, a.data_dir, a.repo)
    except (GuardError, D.BuildError, OSError) as e:
        print(f"de_release_guard could not run: {e}", file=sys.stderr)
        return 2
    for h in hits:
        print("HIT: " + h)
    print(f"de_release_guard: {len(hits)} hits")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
