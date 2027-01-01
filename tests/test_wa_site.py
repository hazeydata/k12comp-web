import csv
import hashlib
import html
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
import k12_de_helpers as DE  # noqa: E402  (K12-DE-SITE-001)
import zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.wa_site import build as B  # noqa: E402
from tools.wa_site import copy as C  # noqa: E402
from tools.wa_site import data as D  # noqa: E402

BASE = "a82910e2c0bbe55e13b349e886e64b451d4d0376"


def data_dir():
    return WA.ensure_inputs()


def rd(rel, root=ROOT):
    with open(os.path.join(root, *rel.split("/")), encoding="utf-8", newline="") as f:
        return f.read()


def flat(h):
    return html.unescape(re.sub(r"<[^>]+>", "", h))


_MODEL = {}


def model():
    if "m" not in _MODEL:
        _MODEL["m"] = D.load(data_dir())[0]
    return _MODEL["m"]


def independent_rows():
    out = []
    with zipfile.ZipFile(os.path.join(data_dir(), D.OSPI)) as z:
        sst = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            for si in root.findall(ns + "si"):
                sst.append("".join(t.text or "" for t in si.iter(ns + "t")))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rid = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        target = {r.get("Id"): r.get("Target") for r in rels}
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        sheets = []
        for s in wb.find(ns + "sheets"):
            t = target[s.get(rid)]
            sheets.append((s.get("name"), t.lstrip("/") if t.startswith("/") else "xl/" + t))
        for name, path in sheets:
            if name not in ("Districts A-G", "Districts H-P", "Districts Q-Z"):
                continue
            rows = []
            with z.open(path) as f:
                for _, el in ET.iterparse(f):
                    if el.tag != ns + "row":
                        continue
                    cells = {}
                    for c in el.findall(ns + "c"):
                        ref = c.get("r")
                        col = 0
                        for ch in ref:
                            if not ch.isalpha():
                                break
                            col = col * 26 + ord(ch.upper()) - 64
                        col -= 1
                        t = c.get("t")
                        v = c.find(ns + "v")
                        if t == "inlineStr":
                            val = "".join(x.text or "" for x in c.iter(ns + "t"))
                        elif v is None or v.text is None:
                            val = None
                        elif t == "s":
                            val = sst[int(v.text)]
                        elif t in ("str", "e"):
                            val = v.text
                        else:
                            from decimal import Decimal
                            val = Decimal(v.text)
                            val = int(val) if val == val.to_integral_value() else float(val)
                        cells[col] = val
                    rows.append((int(el.get("r")), cells))
                    el.clear()
            hdr = rows[0][1]
            idx = {h: i for i, h in hdr.items()}
            for rnum, cells in rows[1:]:
                if cells.get(idx["Duty Title"]) == "Superintendent":
                    out.append((f"{name}!{rnum}", cells.get(0), {f: cells.get(idx[c]) for f, c in D.NUMERIC.items()}))
    return out


class Inputs(unittest.TestCase):
    def test_pins_match(self):
        pin = D.load_pin()
        for n in D.INPUTS:
            with open(os.path.join(data_dir(), n), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), pin["files"][n])

    def test_missing_or_changed_input_stops_the_build(self):
        for n in D.INPUTS:
            with tempfile.TemporaryDirectory(prefix="k12wa-in-") as d:
                for m in D.INPUTS:
                    shutil.copyfile(os.path.join(data_dir(), m), os.path.join(d, m))
                with open(os.path.join(d, n), "r+b") as f:
                    f.seek(100)
                    b = f.read(1)
                    f.seek(100)
                    f.write(bytes([b[0] ^ 1]))
                with self.assertRaises(D.BuildError):
                    D.load(d)
                os.remove(os.path.join(d, n))
                with self.assertRaises(D.BuildError):
                    D.load(d)
        with self.assertRaises(D.BuildError):
            D.load(None)

    def test_changed_header_stops_the_build(self):
        src = os.path.join(data_dir(), D.OSPI)
        with tempfile.TemporaryDirectory(prefix="k12wa-hdr-") as d:
            out = os.path.join(d, D.OSPI)
            with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, "w") as zout:
                for item in zin.infolist():
                    b = zin.read(item.filename)
                    if item.filename == "xl/sharedStrings.xml":
                        b = b.replace(b">Duty Title<", b">Duty Titles<", 1)
                    zout.writestr(item, b)
            shutil.copyfile(os.path.join(data_dir(), D.CCD), os.path.join(d, D.CCD))
            pin = dict(D.load_pin())
            with open(out, "rb") as f:
                pin["files"] = dict(pin["files"], **{D.OSPI: hashlib.sha256(f.read()).hexdigest()})
            raw = D.read_inputs(D.load_pin(), data_dir())
            with open(out, "rb") as f:
                raw[D.OSPI] = f.read()
            with self.assertRaises(D.BuildError) as cm:
                D.build_model(pin, raw)
            self.assertIn("column position", str(cm.exception))


class Rows(unittest.TestCase):
    def test_counts_and_values_match_the_workbook(self):
        m = model()
        src = independent_rows()
        self.assertEqual(len(src), 277)
        self.assertEqual(len({d for _, d, _ in src}), 271)
        self.assertEqual({r["page_ref"] for r in m.rows}, {p for p, _, _ in src})
        by = {p: (d, v) for p, d, v in src}
        for r in m.rows:
            d, v = by[r["page_ref"]]
            self.assertEqual(r["district"], d)
            for f in D.NUMERIC:
                self.assertEqual(r[f], v[f], (r["page_ref"], f))
        self.assertEqual(sum(1 for r in m.rows if r["wa_total_salary"] < r["wa_base_salary"]), 15)
        c = m.counts()
        self.assertEqual((c["auto_districts"], c["auto_rows"], c["unmatched_districts"]), (241, 247, 2))
        self.assertEqual(c["manual_reviewed_districts"], 28)

    def test_csv_and_json_match_rows(self):
        m = model()
        rows = list(csv.DictReader(io.StringIO(rd(B.CSV_REL), newline="")))
        self.assertEqual(tuple(rows[0].keys()), D.CSV_FIELDS)
        self.assertEqual(len(rows), 277)
        by = {r["page_ref"]: r for r in m.rows}
        for r in rows:
            self.assertEqual(r["wa_attribution"], C.ATTRIBUTION)
            for f in D.NUMERIC:
                self.assertEqual(r[f], D_plain(by[r["page_ref"]][f]))
        for d in m.order:
            doc = json.loads(rd(d.json_rel))
            self.assertEqual(doc["rows"], d.rows)
            self.assertEqual(doc["wa_attribution"], C.ATTRIBUTION)
            page = rd(d.rel)
            for r in d.rows:
                for f in D.NUMERIC:
                    mm = re.search(rf'data-col="{f}" data-row="{re.escape(r["page_ref"])}" data-value="([^"]*)"', page)
                    self.assertIsNotNone(mm, (d.name, f))
                    self.assertEqual(html.unescape(mm.group(1)), D_plain(r[f]))

    def test_zero_counts(self):
        m = model()
        z = {f: sum(1 for r in m.rows if r[f] == 0) for f in D.NUMERIC}
        self.assertEqual(z["wa_insurance_benefits"], 13)
        self.assertEqual(z["wa_base_salary"], 1)
        self.assertEqual(z["wa_total_salary"], 2)
        self.assertEqual(z["wa_clas_fte"], 277)
        for d in m.order:
            page = rd(d.rel)
            zeros = [row[c] for row in d.rows for c in D.NUMERIC if row[c] == 0]
            self.assertEqual(page.count('<p class="note wa-zero-note">' + html.escape(C.ZERO_NOTE) + "</p>"), 1 if zeros else 0, d.rel)
            self.assertEqual(page.count(html.escape(C.ZERO_NOTE)), 1 if zeros else 0, d.rel)
            self.assertNotIn('<span class="muted">', page, d.rel)
        self.assertIn(">0</td>", "".join(rd(d.rel) for d in m.order))

    def test_two_row_districts(self):
        m = model()
        two = sorted(d.name for d in m.districts.values() if len(d.rows) == 2)
        self.assertEqual(two, ["Battle Ground", "Bremerton", "Crescent", "Ephrata", "Marysville", "Methow Valley"])
        for d in m.districts.values():
            self.assertEqual(len({r["page_ref"] for r in d.rows}), len(d.rows))

    def test_manual_list(self):
        man = D.load_manual()
        self.assertEqual(sorted(man), sorted(D.MANUAL_NAMES))
        m = model()
        for name in D.MANUAL_NAMES:
            d = m.districts[name]
            self.assertIn(man[name]["status"], ("pending", "verified", "unresolved"))
            if man[name]["status"] != "verified":
                self.assertIsNone(d.leaid)
                self.assertTrue(d.path.endswith("-unmatched/"))
            for k in ("evidence_url", "evidence_read_date", "evidence_sha256", "evidence_locator", "evidence_note"):
                self.assertTrue(man[name][k].strip(), (name, k))


def D_plain(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(v)
    return str(v)


class Pages(unittest.TestCase):
    def test_hub_links_every_district_once_and_pages_link_back(self):
        m = model()
        hub = rd("wa/index.html")
        links = re.findall(r'<th role="rowheader" scope="row"><a href="(/wa/[^"]+)">([^<]+)</a></th>', hub)
        self.assertEqual(len(links), 271)
        self.assertEqual(sorted(p for p, _ in links), sorted(d.path for d in m.order))
        self.assertEqual(sorted(html.unescape(n) for _, n in links), sorted(d.name for d in m.order))
        pages = sorted(f"wa/{x}/index.html" for x in os.listdir(os.path.join(ROOT, "wa")) if os.path.isdir(os.path.join(ROOT, "wa", x)))
        self.assertEqual(pages, sorted(d.rel for d in m.order))
        for d in m.order:
            self.assertIn('<a href="/wa/">', rd(d.rel))
            self.assertIn(f"<h1>{html.escape(d.name)}</h1>", rd(d.rel))

    def test_tables_scroll_inside_washington_wrappers(self):
        m = model()
        css = rd("wa/wa.css")
        self.assertIn(".wa-scroll table.wa-sup td.wa-money{white-space:nowrap;", css)
        self.assertIn(".table-wrap.wa-scroll{box-sizing:border-box;max-width:100%;overflow-x:auto;", css)
        for rel in ["wa/index.html", "api/v1/wa/index.html"] + [d.rel for d in m.order]:
            page = rd(rel)
            self.assertIn('<link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/wa/wa.css">', page, rel)
            self.assertEqual(page.count('<div class="table-wrap'), 1, rel)
            self.assertEqual(page.count('<div class="table-wrap wa-scroll" tabindex="0" role="region"'), 1, rel)
        for d in m.order:
            page = rd(d.rel)
            money = [c for row in d.rows for c in C.MONEY if row[c] is not None]
            self.assertEqual(page.count('<td class="num wa-money"'), len(money), d.rel)

    def test_hub_mobile_cards_and_unmatched_reasons(self):
        m = model()
        page = rd("wa/index.html")
        self.assertIn(".wa-scroll>table.wa-districts tbody tr{border:", rd("wa/wa.css"))
        self.assertIn('<table class="wa-districts" role="table"', page)
        rows = re.findall(r'<tr role="row"><th role="rowheader".*?</tr>', page)
        self.assertEqual(len(rows), len(m.order))
        for d, row in zip(m.order, rows):
            self.assertTrue(row.startswith(f'<tr role="row"><th role="rowheader" scope="row"><a href="{d.path}">'))
            if not d.matched:
                label = C.NA_REASON_LABELS[d.na_reason]
                self.assertEqual(flat(row).count(label), 1)
                self.assertNotIn(d.na_reason, flat(row))
                self.assertEqual(flat(row).count(C.HUB_NO_LEAID), 1)

    def test_attribution_follows_data(self):
        from tools.wa_site import render as R
        m = model()
        for rel in ["wa/index.html", "api/v1/wa/index.html"] + [d.rel for d in m.order]:
            page = rd(rel)
            main = page[page.index('<main id="main">'):page.index("</main>")]
            self.assertEqual(main.count(R.attribution_html()), 1, rel)
            self.assertLess(main.index('class="disclaimer wa-coverage"'), main.index("<table"), rel)
            self.assertLess(main.index("</table>"), main.index(R.attribution_html()), rel)

    def test_district_tables_are_transposed(self):
        m = model()
        for d in m.order:
            page = rd(d.rel)
            table = page[page.index('<table class="wa-sup">'):]
            table = table[:table.index("</table>")]
            labels = re.findall(r'<th scope="row"(?: title="[^"]*")?>(.*?)</th>', table)
            self.assertEqual(labels, [C.LABELS[c] for c in C.SHOWN if c != "title"] + [C.SUP_COLS_END], d.rel)
            title = f'<p class="wa-title">{html.escape(C.SUP_TITLE_LINE.format(title=d.rows[0]["title"]))}</p>'
            self.assertEqual(page.count(title), 1, d.rel)
            self.assertLess(page.index(title), page.index('<table class="wa-sup">'), d.rel)
            self.assertEqual(page.count(html.escape(C.FTE_NOTE)), 1, d.rel)
            if len(d.rows) == 1:
                self.assertIn(f'<th scope="col" class="num">{C.SUP_SINGLE_H}</th>', table)
                self.assertNotIn(html.escape(C.SUP_MULTI_NOTE), page)
            else:
                for i in range(1, len(d.rows) + 1):
                    self.assertIn(f'<th scope="col" class="num">OSPI record {chr(64 + i)}</th>', table)
                self.assertLess(page.index(html.escape(C.SUP_MULTI_NOTE)), page.index('<table class="wa-sup">'))
            for row in d.rows:
                self.assertIn(f'<td data-col="page_ref" data-row="{html.escape(row["page_ref"])}">', table)
        self.assertIn(f'<th role="columnheader" scope="col" class="num">{C.HUB_COLS[2]}</th>', rd("wa/index.html"))

    def test_final_copy_has_no_placeholders(self):
        from tools.wa_site import render as R
        listed = subprocess.check_output(["git", "-C", ROOT, "ls-files", "-z"]).decode().split(chr(0))
        for rel in filter(None, listed):
            p = os.path.join(ROOT, rel)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    self.assertNotIn(b"[Copy" + b" slot", f.read(), rel)
        self.assertIn(R.credit_html(C.HOME_TEXT), rd("index.html"))
        self.assertIn(R.credit_html(C.COVERAGE_NOTICE), rd("terms/index.html"))
        self.assertIn(C.COVERAGE_NOTICE, rd("llms.txt"))

    def test_attribution_everywhere(self):
        m = model()
        rels = ["wa/index.html", "api/v1/wa/index.html"] + [d.rel for d in m.order]
        rels += ["api/v1/wa/index.json"] + [d.json_rel for d in m.order]
        for rel in rels:
            self.assertIn(C.ATTRIBUTION, flat(rd(rel)), rel)
        self.assertIn(C.ATTRIBUTION, flat(rd("terms/index.html")))
        self.assertIn(C.ATTRIBUTION, rd("llms.txt"))
        for rel in ["wa/index.html"] + [d.rel for d in m.order]:
            from tools.wa_site import render as R
            self.assertIn(R.credit_html(C.COVERAGE_NOTICE), rd(rel), rel)
            self.assertIn('"license": "https://creativecommons.org/licenses/by/4.0/"', rd(rel))
            self.assertNotIn('"Person"', rd(rel))

    def test_sitemap_home_and_shared_files(self):
        m = model()
        sm = rd("sitemap.xml")
        base = subprocess.run(["git", "-C", ROOT, "show", f"{BASE}:sitemap.xml"], capture_output=True, check=True).stdout.decode()
        old = re.findall(r"<loc>([^<]+)</loc>", base)
        new = re.findall(r"<loc>([^<]+)</loc>", sm)
        self.assertEqual(len(old), 1581)
        self.assertEqual([u for u in new if not u.startswith((C.SITE + "/wa/", C.SITE + "/de/"))], old)  # K12-DE-SITE-001
        self.assertEqual({u for u in new if u.startswith(C.SITE + "/wa/")}, {C.SITE + "/wa/"} | {C.SITE + d.path for d in m.order})
        self.assertIn('<a href="/wa/">', rd("index.html"))
        self.assertTrue(rd("llms.txt").rstrip("\n").splitlines()[-1].startswith("Partial FTE:"))
        for rel in B.SHARED:
            b = subprocess.run(["git", "-C", ROOT, "show", f"{BASE}:{rel}"], capture_output=True, check=True).stdout.decode()
            self.assertEqual(B.strip_shared(rel, DE.undo_de(rel, rd(rel))), b, rel)  # K12-DE-SITE-001: Delaware additions undone first

    def test_check_mode_and_determinism(self):
        rep, stale = B.run(ROOT, data_dir(), check=True)
        self.assertEqual(stale, [])
        with tempfile.TemporaryDirectory(prefix="k12wa-det-") as d:
            site = os.path.join(d, "site")
            subprocess.run(["git", "-C", ROOT, "worktree"], capture_output=True)
            os.makedirs(site)
            tar = subprocess.run(["git", "-C", ROOT, "archive", BASE], capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", site], input=tar, check=True)
            B.run(site, data_dir())
            first = snapshot(site)
            B.run(site, data_dir())
            self.assertEqual(snapshot(site), first)
            for rel in first:
                if DE.is_de_path(rel):
                    continue
                if not rel.startswith(("tools/", "tests/", "docs/", ".github/")) and os.path.isfile(os.path.join(ROOT, *rel.split("/"))):
                    with open(os.path.join(site, *rel.split("/")), "rb") as f:
                        a = f.read()
                    with open(os.path.join(ROOT, *rel.split("/")), "rb") as f:
                        self.assertEqual(a, DE.undo_de(rel, f.read()), rel)  # K12-DE-SITE-001: Delaware additions undone
            p = os.path.join(site, "wa", "index.html")
            with open(p, "a", encoding="utf-8") as f:
                f.write(" ")
            _, stale = B.run(site, data_dir(), check=True)
            self.assertIn("wa/index.html", stale)


def snapshot(site):
    out = {}
    for dp, _, fns in os.walk(site):
        for f in fns:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, site).replace(os.sep, "/")
            if rel.startswith((".git",)):
                continue
            with open(p, "rb") as fh:
                out[rel] = hashlib.sha256(fh.read()).hexdigest()
    return out


if __name__ == "__main__":
    unittest.main()
