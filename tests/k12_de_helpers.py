import re
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.de_site import build as B  # noqa: E402
from tools.de_site import data as D  # noqa: E402


_downloads = None


def ensure_inputs():
    global _downloads
    d = os.environ.get("K12_DE_DATA_DIR")
    if d:
        if not all(os.path.isfile(os.path.join(d, n)) for n in D.INPUTS):
            raise RuntimeError("no DE inputs in K12_DE_DATA_DIR; the DE tests do not skip")
        return d
    _downloads = tempfile.TemporaryDirectory(prefix="k12-de-inputs-")
    dest = _downloads.name
    try:
        D.download(dest)
    except BaseException:
        _downloads.cleanup()
        _downloads = None
        raise
    os.environ["K12_DE_DATA_DIR"] = dest
    return dest


DE_PATH = re.compile(r"de/index\.html|de/de\.css|de/[a-z0-9-]+-(?:\d{7}|\d+-unmatched)/index\.html"
                     r"|api/v1/de/(?:\d{7}|index)\.json|api/v1/de/unmatched/[a-z0-9-]+-\d+\.json|api/v1/de/index\.html"
                     r"|data/de/de-superintendent-average-salary-2024-25\.csv")
DE_SHARED = ("index.html", "terms/index.html", "llms.txt", "sitemap.xml")
DE_BASE = "a2629b6570331f4cf21ddeff84f5d50438548098"
DE_OWN = {"tools/de_site/__init__.py", "tools/de_site/pin.json", "tools/de_site/data.py", "tools/de_site/copy.py",
          "tools/de_site/render.py", "tools/de_site/build.py", "tools/de_site/release.py", "tools/de_release_guard.py",
          "tests/test_de_site.py", "tests/k12_de_helpers.py", "docs/de-site.md"}


def is_de_path(rel):
    return DE_PATH.fullmatch(rel) is not None


def undo_de(rel, text):
    if rel not in DE_SHARED:
        return text
    from tools.de_site import build as DEB
    raw = isinstance(text, bytes)
    t = text.decode("utf-8") if raw else text
    t = DEB.strip_shared(rel, t)
    return t.encode("utf-8") if raw else t


def is_de_change(rel, root=ROOT):
    if rel == ".github/workflows/release-build.yml":
        from tools import il_release_guard as G
        import subprocess
        now = open(os.path.join(root, rel), "rb").read()
        stripped = G.strip_de_release(now.decode("utf-8")).encode("utf-8")
        base = subprocess.run(["git", "-C", ROOT, "show", f"{DE_BASE}:{rel}"], capture_output=True, check=True).stdout
        return stripped != now and stripped == base
    if is_de_path(rel) or rel in DE_OWN:
        return True
    if rel in DE_SHARED:
        import subprocess
        with open(os.path.join(root, *rel.split("/")), "rb") as f:
            now = f.read()
        base = subprocess.run(["git", "-C", ROOT, "show", f"{DE_BASE}:{rel}"], capture_output=True, check=True).stdout
        return undo_de(rel, now) == base and now != base
    return False
