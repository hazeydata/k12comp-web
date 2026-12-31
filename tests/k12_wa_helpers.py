import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.wa_site import build as B  # noqa: E402

WA_PATH = re.compile(r"wa/index\.html|wa/wa\.css|wa/[a-z0-9-]+-(?:\d{7}|unmatched)/index\.html"
                     r"|api/v1/wa/(?:\d{7}|index)\.json|api/v1/wa/unmatched/[a-z0-9-]+\.json|api/v1/wa/index\.html"
                     r"|data/wa/wa-superintendent-2025-26\.csv")
SHARED = B.SHARED
BASE = "a82910e2c0bbe55e13b349e886e64b451d4d0376"
OWN = {"tools/wa_site/__init__.py", "tools/wa_site/pin.json", "tools/wa_site/data.py", "tools/wa_site/copy.py",
       "tools/wa_site/render.py", "tools/wa_site/build.py", "tools/wa_site/release.py", "tools/wa_site/leaid_manual.csv", "tools/wa_release_guard.py",
       "tests/test_wa_site.py", "tests/test_wa_release_guard.py", "tests/k12_wa_helpers.py",
       "tests/test_wa_fixtures.py", "docs/wa-site.md"}


def is_wa_path(rel):
    return WA_PATH.fullmatch(rel) is not None


def undo(rel, text):
    if rel not in SHARED:
        return text
    raw = isinstance(text, bytes)
    t = text.decode("utf-8") if raw else text
    t = B.strip_shared(rel, t)
    return t.encode("utf-8") if raw else t


def is_wa_change(rel, root=ROOT):
    if rel == ".github/workflows/release-build.yml":
        from tools import il_release_guard as G
        return G.wa_release_change_only(rel, root)
    if is_wa_path(rel) or rel in OWN:
        return True
    if rel in SHARED:
        import subprocess
        with open(os.path.join(root, *rel.split("/")), "rb") as f:
            now = f.read()
        base = subprocess.run(["git", "-C", ROOT, "show", f"{BASE}:{rel}"], capture_output=True, check=True).stdout
        return undo(rel, now) == base and now != base
    return False


def ensure_inputs():
    import hashlib
    import tempfile
    import urllib.request
    from tools.wa_site import data as D
    d = os.environ.get("K12_WA_DATA_DIR")
    if d:
        if not all(os.path.isfile(os.path.join(d, n)) for n in D.INPUTS):
            raise RuntimeError("no WA inputs in K12_WA_DATA_DIR; the WA tests do not skip")
        return d
    pin = D.load_pin()
    dest = os.path.join(tempfile.gettempdir(), "k12-wa-inputs")
    os.makedirs(dest, mode=0o700, exist_ok=True)
    for name in D.INPUTS:
        path = os.path.join(dest, name)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() == pin["files"][name]:
                    continue
        urllib.request.urlretrieve(pin["sources"][name], path)
        with open(path, "rb") as f:
            got = hashlib.sha256(f.read()).hexdigest()
        if got != pin["files"][name]:
            raise RuntimeError(f"downloaded {name} does not match the pinned sha256")
    os.environ["K12_WA_DATA_DIR"] = dest
    return dest
