"""K12-UPKEEP-002: the dead West Windsor-Plainsboro contract link must not reappear; the district's current copy of the same document
replaces it, the sha256 is unchanged, and /api/v1/nj/ stays out of sitemap.xml."""
import json
import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k12_deadlink_helpers as deadlink  # noqa: E402
import k12_wa_helpers as WA  # noqa: E402
import k12_de_helpers as DE  # noqa: E402  (K12-DE-SITE-001: DE files and the DE additions to /, /terms/, llms.txt and sitemap.xml)
import nj_indexing as I  # noqa: E402
from nj_history import data as D  # noqa: E402

# Built from parts so this file does not match its own scan.
NEEDLES = ("west-" + "windsor-plainsboro.k12.nj.us", "item" + "Id=60107411")
OLD_URL = "https://www." + NEEDLES[0] + "/common/pages/DisplayFile.aspx?" + NEEDLES[1]
NEW_URL = ("https://files-backend.assets.thrillshare.com/documents/asset/uploaded_file/6138/Wwps/f4577ad4-47f6-4cda-9f3a-8f09ca077dbe/"
           "2023-2027-WW-P-Education-Association-Contract.pdf")
SHORT = NEW_URL.rsplit("/", 1)[1]
SHA = "eb103b292df7d090daecb013c1459151da41e06e5b1289b195b2e9036133fab1"
API = "api/v1/nj/3417700.json"
PAGE = "nj/w-windsor-plainsboro-reg-3417700/index.html"
BASE = "df7ebd070a07fe9fb8a653646392957c6e28f65b"
EXTS = (".html", ".json", ".md", ".js", ".css", ".xml", ".txt", ".csv", ".py", ".tsv")


def tracked():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout
    return [f for f in out.decode().split("\0") if f.endswith(EXTS)]


def read(rel):
    with open(os.path.join(ROOT, *rel.split("/")), encoding="utf-8", newline="") as fh:
        return fh.read()


def scan(read_file, files):
    me = os.path.relpath(os.path.abspath(__file__), ROOT).replace(os.sep, "/")
    return [f"{f}: {n}" for f in files if f != me for n in NEEDLES if n.lower() in read_file(f).lower()]


class DeadLink(unittest.TestCase):
    def test_no_old_needle_in_tracked_files(self):
        files = [f for f in tracked() if os.path.exists(os.path.join(ROOT, f))]
        self.assertEqual(scan(read, files), [])

    def test_scan_fails_when_the_old_url_returns(self):
        files = [f for f in tracked() if os.path.exists(os.path.join(ROOT, f))]
        planted = lambda f: read(f) + (OLD_URL if f == PAGE else "")
        self.assertEqual(scan(planted, files), [f"{PAGE}: {n}" for n in NEEDLES])

    def test_api_urls_and_sha(self):
        d = json.loads(read(API))
        self.assertEqual(read(API).count(NEW_URL), 258)
        self.assertEqual(len(d["salary_cells"]), 256)
        for c in d["salary_cells"]:
            self.assertEqual((c["source_url"], c["sha256"]), (NEW_URL, SHA))
        self.assertEqual(len(d["contract_terms"]), 1)
        for ct in d["contract_terms"]:
            self.assertEqual((ct["source_url"], ct["sha256"]), (NEW_URL, SHA))
        srcs = [s for s in d["sources"] if s.get("sha256") == SHA]
        self.assertEqual(len(srcs), 1)
        self.assertEqual(srcs[0]["url"], NEW_URL)

    def test_district_page(self):
        t = read(PAGE)
        self.assertEqual(t.count(NEW_URL), 12)
        self.assertEqual(t.count(f'{NEW_URL}">{SHORT}</a>'), 4)
        self.assertNotIn("DisplayFile.aspx", t)
        self.assertIn(f'id="src-{SHA[:12]}"', t)
        self.assertEqual(read("nj/history/index.html").count(NEW_URL), 3)


class Override(unittest.TestCase):
    def test_pre_fix_page_maps_to_the_committed_page(self):
        for rel in (PAGE, "nj/history/index.html"):
            pre = deadlink.undo(read(rel))
            self.assertEqual(pre.count(OLD_URL), read(rel).count(NEW_URL))
            self.assertEqual(D.apply_source_url_overrides(pre), read(rel), rel)
        self.assertEqual(deadlink.undo(read(PAGE)).count(f'{OLD_URL}">DisplayFile.aspx</a>'), 4)

    def test_edison_short_text_still_rewritten(self):
        old = "https://5il" ".co/2u0cp"
        new = deadlink.NEW_URL
        self.assertEqual(D.apply_source_url_overrides(f'<a href="{old}">2u0cp</a> {old}'), f'<a href="{new}">{new.rsplit("/", 1)[1]}</a> {new}')

    def test_guide_cells_use_the_override(self):
        self.assertEqual(D.SOURCE_URL_OVERRIDES[OLD_URL], NEW_URL)

    def test_the_three_files_differ_from_base_by_the_url_only(self):
        for rel in (PAGE, "nj/history/index.html", API):
            base = subprocess.run(["git", "-C", ROOT, "show", f"{BASE}:{rel}"], capture_output=True)
            if base.returncode:
                self.skipTest("base commit not available")
            back = read(rel).replace(f'{NEW_URL}">{SHORT}</a>', f'{OLD_URL}">DisplayFile.aspx</a>').replace(NEW_URL, OLD_URL)
            self.assertEqual(back, base.stdout.decode("utf-8"), rel)


class SitemapExcludesApi(unittest.TestCase):
    def test_sitemap_has_no_api_or_json_urls_and_equals_sitemap_rels(self):
        root = ET.parse(os.path.join(ROOT, "sitemap.xml")).getroot()
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [u.find("s:loc", ns).text for u in root.findall("s:url", ns)]
        self.assertEqual(len([u for u in locs if not u.startswith(("https://k12comp.com/il/", "https://k12comp.com/wa/", "https://k12comp.com/de/"))]), 611)  # K12-IL-SITE-001 adds /il/ + 969 (tests/test_il_site.py)
        self.assertEqual([u for u in locs if "/api/" in u or u.endswith(".json")], [])
        pages = {rel: I.read(os.path.join(ROOT, rel)) for rel in I.html_files(ROOT) if not (WA.is_wa_path(rel) or DE.is_de_path(rel))}
        self.assertEqual([u for u in locs if not u.startswith(("https://k12comp.com/wa/", "https://k12comp.com/de/"))], [I.url_of(r) for r in I.sitemap_rels(pages)])


if __name__ == "__main__":
    unittest.main()
