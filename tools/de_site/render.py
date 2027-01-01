import csv
import html
import io
import json
import os
import re
from decimal import Decimal, ROUND_HALF_UP

from . import copy as C
from . import data as D

esc = html.escape
NJ_LICENCE_P = ("<p>CC BY 4.0. Attribution: NJDOE, NCES, district source documents. UFB source files are published by NJ.gov "
                "under NJ.gov terms.</p>")
CSV_URL = "/data/de/de-superintendent-average-salary-2024-25.csv"
STYLE_LINK = '<link rel="stylesheet" href="/style.css">'


def css_mobile():
    out = []
    for cls, cols in (("de-districts", C.HUB_COLS), ("de-sup", (C.SUP_FIELD_H, C.SUP_VALUE_H)), ("api-files", C.API_COLS)):
        t = f".de-scroll>table.{cls}"
        labels = "".join(f'{t} tbody td:nth-of-type({i})::before{{content:"{c}"}}' for i, c in enumerate(cols if cls == "api-files" else cols[1:], 1))
        out.append(
            ".de-scroll:has(>table." + cls + "){max-height:none;overflow:visible;border:0;border-radius:0}"
            f"{t},{t} tbody,{t} tr,{t} th,{t} td{{display:block;width:auto;box-sizing:border-box}}"
            f"{t} thead{{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}}"
            f"{t} tbody tr{{border:1px solid var(--line);border-radius:16px;margin:0 0 12px;padding:12px 16px}}"
            f"{t} th,{t} td,{t} td.num{{display:block;border:0;padding:0;text-align:left}}"
            f"{t} td{{padding-top:6px}}"
            f"{t} th a{{font-size:18px}}"
            f"{t} td::before{{color:var(--muted);font-family:var(--mono);font-size:12px;text-transform:uppercase;display:block}}"
            + labels)
    return "@media (max-width:640px){" + "".join(out) + "}"


DE_CSS = """.table-wrap.de-scroll{box-sizing:border-box;max-width:100%;overflow-x:auto;overflow-y:auto;-webkit-overflow-scrolling:touch}
.de-scroll>table{width:100%}
.de-scroll>table.de-sup{width:100%;table-layout:fixed}
.de-scroll table.de-sup th[scope="row"]{width:50%;text-align:left;font-weight:600}
.de-scroll table.de-sup thead th,.de-scroll table.de-sup td{text-align:right}
.de-scroll th.num,.de-scroll table.de-districts td.num{text-align:right}
.de-scroll>table th,.de-scroll>table td{overflow-wrap:normal;word-break:normal;hyphens:manual}
.de-scroll table td.de-money,.de-scroll table td.num{white-space:nowrap}
.de-scroll table.de-districts th.num,.de-scroll table.de-sup thead th{font-family:inherit}
p.meta.mono .de-nowrap{white-space:nowrap}
@media (max-width:640px){.de-scroll table.de-sup td[data-col="page_ref"]{overflow-wrap:anywhere}}
@media (max-width:640px){.de-scroll>table th,.de-scroll>table td{padding:10px 8px}}
""" + css_mobile() + "\n"


def attribution_html():
    t = esc(C.ATTRIBUTION)
    t = t.replace(C.PORTAL_TEXT, f'<a href="{C.DATASET_URL}">{C.PORTAL_TEXT}</a>', 1)
    t = t.replace(f"({C.DATASET_URL})", f'(<a href="{C.DATASET_URL}">{C.DATASET_URL}</a>)', 1)
    return (f'<p class="note de-attribution">{t}</p>'
            f'<p class="note de-terms">Portal terms: <a href="{C.TERMS_URL}">{C.TERMS_URL}</a></p>')


class Chrome:
    def __init__(self, site_root):
        with open(os.path.join(site_root, "nj", "index.html"), encoding="utf-8", newline="") as f:
            nj = f.read()
        head = nj[:nj.index("</head>")]
        head, n = re.subn(r'<script type="application/ld\+json"[^>]*>.*?</script>', "", head, flags=re.S)
        if n != 1:
            raise D.BuildError("/nj/ head does not have exactly one JSON-LD block")
        if head.count(STYLE_LINK) != 1:
            raise D.BuildError("/nj/ head does not link /style.css exactly once")
        self.head = head.replace(STYLE_LINK, STYLE_LINK + '<link rel="stylesheet" href="/de/de.css">', 1)
        self.body = nj[nj.index("</head>") + len("</head>"):nj.index('<main id="main">')]
        foot = nj[nj.index('<footer class="site-footer">'):]
        if foot.count(NJ_LICENCE_P) != 1:
            raise D.BuildError("/nj/ footer licence paragraph not found")
        self.foot = foot.replace(NJ_LICENCE_P, f'<p class="note de-attribution">{esc(C.ATTRIBUTION)}</p>', 1)

    def page(self, path, title, desc, main, jsonld=()):
        head = self.head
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


def ld(obj, id_):
    return f'<script type="application/ld+json" id="{id_}">{json.dumps(obj, sort_keys=True).replace("</", "<\\/")}</script>'


def dumps(doc):
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def group(s):
    whole, _, frac = s.partition(".")
    parts = []
    while len(whole) > 3:
        whole, parts = whole[:-3], [whole[-3:]] + parts
    return ",".join([whole] + parts) + ("." + frac if frac else "")


def money(v):
    q = Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return "$" + group(f"{q:.2f}")


def display(field, v):
    if v is None:
        return esc(C.NOT_REPORTED), "na"
    if field == "title":
        return esc(v), ""
    if field in C.MONEY:
        return money(v), "num de-money"
    return esc(v), "num"


def reason_text(d):
    return C.NA_REASON_LABELS.get(d.na_reason, C.NO_FEDERAL_ID)


def notices():
    return f'<p class="disclaimer de-notice">{esc(C.NOTICE)}</p>'


def dataset_ld(name, dist):
    return {"@context": "https://schema.org", "@type": "Dataset", "name": name, "description": C.DATASET_DESC,
            "creator": {"@type": "Organization", "name": "K12 Comp (hazeydata)"}, "license": C.TERMS_URL,
            "isBasedOn": [C.DATASET_URL, C.CCD_URL], "temporalCoverage": "2024-25", "creditText": C.ATTRIBUTION,
            "distribution": dist}


def is_zero(v):
    return v is not None and Decimal(v) == 0


def value_cell(r, c):
    shown, cls = display(c, r[c])
    attr = f' class="{cls}"' if cls else ""
    val = "" if r[c] is None else esc(r[c])
    return f'<td{attr} data-col="{c}" data-value="{val}">{shown}</td>'


def sup_table(d):
    r = d.row
    head = (f'<th scope="col">{esc(C.SUP_FIELD_H)}</th>'
            f'<th scope="col" class="num">{esc(C.SUP_VALUE_H)}</th>')
    body = []
    for c in C.SHOWN:
        body.append(f'<tr><th scope="row">{esc(C.LABELS[c])}</th>{value_cell(r, c)}</tr>')
    body.append(f'<tr><th scope="row">{esc(C.SUP_COLS_END)}</th><td data-col="page_ref">{esc(r["page_ref"])}</td></tr>')
    note = f'<p class="note de-fte-note">{esc(C.FTE_NOTE)}</p>'
    if any(is_zero(r[c]) for c in C.SHOWN if c != "title"):
        note += f'<p class="note de-zero-note">{esc(C.ZERO_NOTE)}</p>'
    return (f'<div class="table-wrap de-scroll" tabindex="0" role="region" aria-label="{esc(C.SUP_H2)}"><table class="de-sup">'
            f'<caption class="sr-only">{esc(C.SUP_H2)}</caption><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody>'
            "</table></div>" + note)


def hub_value(d, c):
    shown, cls = display(c, d.row[c])
    attr = f' class="{cls}"' if cls else ""
    return f'<td role="cell"{attr}>{shown}</td>'


def district_page(chrome, d):
    if d.matched:
        meta = C.DISTRICT_META_LEAID.format(leaid=d.leaid, state_id=d.state_id, code=d.code)
    else:
        meta = C.DISTRICT_META_NONE.format(reason=reason_text(d), code=d.code)
    dl = C.DL_LINE.format(json=f'<a href="{d.json_path}">JSON</a>', csv=f'<a href="{CSV_URL}">CSV</a>')
    main = (f'<nav aria-label="Breadcrumb" class="crumbs"><a href="{C.HUB_PATH}">{esc(C.CRUMB_ROOT)}</a> / '
            f'<span aria-current="page">{esc(d.name)}</span></nav><h1>{esc(d.name)}</h1>'
            f'<p class="meta mono">{esc(meta)}</p>' + notices()
            + f'<section aria-labelledby="sup"><h2 id="sup">{esc(C.SUP_H2)}</h2>' + sup_table(d) + attribution_html() + "</section>"
            + f'<section aria-labelledby="dl"><h2 id="dl">{esc(C.DL_H2)}</h2><p>{dl}</p></section>'
            + f'<p><a href="{C.HUB_PATH}">{esc(C.BACK)}</a></p>')
    ds = dataset_ld(f"{d.name}: {C.DATASET_NAME}",
                    {"@type": "DataDownload", "contentUrl": d.json_path, "encodingFormat": "application/json"})
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": C.CRUMB_ROOT, "item": C.SITE + C.HUB_PATH},
        {"@type": "ListItem", "position": 2, "name": d.name, "item": C.SITE + d.path}]}
    return chrome.page(d.path, C.DISTRICT_TITLE.format(name=d.name), C.DISTRICT_DESC.format(name=d.name), main,
                       [ld(ds, "ld-de"), ld(crumbs, "ld-de-crumbs")])


def hub_page(chrome, model):
    c = model.counts()
    rows = "".join(
        f'<tr role="row"><th role="rowheader" scope="row"><a href="{d.path}">{esc(d.name)}</a></th>'
        + (f'<td role="cell" class="mono">{esc(d.leaid)}</td>' if d.matched
           else f'<td role="cell">{esc(C.HUB_NO_LEAID)}</td>')
        + hub_value(d, "de_average_total_salary") + hub_value(d, "de_educators_fte") + "</tr>" for d in model.order)
    heads = []
    for i, h in enumerate(C.HUB_COLS):
        numeric = ' class="num"' if i in C.HUB_NUMERIC_COLS else ""
        heads.append(f'<th role="columnheader" scope="col"{numeric}>{esc(h)}</th>')
    zero = ""
    if any(is_zero(d.row[k]) for d in model.order for k in ("de_average_total_salary", "de_educators_fte")):
        zero = f'<p class="note de-zero-note">{esc(C.ZERO_NOTE)}</p>'
    dl = C.DL_LINE.format(json='<a href="/api/v1/de/">/api/v1/de/</a>', csv=f'<a href="{CSV_URL}">CSV</a>')
    main = (f"<h1>{esc(C.HUB_H1)}</h1><p class=\"sub\">{esc(C.HUB_SUB)}</p>" + notices()
            + f'<p class="note">{esc(C.HUB_COUNTS.format(n=c["districts"], rows=c["rows"], matched=c["matched_districts"], unmatched=c["unmatched_districts"]))}</p>'
            + '<div class="table-wrap de-scroll" tabindex="0" role="region" aria-label="Delaware districts and agencies">'
            '<table class="de-districts" role="table" aria-label="Delaware districts and agencies">'
            f'<thead role="rowgroup"><tr role="row">{"".join(heads)}</tr></thead><tbody role="rowgroup">{rows}</tbody></table></div>'
            + zero
            + attribution_html()
            + f'<section aria-labelledby="dl"><h2 id="dl">{esc(C.DL_H2)}</h2><p>{dl}</p></section>')
    ds = dataset_ld(C.DATASET_NAME, [
        {"@type": "DataDownload", "contentUrl": "/api/v1/de/index.json", "encodingFormat": "application/json"},
        {"@type": "DataDownload", "contentUrl": CSV_URL, "encodingFormat": "text/csv"}])
    return chrome.page(C.HUB_PATH, C.HUB_TITLE, C.HUB_DESC, main, [ld(ds, "ld-de")])


def common(pin):
    return {"measure_type": D.MEASURE, "notice": C.NOTICE, "de_attribution": C.ATTRIBUTION, "license": C.TERMS_URL,
            "dataset_url": C.DATASET_URL, "portal_terms_url": C.TERMS_URL, "source_url": pin["sources"][D.DE]}


def district_json(d, pin):
    doc = {"district": d.name, "de_districtcode": d.code, "nces_leaid": d.leaid, "state_district_id": d.state_id,
           "state": "DE", "page": d.path, "match_basis": d.match_basis, "leaid_na_reason": d.na_reason,
           "rows": [d.row], **common(pin)}
    return dumps(doc)


def api_index_json(model):
    files = [{"district": d.name, "de_districtcode": d.code, "nces_leaid": d.leaid, "page": d.path, "url": d.json_path}
             for d in model.order]
    return dumps({"count": len(files), "files": files, "state": "DE", **common(model.pin)})


def api_file_label(d):
    name = d.json_path.rsplit("/", 1)[-1] if d.matched else "unmatched/" + d.json_path.rsplit("/", 1)[-1]
    return re.sub(r"([/-])", r"\1<wbr>", esc(name))


def api_index_page(chrome, model):
    rows = "".join(f'<tr><td><a href="{d.json_path}">{api_file_label(d)}</a></td>'
                   f'<td>{esc(d.name)}</td><td><a href="{d.path}">{esc(C.API_PAGE_LINK)}</a></td></tr>' for d in model.order)
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in C.API_COLS)
    main = (f"<h1>{esc(C.API_H1)}</h1>" + notices()
            + f'<div class="table-wrap de-scroll" tabindex="0" role="region" aria-label="{esc(C.API_H1)}"><table class="api-files">'
            f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>" + attribution_html())
    return chrome.page("/api/v1/de/", C.API_TITLE, C.API_DESC, main)


def csv_text(rows):
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(D.CSV_FIELDS)
    for r in rows:
        w.writerow([C.ATTRIBUTION if c == "de_attribution" else ("" if r[c] is None else r[c]) for c in D.CSV_FIELDS])
    return buf.getvalue()
