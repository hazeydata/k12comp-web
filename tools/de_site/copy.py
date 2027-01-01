SITE = "https://k12comp.com"
HUB_PATH = "/de/"
DATASET_URL = "https://data.delaware.gov/Education/Educator-Average-Salary/rv4m-vy79"
TERMS_URL = "https://opendatacouncil.delaware.gov/open-data-portal-terms-of-service/"
CCD_URL = "https://nces.ed.gov/ccd/data/zip/ccd_lea_029_2526_w_0a_050626.zip"
PORTAL_TEXT = "Delaware Open Data Portal"
ATTRIBUTION = (
    "Source: Delaware Department of Education, Educator Average Salary, via the Delaware Open Data Portal "
    "(https://data.delaware.gov/Education/Educator-Average-Salary/rv4m-vy79). Dataset license: Public Domain. "
    "K12Comp Delaware 2024-25 average superintendent salaries: filtered to district-level overall Superintendent rows; "
    "demographic and unused fields removed; NCES CCD 2025-26 LEAIDs added. Data provided as is; no endorsement by the "
    "State of Delaware is implied.")
NOTICE = (
    "These figures are average salaries for educators classified as Superintendent, for the 2024-25 school year, as "
    "published by the Delaware Department of Education. They are not individual contracts or individual salaries. "
    "This is not current-year data.")
TERMS_AS_IS = "The State of Delaware provides this data as is, without warranty."
PORTAL_TERMS_LINE = "Portal terms: " + TERMS_URL
NOT_REPORTED = "Not reported"
SLOT = "[COPY SLOT: writing desk]"
ZERO_NOTE = "0 and $0.00 are as published by the Delaware Department of Education."
FTE_NOTE = "Educators (FTE) is shown as published."
HUB_H1 = "K12Comp Delaware: average superintendent salaries, 2024-25"
HUB_SUB = SLOT + " Average salaries for educators classified as Superintendent, 2024-25."
HUB_TITLE = "K12Comp Delaware average superintendent salaries, 2024-25"
HUB_DESC = "K12Comp Delaware 2024-25 average superintendent salaries from the Delaware Department of Education, by district or agency."
HUB_COLS = ("District or agency", "NCES LEAID", "Average total salary", "Educators (FTE)")
HUB_NUMERIC_COLS = (2, 3)
HUB_COUNTS = "{n} districts and agencies, {rows} rows: {matched} with an NCES LEAID, {unmatched} without one."
HUB_NO_LEAID = "No federal ID"
DISTRICT_TITLE = "{name}: K12Comp Delaware average superintendent salary, 2024-25"
DISTRICT_DESC = "{name}: K12Comp Delaware 2024-25 average superintendent salary from the Delaware Department of Education."
DISTRICT_META_LEAID = "NCES LEAID {leaid} · state district ID {state_id} · Delaware district code {code}"
DISTRICT_META_NONE = "No federal district ID · {reason} · Delaware district code {code}"
CRUMB_ROOT = "Delaware"
SUP_H2 = "Average superintendent salary, 2024-25"
LABELS = {
    "title": "Title",
    "de_educators_fte": "Educators (FTE)",
    "de_average_total_salary": "Average total salary",
    "de_average_state_salary": "Average state salary",
    "de_average_local_salary": "Average local salary",
    "de_average_federal_salary": "Average federal salary",
}
SHOWN = ("title", "de_educators_fte", "de_average_total_salary", "de_average_state_salary", "de_average_local_salary",
         "de_average_federal_salary")
MONEY = ("de_average_total_salary", "de_average_state_salary", "de_average_local_salary", "de_average_federal_salary")
SUP_FIELD_H = "Item"
SUP_VALUE_H = "2024-25 school year"
SUP_COLS_END = "Source"
NA_REASON_LABELS = {
    "not_in_current_ccd": "Not in current federal directory",
    "ambiguous": "More than one possible federal ID",
    "name_mismatch": "Federal directory name differs",
}
NO_FEDERAL_ID = "No federal ID listed"
DL_H2 = "Downloads"
DL_LINE = "{json} · {csv}"
BACK = "All Delaware districts and agencies"
API_H1 = "K12Comp Delaware JSON API: average superintendent salaries"
API_TITLE = "K12Comp Delaware JSON API index: average superintendent salaries"
API_DESC = "Index of the K12Comp Delaware 2024-25 average superintendent salary JSON files."
API_COLS = ("JSON file", "District or agency", "Page")
API_PAGE_LINK = "page"
OG_ALT = "K12 Comp"
DATASET_NAME = "K12Comp Delaware 2024-25 average superintendent salaries"
DATASET_DESC = "Average salaries for educators classified as Superintendent, 2024-25, as published by the Delaware Department of Education."
HOME_H2 = "Delaware"
HOME_TEXT = SLOT + " Average superintendent salaries for {n} Delaware districts and agencies, 2024-25. "
HOME_LINK = "Browse Delaware average superintendent salaries"
TERMS_H2 = "Delaware data"
TERMS_ANCHOR = "delaware-data"
LLMS_HEAD = "# K12 Comp (Delaware)"
LLMS_LINES = (
    "Delaware pages: /de/ (hub, {n} districts and agencies) and /de/<slug>-<nces_leaid>/ or /de/<slug>-<de_districtcode>-unmatched/.",
    "JSON per district: /api/v1/de/<nces_leaid>.json, or /api/v1/de/unmatched/<slug>-<de_districtcode>.json without an NCES LEAID. "
    "Index: /api/v1/de/index.json.",
    "CSV download: /data/de/de-superintendent-average-salary-2024-25.csv, all {rows} rows of average superintendent salaries, "
    "with de_attribution on every row. measure_type is average_salary.",
    "Dataset license: Public Domain. Source: " + DATASET_URL,
    "Portal terms: " + TERMS_URL,
    "Attribution: " + ATTRIBUTION,
    "No names: superintendents appear by title only.",
    NOTICE,
)
LLMS_END = "(End of Delaware section.)"
