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
COVERAGE_NOTICE = "This data covers pay and benefits only and does not include contract terms. OSPI omits a very limited number of protected personnel records. 2 districts or agencies have no federal district ID (LEAID) because they aren't in the current federal directory; their pay and benefits are still listed. Source: OSPI S-275, CC BY 4.0 (https://ospi.k12.wa.us)."
CREDIT_TEXT = "OSPI S-275, CC BY 4.0"
CREDIT_PLAIN = CREDIT_TEXT + " (" + OSPI_HOME_URL + ")"
FTE_NOTE = "FTE means full-time equivalent."
NOT_COLLECTED = "Not collected"
ZERO_NOTE = "0 and $0 are as published by OSPI."
HUB_H1 = "K12Comp Washington: superintendent pay and benefits, 2025-26"
HUB_SUB = "Compare superintendent pay and benefits across 271 Washington districts and agencies for 2025-26, as published by OSPI. Superintendents are shown by title only, and every reported row is listed separately. A blank value is shown as \"Not collected\"; a 0 is a value OSPI published."
HUB_TITLE = "K12Comp Washington superintendent pay and benefits, 2025-26"
HUB_DESC = "K12Comp Washington 2025-26 superintendent pay and benefits from OSPI S-275, by district or agency, title only."
HUB_COLS = ("District or agency", "NCES LEAID", "Superintendent rows", "Match")
HUB_NUMERIC_COLS = (2,)
HUB_COUNTS = "{n} districts and agencies, {rows} superintendent rows: {matched} with an NCES LEAID, {unmatched} without one."
HUB_NO_LEAID = "No federal ID"
DISTRICT_TITLE = "{name}: K12Comp Washington superintendent pay and benefits, 2025-26"
DISTRICT_DESC = "{name}: K12Comp Washington 2025-26 superintendent pay and benefits from OSPI S-275, title only."
DISTRICT_META_LEAID = "NCES LEAID {leaid} · state district ID {state_id} · {basis}"
DISTRICT_META_NONE = "No federal district ID · {reason}"
CRUMB_ROOT = "Washington"
SUP_H2 = "Superintendent pay and benefits, 2025-26"
LABELS = {
    "title": "Title", "wa_cert_fte": "Certificated FTE", "wa_clas_fte": "Classified FTE", "wa_base_salary": "Base Salary",
    "wa_total_salary": "Total Salary", "wa_insurance_benefits": "Insurance Benefits",
    "wa_mandatory_benefits": "Mandatory Benefits", "wa_cert_base_salary": "Certificated base salary",
    "wa_clas_base_salary": "Classified base salary",
}
SHOWN = ("title", "wa_cert_fte", "wa_clas_fte", "wa_base_salary", "wa_total_salary", "wa_insurance_benefits",
         "wa_mandatory_benefits", "wa_cert_base_salary", "wa_clas_base_salary")
MONEY = ("wa_base_salary", "wa_total_salary", "wa_insurance_benefits", "wa_mandatory_benefits", "wa_cert_base_salary",
         "wa_clas_base_salary")
SUP_TITLE_LINE = "Title: {title}"
SUP_FIELD_H = "Item"
SUP_SINGLE_H = "2025-26 school year"
SUP_MULTI_H = "OSPI record {letter}"
SUP_MULTI_NOTE = "Each column is a separate 2025-26 superintendent record, listed in OSPI's order; letters don't indicate rank or dates."
SUP_COLS_END = "Source"
LABEL_TIPS = {
    "wa_cert_fte": "Time worked as certificated staff, in full-time equivalents (FTE).",
    "wa_clas_fte": "Time worked as classified staff, in full-time equivalents (FTE).",
    "wa_cert_base_salary": "Base salary for work as certificated staff.",
    "wa_clas_base_salary": "Base salary for work as classified staff.",
}
NA_REASON_LABELS = {
    "pending_review": "Federal ID under review",
    "not_in_current_ccd": "Not in current federal directory",
    "ambiguous": "More than one possible federal ID",
    "insufficient_evidence": "Federal ID not confirmed",
}
MATCH_LABELS = {
    "ccd_normalized_name": "Matched by name",
    "manual_reviewed": "Reviewed manual match",
}
NO_FEDERAL_ID = "No federal ID listed"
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
HOME_TEXT = "Superintendent pay and benefits for 271 Washington districts and agencies, 2025-26. Source: OSPI S-275, CC BY 4.0 (https://ospi.k12.wa.us). "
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
