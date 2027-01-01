import argparse
import csv
import hashlib
import http.client
import io
import json
import os
import re
import sys
import unicodedata
import urllib.request
import zipfile
from decimal import Decimal, InvalidOperation

HERE = os.path.dirname(os.path.abspath(__file__))
DE = "de-superintendent-2025.json"
CCD = "ccd_lea_029_2526_w_0a_050626.zip"
CCD_CSV = "ccd_lea_029_2526_w_0a_050626.csv"
INPUTS = (DE, CCD)
LIMIT = 50000
PROJECTED = ("schoolyear", "districtcode", "district", "schoolcode", "organization", "staff_type", "staff_category",
             "job_classification", "subgroup", "experience", "educators_fte", "average_total_salary", "average_state_salary",
             "average_local_salary", "average_federal_salary")
NEVER = ("race", "gender", "grade", "specialdemo", "geography", "average_years_of_experience", "average_years_of_age")
NAME_FIELDS = ("name", "first_name", "last_name", "full_name", "person_name", "superintendent_name", "employee_name")
META_FIELDS = {
    "schoolyear": "text", "districtcode": "number", "district": "text", "schoolcode": "number", "organization": "text",
    "race": "text", "gender": "text", "grade": "text", "specialdemo": "text", "geography": "text", "subgroup": "text",
    "staff_type": "text", "staff_category": "text", "job_classification": "text", "experience": "text",
    "educators_fte": "number", "average_total_salary": "number", "average_state_salary": "number",
    "average_local_salary": "number", "average_federal_salary": "number", "average_years_of_experience": "number",
    "average_years_of_age": "number",
}
NUMERIC = {
    "de_educators_fte": "educators_fte", "de_average_total_salary": "average_total_salary",
    "de_average_state_salary": "average_state_salary", "de_average_local_salary": "average_local_salary",
    "de_average_federal_salary": "average_federal_salary",
}
ROW_FIELDS = ("school_year", "source_schoolyear", "state", "district", "de_districtcode", "nces_leaid", "state_district_id",
              "title", "measure_type", *NUMERIC, "match_basis", "leaid_na_reason", "source_agency", "source_url", "sha256",
              "retrieved_at", "page_ref")
CSV_FIELDS = ROW_FIELDS + ("de_attribution",)
MEASURE = "average_salary"
SOURCE_AGENCY = "Delaware Department of Education"
EXPECTED_ROWS = 22
NUM_RE = re.compile(r"\d+(?:\.\d+)?")


class BuildError(Exception):
    pass


def sha256_hex(b):
    return hashlib.sha256(b).hexdigest()


def load_pin(path=None):
    with open(path or os.path.join(HERE, "pin.json"), encoding="utf-8") as f:
        pin = json.load(f)
    for k in ("files", "build_date", "retrieved_at", "school_year", "sources"):
        if k not in pin:
            raise BuildError(f"pin.json lacks {k}")
    if set(pin["files"]) != set(INPUTS):
        raise BuildError("pin.json files differ from the data contract")
    return pin


def read_inputs(pin, data_dir):
    if not data_dir or not os.path.isdir(data_dir):
        raise BuildError("DE inputs not found: pass --data-dir <directory holding the pinned DDOE JSON and CCD zip>")
    out = {}
    for name in INPUTS:
        p = os.path.join(data_dir, name)
        if not os.path.isfile(p):
            raise BuildError(f"{name} not found in the data directory")
        with open(p, "rb") as f:
            raw = f.read()
        if not raw:
            raise BuildError(f"{name} is empty")
        got = sha256_hex(raw)
        if got != pin["files"][name]:
            raise BuildError(f"sha256 mismatch for {name}: got {got}, pinned {pin['files'][name]}")
        out[name] = raw
    return out


def check_metadata(meta):
    if not isinstance(meta, dict) or not isinstance(meta.get("columns"), list):
        raise BuildError("dataset metadata is not a dataset description")
    try:
        fields = {c["fieldName"]: c["dataTypeName"] for c in meta["columns"]}
    except (KeyError, TypeError):
        raise BuildError("dataset metadata columns lack fieldName or dataTypeName")
    if fields != META_FIELDS:
        raise BuildError("dataset metadata fields or field types differ from the data contract")
    if meta.get("licenseId") != "PUBLIC_DOMAIN":
        raise BuildError("dataset license is no longer PUBLIC_DOMAIN")
    return True


def download(dest):
    pin = load_pin()
    try:
        with urllib.request.urlopen(pin["metadata_url"], timeout=60) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        raise BuildError("could not read live dataset metadata") from None
    check_metadata(meta)
    downloaded = {}
    for name in INPUTS:
        try:
            with urllib.request.urlopen(pin["sources"][name], timeout=120) as resp:
                raw = resp.read()
        except (OSError, ValueError, http.client.HTTPException):
            raise BuildError(f"could not download {name}") from None
        if sha256_hex(raw) != pin["files"][name]:
            raise BuildError(f"downloaded {name} does not match the pinned sha256")
        downloaded[name] = raw
    os.makedirs(dest, mode=0o700, exist_ok=True)
    for name, raw in downloaded.items():
        with open(os.path.join(dest, name), "wb") as f:
            f.write(raw)


def selected(r):
    return (r.get("schoolyear") == "2025" and r.get("job_classification") == "Superintendent"
            and str(r.get("districtcode")) != "0" and str(r.get("schoolcode")) == "0"
            and r.get("subgroup") == "All Educators" and r.get("experience") == "ALL")


def check_number(code, field, v):
    if v is None or v == "":
        return None
    if not isinstance(v, str) or not NUM_RE.fullmatch(v):
        raise BuildError(f"district code {code}: {field} is not a non-negative decimal")
    try:
        d = Decimal(v)
    except InvalidOperation:
        raise BuildError(f"district code {code}: {field} is not a non-negative decimal")
    if not d.is_finite() or d < 0:
        raise BuildError(f"district code {code}: {field} is not a non-negative decimal")
    return v


def read_rows(raw):
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise BuildError(f"{DE} is not JSON")
    if not isinstance(doc, list):
        raise BuildError(f"{DE} is not a JSON array of rows (an API error body?)")
    if len(doc) >= LIMIT:
        raise BuildError(f"{DE} has {len(doc)} rows, at the {LIMIT} limit; the response may be truncated")
    rows = []
    seen = set()
    for r in doc:
        if not isinstance(r, dict):
            raise BuildError(f"{DE} contains a row that is not an object")
        extra = set(r) - set(PROJECTED)
        if extra:
            kind = "demographic or age" if extra & set(NEVER) else "person-name" if extra & set(NAME_FIELDS) else "unprojected"
            raise BuildError(f"{DE} contains a {kind} field outside the projection")
        for k in ("schoolyear", "districtcode", "schoolcode", "district", "job_classification", "subgroup", "experience"):
            if k not in r:
                raise BuildError(f"{DE} row lacks {k}")
        if not selected(r):
            continue
        code = str(r["districtcode"])
        key = (r["schoolyear"], code)
        if key in seen:
            raise BuildError(f"district code {code}: duplicate row for schoolyear {r['schoolyear']}")
        seen.add(key)
        if not isinstance(r["district"], str) or not r["district"].strip():
            raise BuildError(f"district code {code}: district name is empty")
        for f in NUMERIC.values():
            check_number(code, f, r.get(f))
        rows.append(r)
    return rows


def slugify(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "district"


def read_ccd(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        text = z.read(CCD_CSV).decode("utf-8-sig")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as e:
        raise BuildError(f"CCD zip cannot be read: {type(e).__name__}")
    rows = [r for r in csv.DictReader(io.StringIO(text, newline="")) if r["ST"] == "DE" and r["LEAID"].startswith("10")]
    if not rows:
        raise BuildError("CCD file has no Delaware rows")
    return rows


def match(code, name, ccd):
    hits = [r for r in ccd if r["ST"] == "DE" and r["LEAID"].startswith("10") and r["ST_LEAID"] == "DE-" + code]
    if not hits:
        return None, None, "none", "not_in_current_ccd"
    if len(hits) > 1:
        return None, None, "none", "ambiguous"
    if hits[0]["LEA_NAME"] != name:
        return None, None, "none", "name_mismatch"
    return hits[0]["LEAID"], hits[0]["ST_LEAID"], "ccd_state_id", None


class District:
    def __init__(self, src):
        self.name = src["district"]
        self.code = str(src["districtcode"])
        self.src = src
        self.row = None
        self.leaid = None
        self.state_id = None
        self.match_basis = "none"
        self.na_reason = None
        self.slug = slugify(self.name)

    @property
    def matched(self):
        return self.leaid is not None

    @property
    def key(self):
        return f"{self.slug}-{self.leaid}" if self.matched else f"{self.slug}-{self.code}-unmatched"

    @property
    def path(self):
        return f"/de/{self.key}/"

    @property
    def rel(self):
        return f"de/{self.key}/index.html"

    @property
    def json_path(self):
        if self.matched:
            return f"/api/v1/de/{self.leaid}.json"
        return f"/api/v1/de/unmatched/{self.slug}-{self.code}.json"

    @property
    def json_rel(self):
        return self.json_path.lstrip("/")


class Model:
    def __init__(self, districts, pin):
        self.districts = districts
        self.pin = pin
        self.order = sorted(districts, key=lambda d: (d.name.casefold(), d.name))
        self.rows = [d.row for d in self.order]

    def counts(self):
        return {
            "rows": len(self.rows), "districts": len(self.districts),
            "matched_districts": sum(1 for d in self.districts if d.matched),
            "unmatched_districts": sum(1 for d in self.districts if not d.matched),
            "missing_local": sum(1 for r in self.rows if r["de_average_local_salary"] is None),
            "missing_federal": sum(1 for r in self.rows if r["de_average_federal_salary"] is None),
        }


def build_model(pin, raw, expect_rows=EXPECTED_ROWS):
    src = read_rows(raw[DE])
    ccd = read_ccd(raw[CCD])
    if expect_rows is not None and len(src) != expect_rows:
        raise BuildError(f"{len(src)} selected rows, expected {expect_rows}")
    sha = "sha256:" + pin["files"][DE]
    districts = []
    owners = {}
    for r in src:
        d = District(r)
        d.leaid, d.state_id, d.match_basis, d.na_reason = match(d.code, d.name, ccd)
        if d.leaid is not None:
            if d.leaid in owners:
                raise BuildError(f"district code {d.code}: LEAID already assigned to another district")
            owners[d.leaid] = d.code
        d.row = {
            "school_year": "2024-25", "source_schoolyear": str(r["schoolyear"]), "state": "DE", "district": d.name,
            "de_districtcode": d.code, "nces_leaid": d.leaid, "state_district_id": d.state_id,
            "title": r["job_classification"], "measure_type": MEASURE,
            **{k: (r.get(f) if r.get(f) not in (None, "") else None) for k, f in NUMERIC.items()},
            "match_basis": d.match_basis, "leaid_na_reason": d.na_reason, "source_agency": SOURCE_AGENCY,
            "source_url": pin["sources"][DE], "sha256": sha, "retrieved_at": pin["retrieved_at"],
            "page_ref": f"schoolyear={r['schoolyear']};districtcode={d.code};schoolcode=0",
        }
        districts.append(d)
    urls = set()
    for d in districts:
        for u in (d.path, d.json_path):
            if u in urls:
                raise BuildError("two Delaware pages or JSON files would share a URL")
            urls.add(u)
    return Model(districts, pin)


def load(data_dir, pin_path=None, expect_rows=EXPECTED_ROWS):
    pin = load_pin(pin_path)
    raw = read_inputs(pin, data_dir)
    return build_model(pin, raw, expect_rows), raw


def main(argv=None):
    ap = argparse.ArgumentParser(description="Download pinned Delaware inputs after checking live metadata and license.")
    ap.add_argument("--download", required=True, metavar="DIR")
    a = ap.parse_args(argv)
    try:
        download(a.download)
    except BuildError as e:
        print(f"de_site download FAILED: {e}", file=sys.stderr)
        return 2
    print("Downloaded Delaware inputs after checking live metadata, license and input hashes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
