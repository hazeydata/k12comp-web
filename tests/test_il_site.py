"""K12-IL-SITE-001: the Illinois pages, JSON API and CSV downloads (AC 1-15), checked on the committed tree against the pinned ISBE files.

The checks recompute everything from the pinned CSV bytes with the csv module and their own parsing of the built pages; they do not reuse
the renderer. Inputs come from tests/il_site_helpers.py (no skip when they are missing). No network.
"""
import collections
import contextlib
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
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import il_site_helpers as H  # noqa: E402
import k12_wa_helpers as WA  # noqa: E402  (K12-WA-SITE-001: WA files and the WA additions to /, /terms/, llms.txt and sitemap.xml)
import k12_de_helpers as DE  # noqa: E402  (K12-DE-SITE-001: DE files and the DE additions to /, /terms/, llms.txt and sitemap.xml)
from tools.il_site import build as B  # noqa: E402
from tools.il_site import copy as C  # noqa: E402
from tools.il_site import data as D  # noqa: E402
import nj_fte_marks as NJF  # noqa: E402
import nj_indexing as NJI  # noqa: E402
import il_release_guard as G  # noqa: E402

ROOT = H.ROOT
SUP_SHA = "f2a6a0a227dd1e8305809ee7bbcd10338f6661bea2933059bce50fc73be489d4"
TSS_SHA = "a41b8bd3ada09a128624fe18b74c936a7d3f5b43a9b332f1a72f093b10550a58"
PIN_COMMIT = "42bfc2c3715734533b330ae3f43e2ff2f4fd1d18"
DUAL = {"1743965": [("07016150061", "2016-17", "2020-21"), ("07016171061", "2022-23", "2025-26")],
        "1700039": [("19022020063", "2016-17", "2019-20"), ("19000000063", "2020-21", "2025-26")],
        "1701439": [("56099255U61", "2016-17", "2018-19"), ("56099030C61", "2023-24", "2025-26")]}
NAME_COLS = ("person_name", "il_first_name", "il_middle_name", "il_last_name")


def expected_display(col, v):
    """Independent display rule: blank -> Not collected; money -> $ + thousands separators; other numbers -> separators; else verbatim."""
    if v == "":
        return C.NOT_COLLECTED
    if re.fullmatch(r"\d+(\.\d+)?", v) and col not in ("il_fte", "longevity_provided"):
        whole, _, dec = v.partition(".")
        g = (f"{int(whole):,}" if not whole.startswith("0") else whole) + ("." + dec if dec else "")  # "03" stays "03"
        return ("$" + g) if col in D.SUP_MONEY + D.TSS_MONEY else g
    return v


def back_to_source(col, shown):
    if shown == C.NOT_COLLECTED:
        return ""
    if col in D.SUP_MONEY + D.TSS_MONEY or re.fullmatch(r"[\d,]+(\.\d+)?", shown):
        return shown.lstrip("$").replace(",", "")
    return shown


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sup, cls.tss = H.source_rows()
        cls.pages = H.district_pages()
        cls.html = {l: H.rd(rel) for l, rel in cls.pages.items()}
        cls.sup_leaids = {r["nces_leaid"] for r in cls.sup}
        cls.tss_leaids = {r["nces_leaid"] for r in cls.tss}
        cls.union = cls.sup_leaids | cls.tss_leaids


class AC1Pinned(unittest.TestCase):
    def test_pin_json(self):
        pin = D.load_pin()
        self.assertEqual(pin["k12comp_repo"], "hazeydata/k12comp")
        self.assertEqual(pin["k12comp_commit"], PIN_COMMIT)
        self.assertEqual(pin["files"], {"data/il-superintendent_contract.csv": SUP_SHA, "data/il-teacher_salary_study.csv": TSS_SHA})

    def test_inputs_match_the_pin(self):
        raw = H.raw_inputs()
        self.assertEqual(hashlib.sha256(raw[D.SUP]).hexdigest(), SUP_SHA)
        self.assertEqual(hashlib.sha256(raw[D.TSS]).hexdigest(), TSS_SHA)
        self.assertEqual((len(H.source_rows()[0]), len(H.source_rows()[1])), (11385, 8939))

    def _tampered_dir(self, d, which, mutate):
        raw = H.raw_inputs()
        for p, b in raw.items():
            if p == which:
                b = mutate(b)
            with open(os.path.join(d, os.path.basename(p)), "wb") as f:
                f.write(b)

    def test_one_byte_change_in_either_file_fails_before_anything_is_written(self):
        for which in D.INPUT_PATHS:
            for mutate in (lambda b: b[:-2] + bytes([b[-2] ^ 1]) + b[-1:],   # flip one bit of one byte
                           lambda b: b + b"\n",                              # one extra byte
                           lambda b: b[:100] + b[101:]):                     # one byte dropped
                with tempfile.TemporaryDirectory(prefix="k12il-tamper-") as d:
                    inp, site = os.path.join(d, "in"), os.path.join(d, "site")
                    os.makedirs(inp)
                    os.makedirs(site)
                    self._tampered_dir(inp, which, mutate)
                    with self.assertRaisesRegex(D.BuildError, "sha256 mismatch"):
                        D.read_inputs(D.load_pin(), data_dir=inp)
                    err = io.StringIO()
                    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                        rc = B.main(["--data-dir", inp, "--site", site])
                    self.assertEqual(rc, 2)
                    self.assertIn("sha256 mismatch", err.getvalue())
                    self.assertEqual(os.listdir(site), [])

    def test_missing_input_wrong_commit_and_raw_dir_fail(self):
        with tempfile.TemporaryDirectory(prefix="k12il-missing-") as d:
            with self.assertRaisesRegex(D.BuildError, "not found"):
                D.read_inputs(D.load_pin(), data_dir=d)
            raw_dir = os.path.join(d, "raw")
            os.makedirs(raw_dir)
            for p, b in H.raw_inputs().items():
                with open(os.path.join(raw_dir, os.path.basename(p)), "wb") as f:
                    f.write(b)
            with self.assertRaisesRegex(D.BuildError, "raw/"):
                D.read_inputs(D.load_pin(), data_dir=raw_dir)
            subprocess.run(["git", "init", "-q", os.path.join(d, "repo")], check=True)
            with self.assertRaisesRegex(D.BuildError, "pinned commit"):
                D.read_inputs(D.load_pin(), k12comp_repo=os.path.join(d, "repo"))
        with self.assertRaises(D.BuildError):
            D.read_inputs(D.load_pin())

    def test_build_check_is_clean_on_the_committed_tree(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = B.main(["--check", *sum(([f"--{k.replace('_', '-')}", v] for k, v in H.source_kwargs().items()), [])])
        self.assertEqual(rc, 0, out.getvalue())
        rep = json.loads(out.getvalue()[:out.getvalue().rindex("}") + 1])
        self.assertEqual((rep["districts"], rep["district_pages"], rep["api_files"], rep["sitemap_urls"], rep["stale"]),
                         (969, 969, 969, 1876, 0))  # K12-WA-SITE-001: + /wa/ + 271
        self.assertEqual(rep["inputs_sha256"], {D.SUP: SUP_SHA, D.TSS: TSS_SHA})

    def test_the_build_reads_only_the_two_pinned_files(self):
        src = "".join(H.rd(f"tools/il_site/{m}") for m in ("data.py", "build.py", "render.py", "copy.py"))
        self.assertNotIn("raw/", src.replace("under a raw/ directory", "").replace("raw/ is ever", ""))
        self.assertEqual(D.INPUT_PATHS, ("data/il-superintendent_contract.csv", "data/il-teacher_salary_study.csv"))


class AC2to3Pages(Fixture):
    def test_hub_lists_969_districts_once_each(self):
        hub = H.rd("il/index.html")
        links = re.findall(r'<th scope="row"><a href="/il/([a-z0-9-]+)-(\d{7})/">', hub)
        self.assertEqual(len(links), 969)
        self.assertEqual({l for _, l in links}, self.union)
        self.assertEqual(len(self.union), 969)
        for slug, leaid in links:
            self.assertEqual(self.pages[leaid], f"il/{slug}-{leaid}/index.html")
        self.assertIn("<h1>Illinois districts (969)</h1>", hub)

    def test_one_page_per_leaid_and_none_extra(self):
        self.assertEqual(set(self.pages), self.union)
        dirs = [d for d in os.listdir(os.path.join(ROOT, "il")) if d not in ("index.html", "il.css")]  # il.css: the IL-only stylesheet
        self.assertEqual(len(dirs), 969)
        self.assertTrue(all(os.path.isdir(os.path.join(ROOT, "il", d)) for d in dirs))
        self.assertEqual(sorted(os.listdir(os.path.join(ROOT, "il"))), sorted(dirs + ["index.html", "il.css"]))

    def test_single_file_districts_say_not_collected(self):
        self.assertEqual((len(self.sup_leaids & self.tss_leaids), len(self.sup_leaids - self.tss_leaids),
                          len(self.tss_leaids - self.sup_leaids)), (859, 21, 89))
        n = collections.Counter()
        for leaid, page in self.html.items():
            sup_nc = 'data-dataset="sup"' in page
            tss_nc = 'data-dataset="tss"' in page
            self.assertEqual(sup_nc, leaid not in self.sup_leaids, leaid)
            self.assertEqual(tss_nc, leaid not in self.tss_leaids, leaid)
            self.assertEqual('<table class="il-sup">' in page, not sup_nc)
            self.assertEqual('<table class="il-tss">' in page, not tss_nc)
            n[(sup_nc, tss_nc)] += 1
            for ds, nc in (("sup", sup_nc), ("tss", tss_nc)):
                if nc:
                    self.assertIn(f'<p class="empty-guide" data-dataset="{ds}">Not collected: ', page)
        self.assertEqual(n, {(False, False): 859, (True, False): 89, (False, True): 21})

    def test_dual_rcdt_leaids_show_both_codes_with_year_ranges(self):
        for leaid, codes in DUAL.items():
            page = self.html[leaid]
            table = re.search(r'<table class="il-codes">.*?</table>', page, re.S).group(0)
            rows = re.findall(r'<tr><td class="mono">(\w+)</td><td class="mono">[^<]*</td><td>(\S+) to (\S+)</td>', table)
            self.assertEqual(rows, codes, leaid)
            doc = json.loads(H.rd(f"api/v1/il/{leaid}.json"))
            self.assertEqual([(c["il_rcdt"], c["first_school_year"], c["last_school_year"]) for c in doc["isbe_district_codes"]], codes)
        # every other district has exactly one code
        multi = [l for l, p in self.html.items() if len(re.findall(r'<tr><td class="mono">', re.search(r'<table class="il-codes">.*?</table>', p, re.S).group(0))) > 1]
        self.assertEqual(sorted(multi), sorted(DUAL))

    def test_display_name_is_latest_year_as_published(self):
        """OQ-9, recomputed: latest school year in either file; TSS row wins a tie; then the first superintendent row in file order."""
        for leaid in self.union:
            cands = [(r["school_year"], 1, -i, r["district"]) for i, r in enumerate(self.tss) if r["nces_leaid"] == leaid]
            cands += [(r["school_year"], 0, -i, r["district"]) for i, r in enumerate(self.sup) if r["nces_leaid"] == leaid]
            want = max(cands)[3]
            page = self.html[leaid]
            self.assertEqual(html.unescape(re.findall(r"<h1>(.*?)</h1>", page)[0]), want, leaid)
            self.assertTrue(self.pages[leaid].startswith(f"il/{D.slugify(want)}-{leaid}/"))
            self.assertEqual(json.loads(H.rd(f"api/v1/il/{leaid}.json"))["district"], want)

    def test_no_county_hubs(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "il", "county")))
        self.assertTrue(all(r["fips_county"] == "" for r in self.sup + self.tss))


class AC4to8Values(Fixture):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cells = collections.defaultdict(list)   # (table, row, col) -> [(kind, class, inner)]
        for leaid, page in cls.html.items():
            for table, col, row, kind, cls_, inner in H.cells(page):
                cls.cells[(table, row, col)].append((leaid, kind, cls_, inner))
        cls.json = {l: json.loads(H.rd(f"api/v1/il/{l}.json")) for l in cls.union}

    def test_ac4_every_page_cell_equals_its_source_string(self):
        n = 0
        for table, rows, cols in (("il-sup", self.sup, D.SUP_SHOWN), ("il-tss", self.tss, D.TSS_SHOWN)):
            for i, r in enumerate(rows):
                for col in cols:
                    got = self.cells.get((table, i, col))
                    self.assertIsNotNone(got, (table, i, col))
                    self.assertEqual(len(got), 1, (table, i, col))
                    leaid, kind, cls_, inner = got[0]
                    self.assertEqual(leaid, r["nces_leaid"])
                    shown = H.shown_value(inner)
                    self.assertEqual(shown, expected_display(col, r[col]), (table, i, col))
                    self.assertEqual(back_to_source(col, shown), r[col], (table, i, col))
                    n += 1
        self.assertEqual(n, 11385 * len(D.SUP_SHOWN) + 8939 * len(D.TSS_SHOWN))
        # no cell on any page that is not one of these
        self.assertEqual(sum(len(v) for k, v in self.cells.items() if k[2] != "source"), n)

    def test_ac4_every_json_value_is_the_source_string_or_null(self):
        n = 0
        for blk, rows, cols in (("superintendent_pay", self.sup, D.SUP_JSON_COLS), ("teacher_salary_study", self.tss, D.TSS_JSON_COLS)):
            by_leaid = collections.defaultdict(list)
            for r in rows:
                by_leaid[r["nces_leaid"]].append(r)
            for leaid in self.union:
                got = self.json[leaid][blk]["rows"]
                want = by_leaid.get(leaid, [])
                key = lambda x: tuple((x[c] or "") for c in cols)  # noqa: E731
                self.assertEqual(sorted(({c: (g[c] or "") for c in cols} for g in got), key=key), sorted(({c: w[c] for c in cols} for w in want), key=key), (blk, leaid))
                for g in got:
                    for c in cols:
                        self.assertTrue(g[c] is None or (isinstance(g[c], str) and g[c] != ""), (leaid, c))
                    n += 1
        self.assertEqual(n, 11385 + 8939)

    def test_ac4_csv_downloads_are_verbatim_without_name_columns(self):
        for rel, src, cols in (("data/il/il-superintendent-contract.csv", self.sup, D.SUP_CSV_COLS),
                               ("data/il/il-teacher-salary-study.csv", self.tss, D.TSS_CSV_COLS)):
            raw = H.rb(rel)
            rows = list(csv.reader(io.StringIO(raw.decode("utf-8"), newline="")))
            header = rows[0]
            self.assertEqual(tuple(header), cols)
            self.assertFalse(set(NAME_COLS) & set(header))
            self.assertEqual(header[-1], "il_terms_notice")
            self.assertEqual(header[:-1], [c for c in src[0] if c not in NAME_COLS])
            self.assertEqual(len(rows) - 1, len(src))
            for got, want in zip(rows[1:], src):
                self.assertEqual(got[:-1], [want[c] for c in header[:-1]])
                self.assertEqual(got[-1], C.TERMS_NOTICE)
            self.assertTrue(raw.endswith(b"\r\n"))

    def test_ac5_blank_counts_equal_not_collected_counts(self):
        for table, rows, cols in (("il-sup", self.sup, D.SUP_SHOWN), ("il-tss", self.tss, D.TSS_SHOWN)):
            for col in cols:
                blanks = sum(1 for r in rows if r[col] == "")
                nc = sum(1 for (t, _, c), v in self.cells.items() if t == table and c == col
                         for _, _, cls_, inner in v if H.shown_value(inner) == C.NOT_COLLECTED)
                self.assertEqual(nc, blanks, (table, col))
                if blanks:
                    self.assertTrue(all("na" in cls_.split() for (t, _, c), v in self.cells.items() if t == table and c == col
                                        for _, _, cls_, inner in v if H.shown_value(inner) == C.NOT_COLLECTED))
        self.assertEqual(sum(r["il_base_salary"] == "" for r in self.sup), 35)
        self.assertEqual(sum(r["il_fte_salary"] == "" for r in self.sup), 1791)
        nulls = collections.Counter(c for d in self.json.values() for r in d["superintendent_pay"]["rows"] for c, v in r.items() if v is None)
        self.assertEqual((nulls["il_base_salary"], nulls["il_fte_salary"]), (35, 1791))

    def test_ac5_published_zero_shows_zero_with_the_note(self):
        zeros = 0
        for (t, i, col), v in self.cells.items():
            for _, _, _, inner in v:
                shown = H.shown_value(inner)
                if col in ("il_fte", "longevity_provided", "source"):
                    continue
                src = (self.sup if t == "il-sup" else self.tss)[i][col]
                if re.fullmatch(r"0+(\.0+)?", src):
                    zeros += 1
                    self.assertIn(shown, ("$" + src, src))
                    self.assertIn(f'<span class="muted">({C.ZERO_MARK})</span>', inner)
                else:
                    self.assertNotIn(C.ZERO_MARK, inner)
        self.assertGreater(zeros, 3388 + 996)  # board_paid_trs_pct and ma30_begin zeros alone
        self.assertEqual(sum(r["il_base_salary"] in ("0", "0.0") for r in self.sup), 10)

    def test_ac6_multi_row_district_years_keep_every_row(self):
        c = collections.Counter((r["nces_leaid"], r["school_year"]) for r in self.sup)
        multi = {k: n for k, n in c.items() if n > 1}
        self.assertEqual(len(multi), 255)
        self.assertEqual(collections.Counter(multi.values()), {2: 225, 3: 28, 4: 2})
        for (leaid, year), n in multi.items():
            table = re.search(r'<table class="il-sup">.*?</table>', self.html[leaid], re.S).group(0)
            self.assertEqual(len(re.findall(rf'<th scope="row" data-col="school_year" data-row="\d+">{year}</th>', table)), n, (leaid, year))
            self.assertEqual(sum(r["school_year"] == year for r in self.json[leaid]["superintendent_pay"]["rows"]), n)

    def test_ac7_part_time_marks_match_nj(self):
        self.assertEqual((C.BADGE_PART_TIME, C.BADGE_REPORTED), (NJF.BADGE_PART_TIME, NJF.BADGE_REPORTED))
        marked = 0
        for i, r in enumerate(self.sup):
            (_, _, _, inner), = self.cells[("il-sup", i, "il_fte")]
            self.assertEqual(H.shown_value(inner), r["il_fte"])
            if float(r["il_fte"]) < 1:
                marked += 1
                self.assertIn(f'<span class="badge">{html.escape(NJF.badge(r["il_fte"]))}</span>', inner)
            else:
                self.assertNotIn("badge", inner)
            # salaries never scaled: the base salary cell is the source string whatever the FTE
            (_, _, _, sal), = self.cells[("il-sup", i, "il_base_salary")]
            self.assertEqual(back_to_source("il_base_salary", H.shown_value(sal)), r["il_base_salary"])
        self.assertEqual(marked, 2356)
        fte_marks = [r["fte_mark"] for d in self.json.values() for r in d["superintendent_pay"]["rows"] if r["fte_mark"]]
        self.assertEqual(len(fte_marks), 2356)
        part_time_pages = [l for l, p in self.html.items() if 'id="il-fte-note"' in p]
        self.assertEqual(set(part_time_pages), {r["nces_leaid"] for r in self.sup if float(r["il_fte"]) < 1})

    def test_ac8_no_number_on_a_page_outside_the_source_rows_and_counts(self):
        num = re.compile(r"\d[\d,]*(?:\.\d+)?")
        def strings(v):
            if isinstance(v, str):
                yield v
            elif isinstance(v, dict):
                for x in v.values():
                    yield from strings(x)
            elif isinstance(v, (tuple, list)):
                for x in v:
                    yield from strings(x)
        copy_text = " ".join(s for k, v in vars(C).items() if not k.startswith("_") for s in strings(v))  # labels such as "MA+30 beginning salary"
        copy_nums = set(num.findall(copy_text)) | {"256"}  # + "sha256", the label before each source hash
        by = collections.defaultdict(list)
        for r in self.sup + self.tss:
            by[r["nces_leaid"]].append(r)
        for leaid, page in self.html.items():
            m = H.main_of(page)
            allowed = set(copy_nums) | {leaid}
            for r in by[leaid]:
                for c, v in r.items():
                    if c in NAME_COLS:
                        continue
                    allowed.update(num.findall(v))
                    allowed.update(num.findall(expected_display(c, v)))
                rcdt = r.get("il_rcdts") or r.get("il_rcdt")
                if rcdt:
                    allowed.add(rcdt[:11])
            got = set(num.findall(H.visible(m)))
            self.assertEqual(got - allowed, set(), leaid)
        hub = H.visible(H.main_of(H.rd("il/index.html")))
        allowed = {"969", "859", "21", "89"} | {str(n) for n in range(1, 14)} | {x for r in self.sup + self.tss for x in num.findall(r["school_year"])} | self.union
        allowed |= {x for r in self.sup + self.tss for x in num.findall(r["district"])} | copy_nums
        self.assertEqual(set(num.findall(hub)) - allowed, set())

    def test_ac8_no_arithmetic_on_values_in_the_build(self):
        for m in ("data.py", "render.py", "build.py"):
            src = H.rd(f"tools/il_site/{m}")
            self.assertNotRegex(src, r"statistics|mean\(|median\(|round\(|\bavg\b")
            # sum() is used only to count rows/pages
            for s in re.findall(r"sum\(([^)]*)", src):
                self.assertTrue(s.startswith("1 for"), s)
            # float() only decides zero / part-time marks
            self.assertEqual(len(re.findall(r"float\(", src)), {"data.py": 2, "render.py": 1, "build.py": 0}[m], m)

    def test_ac13_json_equals_page_for_every_row(self):
        """The JSON row and the page cell come from the same source row (cell compare above), and the row sets match per district."""
        for leaid, doc in self.json.items():
            self.assertEqual(doc["nces_leaid"], leaid)
            self.assertEqual(doc["page"], "/" + self.pages[leaid][:-len("index.html")])
            n_page = len({i for (t, i, c), v in self.cells.items() if t == "il-sup" and v[0][0] == leaid})
            self.assertEqual(n_page, len(doc["superintendent_pay"]["rows"]))
            self.assertEqual(doc["superintendent_pay"]["status"], "published" if n_page else C.NOT_COLLECTED)


class AC9NoNames(Fixture):
    def test_zero_name_hits_in_every_il_output_and_shared_file(self):
        names = G.Names(H.raw_inputs()[D.SUP])
        self.assertGreater(len(names.keys), 8000)
        files = [rel for rel in G.published(ROOT) if G.IL_PATHS.fullmatch(rel)]
        self.assertEqual(len(files), 1 + 1 + 969 + 969 + 2 + 2)  # hub, il/il.css, pages, JSON, API index json/html, CSVs
        for rel in files + list(G.SHARED):
            t = H.rd(rel)
            scan = G.page_text(t) if rel.endswith((".html", ".xml")) else t
            self.assertEqual(names.hits(scan), 0, rel)
            self.assertEqual(names.hits(rel.replace("-", " ")), 0, rel)
            self.assertIsNone(G.NAME_COL_RE.search(t), rel)

    def test_the_scan_is_not_vacuous(self):
        names = G.Names(H.raw_inputs()[D.SUP])
        r = next(r for r in H.source_rows()[0] if r["il_middle_name"])
        for variant in (r["person_name"], f'{r["il_first_name"]} {r["il_last_name"]}', f'{r["il_last_name"]}, {r["il_first_name"]}',
                        f'{r["il_first_name"].upper()}  {r["il_last_name"].upper()}', f'<b>{r["il_first_name"]}</b> {r["il_last_name"]}'):
            self.assertGreater(names.hits(G.page_text(f"<p>Superintendent {variant} here</p>")), 0)

    def test_no_name_value_survives_anywhere_as_raw_text(self):
        """Independent of the guard's tokenizer: every person_name value (whole, case-insensitive, word-bounded) is absent from the raw
        text of every IL file. Names whose words do not all occur somewhere in the outputs cannot match and are ruled out first."""
        files = [rel for rel in G.published(ROOT) if G.IL_PATHS.fullmatch(rel)] + list(G.SHARED)
        blob = "\n".join(html.unescape(H.rd(rel)).casefold() for rel in files) + "\n" + "\n".join(files)
        words = set(re.findall(r"\w+", blob))
        vals = {r["person_name"].casefold() for r in self.sup}
        cands = [v for v in vals if set(re.findall(r"\w+", v)) <= words]
        found = [v for v in cands if re.search(r"(?<!\w)" + re.escape(v).replace(r"\ ", r"\s+") + r"(?!\w)", blob)]
        self.assertEqual(len(found), 0)
        self.assertGreater(len(vals), 2800)  # 2,979 distinct person_name strings; 2,869 after casefolding


class AC10to15Terms(Fixture):
    def test_isbe_notice_on_every_il_page_json_and_csv_row(self):
        for rel in ["il/index.html", "api/v1/il/index.html"] + list(self.pages.values()):
            t = html.unescape(H.rd(rel))
            for s in (C.ISBE_NOTICE, C.SELF_REPORT, C.FOOTER_LINE, "ISBE (DSA data)", "non-commercial", "as is"):
                self.assertIn(s, t, rel)
            self.assertIsNone(G.CC_BY.search(t), rel)
            ld = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', H.rd(rel), re.S)]
            for b in ld:
                if b.get("@type") == "Dataset":
                    self.assertEqual(b["license"], C.TERMS_URL)
                    self.assertEqual(b["creditText"], "ISBE (DSA data)")
        for l in self.union:
            d = json.loads(H.rd(f"api/v1/il/{l}.json"))
            self.assertEqual((d["terms_notice"], d["self_report_note"], d["source_citation"]), (C.TERMS_NOTICE, C.SELF_REPORT, "ISBE (DSA data)"))
            self.assertIsNone(G.CC_BY.search(H.rd(f"api/v1/il/{l}.json")))
        idx = json.loads(H.rd("api/v1/il/index.json"))
        self.assertEqual((idx["count"], idx["state"], idx["terms_notice"]), (969, "IL", C.TERMS_NOTICE))
        for s in ("ISBE (DSA data)", "non-commercial", "Self-reported by districts", "as is"):
            self.assertIn(s, C.TERMS_NOTICE)

    def test_terms_and_llms_il_sections(self):
        secs = G.il_sections(ROOT)
        for k in ("terms/index.html#illinois-data", "llms.txt (Illinois block)"):
            self.assertIn(C.ISBE_NOTICE, secs[k], k)
            self.assertIn(C.SELF_REPORT, secs[k], k)
            self.assertIsNone(G.CC_BY.search(secs[k]), k)
        self.assertIn("title only", secs["llms.txt (Illinois block)"])
        self.assertIn("person-name", secs["llms.txt (Illinois block)"])
        self.assertIn('href="/il/"', H.rd("index.html"))
        # the NJ licence statements are still there, unchanged
        self.assertIn("The data on K12 Comp is free to use under CC BY 4.0.", H.rd("terms/index.html"))
        self.assertIn("Licence: CC BY 4.0. Attribution: NJDOE, NCES", H.rd("llms.txt"))

    def test_ac15_self_report_note_on_every_il_page(self):
        for rel in ["il/index.html"] + list(self.pages.values()):
            self.assertIn(f'<p class="disclaimer">{html.escape(C.SELF_REPORT)}</p>', H.rd(rel), rel)


class AC11to14SiteWide(Fixture):
    def test_ac11_nj_and_every_base_file_byte_identical(self):
        blobs = G.base_blobs(ROOT)
        base_pub = set(G.published_from_list(blobs))
        self.assertEqual(G.check_nj(ROOT, blobs, base_pub), [])
        changed = sorted(p for p in blobs if os.path.isfile(os.path.join(ROOT, *p.split("/"))) and H.rb(p) != blobs[p])
        allowed = set(G.SHARED) | {"tools/nj_history_release_guard.py"}  # + this ticket's test allowances (tests/)
        changed = [p for p in changed if not (p == G.WA_RELEASE and G.strip_wa_release(p, H.rb(p)) == blobs[p])]  # K12-WA-SITE-001: exact release workflow additions
        self.assertEqual([p for p in changed if p not in allowed and not p.startswith("tests/") and not (WA.is_wa_path(p) or DE.is_de_path(p))], [])  # K12-WA-SITE-001
        for p in G.SHARED:
            self.assertIn(p, changed)
        for p in blobs:
            if p.startswith(("nj/", "api/v1/nj/", "data/nj/")):
                self.assertEqual(H.rb(p), blobs[p], p)

    def test_ac12_sitemap_keeps_all_611_urls_and_adds_970(self):
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        def urls(xml):
            return [(u.find("s:loc", ns).text, u.find("s:lastmod", ns).text) for u in ET.fromstring(xml).findall("s:url", ns)]
        old, new = urls(H.at_base("sitemap.xml")), urls(H.rb("sitemap.xml"))
        self.assertEqual(len(old), 611)
        self.assertEqual(len(new), 1876)  # K12-WA-SITE-001: + /wa/ + 271; K12-DE-SITE-001: + /de/ + 22
        self.assertEqual([e for e in new if not e[0].startswith((H.SITE + "/il/", H.SITE + "/wa/", H.SITE + "/de/"))], old)  # K12-DE-SITE-001
        il = {u for u, _ in new if u.startswith(H.SITE + "/il/")}
        self.assertEqual(il, {H.SITE + "/il/"} | {H.SITE + "/" + rel[:-len("index.html")] for rel in self.pages.values()})
        self.assertTrue(all(d == D.load_pin()["build_date"] for u, d in new if u in il))
        for u, _ in new:
            rel = u[len(H.SITE) + 1:] + "index.html"
            self.assertTrue(os.path.isfile(os.path.join(ROOT, *rel.split("/"))), u)
        old_lines = [ln for ln in H.at_base("sitemap.xml").decode().splitlines() if ln.startswith("<url>")]
        self.assertTrue(set(old_lines) <= set(H.rd("sitemap.xml").splitlines()))

    def test_ac12_nj_tools_stay_clean(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = NJI.main([ROOT, "--check"])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("21 county hubs, 586 districts, 24 disambiguated titles, 1876 sitemap URLs; 0 files stale", out.getvalue())  # K12-WA-SITE-001
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = NJF.main(["--check"])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertTrue(H.rd("llms.txt").endswith("\n" + NJF.LLMS_LINE + "\n"))

    def test_ac13_api_directory(self):
        files = sorted(os.listdir(os.path.join(ROOT, "api", "v1", "il")))
        self.assertEqual(files, sorted([f"{l}.json" for l in self.union] + ["index.html", "index.json"]))
        idx = json.loads(H.rd("api/v1/il/index.json"))
        self.assertEqual([e["nces_leaid"] for e in idx["files"]], sorted(self.union))
        for e in idx["files"]:
            self.assertEqual(e["url"], f"/api/v1/il/{e['nces_leaid']}.json")
            self.assertEqual(e["page"], "/" + self.pages[e["nces_leaid"]][:-len("index.html")])
        page = H.rd("api/v1/il/index.html")
        self.assertEqual(len(re.findall(r'<td><a href="/api/v1/il/\d{7}\.json">', page)), 969)
        self.assertNotIn("application/ld+json", page)

    def test_ac14_home_link_llms_and_unique_titles(self):
        home = H.rd("index.html")
        self.assertEqual(home.count('<a href="/il/">'), 1)
        llms = H.rd("llms.txt")
        self.assertTrue(llms.startswith(C.LLMS_HEAD + "\n"))
        self.assertEqual(B.strip_llms(WA.undo("llms.txt", DE.undo_de("llms.txt", llms))).encode(), H.at_base("llms.txt"))  # K12-WA-SITE-001
        titles = collections.Counter(re.findall(r"<title>([^<]*)</title>", H.rd(rel))[0] for rel in self.pages.values())
        self.assertEqual(max(titles.values()), 1)
        for rel in self.pages.values():
            p = H.rd(rel)
            self.assertEqual(re.findall(r'<link rel="canonical" href="([^"]*)"', p), [H.SITE + "/" + rel[:-len("index.html")]])
            self.assertNotIn('name="robots"', p)

    def test_shared_edits_are_idempotent_and_strippable(self):
        for rel, strip in (("index.html", B.strip_home), ("terms/index.html", B.strip_terms), ("llms.txt", B.strip_llms)):
            self.assertEqual(strip(WA.undo(rel, DE.undo_de(rel, H.rd(rel)))).encode(), H.at_base(rel), rel)  # K12-WA-SITE-001
        self.assertEqual(B.edit_home(H.rd("index.html"), 969), H.rd("index.html"))
        self.assertEqual(B.edit_terms(H.rd("terms/index.html")), H.rd("terms/index.html"))
        self.assertEqual(B.edit_llms(H.rd("llms.txt"), 969), H.rd("llms.txt"))

    def test_rebuild_into_a_fresh_copy_is_byte_identical_and_removes_strays(self):
        with tempfile.TemporaryDirectory(prefix="k12il-rebuild-") as d:
            site = os.path.join(d, "site")
            os.makedirs(os.path.join(site, "nj"))
            os.makedirs(os.path.join(site, "terms"))
            for rel in ("nj/index.html", "index.html", "terms/index.html", "llms.txt", "sitemap.xml"):
                with open(os.path.join(site, *rel.split("/")), "wb") as f:
                    f.write(H.at_base(rel))
            os.makedirs(os.path.join(site, "il", "stray-1799999"))
            with open(os.path.join(site, "il", "stray-1799999", "index.html"), "w") as f:
                f.write("x")
            for _ in range(2):
                rep, _ = B.run(site, **H.source_kwargs())
            self.assertFalse(os.path.exists(os.path.join(site, "il", "stray-1799999")))
            for rel in ["il/index.html", "api/v1/il/index.json", "data/il/il-teacher-salary-study.csv", *G.SHARED,
                        *list(self.pages.values())[:25]]:
                self.assertEqual(WA.undo(rel, DE.undo_de(rel, H.rb(rel, site))), WA.undo(rel, DE.undo_de(rel, H.rb(rel))), rel)  # K12-WA-SITE-001: WA additions undone on both sides


class AC16Layout(Fixture):
    """Dataviz AC 16 edits 1-4: the IL-only stylesheet il/il.css (style.css is never changed, AC 11)."""
    LINK = '<link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/il/il.css">'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.css = H.rd("il/il.css")
        css = re.sub(r"/\*.*?\*/", "", cls.css, flags=re.S)
        i = css.index("@media (max-width:640px){")
        cls.desktop, cls.mobile = css[:i], css[i + len("@media (max-width:640px){"):]

    def rule(self, part, selector):
        """The declarations of the rule whose selector list contains `selector` exactly (one rule, or the test fails)."""
        found = [decl for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", part) if selector in [x.strip() for x in sel.split(",")]]
        self.assertTrue(found, selector)
        return ";".join(found)

    def test_css_is_built_checked_and_kept(self):
        self.assertEqual(B.CSS_REL, "il/il.css")
        self.assertTrue(G.IL_PATHS.fullmatch("il/il.css"))
        from tools.il_site import render as R
        self.assertEqual(self.css, R.il_css())
        self.assertIn("il/il.css", B.existing_owned(ROOT))  # owned, so --check compares it and stale removal keeps it (it is in outputs)
        self.assertEqual(H.at_base("style.css"), H.rb("style.css"))

    def test_linked_from_the_hub_and_every_district_page_once_after_style_css(self):
        for rel, t in [("il/index.html", H.rd("il/index.html"))] + [(self.pages[k], v) for k, v in self.html.items()]:
            self.assertEqual(t.count(self.LINK), 1, rel)
            self.assertEqual(t.count("/il/il.css"), 1, rel)
        self.assertNotIn("/il/il.css", H.rd("api/v1/il/index.html"))  # its table is .api-files, styled by style.css
        for rel in ("index.html", "terms/index.html", "nj/index.html"):
            self.assertNotIn("il.css", H.rd(rel), rel)

    def test_edit1_no_mid_word_breaks(self):
        for t in ("il-sup", "il-tss", "il-codes", "il-districts"):
            for c in ("th", "td"):
                d = self.rule(self.desktop, f"table.{t} {c}")
                self.assertIn("overflow-wrap:normal", d)
                self.assertIn("word-break:normal", d)

    def test_edit2_wide_tables_scroll_inside_their_box_at_every_width(self):
        self.assertIn("width:max-content", self.rule(self.desktop, "table.il-sup"))
        self.assertIn("width:max-content", self.rule(self.desktop, "table.il-tss"))
        for sel in ("table.il-sup td.num", "table.il-tss td.num", "table.il-sup tbody th", "table.il-tss thead th", "table.il-codes td.mono"):
            self.assertIn("white-space:nowrap", self.rule(self.desktop, sel), sel)
        for part in (self.desktop, self.mobile):  # style.css sets .table-wrap{overflow:visible} at <=640 px; .il-scroll overrides it
            d = self.rule(part, ".table-wrap.il-scroll")
            self.assertIn("overflow-x:auto", d)
            self.assertIn("-webkit-overflow-scrolling:touch", d)
        for leaid, t in self.html.items():
            for tbl in re.findall(r'<table class="(il-sup|il-tss)">', t):
                self.assertIn(f'<div class="table-wrap il-scroll" tabindex="0" role="region" aria-label="'
                              f'{html.escape(C.SUP_H2 if tbl == "il-sup" else C.TSS_H2)}"><table class="{tbl}">', t, leaid)

    def test_edit3_sticky_first_column_and_corner(self):
        for t in ("il-sup", "il-tss"):
            d = self.rule(self.desktop, f"table.{t} tr>th:first-child")
            for decl in ("position:sticky", "left:0", "z-index:1", "background:var(--white)"):
                self.assertIn(decl, d)
            corner = self.rule(self.desktop, f"table.{t} thead tr>th:first-child")
            self.assertIn("z-index:3", corner)
            self.assertIn("background:var(--surface)", corner)
            self.assertIn("z-index:2", self.rule(self.desktop, f"table.{t} thead th"))
        self.assertIn("--white:#fff", H.rd("style.css"))
        self.assertIn("--surface:", H.rd("style.css"))

    def test_edit3_swipe_cue_above_each_wide_table_on_mobile_only(self):
        self.assertEqual(C.SWIPE_CUE, "Swipe sideways to see all columns.")
        cue = f'<p class="il-cue" aria-hidden="true">{html.escape(C.SWIPE_CUE)}</p>'
        self.assertIn("display:none", self.rule(self.desktop, ".il-cue"))
        self.assertIn("display:block", self.rule(self.mobile, ".il-cue"))
        for leaid, t in self.html.items():
            wide = len(re.findall(r'<table class="il-(?:sup|tss)">', t))
            self.assertEqual(t.count(cue), wide, leaid)
            self.assertEqual(len(re.findall(re.escape(cue) + r'<div class="table-wrap il-scroll"[^>]*><table class="il-(?:sup|tss)">', t)), wide, leaid)
        self.assertNotIn("il-cue\"", H.rd("il/index.html"))

    def test_edit4_hub_rows_stack_into_labelled_cards_on_mobile_without_id_districts(self):
        hub = H.rd("il/index.html")
        self.assertNotIn('id="districts"', hub)
        self.assertNotIn("#districts", self.css)
        self.assertIn("display:block", self.rule(self.mobile, "table.il-districts tr"))
        for i, label in enumerate(C.HUB_COLS[1:], 1):
            self.assertIn(f'content:"{label}"', self.rule(self.mobile, f"table.il-districts td:nth-of-type({i})::before"))


if __name__ == "__main__":
    unittest.main()
