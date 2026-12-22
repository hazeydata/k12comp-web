"""K12-IL-SITE-001: the Illinois build adds files under il/, api/v1/il/ and data/il/ and adds one block to each of four shared files
(/, /terms/, llms.txt, sitemap.xml). Earlier tickets' tests compare the tree or those files with older bases; `undo(rel, text)` removes
exactly this ticket's additions (the build's own strip functions), and `is_il_path` / `is_il_change` name exactly the IL files, so those
comparisons stay byte-exact for everything else. tests/test_il_site.py pins the additions themselves (and that undo gives back
k12comp-web 91e6dc35's bytes for the four shared files)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tools.il_site import build as B  # noqa: E402

IL_PATH = re.compile(r"il/index\.html|il/il\.css|il/[a-z0-9-]+-\d{7}/index\.html|api/v1/il/(?:\d{7}|index)\.json|api/v1/il/index\.html"
                     r"|data/il/il-superintendent-contract\.csv|data/il/il-teacher-salary-study\.csv")
SHARED = ("index.html", "terms/index.html", "llms.txt", "sitemap.xml")
# this ticket's tools, tests and docs (the tools/ tests/ docs/ prefixes are already allowed by the scope tests that check them)
OWN = {"tools/il_site/__init__.py", "tools/il_site/pin.json", "tools/il_site/data.py", "tools/il_site/copy.py", "tools/il_site/render.py",
       "tools/il_site/build.py", "tools/il_release_guard.py", "tests/test_il_site.py", "tests/test_il_release_guard.py",
       "tests/il_site_helpers.py", "tests/k12_il_helpers.py", "docs/il-site.md", "docs/il-site-copy.md", "docs/il-site-layout-notes.md"}


def is_il_path(rel):
    return IL_PATH.fullmatch(rel) is not None


def undo(rel, text):
    """The file without this ticket's additions (str or bytes in, same type out). Any other file comes back unchanged."""
    if rel not in SHARED:
        return text
    raw = isinstance(text, bytes)
    t = text.decode("utf-8") if raw else text
    if rel == "index.html":
        t = B.strip_home(t)
    elif rel == "terms/index.html":
        t = B.strip_terms(t)
    elif rel == "llms.txt":
        t = B.strip_llms(t)
    else:
        t = B.SM_HEAD + "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in B.strip_sitemap(t)) + "</urlset>\n"
    return t.encode("utf-8") if raw else t


def is_il_change(rel, root=ROOT):
    """True for an IL-owned file, or a shared file whose only difference from k12comp-web 91e6dc35 is this ticket's addition."""
    if is_il_path(rel):
        return True
    if rel in SHARED:
        import subprocess
        with open(os.path.join(root, *rel.split("/")), "rb") as f:
            now = f.read()
        base = subprocess.run(["git", "-C", ROOT, "show", f"91e6dc350ed82dd1334f7995983a33bb2d75af04:{rel}"], capture_output=True, check=True).stdout
        return undo(rel, now) == base and now != base
    return False
