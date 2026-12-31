# Washington data pages (K12-WA-SITE-001)

Staged Washington section (state #3): 2025-26 OSPI S-275 superintendent pay and benefits, title only, no person names. Build and stage only. Nothing here merges or deploys.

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

A blank numeric cell is "Not collected" on the page, `null` in JSON and empty in CSV. A published 0 stays 0. The staged zero wording is a flagged writing-desk slot.

Current build: 277 superintendent rows, 271 districts or agencies. 241 districts (247 rows) match automatically. 30 districts (30 rows) have no published LEAID.

## Matching

Automatic match uses CCD rows with `ST` = `WA` and `LEAID` starting with `53`. Names are NFKD-folded, lowercased, split on non-alphanumerics, and the words school, district, public, schools, no, and digit-only words are dropped. A match is assigned only when the key is non-empty and exactly one CCD row has it. `match_basis` is `ccd_normalized_name`.

`tools/wa_site/leaid_manual.csv` has exactly the 30 names the automatic rule leaves unmatched. Columns: `district`, `status`, `nces_leaid`, `ccd_lea_name`, `state_district_id`, `evidence_url`, `evidence_read_date`, `evidence_sha256`, `evidence_locator`, `evidence_note`, `reviewer`, `reviewed_at`, `leaid_na_reason`.

Staged status: 28 `pending` proposals and 2 `unresolved` (`not_in_current_ccd`: Chief Leschi Tribal, Muckleshoot Tribal). A pending entry publishes a NULL LEAID with `leaid_na_reason` = `pending_review`. The proposed county-district code is recorded only in `evidence_note`. Evidence is the OSPI 2025-26 Final S-275 personnel database, joined from the workbook Location Code to `bldgn` and then `codist`, then `WA-` plus that code to CCD `ST_LEAID`. A separate reviewer has not yet marked any proposal `verified`. Before Weatherman SHIP, every entry must be `verified` or `unresolved`.

## Outputs

- `/wa/` hub, one link per district or agency.
- Matched district page `/wa/<slug>-<leaid>/` and JSON `/api/v1/wa/<leaid>.json`.
- Unmatched district page `/wa/<slug>-unmatched/` and JSON `/api/v1/wa/unmatched/<slug>.json`.
- `/api/v1/wa/index.json` and `/api/v1/wa/index.html`.
- `/data/wa/wa-superintendent-2025-26.csv`, 277 rows.
- Shared additions only in `index.html`, `terms/index.html`, `llms.txt` and `sitemap.xml`. The sitemap keeps the previous 1,581 URLs and adds `/wa/` plus 271 district pages (1,853). The llms.txt NJ "Partial FTE" line stays last.

Every Washington HTML page, JSON file, CSV row, the Washington `/terms/` section and the Washington `llms.txt` block carry the OSPI CC BY 4.0 attribution line from the spec. Copy slots are marked `[Copy slot: writing desk]`.

## Guards

`tools/wa_release_guard.py` allows only the Washington paths named in the spec, plus optional `wa/wa.css`. It compares the tree with a fresh build, checks the base commit `a82910e2` outside the Washington additions, scans superintendent name variants, and requires the attribution line.

`tools/il_release_guard.py` now allows those same Washington paths and strips the Washington shared-file additions before comparing the four shared files with its Illinois base. NJ and IL byte checks otherwise stay in force.

## CI and release artifact

`.github/workflows/ci.yml` and `.github/workflows/release-build.yml` are unchanged, so the Illinois base-file check still sees those files as they were. `.github/workflows/wa-site.yml` downloads the two public pinned inputs into the runner temp directory, checks both sha256 values, runs the Washington `--check` and guard on the checked-out tree, and uploads that tree, which includes the committed Washington files. If `K12_WA_DATA_DIR` is unset, the Washington tests download the same public pinned files into the temp directory and hash-check them. They do not skip. The existing release build still uploads the history artifact, unchanged. Pages publishes the committed tree, which includes the Washington files. The new workflow does not deploy.

## Not done here

Writing and dataviz sign-off (AC 22), publication approval (AC 23), and separate review of the 28 pending manual matches. The PR stays unmerged.
