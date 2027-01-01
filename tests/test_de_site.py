import contextlib
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests import k12_de_helpers as H  # noqa: E402
from tools.de_site import build as B, copy as C, data as D, render as R  # noqa: E402
from tools import de_release_guard as G  # noqa: E402

SOURCE = None


def setUpModule():
    global SOURCE
    SOURCE = D.read_inputs(D.load_pin(), H.ensure_inputs())


class DelawareTest(unittest.TestCase):
    def setUp(self):
        own = tempfile.TemporaryDirectory(prefix="k12-de-test-")
        self.addCleanup(own.cleanup)
        self.data = own.name
        for name, raw in SOURCE.items():
            with open(os.path.join(self.data, name), "wb") as f:
                f.write(raw)

    def raw_inputs(self):
        pin = D.load_pin()
        return pin, D.read_inputs(pin, self.data)


def write(p, text):
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


class Inputs(DelawareTest):
    def test_pins_match(self):
        pin, raw = self.raw_inputs()
        self.assertEqual(D.sha256_hex(raw[D.DE]), "7ca6206152038578dc2ac78943fb7c189d5823332e1eb2595070c47de5f9c41b")
        self.assertEqual(D.sha256_hex(raw[D.CCD]), "376539484b400c0c6d72d100766dc7acacc8725f464556062e2920b3a9b6a64c")

    def test_missing_changed_or_empty_input_stops_the_build(self):
        pin, raw = self.raw_inputs()
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(D.BuildError):
                D.read_inputs(pin, t)
            for name in D.INPUTS:
                shutil.copy(os.path.join(self.data, name), os.path.join(t, name))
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
                shutil.copy(os.path.join(self.data, name), p)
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


class Selection(DelawareTest):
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


class Matching(DelawareTest):
    def ccd(self):
        _, raw = self.raw_inputs()
        return D.read_ccd(raw[D.CCD])

    def test_all_22_match_spec_table(self):
        model, _ = D.load(self.data)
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
        pin, raw = self.raw_inputs()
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


class Outputs(DelawareTest):
    def test_committed_tree_matches_build(self):
        rep, stale = B.run(B.ROOT, self.data, check=True)
        self.assertEqual(stale, [])
        self.assertEqual(rep["rows"], 22)
        self.assertEqual(rep["sitemap_urls"], 1876)

    def test_values_cell_by_cell(self):
        _, raw = self.raw_inputs()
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
        model, _ = D.load(self.data)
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
        self.assertEqual(G.run(B.ROOT, self.data, log=lambda *_: None), [])
        with tempfile.TemporaryDirectory() as t:
            site = os.path.join(t, "site")
            shutil.copytree(B.ROOT, site, ignore=shutil.ignore_patterns(".git"))
            os.symlink(os.path.join(B.ROOT, ".git"), os.path.join(site, ".git"))
            p = os.path.join(site, "de/index.html")
            s = B.read(p)
            write(p, s.replace(C.NOTICE, "", 1))
            self.assertTrue(any("notice" in h for h in G.run(site, self.data, log=lambda *_: None)))
            write(p, s.replace(C.ATTRIBUTION.split(" Dataset")[0], "", 1))
            self.assertTrue(G.run(site, self.data, log=lambda *_: None))
            write(p, s)
            write(os.path.join(site, "de", "extra.html"), "x")
            self.assertTrue(any("allowlist" in h for h in G.run(site, self.data, log=lambda *_: None)))
            os.remove(os.path.join(site, "de", "extra.html"))
            shutil.copy(os.path.join(self.data, D.DE), os.path.join(site, D.DE))
            self.assertTrue(any("raw input" in h for h in G.run(site, self.data, log=lambda *_: None)))


class Regressions(DelawareTest):
    def meta(self):
        return {"columns": [{"fieldName": k, "dataTypeName": v} for k, v in D.META_FIELDS.items()],
                "licenseId": "PUBLIC_DOMAIN"}

    def test_downloads_check_live_metadata_first(self):
        pin, raw = self.raw_inputs()
        good = self.meta()
        license_changed = dict(good, licenseId="CC_BY")
        fields_changed = {"columns": good["columns"][1:], "licenseId": "PUBLIC_DOMAIN"}
        failures = [
            ("license", json.dumps(license_changed).encode()),
            ("fields", json.dumps(fields_changed).encode()),
            ("invalid json", b"not json"),
            ("error object", b'{"error": true}'),
            ("empty", b""),
            ("network", OSError("unavailable")),
        ]
        for label, response in failures:
            for entry in ("tests", "workflow"):
                with self.subTest(label=label, entry=entry), tempfile.TemporaryDirectory() as t:
                    calls = []

                    def fake(url, timeout=None):
                        calls.append(url)
                        if isinstance(response, Exception):
                            raise response
                        return io.BytesIO(response)

                    with patch.dict(os.environ, {}, clear=False), patch.object(tempfile, "tempdir", t), \
                            patch.object(D.urllib.request, "urlopen", side_effect=fake):
                        os.environ.pop("K12_DE_DATA_DIR", None)
                        if entry == "tests":
                            with self.assertRaises(D.BuildError), patch.object(H, "_downloads", None):
                                H.ensure_inputs()
                            self.assertNotIn("K12_DE_DATA_DIR", os.environ)
                        else:
                            with contextlib.redirect_stderr(io.StringIO()):
                                self.assertEqual(D.main(["--download", os.path.join(t, "out")]), 2)
                    self.assertEqual(calls, [pin["metadata_url"]])
                    self.assertEqual(os.listdir(t), [])

        for entry in ("tests", "workflow"):
            with self.subTest(entry=entry), tempfile.TemporaryDirectory() as t:
                calls = []
                payloads = {pin["metadata_url"]: json.dumps(good).encode()}
                payloads.update({pin["sources"][n]: raw[n] for n in D.INPUTS})

                def fake_ok(url, timeout=None):
                    calls.append(url)
                    return io.BytesIO(payloads[url])

                with patch.dict(os.environ, {}, clear=False), patch.object(tempfile, "tempdir", t), \
                        patch.object(D.urllib.request, "urlopen", side_effect=fake_ok):
                    os.environ.pop("K12_DE_DATA_DIR", None)
                    if entry == "tests":
                        with patch.object(H, "_downloads", None):
                            try:
                                dest = H.ensure_inputs()
                                self.assertEqual(D.read_inputs(pin, dest), raw)
                                self.assertNotEqual(dest, self.data)
                            finally:
                                if H._downloads is not None:
                                    H._downloads.cleanup()
                        self.assertFalse(os.path.exists(dest))
                    else:
                        dest = os.path.join(t, "out")
                        with contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(D.main(["--download", dest]), 0)
                        self.assertEqual(D.read_inputs(pin, dest), raw)
                self.assertEqual(calls, [pin["metadata_url"]] + [pin["sources"][n] for n in D.INPUTS])

        with tempfile.TemporaryDirectory() as t:
            payloads = {pin["metadata_url"]: json.dumps(good).encode(),
                        pin["sources"][D.DE]: raw[D.DE] + b" ",
                        pin["sources"][D.CCD]: raw[D.CCD]}
            with patch.object(D.urllib.request, "urlopen", side_effect=lambda url, timeout=None: io.BytesIO(payloads[url])):
                with self.assertRaises(D.BuildError):
                    D.download(os.path.join(t, "out"))
            self.assertEqual(os.listdir(t), [])

        workflow = B.read(os.path.join(B.ROOT, ".github", "workflows", "release-build.yml"))
        section = workflow.split("- name: Fetch pinned Delaware inputs", 1)[1].split("- name: Fetch pinned Washington inputs", 1)[0]
        self.assertIn('python3 -m tools.de_site.data --download "$d"', section)
        self.assertNotIn("curl", section)

    def test_release_counts_come_from_committed_data(self):
        from tools.de_site import release
        pin, raw = self.raw_inputs()
        with tempfile.TemporaryDirectory() as t:
            site = os.path.join(t, "site")
            os.makedirs(os.path.join(site, "terms"))
            for rel in B.SHARED:
                base = subprocess.run(["git", "-C", B.ROOT, "show", f"{H.DE_BASE}:{rel}"],
                                      capture_output=True, check=True).stdout
                text = base.decode("utf-8")
                if rel in ("terms/index.html", "llms.txt", "index.html"):
                    text = B.read(os.path.join(B.ROOT, rel))
                    text = B.strip_shared(rel, text)
                with open(os.path.join(site, rel), "w", encoding="utf-8", newline="") as f:
                    f.write(text)
            release.add(site)
            out = B.read(os.path.join(site, "llms.txt"))
            self.assertIn(B.llms_block(22, 22), out)
            for d in B.OWNED_DIRS:
                self.assertTrue(os.path.isdir(os.path.join(site, d)))

        model, _ = D.load(self.data)
        model = D.Model(model.districts[:3], pin)
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, B.CSV_REL)
            os.makedirs(os.path.dirname(p))
            write(p, R.csv_text(model.rows))
            source_llms = os.path.join(t, "llms.txt")
            write(source_llms, B.edit_llms(B.read(os.path.join(B.ROOT, "llms.txt")), 3, 3))
            os.makedirs(os.path.join(t, "terms"))
            for rel in ("index.html", "terms/index.html", "sitemap.xml"):
                shutil.copyfile(os.path.join(B.ROOT, rel), os.path.join(t, rel))
            for d in B.OWNED_DIRS:
                os.makedirs(os.path.join(t, d), exist_ok=True)
            site = os.path.join(t, "site")
            os.makedirs(os.path.join(site, "terms"))
            for rel in B.SHARED:
                text = B.strip_shared(rel, B.read(os.path.join(B.ROOT, rel)))
                write(os.path.join(site, rel), text)
            with patch.object(release, "ROOT", t):
                release.add(site)
            self.assertIn(B.llms_block(3, 3), B.read(os.path.join(site, "llms.txt")))

    def test_hub_zero_note_and_mobile_api_labels(self):
        pin, raw = self.raw_inputs()
        chrome = R.Chrome(B.ROOT)
        model = D.build_model(pin, raw)
        self.assertNotIn(R.esc(C.ZERO_NOTE), R.hub_page(chrome, model))
        rows = json.loads(raw[D.DE])
        rows[0]["average_federal_salary"] = "0"
        hidden = D.build_model(pin, {**raw, D.DE: json.dumps(rows).encode()})
        self.assertNotIn("de-zero-note", R.hub_page(chrome, hidden))
        rows[0]["average_total_salary"] = "0"
        rows[0]["educators_fte"] = "0"
        rows[1]["educators_fte"] = "0"
        zero = D.build_model(pin, {**raw, D.DE: json.dumps(rows).encode()})
        hub = R.hub_page(chrome, zero)
        note = f'<p class="note de-zero-note">{R.esc(C.ZERO_NOTE)}</p>'
        self.assertEqual(hub.count(note), 1)
        self.assertIn("</table></div>" + note, hub)
        self.assertLess(hub.index(note), hub.index("de-attribution"))
        css = R.css_mobile()
        for i, label in enumerate(("JSON file", "District or agency", "Page"), 1):
            self.assertIn(f'.de-scroll>table.api-files tbody td:nth-of-type({i})::before{{content:"{label}"}}', css)
        for i, label in enumerate(C.HUB_COLS[1:], 1):
            self.assertIn(f'.de-scroll>table.de-districts tbody td:nth-of-type({i})::before{{content:"{label}"}}', css)
        self.assertIn(css, B.read(os.path.join(B.ROOT, "de", "de.css")))


if __name__ == "__main__":
    unittest.main()
