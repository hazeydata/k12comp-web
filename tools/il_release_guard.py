"""Fail-closed publish guard and leak check for the Illinois pages (K12-IL-SITE-001, AC 19). It never deploys.

    python3 tools/il_release_guard.py --data-dir .il-inputs [--site .]
    python3 tools/il_release_guard.py --k12comp-repo <k12comp-clone> [--site .]

Exit 0 only when every check ran and found nothing; 1 on any hit; 2 when a check could not run (that is a failure too).
Checks, all on the published tree (what GitHub Pages serves: dot/underscore paths and the Jekyll excludes are skipped):
  pin        both IL inputs match pin.json sha256 before anything else is read (AC 1);
  build      the IL files and the four shared-file edits equal a fresh build from the pinned inputs (AC 2-8, 13-14);
  paths      IL paths are explicitly allowlisted (il/ including the IL-only stylesheet il/il.css, api/v1/il/, data/il/); every other published file must exist in the base
             commit; any raw/ path or spreadsheet (.xlsx/.xls/.xlsm/.xlsb) anywhere in the tree is a hit (AC 19);
  nj         every base-commit file is still there and byte-identical, except the four shared files, which must equal the base once the
             IL additions are stripped (AC 11-12);
  json_keys  IL JSON keys are on an explicit allowlist; a name-column key is a hit (AC 9, 13);
  csv        IL CSV headers equal the published column lists (no name column), every row carries the ISBE notice and every source cell
             is verbatim (AC 4, 8, 10);
  names      0 hits for any superintendent name variant (full name, first last, first middle last, last first, last first middle) in
             every published IL file, path and shared file; 0 name-column identifiers in published files; and every word on an IL page or
             in IL JSON is a word of the published (non-name) source values or the build's own copy, so a planted name fails (AC 9);
  notice     the ISBE notice and self-report note on every IL page, JSON file and CSV row, in the /terms/ IL section and the llms.txt
             IL block; 0 "CC BY" / creativecommons.org/licenses/by claims in any IL output or IL section (AC 10, 15).
"""
import argparse
import ast
import csv
import html
import io
import json
import os
import re
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from tools.il_site import build as B  # noqa: E402
from tools.il_site import copy as C  # noqa: E402
from tools.il_site import data as D  # noqa: E402
from tools.wa_site import build as WB  # noqa: E402

BASE = "91e6dc350ed82dd1334f7995983a33bb2d75af04"  # k12comp-web main before K12-IL-SITE-001
SHARED = ("index.html", "terms/index.html", "llms.txt", "sitemap.xml")
JEKYLL_EXCLUDE = {"docs", "tests", "tools", "Gemfile", "Gemfile.lock", "node_modules", "vendor"}
IL_PATHS = re.compile(r"il/index\.html|il/il\.css|il/[a-z0-9-]+-\d{7}/index\.html|api/v1/il/\d{7}\.json|api/v1/il/index\.json"
                      r"|api/v1/il/index\.html|data/il/il-superintendent-contract\.csv|data/il/il-teacher-salary-study\.csv")
IL_ROOTS = ("il/", "api/v1/il/", "data/il/")
WA_PATHS = re.compile(r"wa/index\.html|wa/[a-z0-9-]+-(?:\d{7}|unmatched)/index\.html|api/v1/wa/\d{7}\.json"
                      r"|api/v1/wa/unmatched/[a-z0-9-]+\.json|api/v1/wa/index\.json|api/v1/wa/index\.html"
                      r"|data/wa/wa-superintendent-2025-26\.csv|wa/wa\.css")
DE_PATHS = re.compile(r"de/index\.html|de/de\.css|de/[a-z0-9-]+-(?:\d{7}|\d+-unmatched)/index\.html"
                      r"|api/v1/de/\d{7}\.json|api/v1/de/unmatched/[a-z0-9-]+-\d+\.json|api/v1/de/index\.json"
                      r"|api/v1/de/index\.html|data/de/de-superintendent-average-salary-2024-25\.csv")
RAW_EXT = (".xlsx", ".xls", ".xlsm", ".xlsb")
CC_BY = re.compile(r"creativecommons\.org/licenses/by|\bCC[\s -]*BY\b", re.I)
NAME_COL_RE = re.compile(r"person_name|il_first_name|il_middle_name|il_last_name")
# JSON allowlist, per location (fail closed: any other key is a hit).
K_TOP = frozenset({"district", "nces_leaid", "state", "page", "isbe_district_codes", "superintendent_pay", "teacher_salary_study",
                   "sources", "terms_notice", "license", "source_citation", "self_report_note", "null_label"})
K_CODE = frozenset({"il_rcdt", "state_district_ids", "first_school_year", "last_school_year", "datasets"})
K_BLOCK = frozenset({"status", "rows"})
K_SUP_ROW = frozenset(D.SUP_JSON_COLS) | {"fte_mark"}
K_TSS_ROW = frozenset(D.TSS_JSON_COLS)
K_SRC = frozenset({"url", "sha256", "retrieved_at", "label", "dataset"})
K_INDEX = frozenset({"count", "description", "files", "state", "terms_notice", "license", "source_citation", "self_report_note"})
K_INDEX_FILE = frozenset({"district", "nces_leaid", "page", "url"})


class GuardError(Exception):
    pass


def tokens(s):
    s = unicodedata.normalize("NFKC", s).casefold()
    return re.findall(r"[^\W_]+", s)


def read_bytes(site, rel):
    with open(os.path.join(site, *rel.split("/")), "rb") as f:
        return f.read()


def published(site):
    """Relative paths GitHub Pages would serve from site (Jekyll: dot/underscore names and the excludes are skipped)."""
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
        out += [(f if rd == "." else f"{rd}/{f}") + "/" for f in dns]
    return out


def git(repo, *args, data=None):
    p = subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True)
    if p.returncode != 0:
        raise GuardError(f"git {' '.join(args[:2])} failed in {repo}")
    return p.stdout


def base_blobs(repo, base=BASE):
    """{path: bytes} of every file in the base commit (one git cat-file --batch call)."""
    listing = git(repo, "ls-tree", "-r", "-z", base).decode().split("\0")
    ents = []
    for line in filter(None, listing):
        info, path = line.split("\t", 1)
        mode, typ, sha = info.split()
        if typ == "blob":
            ents.append((path, sha))
    out = git(repo, "cat-file", "--batch", data="".join(s + "\n" for _, s in ents).encode())
    blobs, pos = {}, 0
    for path, sha in ents:
        nl = out.index(b"\n", pos)
        hdr = out[pos:nl].split()
        size = int(hdr[2])
        blobs[path] = out[nl + 1:nl + 1 + size]
        pos = nl + 1 + size + 1
    return blobs


# ---------- name material (read from the pinned superintendent file, held in memory only, never printed) ----------
class Names:
    def __init__(self, raw_sup):
        rows = list(csv.DictReader(io.StringIO(raw_sup.decode("utf-8"), newline="")))
        keys = set()
        for r in rows:
            f, m, last = tokens(r["il_first_name"]), tokens(r["il_middle_name"]), tokens(r["il_last_name"])
            for k in (tokens(r["person_name"]), f + last, f + m + last, last + f, last + f + m):
                if len(k) >= 2:
                    keys.add(tuple(k))
        if not keys:
            raise GuardError("no superintendent names loaded; refusing to run a vacuous name scan")
        self.keys = frozenset(keys)
        self.max_len = max(len(k) for k in keys)
        self.n_rows = len(rows)

    def hits(self, text):
        t = tokens(text)
        found = set()
        for i in range(len(t)):
            for j in range(i + 2, min(len(t), i + self.max_len) + 1):
                if tuple(t[i:j]) in self.keys:
                    found.add(i)
        return len(found)


def vocabulary(model, site):
    """Words allowed on IL pages and in IL JSON: words of every published (non-name) source value, the build's string constants and
    the /nj/ page chrome the IL pages reuse. Digits are always allowed."""
    v = set()
    for rows in (model.sup_rows, model.tss_rows):
        for r in rows:
            for x in r.values():
                v.update(tokens(x))
    for mod in ("copy.py", "render.py", "data.py", "build.py"):
        with open(os.path.join(ROOT, "tools", "il_site", mod), encoding="utf-8") as f:
            for n in ast.walk(ast.parse(f.read())):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    v.update(tokens(n.value))
    with open(os.path.join(site, "nj", "index.html"), encoding="utf-8") as f:
        nj = f.read()
    v.update(tokens(nj[:nj.index('<main id="main">')]))
    v.update(tokens(nj[nj.index('<footer class="site-footer">'):]))
    return frozenset(v)


def page_text(h):
    """Visible text, attribute values and JSON-LD strings of an HTML page, entity-decoded."""
    parts = []
    for body in re.findall(r"<script[^>]*>(.*?)</script>", h, re.S):
        try:
            parts += list(json_strings(json.loads(body)))
        except ValueError:
            parts.append(body)
    h2 = re.sub(r"<script[^>]*>.*?</script>", " ", h, flags=re.S)
    parts += re.findall(r'=\s*"([^"]*)"', h2)
    parts.append(re.sub(r"<[^>]+>", " ", h2))
    return html.unescape("\n".join(parts))


def json_strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from json_strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from json_strings(v)


# ---------- checks (each returns a list of hit strings) ----------
def check_paths(site, base_paths):
    hits = []
    for p in all_files(site):
        parts = p.rstrip("/").split("/")
        if "raw" in parts or p.lower().endswith(RAW_EXT):
            hits.append(f"{p}: raw file or raw/ directory in the tree")
    pub = published(site)
    for p in pub:
        if p.startswith(IL_ROOTS) or p.startswith("il"):
            if not IL_PATHS.fullmatch(p):
                hits.append(f"{p}: path not on the IL allowlist")
        elif WA_PATHS.fullmatch(p) or DE_PATHS.fullmatch(p):
            continue
        elif p not in base_paths:
            hits.append(f"{p}: unexpected published path (not in the base commit and not an IL path)")
    return hits, pub



# K12-WA-SITE-001: only these exact Washington steps may be added to the release workflow.
WA_RELEASE = ".github/workflows/release-build.yml"
WA_RELEASE_ADDITIONS = (
    ('''      - name: Fetch pinned Washington inputs (public OSPI and NCES files; hash-checked; kept outside the repo)
        run: |
          set -euo pipefail
          d="$RUNNER_TEMP/wa-inputs"
          mkdir -p "$d"
          curl -fsSL -o "$d/washington_state_school_personnel_-_school_year_2025-2026.xlsx" "https://ospi.k12.wa.us/sites/default/files/2026-02/washington_state_school_personnel_-_school_year_2025-2026.xlsx"
          curl -fsSL -o "$d/ccd_lea_029_2526_w_0a_050626.zip" "https://nces.ed.gov/ccd/data/zip/ccd_lea_029_2526_w_0a_050626.zip"
          echo "a56cb432b11c66b51106f37c5c77653d1dddd0e88c305473e55547a568b4ad65  $d/washington_state_school_personnel_-_school_year_2025-2026.xlsx" | sha256sum -c -
          echo "376539484b400c0c6d72d100766dc7acacc8725f464556062e2920b3a9b6a64c  $d/ccd_lea_029_2526_w_0a_050626.zip" | sha256sum -c -
          echo "K12_WA_DATA_DIR=$d" >> "$GITHUB_ENV"
''',
     '''      - name: Release guard and build
'''),
    ('''      - name: Washington release guard on the checked-out tree
        run: python3 tools/wa_release_guard.py --data-dir "$K12_WA_DATA_DIR"
      - name: Add the committed Washington files to the artifact
        run: python3 -m tools.wa_site.release --site "$RUNNER_TEMP/site"
''',
     '''      - uses: actions/upload-artifact@v4
'''),
)



DE_RELEASE_ADDITIONS = (
    ('      - name: Fetch pinned Delaware inputs (public DDOE and NCES files; hash-checked; kept outside the repo)\n        run: |\n          set -euo pipefail\n          d="$RUNNER_TEMP/de-inputs"\n          mkdir -p "$d"\n          curl -fsSL -o "$d/meta.json" "https://data.delaware.gov/api/views/rv4m-vy79.json"\n          python3 -c "import json,sys; sys.path.insert(0,\'.\'); from tools.de_site import data as D; D.check_metadata(json.load(open(sys.argv[1])))" "$d/meta.json"\n          rm "$d/meta.json"\n          curl -fsSL -o "$d/de-superintendent-2025.json" "https://data.delaware.gov/resource/rv4m-vy79.json?%24select=schoolyear%2Cdistrictcode%2Cdistrict%2Cschoolcode%2Corganization%2Cstaff_type%2Cstaff_category%2Cjob_classification%2Csubgroup%2Cexperience%2Ceducators_fte%2Caverage_total_salary%2Caverage_state_salary%2Caverage_local_salary%2Caverage_federal_salary&%24where=schoolyear%3D%272025%27+AND+job_classification%3D%27Superintendent%27+AND+districtcode%21%3D0+AND+schoolcode%3D0+AND+subgroup%3D%27All+Educators%27+AND+experience%3D%27ALL%27&%24order=districtcode&%24limit=50000"\n          curl -fsSL -o "$d/ccd_lea_029_2526_w_0a_050626.zip" "https://nces.ed.gov/ccd/data/zip/ccd_lea_029_2526_w_0a_050626.zip"\n          echo "7ca6206152038578dc2ac78943fb7c189d5823332e1eb2595070c47de5f9c41b  $d/de-superintendent-2025.json" | sha256sum -c -\n          echo "376539484b400c0c6d72d100766dc7acacc8725f464556062e2920b3a9b6a64c  $d/ccd_lea_029_2526_w_0a_050626.zip" | sha256sum -c -\n          echo "K12_DE_DATA_DIR=$d" >> "$GITHUB_ENV"\n',
     '      - name: Fetch pinned Washington inputs'),
    ('      - name: Delaware release guard on the checked-out tree\n        run: python3 tools/de_release_guard.py --data-dir "$K12_DE_DATA_DIR"\n      - name: Add the committed Delaware files to the artifact\n        run: python3 -m tools.de_site.release --site "$RUNNER_TEMP/site"\n',
     '      - uses: actions/upload-artifact@v4\n'),
)

def strip_de_release(text):
    present = [text.count(block + anchor) for block, anchor in DE_RELEASE_ADDITIONS]
    if not any(block in text for block, _ in DE_RELEASE_ADDITIONS):
        return text
    if present != [1] * len(DE_RELEASE_ADDITIONS):
        return text
    for block, anchor in DE_RELEASE_ADDITIONS:
        text = text.replace(block + anchor, anchor, 1)
        if block in text:
            return text
    return text


def strip_wa_release(p, raw):
    """Remove the exact Washington steps from the release workflow; leave every other byte for comparison."""
    if p != WA_RELEASE:
        return raw
    text = strip_de_release(raw.decode("utf-8"))
    present = [text.count(block + anchor) for block, anchor in WA_RELEASE_ADDITIONS]
    if not any(block in text for block, _ in WA_RELEASE_ADDITIONS):
        return raw
    if present != [1] * len(WA_RELEASE_ADDITIONS):
        return raw
    for block, anchor in WA_RELEASE_ADDITIONS:
        text = text.replace(block + anchor, anchor, 1)
        if block in text:
            return raw
    return text.encode("utf-8")


def wa_release_change_only(p, root=ROOT):
    if p != WA_RELEASE:
        return False
    f = os.path.join(root, *p.split("/"))
    if not os.path.isfile(f):
        return False
    now = read_bytes(root, p)
    stripped = strip_wa_release(p, now)
    return stripped != now and stripped == git(ROOT, "show", f"{BASE}:{p}")


def check_nj(site, blobs, base_paths):
    hits = []
    for p in sorted(base_paths):
        f = os.path.join(site, *p.split("/"))
        if not os.path.isfile(f):
            hits.append(f"{p}: base file missing (route dropped)")
            continue
        now = read_bytes(site, p)
        if p in SHARED:
            from tools.de_site import build as DEB
            now = WB.strip_shared(p, DEB.strip_shared(p, now.decode("utf-8"))).encode("utf-8")
            t = now.decode("utf-8")
            if p == "index.html":
                t = B.strip_home(t)
            elif p == "terms/index.html":
                t = B.strip_terms(t)
            elif p == "llms.txt":
                t = B.strip_llms(t)
            else:
                t = B.SM_HEAD + "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in B.strip_sitemap(t)) + "</urlset>\n"
            now = t.encode("utf-8")
        if now != blobs[p]:
            hits.append(f"{p}: differs from base {BASE[:12]}" + (" outside the IL additions" if p in SHARED else ""))
    return hits


def check_json_keys(rel, doc):
    hits = []

    def bad(keys, allowed, where):
        for k in keys:
            if k not in allowed:
                hits.append(f"{rel}: JSON key {k!r} not on the allowlist at {where}")
            if NAME_COL_RE.fullmatch(k):
                hits.append(f"{rel}: person-name column key {k!r}")

    if not isinstance(doc, dict):
        return [f"{rel}: JSON is not an object"]
    if rel.endswith("/index.json"):
        bad(doc, K_INDEX, "top")
        for e in doc.get("files", []):
            bad(e, K_INDEX_FILE, "files[]")
        return hits
    bad(doc, K_TOP, "top")
    for e in doc.get("isbe_district_codes", []):
        bad(e, K_CODE, "isbe_district_codes[]")
    for e in doc.get("sources", []):
        bad(e, K_SRC, "sources[]")
    for blk, rowkeys in (("superintendent_pay", K_SUP_ROW), ("teacher_salary_study", K_TSS_ROW)):
        b = doc.get(blk, {})
        bad(b, K_BLOCK, blk)
        for r in b.get("rows", []):
            bad(r, rowkeys, f"{blk}.rows[]")
    return hits


def check_csv(rel, raw, cols, src_rows):
    hits = []
    try:
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8"), newline="")))
    except (UnicodeDecodeError, csv.Error) as e:
        return [f"{rel}: not parseable CSV ({e})"]
    if not rows or tuple(rows[0]) != cols:
        return [f"{rel}: header differs from the published column list"]
    if any(NAME_COL_RE.fullmatch(h) for h in rows[0]):
        hits.append(f"{rel}: person-name column in the header")
    body = rows[1:]
    if len(body) != len(src_rows):
        hits.append(f"{rel}: {len(body)} rows, source has {len(src_rows)}")
    ti = cols.index(D.TERMS_COL)
    for i, (r, s) in enumerate(zip(body, src_rows)):
        if len(r) != len(cols):
            hits.append(f"{rel}: row {i} has {len(r)} fields")
            continue
        if r[ti] != C.TERMS_NOTICE:
            hits.append(f"{rel}: row {i} lacks the ISBE notice")
        for j, c in enumerate(cols):
            if c != D.TERMS_COL and r[j] != s[c]:
                hits.append(f"{rel}: row {i} column {c} is not the source string")
                break
    return hits


def notice_hits(rel, text):
    hits = []
    if C.ISBE_NOTICE not in text and C.TERMS_NOTICE not in text:
        hits.append(f"{rel}: ISBE non-commercial terms notice missing")
    if C.SELF_REPORT not in text:
        hits.append(f"{rel}: self-report / as-is note missing")
    if CC_BY.search(text):
        hits.append(f"{rel}: CC BY claim on an IL output")
    return hits


def il_sections(site):
    """The IL-owned text of the shared files: the /terms/ IL section, the llms.txt IL block, the home IL section."""
    terms = read_bytes(site, "terms/index.html").decode("utf-8")
    llms = read_bytes(site, "llms.txt").decode("utf-8")
    home = read_bytes(site, "index.html").decode("utf-8")
    t = B.TERMS_RE.findall(terms)
    l_ = llms[:len(llms) - len(B.strip_llms(llms))]
    h = B.HOME_RE.findall(home)
    return {"terms/index.html#illinois-data": html.unescape(t[0]) if len(t) == 1 else None,
            "llms.txt (Illinois block)": l_ or None, "index.html#illinois": html.unescape(h[0]) if len(h) == 1 else None}


def run(site=ROOT, data_dir=None, k12comp_repo=None, repo=ROOT, base=BASE, log=print):
    hits = []
    pin = D.load_pin()
    raw = D.read_inputs(pin, data_dir=data_dir, k12comp_repo=k12comp_repo)  # sha256 checked first (AC 1)
    log(f"pin: {len(raw)} inputs match pin.json at {pin['k12comp_commit'][:12]}")
    model = D.Model(D.parse_csv(raw[D.SUP], D.SUP_COLS, D.SUP), D.parse_csv(raw[D.TSS], D.TSS_COLS, D.TSS))
    names = Names(raw[D.SUP])
    out, shared = B.outputs(site, model, pin)
    want = {**out, **shared}
    for rel, text in sorted(want.items()):
        p = os.path.join(site, *rel.split("/"))
        if not os.path.isfile(p) or read_bytes(site, rel) != text.encode("utf-8"):
            hits.append(f"{rel}: differs from a fresh build of the pinned inputs")
    log(f"build: {len(want)} files compared")
    blobs = base_blobs(repo, base)
    base_pub = set(published_from_list(blobs))
    h, pub = check_paths(site, base_pub)
    hits += h
    il_files = [p for p in pub if IL_PATHS.fullmatch(p)]
    missing = sorted(set(out) - set(il_files))
    hits += [f"{m}: IL output missing" for m in missing]
    log(f"paths: {len(pub)} published files, {len(il_files)} IL files")
    hits += check_nj(site, blobs, base_pub)
    if os.path.isfile(os.path.join(site, *WA_RELEASE.split("/"))):
        now = strip_wa_release(WA_RELEASE, read_bytes(site, WA_RELEASE))
        if now != blobs.get(WA_RELEASE):
            hits.append(f"{WA_RELEASE}: differs from base {BASE[:12]} outside the exact Washington additions")
    log(f"nj: {len(base_pub)} base files checked")
    vocab = vocabulary(model, site)
    n_scanned = 0
    for rel in il_files:
        raw_b = read_bytes(site, rel)
        text = raw_b.decode("utf-8")
        if NAME_COL_RE.search(text):
            hits.append(f"{rel}: person-name column identifier in a published file")
        if rel.endswith(".csv"):
            src = model.sup_rows if "superintendent" in rel else model.tss_rows
            cols = D.SUP_CSV_COLS if "superintendent" in rel else D.TSS_CSV_COLS
            hits += check_csv(rel, raw_b, cols, src)
            if CC_BY.search(text):
                hits.append(f"{rel}: CC BY claim on an IL output")
            scan = text
        elif rel.endswith(".json"):
            try:
                doc = json.loads(text)
            except ValueError:
                hits.append(f"{rel}: invalid JSON")
                continue
            hits += check_json_keys(rel, doc)
            if doc.get("terms_notice") != C.TERMS_NOTICE or doc.get("self_report_note") != C.SELF_REPORT:
                hits.append(f"{rel}: ISBE notice fields missing or altered")
            if CC_BY.search(text):
                hits.append(f"{rel}: CC BY claim on an IL output")
            scan = "\n".join(json_strings(doc))
        elif rel == "il/il.css":  # the IL-only stylesheet: no notice needed, but scanned for names, name columns, CC BY and unknown words
            if CC_BY.search(text):
                hits.append(f"{rel}: CC BY claim on an IL output")
            scan = text
        else:
            scan = page_text(text)
            # the notice must be visible page text (not only inside JSON-LD or an attribute)
            seen = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script[^>]*>.*?</script>", " ", text, flags=re.S)))
            hits += notice_hits(rel, seen)
            if CC_BY.search(scan):
                hits.append(f"{rel}: CC BY claim on an IL output")
            if C.FOOTER_LINE not in seen:
                hits.append(f"{rel}: IL footer line missing")
        if names.hits(scan) or names.hits(rel.replace("-", " ")):
            hits.append(f"{rel}: superintendent person name in output")
        if not rel.endswith(".csv"):
            unknown = sorted({w for w in tokens(scan) if not w.isdigit() and w not in vocab})
            if unknown:
                hits.append(f"{rel}: {len(unknown)} word(s) not in the published source values or the build's copy (possible name)")
        n_scanned += 1
    for rel, sec in il_sections(site).items():
        if sec is None:
            hits.append(f"{rel}: IL section missing")
            continue
        hits += notice_hits(rel, sec) if not rel.startswith("index.html") else ([f"{rel}: CC BY claim"] if CC_BY.search(sec) else [])
    for rel in SHARED:
        text = read_bytes(site, rel).decode("utf-8")
        if names.hits(page_text(text) if rel.endswith((".html", ".xml")) else text):
            hits.append(f"{rel}: superintendent person name in a shared file")
        if NAME_COL_RE.search(text):
            hits.append(f"{rel}: person-name column identifier in a shared file")
    log(f"names: {n_scanned} IL files and {len(SHARED)} shared files scanned against {len(names.keys)} name variants from "
        f"{names.n_rows} superintendent rows")
    return hits


def published_from_list(blobs):
    """The base commit's published paths (same Jekyll rules as published())."""
    for p in blobs:
        parts = p.split("/")
        if any(x.startswith((".", "_")) for x in parts) or parts[0] in JEKYLL_EXCLUDE:
            continue
        yield p


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--data-dir")
    src.add_argument("--k12comp-repo")
    ap.add_argument("--site", default=ROOT)
    ap.add_argument("--repo", default=ROOT, help="git repo holding the base commit (default: this repo)")
    a = ap.parse_args(argv)
    try:
        hits = run(a.site, a.data_dir, a.k12comp_repo, a.repo)
    except (GuardError, D.BuildError, OSError, ValueError, KeyError) as e:
        print(f"IL GUARD ERROR: {type(e).__name__}: {e}")
        return 2
    for h in hits[:200]:
        print("HIT", h)
    if len(hits) > 200:
        print(f"... and {len(hits) - 200} more")
    print(f"il_release_guard: {len(hits)} hit(s): " + ("FAIL" if hits else "PASS"))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
