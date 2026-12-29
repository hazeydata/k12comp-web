"""Shared helpers for the K12-IL-SITE-001 tests: where the pinned IL inputs come from, and an independent parser of the built IL pages.

Inputs (first that exists): $K12_IL_DATA_DIR; the repo's untracked .il-inputs/ (implement staging); $K12_DATA_REPO's working tree
data/ (CI's k12comp checkout; the files are sha-checked against pin.json, so any commit with the same bytes works); $K12_DATA_REPO via
git show at the pinned commit. None available is an error, not a skip (same rule as the NJ history tests). Name values read here stay
in memory and are never printed.
"""
import csv
import html
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from tools.il_site import data as D  # noqa: E402

BASE = "91e6dc350ed82dd1334f7995983a33bb2d75af04"  # k12comp-web main before this ticket
SITE = "https://k12comp.com"
DISTRICT_REL = re.compile(r"il/([a-z0-9-]+)-(\d{7})/index\.html")
CELL = re.compile(r'<t([dh])(?: scope="row")?(?: class="([^"]*)")? data-col="(\w+)" data-row="(\d+)">(.*?)</t[dh]>', re.S)


def source_kwargs():
    """kwargs for D.read_inputs / guard.run: data_dir=... or k12comp_repo=..."""
    env = os.environ.get("K12_IL_DATA_DIR")
    if env:
        return {"data_dir": env}
    staged = os.path.join(ROOT, ".il-inputs")
    if os.path.isfile(os.path.join(staged, "il-superintendent_contract.csv")):
        return {"data_dir": staged}
    repo = os.environ.get("K12_DATA_REPO")
    if repo and os.path.isfile(os.path.join(repo, "data", "il-superintendent_contract.csv")):
        return {"data_dir": repo}
    if repo:
        return {"k12comp_repo": repo}
    raise RuntimeError("no IL inputs: set K12_IL_DATA_DIR or K12_DATA_REPO (a hazeydata/k12comp clone); the IL tests do not skip")


_CACHE = {}


def raw_inputs():
    if "raw" not in _CACHE:
        _CACHE["raw"] = D.read_inputs(D.load_pin(), **source_kwargs())
    return _CACHE["raw"]


def source_rows():
    """(superintendent rows incl. name columns, TSS rows) straight from the pinned bytes with the csv module (independent of data.py)."""
    if "rows" not in _CACHE:
        raw = raw_inputs()
        _CACHE["rows"] = tuple(list(csv.DictReader(io.StringIO(raw[p].decode("utf-8"), newline=""))) for p in (D.SUP, D.TSS))
    return _CACHE["rows"]


def rd(rel, root=ROOT):
    with open(os.path.join(root, *rel.split("/")), encoding="utf-8", newline="") as f:
        return f.read()


def rb(rel, root=ROOT):
    with open(os.path.join(root, *rel.split("/")), "rb") as f:
        return f.read()


def at_base(rel):
    return subprocess.run(["git", "-C", ROOT, "show", f"{BASE}:{rel}"], capture_output=True, check=True).stdout


def district_pages(root=ROOT):
    """{leaid: rel} of every built IL district page."""
    out = {}
    for d in os.listdir(os.path.join(root, "il")):
        rel = f"il/{d}/index.html"
        m = DISTRICT_REL.fullmatch(rel)
        if m and os.path.isfile(os.path.join(root, *rel.split("/"))):
            out[m.group(2)] = rel
    return out


def cells(page):
    """[(table, col, row index, kind, class, inner html)] for every value cell on a district page."""
    out = []
    for table in ("il-sup", "il-tss"):
        m = re.search(rf'<table class="{table}">.*?</table>', page, re.S)
        if not m:
            continue
        for k, cls, col, row, inner in CELL.findall(m.group(0)):
            out.append((table, col, int(row), k, cls or "", inner))
    return out


def shown_value(inner):
    """The displayed value: the cell text before any badge / muted note span, entity-decoded."""
    return html.unescape(re.split(r" <span ", inner, maxsplit=1)[0])


def main_of(page):
    return page[page.index('<main id="main">'):page.index("</main>") + len("</main>")]


def visible(h):
    h = re.sub(r"<script[^>]*>.*?</script>", " ", h, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", h))
