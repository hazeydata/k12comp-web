# Illinois pages: layout notes for dataviz review (K12-IL-SITE-001, AC 16)

The IL pages are staged with neutral structure that reuses NJ markup and the existing `style.css` only. No new CSS, no charts, no
visual redesign. Everything below is open for dataviz (Ann Veal) to change; the build keeps the data-cell attributes (`data-col`,
`data-row`) that the tests rely on.

## Shared with NJ, unchanged

- Head (fonts, favicon, og tags, GoatCounter), skip link, site header and footer links are copied from the committed `/nj/` page.
  The header nav is NJ's ("Districts" -> `/nj/`, "Methodology"); IL pages are reached from `/` and `/il/`. Adding an Illinois nav
  item would change every NJ page (AC 11), so it is not done.
- Footer: NJ's, with its licence paragraph replaced by the ISBE line.
- Breadcrumb (`nav.crumbs`): "Illinois / <District>".
- `p.meta.mono` under the h1: "NCES <leaid> · ILLINOIS" (NJ shows the county here; IL has no county field, OQ-7).
- `p.disclaimer` for the self-report note, as on NJ.
- Tables use `.table-wrap` (horizontal scroll, focusable region) with `caption`, `thead`, `th scope`. `td.num` for numbers,
  `.na` for "Not collected", `.badge` for the part-time mark, `.muted` for "(0 as published)" and the longevity letter.
  The IL hub table does **not** use `id="districts"`: that id carries NJ-specific mobile card styles (column labels by position).

## District page, top to bottom

1. Breadcrumb, h1 (display name), meta line, self-report disclaimer, ISBE terms note with a link to `/terms/#illinois-data`.
2. **ISBE district codes**: RCDT, state district ID, school years, file(s). One row for most districts; two for `1743965`,
   `1700039`, `1701439`.
3. **Superintendent pay and benefits**: one table row per published ISBE row, newest year first; a year with 2-4 rows shows each row.
   12 columns (year, title, base salary, FTE, FTE salary, sick days, vacation days, bonus, annuities, retirement enhancements, other
   benefits, source). It is wide; on mobile it scrolls inside `.table-wrap`. Part-time rows carry the NJ badge in the FTE cell.
   Districts with no EIS rows get NJ's `p.empty-guide` with "Not collected: ...".
4. **Teacher salary schedule summary**: transposed (fields as rows, school years as columns, newest first), 28 fields + source row.
   Up to 10 year columns; it scrolls horizontally. Districts with no TSS rows get `p.empty-guide`.
5. **Sources**: the ISBE workbook URLs with sha256 and retrieval time, citation "ISBE (DSA data)".
6. **Download**: the district JSON and the two statewide CSVs.

No newsletter block on IL pages (the existing newsletter test pins which pages carry the form; adding IL pages there is a product call).
No peer links (NJ peers are by county; IL has no county).

## Hub `/il/`

h1 "Illinois districts (969)", sub line, disclaimer, ISBE note, a counts line (969 = 859 both + 21 EIS-only + 89 TSS-only), then one
table: district (link), NCES LEAID, superintendent years ("2012-13 to 2024-25 · 13 years" or "Not collected"), TSS years. Sorted
by display name. No salary column: unlike NJ's "latest reported base salary", IL years can have several superintendent rows, so a
single "latest" figure would mean choosing a row. No search box or filter script (NJ's `/nj/` script is NJ-specific).

## Open points for dataviz

1. Charts: none staged. NJ district pages have a base-salary-by-year line chart. For IL, multi-row years and part-time rows complicate a
   single line (several points per year, FTE marks); any chart must still show every row and never scale.
2. Width of the superintendent table on mobile (12 columns), and whether the TSS transposed layout is the right default.
3. Whether the hub should get NJ's search/filter (would need its own script) and a salary column (see above).
4. Home page: the Illinois section is a plain `section.section` with one link, placed before "How it works". The hero still says New
   Jersey.
5. Page weight: district pages average about 50 KB (the TSS table holds up to 280 cells).
