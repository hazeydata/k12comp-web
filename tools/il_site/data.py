"""Data layer for the Illinois pages (K12-IL-SITE-001): pinned inputs, sha256 checks, parsing and the district model. No rendering.

Inputs are exactly the two files named in pin.json, from hazeydata/k12comp at the pinned commit:
  data/il-superintendent_contract.csv  (ISBE EIS superintendent rows)
  data/il-teacher_salary_study.csv     (ISBE Teacher Salary Study district rows)
They are read either from a directory holding the two files (--data-dir) or with `git show <commit>:<path>` from a k12comp clone
(--k12comp-repo). Both bytes are hashed and compared with pin.json BEFORE anything is parsed; any difference stops the build (AC 1).
Nothing under raw/ is ever read, and no other file of the data repo is opened.

Values stay strings exactly as published. Nothing is summed, averaged, scaled, rounded, filled or estimated (AC 4, AC 8). The four
person-name columns are parsed (they are part of the pinned file) but never leave this module: SUP_PUBLIC_COLS drops them, and
`District` objects hold only public columns (AC 9).
"""
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SUP = "data/il-superintendent_contract.csv"
TSS = "data/il-teacher_salary_study.csv"
INPUT_PATHS = (SUP, TSS)
NAME_COLS = ("person_name", "il_first_name", "il_middle_name", "il_last_name")

# The pinned headers, in file order. A different header (added, dropped or renamed column) stops the build.
SUP_COLS = (
    "state", "school_year", "nces_leaid", "nces_leaid_method", "nces_leaid_ref_year", "match_basis", "leaid_na_reason",
    "state_district_id", "fips_county", "district", "person_name", "title", "contract_start", "contract_end", "base_salary",
    "salary_year", "annual_raise_terms", "bonus_merit_max", "annuity_403b", "car_allowance", "housing", "phone_tech",
    "health_benefits", "vacation_days", "sick_days", "payout_terms", "severance_terms", "buyout_terms", "other_perks",
    "board_approval_date", "source_doc", "source_agency", "source_url", "source_doc_type", "sha256", "retrieved_at", "page_ref",
    "extraction_method", "fact_check_status", "il_school_year_id", "il_school_year_label", "il_rcdts", "il_last_name",
    "il_first_name", "il_middle_name", "il_position", "il_base_salary", "il_sick_days", "il_vacation_days", "il_bonus",
    "il_annuities", "il_retirement_enhancements", "il_other_benefits", "il_fte", "il_fte_salary", "il_leaid_last_eis_year",
    "il_leaid_ccd_st_leaid", "il_leaid_ccd_source_url")
TSS_COLS = (
    "state", "school_year", "nces_leaid", "nces_leaid_method", "nces_leaid_ref_year", "match_basis", "leaid_na_reason",
    "state_district_id", "fips_county", "district", "schedule_name", "enrollment_range", "salary_program",
    "month_schedule_adopted", "signed_written_agreement", "local_affiliation", "merit_performance_program", "severance_pay",
    "early_retirement_program", "sick_leave_bank", "contract_expiration_raw", "contract_expiration_month", "ba_begin", "ba_max",
    "ba_years_to_max", "ma_begin", "ma_max", "ma_years_to_max", "ma30_begin", "ma30_max", "ma30_years_to_max",
    "highest_scheduled_salary", "years_to_highest", "highest_education_level", "highest_additional_hours", "ma_10th_year_salary",
    "longevity_provided", "longevity_highest_max", "personal_leave_days", "board_paid_trs_pct", "il_rcdt", "il_school_year_raw",
    "source_agency", "source_url", "source_doc_type", "sha256", "retrieved_at", "page_ref", "extraction_method",
    "fact_check_status", "il_leaid_ccd_st_leaid", "il_leaid_ccd_source_url")

# Downloads (OQ-8): every source column except the four name columns, verbatim, plus the ISBE terms column on every row.
TERMS_COL = "il_terms_notice"
SUP_PUBLIC_COLS = tuple(c for c in SUP_COLS if c not in NAME_COLS)
SUP_CSV_COLS = SUP_PUBLIC_COLS + (TERMS_COL,)
TSS_CSV_COLS = TSS_COLS + (TERMS_COL,)
# JSON rows: the spec's superintendent allowlist ("Data contract") and every TSS column (TSS has no name column).
SUP_JSON_COLS = (
    "school_year", "nces_leaid", "state_district_id", "il_rcdts", "district", "title", "il_base_salary", "il_fte",
    "il_fte_salary", "il_sick_days", "il_vacation_days", "il_bonus", "il_annuities", "il_retirement_enhancements",
    "il_other_benefits", "source_doc", "source_agency", "source_url", "sha256", "retrieved_at", "page_ref", "match_basis")
TSS_JSON_COLS = TSS_COLS
assert not set(NAME_COLS) & (set(SUP_JSON_COLS) | set(SUP_CSV_COLS) | set(TSS_CSV_COLS))

# Displayed columns (pages). Every one renders "Not collected" when blank (AC 5).
SUP_MONEY = ("il_base_salary", "il_fte_salary", "il_bonus", "il_annuities", "il_retirement_enhancements", "il_other_benefits")
SUP_SHOWN = ("school_year", "title", "il_base_salary", "il_fte", "il_fte_salary", "il_sick_days", "il_vacation_days", "il_bonus",
             "il_annuities", "il_retirement_enhancements", "il_other_benefits")
TSS_MONEY = ("ba_begin", "ba_max", "ma_begin", "ma_max", "ma30_begin", "ma30_max", "highest_scheduled_salary",
             "ma_10th_year_salary", "longevity_highest_max")
TSS_SHOWN = ("salary_program", "enrollment_range", "month_schedule_adopted", "signed_written_agreement", "local_affiliation",
             "merit_performance_program", "severance_pay", "early_retirement_program", "sick_leave_bank", "contract_expiration_raw",
             "ba_begin", "ba_max", "ba_years_to_max", "ma_begin", "ma_max", "ma_years_to_max", "ma30_begin", "ma30_max",
             "ma30_years_to_max", "highest_scheduled_salary", "years_to_highest", "highest_education_level",
             "highest_additional_hours", "ma_10th_year_salary", "longevity_provided", "longevity_highest_max", "personal_leave_days",
             "board_paid_trs_pct")
NUMERIC = re.compile(r"-?\d+(?:\.\d+)?")


class BuildError(Exception):
    pass


def sha256_hex(b):
    return hashlib.sha256(b).hexdigest()


def load_pin(path=None):
    with open(path or os.path.join(HERE, "pin.json"), encoding="utf-8") as f:
        pin = json.load(f)
    for k in ("k12comp_repo", "k12comp_commit", "files", "build_date"):
        if k not in pin:
            raise BuildError(f"pin.json lacks {k}")
    if set(pin["files"]) != set(INPUT_PATHS):
        raise BuildError("pin.json files differ from the data contract")
    if not re.fullmatch(r"[0-9a-f]{40}", pin["k12comp_commit"]):
        raise BuildError("pin.json k12comp_commit is not a full sha")
    return pin


def _refuse_raw(path):
    parts = os.path.realpath(path).replace(os.sep, "/").split("/")
    if "raw" in parts:
        raise BuildError(f"refusing to read under a raw/ directory: {path}")


def read_inputs(pin, data_dir=None, k12comp_repo=None):
    """{path: bytes} for the two pinned inputs; each verified against pin.json before it is returned."""
    if (data_dir is None) == (k12comp_repo is None):
        raise BuildError("give exactly one of --data-dir or --k12comp-repo")
    out = {}
    for path in INPUT_PATHS:
        if data_dir is not None:
            cands = [os.path.join(data_dir, os.path.basename(path)), os.path.join(data_dir, *path.split("/"))]
            found = [c for c in cands if os.path.isfile(c)]
            if not found:
                raise BuildError(f"{os.path.basename(path)} not found in {data_dir}")
            _refuse_raw(found[0])
            with open(found[0], "rb") as f:
                raw = f.read()
        else:
            commit = pin["k12comp_commit"]
            p = subprocess.run(["git", "-C", k12comp_repo, "rev-parse", "--verify", "--quiet", commit + "^{commit}"], capture_output=True)
            if p.returncode != 0 or p.stdout.decode().strip() != commit:
                raise BuildError(f"pinned commit {commit[:12]} not found in {k12comp_repo}")
            p = subprocess.run(["git", "-C", k12comp_repo, "show", f"{commit}:{path}"], capture_output=True)
            if p.returncode != 0:
                raise BuildError(f"git show {commit[:12]}:{path} failed")
            raw = p.stdout
        got = sha256_hex(raw)
        if got != pin["files"][path]:
            raise BuildError(f"sha256 mismatch for {path}: got {got}, pinned {pin['files'][path]}")
        out[path] = raw
    return out


def parse_csv(raw, cols, what):
    """[dict] in file order; the header must equal cols and every row must have that many fields."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise BuildError(f"{what}: not UTF-8")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows or tuple(rows[0]) != cols:
        raise BuildError(f"{what}: header differs from the pinned header")
    out = []
    for i, r in enumerate(rows[1:]):
        if len(r) != len(cols):
            raise BuildError(f"{what}: data row {i} has {len(r)} fields, expected {len(cols)}")
        d = dict(zip(cols, r))
        if not re.fullmatch(r"\d{7}", d["nces_leaid"]):
            raise BuildError(f"{what}: data row {i} has no 7-digit nces_leaid")
        out.append(d)
    return out


# ---------- display helpers (shared by pages, JSON and tests) ----------
def slugify(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "district"


def is_zero(v):
    return bool(NUMERIC.fullmatch(v)) and float(v) == 0


def group_thousands(v):
    """The source string with a comma every three digits of its whole part; the decimal part is kept as published. A whole part with a
    leading zero (ISBE publishes e.g. "03") is left exactly as published, so dropping the comma always gives the source string back."""
    m = re.fullmatch(r"(-?)([1-9]\d*)(\.\d+)?", v)
    if not m:
        return v
    whole = m.group(2)
    groups = []
    while len(whole) > 3:
        whole, groups = whole[:-3], [whole[-3:]] + groups
    return m.group(1) + ",".join([whole] + groups) + (m.group(3) or "")


def money(v):
    """Display form of a dollar value: '$' plus thousands separators, otherwise the published string."""
    if not NUMERIC.fullmatch(v):
        return v
    g = group_thousands(v)
    return "-$" + g[1:] if g.startswith("-") else "$" + g


def is_part_time(fte):
    return bool(NUMERIC.fullmatch(fte)) and float(fte) < 1


def rcdt_prefix(row, dataset):
    return row["il_rcdts"][:11] if dataset == "sup" else row["il_rcdt"]


# ---------- the model ----------
class District:
    def __init__(self, leaid):
        self.leaid = leaid
        self.sup = []   # [(source index, public row)] in file order
        self.tss = []
        self.name = self.slug = None
        self.name_basis = None

    @property
    def path(self):
        return f"/il/{self.slug}-{self.leaid}/"

    @property
    def rel(self):
        return f"il/{self.slug}-{self.leaid}/index.html"

    def sup_years(self):
        return sorted({r["school_year"] for _, r in self.sup})

    def tss_years(self):
        return sorted({r["school_year"] for _, r in self.tss})

    def sup_display(self):
        """Newest year first; rows of one year keep file order (every row is its own row, AC 6)."""
        return sorted(self.sup, key=lambda t: (-int(t[1]["school_year"][:4]), t[0]))

    def tss_display(self):
        return sorted(self.tss, key=lambda t: -int(t[1]["school_year"][:4]))

    def codes(self):
        """ISBE district codes: one entry per 11-character RCDT prefix, with its state_district_id(s), year range and datasets."""
        acc = {}
        for ds, rows in (("sup", self.sup), ("tss", self.tss)):
            for _, r in rows:
                k = rcdt_prefix(r, ds)
                e = acc.setdefault(k, {"il_rcdt": k, "state_district_ids": set(), "years": set(), "datasets": set()})
                e["state_district_ids"].add(r["state_district_id"])
                e["years"].add(r["school_year"])
                e["datasets"].add(ds)
        out = []
        for k, e in acc.items():
            ys = sorted(e["years"])
            out.append({"il_rcdt": k, "state_district_ids": sorted(e["state_district_ids"]), "first_school_year": ys[0],
                        "last_school_year": ys[-1], "datasets": sorted(e["datasets"])})
        return sorted(out, key=lambda e: (e["first_school_year"], e["il_rcdt"]))

    def sources(self):
        """Distinct source files used by this district's rows: (url, sha256, retrieved_at, label), oldest year first."""
        seen = {}
        for ds, rows in (("sup", self.sup), ("tss", self.tss)):
            for _, r in rows:
                key = (r["source_url"], r["sha256"], r["retrieved_at"])
                seen.setdefault(key, (r["school_year"], ds, r["source_url"].rsplit("/", 1)[-1]))
        return [dict(url=k[0], sha256=k[1], retrieved_at=k[2], label=v[2], dataset=v[1])
                for k, v in sorted(seen.items(), key=lambda kv: (kv[1][0], kv[1][1], kv[0][0]))]


def public_sup_row(r):
    return {c: r[c] for c in SUP_PUBLIC_COLS}


def display_name(d):
    """OQ-9: the district name as published in the district's latest school year in either file, not rewritten.
    Tie-break when both files have that latest year: the Teacher Salary Study row (one row per district-year) wins; within the
    superintendent file the first row of that year in file order wins."""
    latest = max([r["school_year"] for _, r in d.sup] + [r["school_year"] for _, r in d.tss])
    tss = [r for _, r in d.tss if r["school_year"] == latest]
    if tss:
        return tss[0]["district"], f"tss {latest}"
    sup = [r for _, r in sorted(d.sup) if r["school_year"] == latest]
    return sup[0]["district"], f"sup {latest}"


class Model:
    def __init__(self, sup_rows, tss_rows):
        self.sup_rows = [public_sup_row(r) for r in sup_rows]
        self.tss_rows = list(tss_rows)
        self.districts = {}
        for i, r in enumerate(self.sup_rows):
            self.districts.setdefault(r["nces_leaid"], District(r["nces_leaid"])).sup.append((i, r))
        for i, r in enumerate(self.tss_rows):
            self.districts.setdefault(r["nces_leaid"], District(r["nces_leaid"])).tss.append((i, r))
        for d in self.districts.values():
            d.name, d.name_basis = display_name(d)
            d.slug = slugify(d.name)
            for _, r in d.sup:
                if r["fips_county"]:
                    raise BuildError("an IL row has a county; the build has no IL county hubs (OQ-7)")
        self.order = sorted(self.districts.values(), key=lambda d: (d.name.casefold(), d.name, d.leaid))

    def counts(self):
        s = {d.leaid for d in self.districts.values() if d.sup}
        t = {d.leaid for d in self.districts.values() if d.tss}
        return {"districts": len(self.districts), "both": len(s & t), "sup_only": len(s - t), "tss_only": len(t - s),
                "sup_rows": len(self.sup_rows), "tss_rows": len(self.tss_rows)}


def load(pin, data_dir=None, k12comp_repo=None):
    raw = read_inputs(pin, data_dir=data_dir, k12comp_repo=k12comp_repo)
    sup = parse_csv(raw[SUP], SUP_COLS, SUP)
    tss = parse_csv(raw[TSS], TSS_COLS, TSS)
    return Model(sup, tss), raw
