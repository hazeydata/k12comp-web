# Illinois pages: layout notes for dataviz review (K12-IL-SITE-001, AC 16)

The IL pages reuse NJ markup and `style.css`, plus one IL-only stylesheet, `il/il.css`, for the dataviz AC 16 edits 1-4 (below). No
charts. `style.css` is never changed (AC 11). The build keeps the data-cell attributes (`data-col`, `data-row`) that the tests rely on.

## `il/il.css` (dataviz AC 16 edits 1-4)

Written by `tools/il_site/build.py` from `tools/il_site/render.py` (`il_css()`), checked by `--check` and the release guard, linked
after `/style.css` from `/il/` and every district page only.

1. **No mid-word or mid-number breaks.** `style.css` sets `body{overflow-wrap:anywhere}`; `il.css` sets `overflow-wrap:normal;
   word-break:normal` on `th` and `td` of `table.il-sup`, `table.il-tss`, `table.il-codes` and `table.il-districts`.
2. **Wide tables scroll inside their box.** `table.il-sup` and `table.il-tss` are `width:max-content`. Numbers (`td.num`, including
   "Not collected" and "(0 as published)"), the school-year row headers, the TSS year headers and the codes table's code and year
   cells are `white-space:nowrap`. Text cells (title, source link, published text values) are 8em wide and wrap between words; the
   superintendent source cell is 18em. The `.table-wrap` around the codes, superintendent and TSS tables carries the class `il-scroll`,
   which is `overflow-x:auto; -webkit-overflow-scrolling:touch` at every width, including 640 px and below, where `style.css` sets
   `.table-wrap{overflow:visible}`. So the page itself never scrolls sideways: at 390 px `document.documentElement.scrollWidth` is 390.
3. **Sticky first column.** The first column of `table.il-sup` (School year) and `table.il-tss` (Field) is `position:sticky; left:0;
   z-index:1` with an opaque `var(--white)` background and a right rule, as NJ's guide tables (`.grid tr>th:first-child`). Header
   cells are `z-index:2`; the corner header cell is `z-index:3` with `var(--surface)` so scrolled cells never show through. Hovered rows
   keep the sticky cell opaque (`var(--surface)`). At 640 px and below the TSS field column is 9em at 14 px, and cells have 12 px padding.
   **Swipe cue:** `p.il-cue` with `SWIPE_CUE` ("Swipe sideways to see all columns.") above each of the two wide tables, shown at 640 px
   and narrower only (NJ's `.guide-cue` pattern), `aria-hidden` (the table region is focusable and keyboard-scrollable).
4. **Hub at 390 px.** With edit 1 alone, the 4-column hub table did not fit 358 px without breaking "Superintendent" or the LEAID, so at
   640 px and below each hub row stacks into a card (district link, then NCES LEAID, superintendent years and TSS years, each with a
   label from `copy.HUB_COLS`). This uses `table.il-districts` selectors, not `id="districts"` (NJ's card styles). Above 640 px the hub
   is the plain 4-column table.

## Shared with NJ, unchanged

- Head (fonts, favicon, og tags, GoatCounter), skip link, site header and footer links are copied from the committed `/nj/` page.
  The header nav is NJ's ("Districts" -> `/nj/`, "Methodology"); IL pages are reached from `/` and `/il/`. Adding an Illinois nav
  item would change every NJ page (AC 11), so it is not done.
- Footer: NJ's, with its licence paragraph replaced by the ISBE line.
- Breadcrumb (`nav.crumbs`): "Illinois / <District>".
- `p.meta.mono` under the h1: "NCES <leaid> · ILLINOIS" (NJ shows the county here; IL has no county field, OQ-7).
- `p.disclaimer` for the self-report note, as on NJ.
- Tables use `.table-wrap` (focusable region; `.il-scroll` adds horizontal scroll at every width) with `caption`, `thead`, `th scope`. `td.num` for numbers,
  `.na` for "Not collected", `.badge` for the part-time mark, `.muted` for "(0 as published)" and the longevity letter.
  The IL hub table does **not** use `id="districts"`: that id carries NJ-specific mobile card styles (column labels by position);
  `il/il.css` gives `table.il-districts` its own mobile cards.

## District page, top to bottom

1. Breadcrumb, h1 (display name), meta line, self-report disclaimer, ISBE terms note with a link to `/terms/#illinois-data`.
2. **ISBE district codes**: RCDT, state district ID, school years, file(s). One row for most districts; two for `1743965`,
   `1700039`, `1701439`.
3. **Superintendent pay and benefits**: one table row per published ISBE row, newest year first; a year with 2-4 rows shows each row.
   12 columns (year, title, base salary, FTE, FTE salary, sick days, vacation days, bonus, annuities, retirement enhancements, other
   benefits, source). It is wide; at every width it scrolls inside its `.table-wrap.il-scroll` with the School year column sticky. Part-time rows carry the NJ badge in the FTE cell.
   Districts with no EIS rows get NJ's `p.empty-guide` with "Not collected: ...".
4. **Teacher salary schedule summary**: transposed (fields as rows, school years as columns, newest first), 28 fields + source row.
   Up to 10 year columns; it scrolls inside its box with the Field column sticky. Districts with no TSS rows get `p.empty-guide`.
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
2. Done (AC 16 edits 1-3): the 12-column superintendent table and the transposed TSS table scroll inside their box with a sticky first
   column and a mobile swipe cue. Optional edit 5 (a note when the TSS table skips a year inside its range) is not done.
3. Whether the hub should get NJ's search/filter (would need its own script) and a salary column (see above).
4. Home page: the Illinois section is a plain `section.section` with one link, placed before "How it works". The hero still says New
   Jersey.
5. Page weight: district pages average about 50 KB (the TSS table holds up to 280 cells).
