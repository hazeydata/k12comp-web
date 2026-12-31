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
CSV_URL = "/data/wa/wa-superintendent-2025-26.csv"
STYLE_LINK = '<link rel="stylesheet" href="/style.css">'
def css_mobile():
    labels = "".join(
        f'.wa-scroll>table.wa-districts tbody td:nth-of-type({i})::before{{content:"{c}"}}'
        for i, c in enumerate(C.HUB_COLS[1:], 1))
    t = ".wa-scroll>table.wa-districts"
    return ("@media (max-width:640px){"
            ".wa-scroll:has(>table.wa-districts){max-height:none;overflow:visible;border:0;border-radius:0}"
            f"{t},{t} tbody,{t} tr,{t} th,{t} td{{display:block;width:auto;box-sizing:border-box}}"
            f"{t} thead{{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}}"
            f"{t} tbody tr{{border:1px solid var(--line);border-radius:16px;margin:0 0 12px;padding:12px 16px}}"
            f"{t} th,{t} td,{t} td.num{{display:block;border:0;padding:0;text-align:left}}"
            f"{t} td{{padding-top:6px}}"
            f"{t} th a{{font-size:18px}}"
            f"{t} td::before{{color:var(--muted);font-family:var(--mono);font-size:12px;text-transform:uppercase;display:block}}"
            + labels + "}")


WA_CSS = """/* K12-WA-SITE-001: Washington-only stylesheet, written by tools/wa_site/build.py. */
.table-wrap.wa-scroll{box-sizing:border-box;max-width:100%;overflow-x:auto;overflow-y:auto;-webkit-overflow-scrolling:touch}
.wa-scroll>table{width:100%}
.wa-scroll>table.wa-sup{width:100%;table-layout:fixed}
.wa-scroll table.wa-sup th[scope="row"]{width:40%;text-align:left;font-weight:600}
.wa-scroll table.wa-sup thead th,.wa-scroll table.wa-sup td{text-align:right}
.wa-scroll th.num,.wa-scroll table.wa-districts td.num{text-align:right}
.wa-scroll>table th,.wa-scroll>table td{overflow-wrap:normal;word-break:normal;hyphens:manual}
.wa-scroll table.wa-sup td.wa-money{white-space:nowrap;overflow-wrap:normal;word-break:normal}
.wa-scroll table.wa-sup td.num{white-space:nowrap}
p.meta.mono .wa-nowrap{white-space:nowrap}
.wa-scroll table.wa-districts th.num{font-family:inherit}
.wa-scroll table.wa-sup thead th{font-family:inherit}
.wa-scroll table.wa-sup thead th:first-child{text-align:left}
@media (max-width:640px){.wa-scroll>table th,.wa-scroll>table td{padding:10px 8px}}
@media (max-width:640px){.table-wrap.wa-scroll{overflow-x:auto;overflow-y:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:16px}}
""" + css_mobile()


def attribution_html():
    t = esc(C.ATTRIBUTION)
    t = t.replace("Creative Commons Attribution License (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/)",
                  f'<a href="{C.CC_URL}">Creative Commons Attribution License (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/)</a>', 1)
    t = t.replace(f"({C.OSPI_URL})", f'(<a href="{C.OSPI_URL}">{C.OSPI_URL}</a>)', 1)
    return f'<p class="note wa-attribution">{t}</p>'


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
        self.head = head.replace(STYLE_LINK, STYLE_LINK + '<link rel="stylesheet" href="/wa/wa.css">', 1)
        self.body = nj[nj.index("</head>") + len("</head>"):nj.index('<main id="main">')]
        foot = nj[nj.index('<footer class="site-footer">'):]
        if foot.count(NJ_LICENCE_P) != 1:
            raise D.BuildError("/nj/ footer licence paragraph not found")
        self.foot = foot.replace(NJ_LICENCE_P, attribution_html(), 1)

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


def plain(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(v)
    return str(v)


def group(s):
    neg = s.startswith("-")
    s = s[1:] if neg else s
    whole, _, frac = s.partition(".")
    parts = []
    while len(whole) > 3:
        whole, parts = whole[:-3], [whole[-3:]] + parts
    return ("-" if neg else "") + ",".join([whole] + parts) + ("." + frac if frac else "")


def display(field, v):
    if v is None:
        return esc(C.NOT_COLLECTED), "na"
    s = plain(v)
    if field == "title":
        return esc(s), ""
    shown = group(s)
    if field in C.MONEY:
        shown = "$" + shown
    return shown, "num"


def basis_text(d):
    if d.match_basis in C.MATCH_LABELS:
        return C.MATCH_LABELS[d.match_basis]
    return reason_text(d)


def reason_text(d):
    return C.NA_REASON_LABELS.get(d.na_reason, C.NO_FEDERAL_ID)


def credit_html(text):
    before, found, after = text.partition(C.CREDIT_PLAIN)
    if not found:
        raise D.BuildError("Washington copy is missing the OSPI credit")
    return esc(before) + f'<a href="{esc(C.OSPI_HOME_URL)}">{esc(C.CREDIT_TEXT)}</a>' + esc(after)


def nowrap(m):
    return '<span class="wa-nowrap">' + m.group(0) + "</span>"


def notices():
    return f'<p class="disclaimer wa-coverage">{credit_html(C.COVERAGE_NOTICE)}</p>'


def dataset_ld(name, dist):
    return {"@context": "https://schema.org", "@type": "Dataset", "name": name, "description": C.ATTRIBUTION,
            "creator": {"@type": "Organization", "name": "K12 Comp (hazeydata)"}, "license": C.CC_URL,
            "isBasedOn": [C.OSPI_URL, C.CCD_URL], "temporalCoverage": "2025-26", "creditText": C.ATTRIBUTION,
            "distribution": dist}


def record_letter(i):
    letters = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return letters


def sup_table(d):
    multi = len(d.rows) > 1
    titles = list(dict.fromkeys(plain(r["title"]) for r in d.rows))
    intro = f'<p class="wa-title">{esc(C.SUP_TITLE_LINE.format(title=", ".join(titles)))}</p>'
    if multi:
        intro += f'<p class="note wa-multi-note">{esc(C.SUP_MULTI_NOTE)}</p>'
    head = f'<th scope="col">{esc(C.SUP_FIELD_H)}</th>'
    for i, r in enumerate(d.rows):
        label = C.SUP_MULTI_H.format(letter=record_letter(i)) if multi else C.SUP_SINGLE_H
        head += f'<th scope="col" class="num">{esc(label)}</th>'

    def cell(r, c):
        if c == "page_ref":
            return f'<td data-col="page_ref" data-row="{esc(r["page_ref"])}">{esc(r["page_ref"])}</td>'
        shown, cls = display(c, r[c])
        if c in C.MONEY and r[c] is not None:
            cls += " wa-money"
        attr = f' class="{cls}"' if cls else ""
        return f'<td{attr} data-col="{c}" data-row="{esc(r["page_ref"])}" data-value="{esc(plain(r[c]))}">{shown}</td>'

    body = []
    for c in (*[f for f in C.SHOWN if f != "title"], "page_ref"):
        label = C.SUP_COLS_END if c == "page_ref" else C.LABELS[c]
        tip = f' title="{esc(C.LABEL_TIPS[c])}"' if c in C.LABEL_TIPS else ""
        cells = "".join(cell(r, c) for r in d.rows)
        body.append(f'<tr><th scope="row"{tip}>{esc(label)}</th>{cells}</tr>')
    has_zero = any(row[c] == 0 for row in d.rows for c in C.SHOWN if c != "title")
    note = f'<p class="note wa-fte-note">{esc(C.FTE_NOTE)}</p>'
    if has_zero:
        note += f'<p class="note wa-zero-note">{esc(C.ZERO_NOTE)}</p>'
    return (intro + f'<div class="table-wrap wa-scroll" tabindex="0" role="region" aria-label="{esc(C.SUP_H2)}"><table class="wa-sup">'
            f'<caption class="sr-only">{esc(C.SUP_H2)}</caption><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody>'
            "</table></div>" + note)


def district_page(chrome, d):
    if d.matched:
        meta = C.DISTRICT_META_LEAID.format(leaid=d.leaid, state_id=d.state_id, basis=basis_text(d))
    else:
        meta = C.DISTRICT_META_NONE.format(reason=reason_text(d))
    dl = C.DL_LINE.format(json=f'<a href="{d.json_path}">JSON</a>', csv=f'<a href="{CSV_URL}">CSV</a>')
    main = (f'<nav aria-label="Breadcrumb" class="crumbs"><a href="{C.HUB_PATH}">{esc(C.CRUMB_ROOT)}</a> / '
            f'<span aria-current="page">{esc(d.name)}</span></nav><h1>{esc(d.name)}</h1>'
            f'<p class="meta mono">{re.sub(r"WA-[0-9]+", nowrap, esc(meta))}</p>' + notices()
            + f'<section aria-labelledby="sup"><h2 id="sup">{esc(C.SUP_H2)}</h2>' + sup_table(d) + attribution_html() + "</section>"
            + f'<section aria-labelledby="dl"><h2 id="dl">{esc(C.DL_H2)}</h2><p>{dl}</p></section>'
            + f'<p><a href="{C.HUB_PATH}">{esc(C.BACK)}</a></p>')
    ds = dataset_ld(f"{d.name}: {C.DATASET_NAME}",
                    {"@type": "DataDownload", "contentUrl": d.json_path, "encodingFormat": "application/json"})
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": C.CRUMB_ROOT, "item": C.SITE + C.HUB_PATH},
        {"@type": "ListItem", "position": 2, "name": d.name, "item": C.SITE + d.path}]}
    return chrome.page(d.path, C.DISTRICT_TITLE.format(name=d.name), C.DISTRICT_DESC.format(name=d.name), main,
                       [ld(ds, "ld-wa"), ld(crumbs, "ld-wa-crumbs")])


def hub_page(chrome, model):
    c = model.counts()
    matched = c["districts"] - c["unmatched_districts"]
    rows = "".join(
        f'<tr role="row"><th role="rowheader" scope="row"><a href="{d.path}">{esc(d.name)}</a></th>'
        + (f'<td role="cell" class="mono">{esc(d.leaid)}</td>' if d.matched
           else f'<td role="cell">{esc(C.HUB_NO_LEAID)}</td>')
        + f'<td role="cell" class="num">{len(d.rows)}</td><td role="cell">{esc(basis_text(d))}</td></tr>' for d in model.order)
    heads = []
    for i, h in enumerate(C.HUB_COLS):
        numeric = ' class="num"' if i in C.HUB_NUMERIC_COLS else ""
        heads.append(f'<th role="columnheader" scope="col"{numeric}>{esc(h)}</th>')
    head = "".join(heads)
    dl = C.DL_LINE.format(json='<a href="/api/v1/wa/">/api/v1/wa/</a>', csv=f'<a href="{CSV_URL}">CSV</a>')
    main = (f"<h1>{esc(C.HUB_H1)}</h1><p class=\"sub\">{esc(C.HUB_SUB)}</p>" + notices()
            + f'<p class="note">{esc(C.HUB_COUNTS.format(n=c["districts"], rows=c["rows"], matched=matched, unmatched=c["unmatched_districts"]))}</p>'
            + f'<div class="table-wrap wa-scroll" tabindex="0" role="region" aria-label="Washington districts and agencies"><table class="wa-districts" role="table" aria-label="Washington districts and agencies">'
            f'<thead role="rowgroup"><tr role="row">{head}</tr></thead><tbody role="rowgroup">{rows}</tbody></table></div>' + attribution_html()
            + f'<section aria-labelledby="dl"><h2 id="dl">{esc(C.DL_H2)}</h2><p>{dl}</p></section>')
    ds = dataset_ld(C.DATASET_NAME, [
        {"@type": "DataDownload", "contentUrl": "/api/v1/wa/index.json", "encodingFormat": "application/json"},
        {"@type": "DataDownload", "contentUrl": CSV_URL, "encodingFormat": "text/csv"}])
    return chrome.page(C.HUB_PATH, C.HUB_TITLE, C.HUB_DESC, main, [ld(ds, "ld-wa")])


def licence_fields():
    return {"wa_attribution": C.ATTRIBUTION, "license": C.CC_URL, "source_url": C.OSPI_URL}


def district_json(d, pin):
    doc = {"district": d.name, "nces_leaid": d.leaid, "state_district_id": d.state_id, "state": "WA", "page": d.path,
           "match_basis": d.match_basis, "leaid_na_reason": d.na_reason, "rows": list(d.rows),
           "coverage_notice": C.COVERAGE_NOTICE, **licence_fields()}
    return dumps(doc)


def api_index_json(model):
    files = [{"district": d.name, "nces_leaid": d.leaid, "page": d.path, "url": d.json_path} for d in model.order]
    return dumps({"count": len(files), "files": files, "state": "WA", "coverage_notice": C.COVERAGE_NOTICE, **licence_fields()})


def api_file_label(d):
    name = d.json_path.rsplit("/", 1)[-1] if d.matched else "unmatched/" + d.slug + ".json"
    return re.sub(r"([/-])", r"\1<wbr>", esc(name))


def api_index_page(chrome, model):
    rows = "".join(f'<tr><td><a href="{d.json_path}">{api_file_label(d)}</a></td>'
                   f'<td>{esc(d.name)}</td><td><a href="{d.path}">{esc(C.API_PAGE_LINK)}</a></td></tr>' for d in model.order)
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in C.API_COLS)
    main = (f"<h1>{esc(C.API_H1)}</h1>" + notices()
            + f'<div class="table-wrap wa-scroll" tabindex="0" role="region" aria-label="{esc(C.API_H1)}"><table class="api-files">'
            f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>" + attribution_html())
    return chrome.page("/api/v1/wa/", C.API_TITLE, C.API_DESC, main)


def csv_text(rows):
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(D.CSV_FIELDS)
    for r in rows:
        w.writerow([C.ATTRIBUTION if c == "wa_attribution" else plain(r[c]) for c in D.CSV_FIELDS])
    return buf.getvalue()
