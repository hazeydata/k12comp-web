SITE = "https://k12comp.com"
HUB_PATH = "/wa/"
CC_URL = "https://creativecommons.org/licenses/by/4.0/"
OSPI_HOME_URL = "https://ospi.k12.wa.us"
OSPI_URL = "https://ospi.k12.wa.us/sites/default/files/2026-02/washington_state_school_personnel_-_school_year_2025-2026.xlsx"
CCD_URL = "https://nces.ed.gov/ccd/data/zip/ccd_lea_029_2526_w_0a_050626.zip"
ATTRIBUTION = (
    "This resource was adapted from original materials provided by the Office of Superintendent of Public Instruction "
    "available under a Creative Commons Attribution License (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). "
    "Original materials may be accessed for free on the OSPI website. K12Comp Washington 2025-26 superintendent pay and "
    "benefits: filtered from OSPI S-275 2025-26 (https://ospi.k12.wa.us/sites/default/files/2026-02/"
    "washington_state_school_personnel_-_school_year_2025-2026.xlsx) to Superintendent rows; personal, demographic and "
    "unused columns removed; NCES CCD 2025-26 LEAIDs added.")
SLOT = "[Copy slot: writing desk]"
COVERAGE_NOTICE = (SLOT + " Pay and benefits only; no contract terms. OSPI omits a very limited number of protected "
                   "personnel records.")
NOT_COLLECTED = "Not collected"
ZERO_NOTE = SLOT + " 0 as published"
HUB_H1 = "K12Comp Washington: superintendent pay and benefits, 2025-26"
HUB_SUB = SLOT
HUB_TITLE = "K12Comp Washington superintendent pay and benefits, 2025-26"
HUB_DESC = "K12Comp Washington 2025-26 superintendent pay and benefits from OSPI S-275, by district or agency, title only."
HUB_COLS = ("District or agency", "NCES LEAID", "Superintendent rows", "Match")
HUB_NUMERIC_COLS = (2,)
HUB_COUNTS = "{n} districts and agencies, {rows} superintendent rows: {matched} with an NCES LEAID, {unmatched} without one."
MATCH_AUTO = "NCES CCD name match"
MATCH_MANUAL = "Reviewed manual match"
MATCH_NONE = "No NCES LEAID ({reason})"
HUB_NO_LEAID = "—"
DISTRICT_TITLE = "{name}: K12Comp Washington superintendent pay and benefits, 2025-26"
DISTRICT_DESC = "{name}: K12Comp Washington 2025-26 superintendent pay and benefits from OSPI S-275, title only."
DISTRICT_META_LEAID = "NCES LEAID {leaid} · state district ID {state_id} · {basis}"
DISTRICT_META_NONE = "No NCES LEAID · {reason}"
CRUMB_ROOT = "Washington"
SUP_H2 = "Superintendent pay and benefits, 2025-26"
LABELS = {
    "title": "Title", "wa_cert_fte": "Cert FTE", "wa_clas_fte": "Clas FTE", "wa_base_salary": "Base Salary",
    "wa_total_salary": "Total Salary", "wa_insurance_benefits": "Insurance Benefits",
    "wa_mandatory_benefits": "Mandatory Benefits", "wa_cert_base_salary": "Cert Base Salary",
    "wa_clas_base_salary": "Clas Base Salary",
}
SHOWN = ("title", "wa_cert_fte", "wa_clas_fte", "wa_base_salary", "wa_total_salary", "wa_insurance_benefits",
         "wa_mandatory_benefits", "wa_cert_base_salary", "wa_clas_base_salary")
MONEY = ("wa_base_salary", "wa_total_salary", "wa_insurance_benefits", "wa_mandatory_benefits", "wa_cert_base_salary",
         "wa_clas_base_salary")
SOURCE_LABEL = "Source"
FIELD_LABEL = "Field"
RECORD_LABEL = "Record {n}"
NA_REASON_LABELS = {
    "pending_review": "pending_review",
    "not_in_current_ccd": "not_in_current_ccd",
    "ambiguous": "ambiguous",
    "insufficient_evidence": "insufficient_evidence",
}
SOURCES_H2 = "Sources"
DL_H2 = "Downloads"
DL_LINE = "{json} · {csv}"
BACK = "All Washington districts and agencies"
API_H1 = "K12Comp Washington JSON API"
API_TITLE = "K12Comp Washington JSON API index"
API_DESC = "Index of the K12Comp Washington 2025-26 superintendent pay and benefits JSON files."
API_COLS = ("JSON file", "District or agency", "Page")
API_PAGE_LINK = "page"
OG_ALT = "K12 Comp"
DATASET_NAME = "K12Comp Washington 2025-26 superintendent pay and benefits"
HOME_H2 = "Washington"
HOME_TEXT = SLOT + " "
HOME_LINK = "Browse Washington districts and agencies"
TERMS_H2 = "Washington data"
TERMS_ANCHOR = "washington-data"
LLMS_HEAD = "# K12 Comp (Washington)"
LLMS_LINES = (
    "Washington pages: /wa/ (hub, {n} districts and agencies) and /wa/<slug>-<nces_leaid>/ or /wa/<slug>-unmatched/.",
    "JSON per district: /api/v1/wa/<nces_leaid>.json, or /api/v1/wa/unmatched/<slug>.json without an NCES LEAID. "
    "Index: /api/v1/wa/index.json.",
    "CSV download: /data/wa/wa-superintendent-2025-26.csv, all {rows} superintendent rows, with wa_attribution on every row.",
    "Licence: CC BY 4.0, https://creativecommons.org/licenses/by/4.0/ . Source: " + OSPI_URL,
    "Attribution: " + ATTRIBUTION,
    "No names: superintendents appear by title only.",
    COVERAGE_NOTICE,
)
LLMS_END = "(End of Washington section.)"
