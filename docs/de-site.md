# Delaware data pages (K12-DE-SITE-001)

Staged Delaware section (state #4): 2024-25 Delaware Department of Education average salaries for educators classified as Superintendent, district level, title only, no person names. Staged on a draft PR only; not published.

Every Delaware salary is an average. It is not an individual salary or contract. Only schoolyear 2025 (2024-25) is staged; earlier years are a later history ticket.

## Inputs

Both inputs stay outside the repository, in a private directory. The build hashes them before parsing and stops if a file is missing, empty, or not the pinned sha256.

| File | sha256 | Source |
|---|---|---|
| `de-superintendent-2025.json` | `7ca6206152038578dc2ac78943fb7c189d5823332e1eb2595070c47de5f9c41b` | the pinned DDOE [CUR] query on dataset rv4m-vy79 |
| `ccd_lea_029_2526_w_0a_050626.zip` | `376539484b400c0c6d72d100766dc7acacc8725f464556062e2920b3a9b6a64c` | https://nces.ed.gov/ccd/data/zip/ccd_lea_029_2526_w_0a_050626.zip |

Pins, `build_date` and `retrieved_at` are in `tools/de_site/pin.json`. The inputs are never committed or uploaded as artifacts.

The release workflow and the CI and local tests download inputs through `tools.de_site.data.download`. Before downloading either input, it reads the live dataset metadata at https://data.delaware.gov/api/views/rv4m-vy79.json and calls `check_metadata`. It downloads nothing if the metadata cannot be read or is invalid, or if the field names, field types or the `PUBLIC_DOMAIN` license differ. It then checks both input files against their pinned hashes before saving either one.

## Commands

```
python3 -m tools.de_site.build --data-dir <dir holding the two pinned files>
python3 -m tools.de_site.build --data-dir <dir> --check
python3 tools/de_release_guard.py --data-dir <dir>
python3 -m tools.de_site.data --download <dir>
```

`--data-dir` defaults to `K12_DE_DATA_DIR`. `--check` writes nothing and exits 1 if a Delaware output is missing or stale. The guard exits 0 on PASS, 1 on hits, and 2 if it cannot run. It never deploys.

Tests read `K12_DE_DATA_DIR`. If it is unset, they download the public pinned inputs into a private temp directory through `tools.de_site.data.download`. That directory is removed when the test process exits. Each Delaware test gets its own temporary copy of the inputs, which is removed after that test. Local builds and guards reading a supplied directory do not download anything.

## Data contract

The only DDOE input is the pinned query. It keeps rows where `schoolyear` = 2025, `job_classification` = `Superintendent`, `districtcode` != 0, `schoolcode` = 0, `subgroup` = `All Educators` and `experience` = `ALL`, and it requests only these fields: schoolyear, districtcode, district, schoolcode, organization, staff_type, staff_category, job_classification, subgroup, experience, educators_fte, average_total_salary, average_state_salary, average_local_salary, average_federal_salary.

The build reapplies the same filters locally. A response with 50,000 rows is treated as truncated and fails. A row with a field outside the projection fails, including demographic, age and person-name fields. A duplicate (`schoolyear`, `districtcode`) fails. A non-numeric, NaN, infinite or negative FTE or salary fails with an error naming the district code and field.

Published row fields: `school_year` (2024-25), `source_schoolyear`, `state`, `district`, `de_districtcode`, `nces_leaid`, `state_district_id`, `title`, `measure_type` (`average_salary`), `de_educators_fte`, `de_average_total_salary`, `de_average_state_salary`, `de_average_local_salary`, `de_average_federal_salary`, `match_basis`, `leaid_na_reason`, `source_agency`, `source_url`, `sha256`, `retrieved_at`, `page_ref`. The CSV adds `de_attribution` on every row.

FTE and salary values stay decimal strings exactly as returned. Socrata omits missing fields; a missing field, null or empty string is "Not reported" on the page, `null` in JSON and empty in CSV. A published 0 stays 0. HTML money is rounded half up to cents for display only.

Current build: 22 rows, 22 districts or agencies, 22 matched to CCD. All 22 rows lack `average_federal_salary`; 4 lack `average_local_salary` (codes 70, 77, 85, 9606).

## Matching

CCD rows with `ST` = `DE` and `LEAID` starting with `10` are joined on `ST_LEAID` = `DE-` + `districtcode`, exact strings. One match with the same `LEA_NAME` gives `match_basis` = `ccd_state_id`. No match gives NULL identifiers and `not_in_current_ccd`; several give `ambiguous`; a different name gives `name_mismatch`. There is no name or fuzzy fallback. Two districts reaching one LEAID fail the build.

## Outputs

- `/de/` hub, sorted by district name, one link per district or agency.
- `/de/de.css`, the Delaware-only stylesheet. At widths up to 640 px the hub, district and API tables stack as labelled cards. Each API card labels its three cells "JSON file", "District or agency" and "Page". Each hub or district table that contains a published zero has one zero note below the table.
- Matched district page `/de/<slug>-<leaid>/` and JSON `/api/v1/de/<leaid>.json`.
- Unmatched district page `/de/<slug>-<de_districtcode>-unmatched/` and JSON `/api/v1/de/unmatched/<slug>-<de_districtcode>.json`.
- `/api/v1/de/index.json` and `/api/v1/de/index.html`.
- `/data/de/de-superintendent-average-salary-2024-25.csv`, 22 rows.
- Shared changes are limited to `index.html`, `terms/index.html`, `llms.txt` and `sitemap.xml`. These files contain Delaware additions, with one exception: the hand-authored "Shown as published" paragraph of `terms/index.html` replaces the previous zero-value sentence with `A $0 in the source shows as $0, with a note that it's as published. In New Jersey, a $0 base salary shows as "Not reported ($0 in source)."`. The sitemap goes from 1,853 to 1,876 URLs and keeps existing entries in order. The llms.txt NJ "Partial FTE" line stays last.

Every Delaware HTML page, JSON file, the `/terms/` Delaware section and the llms.txt Delaware block carry the required average-pay notice. Every Delaware HTML page, JSON file, CSV row, the `/terms/` section and the llms.txt block carry the required attribution line. Dataset JSON-LD sets `license` to the portal terms URL and `temporalCoverage` to 2024-25. The footer licence paragraph of the NJ chrome is replaced by the Delaware attribution, so no Delaware page says CC BY 4.0.

Human-facing copy that the spec does not fix is a flagged slot, `[COPY SLOT: writing desk]`, in `tools/de_site/copy.py`. Layout follows the Washington readability fixes and waits for dataviz review.

## Guards and release

`tools/de_release_guard.py` allows only the Delaware paths above, compares every Delaware output with a fresh build, checks base files against `a2629b65` after removing the Delaware additions from the shared files and reversing only the exact approved zero-value sentence in the "Shown as published" paragraph of `terms/index.html`, checks values against the source, and scans for the notice, attribution, prohibited claims, dropped fields, box paths and unlisted external URLs. Delaware-only source URLs must match the allowed URLs exactly, including any trailing slash.

The Illinois guard and the Washington guard allow the exact Delaware paths. Both remove the Delaware additions from the shared files and reverse only that same exact terms sentence before comparing them with their base. The Illinois guard also allows only the exact Delaware steps added to `.github/workflows/release-build.yml`.

`.github/workflows/release-build.yml` checks live metadata and license, then fetches and hash-checks the Delaware inputs through `python3 -m tools.de_site.data --download`. It runs the Delaware guard and adds the committed Delaware files to the artifact with `python3 -m tools.de_site.release --site <artifact>` after the Washington files. The release step counts the districts and rows in the committed Delaware CSV to generate the `llms.txt` block, and stops if that block differs from the committed one. It also applies the exact approved zero-value sentence to the artifact's `terms/index.html`, and stops if the committed page or the artifact has an unexpected sentence there.
