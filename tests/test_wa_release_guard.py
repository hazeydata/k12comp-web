import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import wa_release_guard as G  # noqa: E402

BASE = "a82910e2c0bbe55e13b349e886e64b451d4d0376"


def data_dir():
    d = os.environ.get("K12_WA_DATA_DIR")
    if d and os.path.isdir(d):
        return d
    raise RuntimeError("no WA inputs: set K12_WA_DATA_DIR; the WA guard tests do not skip")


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


if __name__ == "__main__":
    unittest.main()
