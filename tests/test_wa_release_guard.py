import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import k12_wa_helpers as WA

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import wa_release_guard as G  # noqa: E402

BASE = "a82910e2c0bbe55e13b349e886e64b451d4d0376"


def data_dir():
    return WA.ensure_inputs()


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="k12wa-guard-")
        cls.site = os.path.join(cls.tmp.name, "site")
        shutil.copytree(ROOT, cls.site, ignore=shutil.ignore_patterns(".git", "__pycache__"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def guard(self):
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            hits = G.run(self.site, data_dir(), ROOT, log=lambda *_: None)
        return hits

    def plant(self, rel, fn):
        p = os.path.join(self.site, *rel.split("/"))
        with open(p, encoding="utf-8", newline="") as f:
            old = f.read()
        new = fn(old)
        self.assertNotEqual(new, old, rel)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(new)
        def restore():
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(old)
        self.addCleanup(restore)

    def test_clean_tree_passes(self):
        self.assertEqual(self.guard(), [])

    def test_missing_attribution_fails(self):
        from tools.wa_site import copy as C
        self.plant("wa/index.html", lambda t: t.replace("This resource was adapted", "This resource was adapted!", 1))
        self.assertTrue(any("attribution" in h or "differs from a fresh build" in h for h in self.guard()))

    def test_extra_path_fails(self):
        p = os.path.join(self.site, "wa", "extra.txt")
        with open(p, "w") as f:
            f.write("x")
        self.addCleanup(os.remove, p)
        self.assertTrue(any("wa/extra.txt" in h for h in self.guard()))

    def test_raw_workbook_fails(self):
        p = os.path.join(self.site, "wa", "source.xlsx")
        with open(p, "wb") as f:
            f.write(b"PK")
        self.addCleanup(os.remove, p)
        self.assertTrue(any("raw file" in h for h in self.guard()))

    def test_nj_change_fails(self):
        pages = [x for x in os.listdir(os.path.join(self.site, "nj")) if x.endswith("") and os.path.isdir(os.path.join(self.site, "nj", x))]
        rel = f"nj/{sorted(pages)[0]}/index.html"
        self.plant(rel, lambda t: t.replace("</h1>", "</h1> ", 1))
        self.assertTrue(any("differs from base" in h for h in self.guard()))


    def test_only_exact_washington_steps_are_allowed_in_release_workflow(self):
        from tools import il_release_guard as IL
        p = IL.WA_RELEASE
        with open(os.path.join(ROOT, p), "rb") as f:
            now = f.read()
        base = subprocess.run(["git", "-C", ROOT, "show", f"{BASE}:{p}"], capture_output=True, check=True).stdout
        self.assertNotEqual(now, base)
        self.assertEqual(IL.strip_wa_release(p, now), base)
        self.assertTrue(WA.is_wa_change(p))
        self.assertEqual(IL.strip_wa_release(".github/workflows/ci.yml", now), now)
        with tempfile.TemporaryDirectory(prefix="k12wa-workflow-") as d:
            dst = os.path.join(d, p)
            os.makedirs(os.path.dirname(dst))
            mutations = [
                now + b"# unrelated change\n",
                now.replace(b"retention-days: 7", b"retention-days: 8"),
                now.replace(b"python3 tools/wa_release_guard.py", b"python3 tools/wa_release_guard.py --help || true #"),
                now.replace(IL.WA_RELEASE_ADDITIONS[0][0].encode(), b"", 1),
                now + IL.WA_RELEASE_ADDITIONS[1][0].encode(),
            ]
            for mutated in mutations:
                self.assertNotEqual(mutated, now)
                self.assertNotEqual(IL.strip_wa_release(p, mutated), base)
                with open(dst, "wb") as f:
                    f.write(mutated)
                self.assertFalse(WA.is_wa_change(p, d))

    def test_external_hosts_allow_only_existing_hosts_and_ospi_source(self):
        from tools.wa_site import copy as C
        blobs = G.base_blobs(ROOT)
        rel = "wa/index.html"
        self.assertIn(C.OSPI_URL, G.read(self.site, rel).decode("utf-8"))
        self.assertEqual(G.host_hits(self.site, [rel], blobs), [])
        p = os.path.join(self.site, rel)
        with open(p, "rb") as f:
            original = f.read()
        try:
            for fragment in (
                '<a href="https://ospi.k12.wa.us">OSPI</a>',
                "Source: OSPI (https://ospi.k12.wa.us).",
                '{"source": "https://ospi.k12.wa.us"}',
            ):
                with open(p, "wb") as f:
                    f.write(original + fragment.encode())
                self.assertEqual(G.host_hits(self.site, [rel], blobs), [], fragment)
            for url, host in (
                ("https://example.org/data", "example.org"),
                ("https://ospi.k12.wa.us.example.org/data", "ospi.k12.wa.us.example.org"),
                ("https://ospi.k12.wa.us/other", "ospi.k12.wa.us"),
                ("https://ospi.k12.wa.us/", "ospi.k12.wa.us"),
                ("http://ospi.k12.wa.us", "ospi.k12.wa.us"),
                ("https://ospi.k12.wa.us?x=1", "ospi.k12.wa.us"),
                ("https://ospi.k12.wa.us#x", "ospi.k12.wa.us"),
                ("https://ospi.k12.wa.us:443", "ospi.k12.wa.us:443"),
                ("https://ospi.k12.wa.us&#47;other", "ospi.k12.wa.us"),
                ("//example.org/data", "example.org"),
            ):
                with open(p, "wb") as f:
                    f.write(original + f'<a href="{url}">x</a>'.encode())
                hits = G.host_hits(self.site, [rel], blobs)
                self.assertEqual(hits, [f"{rel}: external host {host} is not allowed"])
        finally:
            with open(p, "wb") as f:
                f.write(original)


if __name__ == "__main__":
    unittest.main()
