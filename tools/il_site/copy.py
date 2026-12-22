"""Every visible Illinois string, in one place (K12-IL-SITE-001). Draft copy: writing (Lindsay) reviews before publish (AC 16).

Slots marked COPY SLOT are the ones the spec names for writing review: the ISBE non-commercial terms notice, the self-report / as-is note,
"Not collected" versus a published 0, and the longevity 1/2 key. docs/il-site-copy.md lists them. Change wording here only; the build,
the release guard and the tests read these constants, so a reworded notice stays checked everywhere.

Rule for any wording: never "CC BY" or a Creative Commons URL on an IL output (AC 10); never a person's name (AC 9); numbers only from the
source rows or counts of rows, districts or years (AC 8).
"""
SITE = "https://k12comp.com"
TERMS_ANCHOR = "illinois-data"
TERMS_URL = f"{SITE}/terms/#{TERMS_ANCHOR}"

# --- COPY SLOT 1: ISBE non-commercial terms notice (AC 10). On every IL page, JSON file, CSV row, /terms/ and llms.txt. ---------------
ISBE_NOTICE = ("Illinois data on K12 Comp is derived from Illinois State Board of Education (ISBE) data. Source: ISBE (DSA data). "
               "It is subject to ISBE's non-commercial terms and is not relicensed by K12 Comp. Person names are removed; "
               "values are otherwise shown as ISBE published them.")
# --- COPY SLOT 2: self-report / as-is note (AC 15). -----------------------------------------------------------------------------------
SELF_REPORT = "Self-reported by districts to ISBE. ISBE provides the data as is."
# The single line carried by every IL CSV row (il_terms_notice) and every IL JSON file (terms_notice): slot 1 + slot 2.
TERMS_NOTICE = ISBE_NOTICE + " " + SELF_REPORT
LICENSE_TEXT = "ISBE non-commercial terms (not relicensed by K12 Comp); see " + TERMS_URL
SOURCE_CITATION = "ISBE (DSA data)"
# --- COPY SLOT 3: blank vs published 0 (OQ-5, AC 5). ----------------------------------------------------------------------------------
NOT_COLLECTED = "Not collected"
ZERO_MARK = "0 as published"           # beside a published 0, e.g. "$0 (0 as published)"
ZERO_NOTE = ('"Not collected" means the ISBE file has no value for that field. A 0 is a value ISBE published and is shown as 0, '
             'marked "0 as published"; it is not a missing value.')
NOT_COLLECTED_DATASET = "Not collected: {dataset} has no rows for this district."
# --- COPY SLOT 4: longevity codes (OQ-11). --------------------------------------------------------------------------------------------
LONGEVITY_CELL = {"1": "(Y)", "2": "(N)"}  # shown beside the published code
LONGEVITY_NOTE = "Longevity provided is shown as the code ISBE published, with ISBE's key: Y = 1, N = 2."

# Part-time FTE marks: identical to the NJ approved copy (tools/nj_fte_marks.py BADGE_PART_TIME / BADGE_REPORTED; a test pins equality).
BADGE_PART_TIME = "Part-time · {fte} FTE"
BADGE_REPORTED = "Reported as {fte} FTE"
FTE_NOTE = ("Part-time: ISBE reports the position's FTE; below 1 is less than one full-time position. Salaries are shown as published, "
            "never scaled to full time.")

# --- datasets and labels -----------------------------------------------------------------------------------------------------------
SUP_DATASET = "ISBE EIS superintendent salary and benefits"
TSS_DATASET = "ISBE Teacher Salary Study"
SUP_H2 = "Superintendent pay and benefits"
SUP_SUB = ("As published in ISBE's Educator Information System (EIS) salary data. The superintendent is shown by title only. "
           "Every row ISBE published is listed: a year with more than one row shows each row.")
TSS_H2 = "Teacher salary schedule summary"
TSS_SUB = "District-level summary from ISBE's Teacher Salary Study, one column per school year, newest first."
CODES_H2 = "ISBE district codes"
CODES_SUB = "The ISBE region-county-district-type code (RCDT) and state district ID, with the school years each appears in."
SOURCES_H2 = "Sources"
DL_H2 = "Download"
SUP_LABELS = {
    "school_year": "School year", "title": "Title", "il_base_salary": "Base salary", "il_fte": "FTE",
    "il_fte_salary": "FTE salary", "il_sick_days": "Sick days", "il_vacation_days": "Vacation days", "il_bonus": "Bonus",
    "il_annuities": "Annuities", "il_retirement_enhancements": "Retirement enhancements", "il_other_benefits": "Other benefits",
}
SUP_SOURCE_LABEL = "Source"
TSS_LABELS = {
    "salary_program": "Salary program", "enrollment_range": "Enrollment range", "month_schedule_adopted": "Month schedule adopted",
    "signed_written_agreement": "Signed written agreement", "local_affiliation": "Local affiliation",
    "merit_performance_program": "Merit or performance program", "severance_pay": "Severance pay",
    "early_retirement_program": "Early retirement program", "sick_leave_bank": "Sick leave bank",
    "contract_expiration_raw": "Contract expiration (as published)", "ba_begin": "BA beginning salary", "ba_max": "BA maximum salary",
    "ba_years_to_max": "BA years to maximum", "ma_begin": "MA beginning salary", "ma_max": "MA maximum salary",
    "ma_years_to_max": "MA years to maximum", "ma30_begin": "MA+30 beginning salary", "ma30_max": "MA+30 maximum salary",
    "ma30_years_to_max": "MA+30 years to maximum", "highest_scheduled_salary": "Highest scheduled salary",
    "years_to_highest": "Years to highest", "highest_education_level": "Highest education level",
    "highest_additional_hours": "Highest additional hours", "ma_10th_year_salary": "MA 10th-year salary",
    "longevity_provided": "Longevity provided", "longevity_highest_max": "Longevity highest maximum",
    "personal_leave_days": "Personal leave days", "board_paid_trs_pct": "Board-paid TRS (%)",
}
TSS_SOURCE_LABEL = "Source"
# Mobile-only cue above each wide table (shown at <=640 px by il/il.css, like NJ's .guide-cue; aria-hidden, the table region is
# keyboard-scrollable). The /il/ hub cards on mobile label each value with HUB_COLS.
SWIPE_CUE = "Swipe sideways to see all columns."
CODES_COLS = ("RCDT", "State district ID", "School years", "Files")
DATASET_SHORT = {"sup": "EIS superintendent", "tss": "Teacher Salary Study"}
YEARS = "{first} to {last}"

# --- pages ---------------------------------------------------------------------------------------------------------------------------
CRUMB_ROOT = "Illinois"
HUB_PATH = "/il/"
HUB_TITLE = "Illinois school district pay data (ISBE) | K12 Comp"
HUB_DESC = ("Superintendent pay and benefits and teacher salary schedule summaries for {n} Illinois school districts, "
            "as published by ISBE. Subject to ISBE's non-commercial terms.")
HUB_H1 = "Illinois districts ({n})"
HUB_SUB = "Superintendent pay and benefits (ISBE EIS) and teacher salary schedule summaries (ISBE Teacher Salary Study), as published."
HUB_COUNTS = ("{n} districts: {both} in both ISBE files, {sup_only} in the superintendent file only, "
              "{tss_only} in the Teacher Salary Study only.")
HUB_CAPTION = "Illinois districts"
HUB_COLS = ("District", "NCES LEAID", "Superintendent pay (EIS)", "Teacher Salary Study")
HUB_YEARS = "{first} to {last} · {n} {years}"
HUB_DL = ("Download the statewide files (person names removed): {sup} and {tss}. "
          "One JSON file per district: {api}.")
DISTRICT_TITLE = "{name}, IL superintendent and teacher pay"
DISTRICT_TITLE_DUP = "{name} (NCES {leaid}), IL superintendent and teacher pay"
DISTRICT_DESC = ("{name}, Illinois (NCES {leaid}): superintendent pay and benefits and teacher salary schedule summary as "
                 "published by ISBE. Subject to ISBE's non-commercial terms.")
DISTRICT_META = "NCES {leaid} · ILLINOIS"
DL_LINE = "{json} for this district. Statewide CSVs: {sup} and {tss}."
OG_ALT = "K12 Comp: Illinois school district pay data as published by ISBE."
TITLE_SUFFIX = " | K12 Comp"
TITLE_LIMIT = 60  # tools/seo_postbuild.py: a title at or over 60 characters drops the suffix

API_TITLE = "IL district JSON files | K12 Comp"
API_DESC = "One JSON file per Illinois district, with the same ISBE values as its district page. Subject to ISBE's non-commercial terms."
API_H1 = "IL district JSON files"
API_INTRO = ("{n} files, one per district, at <code>/api/v1/il/&lt;NCES LEAID&gt;.json</code>. Each holds the same ISBE values as its "
             'district page, with their sources, and no person names. See <a href="/llms.txt">llms.txt</a> for the fields. The same list as '
             'JSON: <a href="/api/v1/il/index.json">index.json</a>.')
API_CAPTION = "IL district JSON files ({n})"
API_COLS = ("File", "District", "Page")
API_PAGE_LINK = "District page"
API_JSON_DESC = "Index of the Illinois district JSON files under /api/v1/il/. One entry per district; each url is that district's file."

FOOTER_LINE = "Illinois data: derived from ISBE data; source ISBE (DSA data); subject to ISBE's non-commercial terms. Districts self-report; ISBE provides the data as is."
FOOTER_CREDIT = "Made by Fred Hazelton and his AI bots at HazeyData."

# --- shared files ----------------------------------------------------------------------------------------------------------------------
HOME_SECTION = ('<section class="section" aria-labelledby="illinois"><h2 id="illinois">Illinois</h2>'
                '<p>Superintendent pay and teacher salary schedules for {n} Illinois districts, as published by ISBE. '
                '<a href="/il/">Browse Illinois districts</a></p>'
                '<p class="note">Illinois data is derived from ISBE data and subject to ISBE&#x27;s non-commercial terms, '
                'not the New Jersey licence. <a href="/terms/#illinois-data">Terms</a></p></section>\n')
TERMS_SECTION_H2 = "Illinois data"
TERMS_SECTION_PS = (
    ISBE_NOTICE,
    "The Creative Commons licence above covers the New Jersey data only. It does not apply to the Illinois pages, the Illinois JSON "
    "files under /api/v1/il/ or the Illinois CSV files under /data/il/.",
    SELF_REPORT + " We don't estimate, scale or fill gaps. A blank in the ISBE file shows as \"Not collected\"; a 0 ISBE published "
    "shows as 0.",
    "Any commercial use of the Illinois data needs ISBE's terms to allow it. Superintendents are shown by title only; no person is named.",
)
LLMS_HEAD = "# K12 Comp (Illinois)"
LLMS_LINES = (
    "Illinois pages: /il/ (hub, {n} districts) and /il/<slug>-<nces_leaid>/ (one page per NCES LEAID). No county hubs.",
    "JSON per district: /api/v1/il/<nces_leaid>.json = {{district, nces_leaid, state, page, isbe_district_codes:[...], "
    "superintendent_pay:{{status, rows:[...]}}, teacher_salary_study:{{status, rows:[...]}}, sources:[...], terms_notice, license, "
    "source_citation, self_report_note, null_label}}. Index: /api/v1/il/index.json.",
    "CSV downloads: /data/il/il-superintendent-contract.csv and /data/il/il-teacher-salary-study.csv: every ISBE-derived column "
    "verbatim except the four person-name columns, plus il_terms_notice on every row.",
    "Terms: " + ISBE_NOTICE,
    "Self-report: " + SELF_REPORT,
    "No names: superintendents appear by title only. The source file's four person-name columns are never published, in any form.",
    "Values: strings as published. A blank is \"Not collected\" (null in JSON); a published 0 stays 0. No totals, averages, changes, "
    "scaling by FTE or filled gaps. Rows with il_fte below 1 are marked \"Part-time · {{fte}} FTE\" (\"Reported as {{fte}} FTE\" at 0).",
    "Longevity: longevity_provided keeps ISBE's codes; ISBE's key is Y = 1, N = 2.",
)
LLMS_END = "(End of Illinois section.)"
