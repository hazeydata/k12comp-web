import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import k12_wa_helpers as WA
import zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from tools.wa_site import build as B
from tools.wa_site import copy as C
from tools.wa_site import data as D
from tools.wa_site import render as R
import wa_release_guard as G

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
SYN_NAME = "Zzyzx Qorvax"
SYN_CERT = "CERT-SYN-99117"
DROPPED = {
    1: "LOC-SYN",
    2: "BLDG-SYN",
    3: SYN_NAME,
    4: "SEX-SYN",
    5: "HISP-SYN",
    6: "RACE-SYN",
    7: "DEG-SYN",
    8: "EXP-SYN",
    16: SYN_CERT,
    17: "Qorvax",
    18: ",",
    19: "Z",
    20: "Zzyzx",
}
NUMERIC_COLS = {
    "wa_cert_fte": "K",
    "wa_clas_fte": "L",
    "wa_base_salary": "M",
    "wa_total_salary": "N",
    "wa_insurance_benefits": "O",
    "wa_mandatory_benefits": "P",
    "wa_cert_base_salary": "V",
    "wa_clas_base_salary": "W",
}


def data_dir():
    return WA.ensure_inputs()


def col_letter(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s



def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()

def load_sheets(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    sst = D.shared_strings(z)
    targets = D.sheet_targets(z)
    sheets = {}
    for name in D.SHEETS:
        sheets[name] = ET.fromstring(z.read(targets[name]))
    return z, sst, targets, sheets


def cell_text(c, sst):
    return D.cell_value(c, sst)


def superintendent_rows(sheet, sst):
    out = []
    header = True
    for row in sheet.findall(M + "sheetData/" + M + "row"):
        cells = {D.col_index(c.get("r")): c for c in row.findall(M + "c")}
        if header:
            header = False
            continue
        duty = cells.get(9)
        if duty is not None and cell_text(duty, sst) == D.TITLE:
            out.append((row, cells))
    return out


def set_inline(row, cells, idx, text, rownum):
    ref = f"{col_letter(idx)}{rownum}"
    c = cells.get(idx)
    if c is None:
        c = ET.SubElement(row, M + "c")
        c.set("r", ref)
        cells[idx] = c
    c.set("t", "inlineStr")
    for child in list(c):
        c.remove(child)
    is_el = ET.SubElement(c, M + "is")
    t = ET.SubElement(is_el, M + "t")
    t.text = text


def drop_cell(row, cells, idx):
    c = cells.get(idx)
    if c is not None:
        row.remove(c)
        del cells[idx]


def rewrite_xlsx(src, sheets, targets):
    zin = zipfile.ZipFile(src)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            for name, path in targets.items():
                if item.filename == path and name in sheets:
                    data = ET.tostring(sheets[name], encoding="utf-8", xml_declaration=True)
            zout.writestr(item, data)
    zin.close()
    return bio.getvalue()


def model_from_bytes(ospi_bytes, ccd_bytes=None, manual_path=None):
    pin = dict(D.load_pin())
    pin["files"] = dict(pin["files"])
    pin["files"][D.OSPI] = hashlib.sha256(ospi_bytes).hexdigest()
    raw = {D.OSPI: ospi_bytes}
    if ccd_bytes is None:
        with open(os.path.join(data_dir(), D.CCD), "rb") as f:
            ccd_bytes = f.read()
    pin["files"][D.CCD] = hashlib.sha256(ccd_bytes).hexdigest()
    raw[D.CCD] = ccd_bytes
    return D.build_model(pin, raw, manual_path), pin


class Fixtures(unittest.TestCase):
    def test_dropped_columns_do_not_leak_and_unknown_column_fails(self):
        src = os.path.join(data_dir(), D.OSPI)
        z, sst, targets, sheets = load_sheets(read_bytes(src))
        planted = 0
        for name, sheet in sheets.items():
            for row, cells in superintendent_rows(sheet, sst):
                rownum = row.get("r")
                for idx, text in DROPPED.items():
                    set_inline(row, cells, idx, text, rownum)
                planted += 1
        self.assertEqual(planted, 277)
        edited = rewrite_xlsx(src, sheets, targets)
        model, _ = model_from_bytes(edited)
        blob = json.dumps(model.rows, default=str)
        self.assertNotIn(SYN_NAME, blob)
        self.assertNotIn(SYN_CERT, blob)
        self.assertNotIn("Qorvax", blob)
        for r in model.rows:
            self.assertEqual(set(r), set(D.ROW_FIELDS))

        z, sst, targets, sheets = load_sheets(read_bytes(src))
        sheet = sheets[D.SHEETS[0]]
        header = sheet.find(M + "sheetData/" + M + "row")
        cells = {D.col_index(c.get("r")): c for c in header.findall(M + "c")}
        set_inline(header, cells, 23, "Unexpected Column", header.get("r"))
        edited = rewrite_xlsx(src, sheets, targets)
        with self.assertRaises(D.BuildError) as cm:
            model_from_bytes(edited)
        self.assertIn("column", str(cm.exception).lower())

    def test_blank_numeric_cells_stay_distinct_from_zero(self):
        src = os.path.join(data_dir(), D.OSPI)
        z, sst, targets, sheets = load_sheets(read_bytes(src))
        target_ref = None
        for name, sheet in sheets.items():
            rows = superintendent_rows(sheet, sst)
            if rows and target_ref is None:
                row, cells = rows[0]
                target_ref = f"{name}!{row.get('r')}"
                for col in NUMERIC_COLS.values():
                    idx = D.col_index(col + "1")
                    drop_cell(row, cells, idx)
                break
        edited = rewrite_xlsx(src, sheets, targets)
        model, _ = model_from_bytes(edited)
        row = next(r for r in model.rows if r["page_ref"] == target_ref)
        for f in D.NUMERIC:
            self.assertIsNone(row[f], f)
        csv_text = R.csv_text(model.rows)
        parsed = list(csv.DictReader(io.StringIO(csv_text, newline="")))
        csv_row = next(r for r in parsed if r["page_ref"] == target_ref)
        for f in D.NUMERIC:
            self.assertEqual(csv_row[f], "")
        district = model.districts[row["district"]]
        page = R.district_page(R.Chrome(ROOT), district)
        self.assertIn(C.NOT_COLLECTED, page)
        doc = json.loads(R.district_json(district, model.pin))
        jrow = next(r for r in doc["rows"] if r["page_ref"] == target_ref)
        for f in D.NUMERIC:
            self.assertIsNone(jrow[f])
        zeros = [r for r in model.rows if r["wa_clas_fte"] == 0]
        self.assertGreaterEqual(len(zeros), 276)

    def test_identical_rows_stay_separate(self):
        src = os.path.join(data_dir(), D.OSPI)
        z, sst, targets, sheets = load_sheets(read_bytes(src))
        found = []
        for name, sheet in sheets.items():
            for row, cells in superintendent_rows(sheet, sst):
                dist = cell_text(cells[0], sst) if 0 in cells else None
                if dist == "Battle Ground":
                    found.append((name, row, cells, sst))
        self.assertEqual(len(found), 2)
        _, row_a, cells_a, _ = found[0]
        _, row_b, cells_b, _ = found[1]
        for idx in list(NUMERIC_COLS.values()):
            i = D.col_index(idx + "1")
            src_cell = cells_a.get(i)
            if src_cell is None:
                drop_cell(row_b, cells_b, i)
                continue
            dst = cells_b.get(i)
            if dst is None:
                dst = ET.SubElement(row_b, M + "c")
                dst.set("r", f"{idx}{row_b.get('r')}")
                cells_b[i] = dst
            dst.attrib.clear()
            dst.attrib.update(src_cell.attrib)
            dst.set("r", f"{idx}{row_b.get('r')}")
            for child in list(dst):
                dst.remove(child)
            for child in list(src_cell):
                dst.append(child)
        edited = rewrite_xlsx(src, sheets, targets)
        model, _ = model_from_bytes(edited)
        rows = [r for r in model.rows if r["district"] == "Battle Ground"]
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["page_ref"], rows[1]["page_ref"])
        for f in D.NUMERIC:
            self.assertEqual(rows[0][f], rows[1][f], f)

    def test_duplicate_ccd_key_does_not_auto_match(self):
        with open(os.path.join(data_dir(), D.CCD), "rb") as f:
            ccd_raw = f.read()
        zin = zipfile.ZipFile(io.BytesIO(ccd_raw))
        text = zin.read(D.CCD_CSV).decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text, newline="")))
        fields = list(rows[0].keys())
        wa = [r for r in rows if r["ST"] == "WA" and r["LEAID"].startswith("53")]
        sample = next(r for r in wa if D.norm_key(r["LEA_NAME"]) == D.norm_key("Adna"))
        dup = dict(sample)
        dup["LEAID"] = "5399999"
        dup["ST_LEAID"] = "WA-99999"
        rows.append(dup)
        buf = io.StringIO(newline="")
        w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == D.CCD_CSV:
                    data = buf.getvalue().encode("utf-8")
                zout.writestr(item, data)
        with open(os.path.join(data_dir(), D.OSPI), "rb") as f:
            ospi = f.read()
        with self.assertRaises(D.BuildError):
            model_from_bytes(ospi, out.getvalue())

    def test_crosswalk_transition_removes_unmatched_files(self):
        with tempfile.TemporaryDirectory(prefix="k12wa-xwalk-") as d:
            site = os.path.join(d, "site")
            os.makedirs(site)
            tar = subprocess.run(["git", "-C", ROOT, "archive", B and "a82910e2c0bbe55e13b349e886e64b451d4d0376"], capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", site], input=tar, check=True)
            manual = os.path.join(d, "manual.csv")
            with open(os.path.join(ROOT, "tools", "wa_site", "leaid_manual.csv"), encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
                fields = list(rows[0].keys())

            def write_manual(path, entries):
                with open(path, "w", encoding="utf-8", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
                    w.writeheader()
                    w.writerows(entries)

            initial = os.path.join(d, "pending.csv")
            pending = [dict(r) for r in rows]
            for r in pending:
                if r["district"] == "Bainbridge":
                    r.update(status="pending", nces_leaid="", ccd_lea_name="", state_district_id="",
                             reviewer="", reviewed_at="", leaid_na_reason="pending_review")
            write_manual(initial, pending)
            B.run(site, data_dir(), manual_path=initial)
            old_page = os.path.join(site, "wa", "bainbridge-unmatched", "index.html")
            old_json = os.path.join(site, "api", "v1", "wa", "unmatched", "bainbridge.json")
            self.assertTrue(os.path.isfile(old_page))
            self.assertTrue(os.path.isfile(old_json))
            for r in rows:
                if r["district"] == "Bainbridge":
                    r["status"] = "verified"
                    r["nces_leaid"] = "5300330"
                    r["ccd_lea_name"] = "Bainbridge Island School District"
                    r["state_district_id"] = "WA-18303"
                    r["reviewer"] = "fixture-reviewer"
                    r["reviewed_at"] = "2026-12-31"
                    r["leaid_na_reason"] = ""
            write_manual(manual, rows)
            B.run(site, data_dir(), manual_path=manual)
            self.assertFalse(os.path.exists(old_page))
            self.assertFalse(os.path.exists(old_json))
            self.assertTrue(os.path.isfile(os.path.join(site, "wa", "bainbridge-5300330", "index.html")))
            self.assertTrue(os.path.isfile(os.path.join(site, "api", "v1", "wa", "5300330.json")))


class GuardPlants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="k12wa-gplant-")
        cls.site = os.path.join(cls.tmp.name, "site")
        shutil.copytree(ROOT, cls.site, ignore=shutil.ignore_patterns(".git", "__pycache__"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def guard(self, site=None, data=None):
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            return G.run(site or self.site, data or data_dir(), ROOT, log=lambda *_: None)

    def test_planted_person_name_in_output_fails(self):
        p = os.path.join(self.site, "wa", "index.html")
        with open(p, encoding="utf-8", newline="") as f:
            old = f.read()
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(old.replace("</h1>", "</h1><p>" + SYN_NAME + "</p>", 1))
        try:
            hits = self.guard()
        finally:
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(old)
        self.assertTrue(hits)

    def test_synthetic_district_name_matching_name_column_fails_guard(self):
        src = os.path.join(data_dir(), D.OSPI)
        z, sst, targets, sheets = load_sheets(read_bytes(src))
        changed = False
        for name, sheet in sheets.items():
            for row, cells in superintendent_rows(sheet, sst):
                set_inline(row, cells, 0, SYN_NAME, row.get("r"))
                set_inline(row, cells, 3, SYN_NAME, row.get("r"))
                changed = True
                break
            if changed:
                break
        edited = rewrite_xlsx(src, sheets, targets)
        d = os.path.join(self.tmp.name, "inputs")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, D.OSPI), "wb") as f:
            f.write(edited)
        shutil.copyfile(os.path.join(data_dir(), D.CCD), os.path.join(d, D.CCD))
        with self.assertRaises((G.GuardError, D.BuildError)):
            self.guard(data=d)

    def test_raw_workbook_in_tree_fails(self):
        p = os.path.join(self.site, "tools", "planted-source.xlsx")
        with open(p, "wb") as f:
            f.write(b"PK")
        try:
            hits = self.guard()
        finally:
            os.remove(p)
        self.assertTrue(any("raw file" in h for h in hits))
