"""K12-IL-SITE-001 AC 19: tools/il_release_guard.py passes on the committed tree and fails closed on each planted fault.

One temp copy of the published tree is made per class; each test plants one fault, runs the full guard, then restores the file. Planted
real names are taken from the pinned superintendent file in memory and are never printed (assertions compare hit text, which never
contains a name). No network.
"""
import contextlib
import html
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import il_site_helpers as H  # noqa: E402
import il_release_guard as G  # noqa: E402
import nj_history_release_guard as NJG  # noqa: E402
from tools.il_site import copy as C  # noqa: E402
from tools.il_site import data as D  # noqa: E402

ROOT = H.ROOT
GIT_ID = ["-c", "user.name=k12-test", "-c", "user.email=k12-test@example.invalid", "-c", "commit.gpgsign=false"]


def run_guard(site, **src):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = G.main(["--site", site, *sum(([f"--{k.replace('_', '-')}", v] for k, v in (src or H.source_kwargs()).items()), [])])
    return rc, out.getvalue()


class Committed(unittest.TestCase):
    def test_guard_passes_on_the_committed_tree(self):
        rc, out = run_guard(ROOT)
        self.assertEqual(rc, 0, out[-3000:])
        self.assertIn("il_release_guard: 0 hit(s): PASS", out)
        self.assertIn("1944 IL files", out)  # 1943 + il/il.css
        self.assertIn("2960 base files checked", out)
        self.assertIn("11385 superintendent rows", out)

    def test_allowlist_is_explicit_and_narrow(self):
        ok = ["il/index.html", "il/il.css", "il/payson-cusd-1-1730990/index.html", "api/v1/il/1730990.json", "api/v1/il/index.json",
              "api/v1/il/index.html", "data/il/il-superintendent-contract.csv", "data/il/il-teacher-salary-study.csv"]
        bad = ["il/raw/x.csv", "il/x.html", "il/Payson-1730990/index.html", "api/v1/il/1730990.csv", "api/v1/il/17309900.json",
               "data/il/il-superintendent_contract.csv", "data/il/names.csv", "il/county/cook/index.html", "api/v1/il/x/index.json",
               "il/style.css", "il/il.js", "il/payson-cusd-1-1730990/il.css", "api/v1/il/il.css", "data/il/il.css"]
        self.assertTrue(all(G.IL_PATHS.fullmatch(p) for p in ok))
        self.assertFalse(any(G.IL_PATHS.fullmatch(p) for p in bad))

    def test_json_key_allowlist(self):
        doc = json.loads(H.rd("api/v1/il/1730990.json"))
        self.assertEqual(G.check_json_keys("x.json", doc), [])
        doc["superintendent_pay"]["rows"][0]["person_name"] = None
        hits = G.check_json_keys("x.json", doc)
        self.assertTrue(any("person-name column key 'person_name'" in h for h in hits))
        self.assertTrue(any("not on the allowlist" in h for h in hits))
        doc = json.loads(H.rd("api/v1/il/1730990.json"))
        doc["notes"] = "x"
        self.assertTrue(G.check_json_keys("x.json", doc))

    def test_nj_guard_allows_exactly_the_two_il_statewide_csvs_over_1mb(self):
        self.assertEqual(NJG.IL_STATEWIDE, ("data/il/il-superintendent-contract.csv", "data/il/il-teacher-salary-study.csv"))
        with tempfile.TemporaryDirectory(prefix="k12il-njguard-") as d:
            for files, ok in (({"data/il/il-superintendent-contract.csv": "x" * (NJG.MAX_TRACKED + 1)}, True),
                              ({"data/il/il-teacher-salary-study.csv": "x" * (NJG.MAX_TRACKED + 1)}, True),
                              ({"data/il/other.csv": "x" * (NJG.MAX_TRACKED + 1)}, False),
                              ({"il/big/index.html": "x" * (NJG.MAX_TRACKED + 1)}, False)):
                repo = tempfile.mkdtemp(dir=d)
                for rel, text in files.items():
                    os.makedirs(os.path.join(repo, os.path.dirname(rel)), exist_ok=True)
                    with open(os.path.join(repo, rel), "w") as f:
                        f.write(text)
                subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
                subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
                subprocess.run(["git", "-C", repo, *GIT_ID, "commit", "-q", "-m", "t"], check=True)
                head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
                if ok:
                    self.assertEqual(NJG.check_repo(repo, head), head)
                else:
                    with self.assertRaisesRegex(NJG.GuardError, "over 1 MB"):
                        NJG.check_repo(repo, head)


class Planted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="k12il-guard-")
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.site = os.path.join(cls._tmp.name, "site")
        os.makedirs(cls.site)
        for rel in G.published(ROOT):
            dst = os.path.join(cls.site, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(ROOT, *rel.split("/")), dst)
        cls.sup = H.source_rows()[0]
        cls.page = H.district_pages()["1730990"]

    def plant(self, rel, mutate):
        p = os.path.join(self.site, *rel.split("/"))
        with open(p, "rb") as f:
            orig = f.read()
        def restore():
            with open(p, "wb") as f:
                f.write(orig)
        self.addCleanup(restore)
        with open(p, "wb") as f:
            f.write(mutate(orig.decode("utf-8")).encode("utf-8"))

    def add(self, rel, data=b"x"):
        p = os.path.join(self.site, *rel.split("/"))
        made, d = [], os.path.dirname(p)
        while not os.path.isdir(d):
            made.append(d)
            d = os.path.dirname(d)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)

        def undo():
            os.remove(p)
            for x in made:  # innermost first
                os.rmdir(x)
        self.addCleanup(undo)

    def assertHit(self, needle):
        rc, out = run_guard(self.site)
        self.assertEqual(rc, 1, out[-2000:])
        self.assertIn(needle, out)
        self.assertIn("FAIL", out)
        return out

    def test_copy_passes(self):
        rc, out = run_guard(self.site)
        self.assertEqual(rc, 0, out[-2000:])

    def test_planted_real_name_in_a_page_fails(self):
        r = self.sup[0]
        self.plant(self.page, lambda t: t.replace("<h1>", f"<p>{r['il_first_name']} {r['il_last_name']}</p><h1>", 1))
        out = self.assertHit(f"{self.page}: superintendent person name in output")
        self.assertNotIn(r["il_last_name"], out)

    def test_planted_last_first_name_in_json_fails(self):
        r = self.sup[5]
        self.plant("api/v1/il/1730990.json", lambda t: t.replace('"title": "District Superintendent"',
                                                                 f'"title": "District Superintendent {r["il_last_name"]}, {r["il_first_name"]}"', 1))
        self.assertHit("api/v1/il/1730990.json: superintendent person name in output")

    def test_planted_made_up_name_fails_on_the_vocabulary_check(self):
        self.plant(self.page, lambda t: t.replace("<h1>", "<p>Superintendent Zebulon Quackenbushwick</p><h1>", 1))
        self.assertHit("not in the published source values or the build's copy (possible name)")

    def test_planted_name_column_in_the_csv_fails(self):
        self.plant("data/il/il-superintendent-contract.csv", lambda t: t.replace("state,school_year,", "state,il_last_name,school_year,", 1))
        out = self.assertHit("data/il/il-superintendent-contract.csv: header differs")
        self.assertIn("person-name column identifier", out)

    def test_planted_name_column_key_in_json_fails(self):
        self.plant("api/v1/il/1730990.json", lambda t: t.replace('"district":', '"il_first_name": null,\n "district":', 1))
        self.assertHit("person-name column key 'il_first_name'")

    def test_planted_raw_file_fails(self):
        self.add("data/il/SY2013-2017-ATSB-Reports.xlsx", b"PK\x03\x04")
        out = self.assertHit("data/il/SY2013-2017-ATSB-Reports.xlsx: raw file or raw/ directory in the tree")
        self.assertIn("path not on the IL allowlist", out)

    def test_planted_raw_directory_fails(self):
        self.add("raw/il_eis_2024.csv", b"a,b\n")
        self.assertHit("raw/: raw file or raw/ directory in the tree")

    def test_planted_cc_by_in_the_il_stylesheet_fails(self):
        self.plant("il/il.css", lambda t: t + "/* CC BY 4.0 */\n")
        self.assertHit("il/il.css: CC BY claim on an IL output")

    def test_planted_name_in_the_il_stylesheet_fails(self):
        r = self.sup[0]
        self.plant("il/il.css", lambda t: t + f'.x::before{{content:"{r["il_first_name"]} {r["il_last_name"]}"}}\n')
        self.assertHit("il/il.css: superintendent person name in output")

    def test_planted_cc_by_fails(self):
        self.plant(self.page, lambda t: t.replace("</main>", "<p>License: CC BY 4.0</p></main>", 1))
        self.assertHit(f"{self.page}: CC BY claim on an IL output")
        self.plant("api/v1/il/index.json", lambda t: t.replace('"state": "IL"', '"state": "IL", "license2": "https://creativecommons.org/licenses/by/4.0/"', 1))
        self.assertHit("api/v1/il/index.json: CC BY claim on an IL output")

    def test_missing_isbe_notice_fails(self):
        # the visible disclaimer goes; the same words stay inside the head's JSON-LD description, which must not count
        self.plant(self.page, lambda t: t.replace(f'<p class="disclaimer">{html.escape(C.SELF_REPORT)}</p>', '<p class="disclaimer">Data.</p>', 1))
        self.assertHit(f"{self.page}: self-report / as-is note missing")

    def test_notice_dropped_from_one_csv_row_fails(self):
        self.plant("data/il/il-teacher-salary-study.csv", lambda t: t.replace(C.TERMS_NOTICE + "\r\n", "x\r\n", 1))
        self.assertHit("data/il/il-teacher-salary-study.csv: row 0 lacks the ISBE notice")

    def test_unexpected_path_fails(self):
        self.add("il/extra.html", b"<html></html>")
        self.assertHit("il/extra.html: path not on the IL allowlist")
        self.add("secret/notes.txt", b"x")
        self.assertHit("secret/notes.txt: unexpected published path")

    def test_nj_change_fails(self):
        self.plant("nj/absecon-city-3400660/index.html", lambda t: t.replace("$178,499", "$178,500", 1))
        self.assertHit("nj/absecon-city-3400660/index.html: differs from base")
        self.plant("llms.txt", lambda t: t[:t.index("(End of Washington section.)")] + t[t.index("(End of Washington section.)"):].replace("Licence: CC BY 4.0", "Licence: CC BY-SA 4.0", 1))  # K12-WA-SITE-001: the WA llms.txt block also says CC BY 4.0; plant in the NJ text after it
        self.assertHit("llms.txt: differs from base 91e6dc350ed8 outside the IL additions")

    def test_altered_cell_fails(self):
        self.plant("api/v1/il/1730990.json", lambda t: t.replace('"il_base_salary": "', '"il_base_salary": "1', 1))
        self.assertHit("api/v1/il/1730990.json: differs from a fresh build of the pinned inputs")

    def test_tampered_input_is_an_error_not_a_pass(self):
        with tempfile.TemporaryDirectory(prefix="k12il-guard-tamper-") as d:
            for p, b in H.raw_inputs().items():
                with open(os.path.join(d, os.path.basename(p)), "wb") as f:
                    f.write(b if p == D.TSS else b[:-1] + b"X")
            rc, out = run_guard(self.site, data_dir=d)
        self.assertEqual(rc, 2)
        self.assertIn("IL GUARD ERROR", out)
        self.assertIn("sha256 mismatch", out)

    def test_missing_base_commit_is_an_error(self):
        with tempfile.TemporaryDirectory(prefix="k12il-guard-norepo-") as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = G.main(["--site", self.site, "--repo", d,
                             *sum(([f"--{k.replace('_', '-')}", v] for k, v in H.source_kwargs().items()), [])])
        self.assertEqual(rc, 2, out.getvalue())


if __name__ == "__main__":
    unittest.main()
