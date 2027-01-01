# Washington data pages (K12-WA-SITE-001)

Published Washington section (state #3): 2025-26 OSPI S-275 superintendent pay and benefits, title only, no person names. Washington went live Dec 31, 2026 at 10:51 PM ET via merge [e657f112cc6dc8cc870617c020ce95b6b163869b](https://github.com/hazeydata/k12comp-web/commit/e657f112cc6dc8cc870617c020ce95b6b163869b) and GitHub Pages deployment 8998826070.

## Inputs

Both inputs stay outside the repository, in a private directory. The build hashes them before parsing and stops if a file is missing, empty, or not the pinned sha256.

| File | sha256 | Source |
|---|---|---|
| `washington_state_school_personnel_-_school_year_2025-2026.xlsx` | `a56cb432b11c66b51106f37c5c77653d1dddd0e88c305473e55547a568b4ad65` | https://ospi.k12.wa.us/sites/default/files/2026-02/washington_state_school_personnel_-_school_year_2025-2026.xlsx |
| `ccd_lea_029_2526_w_0a_050626.zip` | `376539484b400c0c6d72d100766dc7acacc8725f464556062e2920b3a9b6a64c` | https://nces.ed.gov/ccd/data/zip/ccd_lea_029_2526_w_0a_050626.zip |

Pins, `build_date` and `retrieved_at` are in `tools/wa_site/pin.json`. The raw workbook and the OSPI Access database are never committed or uploaded.

## Commands

```
python3 -m tools.wa_site.build --data-dir <dir holding the two pinned files>
python3 -m tools.wa_site.build --data-dir <dir> --check
python3 tools/wa_release_guard.py --data-dir <dir>
```

`--check` writes nothing and exits 1 if a Washington output is missing or stale. The guard exits 0 on PASS, 1 on hits, and 2 if it cannot run. It never deploys.

Tests read the same directory from `K12_WA_DATA_DIR` and fail if that directory is set and an input is missing. If `K12_WA_DATA_DIR` is unset, they download the public pinned inputs into the temp directory and check both sha256 values. They do not skip.

```
K12_WA_DATA_DIR=<dir> python3 -X dev -W error::ResourceWarning -m unittest tests.test_wa_site tests.test_wa_release_guard tests.test_wa_fixtures
```

## Data contract

All three worksheets are read: `Districts A-G`, `Districts H-P`, `Districts Q-Z`. A row is kept only when `Duty Title` is exactly `Superintendent`. The pinned header has 23 columns. A changed or extra header stops the build and names the worksheet and column position.

Published row fields: `school_year`, `district`, `nces_leaid`, `state_district_id`, `title`, `wa_cert_fte`, `wa_clas_fte`, `wa_base_salary`, `wa_total_salary`, `wa_insurance_benefits`, `wa_mandatory_benefits`, `wa_cert_base_salary`, `wa_clas_base_salary`, `match_basis`, `leaid_na_reason`, `source_agency`, `source_url`, `sha256`, `retrieved_at`, `page_ref`. The CSV adds `wa_attribution` on every row.

Dropped at ingest: `Name`, `Last Name`, `First Name`, the unnamed initial column, `cert`, `Sex`, `Hispanic`, `Race`, `Highest Degree`, `Cert Yrs Exp`, the separator column, `Location Code` and `Building Location Name`.

A blank numeric cell is "Not collected" on the page, `null` in JSON and empty in CSV. A published 0 stays 0, and a published $0 stays $0. Each district table containing a published zero has one note below it, taken from `ZERO_NOTE` in `tools/wa_site/copy.py`.

Current build: 277 superintendent rows, 271 districts or agencies. 241 districts (247 rows) match automatically. 28 districts (28 rows) have verified manual matches. 2 districts (2 rows) have no published LEAID.

## Matching

Automatic match uses CCD rows with `ST` = `WA` and `LEAID` starting with `53`. Names are NFKD-folded, lowercased, split on non-alphanumerics, and the words school, district, public, schools, no, and digit-only words are dropped. A match is assigned only when the key is non-empty and exactly one CCD row has it. `match_basis` is `ccd_normalized_name`.

`tools/wa_site/leaid_manual.csv` has exactly the 30 names the automatic rule leaves unmatched. Columns: `district`, `status`, `nces_leaid`, `ccd_lea_name`, `state_district_id`, `evidence_url`, `evidence_read_date`, `evidence_sha256`, `evidence_locator`, `evidence_note`, `reviewer`, `reviewed_at`, `leaid_na_reason`.

Current status: 28 `verified` manual matches publish their LEAIDs with `match_basis` = `manual_reviewed`; 2 remain `unresolved` (`not_in_current_ccd`: Chief Leschi Tribal, Muckleshoot Tribal) and publish NULL LEAIDs. Evidence is the OSPI 2025-26 Final S-275 personnel database, joined from the workbook Location Code to `bldgn` and then `codist`, then `WA-` plus that code to CCD `ST_LEAID`. Weatherman confirmed the 28 matches against official evidence in QG r1, and Lucille 2 decided on Dec 31, 2026 to publish their LEAIDs. Each verified entry records the reviewer and links the additional OSPI source in `evidence_note`. If a future entry is `pending`, it publishes a NULL LEAID with `leaid_na_reason` = `pending_review`.

## Outputs

- `/wa/` hub, one link per district or agency. At widths up to 640 px, each district is a labelled card with the district link first; explicit ARIA roles retain the table structure. Unmatched districts show "No federal ID" in the NCES LEAID column and their match reason only in the Match column.
- `/wa/wa.css`, the Washington-only stylesheet, linked after `/style.css` by the hub, every Washington district page and `/api/v1/wa/`. District `table.wa-sup` tables list each field as a labelled row and each superintendent record as a column. The title appears once above the table; districts with two records label their columns "OSPI record A" and "OSPI record B". Its `.table-wrap.wa-scroll` wrappers scroll horizontally when needed, and `.wa-money` keeps money amounts on one line. Numeric column headers and values are right-aligned. The shared `/style.css` is unchanged.
- Matched district page `/wa/<slug>-<leaid>/` and JSON `/api/v1/wa/<leaid>.json`.
- Unmatched district page `/wa/<slug>-unmatched/` and JSON `/api/v1/wa/unmatched/<slug>.json`.
- `/api/v1/wa/index.json` and `/api/v1/wa/index.html`.
- `/data/wa/wa-superintendent-2025-26.csv`, 277 rows.
- Shared additions only in `index.html`, `terms/index.html`, `llms.txt` and `sitemap.xml`. The sitemap keeps the previous 1,581 URLs and adds `/wa/` plus 271 district pages (1,853). The llms.txt NJ "Partial FTE" line stays last.

On the Washington hub, district pages and API index, the coverage notice stays above the data and the attribution appears directly below the data table. Every Washington HTML page, JSON file, CSV row, the Washington `/terms/` section and the Washington `llms.txt` block carry the OSPI CC BY 4.0 attribution line from the spec. Writing desk copy is set in tools/wa_site/copy.py.

## Guards

`tools/wa_release_guard.py` allows only the Washington paths named in the spec, including `wa/wa.css`, which the build writes. It compares the tree with a fresh build, checks the base commit `a82910e2` outside the Washington additions, scans superintendent name variants, and requires the attribution line. It allows external hosts already used by published files at the base commit, plus the official ospi.k12.wa.us source URL used for CC BY 4.0 attribution (https://ospi.k12.wa.us/sites/default/files/2026-02/washington_state_school_personnel_-_school_year_2025-2026.xlsx) and the exact OSPI homepage URL https://ospi.k12.wa.us. No other OSPI URL is allowed. Any other new external host fails.

`tools/il_release_guard.py` now allows those same Washington paths and strips the Washington shared-file additions before comparing the four shared files with its Illinois base. It also removes the exact Washington steps from .github/workflows/release-build.yml before comparing that workflow with the Illinois base. Any other change to that workflow fails. Other workflows are not exempted. NJ and IL byte checks otherwise stay in force.

## CI and release artifact

The existing .github/workflows/ci.yml is unchanged. Its test suite runs the Washington tests, including the Washington release guard on the tree and the build --check. If K12_WA_DATA_DIR is unset, the Washington tests download the same public pinned inputs into the temp directory and check both sha256 values. They do not skip.

The manual .github/workflows/release-build.yml still runs the existing release guard and builds the history artifact. It also downloads the two public pinned Washington inputs outside the repository, checks both sha256 values, and runs tools/wa_release_guard.py on the checked-out tree before changing that artifact. python3 -m tools.wa_site.release --site <artifact> then copies the committed Washington files into the artifact and inserts only the Washington sections and sitemap URLs into its four shared files. Existing NJ and IL content in the artifact is preserved; this artifact started as the NJ history build and does not contain Illinois. Neither workflow deploys. Pages publishes the committed tree, which includes Illinois and Washington.

## Publication

Washington went live Dec 31, 2026 at 10:51 PM ET via merge `e657f112cc6dc8cc870617c020ce95b6b163869b` ([k12comp-web#17](https://github.com/hazeydata/k12comp-web/pull/17)) and GitHub Pages deployment 8998826070, which completed at 10:52 PM ET.

## Wording

All visible Washington wording, including field labels, record headings and the reasons shown for missing LEAIDs (`NA_REASON_LABELS`), comes from `tools/wa_site/copy.py`. Rebuild after changing it.

## Delaware additions (K12-DE-SITE-001)

The Washington guard allows the exact Delaware paths listed in docs/de-site.md and removes the Delaware additions from the four shared files before comparing them with its base. It also reverses only the exact approved zero-value sentence in the "Shown as published" paragraph of `terms/index.html`, as described in docs/de-site.md. Every other Washington check is unchanged.
