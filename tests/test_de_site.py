import csv
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests import k12_de_helpers as H  # noqa: E402
from tools.de_site import build as B, copy as C, data as D, render as R  # noqa: E402
from tools import de_release_guard as G  # noqa: E402

DATA = None


def setUpModule():
    global DATA
    DATA = H.ensure_inputs()


def raw_inputs():
    pin = D.load_pin()
    return pin, D.read_inputs(pin, DATA)


def write(p, text):
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


class Inputs(unittest.TestCase):
    def test_pins_match(self):
        pin, raw = raw_inputs()
        self.assertEqual(D.sha256_hex(raw[D.DE]), "7ca6206152038578dc2ac78943fb7c189d5823332e1eb2595070c47de5f9c41b")
        self.assertEqual(D.sha256_hex(raw[D.CCD]), "376539484b400c0c6d72d100766dc7acacc8725f464556062e2920b3a9b6a64c")

    def test_missing_changed_or_empty_input_stops_the_build(self):
        pin, raw = raw_inputs()
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(D.BuildError):
                D.read_inputs(pin, t)
            for name in D.INPUTS:
                shutil.copy(os.path.join(DATA, name), os.path.join(t, name))
            D.read_inputs(pin, t)
            for name in D.INPUTS:
                p = os.path.join(t, name)
                b = bytearray(raw[name])
                b[-1] ^= 1
                with open(p, "wb") as f:
                    f.write(b)
                with self.assertRaises(D.BuildError):
                    D.read_inputs(pin, t)
                with open(p, "wb") as f:
                    f.write(b"")
                with self.assertRaises(D.BuildError):
                    D.read_inputs(pin, t)
                shutil.copy(os.path.join(DATA, name), p)
        with self.assertRaises(D.BuildError):
            D.read_inputs(pin, None)

    def test_error_body_and_truncation_stop_the_build(self):
        with self.assertRaises(D.BuildError):
            D.read_rows(b'{"error": true, "message": "x"}')
        row = {"schoolyear": "2025", "districtcode": "10", "district": "X", "schoolcode": "0",
               "job_classification": "Superintendent", "subgroup": "All Educators", "experience": "ALL"}
        with self.assertRaises(D.BuildError):
            D.read_rows(json.dumps([row] * D.LIMIT).encode())

    def test_metadata_changes_stop(self):
        cols = [{"fieldName": k, "dataTypeName": v} for k, v in D.META_FIELDS.items()]
        D.check_metadata({"columns": cols, "licenseId": "PUBLIC_DOMAIN"})
        with self.assertRaises(D.BuildError):
            D.check_metadata({"columns": cols, "licenseId": "CC_BY"})
        renamed = [dict(c) for c in cols]
        renamed[0]["fieldName"] = "school_year"
        with self.assertRaises(D.BuildError):
            D.check_metadata({"columns": renamed, "licenseId": "PUBLIC_DOMAIN"})
        with self.assertRaises(D.BuildError):
            D.check_metadata({"columns": cols + [{"fieldName": "extra", "dataTypeName": "text"}], "licenseId": "PUBLIC_DOMAIN"})
        typed = [dict(c) for c in cols]
        typed[1]["dataTypeName"] = "text"
        with self.assertRaises(D.BuildError):
            D.check_metadata({"columns": typed, "licenseId": "PUBLIC_DOMAIN"})


def base_row(**kw):
    r = {"schoolyear": "2025", "districtcode": "10", "district": "Caesar Rodney School District", "schoolcode": "0",
         "organization": "x", "staff_type": "Professional", "staff_category": "Official/Administrative",
         "job_classification": "Superintendent", "subgroup": "All Educators", "experience": "ALL",
         "educators_fte": "1", "average_total_salary": "1", "average_state_salary": "1"}
    r.update(kw)
    return r


class Selection(unittest.TestCase):
    def test_only_selected_rows(self):
        rows = [base_row(),
                base_row(districtcode="0", district="State of Delaware"),
                base_row(districtcode="11", schoolcode="5"),
                base_row(districtcode="12", job_classification="Assistant Superintendent"),
                base_row(districtcode="13", job_classification="Teacher"),
                base_row(districtcode="14", subgroup="Female"),
                base_row(districtcode="15", experience="1-5"),
                base_row(districtcode="16", schoolyear="2024")]
        got = D.read_rows(json.dumps(rows).encode())
        self.assertEqual([r["districtcode"] for r in got], ["10"])

    def test_duplicates_fail(self):
        for second in (base_row(), base_row(average_total_salary="2")):
            with self.assertRaises(D.BuildError):
                D.read_rows(json.dumps([base_row(), second]).encode())

    def test_demographic_or_name_field_fails(self):
        for f in ("race", "gender", "average_years_of_age", "last_name"):
            with self.assertRaises(D.BuildError):
                D.read_rows(json.dumps([base_row(**{f: "x"})]).encode())

    def test_invalid_numbers_fail(self):
        for bad in ("abc", "NaN", "Infinity", "-1"):
            with self.assertRaises(D.BuildError):
                D.read_rows(json.dumps([base_row(average_total_salary=bad)]).encode())

    def test_missing_null_empty_zero(self):
        rows = D.read_rows(json.dumps([
            base_row(),
            base_row(districtcode="11", average_local_salary=None),
            base_row(districtcode="12", average_local_salary=""),
            base_row(districtcode="13", average_local_salary="0"),
        ]).encode())
        self.assertEqual([r.get("average_local_salary") for r in rows], [None, None, "", "0"])
        self.assertEqual(R.display("de_average_local_salary", None)[0], "Not reported")
        self.assertEqual(R.display("de_average_local_salary", "0")[0], "$0.00")
        self.assertEqual(R.display("de_educators_fte", "0")[0], "0")
        self.assertEqual(R.money("221417.82999999999"), "$221,417.83")
        self.assertEqual(R.money("1.005"), "$1.01")


class Matching(unittest.TestCase):
    def ccd(self):
        _, raw = raw_inputs()
        return D.read_ccd(raw[D.CCD])

    def test_all_22_match_spec_table(self):
        model, _ = D.load(DATA)
        got = {d.code: (d.name, d.state_id, d.leaid, d.match_basis) for d in model.districts}
        self.assertEqual(len(got), 22)
        self.assertEqual(got["10"], ("Caesar Rodney School District", "DE-10", "1000180", "ccd_state_id"))
        self.assertEqual(got["9606"], ("First State Montessori Academy", "DE-9606", "1000054", "ccd_state_id"))
        self.assertEqual(got["39"][0], "POLYTECH School District")
        self.assertTrue(all(v[3] == "ccd_state_id" for v in got.values()))

    def test_non_delaware_ccd_row_does_not_match(self):
        ccd = [r for r in self.ccd() if r["ST_LEAID"] != "DE-10"]
        ccd.append({"ST": "NJ", "ST_LEAID": "DE-10", "LEAID": "1099999", "LEA_NAME": "Caesar Rodney School District"})
        self.assertEqual(D.match("10", "Caesar Rodney School District", ccd)[3], "not_in_current_ccd")

    def test_missing_ambiguous_and_renamed(self):
        ccd = self.ccd()
        self.assertEqual(D.match("9999", "Nowhere", ccd)[3], "not_in_current_ccd")
        dup = ccd + [dict([r for r in ccd if r["ST_LEAID"] == "DE-10"][0], LEAID="1000999")]
        self.assertEqual(D.match("10", "Caesar Rodney School District", dup)[3], "ambiguous")
        self.assertEqual(D.match("10", "Other Name", ccd)[3], "name_mismatch")

    def test_duplicate_leaid_fails(self):
        pin, raw = raw_inputs()
        rows = json.loads(raw[D.DE])
        rows.append(dict(rows[0], districtcode="11"))
        ccd_rows = self.ccd()
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw[D.CCD])) as z, zipfile.ZipFile(buf, "w") as out:
            text = z.read(D.CCD_CSV).decode("utf-8-sig")
            rd = list(csv.DictReader(io.StringIO(text, newline="")))
            src = [r for r in rd if r["ST"] == "DE" and r["ST_LEAID"] == "DE-10"][0]
            rd.append(dict(src, ST_LEAID="DE-11", LEA_NAME=rows[0]["district"]))
            s = io.StringIO(newline="")
            w = csv.DictWriter(s, fieldnames=list(rd[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rd)
            out.writestr(D.CCD_CSV, s.getvalue())
        with self.assertRaises(D.BuildError):
            D.build_model(pin, {D.DE: json.dumps(rows).encode(), D.CCD: buf.getvalue()}, expect_rows=None)

    def test_slug_escapes_and_empty(self):
        self.assertEqual(D.slugify("New Castle County Vocational-Technical School District"),
                         "new-castle-county-vocational-technical-school-district")
        self.assertEqual(D.slugify("&&&"), "district")
        self.assertEqual(R.esc("A & <B>"), "A &amp; &lt;B&gt;")


class Outputs(unittest.TestCase):
    def test_committed_tree_matches_build(self):
        rep, stale = B.run(B.ROOT, DATA, check=True)
        self.assertEqual(stale, [])
        self.assertEqual(rep["rows"], 22)
        self.assertEqual(rep["sitemap_urls"], 1876)

    def test_values_cell_by_cell(self):
        _, raw = raw_inputs()
        src = {str(r["districtcode"]): r for r in json.loads(raw[D.DE])}
        with open(os.path.join(B.ROOT, B.CSV_REL), encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(tuple(rows[0]), D.CSV_FIELDS)
        self.assertEqual(len(rows), 22)
        for row in rows:
            s = src[row["de_districtcode"]]
            for k, f in D.NUMERIC.items():
                self.assertEqual(row[k], s.get(f, ""))
            self.assertEqual(row["district"], s["district"])
            self.assertEqual(row["de_attribution"], C.ATTRIBUTION)
            self.assertEqual(row["measure_type"], "average_salary")
            page = None
            for d in os.listdir(os.path.join(B.ROOT, "de")):
                if d.endswith("-" + row["nces_leaid"]):
                    with open(os.path.join(B.ROOT, "de", d, "index.html"), encoding="utf-8") as fh:
                        page = fh.read()
            self.assertIsNotNone(page)
            for k in D.NUMERIC:
                if row[k]:
                    self.assertIn(f'data-col="{k}" data-value="{row[k]}"', page)
            with open(os.path.join(B.ROOT, "api/v1/de", row["nces_leaid"] + ".json"), encoding="utf-8") as fh:
                doc = json.load(fh)
            self.assertEqual(doc["measure_type"], "average_salary")
            self.assertEqual(doc["notice"], C.NOTICE)
            for k in D.NUMERIC:
                self.assertEqual(doc["rows"][0][k], row[k] or None)

    def test_hub_order_links_and_notice(self):
        hub = B.read(os.path.join(B.ROOT, "de/index.html"))
        model, _ = D.load(DATA)
        names = [d.name for d in model.order]
        self.assertEqual(names, sorted(names, key=str.casefold))
        pos = [hub.index(">" + R.esc(n) + "</a>") for n in names]
        self.assertEqual(pos, sorted(pos))
        for d in model.order:
            self.assertEqual(hub.count(f'href="{d.path}"'), 1)
            page = B.read(os.path.join(B.ROOT, d.rel))
            self.assertIn('href="/de/"', page)
            self.assertIn(C.NOTICE, page)
            self.assertLess(page.index("<table"), page.index("de-attribution"))
        self.assertIn(C.NOTICE, hub)
        self.assertNotIn("Person", hub)

    def test_shared_files_only_add_delaware(self):
        import subprocess
        for rel in B.SHARED:
            now = B.read(os.path.join(B.ROOT, rel))
            base = subprocess.run(["git", "-C", B.ROOT, "show", "a2629b65:" + rel], capture_output=True, check=True).stdout.decode()
            self.assertEqual(B.strip_shared(rel, now), base, rel)
        llms = B.read(os.path.join(B.ROOT, "llms.txt"))
        self.assertTrue(llms.rstrip("\n").splitlines()[-1].startswith("Partial FTE:"))

    def test_guard_passes_and_fails_closed(self):
        self.assertEqual(G.run(B.ROOT, DATA, log=lambda *_: None), [])
        with tempfile.TemporaryDirectory() as t:
            site = os.path.join(t, "site")
            shutil.copytree(B.ROOT, site, ignore=shutil.ignore_patterns(".git"))
            os.symlink(os.path.join(B.ROOT, ".git"), os.path.join(site, ".git"))
            p = os.path.join(site, "de/index.html")
            s = B.read(p)
            write(p, s.replace(C.NOTICE, "", 1))
            self.assertTrue(any("notice" in h for h in G.run(site, DATA, log=lambda *_: None)))
            write(p, s.replace(C.ATTRIBUTION.split(" Dataset")[0], "", 1))
            self.assertTrue(G.run(site, DATA, log=lambda *_: None))
            write(p, s)
            write(os.path.join(site, "de", "extra.html"), "x")
            self.assertTrue(any("allowlist" in h for h in G.run(site, DATA, log=lambda *_: None)))
            os.remove(os.path.join(site, "de", "extra.html"))
            shutil.copy(os.path.join(DATA, D.DE), os.path.join(site, D.DE))
            self.assertTrue(any("raw input" in h for h in G.run(site, DATA, log=lambda *_: None)))


if __name__ == "__main__":
    unittest.main()
