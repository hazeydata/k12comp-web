# Illinois pages: copy slots for writing review (K12-IL-SITE-001, AC 16)

All IL wording is draft and lives in one file, `tools/il_site/copy.py`. Change it there, rebuild
(`python3 -m tools.il_site.build ...`), and the release guard and tests pick up the new wording. Constraints on any rewording:

- Never "CC BY" or a Creative Commons licence URL on an IL output (AC 10). The guard fails on either.
- Never a person's name (AC 9). The guard checks every word on an IL page against the source values and this copy.
- Numbers only from the source rows or counts of rows, districts or years (AC 8).
- Slot 1 must keep: derived from ISBE data; "ISBE (DSA data)" as the source; ISBE's non-commercial terms. Slot 2 must keep: districts
  self-report; ISBE provides the data as is.

## Slot 1: ISBE non-commercial terms notice (`ISBE_NOTICE`)

> Illinois data on K12 Comp is derived from Illinois State Board of Education (ISBE) data. Source: ISBE (DSA data). It is subject to
> ISBE's non-commercial terms and is not relicensed by K12 Comp. Person names are removed; values are otherwise shown as ISBE
> published them.

Where: every IL district page, `/il/` and `/api/v1/il/` (`p.il-terms`, under the h1); `/terms/#illinois-data`; llms.txt ("Terms:"
line); JSON `terms_notice` and CSV `il_terms_notice` (slot 1 + slot 2 as one line, `TERMS_NOTICE`). The footer carries a short form
(`FOOTER_LINE`): "Illinois data: derived from ISBE data; source ISBE (DSA data); subject to ISBE's non-commercial terms. Districts
self-report; ISBE provides the data as is."

The last sentence answers ISBE terms section 6 (don't present altered data as ISBE data). Writing may prefer another form.

## Slot 2: self-report / as-is note (`SELF_REPORT`, AC 15)

> Self-reported by districts to ISBE. ISBE provides the data as is.

Where: `p.disclaimer` on every IL page (same place and class as NJ's "Self-reported by districts to NJDOE ..."), JSON
`self_report_note`, `/terms/`, llms.txt. The ISBE files' own `source_agency` text says "district self-reported; ISBE provides data AS
IS".

## Slot 3: blank vs published 0 (`NOT_COLLECTED`, `ZERO_MARK`, `ZERO_NOTE`, `NOT_COLLECTED_DATASET`; OQ-5)

- Blank cell: **Not collected**. JSON `null`; CSV keeps the empty string.
- Published 0: **$0 (0 as published)** for money, **0 (0 as published)** otherwise.
- Note under each table: "\"Not collected\" means the ISBE file has no value for that field. A 0 is a value ISBE published and is shown
  as 0, marked \"0 as published\"; it is not a missing value."
- A district absent from one file: "Not collected: ISBE EIS superintendent salary and benefits has no rows for this district." (or
  "... ISBE Teacher Salary Study ...").

Writing may propose NJ-style wording ("Not reported ($0 in source)", as NJ uses for a $0 base salary). Note that NJ treats a $0 base
salary as not reported, while for IL the locked decision is that a published 0 is a value. Zeros are common in IL benefit and TSS
fields (for example `board_paid_trs_pct` 3,388 zeros, `ma30_begin` 996), so the per-cell mark is visible on many cells.

## Slot 4: longevity key (`LONGEVITY_CELL`, `LONGEVITY_NOTE`; OQ-11)

- Cell: the code as published plus ISBE's letter, **1 (Y)** / **2 (N)**.
- Note under the TSS table: "Longevity provided is shown as the code ISBE published, with ISBE's key: Y = 1, N = 2."

## Swipe cue (`SWIPE_CUE`, dataviz AC 16 edit 3)

> Swipe sideways to see all columns.

Where: a `p.il-cue` (`aria-hidden`) directly above the superintendent and Teacher Salary Study tables on every district page that has
them. `il/il.css` shows it at 640 px and narrower only, as NJ's `.guide-cue` does. The `/il/` hub has no cue: on mobile its rows stack
into cards labelled with `HUB_COLS` ("NCES LEAID", "Superintendent pay (EIS)", "Teacher Salary Study"), which `il/il.css` takes from
`copy.py` at build time.

## Other draft strings (lower risk, same file)

Hub and page titles and descriptions, the h2s, table column labels (`SUP_LABELS`, `TSS_LABELS`), the part-time note (`FTE_NOTE`; the
badge text itself is the approved NJ copy and must stay equal to `tools/nj_fte_marks.py`), the home-page Illinois section
(`HOME_SECTION`), the `/terms/` Illinois section (`TERMS_SECTION_PS`) and the llms.txt block (`LLMS_LINES`).

## Open points for writing

1. `/terms/` still opens with the NJ sentence "The data on K12 Comp is free to use under CC BY 4.0." The IL section right after it
   says the Creative Commons licence covers NJ data only. Scoping the NJ sentence itself ("New Jersey data on K12 Comp ...") would
   change an NJ licence statement, which AC 11 freezes; it needs an explicit decision.
2. The sitewide footer on shared and NJ pages (`/`, `/terms/`, `/about/`, NJ pages) still reads "CC BY 4.0. Attribution: NJDOE ...".
   IL pages carry their own footer line. Changing the shared footer is again an NJ licence-statement change.
3. TSS `local_affiliation` holds ISBE's published free text (for example "Other: ... Education Association"). It is shown and
   downloaded as published per the spec's TSS allowlist; it names associations, not people (the guard's name scan covers it).
