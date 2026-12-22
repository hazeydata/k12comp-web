"""Rendering for the Illinois pages, JSON and CSV downloads (K12-IL-SITE-001). Strings come from copy.py; values from data.py rows.

Page chrome (head tags, skip link, site header, footer links) is taken from the committed /nj/ page so IL pages match NJ by construction;
only the footer's licence paragraph is replaced with the ISBE line (IL pages never carry the NJ licence, AC 10).
Every value cell carries data-col (source column) and data-row (0-based row index in the source CSV) so the cell-by-cell checks can map a
cell back to its source string (AC 4). Displayed values are the source string; money adds "$" and thousands separators, other numbers
add thousands separators. Blank renders NOT_COLLECTED (AC 5).
"""
import csv
import html
import io
import json
import os
import re

from . import copy as C
from . import data as D

esc = html.escape
NJ_LICENCE_P = ("<p>CC BY 4.0. Attribution: NJDOE, NCES, district source documents. UFB source files are published by NJ.gov "
                "under NJ.gov terms.</p>")
SUP_CSV_URL = "/data/il/il-superintendent-contract.csv"
TSS_CSV_URL = "/data/il/il-teacher-salary-study.csv"
API_INDEX_URL = "/api/v1/il/index.json"
CSS_PATH = "/il/il.css"
STYLE_LINK = '<link rel="stylesheet" href="/style.css">'
IL_STYLE_LINK = f'<link rel="stylesheet" href="{CSS_PATH}">'


# ---------- chrome ----------
class Chrome:
    def __init__(self, site_root):
        with open(os.path.join(site_root, "nj", "index.html"), encoding="utf-8", newline="") as f:
            nj = f.read()
        head = nj[:nj.index("</head>")]
        head, n = re.subn(r'<script type="application/ld\+json"[^>]*>.*?</script>', "", head, flags=re.S)
        if n != 1:
            raise D.BuildError("/nj/ head does not have exactly one JSON-LD block")
        self.head = head
        self.body = nj[nj.index("</head>") + len("</head>"):nj.index('<main id="main">')]
        foot = nj[nj.index('<footer class="site-footer">'):]
        if foot.count(NJ_LICENCE_P) != 1:
            raise D.BuildError("/nj/ footer licence paragraph not found")
        self.foot = foot.replace(NJ_LICENCE_P, f"<p>{esc(C.FOOTER_LINE)}</p>", 1)
        if C.FOOTER_CREDIT not in self.foot:
            raise D.BuildError("/nj/ footer credit line not found")

    def page(self, path, title, desc, main, jsonld=(), robots=None, il_css=False):
        head = self.head
        if il_css:  # /il/ and the district pages: il/il.css after style.css (style.css itself is never changed, AC 11)
            if head.count(STYLE_LINK) != 1:
                raise D.BuildError("/nj/ head does not link /style.css exactly once")
            head = head.replace(STYLE_LINK, STYLE_LINK + IL_STYLE_LINK, 1)
        url = C.SITE + path
        for pat, val in ((r"<title>[^<]*</title>", f"<title>{esc(title)}</title>"),
                         (r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{esc(desc)}">'),
                         (r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">'),
                         (r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="{esc(title)}">'),
                         (r'<meta property="og:description" content="[^"]*">', f'<meta property="og:description" content="{esc(desc)}">'),
                         (r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{url}">'),
                         (r'<meta property="og:image:alt" content="[^"]*">', f'<meta property="og:image:alt" content="{esc(C.OG_ALT)}">')):
            head, n = re.subn(pat, lambda _m, v=val: v, head, count=1)
            if n != 1:
                raise D.BuildError(f"/nj/ head lacks {pat[:30]}")
        head += "".join(jsonld)
        return head + "</head>" + self.body + '<main id="main">' + main + "</main>" + self.foot


def ld(obj, id_=None):
    s = json.dumps(obj, sort_keys=True).replace("</", "<\\/")
    attr = f' id="{id_}"' if id_ else ""
    return f'<script type="application/ld+json"{attr}>{s}</script>'


def with_suffix(title):
    t = title + C.TITLE_SUFFIX
    return title if len(t) >= C.TITLE_LIMIT else t


# ---------- cells ----------
def badge(fte):
    return (C.BADGE_REPORTED if float(fte) == 0 else C.BADGE_PART_TIME).format(fte=fte)


def cell(col, v, i, money=False, numeric=True):
    """One value cell. v is the source string; i its source row index."""
    attrs = f'data-col="{col}" data-row="{i}"'
    num = ' class="num"' if numeric else ""
    if v == "":
        return f'<td class="{"num " if numeric else ""}na" {attrs}>{esc(C.NOT_COLLECTED)}</td>'
    if col == "il_fte":
        mark = f' <span class="badge">{esc(badge(v))}</span>' if D.is_part_time(v) else ""
        return f"<td{num} {attrs}>{esc(v)}{mark}</td>"
    if col == "longevity_provided":
        letter = C.LONGEVITY_CELL.get(v)
        return f'<td {attrs}>{esc(v)}' + (f' <span class="muted">{esc(letter)}</span>' if letter else "") + "</td>"
    if D.NUMERIC.fullmatch(v):
        shown = D.money(v) if money else D.group_thousands(v)
        zero = f' <span class="muted">({esc(C.ZERO_MARK)})</span>' if D.is_zero(v) else ""
        return f"<td{num} {attrs}>{esc(shown)}{zero}</td>"
    return f"<td {attrs}>{esc(v)}</td>"


def source_link(r):
    name = r["source_url"].rsplit("/", 1)[-1]
    return f'<a href="{esc(r["source_url"])}">{esc(name)}</a>, {esc(r["page_ref"])}'


def years_text(years):
    return C.YEARS.format(first=years[0], last=years[-1])


def cue():
    return f'<p class="il-cue" aria-hidden="true">{esc(C.SWIPE_CUE)}</p>'


# ---------- il/il.css ----------
CSS_HEAD = ("/* K12-IL-SITE-001: the IL-only stylesheet (dataviz AC 16 edits 1-4). Written by tools/il_site/build.py from "
            "tools/il_site/render.py; do not edit by hand. Linked from /il/ and every /il/<slug>-<leaid>/ page after /style.css, "
            "which is never changed. See docs/il-site-layout-notes.md. */\n")
CSS_RULES = (
    # 1. no mid-word or mid-number breaks in any IL table (style.css sets body{overflow-wrap:anywhere})
    "table.il-sup th,table.il-sup td,table.il-tss th,table.il-tss td,table.il-codes th,table.il-codes td,"
    "table.il-districts th,table.il-districts td{overflow-wrap:normal;word-break:normal}",
    # 2. the wide tables are as wide as their content and scroll inside their box at every width; numbers, years and codes stay on one line
    "table.il-sup,table.il-tss{width:max-content}",
    "table.il-sup tbody th,table.il-sup td.num,table.il-tss thead th,table.il-tss td.num,table.il-codes td.mono,table.il-codes td:nth-of-type(3)"
    "{white-space:nowrap}",
    # text cells (title, source link, published text values) wrap between words inside a set width; a nowrap number sets its own width
    "table.il-sup td,table.il-tss td,table.il-sup thead th{width:8em}",
    'table.il-sup td[data-col="source"]{width:18em}',
    "table.il-tss tbody th{width:12em;min-width:12em}",
    ".table-wrap.il-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}",
    # 3. sticky first column (School year / Field), as NJ's guide tables (.grid tr>th:first-child); the corner cell sits above both
    "table.il-sup tr>th:first-child,table.il-tss tr>th:first-child{position:sticky;left:0;z-index:1;background:var(--white);"
    "box-shadow:inset -1px 0 0 var(--line)}",
    "table.il-sup thead th,table.il-tss thead th{z-index:2}",
    "table.il-sup thead tr>th:first-child,table.il-tss thead tr>th:first-child{z-index:3;background:var(--surface)}",
    "table.il-sup tbody tr:hover>th:first-child,table.il-tss tbody tr:hover>th:first-child{background:var(--surface)}",
    ".il-cue{display:none}",
)


def css_mobile():
    """<=640 px: the scrolling box keeps overflow-x:auto (style.css sets .table-wrap{overflow:visible} there), the swipe cue shows, and
    the /il/ hub rows stack into labelled cards (labels from copy.HUB_COLS; no id="districts")."""
    lab = "".join(f'table.il-districts td:nth-of-type({i})::before{{content:"{c}"}}' for i, c in enumerate(C.HUB_COLS[1:], 1))
    return ("@media (max-width:640px){"
            ".table-wrap.il-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:16px}"
            ".il-cue{display:block;margin:0 0 8px;font-size:14px;font-weight:500;color:var(--muted)}"
            "table.il-tss tbody th{width:9em;min-width:9em;font-size:14px}"
            "table.il-sup th,table.il-sup td,table.il-tss th,table.il-tss td{padding:12px}"
            "table.il-districts,table.il-districts tbody,table.il-districts tr,table.il-districts th,table.il-districts td{display:block;width:auto}"
            "table.il-districts thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}"
            "table.il-districts caption{display:block;padding:0 0 16px}"
            "table.il-districts tr{border:1px solid var(--line);border-radius:16px;margin:0 0 12px;padding:16px}"
            "table.il-districts th,table.il-districts td{border:0;padding:0;text-align:left}"
            "table.il-districts td+td{padding-top:8px}"
            "table.il-districts th a{font-size:18px}"
            "table.il-districts td::before{color:var(--muted);font-family:var(--mono);font-size:12px;text-transform:uppercase;display:block}"
            + lab + "}")


def il_css():
    return CSS_HEAD + "\n".join(CSS_RULES) + "\n" + css_mobile() + "\n"


# ---------- district page ----------
def codes_section(d):
    rows = []
    for e in d.codes():
        files = ", ".join(C.DATASET_SHORT[x] for x in e["datasets"])
        rows.append(f'<tr><td class="mono">{esc(e["il_rcdt"])}</td><td class="mono">{esc(", ".join(e["state_district_ids"]))}</td>'
                    f'<td>{esc(C.YEARS.format(first=e["first_school_year"], last=e["last_school_year"]))}</td><td>{esc(files)}</td></tr>')
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in C.CODES_COLS)
    return (f'<section aria-labelledby="codes"><h2 id="codes">{esc(C.CODES_H2)}</h2><p class="note">{esc(C.CODES_SUB)}</p>'
            f'<div class="table-wrap il-scroll" tabindex="0" role="region" aria-label="{esc(C.CODES_H2)}"><table class="il-codes">'
            f'<caption class="sr-only">{esc(C.CODES_H2)}</caption><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody>'
            "</table></div></section>")


def sup_section(d):
    h = f'<section aria-labelledby="sup"><h2 id="sup">{esc(C.SUP_H2)}</h2>'
    if not d.sup:
        return h + f'<p class="empty-guide" data-dataset="sup">{esc(C.NOT_COLLECTED_DATASET.format(dataset=C.SUP_DATASET))}</p></section>'
    num_cols = set(D.SUP_MONEY) | {"il_fte", "il_sick_days", "il_vacation_days"}
    head = "".join('<th scope="col"' + (' class="num"' if c in num_cols else "") + f">{esc(C.SUP_LABELS[c])}</th>"
                   for c in D.SUP_SHOWN) + f'<th scope="col">{esc(C.SUP_SOURCE_LABEL)}</th>'
    body = []
    for i, r in d.sup_display():
        cells = []
        for c in D.SUP_SHOWN:
            if c == "school_year":
                cells.append(f'<th scope="row" data-col="school_year" data-row="{i}">{esc(r[c])}</th>')
            elif c == "title":
                cells.append(cell(c, r[c], i, numeric=False))
            else:
                cells.append(cell(c, r[c], i, money=c in D.SUP_MONEY))
        cells.append(f'<td data-col="source" data-row="{i}">{source_link(r)}</td>')
        body.append(f'<tr data-row="{i}">' + "".join(cells) + "</tr>")
    notes = f'<p class="note">{esc(C.ZERO_NOTE)}</p>'
    if any(D.is_part_time(r["il_fte"]) for _, r in d.sup):
        notes += f'<p class="note" id="il-fte-note">{esc(C.FTE_NOTE)}</p>'
    return (h + f'<p class="note">{esc(C.SUP_SUB)}</p>'
            + cue() + f'<div class="table-wrap il-scroll" tabindex="0" role="region" aria-label="{esc(C.SUP_H2)}"><table class="il-sup">'
            f'<caption class="sr-only">{esc(C.SUP_H2)}</caption><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
            + notes + "</section>")


def tss_section(d):
    h = f'<section aria-labelledby="tss"><h2 id="tss">{esc(C.TSS_H2)}</h2>'
    if not d.tss:
        return h + f'<p class="empty-guide" data-dataset="tss">{esc(C.NOT_COLLECTED_DATASET.format(dataset=C.TSS_DATASET))}</p></section>'
    cols = d.tss_display()
    head = '<th scope="col"><span class="sr-only">Field</span></th>' + "".join(
        f'<th scope="col" data-row="{i}">{esc(r["school_year"])}</th>' for i, r in cols)
    body = []
    for c in D.TSS_SHOWN:
        body.append(f'<tr><th scope="row">{esc(C.TSS_LABELS[c])}</th>'
                    + "".join(cell(c, r[c], i, money=c in D.TSS_MONEY) for i, r in cols) + "</tr>")
    body.append(f'<tr><th scope="row">{esc(C.TSS_SOURCE_LABEL)}</th>'
                + "".join(f'<td data-col="source" data-row="{i}">{source_link(r)}</td>' for i, r in cols) + "</tr>")
    return (h + f'<p class="note">{esc(C.TSS_SUB)}</p>'
            + cue() + f'<div class="table-wrap il-scroll" tabindex="0" role="region" aria-label="{esc(C.TSS_H2)}"><table class="il-tss">'
            f'<caption class="sr-only">{esc(C.TSS_H2)}</caption><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
            f'<p class="note">{esc(C.ZERO_NOTE)}</p><p class="note" id="il-longevity-note">{esc(C.LONGEVITY_NOTE)}</p></section>')


def sources_section(d):
    items = "".join(f'<li><a href="{esc(s["url"])}">{esc(s["label"])}</a> · {esc(C.DATASET_SHORT[s["dataset"]])} · sha256 '
                    f'<code>{esc(s["sha256"])}</code> · retrieved {esc(s["retrieved_at"])}</li>' for s in d.sources())
    return (f'<section aria-labelledby="sources"><h2 id="sources">{esc(C.SOURCES_H2)}</h2>'
            f'<p class="source">{esc(C.SOURCE_CITATION)}</p><ul class="il-sources">{items}</ul></section>')


def notice_block():
    return (f'<p class="disclaimer">{esc(C.SELF_REPORT)}</p>'
            f'<p class="note il-terms">{esc(C.ISBE_NOTICE)} <a href="/terms/#{C.TERMS_ANCHOR}">Terms</a></p>')


def dl_section(d):
    line = C.DL_LINE.format(json=f'<a href="/api/v1/il/{d.leaid}.json">JSON</a>',
                            sup=f'<a href="{SUP_CSV_URL}">superintendent CSV</a>', tss=f'<a href="{TSS_CSV_URL}">Teacher Salary Study CSV</a>')
    return f'<section aria-labelledby="dl"><h2 id="dl">{esc(C.DL_H2)}</h2><p>{line}</p></section>'


def district_title(d, dup_names):
    t = (C.DISTRICT_TITLE_DUP if d.name in dup_names else C.DISTRICT_TITLE).format(name=d.name, leaid=d.leaid)
    return with_suffix(t)


def district_page(chrome, d, dup_names):
    title = district_title(d, dup_names)
    desc = C.DISTRICT_DESC.format(name=d.name, leaid=d.leaid)
    urls = sorted({s["url"] for s in d.sources()})
    ds = {"@context": "https://schema.org", "@type": "Dataset", "name": f"{d.name}, Illinois: ISBE superintendent pay and teacher salary study",
          "description": C.TERMS_NOTICE, "creator": {"@type": "Organization", "name": "K12 Comp (hazeydata)"},
          "creditText": C.SOURCE_CITATION, "license": C.TERMS_URL, "isBasedOn": urls,
          "distribution": {"@type": "DataDownload", "contentUrl": f"/api/v1/il/{d.leaid}.json", "encodingFormat": "application/json"}}
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": C.CRUMB_ROOT, "item": C.SITE + C.HUB_PATH},
        {"@type": "ListItem", "position": 2, "name": d.name, "item": C.SITE + d.path}]}
    main = (f'<nav aria-label="Breadcrumb" class="crumbs"><a href="{C.HUB_PATH}">{esc(C.CRUMB_ROOT)}</a> / '
            f'<span aria-current="page">{esc(d.name)}</span></nav><h1>{esc(d.name)}</h1>'
            f'<p class="meta mono">{esc(C.DISTRICT_META.format(leaid=d.leaid))}</p>' + notice_block()
            + codes_section(d) + sup_section(d) + tss_section(d) + sources_section(d) + dl_section(d))
    return chrome.page(d.path, title, desc, main, [ld(ds, "ld-il"), ld(crumbs, "ld-il-crumbs")], il_css=True)


# ---------- hub ----------
def hub_years(years):
    if not years:
        return f'<td class="na">{esc(C.NOT_COLLECTED)}</td>'
    return f"<td>{esc(C.HUB_YEARS.format(first=years[0], last=years[-1], n=len(years), years='year' if len(years) == 1 else 'years'))}</td>"


def hub_page(chrome, model):
    n = len(model.districts)
    cnt = model.counts()
    rows = "".join(f'<tr><th scope="row"><a href="{d.path}">{esc(d.name)}</a></th><td class="num mono">{d.leaid}</td>'
                   f"{hub_years(d.sup_years())}{hub_years(d.tss_years())}</tr>" for d in model.order)
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in C.HUB_COLS)
    dl = C.HUB_DL.format(sup=f'<a href="{SUP_CSV_URL}">superintendent CSV</a>', tss=f'<a href="{TSS_CSV_URL}">Teacher Salary Study CSV</a>',
                         api='<a href="/api/v1/il/">/api/v1/il/</a>')
    main = (f"<h1>{esc(C.HUB_H1.format(n=n))}</h1><p class=\"sub\">{esc(C.HUB_SUB)}</p>\n" + notice_block()
            + f'<p class="note">{esc(C.HUB_COUNTS.format(n=n, both=cnt["both"], sup_only=cnt["sup_only"], tss_only=cnt["tss_only"]))}</p>\n'
            f'<div class="table-wrap" tabindex="0" role="region" aria-label="{esc(C.HUB_CAPTION)}"><table class="il-districts">'
            f"<caption>{esc(C.HUB_CAPTION)}</caption><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>\n"
            f'<section aria-labelledby="dl"><h2 id="dl">{esc(C.DL_H2)}</h2><p>{dl}</p></section>\n')
    ds = {"@context": "https://schema.org", "@type": "Dataset", "name": "Illinois K-12 superintendent pay and teacher salary study (ISBE)",
          "description": C.TERMS_NOTICE, "creator": {"@type": "Organization", "name": "K12 Comp (hazeydata)"},
          "creditText": C.SOURCE_CITATION, "license": C.TERMS_URL,
          "isBasedOn": sorted({r["source_url"] for r in model.sup_rows} | {r["source_url"] for r in model.tss_rows}),
          "distribution": [{"@type": "DataDownload", "contentUrl": API_INDEX_URL, "encodingFormat": "application/json"},
                           {"@type": "DataDownload", "contentUrl": SUP_CSV_URL, "encodingFormat": "text/csv"},
                           {"@type": "DataDownload", "contentUrl": TSS_CSV_URL, "encodingFormat": "text/csv"}]}
    return chrome.page(C.HUB_PATH, C.HUB_TITLE, C.HUB_DESC.format(n=n), main, [ld(ds, "ld-il")], il_css=True)


# ---------- API ----------
def jnull(v):
    return None if v == "" else v


def dataset_block(rows, cols, extra=None):
    if not rows:
        return {"status": C.NOT_COLLECTED, "rows": []}
    out = []
    for i, r in rows:
        o = {c: jnull(r[c]) for c in cols}
        if extra:
            o.update(extra(r))
        out.append(o)
    return {"status": "published", "rows": out}


def district_json(d):
    doc = {
        "district": d.name, "nces_leaid": d.leaid, "state": "IL", "page": d.path,
        "isbe_district_codes": d.codes(),
        "superintendent_pay": dataset_block(d.sup_display(), D.SUP_JSON_COLS,
                                            lambda r: {"fte_mark": badge(r["il_fte"]) if D.is_part_time(r["il_fte"]) else None}),
        "teacher_salary_study": dataset_block(d.tss_display(), D.TSS_JSON_COLS),
        "sources": [{k: s[k] for k in ("url", "sha256", "retrieved_at", "label", "dataset")} for s in d.sources()],
        "terms_notice": C.TERMS_NOTICE, "license": C.LICENSE_TEXT, "source_citation": C.SOURCE_CITATION,
        "self_report_note": C.SELF_REPORT, "null_label": C.NOT_COLLECTED,
    }
    return dumps(doc)


def dumps(doc):
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def api_index_json(model):
    files = [{"district": d.name, "nces_leaid": d.leaid, "page": d.path, "url": f"/api/v1/il/{d.leaid}.json"}
             for d in sorted(model.districts.values(), key=lambda d: d.leaid)]
    return dumps({"count": len(files), "description": C.API_JSON_DESC, "files": files, "state": "IL",
                  "terms_notice": C.TERMS_NOTICE, "license": C.LICENSE_TEXT, "source_citation": C.SOURCE_CITATION,
                  "self_report_note": C.SELF_REPORT})


def api_index_page(chrome, model):
    ds = sorted(model.districts.values(), key=lambda d: d.leaid)
    rows = "".join(f'<tr><td><a href="/api/v1/il/{d.leaid}.json">{d.leaid}.json</a></td><td>{esc(d.name)}</td>'
                   f'<td><a href="{d.path}">{esc(C.API_PAGE_LINK)}</a></td></tr>' for d in ds)
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in C.API_COLS)
    main = (f"<h1>{esc(C.API_H1)}</h1><p>{C.API_INTRO.format(n=len(ds))}</p>" + notice_block()
            + f'<div class="table-wrap" tabindex="0" role="region" aria-label="{esc(C.API_H1)}"><table class="api-files">'
            f"<caption>{esc(C.API_CAPTION.format(n=len(ds)))}</caption><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>")
    return chrome.page("/api/v1/il/", C.API_TITLE, C.API_DESC, main)


# ---------- CSV ----------
def csv_text(cols, rows):
    """RFC 4180 (csv module, CRLF, minimal quoting). Source columns verbatim; il_terms_notice on every row."""
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([C.TERMS_NOTICE if c == D.TERMS_COL else r[c] for c in cols])
    return buf.getvalue()
