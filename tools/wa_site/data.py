import csv
import hashlib
import io
import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
OSPI = "washington_state_school_personnel_-_school_year_2025-2026.xlsx"
CCD = "ccd_lea_029_2526_w_0a_050626.zip"
CCD_CSV = "ccd_lea_029_2526_w_0a_050626.csv"
INPUTS = (OSPI, CCD)
SHEETS = ("Districts A-G", "Districts H-P", "Districts Q-Z")
HEADER = ("School District", "Location Code", "Building Location Name", "Name", "Sex", "Hispanic", "Race", "Highest Degree",
          "Cert Yrs Exp", "Duty Title", "Cert FTE", "Clas FTE", "Base Salary", "Total Salary", "Insurance Benefits",
          "Mandatory Benefits", "cert", "Last Name", ",", None, "First Name", "Cert Base Salary", "Clas Base Salary")
TITLE = "Superintendent"
NUMERIC = {
    "wa_cert_fte": "Cert FTE", "wa_clas_fte": "Clas FTE", "wa_base_salary": "Base Salary", "wa_total_salary": "Total Salary",
    "wa_insurance_benefits": "Insurance Benefits", "wa_mandatory_benefits": "Mandatory Benefits",
    "wa_cert_base_salary": "Cert Base Salary", "wa_clas_base_salary": "Clas Base Salary",
}
ROW_FIELDS = ("school_year", "district", "nces_leaid", "state_district_id", "title", *NUMERIC, "match_basis", "leaid_na_reason",
              "source_agency", "source_url", "sha256", "retrieved_at", "page_ref")
CSV_FIELDS = ROW_FIELDS + ("wa_attribution",)
MANUAL_FIELDS = ("district", "status", "nces_leaid", "ccd_lea_name", "state_district_id", "evidence_url", "evidence_read_date",
                 "evidence_sha256", "evidence_locator", "evidence_note", "reviewer", "reviewed_at", "leaid_na_reason")
MANUAL_NAMES = (
    "Bainbridge", "Catalyst Brem Chrtr", "Chief Leschi Tribal", "Columbia (Ste)", "Columbia (Wal)", "East Valley (Spo)",
    "East Valley (Yak)", "ESD 101", "ESD 112", "ESD 113", "ESD 123", "Lacenter", "Mt Vernon", "Muckleshoot Tribal",
    "Naselle-Grays R.", "North Central ESD", "Northwest ESD", "Olympic ESD", "Pinnacle Prep Chrtr", "PRIDE Prep Charter",
    "Puget Sound ESD", "Rainier Prep Chartr", "Reardan", "Rooted School Chrtr", "Spo Intl Acad Chrtr", "Sumner",
    "West Valley (Spo)", "West Valley (Yak)", "Whatcom Interg'l Ch", "White Salmon")
STATUSES = ("pending", "verified", "unresolved")
NA_REASONS = ("not_in_current_ccd", "ambiguous", "insufficient_evidence", "pending_review")
SOURCE_AGENCY = "Washington Office of Superintendent of Public Instruction (OSPI)"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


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
        raise BuildError("WA inputs not found: pass --data-dir <directory holding the pinned OSPI workbook and CCD zip>")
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


def col_index(ref):
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


def shared_strings(z):
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    out = []
    with z.open("xl/sharedStrings.xml") as f:
        for _, el in ET.iterparse(f):
            if el.tag == M + "si":
                out.append("".join(t.text or "" for t in el.iter(M + "t")))
                el.clear()
    return out


def sheet_targets(z):
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    out = {}
    for s in wb.find("m:sheets", NS):
        t = target[s.get(RNS + "id")]
        out[s.get("name")] = t.lstrip("/") if t.startswith("/") else "xl/" + t
    return out


def cell_value(c, sst):
    t = c.get("t")
    if t == "inlineStr":
        return "".join(x.text or "" for x in c.iter(M + "t"))
    v = c.find("m:v", NS)
    if v is None or v.text is None:
        return None
    if t == "s":
        return sst[int(v.text)]
    if t in ("str", "e"):
        return v.text
    if t == "b":
        return v.text == "1"
    return Decimal(v.text)


def serialize(v):
    if v is None:
        return None
    if isinstance(v, Decimal):
        if v == v.to_integral_value():
            return int(v)
        return float(v)
    return v


def read_workbook(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        sst = shared_strings(z)
        targets = sheet_targets(z)
    except (zipfile.BadZipFile, ET.ParseError, KeyError) as e:
        raise BuildError(f"OSPI workbook cannot be read: {type(e).__name__}")
    if tuple(n for n in targets if n in SHEETS) != SHEETS and not all(s in targets for s in SHEETS):
        raise BuildError("OSPI workbook lacks one of the three pinned worksheets")
    rows = []
    counts = {}
    for sheet in SHEETS:
        n = 0
        header_seen = False
        with z.open(targets[sheet]) as f:
            for _, el in ET.iterparse(f):
                if el.tag != M + "row":
                    continue
                rnum = int(el.get("r"))
                cells = {}
                for c in el.findall("m:c", NS):
                    cells[col_index(c.get("r"))] = cell_value(c, sst)
                el.clear()
                width = max(cells) + 1 if cells else 0
                vals = [cells.get(i) for i in range(max(width, len(HEADER)))]
                if not header_seen:
                    header_seen = True
                    hdr = tuple(vals[:max(width, len(HEADER))])
                    if len(hdr) != len(HEADER):
                        raise BuildError(f"{sheet}: header has {len(hdr)} columns, pinned header has {len(HEADER)}")
                    for i, (got, want) in enumerate(zip(hdr, HEADER), 1):
                        if got != want:
                            raise BuildError(f"{sheet}: header differs from the pinned header at column position {i}")
                    continue
                if all(v is None or str(v).strip() == "" for v in vals):
                    continue
                n += 1
                if vals[HEADER.index("Duty Title")] != TITLE:
                    continue
                rec = {"district": vals[0], "title": vals[HEADER.index("Duty Title")], "page_ref": f"{sheet}!{rnum}"}
                for field, col in NUMERIC.items():
                    rec[field] = serialize(vals[HEADER.index(col)])
                if not isinstance(rec["district"], str) or not rec["district"]:
                    raise BuildError(f"{sheet}: a Superintendent row has no School District at row {rnum}")
                rows.append(rec)
        counts[sheet] = n
    return rows, counts


def norm_key(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if ord(ch) < 128).lower()
    words = re.sub(r"[^a-z0-9]+", " ", s).split()
    return " ".join(w for w in words if w not in ("school", "district", "public", "schools", "no") and not w.isdigit())


def slugify(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def read_ccd(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        text = z.read(CCD_CSV).decode("utf-8-sig")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as e:
        raise BuildError(f"CCD zip cannot be read: {type(e).__name__}")
    rows = [r for r in csv.DictReader(io.StringIO(text, newline="")) if r["ST"] == "WA" and r["LEAID"].startswith("53")]
    if not rows:
        raise BuildError("CCD file has no Washington rows")
    return rows


def load_manual(path=None):
    p = path or os.path.join(HERE, "leaid_manual.csv")
    with open(p, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        if tuple(rd.fieldnames or ()) != MANUAL_FIELDS:
            raise BuildError("leaid_manual.csv header differs from the manual-match field list")
        entries = list(rd)
    names = [e["district"] for e in entries]
    if sorted(names) != sorted(MANUAL_NAMES) or len(names) != len(set(names)):
        raise BuildError("leaid_manual.csv must hold exactly one entry for each of the 30 manual-match districts")
    return {e["district"]: e for e in entries}


def check_manual(manual, ccd, auto_leaids):
    by_leaid = {r["LEAID"]: r for r in ccd}
    used = {}
    for d, e in manual.items():
        st = e["status"]
        if st not in STATUSES:
            raise BuildError(f"manual entry status is not pending, verified or unresolved")
        if st == "verified":
            for k in ("nces_leaid", "ccd_lea_name", "state_district_id", "evidence_url", "evidence_read_date", "evidence_sha256",
                      "evidence_locator", "evidence_note", "reviewer", "reviewed_at"):
                if not e[k].strip():
                    raise BuildError(f"verified manual entry lacks {k}")
            row = by_leaid.get(e["nces_leaid"])
            if row is None or row["SY_STATUS_TEXT"] != "Open":
                raise BuildError("verified manual entry LEAID is not an open 2025-26 Washington CCD row")
            if row["LEA_NAME"] != e["ccd_lea_name"] or row["ST_LEAID"] != e["state_district_id"]:
                raise BuildError("verified manual entry CCD name or state ID differs from the pinned CCD row")
            if e["nces_leaid"] in auto_leaids or e["nces_leaid"] in used:
                raise BuildError("manual LEAID duplicates another district's LEAID")
            used[e["nces_leaid"]] = d
        else:
            if e["nces_leaid"].strip() or e["state_district_id"].strip():
                raise BuildError("a pending or unresolved manual entry must keep its LEAID and state ID empty")
            if st == "pending" and e["leaid_na_reason"] != "pending_review":
                raise BuildError("a pending manual entry needs leaid_na_reason pending_review")
            if st == "unresolved" and e["leaid_na_reason"] not in NA_REASONS[:3]:
                raise BuildError("an unresolved manual entry needs a reason: not_in_current_ccd, ambiguous or insufficient_evidence")
            if st == "pending":
                for k in ("evidence_url", "evidence_read_date", "evidence_sha256", "evidence_locator", "evidence_note"):
                    if not e[k].strip():
                        raise BuildError(f"pending manual entry lacks {k}")


class District:
    def __init__(self, name):
        self.name = name
        self.rows = []
        self.leaid = None
        self.state_id = None
        self.match_basis = "none"
        self.na_reason = None
        self.slug = slugify(name)

    @property
    def matched(self):
        return self.leaid is not None

    @property
    def key(self):
        return f"{self.slug}-{self.leaid}" if self.matched else self.slug + "-unmatched"

    @property
    def path(self):
        return f"/wa/{self.key}/"

    @property
    def rel(self):
        return f"wa/{self.key}/index.html"

    @property
    def json_path(self):
        return f"/api/v1/wa/{self.leaid}.json" if self.matched else f"/api/v1/wa/unmatched/{self.slug}.json"

    @property
    def json_rel(self):
        return self.json_path.lstrip("/")


class Model:
    def __init__(self, rows, districts, pin, sheet_counts):
        self.rows = rows
        self.districts = districts
        self.pin = pin
        self.sheet_counts = sheet_counts
        self.order = sorted(districts.values(), key=lambda d: (d.name.casefold(), d.name))

    def counts(self):
        ds = list(self.districts.values())
        return {
            "rows": len(self.rows), "districts": len(ds),
            "auto_districts": sum(1 for d in ds if d.match_basis == "ccd_normalized_name"),
            "auto_rows": sum(len(d.rows) for d in ds if d.match_basis == "ccd_normalized_name"),
            "manual_reviewed_districts": sum(1 for d in ds if d.match_basis == "manual_reviewed"),
            "unmatched_districts": sum(1 for d in ds if not d.matched),
            "sheet_rows": self.sheet_counts,
        }


def build_model(pin, raw, manual_path=None):
    src, sheet_counts = read_workbook(raw[OSPI])
    ccd = read_ccd(raw[CCD])
    manual = load_manual(manual_path)
    by_key = {}
    for r in ccd:
        by_key.setdefault(norm_key(r["LEA_NAME"]), []).append(r)
    districts = {}
    for rec in src:
        districts.setdefault(rec["district"], District(rec["district"])).rows.append(rec)
    unmatched = []
    leaid_owner = {}
    for d in districts.values():
        k = norm_key(d.name)
        c = by_key.get(k, []) if k else []
        if len(c) == 1:
            d.leaid, d.state_id, d.match_basis = c[0]["LEAID"], c[0]["ST_LEAID"], "ccd_normalized_name"
            if d.leaid in leaid_owner:
                raise BuildError("two OSPI district names reach the same LEAID")
            leaid_owner[d.leaid] = d.name
        else:
            unmatched.append(d.name)
    if sorted(unmatched) != sorted(MANUAL_NAMES):
        raise BuildError("the districts left unmatched by the automatic rule differ from the 30-name manual-match list")
    check_manual(manual, ccd, set(leaid_owner))
    for name in unmatched:
        d, e = districts[name], manual[name]
        if e["status"] == "verified":
            d.leaid, d.state_id, d.match_basis = e["nces_leaid"], e["state_district_id"], "manual_reviewed"
        else:
            d.match_basis, d.na_reason = "none", e["leaid_na_reason"]
    urls = set()
    for d in districts.values():
        for u in (d.path, d.json_path):
            if u in urls:
                raise BuildError("two Washington pages or JSON files would share a URL")
            urls.add(u)
    out_rows = []
    sha = "sha256:" + pin["files"][OSPI]
    pos = {id(d): 0 for d in districts.values()}
    for rec in src:
        d = districts[rec["district"]]
        row = {"school_year": pin["school_year"], "district": d.name, "nces_leaid": d.leaid, "state_district_id": d.state_id,
               "title": rec["title"]}
        for f in NUMERIC:
            row[f] = rec[f]
        row.update({"match_basis": d.match_basis, "leaid_na_reason": d.na_reason, "source_agency": SOURCE_AGENCY,
                    "source_url": pin["sources"][OSPI], "sha256": sha, "retrieved_at": pin["retrieved_at"],
                    "page_ref": rec["page_ref"]})
        d.rows[pos[id(d)]] = row
        pos[id(d)] += 1
        out_rows.append(row)
    return Model(out_rows, districts, pin, sheet_counts)


def load(data_dir, pin_path=None, manual_path=None):
    pin = load_pin(pin_path)
    raw = read_inputs(pin, data_dir)
    return build_model(pin, raw, manual_path), raw
