# Illinois data pages (K12-IL-SITE-001)

Illinois (M5, state #2) pages, JSON API and CSV downloads, built from the two ISBE-derived files K12 Comp already holds. Spec:
`k12-il-site-001.md` (sha256 `64ddac68202d486c53fa11fec292dd878e95bbdc534425567832649767835c41`, AC 1-22); locked decisions 1-11 in
the cycle `2026-12-22-k12-il-site`. Build and stage only: nothing here deploys, and live publish waits for AC 16-18 (narrative review,
quality-gate SHIP, Fred's own-words release approval).

## Where it lives (OQ-10, confirmed)

A post-build tool in this repo, like the NJ history build:

| File | Role |
| --- | --- |
| `tools/il_site/pin.json` | Pinned inputs: `hazeydata/k12comp` @ `42bfc2c3715734533b330ae3f43e2ff2f4fd1d18`, both file sha256, `build_date` (sitemap lastmod) |
| `tools/il_site/data.py` | Reads and sha-checks the two inputs, parses them against the pinned headers, builds the district model. Drops the four name columns. |
| `tools/il_site/copy.py` | Every visible IL string (draft copy, flagged slots: `docs/il-site-copy.md`) |
| `tools/il_site/render.py` | HTML pages, per-district JSON, API index, CSVs |
| `tools/il_site/build.py` | CLI; writes the IL tree and the four shared-file additions; `--check` |
| `tools/il_release_guard.py` | Fail-closed publish guard and leak check (AC 19) |
| `tools/nj_history_release_guard.py` | One change: the two IL statewide CSVs may exceed 1 MB (cap 50 MB), like the NJ statewide CSV |
| `tests/test_il_site.py`, `tests/test_il_release_guard.py`, `tests/il_site_helpers.py` | AC 1-15 and AC 19 |

## Pinned inputs (AC 1)

| Path at `42bfc2c3` | Rows | sha256 |
| --- | --- | --- |
| `data/il-superintendent_contract.csv` | 11,385 | `f2a6a0a227dd1e8305809ee7bbcd10338f6661bea2933059bce50fc73be489d4` |
| `data/il-teacher_salary_study.csv` | 8,939 | `a41b8bd3ada09a128624fe18b74c936a7d3f5b43a9b332f1a72f093b10550a58` |

Both are read either from a directory (`--data-dir`, the file name or `data/<file name>` inside it) or with
`git show <pinned commit>:<path>` from a k12comp clone (`--k12comp-repo`). The bytes are hashed and compared with `pin.json` before
anything is parsed; a 1-byte difference stops the build with exit 2 and nothing written. The header of each file must equal the pinned
header. No other k12comp file is read; a path under a `raw/` directory is refused.

## Build

```
python3 -m tools.il_site.build --data-dir .il-inputs
python3 -m tools.il_site.build --k12comp-repo <k12comp-clone>
python3 -m tools.il_site.build --k12comp-repo <k12comp-clone> --check   # exit 1 if anything is stale
```

Output, all deterministic (a second run changes no byte):

- `il/index.html`: hub listing all 969 districts (one row per NCES LEAID; superintendent and TSS year ranges, or "Not collected").
- `il/il.css`: the IL-only stylesheet (dataviz AC 16 edits 1-4), generated from `tools/il_site/render.py` (`il_css()`, labels from
  `copy.py`). Linked after `/style.css` from `/il/` and every district page (not from `/api/v1/il/`, whose `.api-files` table is styled
  by `style.css`). `style.css` is never changed (AC 11). `--check` compares it like every other IL output, and stale removal keeps it
  because the build produces it. See `docs/il-site-layout-notes.md`.
- `il/<slug>-<leaid>/index.html`: 969 district pages (859 in both files, 21 superintendent-only, 89 TSS-only). Slug = the display
  name, ASCII-folded, lowercased, runs of anything but `a-z0-9` as `-`.
- `api/v1/il/<leaid>.json` (969), `api/v1/il/index.json`, `api/v1/il/index.html`: same structure as `/api/v1/nj/`.
- `data/il/il-superintendent-contract.csv` (11,385 rows), `data/il/il-teacher-salary-study.csv` (8,939 rows): every source column
  verbatim except `person_name`, `il_first_name`, `il_middle_name`, `il_last_name`, plus `il_terms_notice` on every row. RFC 4180
  (CRLF, minimal quoting). No raw ISBE workbook is published.
- Shared files, additions only, each stripped and re-inserted on every run:
  - `index.html`: an "Illinois" section linking `/il/`, before "How it works".
  - `terms/index.html`: an "Illinois data" section (`#illinois-data`) after "Use of the data". The NJ CC BY 4.0 paragraph is unchanged.
  - `llms.txt`: an Illinois block at the **top** of the file, ending with `(End of Illinois section.)`. Not appended at the end:
    `tools/nj_fte_marks.py` keeps its NJ "Partial FTE" line as the file's last line, so an appended block would make
    `nj_fte_marks.py --check` stale and its `--write` would duplicate the line.
  - `sitemap.xml`: `/il/` and the 969 district URLs (lastmod `build_date`), placed in `tools/nj_indexing.py`'s order (by file path,
    `/nj/history/` last) so `nj_indexing.py --check` stays clean. All 611 existing entries are kept byte for byte, in order: 1,581 URLs.
  Nothing under `nj/`, `api/v1/nj/` or `data/nj/` is written. The IL pages reuse `/nj/`'s head tags, header and footer links (read
  from the committed `/nj/index.html`) and replace only the footer's licence paragraph.

### Locked decisions as built

| Decision | As built |
| --- | --- |
| OQ-3 key | NCES LEAID, 969 pages. The 3 LEAIDs with two RCDT prefixes (`1743965`, `1700039`, `1701439`) list both codes with their year ranges in "ISBE district codes" (page and JSON `isbe_district_codes`). Every page has that table. |
| OQ-4 names | Title only. The name columns never leave `data.py`; JSON rows use the spec's superintendent allowlist. |
| OQ-5 blank vs 0 | Blank renders "Not collected" (`class="na"`) and is `null` in JSON; the CSV keeps the empty source string. A published 0 renders 0 (`$0` for money) plus "(0 as published)". |
| OQ-7 counties | No county hubs; the build stops if an IL row ever has `fips_county`. |
| OQ-8 downloads | As above. |
| OQ-9 display name | The `district` string of the district's latest school year in either file, unchanged. Tie-break when both files have that year: the Teacher Salary Study row wins (it has one row per district-year); within the superintendent file, the first row of that year in file order. |
| OQ-11 longevity | Code as published, with "(Y)" / "(N)" beside it and a note stating ISBE's key (Y = 1, N = 2). |
| AC 6 | Every superintendent row is its own table row (newest year first, then file order); 255 district-years have 2-4 rows. |
| AC 7 | `il_fte` below 1 (2,356 rows) gets the NJ badge text: `Part-time · {fte} FTE`, or `Reported as {fte} FTE` at 0 / 0.0 (constants equal `tools/nj_fte_marks.py`, pinned by a test). Salaries are never scaled. |
| AC 8 | No totals, averages, changes or filled values. The only computed numbers are counts (districts, years) and year ranges. |

Display: money columns add `$` and thousands separators; other numbers add thousands separators; the decimal part is kept as
published (`91148.2` shows as `$91,148.2`). A number with a leading zero (ISBE publishes `03` personal leave days once) is shown
exactly as published, so removing `$` and commas always gives the source string back. JSON and CSV keep the exact source string. Every value cell carries `data-col` (source
column) and `data-row` (0-based source row index); the tests use these to compare every cell with its source.

## Licence (AC 10, 15)

IL data is not relicensed (RULINGS 2026-10-19; k12comp `LICENSE` item 3). Every IL page (body and footer), JSON file (`terms_notice`,
`license`, `source_citation`, `self_report_note`), CSV row (`il_terms_notice`), the `/terms/` IL section and the llms.txt IL block state
the ISBE notice: derived from ISBE data, source ISBE (DSA data), subject to ISBE's non-commercial terms, districts self-report and ISBE
provides the data as is. IL JSON-LD `license` points to `https://k12comp.com/terms/#illinois-data`. No IL output contains "CC BY" or a
Creative Commons licence URL.

## Release guard (AC 19)

K12-WA-SITE-001: this guard also allows the exact Washington published paths and strips the Washington additions from `index.html`, `terms/index.html`, `llms.txt` and `sitemap.xml` before comparing those shared files with the Illinois base. In a full checkout it also removes only the exact Washington steps from .github/workflows/release-build.yml and compares the rest with the Illinois base. Other Illinois checks are unchanged.

```
python3 tools/il_release_guard.py --data-dir .il-inputs
python3 tools/il_release_guard.py --k12comp-repo <k12comp-clone>
```

Exit 0 = every check ran with 0 hits; 1 = hits; 2 = a check could not run (missing input, hash mismatch, no base commit), which is a
failure too. It never deploys. Checks: pinned hashes; the tree equals a fresh build (including `il/il.css`); explicit IL path
allowlist (`il/` pages, `il/il.css` by name, `api/v1/il/`, `data/il/`) and no other new published path; no `raw/` path or spreadsheet anywhere; every base-commit (`91e6dc35`) file present and
byte-identical, the four shared files once the IL additions are stripped; IL JSON key allowlist; CSV headers, per-row notice and
verbatim cells; 0 superintendent name variants (full name, first last, first middle last, last first, last first middle) in any IL
file, file path or shared file; 0 name-column identifiers in published files; every word on an IL page or in IL JSON is a word of the
published source values or the build's copy (so a made-up planted name fails too); ISBE notice present and 0 CC BY claims.
`il/il.css` carries no notice (it is a stylesheet) but is scanned like the pages for names, name-column identifiers, unknown words and
CC BY.

The original `k12comp-site` leak check (`k12site/publish/leakcheck.py`) allowlists NJ paths only and is not used by this repo's publish
path (GitHub Pages from `main`). If it is ever run on this tree, it needs the IL paths added the same way; that is outside this repo.

## Tests

```
QRUN_OWNER=implement <qrun> pytest tests/test_il_site.py tests/test_il_release_guard.py
```

Inputs come from `$K12_IL_DATA_DIR`, else `.il-inputs/`, else `$K12_DATA_REPO` (its `data/` files, sha-checked, or `git show` at the
pin). The tests do not skip when no input is found. Existing tests that pinned whole-site counts or diffs against an older base now
allow exactly this ticket's additions (see the `K12-IL-SITE-001` comments in `tests/`); every NJ assertion is unchanged.

## Not done here

Narrative review (AC 16), quality-gate SHIP (AC 17), Fred's release approval (AC 18), the ISBE workbook spot-check (OQ-6), the PR and
the cycle record. $0 spent (AC 20): the build and tests ran in this worktree, reading the shared k12comp cache clone with git only.

## Delaware additions (K12-DE-SITE-001)

The Illinois guard allows the exact Delaware paths listed in docs/de-site.md, removes the Delaware additions from the four shared files before comparing them with its base, and allows only the exact Delaware steps added to .github/workflows/release-build.yml. It also reverses only the exact approved zero-value sentence in the "Shown as published" paragraph of `terms/index.html`, as described in docs/de-site.md. Every other Illinois check is unchanged.
